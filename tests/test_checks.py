"""Document checks on small fixture documents, including the look-alikes that once produced wrong accusations."""

import pytest

from auditclue import checks
from auditclue.documents import load_all


def labels(**fields):
    return "<table>" + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in fields.items()) + "</table>"


def table(header, *rows):
    cells = lambda row, tag: "".join(f"<{tag}>{c}</{tag}>" for c in row)
    return f"<table><tr>{cells(header, 'th')}</tr>" + "".join(f"<tr>{cells(r, 'td')}</tr>" for r in rows) + "</table>"


@pytest.fixture
def docs(tmp_path):
    def write(doc_type, ref, body, ext="html"):
        n = len(list(tmp_path.iterdir()))
        (tmp_path / f"doc-{n:04x}__{doc_type}-{ref}.{ext}").write_text(body)
    write.folder = tmp_path
    write.load = lambda: load_all(tmp_path)
    return write


def test_claim_above_receipts_is_flagged(docs):
    docs("claim_form", "101", labels(Claim="EC-5633", Claimant="Emil K. Merwood", **{"Person ID": "p-00339", "Total claimed": "USD 499.20"})
         + table(["Line", "Category", "Merchant", "Claimed", "Note"], ["1", "Meals", "Harbour Grill", "499.20", "-"]))
    docs("expense_receipt", "101.1", "<p>Harbour Grill</p><p>Total USD 395.63</p>")
    flags = checks.claim_exceeds_receipts(docs.load())
    assert [f.person for f in flags] == ["Emil K. Merwood (p-00339)"]


def test_travel_allowance_needs_no_receipt(docs):
    # Robin P. Fenfield: 327.00 allowance "no receipt required" plus a 162.52 cab with its receipt.
    docs("claim_form", "38144", labels(Claim="EC-6999", Claimant="Robin P. Fenfield", **{"Person ID": "p-00255", "Total claimed": "USD 489.52"})
         + table(["Line", "Category", "Merchant", "Claimed", "Note"],
                 ["1", "Travel", "Daily travel allowance", "327.00", "allowance per travel policy; no receipt required"],
                 ["2", "Travel", "Metro Cab", "162.52", "-"]))
    docs("expense_receipt", "38144.1", "<p>Metro Cab</p><p>Total USD 162.52</p>")
    assert checks.claim_exceeds_receipts(docs.load()) == []


def test_goods_accepted_by_the_requester_without_stores_log(docs):
    docs("purchase_order", "1", labels(**{"No.": "PO-62221", "Requested by": "Nora S. Keston (p-00105)"}))
    docs("goods_receipt", "1", labels(**{"Purchase order": "PO-62221", "Accepted by": "Nora S. Keston (p-00105)",
                                         "Category": "goods", "Supplier": "Ostmark Actuators Inc"}))
    docs("purchase_order", "2", labels(**{"No.": "PO-62222", "Requested by": "Hugo B. Thornwick (p-00200)"}))
    docs("goods_receipt", "2", labels(**{"Purchase order": "PO-62222", "Accepted by": "Hugo B. Thornwick (p-00200)",
                                         "Category": "services", "Supplier": "Ostmark Cleaning LLC"}))
    flags = checks.self_accepted_goods(docs.load())
    assert [f.person for f in flags] == ["Nora S. Keston (p-00105)"]  # services have no stores log


def test_payee_at_an_employee_home(docs):
    docs("personnel_file", "p-00326", labels(Employee="Cyrus C. Halworth", **{"Person ID": "p-00326", "Home address": "3268 Weaver Lane; Dunmore"}))
    docs("payee_setup", "ACCT-314404213645", labels(**{"Payee name as keyed": "Jorbrook Architects", "Address as keyed": "3268 Weaver Lane; Dunmore"}))
    docs("payee_setup", "ACCT-1", labels(**{"Payee name as keyed": "Cyrus C. Halworth", "Address as keyed": "3268 Weaver Lane; Dunmore"}))
    flags = checks.payee_at_employee_home(docs.load())
    assert [(f.person, f.subject) for f in flags] == [("Cyrus C. Halworth (p-00326)", "Jorbrook Architects")]


