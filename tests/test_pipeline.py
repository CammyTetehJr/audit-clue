"""The real pipeline on the fixture engagement: budgets are hard limits and budget 0 spends nothing."""

import pytest

from auditclue import run
from fakes import FakeClient, Recorder


@pytest.fixture
def pipeline(book, fixture_dir, tmp_path, monkeypatch):
    docs = fixture_dir / "docs"
    docs.mkdir(exist_ok=True)
    for old in docs.iterdir():
        old.unlink()
    client = FakeClient(docs)
    monkeypatch.setattr(run, "Client", lambda dataset=None: client)

    def go(budget):
        rec = Recorder(tmp_path)
        run.run_pipeline("practice", budget, rec)
        return client, rec
    return go


def test_budget_zero_spends_nothing(pipeline):
    client, rec = pipeline(0)
    assert client.requested == []
    assert rec.of("lead") and rec.of("run_finished")


@pytest.mark.parametrize("budget", [1, 3, 8])
def test_budget_is_a_hard_limit(pipeline, budget):
    client, rec = pipeline(budget)
    assert 0 < len(client.requested) <= budget
    assert len(rec.of("request")) == len(client.requested)


def test_a_quarter_of_the_budget_waits_for_follow_ups(pipeline):
    client, rec = pipeline(8)
    first_wave = [e for e in rec.of("planned") if e["scheme"] != "follow_up"]
    assert len(first_wave) <= 6
