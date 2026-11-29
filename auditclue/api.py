"""Audit Clue API client. PBC responses are cached because repeat IDs are charged again."""

import hashlib
import json
import re
import time
from datetime import datetime, timezone

import httpx

from . import config

RETRY_STATUSES = {429, 503}
FREE_FILES = {"ledger": "ledger.csv.gz", "records": "records.zip"}
# Transaction IDs become cache file names, so keep them to a plain token like GJ-2025-0000781.
TXN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


class ApiError(RuntimeError):
    pass


class Client:
    def __init__(self, dataset=None):
        self.dataset = dataset or config.DATASET
        self.dir = config.data_dir(self.dataset)
        self.pbc_dir = self.dir / "pbc"
        self.docs_dir = self.dir / "docs"
        self.pbc_dir.mkdir(exist_ok=True)
        self.docs_dir.mkdir(exist_ok=True)
        self.http = httpx.Client(base_url=config.BASE_URL, timeout=120)

    def download(self, file_id):
        out = self.dir / FREE_FILES[file_id]
        with self.http.stream("GET", f"/api/{self.dataset}/downloads/{file_id}") as r:
            _check(r)
            with open(out, "wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return out

    def pbc(self, transaction_ids, reason=""):
        _writable("request documents")
        ids = list(dict.fromkeys(transaction_ids))
        already = [i for i in ids if self._cache_path(i).exists()]
        if already:
            raise ApiError(f"Already requested, would be charged again: {already}")
        key = hashlib.sha256(",".join(sorted(ids)).encode()).hexdigest()
        resp = self._call("POST", "pbc", json={"transaction_ids": ids}, headers={"Idempotency-Key": key})
        for i in ids:
            self._cache_path(i).write_text(json.dumps({"reason": reason, "response": resp}, indent=2))
        self._log("spend.jsonl", {"ids": ids, "reason": reason, "usage": resp.get("usage")})
        return resp

    def cached_ids(self):
        return {p.stem for p in self.pbc_dir.glob("*.json")}

    def cached(self, txn_id):
        path = self._cache_path(txn_id)
        return json.loads(path.read_text())["response"] if path.exists() else None

    def held_document_ids(self):
        return {d["document_id"]
                for p in self.pbc_dir.glob("*.json")
                for d in json.loads(p.read_text())["response"].get("documents", [])}

    def fetch_document(self, doc):
        out = self.docs_dir / f"{doc['document_id']}__{doc['filename'].replace('/', '_')}"
        if not out.exists():
            r = self._send("GET", doc["download_path"])
            _check(r)
            out.write_bytes(r.content)
        return out

    def usage(self):
        return self._call("GET", "usage")

    def accusations(self):
        return self._call("GET", "accuse")

    def accuse(self, name, employee_id, transaction_ids, document_ids, reasoning):
        _writable("accuse")
        missing = set(document_ids) - self.held_document_ids()
        if missing:
            raise ApiError(f"Documents not held: {sorted(missing)}")
        body = {"name": name, "employee_id": employee_id, "transaction_ids": transaction_ids,
                "document_ids": document_ids, "reasoning": reasoning}
        resp = self._call("POST", "accuse", json=body)
        self._log("accusations.jsonl", {"body": body, "response": resp})
        return resp

    def withdraw(self, accusation_id):
        _writable("withdraw an accusation")
        return self._call("DELETE", f"accuse/{accusation_id}")

    def _call(self, method, endpoint, **kwargs):
        r = self._send(method, f"/api/{self.dataset}/{endpoint}", **kwargs)
        _check(r)
        return r.json()

    def _send(self, method, path, headers=None, **kwargs):
        if not config.TOKEN:
            raise ApiError("AUDIT_CLUE_TOKEN missing, set it in .env")
        headers = {"Authorization": f"Bearer {config.TOKEN}", **(headers or {})}
        # A dropped connection is retried only when repeating cannot cost twice: reads, and requests with an idempotency key.
        repeatable = method == "GET" or "Idempotency-Key" in headers
        for attempt in range(5):
            try:
                r = self.http.request(method, path, headers=headers, **kwargs)
            except httpx.TransportError:
                if not repeatable or attempt == 4:
                    raise
                time.sleep(2 ** attempt)
                continue
            if r.status_code not in RETRY_STATUSES:
                return r
            time.sleep(min(float(r.headers.get("Retry-After", 2 ** attempt)), 30))
        return r

    def _cache_path(self, txn_id):
        if not TXN_ID.fullmatch(txn_id):
            raise ApiError(f"Invalid transaction ID: {txn_id!r}")
        return self.pbc_dir / f"{txn_id}.json"

    def _log(self, filename, record):
        record = {"at": datetime.now(timezone.utc).isoformat(), **record}
        with open(self.dir / filename, "a") as f:
            f.write(json.dumps(record) + "\n")


def _writable(action):
    if config.READ_ONLY:
        raise ApiError(f"Read-only mode (AUDIT_CLUE_READ_ONLY): refusing to {action}")


def _check(r):
    if r.status_code >= 400:
        r.read()
        raise ApiError(f"HTTP {r.status_code}: {r.text[:500]}")
