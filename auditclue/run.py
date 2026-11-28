"""Run the pipeline end to end and record every step as an event."""

from dataclasses import asdict

from . import cases, checks, config, data
from .api import Client
from .detectors import run_all
from .events import Recorder, read_events
from .planner import plan

CASE_CHECKS = {"paid_to_other_holder", "salary_to_other_holder", "claim_exceeds_receipts", "self_accepted_goods",
               "payee_without_address", "record_created", "bank_detail_change",
               "payee_at_employee_home", "approval_recorded_by_other"}


def standard_cost(con):
    return {item: float(cost) for item, cost in con.execute("SELECT item, standard_cost FROM rec_item_master_list").fetchall()}


def run_pipeline(dataset, budget, recorder=None):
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
    requests = plan(leads, client.cached_ids(), budget)
    for r in requests:
        rec.emit("planned", entry=r.entry, scheme=r.scheme, why=r.why)

    rec.emit("stage", stage="investigate", total=len(requests))
    for r in requests:
        rec.emit("request", entry=r.entry, scheme=r.scheme, why=r.why)
        resp = client.pbc([r.entry], reason=f"{r.scheme}: {r.why}")
        documents = []
        for doc in resp.get("documents", []):
            client.fetch_document(doc)
            documents.append({"document_id": doc["document_id"], "filename": doc["filename"]})
        rec.emit("documents", entry=r.entry, documents=documents)
        rec.emit("units", used=resp["usage"]["metered_units"])

    rec.emit("stage", stage="check", documents=sum(1 for _ in docs_dir.iterdir()))
    flags = checks.run_all(docs_dir, standard_cost(con))
    for f in flags:
        if f.check in CASE_CHECKS:
            rec.emit("flag", **asdict(f))

    rec.emit("stage", stage="cases")
    found, cleared = cases.build(con, leads, flags, docs_dir)
    for c in found:
        rec.emit("case", person_id=c.person_id, name=c.name, scheme=c.scheme, entries=c.entries,
                 document_ids=c.document_ids, reasons=c.reasons)
    for c in cleared:
        rec.emit("cleared", subject=c.subject, reason=c.reason)

    rec.emit("units", used=client.usage()["metered_units"])
    rec.emit("run_finished", cases=len(found), cleared=len(cleared))
    return rec.run_id
