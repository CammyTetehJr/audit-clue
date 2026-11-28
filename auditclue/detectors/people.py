from .base import Lead, policy_amount, query


def new_hire_overpaid(con, ratio=1.5):
    # First paid after the first payroll month, paid well above peers with the same title, and never claims expenses.
    rows = query(con, f"""
        WITH pay AS (
          SELECT employee_no, min(date) AS first_paid, avg(amount) AS avg_pay, list(entry ORDER BY date DESC) AS entries
          FROM payroll WHERE kind = 'regular' GROUP BY employee_no),
        peers AS (
          SELECT s.title, median(p.avg_pay) AS median_pay
          FROM pay p JOIN staff s ON s.employee_no = p.employee_no GROUP BY s.title)
        SELECT s.name, s.person_id, s.title, p.avg_pay, peers.median_pay, p.entries
        FROM pay p JOIN staff s ON s.employee_no = p.employee_no JOIN peers USING (title)
        WHERE p.first_paid > (SELECT min(date) + INTERVAL 31 DAY FROM payroll)
          AND p.avg_pay > peers.median_pay * {ratio}
          AND NOT EXISTS (SELECT 1 FROM claims c WHERE c.claimant_id = s.person_id)
    """)
    return [Lead("ghost_employee",
                 f"{r['name']} ({r['title']}) joined mid-year, paid {r['avg_pay']:,.0f} vs {r['median_pay']:,.0f} for peers, no expense claims",
                 r["entries"], 2 + r["avg_pay"] / r["median_pay"], r["entries"][:1])
            for r in rows]


def claims_under_second_approval(con, min_claims=5):
    threshold = policy_amount(con, "POL-EXP", "Second approval from")
    if not threshold:
        return []
    rows = query(con, """
        SELECT claimant_id, any_value(claimant) AS name, count(*) AS total,
               list(entry ORDER BY amount DESC) FILTER (WHERE amount >= ? * 0.9 AND amount < ?) AS near  -- nearest the limit first
        FROM claims GROUP BY claimant_id
    """, [threshold, threshold])
    return [Lead("inflated_expenses",
                 f"{r['name']} filed {len(r['near'])} of {r['total']} claims just under the {threshold:,.0f} second approval",
                 r["near"], 1 + len(r["near"]) / r["total"] * 3, r["near"][:1], [r["claimant_id"]])
            for r in rows if r["near"] and len(r["near"]) >= min_claims]
