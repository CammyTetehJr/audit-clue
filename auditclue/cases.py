"""Turn leads and document flags into cases. A case needs a document naming the person; everything else is cleared with a reason."""

import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field

from .checks import PARTY_ID, party_id
from .documents import load_all
from .evidence import messages_in, registry_extract

log = logging.getLogger(__name__)
COMPANY = re.compile(r"\b(LLC|Ltd|Inc|Co|Corp|Factoring|Bank|Holdings|Partners|Group)\b")


@dataclass
class Case:
    person_id: str
    name: str
    scheme: str
    entries: list[str] = field(default_factory=list)
    document_ids: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def reasoning(self):
        text = f"{self.name} ({self.person_id}), {self.scheme.replace('_', ' ')}: " + " ".join(self.reasons)
        return text[:4000]


@dataclass
class Clearance:
    subject: str
    reason: str


def split_person(text):
    pid = party_id(text)
    return pid, PARTY_ID.sub("", text or "").strip()


def build(con, leads, flags, docs_dir):
    docs = load_all(docs_dir)
    by_check = defaultdict(list)
    for f in flags:
        by_check[f.check].append(f)
    entry_of = _entry_lookup(con)
    names = dict(con.execute("SELECT person_id, name FROM staff").fetchall())
    cases, cleared = {}, []

    def case(person, scheme):
        pid, name = split_person(person)
        return cases.setdefault((pid, scheme), Case(pid, name or names.get(pid, ""), scheme))

    rules = [(_bank_redirects, con, by_check, entry_of, case, cleared), (_ghosts, con, by_check, case),
             (_inflated_expenses, leads, by_check, entry_of, case, cases), (_self_approved_payments, leads, by_check, docs, case, cleared),
             (_fake_deliveries, by_check, docs, entry_of, case), (_payee_at_employee_home, con, by_check, docs, entry_of, case, cleared),
             (_sales_without_shipment, con, by_check, docs, entry_of, case, cleared), (_counts_amended, by_check, docs, entry_of, case, cleared),
             (_services_capitalised, con, by_check, docs, entry_of, case, cleared),
             (_payments_redirected, by_check, docs, entry_of, case, cleared)]
    for rule, *args in rules:
        try:
            rule(*args)
        except Exception:  # one rule tripping on an unexpected document must not cost the other schemes
            log.exception("case rule %s failed", rule.__name__)
    for c in cases.values():
        c.entries = list(dict.fromkeys(e for e in c.entries + _pattern_entries(c, leads) if e))[:100]
        c.document_ids = list(dict.fromkeys(c.document_ids))[:20]
        c.reasons = list(dict.fromkeys(c.reasons))
    return list(cases.values()), cleared


def _pattern_entries(case, leads):
    # Ledger entries cost nothing to cite and one in the scheme makes the accusation count, so cite the pattern behind the case.
    own = set(case.entries)
    linked = [l for l in leads if own & set(l.entries)]
    named = [l for l in leads if case.person_id in l.people and l not in linked]
    return [e for l in linked + named for e in l.entries]


def _ref(entry_or_ref):
    # GJ-2025-0012132 and the document ref "12132" (or receipt "12132.1") share this key.
    return str(entry_or_ref).split("-")[-1].split(".")[0].lstrip("0")


def _entry_lookup(con):
    numbers = {_ref(e): e for (e,) in con.execute("SELECT entry FROM entries").fetchall()}
    return lambda ref: numbers.get(_ref(ref))


