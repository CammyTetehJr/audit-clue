"""Document checks: each returns flags for one tell learned on Practice (see docs/patterns.md)."""

import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import partial

from .documents import load_all
from .evidence import extract_messages, messages_in, rare_messages

log = logging.getLogger(__name__)
NONE = ("None recorded", "-", "", None)
PARTY_ID = re.compile(r"\(((?:p|supplier|customer)-\d+)\)")
MONEY = re.compile(r"USD\s*([\d,]+\.\d{2})")


@dataclass(frozen=True)
class Flag:
    check: str
    person: str  # "Name (p-00000)" when the document names who did it
    subject: str  # the record the flag is about: supplier-, p- or an account
    detail: str
    document_id: str
    ref: str  # the document's reference, usually the entry number digits


def party_id(text):
    match = PARTY_ID.search(text or "")
    return match.group(1) if match else None


def money(text):
    match = MONEY.search(text or "")
    return float(match.group(1).replace(",", "")) if match else None


def number(text):
    try:
        return float((text or "").replace(",", ""))
    except ValueError:
        return None


def _holders(docs):
    holders = {}
    for d in docs:
        if d.doc_type == "account_holder":
            holders[d.ref] = d.value("Account holder")
        elif d.doc_type == "payee_setup":
            holders.setdefault(d.ref, d.value("Payee name as keyed"))
    return holders


def price_above_standard(docs, standard_cost):
    flags = []
    for d in docs:
        if d.doc_type != "purchase_order":
            continue
        for line in d.table("Item", "Unit price"):
            std = standard_cost.get(line["Item"])
            price = float(line["Unit price"].replace(",", ""))
            if std and price > std * 1.001:
                flags.append(Flag("price_above_standard", d.value("Requested by"), d.value("Supplier"),
                                  f"{d.value('Order date')} {line['Item']} at {price} vs standard {std}", d.document_id, d.ref))
    return flags


def self_accepted_goods(docs):
    # Services have no stores log, so only goods receipts count.
    requester = {d.value("No."): d.value("Requested by") for d in docs if d.doc_type == "purchase_order"}
    flags = []
    for d in docs:
        if d.doc_type != "goods_receipt" or d.value("Category") != "goods":
            continue
        po, accepted_by = d.value("Purchase order"), d.value("Accepted by")
        if not d.table("Stores log entry", "Logged by") and accepted_by == requester.get(po):
            flags.append(Flag("self_accepted_goods", accepted_by, d.value("Supplier"),
                              f"{po} accepted by the requester, no stores log", d.document_id, d.ref))
    return flags


def supplier_paid_to_other_holder(docs):
    holders = _holders(docs)
    flags = []
    for d in docs:
        if d.doc_type != "payment_instruction":
            continue
        supplier, account = d.value("Supplier") or "", d.value("Beneficiary account")
        name = PARTY_ID.sub("", supplier).strip()
        holder = holders.get(account)
        if holder and holder != name:
            flags.append(Flag("paid_to_other_holder", "", party_id(supplier), f"{name} paid into {account} held by {holder}",
                              d.document_id, d.ref))
    return flags


def salary_paid_to_other_holder(docs):
    holders = _holders(docs)
    flags = []
    for d in docs:
        if d.doc_type != "payslip":
            continue
        employee, account = d.value("Employee"), d.value("Paid to account")
        holder = holders.get(account)
        if holder and holder != employee:
            held_by = "an account with no payee name on file" if holder.lower().startswith("name as keyed") else f"{account} held by {holder}"
            flags.append(Flag("salary_to_other_holder", "", d.value("Person ID"), f"{employee} paid into {held_by}",
                              d.document_id, d.ref))
    return flags


def claim_exceeds_receipts(docs):
    receipts = defaultdict(list)
    for d in docs:
        if d.doc_type == "expense_receipt":
            receipts[d.ref.split(".")[0]].append(d)
    flags = []
    for d in docs:
        if d.doc_type != "claim_form" or not receipts.get(d.ref):
            continue
        totals = [money(r.text) for r in receipts[d.ref]]
        claimed = money(d.value("Total claimed")) or money(d.text.split("Total claimed")[-1])
        if None in totals or claimed is None:
            continue  # image receipts are not read yet
        claimed -= _allowances(d)
        if claimed > sum(totals) + 0.01:
            claimant = f"{d.value('Claimant')} ({d.value('Person ID')})"
            flags.append(Flag("claim_exceeds_receipts", claimant, d.value("Person ID"),
                              f"{d.value('Claim')} claimed {claimed:,.2f} against receipts of {sum(totals):,.2f}", d.document_id, d.ref))
    return flags


