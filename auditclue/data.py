"""Load the free ledger and records zip into DuckDB."""

import csv
import re
import zipfile

import duckdb

from . import config
from .documents import html_to_cells

LEDGER_COLUMNS = {
    "Entry number": "entry", "Line": "line", "Line ID": "line_id", "Parent line ID": "parent_line_id",
    "Posting date": "date", "Source": "source", "Document number": "doc_no", "Memo": "memo",
    "Account": "account", "Debit": "debit", "Credit": "credit", "Preparer": "preparer",
    "Approver": "approver", "Status": "status", "Company": "company", "Company code": "company_code",
    "Preparer ID": "preparer_id", "Approver ID": "approver_id",
}


def connect(dataset=None, read_only=True):
    return duckdb.connect(str(config.db_path(dataset)), read_only=read_only)


def load(dataset=None):
    db = config.db_path(dataset)
    db.unlink(missing_ok=True)
    with duckdb.connect(str(db)) as con:
        _load_ledger(con, config.data_dir(dataset) / "ledger.csv.gz")
        _load_records(con, config.data_dir(dataset) / "records.zip")
        _create_views(con)
    return db


def _load_ledger(con, path):
    renamed = ", ".join(f'"{src}" AS {dst}' for src, dst in LEDGER_COLUMNS.items())
    con.execute(f"""
        CREATE TABLE ledger AS
        SELECT * EXCLUDE (line, date, debit, credit),
               CAST(line AS INTEGER) AS line,
               strptime(date, '%m/%d/%Y')::DATE AS date,
               COALESCE(TRY_CAST(debit AS DOUBLE), 0) AS debit,
               COALESCE(TRY_CAST(credit AS DOUBLE), 0) AS credit
        FROM (SELECT {renamed} FROM read_csv('{path}', all_varchar = true))
    """)
    con.execute("""
        CREATE TABLE entries AS
        SELECT entry, min(date) AS date, any_value(source) AS source, any_value(doc_no) AS doc_no,
               any_value(memo) AS memo, sum(debit) AS amount,
               any_value(preparer) AS preparer, any_value(preparer_id) AS preparer_id,
               any_value(approver) AS approver, any_value(approver_id) AS approver_id
        FROM ledger GROUP BY entry
    """)


def _load_records(con, path):
    # Every CSV becomes a table named rec_<path>, e.g. company/staff-directory.csv -> rec_company_staff_directory.
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not name.endswith(".csv"):
                continue
            header, rows = parse_record_csv(z.read(name).decode("utf-8", "replace"))
            if header:
                _create_table(con, "rec_" + _snake(name.removesuffix(".csv")), header, rows)
        _create_table(con, "policies", ["policy", "field", "value"], _policy_rows(z))


def _policy_rows(z):
    # Policy pages print label/value pairs after the "Policy" label.
    rows = []
    for name in z.namelist():
        if name.startswith("policy/") and name.endswith(".html"):
            cells = html_to_cells(z.read(name).decode("utf-8", "replace"))
            start = cells.index("Policy") if "Policy" in cells else len(cells)
            policy = cells[start + 1] if start + 1 < len(cells) else name
            pairs = cells[start + 2:]
            rows += [[policy, label, value] for label, value in zip(pairs[::2], pairs[1::2])]
    return rows


def parse_record_csv(text):
    # Records start with key,value preamble blocks; the table is the last blank-line separated block.
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    rows = list(csv.reader(blocks[-1].splitlines())) if blocks else []
    return (rows[0], rows[1:]) if rows else ([], [])


def _create_table(con, table, header, rows):
    cols = [_snake(h) or f"c{i}" for i, h in enumerate(header)]
    con.execute(f"CREATE OR REPLACE TABLE {table} ({', '.join(f'"{c}" VARCHAR' for c in cols)})")
    if rows:
        padded = [(r + [""] * len(cols))[: len(cols)] for r in rows]
        con.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(cols))})", padded)


def _create_views(con):
    con.execute("CREATE VIEW staff AS SELECT * FROM rec_company_staff_directory")
    con.execute("CREATE VIEW suppliers AS SELECT * FROM rec_company_supplier_list")
    con.execute("CREATE VIEW customers AS SELECT * FROM rec_company_customer_list")
    con.execute("""
        CREATE VIEW delegations AS
        SELECT regexp_extract("from", '\\((p-\\d+)\\)', 1) AS from_id, regexp_extract("to", '\\((p-\\d+)\\)', 1) AS to_id,
               TRY_CAST(valid_from AS DATE) AS valid_from, TRY_CAST(valid_to AS DATE) AS valid_to, scope
        FROM rec_delegations_all
    """)
    con.execute("""
        CREATE VIEW payroll AS
        SELECT entry, date, amount, regexp_extract(memo, 'employee (\\d+)', 1) AS employee_no,
               regexp_extract(memo, 'Payroll (\\d{4}-\\d{2})', 1) AS period,
               CASE WHEN memo LIKE '%final pay%' THEN 'final' WHEN memo LIKE '%severance%' THEN 'severance' ELSE 'regular' END AS kind
        FROM entries WHERE source = 'Payroll' AND memo LIKE 'Payroll %'
    """)
    con.execute("""
        CREATE VIEW claims AS
        SELECT entry, date, amount, preparer_id AS claimant_id, preparer AS claimant, approver_id,
               regexp_extract(memo, 'employee (\\d+)', 1) AS employee_no
        FROM entries WHERE source = 'Expense Claims' AND memo LIKE 'Expense claim %'
    """)
    con.execute("""
        CREATE VIEW disclosures AS
        SELECT *, regexp_extract(employee, '\\((p-\\d+)\\)', 1) AS person_id FROM rec_disclosures_all
    """)
    con.execute("""
        CREATE VIEW authority AS
        SELECT role, title, scope,
               CASE WHEN approval_limit = 'Unlimited' THEN 1e18 ELSE TRY_CAST(approval_limit AS DOUBLE) END AS approval_limit
        FROM rec_authority_matrix_all
    """)
    con.execute("""
        CREATE VIEW people AS
        SELECT s.*, a.role, COALESCE(a.approval_limit, 0) AS approval_limit
        FROM staff s LEFT JOIN authority a ON lower(a.title) = lower(s.title)
    """)
    con.execute("""
        CREATE VIEW invoices AS
        SELECT entry, date, doc_no AS invoice_no, amount, preparer_id, approver_id,
               regexp_extract(memo, '^(.*) inv ', 1) AS supplier
        FROM entries
        WHERE source = 'Accounts Payable' AND memo NOT LIKE '% - %'
    """)
    con.execute("""
        CREATE VIEW payments AS
        SELECT entry, date, memo, amount, preparer_id, approver_id,
               regexp_extract(memo, 'AP pymt - (.*) inv (.*)$', 1) AS supplier,
               regexp_extract(memo, 'AP pymt - (.*) inv (.*)$', 2) AS invoice_no
        FROM entries
        WHERE source = 'Cash Disbursements' AND memo LIKE 'AP pymt - %'
    """)


def _snake(text):
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
