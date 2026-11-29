import argparse
import json
from dataclasses import asdict

from rich.console import Console
from rich.table import Table

from . import cases, checks, config, data, risk
from .api import Client
from .detectors import run_all
from .documents import load_all
from .planner import plan
from .run import run_pipeline, standard_cost

console = Console(width=200)


def _table(title, columns, rows):
    table = Table(title=title)
    for column in columns:
        table.add_column(column)
    for row in rows:
        table.add_row(*[str(v) for v in row])
    console.print(table)


def _plan(args):
    con = data.connect(args.dataset)
    return plan(run_all(con), Client(args.dataset).cached_ids(), args.budget)


def fetch(args):
    client = Client(args.dataset)
    for file_id in ("ledger", "records"):
        console.print(f"downloaded {client.download(file_id)}")


def load(args):
    console.print(f"built {data.load(args.dataset)}")


def detect(args):
    leads = run_all(data.connect(args.dataset))
    _table(f"{len(leads)} leads (free)", ("score", "scheme", "entries", "request", "why"),
           [(f"{l.score:.1f}", l.scheme, len(l.entries), ",".join(l.request), l.why) for l in leads])


def show_risk(args):
    con = data.connect(args.dataset)
    names = dict(con.execute("SELECT person_id, name FROM staff").fetchall())
    flags = checks.run_all(config.data_dir(args.dataset) / "docs", standard_cost(con))
    ranked = risk.rank(run_all(con), flags)[:args.top]
    _table("People by independent tells (a review order, not a verdict)", ("person", "ledger", "documents", "score"),
           [(f"{names.get(r.person_id, '')} ({r.person_id})", ", ".join(r.schemes), ", ".join(r.checks), f"{r.score:.1f}") for r in ranked])


def show_plan(args):
    _table(f"Plan within {args.budget} units", ("entry", "scheme", "score", "why"),
           [(r.entry, r.scheme, f"{r.score:.1f}", r.why) for r in _plan(args)])


def investigate(args):
    # Same pipeline as the workbench: wave one from the plan, wave two for people a document names; recorded as a run.
    run_id = run_pipeline(args.dataset, args.budget)
    console.print(f"run {run_id} recorded; units used: {Client(args.dataset).usage()['metered_units']}")


def _cases(args):
    con = data.connect(args.dataset)
    docs_dir = config.data_dir(args.dataset) / "docs"
    return cases.build(con, run_all(con), checks.run_all(docs_dir, standard_cost(con)), docs_dir)


def show_cases(args):
    found, cleared = _cases(args)
    out = config.data_dir(args.dataset) / "cases.json"
    out.write_text(json.dumps({"cases": [asdict(c) for c in found], "cleared": [asdict(c) for c in cleared]}, indent=2))
    _table(f"{len(found)} cases, saved to {out.name}", ("person", "scheme", "entries", "documents", "reasoning"),
           [(f"{c.name} ({c.person_id})", c.scheme, len(c.entries), len(c.document_ids), c.reasoning()[:160]) for c in found])
    _table(f"{len(cleared)} cleared", ("subject", "reason"), [(c.subject, c.reason) for c in cleared])


def show_coverage(args):
    flags = checks.coverage(load_all(config.data_dir(args.dataset) / "docs"))
    _table(f"{len(flags)} coverage warnings", ("warning", "document type", "detail", "example"),
           [(f.check.replace("document_", ""), f.subject, f.detail, f.document_id) for f in flags])


def accuse(args):
    con = data.connect(args.dataset)
    client = Client(args.dataset)
    accused = {a["name"] for a in client.accusations()["accusations"]}
    found, _ = _cases(args)
    for c in found:
        employee_no = con.execute("SELECT employee_no FROM staff WHERE person_id = ?", [c.person_id]).fetchone()[0]
        if c.name in accused:
            console.print(f"skip {c.name}: already accused")
            continue
        if not args.submit:
            console.print(f"[dry run] {c.name} ({employee_no}) {c.scheme}: {len(c.entries)} entries, {len(c.document_ids)} documents")
            continue
        resp = client.accuse(c.name, employee_no, c.entries, c.document_ids, c.reasoning())
        console.print(f"{c.name}: {resp}")


def pbc(args):
    client = Client(args.dataset)
    resp = client.pbc(args.ids, reason=args.reason)
    for doc in resp.get("documents", []):
        console.print(f"  {doc['document_id']}  {doc['filename']}  -> {client.fetch_document(doc)}")
    console.print(f"usage: {resp.get('usage')}")


def usage(args):
    console.print(Client(args.dataset).usage())


def accusations(args):
    console.print(Client(args.dataset).accusations())


def main():
    parser = argparse.ArgumentParser(prog="auditclue")
    parser.add_argument("--dataset", default=config.DATASET, choices=["practice", "final"])
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("fetch", help="download free ledger and records").set_defaults(run=fetch)
    commands.add_parser("load", help="build the DuckDB database").set_defaults(run=load)
    commands.add_parser("detect", help="ledger leads (free)").set_defaults(run=detect)
    for name, fn, text in (("plan", show_plan, "entries to request next (free)"),
                           ("investigate", investigate, "request the plan, METERED: 1 unit per entry")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--budget", type=int, default=20)
        sub.set_defaults(run=fn)
    commands.add_parser("cases", help="build cases from held documents (free)").set_defaults(run=show_cases)
    commands.add_parser("coverage", help="held documents no check reads, or missing fields a check relies on (free)").set_defaults(run=show_coverage)
    ranking = commands.add_parser("risk", help="people ranked by independent ledger and document tells (free)")
    ranking.add_argument("--top", type=int, default=25)
    ranking.set_defaults(run=show_risk)
    sub = commands.add_parser("accuse", help="accuse every case, dry run unless --submit")
    sub.add_argument("--submit", action="store_true")
    sub.set_defaults(run=accuse)
    sub = commands.add_parser("pbc", help="request documents, METERED: 1 unit per ID")
    sub.add_argument("ids", nargs="+")
    sub.add_argument("--reason", default="")
    sub.set_defaults(run=pbc)
    commands.add_parser("usage", help="metered usage so far").set_defaults(run=usage)
    commands.add_parser("accusations", help="standing accusations").set_defaults(run=accusations)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
