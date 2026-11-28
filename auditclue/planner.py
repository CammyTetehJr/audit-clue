"""Pick which entries to request: breadth first across schemes, one entry per lead, never one we already hold."""

from collections import Counter
from dataclasses import dataclass


@dataclass
class Request:
    entry: str
    scheme: str
    why: str
    score: float


def breadth_first(leads):
    # Every person's first lead before anyone's second; within that, every scheme's best before its next best.
    seen_person, seen_scheme, keyed = Counter(), Counter(), []
    for lead in sorted(leads, key=lambda l: -l.score):
        tier = seen_person[tuple(lead.people) or id(lead)]
        keyed.append(((tier, seen_scheme[tier, lead.scheme], -lead.score, len(keyed)), lead))
        seen_person[tuple(lead.people) or id(lead)] += 1
        seen_scheme[tier, lead.scheme] += 1
    return [lead for _, lead in sorted(keyed, key=lambda k: k[0])]


def plan(leads, held_entries, budget):
    chosen, seen = [], set(held_entries)
    for lead in breadth_first(leads):
        if len(chosen) >= budget:
            break
        if any(e in held_entries for e in lead.entries):  # already holding documents for this lead
            continue
        for entry in lead.request:
            if entry not in seen:
                seen.add(entry)
                chosen.append(Request(entry, lead.scheme, lead.why, lead.score))
    return chosen[:budget]


def follow_ups(con, people, held, budget):
    # Wave two: one payroll entry per person brings their personnel file (home address, household, accounts).
    chosen = []
    for pid in people:
        row = con.execute("""SELECT p.entry FROM payroll p JOIN staff s USING (employee_no)
                             WHERE s.person_id = ? ORDER BY p.date DESC LIMIT 1""", [pid]).fetchone()
        if row and row[0] not in held and len(chosen) < budget:
            chosen.append(Request(row[0], "follow_up", f"personnel file for {pid}, whom a document already names", 0))
    return chosen
