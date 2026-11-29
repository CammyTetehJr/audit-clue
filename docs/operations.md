# Operations

## Configuration

Settings live in `.env` (copy `.env.example`; never commit it).

| Key | Purpose |
|---|---|
| `AUDIT_CLUE_TOKEN` | team token for document requests and accusations; valid 48 hours from registration |
| `AUDIT_CLUE_DATASET` | `practice` or `final` |
| `AUDIT_CLUE_READ_ONLY` | `1` refuses every document request, accusation and withdrawal; browsing and budget-0 runs still work |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | case and run summaries (default `gemini-3.8-flash`); plain templates without a key |
| `CLICKHOUSE_CLOUD_API_KEY`, `CLICKHOUSE_CLOUD_API_SECRET`, `CLICKHOUSE_SERVICE_ID` | the ClickHouse warehouse |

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
6. Accuse from the case file: review what will be sent, then confirm. Accusations on a scored engagement stand until
   withdrawn.

Keep `AUDIT_CLUE_READ_ONLY=1` set whenever the workbench is shown or shared, and remove it only to spend.

## ClickHouse warehouse

The ledger is kept in ClickHouse Cloud as `audit_clue.ledger`, with a `dataset` column. ClickHouse reads the gzip
ledger straight from the Audit Clue download URL, so nothing is uploaded from a laptop.

```bash
.venv/bin/pip install clickhousectl==0.6.1     # operations tool, not an app dependency
clickhouse/load.sh practice                    # replaces that dataset's rows and prints a reconciliation
```

`schema.sql` and `load_ledger.sql` define the table and the load; `rekeyed_paid_twice.sql` is the paid-twice
detector in SQL and returns the same result as the local pipeline. The Practice ledger (107,930 lines) loads in
about 5 seconds.

The service accepts connections only from addresses on its allow list. From a new network, add yours first:

```bash
.venv/bin/clickhousectl cloud clickhouse update "$CLICKHOUSE_SERVICE_ID" --add-ip-allow "$(curl -s https://api.ipify.org)/32=<who or where>"
.venv/bin/clickhousectl cloud clickhouse get "$CLICKHOUSE_SERVICE_ID"
```

## Contributing

Work on a branch and open a pull request; `main` only changes through reviewed merges. Keep code small and
readable, with one-line comments only where they help. Run `python -m pytest` before opening a pull request.
