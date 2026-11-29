"""HTTP API for the investigation UI. Run with: uvicorn auditclue.server:app --reload"""

import json
import logging
import mimetypes
import re
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from dataclasses import asdict

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ask, cases, checks, config, data, narrate, proof, warehouse
from .api import ApiError, Client
from .detectors import run_all
from .documents import FILENAME, load
from .events import Recorder, is_closed, read_events, runs_dir, tail
from .run import CASE_CHECKS, run_pipeline, standard_cost

DATASET = config.DATASET
WEB_DIST = config.ROOT / "web" / "dist"
DOC_ID = re.compile(r"doc-[0-9a-f]+")
USAGE_TTL = 30
log = logging.getLogger("auditclue")


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=warm_summaries, daemon=True).start()
    yield


app = FastAPI(title="Audit Clue", lifespan=lifespan)


class State:
    """Leads, flags, cases and clearances for the documents held right now."""

    def __init__(self):
        self.lock = threading.Lock()
        self.running = None
        self.summaries = {}
        self.writing = set()  # summaries Gemini is writing right now
        self.accused = {}
        self.refresh()

    def refresh(self):
        con = data.connect(DATASET)
        docs_dir = config.data_dir(DATASET) / "docs"
        leads = run_all(con)
        flags = checks.run_all(docs_dir, standard_cost(con))
        found, cleared = cases.build(con, leads, flags, docs_dir)
        with self.lock:
            self.leads, self.flags, self.cases, self.cleared = leads, flags, found, cleared
            self.documents = {m["document_id"]: p for p in docs_dir.iterdir() if (m := FILENAME.match(p.name))}
            # Keep a written summary while the case's facts are unchanged; only new or changed cases are rewritten.
            facts = {(c.person_id, c.scheme): tuple(c.reasons) for c in found}
            self.summaries = {k: v for k, v in self.summaries.items() if facts.get(k) == v["facts"]}
        self.refresh_accusations()

    def refresh_accusations(self):
        try:
            standing = Client(DATASET).accusations()["accusations"]
        except Exception:  # offline or token expired: keep what we knew
            return
        # Several accusations per person are possible on Practice; a correct one wins over earlier attempts.
        self.accused = {a["name"]: a for a in sorted(standing, key=lambda a: (a.get("correct") is True, a["inserted_at"]))}


state = State()


def _write_case_summary(person_id, scheme):
    key = ("case", person_id, scheme)
    state.writing.add(key)
    try:
        detail = case_detail(person_id, scheme)
        summary = narrate.case_summary(detail["case"], detail["checklist"], detail["why_not_them"])
        state.summaries[(person_id, scheme)] = {"facts": tuple(detail["case"]["reasons"]), "summary": summary}
    finally:
        state.writing.discard(key)


def _write_run_summary(run_id):
    # Announces the summary in the run's own log, so a live page knows what it is waiting for.
    rec = Recorder(DATASET, run_id)
    key = ("run", run_id)
    state.writing.add(key)
    try:
        rec.emit("summary_started", writer=narration_source())
        summary = narrate.run_summary(read_events(rec.path))
        if not summary["source"].startswith("template"):  # cache only real narration
            rec.path.with_suffix(".summary.json").write_text(json.dumps(summary))
        rec.emit("summary_ready", source=summary["source"])
    finally:
        state.writing.discard(key)
        rec.emit("run_closed")


def _in_background(key, fn, *args):
    # The writer clears the key when it finishes, so each summary is written once at a time.
    if key not in state.writing:
        state.writing.add(key)
        threading.Thread(target=fn, args=args, daemon=True).start()


def narration_source():
    return config.GEMINI_MODEL if config.GEMINI_API_KEY else "templates"


def warm_summaries():
    # Narration takes seconds per call, so write it ahead of the demo instead of on page load.
    for c in list(state.cases):
        if (c.person_id, c.scheme) not in state.summaries:
            try:
                _write_case_summary(c.person_id, c.scheme)
            except Exception:
                log.exception("narration warm-up failed")


def _case(person_id, scheme):
    case = next((c for c in state.cases if c.person_id == person_id and c.scheme == scheme), None)
    if not case:
        raise HTTPException(404, "No such case")
    return case


