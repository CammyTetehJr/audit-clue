"""Every ledger detector fires on its tell and stays quiet on the look-alike next to it."""

from auditclue.detectors import journals, payables, people, reporting


def named(leads):
    return {pid for lead in leads for pid in lead.people}


def about(leads):
    return " | ".join(lead.why for lead in leads)


def test_stock_counts_that_only_find_more(book):
    leads = reporting.stock_count_gains(book.con)
    assert named(leads) == {"p-00010"}  # the other approver's counts go both ways


def test_services_carried_as_assets_but_not_own_labour(book):
    leads = reporting.services_capitalised(book.con)
    assert named(leads) == {"p-00020"}  # own labour is allowed and a reversed transfer was corrected


def test_sales_without_shipment_only_outside_finance(book):
    leads = reporting.sales_without_shipment(book.con)
    assert named(leads) == {"p-00030"}  # billing keying sales is normal; the other rep's sales shipped


def test_small_invoices_paid_at_once(book):
    leads = payables.small_invoices_paid_at_once(book.con)
    assert "Ostmark Actuators Inc" in about(leads) and "Zimgate" not in about(leads)
    assert leads[0].request[0] in book.ids["rush"]
    assert not named(leads)  # the clerk who keyed it is the trap, not the suspect


def test_rekeyed_invoice_paid_twice_unless_voided(book):
    leads = payables.rekeyed_invoice_paid_twice(book.con)
    assert "Paxbridge" in about(leads) and "Grenway" not in about(leads)


def test_wires_to_a_payee_on_no_list(book):
    leads = journals.wires_to_unlisted_payee(book.con)
    assert "Torham Capital" in about(leads) and "Paxbridge" not in about(leads)
    assert named(leads) == {"p-00050"}


def test_self_approval_only_outside_delegation(book):
    leads = journals.self_approved_outside_delegation(book.con)
    assert named(leads) == {"p-00060"}
    assert leads[0].request == [book.ids["self_approved"]]


def test_expense_claims_under_the_limit_request_the_nearest(book):
    leads = people.claims_under_second_approval(book.con)
    assert named(leads) == {"p-00070"}
    assert leads[0].request == [book.ids["nearest_claim"]]


def test_new_hire_paid_far_above_peers(book):
    leads = people.new_hire_overpaid(book.con)
    assert "Machine Operator 3" in about(leads) and "Machine Operator 4" not in about(leads)
