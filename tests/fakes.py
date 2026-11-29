"""Stand-ins for the Audit Clue API and the run recorder, so the real pipeline runs without spending units."""

import json
import shutil


class FakeClient:
    """Records every request. With a source data folder, answers from its PBC cache like the real API would."""

    def __init__(self, docs_dir, source=None):
        self.docs_dir, self.source, self.requested = docs_dir, source, []

    def cached_ids(self):
        return set(self.requested)

    def pbc(self, ids, reason=""):
        assert not set(ids) & set(self.requested), f"requested twice: {ids}"
        self.requested += ids
        cached = self.source / "pbc" / f"{ids[0]}.json" if self.source else None
        resp = json.loads(cached.read_text())["response"] if cached and cached.exists() else {"documents": []}
        for d in resp["documents"]:
            for src in (self.source / "docs").glob(f"{d['document_id']}__*"):
                shutil.copy(src, self.docs_dir / src.name)
        return {**resp, "usage": self.usage()}

    def fetch_document(self, doc):
        pass

    def usage(self):
        return {"metered_units": len(self.requested)}


class Recorder:
    def __init__(self, folder):
        self.path, self.events, self.run_id = folder / "run.jsonl", [], "test"
        self.path.touch()

    def emit(self, kind, **data):
        self.events.append({"kind": kind, **data})

    def of(self, kind):
        return [e for e in self.events if e["kind"] == kind]
