"""Practice rehearsal: the real pipeline from an empty document folder, answered from the Practice PBC cache.

Needs the downloaded Practice data in data/practice (gitignored); skipped otherwise. Spends no units.
"""

import pytest

from auditclue import config, run
from fakes import FakeClient, Recorder

PRACTICE = config.ROOT / "data" / "practice"
CULPRITS = {"p-00105", "p-00019", "p-00343", "p-00339", "p-00293", "p-00326"}

pytestmark = pytest.mark.skipif(not (PRACTICE / "pbc").is_dir(), reason="Practice data not downloaded")


def rehearse(budget, tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "audit.duckdb").symlink_to(PRACTICE / "audit.duckdb")
    monkeypatch.setattr(config, "data_dir", lambda dataset=None: tmp_path)
    client = FakeClient(tmp_path / "docs", source=PRACTICE)
    monkeypatch.setattr(run, "Client", lambda dataset=None: client)
    rec = Recorder(tmp_path)
    run.run_pipeline("practice", budget, rec)
    return {c["person_id"] for c in rec.of("case")}, client


@pytest.mark.parametrize("budget, at_least", [(8, 3), (16, 5), (40, 6)])
def test_culprits_found_and_nobody_else(budget, at_least, tmp_path, monkeypatch):
    accused, client = rehearse(budget, tmp_path, monkeypatch)
    assert accused <= CULPRITS, f"false cases: {accused - CULPRITS}"
    assert len(accused) >= at_least
    assert len(client.requested) <= budget