def _case_flags(case):
    docs = set(case.document_ids)
    return [asdict(f) for f in state.flags
            if f.document_id in docs or case.person_id in (f.person or "") or case.person_id in (f.subject or "")]


def _staff(con, person_ids):
    if not person_ids:
        return {}
    rows = con.execute(f"SELECT person_id, name, title, employee_no FROM staff WHERE person_id IN ({','.join('?' * len(person_ids))})",
                       list(person_ids)).fetchall()
    return {r[0]: {"person_id": r[0], "name": r[1], "title": r[2], "employee_no": r[3]} for r in rows}


def _why_not_them(con, case):
    # Everyone else whose name is on the cited entries, and why that alone does not make them responsible.
    if not case.entries:
        return []
    rows = con.execute(f"""
        SELECT person_id, role, count(*) AS n FROM (
          SELECT preparer_id AS person_id, 'keyed' AS role FROM entries WHERE entry IN ({','.join('?' * len(case.entries))})
          UNION ALL
          SELECT approver_id, 'approved' FROM entries WHERE entry IN ({','.join('?' * len(case.entries))}))
        WHERE person_id IS NOT NULL AND person_id <> ? GROUP BY ALL ORDER BY n DESC
    """, case.entries + case.entries + [case.person_id]).fetchall()
    people = _staff(con, {r[0] for r in rows})
    return [{**people.get(pid, {"person_id": pid, "name": pid, "title": ""}), "role": role, "entries": n,
             "reason": f"{role} {n} of the cited entries as part of the {people.get(pid, {}).get('title', 'their')} role; "
                       "no document ties them to the scheme"} for pid, role, n in rows]


_usage = {"value": None, "at": 0.0}


def _cached_usage():
    # The usage call goes to the remote API, so reuse it for a short while.
    if time.time() - _usage["at"] > USAGE_TTL:
        try:
            _usage["value"] = Client(DATASET).usage()
        except Exception:  # missing or expired token: the UI still works offline
            pass
        _usage["at"] = time.time()
    return _usage["value"]


def labels(ids):
    # Readable document names from file names, e.g. doc-1 -> "Goods receipt 12132".
    out = {}
    for document_id in dict.fromkeys(ids):
        path = state.documents.get(document_id)
        match = FILENAME.match(path.name) if path else None
        if match:
            out[document_id] = f"{match['doc_type'].replace('_', ' ').capitalize()} {match['ref']}"
    return out


def _with_labels(narrative):
    return {**narrative, "labels": labels(DOC_ID.findall(narrative["text"]))}


def _run_progress(run_id):
    # What the running run is doing now, for the sidebar indicator.
    events = read_events(runs_dir(DATASET) / f"{run_id}.jsonl")
    stages = [e for e in events if e["kind"] == "stage"]
    stage = stages[-1] if stages else {}
    kinds = {e["kind"] for e in events}
    return {"run_id": run_id, "started": events[0]["at"] if events else None,
            "stage": "summary" if "summary_started" in kinds else stage.get("stage", "starting"),
            "requested": sum(e["kind"] == "request" for e in events), "total": stage.get("total"),
            "documents": stage.get("documents")}


@app.get("/api/overview")
def overview():
    usage = _cached_usage()
    runs = sorted(runs_dir(DATASET).glob("*.jsonl"))
    return {"dataset": DATASET, "usage": usage, "leads": len(state.leads), "flags": sum(f.check in CASE_CHECKS for f in state.flags),
            "cases": len(state.cases), "cleared": len(state.cleared), "documents": len(state.documents),
            "running": state.running, "run_progress": _run_progress(state.running) if state.running else None,
            "latest_run": runs[-1].stem if runs else None, "narration": narration_source()}


@app.get("/api/leads")
def leads():
    return [asdict(l) for l in state.leads]


@app.get("/api/people")
def people():
    con = data.connect(DATASET)
    status = {}
    for l in state.leads:
        for pid in l.people:
            status.setdefault(pid, {"status": "lead", "schemes": set()})["schemes"].add(l.scheme)
    for c in state.cleared:
        if c.subject.startswith("p-"):
            status.setdefault(c.subject, {"status": "cleared", "schemes": set()})["status"] = "cleared"
    for c in state.cases:
        entry = status.setdefault(c.person_id, {"status": "case", "schemes": set()})
        entry["status"] = "case"
        entry["schemes"].add(c.scheme)
    staff = _staff(con, set(status))
    order = {"case": 0, "lead": 1, "cleared": 2}
    rows = [{**staff.get(pid, {"person_id": pid, "name": pid, "title": ""}), "status": s["status"], "schemes": sorted(s["schemes"])}
            for pid, s in status.items()]
    return sorted(rows, key=lambda r: (order[r["status"]], r["name"]))


