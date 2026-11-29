"""The client never pays twice for an entry and never turns an unsafe ID into a file name. No network is used."""

import json

import pytest

from auditclue import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api.config, "data_dir", lambda dataset=None: tmp_path)
    monkeypatch.setattr(api.Client, "_send", lambda *a, **k: pytest.fail("the network must not be used"))
    return api.Client("practice")


def test_refuses_an_entry_already_held(client):
    client._cache_path("GJ-2025-0000001").write_text(json.dumps({"response": {}}))
    with pytest.raises(api.ApiError, match="charged again"):
        client.pbc(["GJ-2025-0000001"])


@pytest.mark.parametrize("bad", ["../../.env", "GJ/../x", "", "-rf"])
def test_rejects_ids_that_are_not_transaction_ids(client, bad):
    with pytest.raises(api.ApiError, match="Invalid transaction ID"):
        client.pbc([bad])


def test_refuses_to_cite_documents_it_does_not_hold(client):
    with pytest.raises(api.ApiError):
        client.accuse("Nora S. Keston", "100105", ["GJ-2025-0000001"], ["doc-not-held"], "reasoning")


@pytest.fixture
def wire(tmp_path, monkeypatch):
    # A client whose transport fails a given number of times before answering.
    monkeypatch.setattr(api.config, "data_dir", lambda dataset=None: tmp_path)
    monkeypatch.setattr(api.config, "TOKEN", "test-token")
    monkeypatch.setattr(api.time, "sleep", lambda s: None)
    c = api.Client("practice")

    def failing(times):
        calls = []

        def request(method, path, **kwargs):
            calls.append(method)
            if len(calls) <= times:
                raise api.httpx.ConnectError("connection dropped")
            return api.httpx.Response(200, json={"ok": True}, request=api.httpx.Request(method, path))
        monkeypatch.setattr(c.http, "request", request)
        return calls
    c.failing = failing
    return c


def test_reads_survive_a_dropped_connection(wire):
    calls = wire.failing(2)
    assert wire._call("GET", "usage") == {"ok": True} and len(calls) == 3


def test_document_requests_retry_under_their_idempotency_key(wire):
    calls = wire.failing(1)
    wire.pbc(["GJ-2025-0000009"])
    assert len(calls) == 2 and wire.cached("GJ-2025-0000009")


def test_an_accusation_is_never_retried(wire, monkeypatch):
    monkeypatch.setattr(api.Client, "held_document_ids", lambda self: {"doc-1"})
    calls = wire.failing(1)
    with pytest.raises(api.httpx.ConnectError):
        wire.accuse("Nora S. Keston", "100105", ["GJ-2025-0000001"], ["doc-1"], "reasoning")
    assert len(calls) == 1  # a retry could file the same accusation twice


@pytest.mark.parametrize("action", [
    lambda c: c.pbc(["GJ-2025-0000002"]),
    lambda c: c.accuse("Nora S. Keston", "100105", ["GJ-2025-0000001"], [], "reasoning"),
    lambda c: c.withdraw("acc-1"),
])
def test_read_only_mode_blocks_everything_that_spends_or_accuses(client, monkeypatch, action):
    monkeypatch.setattr(api.config, "READ_ONLY", True)
    with pytest.raises(api.ApiError, match="Read-only"):
        action(client)
