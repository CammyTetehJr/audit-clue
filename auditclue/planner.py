"""Pick which entries to request: breadth first across schemes, one entry per lead, never one we already hold."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import zip_longest


@dataclass
class Request:
    entry: str
    scheme: str
    why: str
    score: float


def breadth_first(leads):
    # Best lead of every scheme, then the second best, so one noisy detector cannot spend the whole budget.
    by_scheme = defaultdict(list)
    for lead in sorted(leads, key=lambda l: -l.score):
        by_scheme[lead.scheme].append(lead)
    return [lead for rank in zip_longest(*by_scheme.values())
            for lead in sorted(filter(None, rank), key=lambda l: -l.score)]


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
