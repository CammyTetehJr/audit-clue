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
.venv/bin/python -m auditclue load      # builds data/practice/audit.duckdb
.venv/bin/python -m auditclue leads     # run detectors (0 units)
.venv/bin/python -m auditclue suspects  # leads grouped per person
```

Switch to the main case on Sunday with `--dataset final` or `AUDIT_CLUE_DATASET=final`.

## Commands

| command | cost | what it does |
|---|---|---|
| `fetch` | free | download ledger and records into `data/<dataset>/` |
| `load` | free | load ledger, entries and every records CSV into DuckDB |
| `leads` | free | run all detectors, write `data/<dataset>/leads.json` |
| `suspects` | free | aggregate leads per person |
| `evidence` | free | parse held documents into facts, link suppliers to employees, write `evidence.json` |
| `pbc GJ-... [--reason "..."]` | **1 unit per ID** | request documents, download them to `data/<dataset>/docs/` |
| `usage` | free | metered usage so far |
| `accusations` | free | list standing accusations |

## Rules the code enforces

- Every PBC response is cached in `data/<dataset>/pbc/`. Re-requesting an ID raises an error, because repeats are charged again.
- Every paid request is logged with its reason in `data/<dataset>/spend.jsonl`.
- `Client.accuse` refuses to cite documents we do not hold.
- `data/` and `.env` are gitignored. The token never goes in the repo.

## Layout

```
auditclue/
  documents.py        held PBC documents -> text cells, label values, table rows
  evidence.py         identity facts (owners, accounts, addresses, households) and supplier-employee links
  api.py              API client: PBC cache, spend log, document download, accuse
  data.py             ledger + records zip -> DuckDB (ledger, entries, invoices, payments, staff, ...)
  detectors/
    base.py           Lead dataclass and query helper
    approvals.py      over_authority, self_approval, split_purchases
    suppliers.py      duplicate_payment, unknown_supplier, fast_payment, disclosed_interest
    staff.py          ghost_payroll, duplicate_expense
  __main__.py         CLI
```

## Approach

1. **Leads from free data (0 units).** One detector per known fraud pattern.
2. **Attribute to a person.** Who benefits, not who keyed the entry. AP clerks and SYSTEM are usually innocent.
3. **Spend units by value of information.** Request the one entry most likely to hold the decisive documents, stop when a suspect is confirmed or cleared.
4. **Gate every accusation.** Each claim must cite a document we hold. Try to clear the suspect first (reversed? disclosed? just doing their job?).
5. **Case-file UI.** Suspect, then the lead, then the documents, then the claim each one proves, plus why the people around them are cleared.

## Detectors so far

`over_authority`, `self_approval`, `duplicate_payment`, `split_purchases`, `unknown_supplier`,
`fast_payment`, `disclosed_interest`, `ghost_payroll`, `duplicate_expense`.
These are first drafts and need tuning against Practice. Patterns still to add: price drift,
year-end sales cut-off, stock write-offs, count vs movements, capitalised costs, customer funded
by the company, payroll bank details shared with an employee.

## Timeline

- **Saturday:** build and tune on Practice (6 culprits, instant feedback on accusations).
- **Sunday 09:00 to 14:00:** Final case, about 1M lines, 20 culprits, max 200 accusations, results after the event.
