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
