"""Which entries get requested: breadth first across people and schemes, within budget, never twice."""

from auditclue.detectors.base import Lead
from auditclue.planner import breadth_first, follow_ups, plan


def lead(scheme, entry, score, person=None):
    return Lead(scheme, f"{scheme} {entry}", [entry], score, [entry], [person] if person else [])


def test_one_person_cannot_eat_the_budget():
    # Kofi's many wire leads must not push Cyrus's single lead out of a small budget.
    leads = [lead("wires", f"GJ-K{i}", 3.0, "p-kofi") for i in range(18)] + [lead("wires", "GJ-C", 2.7, "p-cyrus")]
    assert [r.entry for r in plan(leads, set(), 2)] == ["GJ-K0", "GJ-C"]


def test_every_scheme_before_any_second_lead():
    leads = [lead("ghost", f"GJ-G{i}", 4.0) for i in range(5)] + [lead("stock", "GJ-S", 3.0, "p-1"), lead("sales", "GJ-X", 2.0, "p-2")]
    first_three = [r.scheme for r in plan(leads, set(), 3)]
    assert sorted(first_three) == ["ghost", "sales", "stock"]


def test_breadth_first_keeps_every_lead():
    leads = [lead("a", f"GJ-{i}", float(i), f"p-{i % 2}") for i in range(6)]
    assert sorted(l.request[0] for l in breadth_first(leads)) == sorted(l.request[0] for l in leads)


def test_budget_zero_requests_nothing():
    assert plan([lead("a", "GJ-1", 5.0, "p-1")], set(), 0) == []


def test_never_requests_what_is_held():
    leads = [lead("a", "GJ-1", 5.0, "p-1"), lead("b", "GJ-2", 4.0, "p-2")]
    assert [r.entry for r in plan(leads, {"GJ-1"}, 5)] == ["GJ-2"]


def test_follow_up_requests_a_payroll_entry_for_the_personnel_file(book):
    requests = follow_ups(book.con, ["p-00083"], set(), budget=5)
    assert len(requests) == 1 and requests[0].scheme == "follow_up"
    assert follow_ups(book.con, ["p-00083"], {requests[0].entry}, budget=5) == []  # already held
    assert follow_ups(book.con, ["p-00083"], set(), budget=0) == []


def test_people_several_schemes_point_at_come_first():
    # A lone expense lead scores higher, but someone named by two independent schemes is the better first unit.
    leads = [lead("claims", "GJ-E", 3.0, "p-lone"), lead("stock", "GJ-S", 2.0, "p-both"), lead("wires", "GJ-W", 1.0, "p-both")]
    assert [r.entry for r in plan(leads, set(), 1)] == ["GJ-S"]
