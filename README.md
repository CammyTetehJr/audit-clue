# audit-clue

Fraud investigation workbench for the Cortea **Audit Clue** hackathon track
([brief](https://audit-clue.exe.xyz/), [API](https://audit-clue.exe.xyz/api), [docs](https://audit-clue.exe.xyz/docs)).

Find the people behind the fraud, prove it with documents, and spend as few metered document
requests (PBC units) as possible. A case is only built when a document names the person; every
other lead is cleared with a written reason.

**Practice result:** all 6 culprits found and confirmed. The pipeline rebuilds them from the
documents it holds (7 cases, Nora S. Keston has two) and clears 6 look-alikes, with no false cases.

## Partner tracks

| Partner | Used for |
|---|---|
| Cortea | the Audit Clue case, API and documents (main track) |
| Gemini | case and run summaries that restate facts and cite their documents (`auditclue/narrate.py`) |
| ClickHouse | the ledger warehouse; loads straight from the Audit Clue URL, detectors in SQL (`clickhouse/`) |
| Aikido | security scans: pypdf upgrade and transaction ID validation (PR #5); FastAPI, react-router 7, Vite 6, puppeteer-core upgrades |

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                       # fill in the keys below; never commit .env
.venv/bin/python -m auditclue fetch        # free ledger + records zip
.venv/bin/python -m auditclue load         # builds data/<dataset>/audit.duckdb
cd web && npm install && npm run build && cd ..
```

`.env` keys:

| key | needed for |
|---|---|
| `AUDIT_CLUE_TOKEN` | document requests and accusations (team token, valid 48 hours after signup) |
| `AUDIT_CLUE_DATASET` | `practice` or `final` |
| `AUDIT_CLUE_READ_ONLY` | `1` blocks every document request, accusation and withdrawal; browsing and budget-0 runs still work |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | narration (default model `gemini-3.8-flash`); templates without a key |
| `CLICKHOUSE_CLOUD_API_KEY`, `CLICKHOUSE_CLOUD_API_SECRET`, `CLICKHOUSE_SERVICE_ID` | the ClickHouse warehouse |

## Run the workbench

```bash
.venv/bin/uvicorn auditclue.server:app --port 8000     # UI and API on http://localhost:8000
```

Give it about 30 seconds after starting: it builds the cases and prepares the Gemini summaries.
If port 8000 is taken: `kill $(lsof -tiTCP:8000 -sTCP:LISTEN)`.

For frontend development with hot reload, keep uvicorn running and use `cd web && npm run dev`
(http://localhost:5173). After changing the frontend, `npm run build` again for port 8000.

- **Overview**: cases waiting for review, the latest run's summary, engagement figures.
- **Cases**: list and case side by side (`j`/`k` to move). Summary with proof, ledger entries, people
  involved, and the accusation: review exactly what will be sent, then confirm. Documents open in a drawer (`Esc` closes).
- **Runs**: start a run with a unit budget (0 rebuilds from held documents), follow it live or replay it at 5x or 25x.
- **People**: everyone a lead named, filtered by case, lead or cleared, with the reason each look-alike was cleared.

Tests: `.venv/bin/python -m pytest` (unit, pipeline and Practice rehearsal) and a browser smoke test in
`tests/e2e`. See [tests/README.md](tests/README.md).

## Pipeline

```bash
.venv/bin/python -m auditclue detect                  # ledger leads, free
.venv/bin/python -m auditclue plan --budget 20        # entries worth requesting, free
.venv/bin/python -m auditclue investigate --budget 20 # request them, 1 unit each, recorded as a run
.venv/bin/python -m auditclue cases                   # build cases from held documents, free
.venv/bin/python -m auditclue risk                    # people by independent ledger + document tells, free
.venv/bin/python -m auditclue accuse                  # dry run; add --submit to send
```

| stage | module | what it does |
|---|---|---|
| detect | `detectors/` | ledger tells per scheme; each lead names the one entry to request |
| plan | `planner.py` | every person's first lead before anyone's second, every scheme's best before its next; a quarter of the budget is kept for wave two: one payroll entry (the personnel file) for each person a document names who has no case yet |
| check | `checks.py` | document tells: holder mismatch, self-accepted goods, claim above receipts, payee at an employee's home, approval recorded in another's name, record creator, rare messages |
| cases | `cases.py` | a case needs a document naming the person; every other lead is cleared with a reason |
| risk | `risk.py` | people ranked by how many independent tells name them; a review order, not a verdict (Practice: 4 culprits in the top 4 of 31) |

Schemes covered (details and look-alikes in `docs/patterns.md`):

| Scheme | Practice culprit |
|---|---|
| Deliveries that never arrived | Nora S. Keston |
| Supplier payments redirected to a private account | Callum E. Northwood |
| Ghost employees | Lucas K. Fairmore |
| Inflated expense claims | Emil K. Merwood |
| Self-approved payments to a payee with no address | Clara N. Merwell |
| Payee set up at the employee's own address | Cyrus C. Halworth, Nora S. Keston |

Other commands: `pbc GJ-... [--reason "..."]` requests documents by hand (1 unit per ID), `usage` and
`accusations` are free.

## ClickHouse warehouse

The ledger lives in ClickHouse Cloud as `audit_clue.ledger`, with a `dataset` column for practice and final.
ClickHouse reads the gzip ledger straight from the Audit Clue download URL, so nothing is uploaded from a laptop.

```bash
.venv/bin/pip install clickhousectl==0.6.1           # ops tool, not an app dependency
clickhouse/load.sh practice                          # or final; replaces that dataset's rows and prints a reconciliation
```

- `clickhouse/schema.sql`, `clickhouse/load_ledger.sql`: table and load.
- `clickhouse/rekeyed_paid_twice.sql`: the paid-twice detector in SQL, same result as the DuckDB pipeline.
- Practice: 107,930 lines in about 4.6 s, reconciled to the local copy.

**Network access is restricted.** The service only accepts the IP addresses on its allow list.
From a new network (the venue, a teammate's machine), add your address first:

```bash
.venv/bin/clickhousectl cloud clickhouse update "$CLICKHOUSE_SERVICE_ID" --add-ip-allow "$(curl -s https://api.ipify.org)/32=<who or where>"
.venv/bin/clickhousectl cloud clickhouse get "$CLICKHOUSE_SERVICE_ID"     # shows the current allow list
```

ClickPipes is not used: its sources are object storage, streams and databases, and this data comes from an HTTPS download.

## Sunday runbook (Final, 09:00 to 14:00)

1. Check the Audit Clue token is still valid (`.venv/bin/python -m auditclue usage`); renew it if not.
2. Add the venue IP to ClickHouse (command above).
3. Switch dataset: set `AUDIT_CLUE_DATASET=final` in `.env`.
4. `.venv/bin/python -m auditclue fetch && .venv/bin/python -m auditclue load`, then `clickhouse/load.sh final`.
5. `detect`, `plan --budget N`, `investigate --budget N`, `cases`, `risk`; review each case in the workbench, and read the top of `risk` for people no scheme rule has caught yet.
6. Accuse from the case file (review, then confirm). Final accusations count against the team if wrong; they can be withdrawn.

## Rehearsal (Practice, empty document folder)

The real pipeline from no documents, the PBC cache standing in for the API:

| budget | units used | culprits caught | false cases |
|---|---|---|---|
| 8 | 6 | 3 of 6 | 0 |
| 12 | 9 | 4 of 6 | 0 |
| 16 | 13 | 5 of 6 | 0 |
| 40 | 32 | 6 of 6 | 0 |

Budgets are set before the run.

## Rules the code enforces

- Every PBC response is cached in `data/<dataset>/pbc/`. Re-requesting an ID raises an error, because repeats are charged again.
- Every paid request is logged with its reason in `data/<dataset>/spend.jsonl`.
- Transaction IDs are validated before they become file names.
- `AUDIT_CLUE_READ_ONLY=1` refuses anything that spends units or accuses.
- One run per dataset at a time (a lock file shared by the CLI and the workbench).
- Dropped connections are retried only where repeating cannot cost twice; an accusation is never retried.
- A check or case rule that fails on an unfamiliar document is logged and skipped; the rest still run.
- `Client.accuse` refuses to cite documents we do not hold; `accuse` skips people already accused.
- `data/`, `.env` and build output are gitignored. No key or token goes in the repo.

## Layout

```
auditclue/
  api.py              Audit Clue client: PBC cache, spend log, document download, accuse
  data.py             ledger + records zip -> DuckDB (entries, invoices, payments, payroll, claims, policies, delegations)
  documents.py        held PBC documents -> cells, label values, table rows, text
  evidence.py         correspondence extraction and rare-message scan
  detectors/          journals.py, payables.py, people.py: one function per ledger tell
  planner.py          which entries to request next
  checks.py           document checks
  cases.py            scheme rules: leads + flags -> cases and clearances
  proof.py            what each scheme needs to be proven
  run.py, events.py   run the pipeline and record every step
  narrate.py          Gemini summaries with templates as fallback
  server.py           FastAPI: API, live run stream, documents, built UI
  __main__.py         CLI
clickhouse/           schema, load script and SQL detector
web/                  React + Vite workbench
tests/                pytest suite, Practice rehearsal, browser smoke test (tests/e2e)
docs/patterns.md      every scheme, its tells and its look-alikes
```

## Contributing

Never push to `main`. Branch, push, open a PR, get the other person to merge.
Keep code small and readable, one-line comments only where needed.
