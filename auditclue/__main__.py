"""CLI: python -m auditclue <command> [--dataset practice|final]

  fetch            download free ledger + records (0 units)
  load             build data/<dataset>/audit.duckdb
  leads            run all detectors, print ranked leads, write leads.json (0 units)
  suspects         aggregate leads per person
  pbc ID [ID...]   request documents (METERED: 1 unit per ID), downloads them
  usage            show metered usage
  accusations      list standing accusations
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import asdict

from rich.console import Console
from rich.table import Table

from . import config, data
from .api import Client
from .detectors import run_all

console = Console()


def cmd_leads(ds):
    con = data.connect(ds)
    leads = sorted(run_all(con), key=lambda l: (-l.score, -l.amount))
    (config.data_dir(ds) / "leads.json").write_text(json.dumps([asdict(l) for l in leads], indent=2, default=str))
    t = Table(title=f"{len(leads)} leads ({ds})")
    for c in ("score", "detector", "amount", "entries", "people", "why"):
        t.add_column(c)
    for l in leads[:80]:
        t.add_row(f"{l.score:.1f}", l.detector, f"{l.amount:,.0f}", str(len(l.entries)),
                  ",".join(l.people[:3]), l.why[:110])
    console.print(t)
    return leads


def cmd_suspects(ds):
    con = data.connect(ds)
    leads = run_all(con)
    by = defaultdict(list)
    for l in leads:
        for p in l.people:
            by[p].append(l)
    names = dict(con.execute("SELECT person_id, name || ' · ' || title FROM staff").fetchall())
    names.update(con.execute("SELECT employee_no, name || ' · ' || title FROM staff").fetchall())
    ranked = sorted(by.items(), key=lambda kv: -(sum(l.score for l in kv[1]) + len({l.detector for l in kv[1]})))
    t = Table(title="Suspects (people named by leads)")
    for c in ("person", "who", "leads", "detectors", "amount"):
        t.add_column(c)
    for pid, ls in ranked[:40]:
        t.add_row(pid, names.get(pid, "?"), str(len(ls)), ",".join(sorted({l.detector for l in ls})),
                  f"{sum(l.amount for l in ls):,.0f}")
    console.print(t)


def main():
    ap = argparse.ArgumentParser(prog="auditclue")
    ap.add_argument("command")
    ap.add_argument("args", nargs="*")
    ap.add_argument("--dataset", default=config.DATASET)
    ap.add_argument("--reason", default="")
    a = ap.parse_args()
    ds = a.dataset

    if a.command == "fetch":
        c = Client(ds)
        for f in ("ledger", "records"):
            console.print(f"downloaded {c.download(f)}")
    elif a.command == "load":
        console.print(f"built {data.load(ds)}")
    elif a.command == "leads":
        cmd_leads(ds)
    elif a.command == "suspects":
        cmd_suspects(ds)
    elif a.command == "pbc":
        c = Client(ds)
        resp = c.pbc(a.args, reason=a.reason)
        for d in resp.get("documents", []):
            console.print(f"  {d['document_id']}  {d['filename']}  -> {c.fetch_document(d)}")
        for u in resp.get("unavailable", []):
            console.print(f"  [yellow]unavailable[/] {u}")
        console.print(f"usage: {resp.get('usage')}")
    elif a.command == "usage":
        console.print(Client(ds).usage())
    elif a.command == "accusations":
        console.print(Client(ds).accusations())
    else:
        console.print(__doc__)


if __name__ == "__main__":
    main()
