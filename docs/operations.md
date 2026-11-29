# Operations

## Configuration

Settings live in `.env` (copy `.env.example`; never commit it).

| Key | Purpose |
|---|---|
| `AUDIT_CLUE_TOKEN` | team token for document requests and accusations; valid 48 hours from registration |
| `AUDIT_CLUE_DATASET` | `practice` or `final` |
| `AUDIT_CLUE_READ_ONLY` | `1` refuses every document request, accusation and withdrawal; browsing and budget-0 runs still work |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | case and run summaries (default `gemini-3.8-flash`); plain templates without a key |
| `CLICKHOUSE_CLOUD_API_KEY`, `CLICKHOUSE_CLOUD_API_SECRET`, `CLICKHOUSE_SERVICE_ID` | loading the ClickHouse warehouse |
| `CLICKHOUSE_HOST`, `CLICKHOUSE_READER_USER`, `CLICKHOUSE_READER_PASSWORD` | Ask the ledger, as a user that can only read |
| `GEMINI_SQL_MODEL` | the model that writes Ask-the-ledger SQL (default `gemini-3.1-flash-lite`, about 2 s per question) |

The dataset is read when the server starts, so restart it after changing `.env`.

## Running the workbench

```bash
.venv/bin/uvicorn auditclue.server:app --port 8000
```

On start it builds cases from the documents already held and prepares summaries in the background.
If the port is taken: `kill $(lsof -tiTCP:8000 -sTCP:LISTEN)`.

For frontend work with hot reload, keep the server running and use `cd web && npm run dev`
(http://localhost:5173). Run `npm run build` afterwards so port 8000 serves the new build.

## Command line

```bash
.venv/bin/python -m auditclue [--dataset practice|final] <command>
```

| Command | What it does | Cost |
|---|---|---|
| `fetch` | download the ledger and company records | free |
| `load` | build the local DuckDB database | free |
| `detect` | list ledger leads | free |
| `plan --budget N` | show which entries a run would request | free |
| `investigate --budget N` | run the pipeline, recorded like a workbench run | 1 unit per entry |
| `cases` | build cases from held documents | free |
| `risk [--top N]` | people ranked by independent ledger and document tells | free |
| `coverage` | held document types no check reads, and fields a check relies on that a document lacks | free |
| `accuse` | show every accusation that would be sent; `--submit` sends them | free without `--submit` |
| `pbc ID [--reason TEXT]` | request one entry by hand | 1 unit per ID |
| `usage`, `accusations` | units spent, accusations standing | free |

## Working a new engagement

1. Check the token: `python -m auditclue usage`.
2. Set `AUDIT_CLUE_DATASET` and restart the server.
3. `fetch` and `load`, then `clickhouse/load.sh <dataset>` for the warehouse.
4. Read the free leads first: `detect`, `plan --budget 40`, `risk`.
5. Run in waves: start with about 40 units, review the cases and the top of `risk`, then run again. The cache makes a
   second run continue where the first stopped. Stop when a wave of about 20 units adds no case.
   After each wave run `coverage`: a missing field means a check may be silently blind to a new document layout.
6. Accuse from the case file: review what will be sent, then confirm. Accusations on a scored engagement stand until
   withdrawn.

Keep `AUDIT_CLUE_READ_ONLY=1` set whenever the workbench is shown or shared, and remove it only to spend.

## ClickHouse warehouse

ClickHouse Cloud holds the full ledger and the company records for each dataset, and answers Ask the ledger.

| Object | What it is |
|---|---|
| `audit_clue.ledger` | every journal line, partitioned by dataset; loaded straight from the Audit Clue download URL |
| `staff`, `suppliers`, `delegations` | company records, from the local build |
| `entries`, `invoices`, `payments`, `sales` | views that group lines into entries and parse supplier, invoice and customer from the memo |
| `auditclue_reader` | the user Ask the ledger runs as: `SELECT` on `audit_clue` only, `readonly = 1`, 10 s and 1,000-row limits |

```bash
.venv/bin/pip install clickhousectl==0.6.1     # operations tool, not an app dependency
clickhouse/load.sh final                       # ledger, records and views; replaces that dataset and reconciles
AUDIT_CLUE_LIVE_TESTS=1 .venv/bin/python -m pytest tests/test_warehouse_live.py   # reader is read-only, examples answer
```

A reload replaces the dataset's partition and inserts again, so it never races a background delete. The Final ledger
(1,077,766 lines) loads in about 5 seconds and reconciles to the local copy; `rekeyed_paid_twice.sql` is the
paid-twice detector in SQL.

Ask the ledger sends the question, the table descriptions and four verified example queries to Gemini, which returns
one `SELECT`. Anything else is refused before it reaches ClickHouse. If ClickHouse rejects the query, Gemini gets one
attempt to repair it from the error. The answer always shows the query that produced it.

The service accepts connections only from addresses on its allow list. From a new network, add yours first:

```bash
.venv/bin/clickhousectl cloud clickhouse update "$CLICKHOUSE_SERVICE_ID" --add-ip-allow "$(curl -s https://api.ipify.org)/32=<who or where>"
.venv/bin/clickhousectl cloud clickhouse get "$CLICKHOUSE_SERVICE_ID"
```

## Contributing

Work on a branch and open a pull request; `main` only changes through reviewed merges. Keep code small and
readable, with one-line comments only where they help. Run `python -m pytest` before opening a pull request.
