from .base import Lead, present, query


def duplicate_payment(con):
    rows = query(con, """
        WITH reversed AS (
          SELECT regexp_extract(memo, '(GJ-\\d{4}-\\d+)', 1) AS entry FROM entries WHERE memo ILIKE '%revers%')
        SELECT memo, list(entry ORDER BY date) AS entries, sum(amount) AS amount,
               list(DISTINCT preparer_id) || list(DISTINCT approver_id) AS people
        FROM payments WHERE entry NOT IN (SELECT entry FROM reversed)
        GROUP BY memo HAVING count(*) > 1
    """)
    return [Lead("duplicate_payment", f"Paid {len(r['entries'])}x: {r['memo']}",
                 r["entries"], r["amount"], present(r["people"]), 3) for r in rows]


def unknown_supplier(con):
    rows = query(con, """
        SELECT supplier, list(entry) AS entries, sum(amount) AS amount, list(DISTINCT approver_id) AS approvers
        FROM invoices WHERE supplier NOT IN (SELECT name FROM suppliers)
        GROUP BY supplier
    """)
    return [Lead("unknown_supplier", f"{r['supplier']} is paid but not on the supplier list",
                 r["entries"], r["amount"], present(r["approvers"]), 3) for r in rows]


def fast_payment(con):
    rows = query(con, """
        WITH settled AS (
          SELECT i.supplier, i.entry, i.amount, date_diff('day', i.date, p.date) AS days
          FROM invoices i JOIN payments p USING (supplier, invoice_no)),
        typical AS (SELECT median(days) AS days FROM settled)
        SELECT supplier, median(days) AS days, (SELECT days FROM typical) AS typical_days,
               list(entry) AS entries, sum(amount) AS amount
        FROM settled GROUP BY supplier
        HAVING count(*) >= 2 AND median(days) <= (SELECT days FROM typical) / 3
    """)
    return [Lead("fast_payment",
                 f"{r['supplier']} paid in median {r['days']:.0f} days vs {r['typical_days']:.0f} typical",
                 r["entries"], r["amount"], [], 2) for r in rows]


def disclosed_interest(con):
    # Declared interest plus hands-on involvement; often an innocent look-alike, so scored low.
    rows = query(con, """
        SELECT d.person_id, d.employee, d.supplier, d.nature, list(i.entry) AS entries, sum(i.amount) AS amount
        FROM disclosures d JOIN invoices i
          ON i.supplier = d.supplier AND d.person_id IN (i.preparer_id, i.approver_id)
        GROUP BY ALL
    """)
    return [Lead("disclosed_interest",
                 f"{r['employee']} declared '{r['nature']}' in {r['supplier']} and handles its invoices",
                 r["entries"], r["amount"], [r["person_id"]], 1.5) for r in rows]
