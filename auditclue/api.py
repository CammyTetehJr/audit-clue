"""Audit Clue API client.

Every transaction ID sent to /pbc costs one metered unit, and repeats are
charged again. This client therefore:
  * caches every PBC response on disk, keyed by transaction ID
  * refuses to re-request an ID that is already cached
  * appends every paid request to spend.jsonl so the team can see the budget
  * downloads each granted document once into data/<dataset>/docs/
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from . import config


class ApiError(RuntimeError):
    def __init__(self, status: int, body: dict | str):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status}: {body}")


class Client:
    def __init__(self, dataset: str | None = None, token: str | None = None):
        self.dataset = dataset or config.DATASET
        self.token = token or config.TOKEN
        self.dir = config.data_dir(self.dataset)
        self.pbc_dir = self.dir / "pbc"
        self.docs_dir = self.dir / "docs"
        self.pbc_dir.mkdir(exist_ok=True)
        self.docs_dir.mkdir(exist_ok=True)
        self.spend_log = self.dir / "spend.jsonl"
        self.http = httpx.Client(base_url=config.BASE_URL, timeout=120)

    # ---------- plumbing ----------
    def _headers(self, extra: dict | None = None) -> dict:
        if not self.token:
            raise RuntimeError("AUDIT_CLUE_TOKEN missing. Copy .env.example to .env and set it.")
        h = {"Authorization": f"Bearer {self.token}"}
        h.update(extra or {})
        return h

    def _request(self, method: str, path: str, *, auth=True, retries=5, **kw) -> httpx.Response:
        headers = kw.pop("headers", {})
        if auth:
            headers = self._headers(headers)
        for attempt in range(retries):
            r = self.http.request(method, path, headers=headers, **kw)
            if r.status_code in (429, 503):
                wait = float(r.headers.get("Retry-After", 2 ** attempt))
                time.sleep(min(wait, 30))
                continue
            return r
        return r

    @staticmethod
    def _raise(r: httpx.Response):
        if r.status_code >= 400:
            try:
                body = r.json()
            except Exception:
                body = r.text[:500]
            raise ApiError(r.status_code, body)

    # ---------- free downloads ----------
    def download(self, file_id: str) -> Path:
        """file_id is 'ledger' or 'records'. Free, no token needed."""
        name = {"ledger": "ledger.csv.gz", "records": "records.zip"}.get(file_id, file_id)
        out = self.dir / name
        with self.http.stream("GET", f"/api/{self.dataset}/downloads/{file_id}") as r:
            self._raise(r)
            with open(out, "wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return out

    # ---------- metered ----------
    def cached_ids(self) -> set[str]:
        return {p.stem for p in self.pbc_dir.glob("*.json")}

    def cached(self, txn_id: str) -> dict | None:
        p = self.pbc_dir / f"{txn_id}.json"
        return json.loads(p.read_text()) if p.exists() else None

    def pbc(self, transaction_ids: list[str], *, reason: str = "", allow_repeat=False) -> dict:
        """Request documents for entry numbers (GJ-...). Costs 1 unit per ID."""
        ids = list(dict.fromkeys(transaction_ids))
        if not allow_repeat:
            already = [i for i in ids if (self.pbc_dir / f"{i}.json").exists()]
            if already:
                raise RuntimeError(f"Already requested (would be charged again): {already}")
        if not ids or len(ids) > 100:
            raise ValueError("Send between 1 and 100 IDs")
        key = hashlib.sha256((self.dataset + "|" + ",".join(sorted(ids))).encode()).hexdigest()[:64]
        r = self._request("POST", f"/api/{self.dataset}/pbc",
                          json={"transaction_ids": ids}, headers={"Idempotency-Key": key})
        self._raise(r)
        resp = r.json()
        with open(self.spend_log, "a") as f:
            f.write(json.dumps({
                "at": datetime.now(timezone.utc).isoformat(),
                "ids": ids, "reason": reason,
                "documents": len(resp.get("documents", [])),
                "usage": resp.get("usage"),
            }) + "\n")
        # One request can cover several IDs; store the full response under each ID.
        for i in ids:
            (self.pbc_dir / f"{i}.json").write_text(json.dumps({"requested_with": ids, "reason": reason, "response": resp}, indent=2))
        return resp

    def fetch_document(self, doc: dict) -> Path:
        """Download a granted document once (downloads are not metered)."""
        safe = doc["filename"].replace("/", "_")
        out = self.docs_dir / f"{doc['document_id']}__{safe}"
        if out.exists() and out.stat().st_size > 0:
            return out
        r = self._request("GET", doc["download_path"])
        self._raise(r)
        out.write_bytes(r.content)
        return out

    def usage(self) -> dict:
        r = self._request("GET", f"/api/{self.dataset}/usage")
        self._raise(r)
        return r.json()

    # ---------- accusations (not metered) ----------
    def accusations(self) -> dict:
        r = self._request("GET", f"/api/{self.dataset}/accuse")
        self._raise(r)
        return r.json()

    def accuse(self, *, name: str, employee_id: str, transaction_ids: list[str],
               document_ids: list[str], reasoning: str) -> dict:
        held = self.held_document_ids()
        missing = [d for d in document_ids if d not in held]
        if missing:
            raise RuntimeError(f"Documents not held, accusation would be rejected: {missing}")
        if not (50 <= len(reasoning) <= 4000):
            raise ValueError("reasoning must be 50 to 4000 characters")
        body = {"name": name, "employee_id": employee_id, "transaction_ids": transaction_ids,
                "document_ids": document_ids, "reasoning": reasoning}
        r = self._request("POST", f"/api/{self.dataset}/accuse", json=body)
        self._raise(r)
        resp = r.json()
        with open(self.dir / "accusations.jsonl", "a") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "body": body, "response": resp}) + "\n")
        return resp

    def withdraw(self, accusation_id: str) -> dict:
        r = self._request("DELETE", f"/api/{self.dataset}/accuse/{accusation_id}")
        self._raise(r)
        return r.json()

    def held_document_ids(self) -> set[str]:
        held = set()
        for p in self.pbc_dir.glob("*.json"):
            for d in json.loads(p.read_text())["response"].get("documents", []):
                held.add(d["document_id"])
        return held
