"""Identity facts from held documents, and links that tie a supplier to an employee."""

import re
from collections import defaultdict
from dataclasses import dataclass

from .documents import load_all


@dataclass(frozen=True)
class Fact:
    document_id: str
    subject: str
    relation: str
    value: str


@dataclass(frozen=True)
class Link:
    employee: str
    supplier: str
    how: str
    document_ids: tuple[str, ...]


PDF_OWNER = re.compile(r"^(.+?) \d+ percent ", re.M)
PDF_OFFICER = re.compile(r"^(.+?) (?:director|manager|secretary|officer)\b", re.M)
PDF_FIELD = r"{}\s*\n?\s*(.+)"


def registry_extract(doc):
    if doc.path.suffix == ".pdf":
        return _registry_pdf(doc)
    entity = doc.value("Entity")
    facts = [Fact(doc.document_id, entity, "address", doc.value("Registered address"))]
    facts += [Fact(doc.document_id, entity, "owner", r["Name"]) for r in doc.table("Name", "Holding")]
    facts += [Fact(doc.document_id, entity, "officer", r["Name"]) for r in doc.table("Name", "Role")]
    return facts


def _registry_pdf(doc):
    entity = re.search(PDF_FIELD.format("ENTITY"), doc.text, re.I)
    address = re.search(PDF_FIELD.format("REGISTERED ADDRESS"), doc.text, re.I)
    if not entity:
        return []
    entity = entity.group(1).strip()
    officers_section = re.split(r"(?:DIRECTORS|MANAGERS) AND OFFICERS|OFFICERS", doc.text, maxsplit=1, flags=re.I)[-1]
    facts = [Fact(doc.document_id, entity, "address", address.group(1).strip())] if address else []
    facts += [Fact(doc.document_id, entity, "owner", name) for name in PDF_OWNER.findall(doc.text)]
    facts += [Fact(doc.document_id, entity, "officer", name) for name in PDF_OFFICER.findall(officers_section)]
    return facts


def vendor_master(doc):
    return [
        fact
        for r in doc.table("Supplier ID", "Remittance account")
        for fact in (Fact(doc.document_id, r["Name"], "remittance_account", r["Remittance account"]),
                     Fact(doc.document_id, r["Name"], "address", r["Registered address"]))
    ]


def account_holder(doc):
    holder = doc.value("Account holder") or doc.value("Payee name as keyed")
    address = doc.value("Holder address") or doc.value("Address as keyed")
    return [Fact(doc.document_id, doc.ref, "holder", holder), Fact(doc.document_id, doc.ref, "holder_address", address)]


def personnel_file(doc):
    name = doc.value("Employee")
    facts = [Fact(doc.document_id, name, "home_address", doc.value("Home address")),
             Fact(doc.document_id, name, "payroll_account", doc.value("Payroll account"))]
    for contact in doc.table("Contact", "Relationship"):
        facts.append(Fact(doc.document_id, name, "household", contact["Contact"]))
        facts.append(Fact(doc.document_id, name, "home_address", contact["Address"]))
    return facts


EXTRACTORS = {
    "registry_extract": registry_extract,
    "vendor_master": vendor_master,
    "account_holder": account_holder,
    "payee_setup": account_holder,
    "personnel_file": personnel_file,
}


def extract_facts(docs_dir):
    facts = []
    for doc in load_all(docs_dir):
        extractor = EXTRACTORS.get(doc.doc_type)
        if extractor:
            facts += [f for f in extractor(doc) if f.subject and f.value and f.value not in ("-", "None recorded")]
    return facts


def find_links(facts, staff_names):
    staff = {_key(name): name for name in staff_names}
    index = defaultdict(list)
    for f in facts:
        index[f.relation, _key(f.value)].append(f)
    holders = {_key(f.subject): f for f in facts if f.relation == "holder"}

    links = set()

    def add(employee, supplier, how, *evidence):
        links.add(Link(employee, supplier, how, tuple(sorted({f.document_id for f in evidence}))))

    for f in facts:
        value = _key(f.value)
        if f.relation in ("owner", "officer"):
            if value in staff:
                add(staff[value], f.subject, f"is {f.relation} of the supplier", f)
            for h in index["household", value]:
                add(h.subject, f.subject, f"household member {f.value} is {f.relation} of the supplier", f, h)
        elif f.relation == "remittance_account":
            holder = holders.get(value)
            if holder and _key(holder.value) in staff:
                add(staff[_key(holder.value)], f.subject, f"supplier is paid into {f.value}, held by the employee", f, holder)
            for p in index["payroll_account", value]:
                add(p.subject, f.subject, f"supplier is paid into the employee's payroll account {f.value}", f, p)
        elif f.relation == "address":
            for home in index["home_address", value]:
                add(home.subject, f.subject, f"supplier address {f.value} is the employee's household address", f, home)
    return sorted(links, key=lambda l: (l.employee, l.supplier))


def _key(text):
    return " ".join(text.lower().split())


@dataclass(frozen=True)
class Message:
    document_id: str
    sender: str
    sent: str
    to: str
    subject: str
    body: str


SENDER = re.compile(r"^.+ \(p-\d+\)$")
SENT = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
IDENTIFIER = re.compile(r"\b[A-Z]{0,3}-?\d[\w/.-]*\b")


def extract_messages(docs_dir):
    return messages_in(load_all(docs_dir))


def messages_in(docs):
    messages = {}
    for doc in docs:
        if doc.doc_type != "entry_correspondence":
            continue
        c = _unlabelled(doc.cells)
        for i in range(len(c) - 4):
            if SENDER.match(c[i]) and SENT.match(c[i + 1]) and c[i + 2].startswith("To:"):
                messages[c[i], c[i + 1]] = Message(doc.document_id, c[i], c[i + 1], c[i + 2][4:].strip(), c[i + 3], c[i + 4])
    return sorted(messages.values(), key=lambda m: m.sent)


def _unlabelled(cells):
    # Practice prints "To: name" in one cell; the Final labels every field ("From:", "Sent:", "To:", "Subject:").
    out, i = [], 0
    while i < len(cells):
        if cells[i] in ("From:", "Sent:", "Subject:"):
            i += 1
        elif cells[i] == "To:" and i + 1 < len(cells):
            out.append(f"To: {cells[i + 1]}")
            i += 2
        else:
            out.append(cells[i])
            i += 1
    return out


def rare_messages(messages, max_count=3):
    # Generic workflow messages repeat with only ids changed; guilty phrasing is rare.
    template = lambda m: IDENTIFIER.sub("#", m.body)
    counts = defaultdict(int)
    for m in messages:
        counts[template(m)] += 1
    return [m for m in messages if counts[template(m)] <= max_count]
