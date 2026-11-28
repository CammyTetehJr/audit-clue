"""Pick which entries to request: the strongest leads first, one entry each, never one we already hold."""

from dataclasses import dataclass


@dataclass
class Request:
    entry: str
    scheme: str
    why: str
    score: float


def plan(leads, held_entries, budget):
    chosen, seen = [], set(held_entries)
    for lead in leads:
        if len(chosen) >= budget:
            break
        if any(e in held_entries for e in lead.entries):  # already holding documents for this lead
            continue
        for entry in lead.request:
            if entry not in seen:
                seen.add(entry)
                chosen.append(Request(entry, lead.scheme, lead.why, lead.score))
    return chosen[:budget]
