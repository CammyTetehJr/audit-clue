"""Append-only run log. The UI streams it live and can replay it later."""

import json
import threading
import time
import uuid
from datetime import datetime, timezone

from . import config


def runs_dir(dataset):
    d = config.data_dir(dataset) / "runs"
    d.mkdir(exist_ok=True)
    return d


class Recorder:
    def __init__(self, dataset, run_id=None):
        self.run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        self.path = runs_dir(dataset) / f"{self.run_id}.jsonl"
        self._seq = 0
        self._lock = threading.Lock()

    def emit(self, kind, **data):
        with self._lock:
            self._seq += 1
            event = {"seq": self._seq, "at": datetime.now(timezone.utc).isoformat(), "kind": kind, **data}
            with open(self.path, "a") as f:
                f.write(json.dumps(event, default=str) + "\n")
        return event


def read_events(path, after=0):
    if not path.exists():
        return []
    with open(path) as f:
        return [e for e in (json.loads(line) for line in f if line.strip()) if e["seq"] > after]


def tail(path, after=0, poll=0.5, idle_timeout=600):
    # Yield events as they are written; stop after the run ends or goes quiet.
    last, idle = after, 0.0
    while idle < idle_timeout:
        events = read_events(path, last)
        for e in events:
            last = e["seq"]
            yield e
            if e["kind"] == "run_finished":
                return
        idle = 0.0 if events else idle + poll
        time.sleep(poll)
