"""One tiny engagement with every ledger tell next to its look-alike, loaded once per test session."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from auditclue import config, data
from engagement import Engagement


@pytest.fixture(scope="session")
def fixture_dir(tmp_path_factory):
    folder = tmp_path_factory.mktemp("engagement")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(config, "data_dir", lambda dataset=None: folder)
        yield folder


@pytest.fixture(scope="session")
def book(fixture_dir):
    e, ids = Engagement(), {}
    cfo = e.person("p-00001", "Agnes R. Pellow", "Chief financial officer", manager="-")
    e.policy("POL-EXP", **{"Second approval from": "USD 500.00"})

    # Stock counts: one approver only ever finds more stock; the other sees both gains and losses.
    gl = e.person("p-00012", "Ilse N. Gorrin", "General ledger accountant")
    controller = e.person("p-00010", "Felix O. Tremayne", "Financial controller")
    manager = e.person("p-00011", "Hector J. Brannagh", "Finance manager")
    gain, loss = ("INVENTORY 001 Inventory", "INVENTORY ADJ 001 Stock count variance"), ("INVENTORY ADJ 001 Stock count variance", "INVENTORY 001 Inventory")
    for i, amount in enumerate([1800, 2400, 2100]):
        e.entry("2025-03-31", "Inventory", f"Stock count adjustment SC-2025-Q1-SITE-0{i + 1}", amount, gl, controller, *gain)
    for i, (amount, side) in enumerate([(1500, gain), (1700, loss), (1900, gain), (1600, loss)]):
        e.entry("2025-06-30", "Inventory", f"Stock count adjustment SC-2025-Q2-SITE-0{i + 1}", amount, gl, manager, *side)

    # Services carried as assets, next to own labour on a capital request.
    gl_services = e.person("p-00020", "Osric L. Venning", "General ledger accountant")
    gl_labour = e.person("p-00021", "Dalia M. Furness", "General ledger accountant")
    e.entry("2025-03-28", "General", "Transfer to property and equipment - Dorley Legal Services Co contractor and professional charges 2025-Q1",
            14206, gl_services, manager, "FIXED ASSET 001 Property and equipment", "PROF FEES 001 Professional fees")
    e.entry("2025-03-28", "General", "Transfer to property and equipment - own labour warehouse racking 2025-Q1",
            28585, gl_labour, manager, "FIXED ASSET 001 Property and equipment", "WAGES 001 Wages and salaries")
    # A transfer reversed after the controller's query: a corrected mistake.
    halden = e.person("p-00022", "Rosa T. Halden", "General ledger accountant")
    ids["reversed_transfer"] = e.entry("2025-03-28", "General", "Transfer to property and equipment - Kelso Freight Co freight charges 2025-Q1",
                                       9100, halden, manager, "FIXED ASSET 001 Property and equipment", "FREIGHT 001 Freight")
    e.entry("2025-04-14", "General", f"Reversal of {ids['reversed_transfer']} - Kelso Freight Co charges 2025-Q1",
            9100, halden, manager, "FREIGHT 001 Freight", "FIXED ASSET 001 Property and equipment")

    # Sales: keyed in Sales with no shipment, keyed by billing with no shipment, keyed in Sales and shipped.
    rep = e.person("p-00030", "Selma V. Hollins", "Account executive", "Sales")
    billing = e.person("p-00031", "Tobin E. Askew", "Accounts receivable specialist", "Finance")
    rep_shipped = e.person("p-00032", "Mirela K. Dunsford", "Account executive", "Sales")
    invoice = iter(range(100001, 100100))
    for who, shipped in [(rep, False), (rep, False), (billing, False), (billing, False), (rep_shipped, True), (rep_shipped, True)]:
        no = f"INV-{next(invoice)}"
        e.entry("2025-12-29", "Sales", f"Nevbar Metals Co inv {no} SR 1", 90000, who, None, "AR 001 Accounts receivable", "SERVICE REVENUE 001 Product sales")
        if shipped:
            e.entry("2025-12-29", "Inventory", f"Cost of goods sold relief on shipment DN-1 for {no}", 40000, ("SYSTEM", ""), None, "COGS 001 Cost of goods sold", "INVENTORY 001 Inventory")

    # Supplier invoices: Ostmark is paid after a month except two small invoices paid next day; Zimgate's quick ones are not small.
    ap = e.person("p-00040", "Tariq S. Cromton", "Accounts payable specialist")
    for supplier in ["Ostmark Actuators Inc", "Zimgate Bearings LLC"]:
        e.supplier(supplier)
        bills = [(5000, 30)] * 6 + ([(400, 1)] * 2 if supplier.startswith("Ostmark") else [(5000, 1)] * 2)
        for amount, lag in bills:
            no = f"INV-{next(invoice)}"
            day = 10 + len(e.lines) % 15
            entry = e.entry(f"2025-02-{day:02d}", "Accounts Payable", f"{supplier} inv {no}", amount, ap, None, "INVENTORY 001 Inventory", "AP 001 Accounts payable", no)
            e.entry(_add_days(f"2025-02-{day:02d}", lag), "Cash Disbursements", f"AP pymt - {supplier} inv {no}", amount, ap, None, "AP 001 Accounts payable", "CASH 001 Cash")
            if amount == 400:
                ids.setdefault("rush", []).append(entry)

    # Re-keyed invoices: both versions paid, against both paid but the original voided.
    for supplier, voided in [("Paxbridge Legal Services Co", False), ("Grenway Alloys Ltd", True)]:
        e.supplier(supplier, "services")
        no = f"INV-{next(invoice)}"
        for number in (no, f"R-{no}"):
            e.entry("2025-05-02", "Accounts Payable", f"{supplier} inv {number}", 3000, ap, None, "PROF FEES 001 Professional fees", "AP 001 Accounts payable", number)
            e.entry("2025-06-02", "Cash Disbursements", f"AP pymt - {supplier} inv {number}", 3000, ap, None, "AP 001 Accounts payable", "CASH 001 Cash")
        if voided:
            e.entry("2025-05-03", "Accounts Payable", f"Void duplicate entry - {supplier} inv {no}", 3000, ap)

    # Wires: one person alone paying a name on no list, against wires to a listed supplier.
    kofi = e.person("p-00050", "Kofi D. Mercombe", "Treasury manager")
    for payee in ["Torham Capital", "Paxbridge Legal Services Co"]:
        for month in (4, 5, 6):
            e.entry(f"2025-0{month}-15", "General", f"Wire payment - {payee} settlement", 7000, kofi, cfo)

    # Self-approval: outside any delegation, against inside a period-end delegation.
    merwell = e.person("p-00060", "Clara N. Merwell", "General ledger accountant")
    delegate = e.person("p-00061", "Bruno T. Wakeley", "General ledger accountant")
    e.delegation(cfo, delegate, "2025-03-28", "2025-03-31")
    ids["self_approved"] = e.entry("2025-03-10", "General", "Manual journal", 4200, merwell, merwell)
    e.entry("2025-03-31", "General", "Manual journal", 4200, delegate, delegate)

    # Expense claims: many just under the limit, against many small ones.
    merwood = e.person("p-00070", "Emil K. Merwood", "Field service manager", "Field service", employee_no="414196")
    dunman = e.person("p-00071", "Leslie K. Dunman", "Field service technician", "Field service", employee_no="414197")
    for i, amount in enumerate([452.10, 468.00, 499.20, 471.35, 480.90, 459.75]):
        entry = e.entry(f"2025-04-{i + 1:02d}", "Expense Claims", f"Expense claim EC-{5600 + i} employee 414196", amount, merwood, cfo)
        if amount == 499.20:
            ids["nearest_claim"] = entry
    for i in range(6):
        e.entry(f"2025-04-{i + 1:02d}", "Expense Claims", f"Expense claim EC-{5700 + i} employee 414197", 100, dunman, cfo)

    # Payroll: a mid-year joiner paid twice the peers, against a mid-year joiner paid like them.
    for n, (start, pay) in enumerate([(1, 4000), (1, 4100), (1, 3900), (4, 9000), (4, 4050)]):
        e.person(f"p-0008{n}", f"Machine Operator {n}", "Machine operator", "Production", employee_no=f"80000{n}")
        for month in range(start, 7):
            e.entry(f"2025-0{month}-28", "Payroll", f"Payroll 2025-0{month} employee 80000{n}", pay, ("SYSTEM", ""), None,
                    "WAGES 001 Wages and salaries", "CASH 002 Payroll bank account")

    e.write(fixture_dir)
    data.load()
    return SimpleNamespace(con=data.connect(), ids=ids)


def _add_days(day, n):
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()
