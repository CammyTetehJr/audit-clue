#!/usr/bin/env bash
# Load one dataset (ledger and company records) into ClickHouse Cloud, replacing any earlier load of it.
# Usage: clickhouse/load.sh practice|final   (needs CLICKHOUSE_SERVICE_ID and the API key in .env; run `auditclue load` first)
set -euo pipefail

dataset="${1:?usage: clickhouse/load.sh practice|final}"
[[ "$dataset" =~ ^(practice|final)$ ]] || { echo "dataset must be practice or final" >&2; exit 2; }
cd "$(dirname "$0")/.."
set -a; source .env; set +a
: "${CLICKHOUSE_SERVICE_ID:?set CLICKHOUSE_SERVICE_ID in .env}"
export DO_NOT_TRACK=1
ch() { .venv/bin/clickhousectl cloud clickhouse query "$CLICKHOUSE_SERVICE_ID" --query "$1"; }

# The Query API takes one statement per request.
ch "$(sed -n '1p' clickhouse/schema.sql)"
ch "$(sed -n '3,$p' clickhouse/schema.sql)"
# Dropping the dataset's partition is immediate; a DELETE runs as a background mutation and can race the insert.
ch "ALTER TABLE audit_clue.ledger DROP PARTITION '$dataset'"
ch "$(sed "s/{dataset}/$dataset/g" clickhouse/load_ledger.sql)"
ch "SELECT dataset, count() AS lines, uniqExact(entry) AS entries, sum(debit) AS debits, sum(credit) AS credits FROM audit_clue.ledger WHERE dataset = '$dataset' GROUP BY dataset"
.venv/bin/python clickhouse/load_records.py "$dataset"
