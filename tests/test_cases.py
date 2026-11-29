"""Accusations cite the ledger pattern behind a case: free to cite, and one entry in the scheme is enough."""

from auditclue.cases import Case, _pattern_entries
from auditclue.detectors.base import Lead


def lead(scheme, entries, person=None):
    return Lead(scheme, scheme, entries, 1.0, entries[:1], [person] if person else [])


def test_cites_the_lead_that_shares_an_entry_even_when_it_names_nobody():
    case = Case("p-1", "Nora", "fake_deliveries", entries=["GJ-2"])
    pattern = lead("small_invoices_paid_at_once", ["GJ-1", "GJ-2", "GJ-3"])
    assert _pattern_entries(case, [pattern]) == ["GJ-1", "GJ-2", "GJ-3"]


def test_cites_other_leads_naming_the_person_after_the_linked_one():
    case = Case("p-1", "Nora", "fake_deliveries", entries=["GJ-2"])
    leads = [lead("claims", ["GJ-9"], "p-1"), lead("small_invoices_paid_at_once", ["GJ-2", "GJ-3"])]
    assert _pattern_entries(case, leads) == ["GJ-2", "GJ-3", "GJ-9"]


def test_leaves_out_leads_about_other_people():
    case = Case("p-1", "Nora", "fake_deliveries", entries=["GJ-2"])
    assert _pattern_entries(case, [lead("claims", ["GJ-7"], "p-2")]) == []