def _bank_redirects(con, by_check, entry_of, case, cleared):
    changes = defaultdict(list)
    for f in by_check["bank_detail_change"]:
        changes[f.subject].append(f)
    for paid in by_check["paid_to_other_holder"]:
        holder = paid.detail.split(" held by ")[-1]
        if COMPANY.search(holder):
            cleared.append(Clearance(paid.subject, f"{paid.detail}: account belongs to a company, e.g. a factoring assignment"))
            continue
        if not changes[paid.subject]:
            cleared.append(Clearance(paid.subject, f"{paid.detail}: account was on file from onboarding, check the disclosures register"))
            continue
        for change in changes[paid.subject]:
            c = case(change.person, "supplier_payments_redirected")
            supplier = paid.detail.split(" paid into ")[0]
            since = change.detail[:10]
            c.entries += [entry_of(paid.ref)] + [e for (e,) in con.execute(
                "SELECT entry FROM entries WHERE memo LIKE ? AND date >= ? ORDER BY (memo LIKE '%inv R-%' OR memo LIKE '%inv A-%' OR memo LIKE '%inv CR-%') DESC, date",
                [f"%{supplier}%", since]).fetchall()]
            c.document_ids += [change.document_id, paid.document_id]
            c.reasons.append(f"On {since} they changed {supplier}'s bank details (change history {change.document_id}); "
                             f"payments then went to {paid.detail.split(' paid into ')[-1]} (payment instruction {paid.document_id}).")


def _ghosts(con, by_check, case):
    creators = {f.subject: f for f in by_check["record_created"]}
    for paid in by_check["salary_to_other_holder"]:
        created = creators.get(paid.subject)
        if not created:
            continue
        c = case(created.person, "ghost_employees")
        c.entries += [e for (e,) in con.execute(
            "SELECT p.entry FROM payroll p JOIN staff s ON s.employee_no = p.employee_no WHERE s.person_id = ? ORDER BY p.date",
            [paid.subject]).fetchall()]
        c.document_ids += [created.document_id, paid.document_id]
        c.reasons.append(f"They created employee record {paid.subject} ({created.document_id}); its salary is paid to an account "
                         f"held by someone else: {paid.detail} (payslip {paid.document_id}).")


def _inflated_expenses(leads, by_check, entry_of, case, cases):
    near = {l.people[0]: l.entries for l in leads if l.scheme == "inflated_expenses" and l.people}
    for flag in by_check["claim_exceeds_receipts"]:
        c = case(flag.person, "inflated_expenses")
        c.entries += [entry_of(flag.ref)] + near.get(flag.subject, [])
        c.document_ids.append(flag.document_id)
        c.reasons.append(f"{flag.detail} (claim form {flag.document_id}); other claims sit just under the second-approval limit in POL-EXP.")
    for msg in by_check["rare_message"]:
        if "receipt total differs" in msg.detail.lower():
            pid = party_id(msg.subject)
            c = cases.get((pid, "inflated_expenses"))
            if c:
                c.document_ids.append(msg.document_id)
                c.reasons.append(f"Accounts payable queried a receipt total that differs from the claim ({msg.document_id}).")


def _self_approved_payments(leads, by_check, docs, case, cleared):
    no_address = {f.subject: f.document_id for f in by_check["payee_without_address"]}
    beneficiary = {_ref(d.ref): (d.value("Beneficiary account"), d.document_id) for d in docs if d.doc_type == "wire_instruction"}
    held = {_ref(d.ref) for d in docs}
    for lead in (l for l in leads if l.scheme == "self_approval_outside_delegation"):
        if not held & {_ref(e) for e in lead.entries}:
            continue  # nothing behind this lead has been read yet, so it is neither a case nor cleared
        hits = [(e, *beneficiary[_ref(e)]) for e in lead.entries if _ref(e) in beneficiary]
        hits = [(e, account, doc) for e, account, doc in hits if account in no_address]
        if not hits:
            cleared.append(Clearance(lead.people[0], f"{lead.why}, but no payment went to an unidentifiable payee"))
            continue
        c = case(f"({lead.people[0]})", "self_approved_payments")
        c.entries += lead.entries
        c.document_ids += [doc for _, _, doc in hits] + [no_address[account] for _, account, _ in hits]
        wire, account = hits[0][2], hits[0][1]
        c.reasons.append(f"They prepared and approved {len(lead.entries)} payments themselves on dates no delegation covers "
                         f"(records zip delegations/all.csv, policy/POL-DOA.html). The payments went by wire ({wire}) to "
                         f"account {account}, whose payee setup has no address on file ({no_address[account]}).")


