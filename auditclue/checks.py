"""Document checks: each returns flags for one tell learned on Practice (see docs/patterns.md)."""

import re
from dataclasses import dataclass

from .documents import load_all
from .evidence import extract_messages, rare_messages

NONE = ("None recorded", "-", "", None)
PERSON = re.compile(r"^(.+?) \((p-\d+)\)$")


@dataclass(frozen=True)
class Flag:
    check: str
    person: str
    subject: str
    detail: str
    document_id: str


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
                                  f"{d.value('Order date')} {line['Item']} at {price} vs standard {std}", d.document_id))
    return flags


def self_accepted_goods(docs):
    # Services have no stores log, so only goods receipts count.
    requester = {d.value("No."): d.value("Requested by") for d in docs if d.doc_type == "purchase_order"}
    flags = []
    for d in docs:
        if d.doc_type != "goods_receipt" or d.value("Category") != "goods":
            continue
        po, accepted_by = d.value("Purchase order"), d.value("Accepted by")
        logged = d.table("Stores log entry", "Logged by")
        if not logged and accepted_by == requester.get(po):
            flags.append(Flag("self_accepted_goods", accepted_by, d.value("Supplier"), f"{po} accepted by requester, no stores log", d.document_id))
    return flags


def supplier_bank_changes(docs):
    flags = []
    for d in docs:
        if d.doc_type != "entry_change_history":
            continue
        for row in d.table("Changed at", "Changed by"):
            if row.get("Field") in ("bank_notice", "payroll_bank_ref", "remittance_account"):
                flags.append(Flag("bank_detail_change", row["Changed by"], row["Record"],
                                  f"{row['Changed at']} {row['Field']} {row['Old value']} -> {row['New value']}", d.document_id))
    return flags


def manual_overrides(docs):
    labels = ("Duplicate check overridden by", "Billing release overridden by", "Beneficiary account keyed manually by",
              "Account entered on that payment by")
    return [Flag("override", d.value(label), d.ref, label, d.document_id)
            for d in docs for label in labels if d.value(label) not in NONE]


def payee_without_address(docs):
    return [Flag("payee_without_address", "", d.value("Payee name as keyed"), d.ref, d.document_id)
            for d in docs if d.doc_type == "payee_setup" and d.value("Address as keyed") in NONE]


def created_records(docs):
    # Employee or supplier records and who created them, e.g. a ghost created by HR.
    return [Flag("record_created", row["Changed by"], row["Record"], row["Changed at"], d.document_id)
            for d in docs if d.doc_type == "entry_change_history"
            for row in d.table("Changed at", "Changed by") if row.get("New value") == "created"]


def unusual_messages(docs_dir):
    return [Flag("rare_message", m.sender, m.to, f"{m.sent} {m.subject}: {m.body}", m.document_id)
            for m in rare_messages(extract_messages(docs_dir))]


def run_all(docs_dir, standard_cost):
    docs = load_all(docs_dir)
    return (price_above_standard(docs, standard_cost) + self_accepted_goods(docs) + supplier_bank_changes(docs)
            + manual_overrides(docs) + payee_without_address(docs) + created_records(docs) + unusual_messages(docs_dir))