def _allowances(claim_form):
    # Lines the travel policy pays without a receipt are not owed one.
    return sum(float(row["Claimed"].replace(",", "")) for row in claim_form.table("Line", "Category")
               if "no receipt required" in row.get("Note", "").lower())


def bank_detail_changes(docs):
    return [Flag("bank_detail_change", row["Changed by"], row["Record"],
                 f"{row['Changed at']} {row['Field']} {row['Old value']} -> {row['New value']}", d.document_id, d.ref)
            for d in docs if d.doc_type == "entry_change_history"
            for row in d.table("Changed at", "Changed by")
            if row.get("Field") in ("bank_notice", "payroll_bank_ref", "remittance_account")]


def manual_overrides(docs):
    labels = ("Duplicate check overridden by", "Billing release overridden by", "Beneficiary account keyed manually by",
              "Account entered on that payment by")
    return [Flag("override", d.value(label), d.ref, label, d.document_id, d.ref)
            for d in docs for label in labels if d.value(label) not in NONE]


def payment_redirected(docs):
    # A supplier payment whose bank account was changed on the payment itself, to an account set up for someone else.
    holders, supplier = _holders(docs), {d.ref: d.value("Supplier") for d in docs if d.doc_type == "ap_voucher"}
    flags = []
    for d in docs:
        if d.doc_type != "entry_change_history":
            continue
        for row in d.table("Changed at", "Changed by"):
            if row.get("Field") != "bank_ref" or row["Changed by"] in NONE:
                continue
            name = (supplier.get(d.ref) or "").rsplit(" (", 1)[0]
            holder = holders.get(row["New value"])
            if holder and name and holder != name:
                flags.append(Flag("payment_redirected", row["Changed by"], row["Record"],
                                  f"{row['Changed at']} payment {row['Record']} to {name} moved from {row['Old value']} to "
                                  f"{row['New value']}, set up for {holder}", d.document_id, d.ref))
    return flags


def payee_without_address(docs):
    return [Flag("payee_without_address", "", d.ref, d.value("Payee name as keyed") or "", d.document_id, d.ref)
            for d in docs if d.doc_type == "payee_setup" and d.value("Address as keyed") in NONE]


def approval_recorded_by_other(docs):
    # Someone recorded an approval in another person's name.
    flags = []
    for d in docs:
        if d.doc_type != "journal_voucher":
            continue
        approved, recorded = d.value("Approved by"), d.value("Approval recorded by")
        if recorded not in NONE and approved not in NONE and recorded != approved:
            flags.append(Flag("approval_recorded_by_other", recorded, d.ref,
                              f"approval recorded as {approved} via {d.value('Approval route')}", d.document_id, d.ref))
    return flags


def payee_at_employee_home(docs):
    # A payee set up with an employee's home address, where the payee is not that employee.
    homes = {}
    for d in docs:
        if d.doc_type == "personnel_file":
            homes[d.value("Home address")] = (d.value("Employee"), d.value("Person ID"), d.document_id)
    flags = []
    for d in docs:
        if d.doc_type != "payee_setup":
            continue
        payee, address = d.value("Payee name as keyed"), d.value("Address as keyed")
        if address in homes and homes[address][0] != payee:
            name, pid, personnel_doc = homes[address]
            flags.append(Flag("payee_at_employee_home", f"{name} ({pid})", payee,
                              f"{payee} (account {d.ref}) was set up with {name}'s home address {address}; personnel file {personnel_doc}",
                              d.document_id, d.ref))
    return flags


def created_records(docs):
    # Employee or supplier records and who created them, e.g. a ghost created by HR.
    return [Flag("record_created", row["Changed by"], row["Record"], row["Changed at"], d.document_id, d.ref)
            for d in docs if d.doc_type == "entry_change_history"
            for row in d.table("Changed at", "Changed by") if row.get("New value") == "created"]


COVERED_FIELDS = ("bank_notice", "payroll_bank_ref", "remittance_account", "dup_check", "approval", "record")  # other checks own these


def record_changes(docs):
    # A value amended after the fact, such as a counted quantity changed after the tally.
    return [Flag("record_changed", row["Changed by"], row["Record"],
                 f"{row['Changed at']} {row.get('Record type', '')} {row['Field']} {row['Old value']} -> {row['New value']}", d.document_id, d.ref)
            for d in docs if d.doc_type == "entry_change_history"
            for row in d.table("Changed at", "Changed by")
            if row["Changed by"] not in NONE and row.get("Old value") not in NONE and row.get("Field") not in COVERED_FIELDS]


