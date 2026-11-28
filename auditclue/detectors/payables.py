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
