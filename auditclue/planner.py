"""Choose which entries to request next: one invoice per suspicious supplier we know nothing about yet."""

from collections import defaultdict
from dataclasses import dataclass


@dataclass
class Request:
    supplier: str
    entry: str
    score: float
    reasons: list[str]


def plan(con, leads, facts, top):
    covered = {f.subject for f in facts if f.relation == "remittance_account"}
    ranked = [(s, score, reasons) for s, (score, reasons) in _supplier_scores(con, leads).items() if s not in covered]
    ranked.sort(key=lambda item: -item[1])
    return [Request(s, _largest_invoice(con, s), score, sorted(reasons)) for s, score, reasons in ranked[:top]]


def _supplier_scores(con, leads):
    supplier_of = dict(con.execute("""
        SELECT entry, supplier FROM invoices UNION ALL SELECT entry, supplier FROM payments
    """).fetchall())
    scores = defaultdict(lambda: [0.0, set()])
    for lead in leads:
        for supplier in {supplier_of.get(e) for e in lead.entries} - {None, ""}:
            scores[supplier][0] += lead.score
            scores[supplier][1].add(lead.detector)
    return scores


def _largest_invoice(con, supplier):
    # The biggest invoice is the one a fraudster most needs to hide, and it returns the same supplier records.
    return con.execute(
        "SELECT entry FROM invoices WHERE supplier = ? ORDER BY amount DESC LIMIT 1", [supplier]
    ).fetchone()[0]