def count_outside_tolerance(docs, tolerance=0.02):
    # POL-STK: a line more than 2% off book needs a recount with both tallies kept.
    flags = []
    for d in docs:
        if d.doc_type != "stock_count_sheet":
            continue
        for row in d.table("Item", "Book quantity", "Counted quantity"):
            book, counted = number(row["Book quantity"]), number(row["Counted quantity"])
            if book and counted is not None and abs(counted - book) / book > tolerance:
                flags.append(Flag("count_outside_tolerance", d.value("Counted by"), d.ref,
                                  f"{row['Item']} book {book:,.0f} counted {counted:,.0f}", d.document_id, d.value("Adjustment journal")))
    return flags


def sales_released_without_shipment(docs):
    # POL-REV: goods are revenue on shipment; bill and hold only under a signed customer agreement.
    dispatched = {d.value("Sales order"): bool(d.table("Delivery note", "Shipped on")) for d in docs if d.doc_type == "dispatch_record"}
    contracted = {d.ref: bool(d.table("Reference", "Contract type")) for d in docs if d.doc_type == "contract_file"}
    flags = []
    for d in docs:
        released_by, order = d.value("Billing release overridden by"), d.value("Sales order")
        if d.doc_type != "sales_order" or released_by in NONE or dispatched.get(order) is not False:
            continue
        customer = party_id(d.value("Customer"))
        agreement = "under a customer agreement" if contracted.get(customer) else "with no customer agreement on file"
        flags.append(Flag("released_without_shipment", released_by, customer or "",
                          f"{order} for {d.value('Customer')} released for billing with nothing dispatched, {agreement}", d.document_id, d.ref))
    return flags


def count_amended_on_instruction(docs):
    # POL-STK: a counted quantity changed after the tally, to figures someone else sent the counter.
    messages = messages_in(docs)
    flags = []
    for d in docs:
        if d.doc_type != "entry_change_history":
            continue
        for row in d.table("Changed at", "Changed by"):
            if row.get("Field") != "counted_quantity" or row["Changed by"] in NONE:
                continue
            item, _, quantity = row["New value"].partition(": ")
            told = [m for m in messages if m.sender != row["Changed by"] and m.to == row["Changed by"]
                    and re.search(rf"{re.escape(item)}\D{{0,5}}{re.escape(quantity)}\b", m.body)]
            for m in told[:1]:
                flags.append(Flag("count_amended_on_instruction", m.sender, row["Changed by"],
                                  f"{item} count changed from {row['Old value'].partition(': ')[2]} to {quantity} by {row['Changed by']} "
                                  f"on figures {m.sender} sent on {m.sent}", m.document_id, d.ref))
    return flags


def capitalised_without_request(docs):
    # POL-CAP: costs reach property and equipment only under a capital request; services are expensed.
    flags = []
    for d in docs:
        purpose, reason = d.value("Purpose") or "", d.value("Reason") or ""
        if d.doc_type != "journal_voucher" or not purpose.startswith("Transfer to property and equipment"):
            continue
        request = re.search(r"Capital request (\S+)", reason)
        approved = d.value("Approved by")
        flags.append(Flag("capitalised_with_request" if request else "capitalised_without_request", d.value("Prepared by"),
                          approved or "", f"{purpose.split(' - ', 1)[-1]}, approved by {approved} via {d.value('Approval route')}"
                          + (f" under capital request {request.group(1).rstrip(':')}" if request else ", no capital request or asset number"),
                          d.document_id, d.ref))
    return flags


def bonus_met_on_credited_sales(docs):
    # A sales bonus that cleared its target only through invoices credited back after the period.
    flags = []
    for d in docs:
        if d.doc_type != "incentive_statement":
            continue
        for row in d.table("Period", "Target", "Booked", "Credited after the period"):
            target, booked, credited = (number(row[k]) for k in ("Target", "Booked", "Credited after the period"))
            if credited and booked >= target > booked - credited:
                flags.append(Flag("bonus_met_on_credited_sales", f"{d.value('Employee')} ({d.value('Person ID')})", row["Period"],
                                  f"{row['Period']}: booked {booked:,.2f} against a target of {target:,.2f}; {credited:,.2f} was credited "
                                  f"back after the period, leaving {booked - credited:,.2f}, below target", d.document_id, d.ref))
    return flags