@app.get("/api/cases")
def list_cases():
    return [{**asdict(c), "checklist": proof.checklist(asdict(c), _case_flags(c)), "accusation": _accusation(c)} for c in state.cases]


def _accusation(case):
    a = state.accused.get(case.name)
    return {"id": a["accusation_id"], "at": a["inserted_at"], "correct": a.get("correct")} if a else None


@app.get("/api/cases/{person_id}/{scheme}")
def case_detail(person_id: str, scheme: str):
    case = _case(person_id, scheme)
    con = data.connect(DATASET)
    flags = _case_flags(case)
    documents = [document_meta(d) for d in case.document_ids if d in state.documents]
    ledger = con.execute(f"""SELECT entry, date, source, memo, amount, preparer, approver FROM entries
                             WHERE entry IN ({','.join('?' * len(case.entries))}) ORDER BY date""", case.entries).fetchall() if case.entries else []
    return {"case": asdict(case), "person": _staff(con, {person_id}).get(person_id), "reasoning": case.reasoning(),
            "checklist": proof.checklist(asdict(case), flags), "flags": flags, "documents": documents,
            "ledger": [dict(zip(("entry", "date", "source", "memo", "amount", "preparer", "approver"), r)) for r in ledger],
            "why_not_them": _why_not_them(con, case), "accusation": _accusation(case),
            "document_labels": labels(case.document_ids + [d for item in proof.checklist(asdict(case), flags) for d in item["evidence"]])}


@app.get("/api/cases/{person_id}/{scheme}/summary")
def case_summary(person_id: str, scheme: str):
    # Gemini's summary when it is ready; until then the template at once, marked pending.
    case = _case(person_id, scheme)
    written = state.summaries.get((person_id, scheme))
    if written:
        return {**_with_labels(written["summary"]), "pending": False}
    if config.GEMINI_API_KEY:
        _in_background(("case", person_id, scheme), _write_case_summary, person_id, scheme)
    return {**_with_labels(narrate.case_summary_template(asdict(case))), "pending": bool(config.GEMINI_API_KEY)}


@app.get("/api/cleared")
def cleared():
    return [asdict(c) for c in state.cleared]


@app.get("/api/documents/{document_id}")
def document_file(document_id: str):
    path = state.documents.get(document_id)
    if not path:
        raise HTTPException(404, "Document not held")
    media = "text/plain; charset=utf-8" if path.suffix == ".csv" else mimetypes.guess_type(path.name)[0]
    return FileResponse(path, media_type=media, content_disposition_type="inline")


@app.get("/api/documents/{document_id}/meta")
def document_meta(document_id: str):
    path = state.documents.get(document_id)
    if not path:
        raise HTTPException(404, "Document not held")
    doc = load(path)
    return {"document_id": document_id, "type": doc.doc_type, "ref": doc.ref, "format": path.suffix.lstrip("."),
            "filename": path.name.split("__", 1)[1], "text": doc.text[:20000]}


class RunRequest(BaseModel):
    budget: int = 0


_starting = threading.Lock()


@app.post("/api/runs")
def start_run(req: RunRequest):
    with _starting:  # two clicks at once must not start two runs
        if state.running:
            raise HTTPException(409, f"Run {state.running} is still going")
        rec = Recorder(DATASET)
        rec.emit("run_started", dataset=DATASET, budget=req.budget)  # the run is listed before this request returns
        state.running = rec.run_id

    def work():
        try:
            run_pipeline(DATASET, req.budget, rec)
            state.refresh()
            _write_run_summary(rec.run_id)
        except Exception as e:  # surface the failure in the stream instead of killing the server
            rec.emit("run_failed", error=str(e))
            rec.emit("run_finished", cases=0, cleared=0)
            rec.emit("run_closed")
        finally:
            state.running = None
            warm_summaries()

    threading.Thread(target=work, daemon=True).start()
    return {"run_id": rec.run_id}