def test_approval_recorded_in_another_name(docs):
    voucher = "Record,Journal voucher\nApproved by,{approved}\nApproval route,{route}\nApproval recorded by,{recorded}\n"
    docs("journal_voucher", "1231", voucher.format(approved="Kofi D. Mercombe (p-00197)", route="override", recorded="Cyrus C. Halworth (p-00326)"), "csv")
    docs("journal_voucher", "1232", voucher.format(approved="Kofi D. Mercombe (p-00197)", route="workflow", recorded="None recorded"), "csv")
    flags = checks.approval_recorded_by_other(docs.load())
    assert [f.person for f in flags] == ["Cyrus C. Halworth (p-00326)"]


def test_amended_values_but_not_creations_or_covered_fields(docs):
    history = ("Record,Change history\n\nChanged at,Changed by,Record,Record type,Field,Old value,New value\n"
               "2025-08-01 11:45,Laura E. Winwood (p-00167),GJ-2025-0023939,sales,release_hold,awaiting shipment,released\n"
               "2025-09-02 14:41,Morgan T. Fairbrook (p-00156),supplier-00066,vendors,record,-,created\n"
               "2025-02-04 10:00,Callum E. Northwood (p-00019),supplier-00012,vendors,bank_notice,ACCT-1,ACCT-2\n")
    docs("entry_change_history", "23939", history, "csv")
    flags = checks.record_changes(docs.load())
    assert [(f.person, f.detail.split()[-3]) for f in flags] == [("Laura E. Winwood (p-00167)", "shipment")]


def test_count_lines_outside_tolerance(docs):
    docs("stock_count_sheet", "SC-2025-Q4-SITE-07", labels(**{"Counted by": "Dana H. Radton (p-00192)", "Adjustment journal": "GJ-2025-0041828"})
         + table(["Item", "Description", "Book quantity", "Counted quantity"],
                 ["S00121-04", "Roller bearing", "2494", "2450"],   # 1.8%, written off without recount
                 ["S00073-05", "Battery cell pack", "1000", "1100"]))  # 10%, needs a recount
    flags = checks.count_outside_tolerance(docs.load())
    assert [f.detail for f in flags] == ["S00073-05 book 1,000 counted 1,100"]


def test_a_failing_check_does_not_stop_the_others(docs, monkeypatch):
    def broken(_docs):
        raise KeyError("Field we have never seen")
    monkeypatch.setattr(checks, "DOCUMENT_CHECKS", [broken, checks.self_accepted_goods])
    docs("purchase_order", "1", labels(**{"No.": "PO-1", "Requested by": "Nora S. Keston (p-00105)"}))
    docs("goods_receipt", "1", labels(**{"Purchase order": "PO-1", "Accepted by": "Nora S. Keston (p-00105)", "Category": "goods"}))
    flags = checks.run_all(docs.folder, {})
    assert {f.check for f in flags} == {"check_failed", "self_accepted_goods"}


def test_a_damaged_file_is_skipped(docs):
    docs("purchase_order", "1", labels(**{"No.": "PO-1"}))
    docs("claim_form", "2", "%PDF-1.7 not really a pdf", "pdf")
    assert [d.doc_type for d in docs.load()] == ["purchase_order"]


def mail(*messages):
    # Final layout: every field labelled.
    return labels(**{"Messages found": len(messages)}) + "".join(f"<p>From:</p><p>{s}</p><p>Sent:</p><p>{t}</p><p>To:</p><p>{to}</p><p>Subject:</p><p>{subj}</p><p>{body}</p>"
                   for s, t, to, subj, body in messages)


