# Audit Clue Workbench

An investigation workbench that finds the people behind fraud in a company's books and proves it with the
company's own records. It reads the general ledger for free, asks for supporting documents only where they can
settle a question, and builds a case only when a document ties a named person to the scheme. Everyone else a
lead pointed at is cleared with a written reason.

Built for Cortea's [Audit Clue](https://audit-clue.exe.xyz/) challenge, where every document request is metered
and a wrong accusation counts against you.

## How it decides

| Step | What happens | Cost |
|---|---|---|
| Detect | Ledger tells per scheme, each naming the one entry worth requesting | free |
| Plan | Every person's first lead before anyone's second, people several schemes point at first, every scheme's best before its next; a quarter of the budget is held back | free |
| Investigate | Requests the planned entries, then one payroll entry for each person a document names who has no case yet (it brings their personnel file) | 1 unit per entry |
| Check | Reads the documents for tells: an account held by someone else, goods accepted by the person who ordered them, a claim above its receipts, a payee at an employee's home, an approval recorded in another's name | free |
| Decide | A case needs a document naming the person, and cites every ledger entry of the pattern behind it. Look-alikes the company's policies allow are cleared with the reason | free |

Three rules run through every step:

- **Evidence over suspicion.** A ledger pattern only decides what to request. Only a document can name a culprit.
- **Policies are the rulebook.** A finding counts only if it breaks a written policy from the company's records. Allowances that need no receipt, interests declared in advance and written delegations are cleared, not accused.
- **Spend discipline.** No entry is ever requested twice, budgets are hard limits, and a run with budget 0 spends nothing.

## What it detects

| Scheme | Ledger tell | Proof in the documents |
|---|---|---|
| Deliveries that never arrived | small goods invoices paid within 2 days by a supplier normally paid after a month | goods accepted by the person who ordered them with no stores log; payee at their home |
| Supplier payments redirected | re-keyed invoices paid twice | bank details changed by the person; payments into an account held by someone else |
| Ghost employees | mid-year joiner paid far above peers | employee record created by the person; salary into another holder's account |
| Inflated expense claims | many claims just under the second-approval limit | a claim above its receipts, allowances excluded |
| Self-approved payments | own entries approved with no delegation covering the date | payee with no address on file |
| Payee at the employee's own address | wires by one person to a payee on no list | payee set up with an employee's home address; approval recorded in another's name |

| Sales booked without shipment | large sales keyed outside Finance with no shipment | billing hold lifted with nothing dispatched and no customer agreement; a bonus on sales booked |
| Stock counts inflated | an approver whose stock counts only ever find more | counts changed after the tally to figures someone else sent; a bonus on the count result |

In the reporting schemes nobody takes money, but someone's bonus depends on the figure. The ledger names the
approver or preparer, while the documents name who did it, so the case goes to whoever the documents point at.
Services carried as assets is detected and left to the reviewer. Details, policy rules and every confirmed
look-alike are in [docs/patterns.md](docs/patterns.md).

## Results on the Practice engagement

All 6 people behind the Practice fraud were found and confirmed, with 6 look-alikes cleared and no false cases.
Run from an empty document folder, the pipeline finds them with these budgets:

| Budget | Units used | People found | False cases |
|---|---|---|---|
| 8 | 6 | 3 of 6 | 0 |
| 16 | 13 | 5 of 6 | 0 |
| 40 | 32 | 6 of 6 | 0 |

This rehearsal is part of the test suite (`tests/test_rehearsal.py`).

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                                   # add your Audit Clue token
.venv/bin/python -m auditclue fetch                    # free ledger and company records
.venv/bin/python -m auditclue load                     # local DuckDB database
cd web && npm install && npm run build && cd ..
.venv/bin/uvicorn auditclue.server:app --port 8000     # http://localhost:8000
```

The workbench has five screens:

- **Overview**: cases waiting for review, the latest run's summary, engagement figures.
- **Cases**: each case with its proof checklist, ledger entries, the people involved and why they are not to blame, and the accusation, reviewed before it is sent. Every document opens beside the case.
- **Runs**: start a run with a unit budget and follow it live, or replay a past run.
- **People**: everyone a lead named, as a case, an open lead, or cleared with the reason.
- **Ask the ledger**: a question in plain English becomes one read-only ClickHouse query over every journal line.
  The answer shows the rows, the query itself, and ClickHouse's own timing: on the 1,077,766-line Final ledger,
  most questions read the full ledger in 10 to 300 ms.

It is keyboard-first: `⌘K` (or `Ctrl+K`) opens a command menu to jump to any case, person or screen, start a run,
or type a question for Ask the ledger; `G` then `O`, `C`, `R`, `P` or `A` switches screens, and `j`/`k` moves between cases.

Case and run summaries are written by Gemini, restate only recorded facts, and cite the document behind each one.
Configuration, the command line and operations are in [docs/operations.md](docs/operations.md).

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest
```

Detectors, document checks, planning, the API client, the pipeline and the Practice rehearsal, with no network
and no units spent. A browser smoke test covers every screen. See [tests/README.md](tests/README.md).

## Safety

- Every document response is cached; requesting an entry already held is refused, because repeats are charged.
- `AUDIT_CLUE_READ_ONLY=1` refuses every document request, accusation and withdrawal.
- One run per dataset at a time, shared by the command line and the workbench.
- Dropped connections are retried only where repeating cannot cost twice. An accusation is never retried.
- A check that fails on an unfamiliar document is logged and skipped; the others still run.
- An accusation can only cite documents the team holds, and it is shown in full before it is sent.
- Tokens and keys live in `.env`, which is never committed. Every paid request is logged with its reason.

## Built with

| | |
|---|---|
| Cortea | the Audit Clue case, API and documents |
| Gemini | case and run summaries that cite their sources |
| ClickHouse | the warehouse behind Ask the ledger: the full ledger and company records, views that parse invoices, payments and sales, and a user that can only read |
| Aikido | security and dependency scanning, with the findings fixed or reviewed |

Python, DuckDB, FastAPI, React and Vite.

## Repository layout

```
auditclue/
  detectors/        ledger tells, one function each
  planner.py        which entries to request, within budget
  api.py            Audit Clue client: cache, spend log, accusations
  documents.py      reads held documents (HTML, CSV, PDF)
  checks.py         document tells
  cases.py          scheme rules: cases and clearances
  risk.py           people ranked by independent tells
  run.py            the pipeline, recorded step by step
  narrate.py        Gemini summaries with templates as fallback
  server.py         API, live run stream and the built workbench
web/                React workbench
clickhouse/         warehouse schema, load and SQL detector
tests/              pytest suite and browser smoke test
docs/               patterns and look-alikes, operations
```
