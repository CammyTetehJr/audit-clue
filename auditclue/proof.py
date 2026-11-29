"""What each scheme needs to be proven, and which flag or ledger fact proves each element."""

import re

CHECKLISTS = {
    "payee_at_own_address": [
        ("Payee was set up with their home address", "payee_at_employee_home"),
        ("Recorded an approval in another person's name", "approval_recorded_by_other"),
        ("Payments to that payee they prepared, approved or ordered", "ledger"),
    ],
    "supplier_payments_redirected": [
        ("Changed the supplier's bank details", "bank_detail_change"),
        ("Supplier payments went to an account held by someone else", "paid_to_other_holder"),
        ("Supplier entries paid after the change", "ledger"),
    ],
    "ghost_employees": [
        ("Created the employee record", "record_created"),
        ("Salary paid into an account held by someone else", "salary_to_other_holder"),
        ("Payroll entries for the employee", "ledger"),
    ],
    "inflated_expenses": [
        ("A claim exceeds its receipts", "claim_exceeds_receipts"),
        ("Accounts payable queried the difference", "rare_message:receipt total differs"),
        ("Claims cluster just under the second-approval limit", "ledger"),
    ],
    "self_approved_payments": [
        ("Prepared and approved own payments with no delegation covering the date", "ledger"),
        ("Payee has no address on file", "payee_without_address"),
    ],
    "fake_deliveries": [
        ("Accepted goods they ordered themselves, with no stores log", "self_accepted_goods"),
        ("Pressed for payment or said they signed the receipts", "rare_message:prioritise|signed the receipts"),
    ],
    "sales_without_shipment": [
        ("Released goods for billing with nothing dispatched and no customer agreement", "released_without_shipment"),
        ("The bonus cleared its target only through invoices credited back after the period", "bonus_met_on_credited_sales"),
        ("Paid a bonus on the sales booked", "incentive_plan"),
        ("The sales entries", "ledger"),
    ],
    "services_capitalised": [
        ("Moved service charges into property and equipment with no capital request, approving it themselves", "capitalised_without_request"),
        ("Paid a bonus on profit before depreciation", "incentive_plan"),
        ("The transfer journals", "ledger"),
    ],
    "stock_counted_up": [
        ("Had stock counts changed after the tally to figures they sent", "count_amended_on_instruction"),
        ("Paid a bonus on the stock count result", "incentive_plan"),
        ("The stock count adjustments", "ledger"),
    ],
}


def checklist(case, flags):
    # flags: every flag whose document is cited by the case, or that names the person.
    by_check = {}
    for f in flags:
        by_check.setdefault(f["check"], []).append(f)
    items = []
    for label, spec in CHECKLISTS.get(case["scheme"], []):
        check, _, pattern = spec.partition(":")  # "rare_message:<regex>" keeps only messages saying that
        if check == "ledger":
            items.append({"label": label, "met": bool(case["entries"]), "evidence": [], "entries": case["entries"][:5]})
        else:
            hits = [h for h in by_check.get(check, []) if not pattern or re.search(pattern, h["detail"], re.I)]
            items.append({"label": label, "met": bool(hits), "evidence": list(dict.fromkeys(h["document_id"] for h in hits)), "entries": []})
    return items
