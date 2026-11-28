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
