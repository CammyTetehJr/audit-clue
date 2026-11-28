from collections import defaultdict

from .base import Lead, present, query


def over_authority(con):
    rows = query(con, """
        SELECT e.entry, e.amount, e.approver, e.approver_id, p.title, p.approval_limit
        FROM entries e JOIN people p ON p.person_id = e.approver_id
        WHERE e.source <> 'General'
          AND e.amount > p.approval_limit
          AND NOT EXISTS (
            SELECT 1 FROM delegations d
            WHERE d."to" LIKE '%' || e.approver_id || '%'
              AND e.date BETWEEN TRY_CAST(d.valid_from AS DATE) AND TRY_CAST(d.valid_to AS DATE))
    """)
    by_approver = defaultdict(list)
    for r in rows:
        by_approver[r["approver_id"]].append(r)
    return [
        Lead("over_authority",
             f"{rs[0]['approver']} ({rs[0]['title']}, limit {rs[0]['approval_limit']:,.0f}) approved {len(rs)} entries above limit",
             [r["entry"] for r in rs], sum(r["amount"] for r in rs), [approver], 2 + min(len(rs), 3) / 3)
        for approver, rs in by_approver.items()
    ]


def self_approval(con):
    rows = query(con, """
        SELECT preparer_id, any_value(preparer) AS name, list(entry) AS entries, sum(amount) AS amount
        FROM entries WHERE preparer_id = approver_id GROUP BY preparer_id
    """)
    return [Lead("self_approval", f"{r['name']} approved their own entries ({len(r['entries'])})",
                 r["entries"], r["amount"], [r["preparer_id"]], 3) for r in rows]


def split_purchases(con):
    rows = query(con, """
        WITH limits AS (SELECT DISTINCT approval_limit AS cap FROM authority WHERE approval_limit BETWEEN 1 AND 1e9)
        SELECT i.supplier, l.cap, date_trunc('week', i.date) AS week,
               list(i.entry) AS entries, sum(i.amount) AS amount, list(DISTINCT i.approver_id) AS approvers
        FROM invoices i JOIN limits l ON i.amount BETWEEN l.cap * 0.8 AND l.cap
        GROUP BY ALL HAVING count(*) >= 2 AND sum(i.amount) > l.cap
    """)
    return [Lead("split_purchases",
                 f"{len(r['entries'])} invoices from {r['supplier']} in week of {r['week']:%Y-%m-%d}, each just under {r['cap']:,.0f}",
                 r["entries"], r["amount"], present(r["approvers"]), 2.5) for r in rows]
