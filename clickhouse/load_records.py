"""Load the company records Ask the ledger joins against (staff, suppliers, delegations) and the ledger views.

Usage: .venv/bin/python clickhouse/load_records.py practice|final   (after `python -m auditclue load`)
"""

import os
import subprocess
import sys

import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = {
    "staff": ("person_id, employee_no, name, title, department, site, manager", "String, " * 6 + "String"),
    "suppliers": ("supplier_id, name, category, city", "String, String, String, String"),
    "delegations": ("from_id, to_id, valid_from, valid_to, scope", "String, String, Nullable(Date), Nullable(Date), String"),
}


def ch(sql):
    subprocess.run([f"{ROOT}/.venv/bin/clickhousectl", "cloud", "clickhouse", "query", os.environ["CLICKHOUSE_SERVICE_ID"],
                    "--query", sql], check=True, stdout=subprocess.DEVNULL, env={**os.environ, "DO_NOT_TRACK": "1"})


def literal(value):
    if value is None:
        return "NULL"
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def load(dataset):
    con = duckdb.connect(f"{ROOT}/data/{dataset}/audit.duckdb", read_only=True)
    for table, (columns, types) in TABLES.items():
        fields = ", ".join(f"{c} {t}" for c, t in zip(columns.split(", "), types.split(", ")))
        ch(f"CREATE TABLE IF NOT EXISTS audit_clue.{table} (dataset LowCardinality(String), {fields}) "
           f"ENGINE = MergeTree PARTITION BY dataset ORDER BY (dataset, {columns.split(', ')[0]})")
        # Dropping the dataset's partition is immediate; a DELETE runs as a background mutation and can race the insert.
        ch(f"ALTER TABLE audit_clue.{table} DROP PARTITION {literal(dataset)}")
        rows = con.execute(f"SELECT {columns} FROM {table}").fetchall()
        for start in range(0, len(rows), 500):  # the Query API takes one statement of modest size per request
            values = ", ".join("(" + ", ".join(map(literal, (dataset, *row))) + ")" for row in rows[start:start + 500])
            ch(f"INSERT INTO audit_clue.{table} (dataset, {columns}) VALUES {values}")
        print(f"{table}: {len(rows)} rows")
    for view in open(f"{ROOT}/clickhouse/views.sql").read().split(";"):
        if view.strip():
            ch(view.strip())
    ch("ALTER USER IF EXISTS auditclue_reader DEFAULT DATABASE audit_clue")
    print("views: entries, invoices, payments, sales")


if __name__ == "__main__":
    dataset = sys.argv[1] if len(sys.argv) > 1 else ""
    if dataset not in ("practice", "final"):
        sys.exit("usage: load_records.py practice|final")
    load(dataset)
