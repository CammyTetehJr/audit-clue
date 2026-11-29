# Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest                    # unit and pipeline tests, no network, no units spent
```

| File | What it proves |
|---|---|
| `test_detectors.py` | every ledger detector fires on its tell and stays quiet on the look-alike next to it |
| `test_checks.py` | document checks, including look-alikes that once caused wrong accusations (travel allowances, services goods receipts, household payees) |
| `test_planner.py` | breadth first across people and schemes; budget 0 requests nothing; held entries are never requested again |
| `test_risk.py` | independent tells rank first; repeats of one scheme do not add up |
| `test_api.py` | the client refuses repeat and malformed transaction IDs and documents it does not hold, without touching the network |
| `test_pipeline.py` | the real pipeline: budgets are hard limits, a quarter waits for follow-ups |
| `test_ask.py` | Ask the ledger: only a single read query gets through, a failed query gets one repair, ClickHouse statistics are kept |
| `test_warehouse_live.py` | opt-in (`AUDIT_CLUE_LIVE_TESTS=1`): the ClickHouse reader cannot change anything, and every suggested question answers on the Final ledger |
| `test_rehearsal.py` | the real pipeline on Practice from an empty document folder: culprits found at budgets 8, 16 and 40, no false cases. Skipped unless `data/practice` is downloaded |

The unit tests run on a tiny fictional engagement (`engagement.py`, `conftest.py`) written in the Audit Clue
download format and loaded through the real loader. `fakes.py` stands in for the API and the run recorder.

## Browser smoke test

```bash
cd tests/e2e && npm install
BASE_URL=http://localhost:8000 npm test       # needs the workbench running and Google Chrome
```

Clicks through every screen, reads its expectations from the API, and fails on any layout shift above 0.05.
It never submits an accusation and never starts a run.
