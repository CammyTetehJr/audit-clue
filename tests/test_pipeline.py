"""The real pipeline on the fixture engagement: budgets are hard limits and budget 0 spends nothing."""

import pytest

from auditclue import cases, run
from auditclue.checks import Flag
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


def test_only_one_run_at_a_time(pipeline):
    with run.exclusive("practice"):
        with pytest.raises(RuntimeError, match="Another run"):
            pipeline(0)
    client, rec = pipeline(0)  # free again once the first run ends
    assert rec.of("run_finished")


def test_a_failing_case_rule_does_not_cost_the_others(book, fixture_dir, monkeypatch):
    def broken(*args):
        raise ValueError("document in a new shape")
    monkeypatch.setattr(cases, "_bank_redirects", broken)
    docs = fixture_dir / "docs"
    docs.mkdir(exist_ok=True)
    flags = [Flag("payee_without_address", "", "ACCT-1", "", "doc-1", "")]
    found, cleared = cases.build(book.con, [], flags, docs)
    assert found == [] and isinstance(cleared, list)


def test_a_closed_api_does_not_stop_a_budget_zero_run(pipeline, monkeypatch):
    # After the event the dataset is frozen and every API call is refused; the findings still stand.
    from auditclue.api import ApiError
    from fakes import FakeClient

    def frozen(self):
        raise ApiError('HTTP 400: {"code":"DATASET_FROZEN"}')
    monkeypatch.setattr(FakeClient, "usage", frozen)
    _, rec = pipeline(0)
    assert rec.of("run_finished")
