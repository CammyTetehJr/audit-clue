import argparse
import json
from collections import defaultdict
from dataclasses import asdict

from rich.console import Console
from rich.table import Table

from . import config, data
from .api import Client
from .detectors import run_all
from .evidence import extract_facts, find_links
from .planner import plan

console = Console(width=200)


def fetch(args):
    client = Client(args.dataset)
    for file_id in ("ledger", "records"):
        console.print(f"downloaded {client.download(file_id)}")


def load(args):
    console.print(f"built {data.load(args.dataset)}")


def leads(args):
    found = sorted(run_all(data.connect(args.dataset)), key=lambda l: (-l.score, -l.amount))
    out = config.data_dir(args.dataset) / "leads.json"
    out.write_text(json.dumps([asdict(l) for l in found], indent=2, default=str))

    table = Table(title=f"{len(found)} leads, saved to {out.name}")
    for column in ("score", "detector", "amount", "entries", "people", "why"):
        table.add_column(column)
    for l in found[: args.limit]:
        table.add_row(f"{l.score:.1f}", l.detector, f"{l.amount:,.0f}", str(len(l.entries)), ",".join(l.people[:3]), l.why)
    console.print(table)


def suspects(args):
    con = data.connect(args.dataset)
    by_person = defaultdict(list)
    for lead in run_all(con):
        for person in lead.people:
            by_person[person].append(lead)

    names = {}
    for person_id, employee_no, label in con.execute("SELECT person_id, employee_no, name || ', ' || title FROM staff").fetchall():
        names[person_id] = names[employee_no] = label

    def weight(item):
        found = item[1]
        return sum(l.score for l in found) + len({l.detector for l in found})

    table = Table(title="Suspects")
    for column in ("person", "who", "leads", "detectors", "amount"):
        table.add_column(column)
    for person, found in sorted(by_person.items(), key=weight, reverse=True)[: args.limit]:
        table.add_row(person, names.get(person, "?"), str(len(found)),
                      ", ".join(sorted({l.detector for l in found})), f"{sum(l.amount for l in found):,.0f}")
    console.print(table)


def evidence(args):
    docs_dir = config.data_dir(args.dataset) / "docs"
    staff = [name for (name,) in data.connect(args.dataset).execute("SELECT name FROM staff").fetchall()]
    facts = extract_facts(docs_dir)
    links = find_links(facts, staff)
    out = config.data_dir(args.dataset) / "evidence.json"
    out.write_text(json.dumps({"facts": [asdict(f) for f in facts], "links": [asdict(l) for l in links]}, indent=2))

    table = Table(title=f"{len(links)} supplier to employee links from {len(facts)} facts, saved to {out.name}")
    for column in ("employee", "supplier", "how", "documents"):
        table.add_column(column)
    for l in links:
        table.add_row(l.employee, l.supplier, l.how, "\n".join(l.document_ids))
    console.print(table)


def _plan(args):
    con = data.connect(args.dataset)
    return plan(con, run_all(con), extract_facts(config.data_dir(args.dataset) / "docs"), args.top)


def show_plan(args):
    table = Table(title=f"Next {args.top} requests (1 unit each)")
    for column in ("supplier", "entry", "score", "reasons"):
        table.add_column(column)
    for r in _plan(args):
        table.add_row(r.supplier, r.entry, f"{r.score:.1f}", ", ".join(r.reasons))
    console.print(table)


def investigate(args):
    client = Client(args.dataset)
    for r in _plan(args):
        resp = client.pbc([r.entry], reason=f"plan: {r.supplier} ({', '.join(r.reasons)})")
        for doc in resp.get("documents", []):
            client.fetch_document(doc)
        console.print(f"{r.entry}  {r.supplier}: {len(resp.get('documents', []))} documents")
    evidence(args)


def pbc(args):
    client = Client(args.dataset)
    resp = client.pbc(args.ids, reason=args.reason)
    for doc in resp.get("documents", []):
        console.print(f"  {doc['document_id']}  {doc['filename']}  -> {client.fetch_document(doc)}")
    for missing in resp.get("unavailable", []):
        console.print(f"  [yellow]unavailable[/] {missing}")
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
    for name, fn in (("leads", leads), ("suspects", suspects)):
        sub = commands.add_parser(name, help=f"show {name} from free data")
        sub.add_argument("--limit", type=int, default=50)
        sub.set_defaults(run=fn)
    commands.add_parser("evidence", help="link suppliers to employees from held documents").set_defaults(run=evidence)
    for name, fn, text in (("plan", show_plan, "rank the next requests (free)"),
                           ("investigate", investigate, "run the plan, METERED: 1 unit per supplier")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--top", type=int, default=10)
        sub.set_defaults(run=fn)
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