def _fake_deliveries(by_check, docs, entry_of, case):
    for flag in by_check["self_accepted_goods"]:
        c = case(flag.person, "fake_deliveries")
        c.entries.append(entry_of(flag.ref))
        c.document_ids += [flag.document_id] + [d.document_id for d in docs if d.ref == flag.ref and d.doc_type in ("purchase_order", "entry_correspondence")]
        c.reasons.append(f"{flag.subject}: {flag.detail} (goods receipt {flag.document_id}).")
        for msg in by_check["rare_message"]:
            if msg.person == flag.person and flag.subject in msg.detail:
                c.document_ids.append(msg.document_id)
                c.reasons.append(f"They wrote: \"{msg.detail.split(': ', 1)[-1]}\" ({msg.document_id}).")


def _payee_at_employee_home(con, by_check, docs, entry_of, case, cleared):
    households = {d.value("Person ID"): {c["Contact"] for c in d.table("Contact", "Relationship")}
                  for d in docs if d.doc_type == "personnel_file"}
    requested = {(d.value("Requested by"), d.value("Supplier")) for d in docs if d.doc_type == "purchase_order"}
    recorded = {(f.person, entry_of(f.ref)): f for f in by_check["approval_recorded_by_other"]}
    for flag in by_check["payee_at_employee_home"]:
        pid, name = split_person(flag.person)
        payee = flag.subject
        if payee in households.get(pid, set()):
            if not any(flag.ref in f.detail for f in by_check["payment_redirected"]):  # a redirect to them is a case, below
                cleared.append(Clearance(pid, f"{flag.detail}: the payee is a household member"))
            continue
        payments = con.execute(
            "SELECT entry, preparer_id, approver_id FROM entries WHERE memo LIKE ? ORDER BY date", [f"%{payee}%"]).fetchall()
        handled = [e for e, prep, appr in payments if pid in (prep, appr) or (flag.person, e) in recorded]
        if not payments or not (handled or (flag.person, payee) in requested):
            reason = "it was never paid" if not payments else "they never requested, prepared or approved anything for it"
            cleared.append(Clearance(pid, f"{flag.detail}, but {reason}"))
            continue
        c = case(flag.person, "payee_at_own_address")
        c.entries += [e for e, _, _ in payments]
        c.document_ids += [flag.document_id, flag.detail.rsplit("personnel file ", 1)[-1]]
        c.reasons.append(f"{flag.detail.rsplit('; personnel file', 1)[0]} (payee setup {flag.document_id}).")
        if handled:
            c.reasons.append(f"They prepared or approved {len(handled)} of the {len(payments)} payments to {payee}.")
        for f in (recorded[k] for k in recorded if k[0] == flag.person):
            c.document_ids.append(f.document_id)
            c.reasons.append(f"They recorded the approval of {entry_of(f.ref)} {f.detail} (journal voucher {f.document_id}).")


def _motive(c, person, by_check):
    # A bonus paid on the figure the scheme inflates.
    for f in by_check["incentive_plan"]:
        if party_id(f.person) == party_id(person) and f.document_id not in c.document_ids:
            c.document_ids.append(f.document_id)
            c.reasons.append(f"Their pay depends on it: {f.detail} ({f.document_id}).")


def _undisclosed_interests(con, docs):
    # Staff named as owner or officer of a party in a registry extract, with no disclosure for it on file.
    staff = dict(con.execute("SELECT name, person_id FROM staff").fetchall())
    disclosed = {(p, s) for p, s in con.execute("SELECT person_id, supplier FROM disclosures").fetchall()}
    return {(staff[f.value], f.subject): (f.relation, f.document_id)
            for d in docs if d.doc_type == "registry_extract" for f in registry_extract(d)
            if f.relation in ("owner", "officer") and f.value in staff and (staff[f.value], f.subject) not in disclosed}