def incentive_plans(docs):
    # A bonus that pays on the figure the scheme inflates is the motive.
    flags = []
    for d in docs:
        if d.doc_type not in ("bonus_plan_statement", "incentive_statement"):
            continue
        person = f"{d.value('Employee')} ({d.value('Person ID')})"
        for row in d.table("Period", "Target", "Payout"):
            columns = list(row)
            measure = columns[columns.index("Target") + 1]  # the figure the plan pays on follows its target
            credited = f", credited after the period {row['Credited after the period']}" if row.get("Credited after the period") not in NONE else ""
            flags.append(Flag("incentive_plan", person, row.get("Plan") or d.doc_type,
                              f"{row.get('Plan') or 'Incentive'} {row['Period']}: target {row['Target']}, {measure.lower()} {row[measure]}, "
                              f"payout {row['Payout']}{credited}", d.document_id, d.ref))
    return flags


# What the checks and rules rely on in each document type: labels, and tables as tuples of column headers.
READS = {
    "account_holder": ["Account holder"],
    "bonus_plan_statement": ["Employee", "Person ID", ("Period", "Target", "Payout")],
    "claim_form": ["Total claimed", "Person ID", ("Line", "Category")],
    "contract_file": [("Reference", "Contract type")],
    "dispatch_record": ["Sales order", ("Delivery note", "Shipped on")],
    "entry_change_history": [("Changed at", "Changed by")],
    "entry_correspondence": ["Messages found"],
    "expense_receipt": [],
    "goods_receipt": ["Purchase order", "Accepted by", "Category", "Supplier"],
    "incentive_statement": ["Employee", "Person ID", ("Period", "Target", "Payout")],
    "journal_voucher": ["Approved by", "Approval recorded by"],
    "payee_setup": ["Payee name as keyed", "Address as keyed"],
    "payment_instruction": ["Beneficiary account", "Supplier"],
    "payslip": ["Employee", "Person ID", "Paid to account"],
    "personnel_file": ["Employee", "Person ID", "Home address"],
    "purchase_order": ["No.", "Requested by", "Supplier", ("Item", "Unit price")],
    "registry_extract": [],
    "sales_order": ["Sales order", "Customer"],
    "stock_count_sheet": ["Counted by", "Adjustment journal", ("Item", "Book quantity", "Counted quantity")],
    "vendor_master": [("Supplier ID", "Remittance account")],
    "wire_instruction": ["Beneficiary account"],
}


def coverage(docs):
    # Documents no check reads, and fields a check relies on that a document no longer has: a silent miss made visible.
    flags, unread, missing = [], defaultdict(list), defaultdict(list)
    for d in docs:
        if d.doc_type not in READS:
            unread[d.doc_type].append(d)
            continue
        for field in READS[d.doc_type]:
            found = any(all(h in row for h in field) for row in d.rows) if isinstance(field, tuple) else d.value(field) is not None
            if not found and d.path.suffix != ".pdf":
                missing[d.doc_type, " / ".join(field) if isinstance(field, tuple) else field].append(d)
        if d.doc_type == "entry_correspondence" and (number(d.value("Messages found")) or 0) > 0 and not messages_in([d]):
            missing[d.doc_type, "messages (none could be read)"].append(d)
    for doc_type, held in sorted(unread.items()):
        flags.append(Flag("document_unread", "", doc_type, f"{len(held)} held, no check reads this type", held[0].document_id, held[0].ref))
    for (doc_type, field), held in sorted(missing.items()):
        total = sum(d.doc_type == doc_type for d in docs)
        flags.append(Flag("document_shape_changed", "", doc_type, f"{field} not found in {len(held)} of {total}", held[0].document_id, held[0].ref))
    return flags


def unusual_messages(docs_dir):
    return [Flag("rare_message", m.sender, m.to, f"{m.sent} {m.subject}: {m.body}", m.document_id, "")
            for m in rare_messages(extract_messages(docs_dir))]


DOCUMENT_CHECKS = [self_accepted_goods, supplier_paid_to_other_holder, salary_paid_to_other_holder, claim_exceeds_receipts,
                   bank_detail_changes, manual_overrides, payee_without_address, approval_recorded_by_other,
                   payee_at_employee_home, created_records, record_changes, count_outside_tolerance,
                   sales_released_without_shipment, count_amended_on_instruction, capitalised_without_request, bonus_met_on_credited_sales, payment_redirected, incentive_plans, coverage]


def run_all(docs_dir, standard_cost):
    docs = load_all(docs_dir)
    checks = [partial(price_above_standard, docs, standard_cost), *(partial(c, docs) for c in DOCUMENT_CHECKS),
              partial(unusual_messages, docs_dir)]
    flags = []
    for check in checks:
        try:
            flags += check()
        except Exception as e:  # a document in a shape we have not seen must not stop the other checks
            log.exception("check %s failed", check.func.__name__)
            flags.append(Flag("check_failed", "", check.func.__name__, f"{type(e).__name__}: {e}", "", ""))
    return flags
