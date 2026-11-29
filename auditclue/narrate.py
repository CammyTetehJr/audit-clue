"""Plain-English narration of cases and runs. Gemini when a key is set, templates otherwise. Facts in, no new facts out."""

import json

import httpx

from . import config

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

CASE_PROMPT = """You are the assistant of an external auditor. Write a short case summary for the auditor.
Rules: use only the facts in the JSON below; cite every document as [doc-id]; say what each document shows, not what it
means; no judgement words such as unauthorized, fraudulent, suspicious or illegal; refer to people by name or "they", never
he or she; no headings; 3 to 5 sentences; plain text.

Facts:
{facts}"""

RUN_PROMPT = """You are the assistant of an external auditor. Summarise this investigation run for the auditor in 4 to 6
short sentences: what was screened, what was requested and why, what the documents showed, who was cleared and why.
Rules: use only the events below; cite documents as [doc-id] and entries as GJ numbers; say what each document shows, not
what it means; no judgement words such as unauthorized, fraudulent, suspicious or illegal; refer to people by name or
"they", never he or she; plain text.

Events:
{events}"""


def generate(prompt, model=None):
    resp = httpx.post(ENDPOINT.format(model=model or config.GEMINI_MODEL), headers={"x-goog-api-key": config.GEMINI_API_KEY},
                      json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2}}, timeout=60)
    resp.raise_for_status()
    return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()


def _ask(prompt, fallback):
    if not config.GEMINI_API_KEY:
        return {"text": fallback, "source": "template"}
    try:
        return {"text": generate(prompt), "source": config.GEMINI_MODEL}
    except (httpx.HTTPError, KeyError, IndexError) as e:
        return {"text": fallback, "source": f"template ({type(e).__name__})"}


def case_summary_template(case):
    return {"text": " ".join(case["reasons"]), "source": "template"}


def run_summary_template(events):
    counts = {k: sum(e["kind"] == k for e in events) for k in ("lead", "request", "flag", "case", "cleared")}
    return {"text": f"Screened the ledger into {counts['lead']} leads, requested {counts['request']} entries, "
                    f"raised {counts['flag']} document findings, built {counts['case']} cases and cleared {counts['cleared']} look-alikes.",
            "source": "template"}


def case_summary(case, checklist, cleared_people):
    facts = {"case": case, "proof": checklist, "not_responsible": cleared_people}
    return _ask(CASE_PROMPT.format(facts=json.dumps(facts, default=str)), case_summary_template(case)["text"])


def run_summary(events):
    kept = [e for e in events if e["kind"] in ("run_started", "request", "documents", "case", "cleared", "run_finished")]
    return _ask(RUN_PROMPT.format(events=json.dumps(kept[:200], default=str)), run_summary_template(events)["text"])
