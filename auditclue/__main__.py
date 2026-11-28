import argparse
import json
from collections import defaultdict
from dataclasses import asdict

from rich.console import Console
from rich.table import Table

from . import config, data
from .api import Client
from .detectors import run_all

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
