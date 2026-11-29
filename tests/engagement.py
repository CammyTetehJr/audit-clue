"""A tiny fictional engagement, written in the Audit Clue download format and loaded through the real loader."""

import csv
import gzip
import io
import zipfile
from datetime import date

LEDGER_HEADER = ["Entry number", "Line", "Line ID", "Parent line ID", "Posting date", "Source", "Document number", "Memo",
                 "Account", "Debit", "Credit", "Preparer", "Approver", "Status", "Company", "Company code",
                 "Preparer ID", "Approver ID"]
POLICY_HTML = "<table><tr><td>Policy</td><td>{policy}</td></tr>{rows}</table>"


class Engagement:
    def __init__(self):
        self.lines, self.staff, self.suppliers, self.delegations, self.policies = [], [], [], [], {}
        self._next = 0

    def person(self, pid, name, title="Clerk", department="Finance", manager="p-00001", employee_no=None):
        self.staff.append([pid, employee_no or pid[2:], name, title, department, "Head office", manager])
        return (name, pid)

    def supplier(self, name, category="goods"):
        self.suppliers.append([f"supplier-{len(self.suppliers) + 1:05d}", name, category, "Dunmore"])

    def delegation(self, frm, to, start, end, scope="period-end close"):
        self.delegations.append([f"{frm[0]} ({frm[1]})", f"{to[0]} ({to[1]})", start, end, scope])

    def policy(self, policy, **fields):
        self.policies[policy] = fields

    def entry(self, day, source, memo, amount, preparer, approver=None, debit="EXPENSE 001 Expense",
              credit="CASH 001 Cash", doc_no="-"):
        # One balanced two-line journal; returns its entry number.
        self._next += 1
        entry = f"GJ-2025-{self._next:07d}"
        approver = approver or ("", "")
        posted = date.fromisoformat(day).strftime("%m/%d/%Y")
        for line, (account, dr, cr) in enumerate([(debit, amount, ""), (credit, "", amount)], 1):
            self.lines.append([entry, line, f"JEL-{self._next:06d}{line}", "", posted, source, doc_no, memo,
                               f"Source account {account}", dr, cr, preparer[0], approver[0], "posted",
                               "Fixture Manufacturing, Inc.", "FM10", preparer[1], approver[1]])
        return entry

    def write(self, folder):
        buffer = io.StringIO()
        csv.writer(buffer).writerows([LEDGER_HEADER, *self.lines])
        (folder / "ledger.csv.gz").write_bytes(gzip.compress(buffer.getvalue().encode()))
        with zipfile.ZipFile(folder / "records.zip", "w") as z:
            z.writestr("company/staff-directory.csv", _record("Staff directory",
                       ["Person ID", "Employee no", "Name", "Title", "Department", "Site", "Manager"], self.staff))
            z.writestr("company/supplier-list.csv", _record("Supplier list", ["Supplier ID", "Name", "Category", "City"], self.suppliers))
            z.writestr("company/customer-list.csv", _record("Customer list", ["Customer ID", "Name", "City"], [["customer-000001", "Nevbar Metals Co", "Dunmore"]]))
            z.writestr("delegations/all.csv", _record("Delegations register", ["From", "To", "Valid from", "Valid to", "Scope"], self.delegations))
            z.writestr("disclosures/all.csv", _record("Disclosures register", ["Filed on", "Employee", "Supplier", "Supplier ID", "Nature"], []))
            z.writestr("authority_matrix/all.csv", _record("Authority matrix", ["Role", "Title", "Approval limit", "Scope"],
                                                            [["cfo", "Chief financial officer", "Unlimited", "all"]]))
            z.writestr("item_master/list.csv", _record("Item master data", ["Item", "Description", "Unit", "Standard cost", "Stocked at", "Reorder quantity"],
                                                        [["P-01", "Lock nut M12", "each", "10.00", "SITE-01", "100"]]))
            for policy, fields in self.policies.items():
                rows = "".join(f"<tr><td>{label}</td><td>{value}</td></tr>" for label, value in fields.items())
                z.writestr(f"policy/{policy}.html", POLICY_HTML.format(policy=policy, rows=rows))


def _record(title, header, rows):
    buffer = io.StringIO()
    buffer.write(f"Record,{title}\nSource,\"Fixture Manufacturing, Inc.\"\n\n")
    csv.writer(buffer).writerows([header, *rows])
    return buffer.getvalue()