@app.get("/api/runs")
def list_runs():
    out = []
    for path in sorted(runs_dir(DATASET).glob("*.jsonl"), reverse=True):
        events = read_events(path)
        finished = next((e for e in events if e["kind"] == "run_finished"), None)
        started = events[0] if events else {}
        out.append({"run_id": path.stem, "events": len(events), "budget": started.get("budget"),
                    "started": started.get("at"), "finished": bool(finished), "closed": is_closed(path),
                    "summarised": path.with_suffix(".summary.json").exists(),
                    "cases": finished and finished["cases"], "cleared": finished and finished["cleared"]})
    return out


@app.get("/api/runs/{run_id}/log")
def run_log(run_id: str):
    # The whole log in one response; closed runs never change, so the UI caches it.
    path = runs_dir(DATASET) / f"{run_id}.jsonl"
    if not path.exists():
        raise HTTPException(404, "No such run")
    return read_events(path)


@app.get("/api/runs/{run_id}/events")
def run_events(run_id: str, speed: float = 0):
    path = runs_dir(DATASET) / f"{run_id}.jsonl"
    if not path.exists():
        raise HTTPException(404, "No such run")

    def stream():
        previous = None
        source = tail(path) if speed == 0 and not is_closed(path) else read_events(path)
        for event in source:
            if speed > 0 and previous:
                gap = (datetime.fromisoformat(event["at"]) - datetime.fromisoformat(previous["at"])).total_seconds()
                time.sleep(min(max(gap / speed, 0.03), 1.5))
            previous = event
            yield f"data: {json.dumps(event, default=str)}\n\n"
        yield "event: end\ndata: {}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/runs/{run_id}/summary")
def run_summary(run_id: str):
    # Gemini's summary when it is ready; until then the template at once, marked pending.
    path = runs_dir(DATASET) / f"{run_id}.jsonl"
    if not path.exists():
        raise HTTPException(404, "No such run")
    cached = path.with_suffix(".summary.json")
    if cached.exists():
        return {**_with_labels(json.loads(cached.read_text())), "pending": False}
    events = read_events(path)
    writing = ("run", run_id) in state.writing or (state.running == run_id)
    if config.GEMINI_API_KEY and not writing and any(e["kind"] == "run_finished" for e in events):
        _in_background(("run", run_id), _write_run_summary, run_id)
        writing = True
    return {**_with_labels(narrate.run_summary_template(events)), "pending": bool(config.GEMINI_API_KEY) and writing}


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.get("/api/ask/examples")
def ask_examples():
    return {"available": warehouse.configured() and bool(config.GEMINI_API_KEY),
            "examples": [question for question, _ in ask.EXAMPLES]}


@app.post("/api/ask")
def ask_ledger(req: AskRequest):
    # Gemini writes one read-only query; ClickHouse runs it over the full ledger as a user that can only SELECT.
    try:
        return ask.ask(req.question)
    except ask.AskError as e:
        raise HTTPException(400, str(e))


class AccuseRequest(BaseModel):
    person_id: str
    scheme: str
    reasoning: str
    submit: bool = False


@app.post("/api/accuse")
def accuse(req: AccuseRequest):
    case = _case(req.person_id, req.scheme)
    con = data.connect(DATASET)
    employee_no = _staff(con, {case.person_id})[case.person_id]["employee_no"]
    body = {"name": case.name, "employee_id": employee_no, "transaction_ids": case.entries,
            "document_ids": case.document_ids, "reasoning": req.reasoning}
    if not req.submit:
        return {"dry_run": True, "body": body}
    try:
        response = Client(DATASET).accuse(**body)
        state.refresh_accusations()
        return {"dry_run": False, "response": response}
    except ApiError as e:
        raise HTTPException(400, str(e))


class _ImmutableAssets(StaticFiles):
    # Built assets carry a content hash in their name, so browsers may keep them for a year.
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


if (WEB_DIST / "index.html").exists():
    app.mount("/assets", _ImmutableAssets(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (WEB_DIST / path).resolve()
        if path and file.is_file() and WEB_DIST.resolve() in file.parents:
            return FileResponse(file)
        return FileResponse(WEB_DIST / "index.html", headers={"Cache-Control": "no-cache"})
