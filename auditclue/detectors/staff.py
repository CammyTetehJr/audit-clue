from .base import Lead, query


def ghost_payroll(con):
    rows = query(con, """
        WITH paid AS (
          SELECT entry, amount, regexp_extract(memo, 'employee (\\d+)', 1) AS employee_no
          FROM entries WHERE source = 'Payroll')
        SELECT employee_no, list(entry) AS entries, sum(amount) AS amount
        FROM paid
        WHERE employee_no <> '' AND employee_no NOT IN (SELECT employee_no FROM staff)
        GROUP BY employee_no
    """)
    return [Lead("ghost_payroll", f"Payroll pays employee {r['employee_no']}, who is not in the staff directory",
                 r["entries"], r["amount"], [r["employee_no"]], 3) for r in rows]


def duplicate_expense(con):
    rows = query(con, """
        SELECT preparer_id, any_value(preparer) AS name, list(entry) AS entries,
               sum(amount) - max(amount) AS amount
        FROM entries WHERE source = 'Expense Claims'
        GROUP BY preparer_id, amount HAVING count(*) > 1
    """)
    return [Lead("duplicate_expense", f"{r['name']} claimed the same amount {len(r['entries'])}x",
                 r["entries"], r["amount"], [r["preparer_id"]], 2) for r in rows]
