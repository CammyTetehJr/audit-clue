# audit-clue

Fraud investigation tool for the Cortea **Audit Clue** hackathon track
([brief](https://audit-clue.exe.xyz/), [API](https://audit-clue.exe.xyz/api), [docs](https://audit-clue.exe.xyz/docs)).

Goal: find the people behind the fraud, prove it with documents, and spend as few
metered PBC units as possible. Wrong accusations cost points.

## Contributing

Never push to `main`. Branch, push, open a PR, get the other person to merge.
Keep code small and readable, one-line comments only where needed.

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # paste the team token, never commit .env
.venv/bin/python -m auditclue fetch     # free ledger + records zip
.venv/bin/python -m auditclue load      # builds data/<dataset>/audit.duckdb
```

Switch to the main case on Sunday with `--dataset final` or `AUDIT_CLUE_DATASET=final`.

## Pipeline

```bash
auditclue detect                  # ledger leads, free
auditclue plan --budget 20        # entries worth requesting, free
auditclue investigate --budget 20 # request them, 1 unit each
auditclue cases                   # build cases from held documents, free
auditclue accuse                  # dry run; add --submit to send
```

| stage | module | what it does |
|---|---|---|
| detect | `detectors/` | ledger tells per scheme; each lead names the one entry to request |
| plan | `planner.py` | strongest leads first, skip leads we already hold documents for |
| check | `checks.py` | document tells: holder mismatch, self-accepted goods, claim above receipts, payee without address, record creator, rare messages |
| cases | `cases.py` | accuse only when a document names the person; every other lead is cleared with a reason |

On Practice, `cases` rebuilds 5 of the 6 culprits from held documents with no false accusations.
See `docs/patterns.md` for each scheme and its look-alikes.

## Workbench UI

```bash
.venv/bin/uvicorn auditclue.server:app --port 8000   # API: runs, SSE events, cases, documents, accusations
cd web && npm install && npm run dev                  # UI on http://localhost:5173
```

- **Investigation**: start a run with a unit budget (0 rebuilds from held documents) and watch it live, or replay a recorded run at 5x to 200x for the demo.
- **Cases**: proof checklist per scheme with tick marks, each element linked to the document that proves it; ledger entries; why the other people on those entries are not responsible; review, then submit the accusation.
- **People** and **Cleared**: everyone a lead named, and every look-alike with the evidence that cleared it.
- Narration uses Gemini when `GEMINI_API_KEY` is set in `.env` (model from `GEMINI_MODEL`), plain templates otherwise. It only restates facts and cites document IDs.

## Other commands

| command | cost | what it does |
|---|---|---|
| `pbc GJ-... [--reason "..."]` | **1 unit per ID** | request documents by hand |
| `usage` | free | metered usage so far |
| `accusations` | free | list standing accusations |

## Rules the code enforces

- Every PBC response is cached in `data/<dataset>/pbc/`. Re-requesting an ID raises an error, because repeats are charged again.
- Every paid request is logged with its reason in `data/<dataset>/spend.jsonl`.
- `Client.accuse` refuses to cite documents we do not hold; `accuse` skips people already accused.
- `data/` and `.env` are gitignored. The token never goes in the repo.

## Layout

```
auditclue/
  api.py              API client: PBC cache, spend log, document download, accuse
  data.py             ledger + records zip -> DuckDB (entries, invoices, payments, payroll, claims, policies, delegations, ...)
  documents.py        held PBC documents -> cells, label values, table rows, text
  evidence.py         correspondence extraction and rare-message scan, supplier-employee identity links
  detectors/          journals.py, payables.py, people.py: one function per ledger tell
  planner.py          which entries to request next
  checks.py           document checks
  cases.py            scheme rules: leads + flags -> cases and clearances
  __main__.py         CLI
```

## Timeline

- **Saturday:** build and tune on Practice (6 culprits, instant feedback on accusations).
- **Sunday 09:00 to 14:00:** Final case, about 1M lines, 20 culprits, max 200 accusations, results after the event.