def release(docs, ref, order, customer, shipped=False, contract=False, by="Iris M. Penhale (p-00410)"):
    docs("sales_order", ref, labels(**{"Sales order": order, "Customer": f"Talvik Mining LLC ({customer})",
                                       "Billing release overridden by": by}))
    docs("dispatch_record", ref, f"Sales order,{order}\n\nDelivery note,Shipped on,Carrier\n"
         + ("DN-1,2025-12-30,Fastline\n" if shipped else "None recorded,-,-\n"), ext="csv")
    docs("contract_file", customer, table(["Reference", "Contract type", "Signed on"],
                                          ["CT-1", "bill and hold", "2025-11-01"] if contract else ["None recorded", "-", "-"]))


def test_sale_released_with_nothing_shipped_and_no_agreement(docs):
    release(docs, "501", "SO-1", "customer-000009")
    flags = checks.sales_released_without_shipment(docs.load())
    assert [(f.person, f.subject) for f in flags] == [("Iris M. Penhale (p-00410)", "customer-000009")]
    assert "no customer agreement" in flags[0].detail


def test_shipped_sale_is_not_flagged(docs):
    release(docs, "502", "SO-2", "customer-000009", shipped=True)
    assert checks.sales_released_without_shipment(docs.load()) == []


def test_bill_and_hold_under_agreement_is_marked(docs):
    release(docs, "503", "SO-3", "customer-000009", contract=True)
    assert "under a customer agreement" in checks.sales_released_without_shipment(docs.load())[0].detail


def count_change(docs, ref, new, sender="Mara T. Ellwood (p-00700)"):
    docs("entry_change_history", ref, "Changed at,Changed by,Record,Record type,Field,Old value,New value\n"
         f"2025-12-31 09:00,Ivo K. Dashley (p-00701),GJ-2025-0000{ref},stock_counts,counted_quantity,S00100-01: 400,S00100-01: {new}\n", ext="csv")
    docs("entry_correspondence", ref, mail((sender, "2025-12-31 08:30", "Ivo K. Dashley (p-00701)", "Count",
                                            "Please enter the hall totals: S00100-01 800. I will attach the sheet.")))


def test_count_changed_to_figures_someone_else_sent(docs):
    count_change(docs, "601", "800")
    flags = checks.count_amended_on_instruction(docs.load())
    assert [(f.person, f.subject) for f in flags] == [("Mara T. Ellwood (p-00700)", "Ivo K. Dashley (p-00701)")]


def test_count_changed_to_other_figures_is_not_flagged(docs):
    count_change(docs, "602", "412")  # a recount of the counter's own, not the figure in the mail
    assert checks.count_amended_on_instruction(docs.load()) == []


def test_counter_writing_to_themselves_is_not_an_instruction(docs):
    count_change(docs, "603", "800", sender="Ivo K. Dashley (p-00701)")
    assert checks.count_amended_on_instruction(docs.load()) == []


def test_incentive_plan_reports_the_figure_it_pays_on(docs):
    docs("bonus_plan_statement", "p-00700", "Employee,Mara T. Ellwood\nPerson ID,p-00700\n\n"
         "Plan,Period,Target,Site's net stock count variance for the period,Payout,Paid in\n"
         "Site stock result plan,2025,50000.00,190000.00,5000.00,None recorded\n", ext="csv")
    [flag] = checks.incentive_plans(docs.load())
    assert flag.person == "Mara T. Ellwood (p-00700)" and "variance for the period 190000.00" in flag.detail


def test_coverage_names_document_types_no_check_reads(docs):
    docs("asset_register", "701", labels(Asset="FA-1"))
    [flag] = checks.coverage(docs.load())
    assert (flag.check, flag.subject) == ("document_unread", "asset_register")


def test_coverage_warns_when_a_field_a_check_relies_on_is_missing(docs):
    docs("goods_receipt", "702", labels(**{"Purchase order": "PO-1", "Received by": "Lena O. Farrow (p-00800)", "Category": "goods", "Supplier": "Ardent Gears Co"}))
    [flag] = checks.coverage(docs.load())
    assert (flag.check, flag.subject) == ("document_shape_changed", "goods_receipt") and "Accepted by" in flag.detail