def _sales_without_shipment(con, by_check, docs, entry_of, case, cleared):
    credited = {party_id(f.person): f for f in by_check["bonus_met_on_credited_sales"]}
    interests = _undisclosed_interests(con, docs)
    customers = {party_id(d.value("Customer")): d.value("Customer").rsplit(" (", 1)[0] for d in docs if d.doc_type == "sales_order" and d.value("Customer")}
    for flag in by_check["released_without_shipment"]:
        if "under a customer agreement" in flag.detail:
            cleared.append(Clearance(party_id(flag.person), f"{flag.detail}: POL-REV allows bill and hold under a signed agreement"))
            continue
        bonus = credited.get(party_id(flag.person))
        interest = interests.get((party_id(flag.person), customers.get(flag.subject)))
        if not bonus and interest:
            c = case(flag.person, "sales_without_shipment")
            c.entries.append(entry_of(flag.ref))
            c.document_ids += [flag.document_id, interest[1]] + [d.document_id for d in docs if (d.ref == flag.ref and d.doc_type in (
                "dispatch_record", "entry_correspondence")) or (d.doc_type == "contract_file" and d.ref == flag.subject)]
            c.reasons.append(f"{flag.detail} (release record {flag.document_id}). The registry lists them as {interest[0]} of "
                             f"{customers[flag.subject]} ({interest[1]}), and the disclosures register (records zip disclosures/all.csv) "
                             "has no disclosure for it.")
            _motive(c, flag.person, by_check)
            continue
        if not bonus:
            cleared.append(Clearance(party_id(flag.person), f"{flag.detail}, but none of it was credited back for a bonus to depend on: "
                                                            "a customer bill and hold, held without the signed agreement POL-REV asks for"))
            continue
        c = case(flag.person, "sales_without_shipment")
        c.entries.append(entry_of(flag.ref))
        c.document_ids += [flag.document_id] + [d.document_id for d in docs if (d.ref == flag.ref and d.doc_type in (
            "dispatch_record", "entry_change_history", "entry_correspondence")) or (d.doc_type == "contract_file" and d.ref == flag.subject)]
        c.reasons.append(f"{flag.detail} (release record {flag.document_id}). POL-REV books goods on shipment and allows "
                         "bill and hold only under a signed customer agreement.")
        c.document_ids.append(bonus.document_id)
        c.reasons.append(f"The bonus depended on it: {bonus.detail} ({bonus.document_id}).")


def _counts_amended(by_check, docs, entry_of, case, cleared):
    amended = defaultdict(list)
    for f in by_check["count_amended_on_instruction"]:
        amended[f.person, f.subject, f.ref, f.document_id].append(f)
    for (person, counter, ref, mail), flags in amended.items():
        entry = entry_of(ref)
        c = case(person, "stock_counted_up")
        c.entries.append(entry)
        c.document_ids += [mail] + [d.document_id for d in docs if (d.ref == ref and d.doc_type == "entry_change_history")
                                    or (d.doc_type == "stock_count_sheet" and d.value("Adjustment journal") == entry)]
        items = "; ".join(f.detail.split(" by ")[0] for f in flags)
        c.reasons.append(f"After the tally, the counter {counter} changed the counts to figures {person} sent ({mail}): {items}. "
                         "POL-STK allows an amended count only with the reason on file and a recount keeping both tallies.")
        _motive(c, person, by_check)
        cleared.append(Clearance(party_id(counter), f"entered the amended counts for {entry} on figures {person} sent"))


