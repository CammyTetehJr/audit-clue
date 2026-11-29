"""Accusations cite the ledger pattern behind a case: free to cite, and one entry in the scheme is enough."""

from auditclue import cases, checks
from auditclue.cases import Case, _pattern_entries
from auditclue.detectors.base import Lead
from test_checks import count_change, docs, incentive, labels, redirect, release, table, transfer  # noqa: F401 (docs is a fixture)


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


def build(book, folder, leads=()):
    flags = checks.run_all(folder, {})
    return cases.build(book.con, list(leads), flags, folder)


def test_sale_released_without_shipment_for_a_bonus_is_a_case(book, docs):
    release(docs, "501", "SO-1", "customer-000009")
    incentive(docs, "1050000.00", "120000.00")
    found, _ = build(book, docs.folder)
    assert [(c.person_id, c.scheme) for c in found] == [("p-00410", "sales_without_shipment")]
    assert len(found[0].document_ids) == 4  # release record, dispatch log, contract file, incentive statement


def test_bill_and_hold_nothing_credited_back_is_cleared(book, docs):
    # The customer kept and paid for the goods: no agreement on file, but no inflated bonus either.
    release(docs, "504", "SO-4", "customer-000009")
    found, cleared = build(book, docs.folder)
    assert found == [] and [c.subject for c in cleared] == ["p-00410"]


def test_transfer_reversed_after_the_query_is_cleared(book, docs):
    ref = book.ids["reversed_transfer"].split("-")[-1]
    transfer(docs, ref, "Rosa T. Halden (p-00022)", "Rosa T. Halden (p-00022)", "override", "Transfer to property and equipment")
    found, cleared = build(book, docs.folder)
    assert found == [] and "reversed by" in cleared[0].reason


def test_bill_and_hold_under_agreement_is_cleared(book, docs):
    release(docs, "503", "SO-3", "customer-000009", contract=True)
    found, cleared = build(book, docs.folder)
    assert found == [] and [c.subject for c in cleared] == ["p-00410"]


def test_whoever_sent_the_figures_is_the_case_and_the_counter_is_cleared(book, docs):
    count_change(docs, "601", "800")
    found, cleared = build(book, docs.folder)
    assert [(c.person_id, c.scheme) for c in found] == [("p-00700", "stock_counted_up")]
    assert [c.subject for c in cleared] == ["p-00701"]


def test_no_one_is_cleared_on_documents_not_yet_held(book, docs):
    lead = Lead("self_approval_outside_delegation", "approved own entries", ["GJ-2025-0000777"], 3.0, ["GJ-2025-0000777"], ["p-00300"])
    assert build(book, docs.folder, [lead]) == ([], [])


def test_self_approved_transfer_without_capital_request_is_a_case(book, docs):
    transfer(docs, "801", "Ines B. Corrow (p-00900)", "Ines B. Corrow (p-00900)", "override", "Transfer to property and equipment")
    found, _ = build(book, docs.folder)
    assert [(c.person_id, c.scheme) for c in found] == [("p-00900", "services_capitalised")]


def test_transfer_approved_by_someone_else_is_not_a_case(book, docs):
    transfer(docs, "803", "Ines B. Corrow (p-00900)", "Owen R. Halsey (p-00901)", "workflow", "Transfer to property and equipment")
    assert build(book, docs.folder) == ([], [])


def test_transfer_under_a_capital_request_is_cleared(book, docs):
    transfer(docs, "802", "Ines B. Corrow (p-00900)", "Owen R. Halsey (p-00901)", "workflow", "Capital request CX-1 (press line): installation")
    found, cleared = build(book, docs.folder)
    assert found == [] and [c.subject for c in cleared] == ["p-00900"]


def registry(docs, entity, officer):
    docs("registry_extract", "REG-1", labels(Entity=entity, **{"Registered address": "1 Quay Road; Dunmore"})
         + table(["Name", "Holding"], ["Ada P. Corran", "100 percent"]) + table(["Name", "Role"], [officer, "authorised signatory"]))


def test_rep_who_signs_for_the_customer_is_a_case_even_when_nothing_was_credited(book, docs):
    release(docs, "505", "SO-5", "customer-000009", by="Selma V. Hollins (p-00030)")
    registry(docs, "Talvik Mining LLC", "Selma V. Hollins")
    found, _ = build(book, docs.folder)
    assert [(c.person_id, c.scheme) for c in found] == [("p-00030", "sales_without_shipment")]
    assert "no disclosure" in found[0].reasons[0]


def test_officer_of_another_company_is_still_cleared(book, docs):
    release(docs, "506", "SO-6", "customer-000009", by="Selma V. Hollins (p-00030)")
    registry(docs, "Orlan Minerals Co", "Selma V. Hollins")
    found, cleared = build(book, docs.folder)
    assert found == [] and [c.subject for c in cleared] == ["p-00030"]


def test_redirected_payment_is_a_case_with_the_override(book, docs):
    redirect(docs, "901", "Rhea P. Collet")
    found, _ = build(book, docs.folder)
    assert [(c.person_id, c.scheme) for c in found] == [("p-00950", "supplier_payments_redirected")]
    assert any("overrode the duplicate check" in r for r in found[0].reasons)


def spouse_of_manager(docs, instructed):
    docs("personnel_file", "p-00960", labels(Employee="Mara V. Quill", **{"Person ID": "p-00960", "Home address": "8 Mill Row; Dunmore"})
         + table(["Contact", "Relationship", "Address"], ["Rhea P. Collet", "spouse", "8 Mill Row; Dunmore"]))
    if instructed:
        docs("entry_correspondence", "901", labels(**{"Messages found": 1}) + "<p>From:</p><p>Mara V. Quill (p-00960)</p><p>Sent:</p>"
             "<p>2025-10-01 09:00</p><p>To:</p><p>Lior B. Haskett (p-00950)</p><p>Subject:</p><p>Reissued invoice</p>"
             "<p>Please pay it to the account details I forwarded rather than the master record.</p>")


def test_redirect_to_a_managers_spouse_on_her_instruction_is_her_case(book, docs):
    redirect(docs, "901", "Rhea P. Collet")
    spouse_of_manager(docs, instructed=True)
    found, cleared = build(book, docs.folder)
    assert [(c.person_id, c.scheme) for c in found] == [("p-00960", "supplier_payments_redirected")]
    assert [c.subject for c in cleared] == ["p-00950"]  # the clerk acted on her written instruction


def test_redirect_to_a_relative_without_an_instruction_stays_with_the_clerk(book, docs):
    redirect(docs, "901", "Rhea P. Collet")
    spouse_of_manager(docs, instructed=False)
    found, _ = build(book, docs.folder)
    assert [(c.person_id, c.scheme) for c in found] == [("p-00950", "supplier_payments_redirected")]


def test_payment_to_an_account_the_supplier_announced_is_cleared(book, docs):
    redirect(docs, "901", "Kelso Factoring Bank")
    docs("vendor_change_history", "supplier-00031", "Supplier ID,supplier-00031\n\nEffective on,New remittance account,Reason given\n"
         "2025-08-06,ACCT-2,receivables assigned to a factoring bank; remit to assignee\n", ext="csv")
    found, cleared = build(book, docs.folder)
    assert found == [] and "factoring" in cleared[0].reason
