"""People ranked by independent tells: a document outweighs a ledger pattern, repeats of one scheme do not add up."""

from auditclue.checks import Flag
from auditclue.detectors.base import Lead
from auditclue.risk import rank


def flag(check, person):
    return Flag(check, person, "", "", "doc-1", "")


def test_independent_tells_rank_first():
    leads = [Lead("wires", "w", ["GJ-1"], 3.0, ["GJ-1"], ["p-00197"]) for _ in range(5)]  # one scheme, many leads
    leads.append(Lead("self_approval", "s", ["GJ-2"], 3.0, ["GJ-2"], ["p-00293"]))
    flags = [flag("payee_without_address", "Clara N. Merwell (p-00293)")]
    ranked = rank(leads, flags)
    assert [r.person_id for r in ranked] == ["p-00293", "p-00197"]
    assert ranked[1].schemes == ["wires"]


def test_document_tells_alone_still_rank():
    ranked = rank([], [flag("self_accepted_goods", "Nora S. Keston (p-00105)"), flag("payee_at_employee_home", "Nora S. Keston (p-00105)")])
    assert ranked[0].person_id == "p-00105" and len(ranked[0].checks) == 2


def test_flags_without_a_person_are_ignored():
    assert rank([], [flag("paid_to_other_holder", ""), flag("record_created", "Ostmark Actuators Inc (supplier-00007)")]) == []
