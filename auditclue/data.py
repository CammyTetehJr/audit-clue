"""Load the free ledger and records zip into a local DuckDB file."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path

import duckdb

from . import config

LEDGER_RENAME = {
    "Entry number": "entry", "Line": "line", "Line ID": "line_id", "Parent line ID": "parent_line_id",
    "Posting date": "date", "Source": "source", "Document number": "doc_no", "Memo": "memo",
    "Account": "account", "Debit": "debit", "Credit": "credit", "Preparer": "preparer",
    "Approver": "approver", "Status": "status", "Company": "company", "Company code": "company_code",
    "Preparer ID": "preparer_id", "Approver ID": "approver_id",
}


def _snake(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.strip().lower()).strip("_")


def parse_record_csv(text: str) -> tuple[dict, list[str], list[list[str]]]:
    """Record CSVs have key,value preamble blocks separated by blank lines; the last block is the table."""
    blocks, cur = [], []
    for line in text.splitlines():
        if line.strip() == "":
            if cur:
                blocks.append(cur)
                cur = []
        else:
            cur.append(line)
    if cur:
        blocks.append(cur)
    meta = {}
    for b in blocks[:-1]:
        for row in csv.reader(b):
            if len(row) >= 2:
                meta[row[0]] = row[1]
    rows = list(csv.reader(blocks[-1])) if blocks else []
    return meta, (rows[0] if rows else []), rows[1:]


def load(dataset: str | None = None) -> Path:
    d = config.data_dir(dataset)
    db = config.db_path(dataset)
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))

    # ----- ledger -----
    ledger = d / "ledger.csv.gz"
    cols = ", ".join(f'"{k}" AS {v}' for k, v in LEDGER_RENAME.items())
    con.execute(f"""
        CREATE TABLE ledger AS
        SELECT {cols} FROM read_csv('{ledger}', all_varchar=true, header=true)
    """)
    con.execute("""
        CREATE OR REPLACE TABLE ledger AS SELECT
          * EXCLUDE (date, debit, credit, line),
          CAST(line AS INTEGER) AS line,
          strptime(date, '%m/%d/%Y')::DATE AS date,
          COALESCE(TRY_CAST(debit AS DOUBLE), 0) AS debit,
          COALESCE(TRY_CAST(credit AS DOUBLE), 0) AS credit
        FROM ledger
    """)
    # One row per entry: total, people, first memo/doc.
    con.execute("""
        CREATE TABLE entries AS SELECT
          entry, min(date) AS date, any_value(source) AS source, any_value(doc_no) AS doc_no,
          any_value(memo) AS memo, sum(debit) AS amount, any_value(preparer) AS preparer,
          any_value(preparer_id) AS preparer_id, any_value(approver) AS approver,
          any_value(approver_id) AS approver_id, count(*) AS lines
        FROM ledger GROUP BY entry
    """)

    # ----- records zip: every CSV becomes a table -----
    z = zipfile.ZipFile(d / "records.zip")
    seen = set()
    for name in z.namelist():
        if not name.endswith(".csv"):
            continue
        meta, header, rows = parse_record_csv(z.read(name).decode("utf-8", "replace"))
        if not header:
            continue
        table = "rec_" + _snake(name.removesuffix(".csv"))
        if table in seen:
            continue
        seen.add(table)
        cols = [_snake(h) or f"c{i}" for i, h in enumerate(header)]
        con.execute(f"CREATE TABLE {table} ({', '.join(f'"{c}" VARCHAR' for c in cols)})")
        if rows:
            rows = [r + [""] * (len(cols) - len(r)) for r in rows]
            con.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(cols))})",
                            [r[: len(cols)] for r in rows])

    # Friendly views over the important records.
    con.execute("CREATE VIEW staff AS SELECT * FROM rec_company_staff_directory")
    con.execute("CREATE VIEW suppliers AS SELECT * FROM rec_company_supplier_list")
    con.execute("CREATE VIEW customers AS SELECT * FROM rec_company_customer_list")
    con.execute("""
        CREATE VIEW disclosures AS SELECT *,
          regexp_extract(employee, '\\((p-\\d+)\\)', 1) AS person_id
        FROM rec_disclosures_all
    """)
    con.execute("""
        CREATE VIEW authority AS SELECT role, title,
          CASE WHEN approval_limit = 'Unlimited' THEN 1e18 ELSE TRY_CAST(approval_limit AS DOUBLE) END AS approval_limit,
          scope
        FROM rec_authority_matrix_all
    """)
    con.execute("""
        CREATE VIEW people AS SELECT s.*, a.role, a.approval_limit
        FROM staff s LEFT JOIN authority a ON lower(a.title) = lower(s.title)
    """)
    con.close()
    return db


def connect(dataset: str | None = None, read_only=True) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(config.db_path(dataset)), read_only=read_only)
