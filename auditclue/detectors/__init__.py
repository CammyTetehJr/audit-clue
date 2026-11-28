"""Lead detectors. Free data only, zero metered units.

Each detector is a function (con) -> list[Lead]. A lead is a reason to look,
not a verdict: it names the entries, the people involved, and why it is odd.
Register new detectors in ALL at the bottom.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import duckdb


@dataclass
class Lead:
    detector: str
    why: str
    entries: list[str]
    amount: float = 0.0
    people: list[str] = field(default_factory=list)  # person IDs (p-xxxxx) or employee numbers
    score: float = 1.0                              # rough suspicion weight, 0..5


def _rows(con, sql):
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def over_authority(con) -> list[Lead]:
    """Approver signed an entry above their approval limit, and no delegation covers it."""
    rows = _rows(con, """
        SELECT e.entry, e.amount, e.approver, e.approver_id, p.title, COALESCE(p.approval_limit, 0) AS lim
        FROM entries e JOIN people p ON p.person_id = e.approver_id
        WHERE e.approver_id IS NOT NULL AND e.amount > COALESCE(p.approval_limit, 0)
          AND e.source NOT IN ('General')  -- journals are checked separately
          AND NOT EXISTS (
            SELECT 1 FROM rec_delegations_all d
            WHERE d."to" LIKE '%' || e.approver_id || '%'
              AND e.date BETWEEN TRY_CAST(d.valid_from AS DATE) AND TRY_CAST(d.valid_to AS DATE))
    """)
    by = {}
    for r in rows:
        by.setdefault(r["approver_id"], []).append(r)
    return [Lead("over_authority",
                 f"{rs[0]['approver']} ({rs[0]['title']}, limit {rs[0]['lim']:,.0f}) approved {len(rs)} entries above limit",
                 [r["entry"] for r in rs], sum(r["amount"] for r in rs), [pid], 2 + min(len(rs), 3) / 3)
            for pid, rs in by.items()]


def self_approval(con) -> list[Lead]:
    rows = _rows(con, """
        SELECT preparer_id, any_value(preparer) AS name, list(entry) AS entries, sum(amount) AS amt
        FROM entries WHERE preparer_id IS NOT NULL AND preparer_id = approver_id GROUP BY 1
    """)
    return [Lead("self_approval", f"{r['name']} approved their own entries ({len(r['entries'])})",
                 r["entries"], r["amt"], [r["preparer_id"]], 3) for r in rows]


def duplicate_payment(con) -> list[Lead]:
    """Same supplier invoice paid more than once, ignoring payments that were reversed."""
    rows = _rows(con, """
        WITH pay AS (
          SELECT entry, date, memo, amount, preparer, preparer_id, approver_id
          FROM entries WHERE source = 'Cash Disbursements' AND memo LIKE 'AP pymt - %'),
        rev AS (SELECT DISTINCT regexp_extract(memo, '(GJ-\\d{4}-\\d+)', 1) AS e FROM entries
                WHERE memo ILIKE '%revers%')
        SELECT memo, list(entry ORDER BY date) AS entries, list(date ORDER BY date) AS dates,
               sum(amount) AS amt, list(DISTINCT preparer_id) AS preps, list(DISTINCT approver_id) AS apps
        FROM pay WHERE entry NOT IN (SELECT e FROM rev WHERE e <> '')
        GROUP BY memo HAVING count(*) > 1
    """)
    return [Lead("duplicate_payment", f"Paid {len(r['entries'])}x: {r['memo']}", r["entries"], r["amt"],
                 [p for p in (r["preps"] + r["apps"]) if p], 3) for r in rows]


def split_purchases(con) -> list[Lead]:
    """Several invoices from one supplier in the same week, each just under an approval limit."""
    rows = _rows(con, """
        WITH inv AS (
          SELECT entry, date, amount, regexp_extract(memo, '^(.*) inv ', 1) AS supplier, approver_id
          FROM entries WHERE source = 'Accounts Payable'),
        lims AS (SELECT DISTINCT approval_limit AS lim FROM authority WHERE approval_limit BETWEEN 1 AND 1e9),
        hits AS (
          SELECT inv.*, lims.lim FROM inv JOIN lims ON inv.amount BETWEEN lims.lim * 0.8 AND lims.lim)
        SELECT supplier, lim, date_trunc('week', date) AS wk, list(entry) AS entries, sum(amount) AS amt,
               list(DISTINCT approver_id) AS apps
        FROM hits GROUP BY ALL HAVING count(*) >= 2 AND sum(amount) > lim
    """)
    return [Lead("split_purchases",
                 f"{len(r['entries'])} invoices from {r['supplier']} in week of {r['wk']:%Y-%m-%d}, each just under {r['lim']:,.0f}",
                 r["entries"], r["amt"], [a for a in r["apps"] if a], 2.5) for r in rows]


def unknown_supplier(con) -> list[Lead]:
    rows = _rows(con, """
        WITH inv AS (
          SELECT entry, amount, regexp_extract(memo, '^(.*) inv ', 1) AS supplier, preparer_id, approver_id
          FROM entries WHERE source = 'Accounts Payable')
        SELECT supplier, list(entry) AS entries, sum(amount) AS amt, list(DISTINCT approver_id) AS apps
        FROM inv WHERE supplier <> '' AND supplier NOT LIKE '% - %'  -- voids/corrections handled elsewhere
          AND supplier NOT IN (SELECT name FROM suppliers) GROUP BY 1
    """)
    return [Lead("unknown_supplier", f"{r['supplier']} is paid but not on the supplier list",
                 r["entries"], r["amt"], [a for a in r["apps"] if a], 3) for r in rows]


def fast_payment(con) -> list[Lead]:
    """Suppliers paid much faster than everyone else (worked example pattern)."""
    rows = _rows(con, """
        WITH inv AS (
          SELECT entry, date, doc_no, regexp_extract(memo, '^(.*) inv ', 1) AS supplier, amount
          FROM entries WHERE source = 'Accounts Payable'),
        pay AS (
          SELECT entry, date, regexp_extract(memo, 'AP pymt - (.*) inv (.*)$', 1) AS supplier,
                 regexp_extract(memo, 'AP pymt - (.*) inv (.*)$', 2) AS doc_no
          FROM entries WHERE source = 'Cash Disbursements'),
        j AS (
          SELECT i.supplier, i.entry AS inv_entry, p.entry AS pay_entry, i.amount,
                 date_diff('day', i.date, p.date) AS days
          FROM inv i JOIN pay p ON p.supplier = i.supplier AND p.doc_no = i.doc_no),
        overall AS (SELECT median(days) AS med FROM j)
        SELECT supplier, median(days) AS med_days, count(*) AS n, sum(amount) AS amt,
               list(inv_entry) AS inv_entries, (SELECT med FROM overall) AS all_med
        FROM j GROUP BY supplier
        HAVING count(*) >= 2 AND median(days) <= (SELECT med FROM overall) / 3
    """)
    return [Lead("fast_payment",
                 f"{r['supplier']} paid in median {r['med_days']:.0f} days vs {r['all_med']:.0f} overall ({r['n']} invoices)",
                 r["inv_entries"], r["amt"], [], 2) for r in rows]


def disclosed_interest_activity(con) -> list[Lead]:
    """Disclosed supplier interest + the same person prepares/approves that supplier. Often an innocent look-alike."""
    rows = _rows(con, """
        SELECT d.person_id, d.employee, d.supplier, d.nature, list(e.entry) AS entries, sum(e.amount) AS amt
        FROM disclosures d JOIN entries e
          ON e.memo LIKE '%' || d.supplier || '%' AND (e.approver_id = d.person_id OR e.preparer_id = d.person_id)
        WHERE d.supplier <> '-' GROUP BY ALL
    """)
    return [Lead("disclosed_interest_activity",
                 f"{r['employee']} declared '{r['nature']}' in {r['supplier']} and also handles its entries",
                 r["entries"], r["amt"], [r["person_id"]], 1.5) for r in rows]


def ghost_payroll(con) -> list[Lead]:
    rows = _rows(con, """
        WITH pay AS (
          SELECT entry, amount, regexp_extract(memo, 'employee (\\d+)', 1) AS emp_no
          FROM entries WHERE source = 'Payroll')
        SELECT emp_no, list(entry) AS entries, sum(amount) AS amt FROM pay
        WHERE emp_no <> '' AND emp_no NOT IN (SELECT employee_no FROM staff) GROUP BY 1
    """)
    return [Lead("ghost_payroll", f"Payroll pays employee {r['emp_no']}, who is not in the staff directory",
                 r["entries"], r["amt"], [r["emp_no"]], 3) for r in rows]


def duplicate_expense(con) -> list[Lead]:
    """Same employee claims the same amount on more than one claim."""
    rows = _rows(con, """
        WITH ec AS (
          SELECT entry, amount, preparer_id, preparer, approver_id,
                 regexp_extract(memo, 'employee (\\d+)', 1) AS emp_no
          FROM entries WHERE source = 'Expense Claims')
        SELECT emp_no, any_value(preparer) AS name, any_value(preparer_id) AS pid, amount,
               list(entry) AS entries, list(DISTINCT approver_id) AS apps
        FROM ec GROUP BY emp_no, amount HAVING count(*) > 1
    """)
    out = {}
    for r in rows:
        l = out.setdefault(r["pid"] or r["emp_no"], Lead("duplicate_expense", "", [], 0, [r["pid"] or r["emp_no"]], 2))
        l.entries += r["entries"]
        l.amount += r["amount"] * (len(r["entries"]) - 1)
        l.why = f"{r['name']} claimed identical amounts on multiple expense claims"
    return list(out.values())


ALL = [over_authority, self_approval, duplicate_payment, split_purchases, unknown_supplier,
       fast_payment, disclosed_interest_activity, ghost_payroll, duplicate_expense]


def run_all(con: duckdb.DuckDBPyConnection) -> list[Lead]:
    leads = []
    for fn in ALL:
        try:
            leads += fn(con)
        except duckdb.Error as e:
            print(f"[detector {fn.__name__} failed] {e}")
    return leads