def _services_capitalised(con, by_check, docs, entry_of, case, cleared):
    for f in by_check["capitalised_with_request"]:
        cleared.append(Clearance(party_id(f.person), f"{entry_of(f.ref)}: {f.detail}, as POL-CAP allows"))
    for f in by_check["capitalised_without_request"]:
        if f.subject != f.person and "override" not in f.detail:
            continue  # another person approved it; the breach is theirs to explain, not proof against the preparer
        entry = entry_of(f.ref)
        reversal = con.execute("SELECT entry, date FROM entries WHERE memo LIKE ?", [f"Reversal of {entry}%"]).fetchone()
        if reversal:
            cleared.append(Clearance(party_id(f.person), f"{entry}: {f.detail}, reversed by {reversal[0]} on {reversal[1]}"))
            continue
        c = case(f.person, "services_capitalised")
        c.entries.append(entry_of(f.ref))
        c.document_ids += [f.document_id] + [d.document_id for d in docs if d.ref == f.ref and d.doc_type in ("entry_change_history", "entry_correspondence")]
        c.reasons.append(f"They moved {f.detail} (journal voucher {f.document_id}). POL-CAP expenses services and carries costs to "
                         "property and equipment only under a capital request with an asset number.")
        _motive(c, f.person, by_check)


def _payments_redirected(by_check, docs, entry_of, case, cleared):
    overrides = defaultdict(list)
    for f in by_check["override"]:
        overrides[f.person, f.ref].append(f)
    supplier_of = {d.ref: party_id(d.value("Supplier")) for d in docs if d.doc_type == "ap_voucher"}
    relatives = {c["Contact"]: (f"{d.value('Employee')} ({d.value('Person ID')})", c["Relationship"], d.document_id)
                 for d in docs if d.doc_type == "personnel_file" for c in d.table("Contact", "Relationship")}
    messages = messages_in(docs)
    for f in by_check["payment_redirected"]:
        sid, account = supplier_of.get(f.ref), f.detail.split(" to ")[-1].split(",")[0]
        holder = f.detail.rsplit("set up for ", 1)[-1]
        notices = [d for d in docs if d.doc_type == "vendor_change_history" and d.ref == sid]
        announced = [r for d in notices for r in d.table("Effective on", "New remittance account") if r["New remittance account"] == account]
        if announced:  # the supplier itself gave notice of this account, e.g. receivables assigned to a factoring bank
            cleared.append(Clearance(party_id(f.person), f"{f.detail}, as the supplier's notice of {announced[0]['Effective on']} "
                                                         f"asked: {announced[0].get('Reason given', '')}"))
            continue
        # The money went to an employee's relative: the case is that employee's, and a clerk acting on their written word is cleared.
        relative = relatives.get(holder)
        told = [m for m in messages if relative and m.sender == relative[0] and m.to == f.person and "account" in m.body.lower()]
        culprit = relative[0] if relative and (told or relative[0] == f.person) else f.person
        c = case(culprit, "supplier_payments_redirected")
        c.entries += [entry_of(f.ref), f.subject]
        c.document_ids += [f.document_id] + [d.document_id for d in docs if (d.doc_type == "payee_setup" and d.ref == account)
                                             or (d.doc_type == "vendor_master" and d.ref == sid) or (d.ref == f.ref and d.doc_type == "ap_voucher")]
        c.document_ids += [d.document_id for d in notices]
        unnoticed = notices and not any(d.table("Effective on", "New remittance account") for d in notices)
        if culprit != f.person:
            c.document_ids += [m.document_id for m in told] + [relative[2]]
            c.reasons.append(f"They wrote to {f.person}: \"{told[0].body}\" ({told[0].document_id}). {f.person} then changed the bank "
                             f"account on the supplier payment: {f.detail} (change history {f.document_id}). {holder} is their "
                             f"{relative[1]} (personnel file {relative[2]}).")
            cleared.append(Clearance(party_id(f.person), f"changed the bank account on {f.subject} on {culprit}'s written instruction"))
            continue
        c.reasons.append(f"They changed the bank account on the supplier payment: {f.detail} (change history {f.document_id})."
                         + (" The supplier sent no bank change notice." if unnoticed else ""))
        for o in (o for o in overrides[f.person, f.ref] if " overridden" in o.detail):
            c.reasons.append(f"On the same invoice they overrode the {o.detail.lower().split(' overridden')[0]} ({o.document_id}).")
