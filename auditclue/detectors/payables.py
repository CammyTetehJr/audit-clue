from .base import Lead, query


def rekeyed_invoice_paid_twice(con):
    # Invoice re-keyed with a prefix, both versions paid and the original never voided.
    rows = query(con, r"""
        WITH rekeyed AS (
          SELECT entry, date, supplier, amount, invoice_no, regexp_replace(invoice_no, '^(R-|A-|CR-)', '') AS original
          FROM invoices WHERE regexp_matches(invoice_no, '^(R-|A-|CR-)'))
        SELECT r.supplier, list(r.entry ORDER BY r.date DESC) AS entries, sum(r.amount) AS amount
        FROM rekeyed r
        WHERE EXISTS (SELECT 1 FROM payments p WHERE p.supplier = r.supplier AND p.invoice_no = r.original)
          AND EXISTS (SELECT 1 FROM payments p WHERE p.supplier = r.supplier AND p.invoice_no = r.invoice_no)
          AND NOT EXISTS (SELECT 1 FROM entries v WHERE v.memo = 'Void duplicate entry - ' || r.supplier || ' inv ' || r.original)
        GROUP BY r.supplier
    """)
    return [Lead("paid_twice", f"{len(r['entries'])} re-keyed invoices from {r['supplier']} paid as well as the original",
                 r["entries"], 2 + len(r["entries"]) / 2, r["entries"][:1], amount=r["amount"])
            for r in rows]


def small_invoices_paid_at_once(con, min_invoices=2):
    # Docs worked example: a supplier paid within days although its terms are 30. Small goods invoices paid next day,
    # from a supplier normally paid after a month, are the shape of deliveries that never arrived.
    rows = query(con, """
        WITH paid AS (
          SELECT i.supplier, i.entry, i.amount, datediff('day', i.date, p.date) AS lag
          FROM invoices i JOIN entries p ON p.source = 'Cash Disbursements' AND p.memo = 'AP pymt - ' || i.supplier || ' inv ' || i.invoice_no),
        usual AS (SELECT supplier, median(lag) AS usual_lag, median(amount) AS usual_amount FROM paid GROUP BY supplier)
        SELECT supplier, any_value(usual_lag) AS usual_lag, list(entry ORDER BY lag, amount) AS entries, sum(amount) AS amount
        FROM paid JOIN usual USING (supplier) JOIN suppliers s ON s.name = paid.supplier
        WHERE s.category = 'goods' AND usual_lag >= 25 AND lag <= 2 AND paid.amount < usual_amount / 2
        GROUP BY supplier HAVING count(*) >= ?
    """, [min_invoices])
    return [Lead("small_invoices_paid_at_once",
                 f"{len(r['entries'])} small {r['supplier']} invoices paid within 2 days, against a usual {r['usual_lag']:.0f}",
                 r["entries"], 2.5 + len(r["entries"]) / 10, r["entries"][:1], amount=r["amount"])
            for r in rows]