def test_coverage_warns_when_mail_is_found_but_cannot_be_read(docs):
    docs("entry_correspondence", "703", labels(**{"Messages found": "2"}) + "<p>Sender: someone</p><p>Body in a new layout</p>")
    [flag] = checks.coverage(docs.load())
    assert flag.check == "document_shape_changed" and "messages" in flag.detail


def test_coverage_is_quiet_on_documents_it_can_read(docs):
    count_change(docs, "704", "800")
    release(docs, "705", "SO-5", "customer-000009")
    assert checks.coverage(docs.load()) == []


def transfer(docs, ref, prepared, approved, route, reason):
    docs("journal_voucher", ref, f"Purpose,Transfer to property and equipment - Kelso Freight Co freight charges 2025-Q1\nReason,{reason}\n"
         f"Prepared by,{prepared}\nApproved by,{approved}\nApproval route,{route}\nApproval recorded by,{approved}\n", ext="csv")


def test_transfer_with_no_capital_request_is_flagged(docs):
    transfer(docs, "801", "Ines B. Corrow (p-00900)", "Ines B. Corrow (p-00900)", "override", "Transfer to property and equipment")
    [flag] = checks.capitalised_without_request(docs.load())
    assert (flag.check, flag.person) == ("capitalised_without_request", "Ines B. Corrow (p-00900)")


def test_transfer_under_a_capital_request_is_marked(docs):
    transfer(docs, "802", "Ines B. Corrow (p-00900)", "Owen R. Halsey (p-00901)", "workflow", "Capital request CX-1 (press line): installation")
    [flag] = checks.capitalised_without_request(docs.load())
    assert flag.check == "capitalised_with_request" and "CX-1" in flag.detail


def incentive(docs, booked, credited, target="1000000.00"):
    docs("incentive_statement", "p-00410", "Employee,Iris M. Penhale\nPerson ID,p-00410\n\n"
         "Period,Prior year booked,Target,Booked,Payout,Paid in,Credited after the period\n"
         f"2025-Q4,900000.00,{target},{booked},40000.00,2026-01,{credited}\n", ext="csv")


def test_bonus_met_only_on_sales_credited_back(docs):
    incentive(docs, "1050000.00", "120000.00")
    [flag] = checks.bonus_met_on_credited_sales(docs.load())
    assert flag.person == "Iris M. Penhale (p-00410)" and "below target" in flag.detail


def test_bonus_still_met_after_credits_is_not_flagged(docs):
    incentive(docs, "1300000.00", "120000.00")
    assert checks.bonus_met_on_credited_sales(docs.load()) == []


def test_nothing_credited_back_is_not_flagged(docs):
    incentive(docs, "1050000.00", "0.00")
    assert checks.bonus_met_on_credited_sales(docs.load()) == []


def redirect(docs, ref, holder):
    docs("ap_voucher", ref, labels(Supplier="Kelso Freight Co (supplier-00031)", **{"Duplicate check overridden by": "Lior B. Haskett (p-00950)"}))
    docs("entry_change_history", ref, "Changed at,Changed by,Record,Record type,Field,Old value,New value\n"
         "2025-10-23 11:17,Lior B. Haskett (p-00950),GJ-2025-0009001,payments,bank_ref,ACCT-1,ACCT-2\n", ext="csv")
    docs("payee_setup", "ACCT-2", labels(**{"Payee name as keyed": holder, "Address as keyed": "8 Mill Row; Dunmore"}))


def test_payment_moved_to_an_account_set_up_for_someone_else(docs):
    redirect(docs, "901", "Rhea P. Collet")
    [flag] = checks.payment_redirected(docs.load())
    assert (flag.person, flag.subject) == ("Lior B. Haskett (p-00950)", "GJ-2025-0009001") and "Rhea P. Collet" in flag.detail


def test_payment_moved_to_the_suppliers_own_new_account_is_not_flagged(docs):
    redirect(docs, "902", "Kelso Freight Co")
    assert checks.payment_redirected(docs.load()) == []
