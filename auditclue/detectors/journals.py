from .base import Lead, query


def self_approved_outside_delegation(con):
    rows = query(con, """
        SELECT e.preparer_id, any_value(e.preparer) AS name, list(e.entry ORDER BY e.date DESC) AS entries,
               sum(e.amount) AS amount
        FROM entries e
        WHERE e.preparer_id = e.approver_id
          AND NOT EXISTS (SELECT 1 FROM delegations d
                          WHERE d.to_id = e.preparer_id AND e.date BETWEEN d.valid_from AND d.valid_to)
        GROUP BY e.preparer_id
    """)
    return [Lead("self_approval_outside_delegation",
                 f"{r['name']} approved {len(r['entries'])} of their own entries with no delegation covering the date",
                 r["entries"], 3 + min(len(r["entries"]), 10) / 10, r["entries"][:1], [r["preparer_id"]], r["amount"])
            for r in rows]


def wires_to_unlisted_payee(con, min_wires=3):
    # Manual wires to a payee that is not a supplier, all prepared by one person: request one to see who the payee is.
    rows = query(con, """
        WITH wires AS (
          SELECT entry, date, amount, preparer, preparer_id,
                 regexp_extract(memo, 'Wire payment - (.+?) (settlement|per agreement|monthly|rent|service fee|membership|premium|relocation)', 1) AS payee
          FROM entries WHERE memo LIKE 'Wire payment - %' AND source = 'General')
        SELECT payee, any_value(preparer) AS name, any_value(preparer_id) AS preparer_id,
               list(entry ORDER BY date DESC) AS entries, sum(amount) AS amount
        FROM wires
        WHERE payee <> '' AND payee NOT IN (SELECT name FROM suppliers) AND payee NOT IN (SELECT name FROM staff)
        GROUP BY payee HAVING count(DISTINCT preparer_id) = 1 AND count(*) >= ?
    """, [min_wires])
    return [Lead("wires_to_unlisted_payee",
                 f"{r['name']} alone prepared {len(r['entries'])} wires to {r['payee']}, which is not a supplier",
                 r["entries"], 2 + min(len(r["entries"]), 10) / 10, r["entries"][:1], [r["preparer_id"]], r["amount"])
            for r in rows]
