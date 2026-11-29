"""Run the pipeline end to end and record every step as an event."""

import fcntl
from contextlib import contextmanager
from dataclasses import asdict

from . import cases, checks, config, data
from .api import ApiError, Client
from .checks import party_id
from .documents import load_all
from .detectors import run_all
from .events import Recorder, read_events
from .planner import follow_ups, plan

CASE_CHECKS = {"paid_to_other_holder", "salary_to_other_holder", "claim_exceeds_receipts", "self_accepted_goods",
               "payee_without_address", "record_created", "bank_detail_change",
               "payee_at_employee_home", "approval_recorded_by_other"}


def standard_cost(con):
    return {item: float(cost) for item, cost in con.execute("SELECT item, standard_cost FROM rec_item_master_list").fetchall()}


@contextmanager
def exclusive(dataset):
    # One run per dataset, across processes: two runs at once could each pay for the same entry.
    with open(config.data_dir(dataset) / "run.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"Another run is in progress on the {dataset} dataset") from None
        yield


def run_pipeline(dataset, budget, recorder=None):
    with exclusive(dataset):
        return _run(dataset, budget, recorder)


def _run(dataset, budget, recorder):
    rec = recorder or Recorder(dataset)
    con = data.connect(dataset)
    client = Client(dataset)
    docs_dir = config.data_dir(dataset) / "docs"
    if not read_events(rec.path):  # the server announces the run before starting this thread
        rec.emit("run_started", dataset=dataset, budget=budget)

    rec.emit("stage", stage="detect")
    leads = run_all(con)
    for lead in leads:
        rec.emit("lead", scheme=lead.scheme, why=lead.why, score=round(lead.score, 2), entries=len(lead.entries),
                 request=lead.request, people=lead.people)

    rec.emit("stage", stage="plan")
    held = client.cached_ids()
    requests = plan(leads, held, budget - budget // 4)  # a quarter stays for follow-ups
    for r in requests:
        rec.emit("planned", entry=r.entry, scheme=r.scheme, why=r.why)

    rec.emit("stage", stage="investigate", total=len(requests))
    _request(client, rec, requests)

    flags = checks.run_all(docs_dir, standard_cost(con))
    found, _ = cases.build(con, leads, flags, docs_dir)
    more = follow_ups(con, _unexplained(flags, found, docs_dir), set(held) | {r.entry for r in requests}, budget - len(requests))
    if more:
        for r in more:
            rec.emit("planned", entry=r.entry, scheme=r.scheme, why=r.why)
        rec.emit("stage", stage="investigate", total=len(requests) + len(more))
        _request(client, rec, more)

    rec.emit("stage", stage="check", documents=sum(1 for _ in docs_dir.iterdir()))
    flags = checks.run_all(docs_dir, standard_cost(con))
    for f in flags:
        if f.check in CASE_CHECKS or f.check == "check_failed":
            rec.emit("flag", **asdict(f))

    rec.emit("stage", stage="cases")
    found, cleared = cases.build(con, leads, flags, docs_dir)
    for c in found:
        rec.emit("case", person_id=c.person_id, name=c.name, scheme=c.scheme, entries=c.entries,
                 document_ids=c.document_ids, reasons=c.reasons)
    for c in cleared:
        rec.emit("cleared", subject=c.subject, reason=c.reason)

    try:
        rec.emit("units", used=client.usage()["metered_units"])
    except ApiError:  # the engagement may be closed to the API (a frozen dataset); the findings above still stand
        pass
    rec.emit("run_finished", cases=len(found), cleared=len(cleared))
    return rec.run_id


def _request(client, rec, requests):
    for r in requests:
        rec.emit("request", entry=r.entry, scheme=r.scheme, why=r.why)
        resp = client.pbc([r.entry], reason=f"{r.scheme}: {r.why}")
        documents = []
        for doc in resp.get("documents", []):
            client.fetch_document(doc)
            documents.append({"document_id": doc["document_id"], "filename": doc["filename"]})
        rec.emit("documents", entry=r.entry, documents=documents)
        rec.emit("units", used=resp["usage"]["metered_units"])


def _unexplained(flags, found, docs_dir):
    # People a document already names, with no case yet and no personnel file held.
    settled = {c.person_id for c in found} | {d.value("Person ID") for d in load_all(docs_dir) if d.doc_type == "personnel_file"}
    named = dict.fromkeys(party_id(f.person) for f in flags if f.check in CASE_CHECKS)
    return [pid for pid in named if pid and pid.startswith("p-") and pid not in settled]
