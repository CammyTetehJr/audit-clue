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
