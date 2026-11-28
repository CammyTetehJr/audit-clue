"""Rank people by how many independent tells point at them, ledger and documents. A review order, not a verdict."""

from collections import defaultdict
from dataclasses import dataclass, field

from .checks import party_id


@dataclass
class Risk:
    person_id: str
    schemes: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    score: float = 0.0
    amount: float = 0.0
    leads: list[str] = field(default_factory=list)


def rank(leads, flags=()):
    people = defaultdict(lambda: Risk(""))
    for lead in leads:
        for pid in lead.people:
            r = people[pid]
            r.person_id = pid
            if lead.scheme not in r.schemes:  # a second lead of the same scheme adds evidence, not independence
                r.schemes.append(lead.scheme)
                r.score += lead.score
            r.amount += lead.amount or 0
            r.leads.append(lead.why)
    for flag in flags:  # a document naming the person is worth more than any ledger pattern
        pid = party_id(flag.person)
        if pid and pid.startswith("p-"):
            r = people[pid]
            r.person_id = pid
            if flag.check not in r.checks:
                r.checks.append(flag.check)
                r.score += 2
    return sorted(people.values(), key=lambda r: (-(len(r.schemes) + len(r.checks)), -r.score))
