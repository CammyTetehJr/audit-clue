"""Ledger tells for books made to look better: stock counted up, costs carried as assets, sales booked without shipment."""

from .base import Lead, query

SERVICES = "contractor|professional|freight|maintenance|software|legal|staffing|cleaning|consulting"


def stock_count_gains(con, min_gains=3, outlier=10):
    # A count that only ever finds more stock, or one far above every other count, is worth a look (POL-STK).
    rows = query(con, """
        WITH adj AS (
          SELECT e.entry, e.approver, e.approver_id, sum(l.credit) - sum(l.debit) AS gain
          FROM entries e JOIN ledger l USING (entry)
          WHERE e.memo LIKE 'Stock count adjustment %' AND e.memo NOT LIKE '% correction' AND l.account LIKE '%INVENTORY ADJ%'
          GROUP BY ALL),
        typical AS (SELECT median(abs(gain)) AS m FROM adj)
        SELECT approver_id, any_value(approver) AS name, count(*) FILTER (WHERE gain > 0) AS gains,
               count(*) FILTER (WHERE gain < 0) AS losses, sum(gain) FILTER (WHERE gain > 0) AS amount,
               list(entry ORDER BY gain DESC) FILTER (WHERE gain > 0) AS entries, max(gain) / any_value(m) AS ratio
        FROM adj, typical GROUP BY approver_id
    """)
    return [Lead("stock_counted_up",
                 f"{r['name']} approved {r['gains']} stock count gains and {r['losses']} losses",
                 r["entries"], 3 + min(r["gains"], 10) / 10, r["entries"][:1], [r["approver_id"]], r["amount"])
            for r in rows if r["gains"] and ((r["gains"] >= min_gains and not r["losses"]) or r["ratio"] >= outlier)]


def services_capitalised(con):
    # POL-CAP: services are expensed, so a journal moving them into property and equipment needs a reason.
    # Self-approval is no tell here: the ledger team approves its own journals under the period-end delegation.
    # A transfer reversed after the controller's query is a corrected mistake, not a scheme.
    rows = query(con, f"""
        SELECT e.preparer_id, any_value(e.preparer) AS name, list(e.entry ORDER BY e.amount DESC) AS entries, sum(e.amount) AS amount
        FROM entries e
        WHERE e.source = 'General' AND e.memo LIKE 'Transfer to property and equipment - %'
          AND regexp_matches(e.memo, '{SERVICES}') AND e.memo NOT LIKE '%own labour%'
          AND NOT EXISTS (SELECT 1 FROM entries r WHERE r.memo LIKE 'Reversal of ' || e.entry || '%')
        GROUP BY e.preparer_id
    """)
    return [Lead("services_capitalised",
                 f"{r['name']} moved {len(r['entries'])} service charges ({r['amount']:,.0f}) into property and equipment",
                 r["entries"], 2 + min(len(r["entries"]), 20) / 20, r["entries"][:1], [r["preparer_id"]], r["amount"])
            for r in rows]


def sales_without_shipment(con, min_sales=2):
    # Sales are keyed by billing; someone outside finance keying invoices that never shipped is a cut-off tell (POL-REV).
    rows = query(con, """
        WITH shipped AS (SELECT DISTINCT regexp_extract(memo, 'for (INV-[0-9]+)', 1) AS inv FROM entries WHERE source = 'Inventory')
        SELECT e.preparer_id, any_value(e.preparer) AS name, any_value(s.department) AS department,
               list(e.entry ORDER BY e.amount DESC) AS entries, sum(e.amount) AS amount,
               count(*) FILTER (WHERE month(e.date) = 12) AS december
        FROM entries e JOIN staff s ON s.person_id = e.preparer_id
        WHERE e.source = 'Sales' AND e.memo NOT LIKE '%credit note%' AND s.department <> 'Finance'
          AND regexp_extract(e.memo, 'inv (INV-[0-9]+)', 1) NOT IN (SELECT inv FROM shipped)
        GROUP BY e.preparer_id HAVING count(*) >= ?
    """, [min_sales])
    return [Lead("sales_without_shipment",
                 f"{r['name']} ({r['department']}) keyed {len(r['entries'])} sales with no shipment, {r['december']} in December",
                 r["entries"], 2.5 + r["december"] / len(r["entries"]), r["entries"][:1], [r["preparer_id"]], r["amount"])
            for r in rows]
