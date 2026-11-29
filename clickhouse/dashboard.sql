-- Audit Clue forensic dashboard: one query per chart, all on the Final ledger (dataset = 'final').
-- Paste each into the ClickHouse Cloud SQL console, save it, and add it to a dashboard.

-- 1. Ledger at a glance (number tiles)
SELECT count() AS ledger_lines, uniqExact(entry) AS entries, round(sum(debit)) AS total_debits
FROM audit_clue.ledger WHERE dataset = 'final';

-- 2. Journals by source (bar)
SELECT source, uniqExact(entry) AS entries
FROM audit_clue.ledger WHERE dataset = 'final'
GROUP BY source ORDER BY entries DESC;

-- 3. Stock counts: net variance per site and quarter (bar). Year-end gains stand out.
SELECT extract(memo, 'SC-2025-(Q[1-4])') AS quarter, extract(memo, '(SITE-[0-9]+)') AS site,
       round(sumIf(debit, account LIKE '%INVENTORY 001%') - sumIf(credit, account LIKE '%INVENTORY 001%')) AS net_gain
FROM audit_clue.ledger
WHERE dataset = 'final' AND source = 'Inventory' AND memo LIKE 'Stock count adjustment SC-%' AND memo NOT LIKE '%correction%'
GROUP BY quarter, site ORDER BY net_gain DESC;

-- 4. Credit notes per month (line). January's spike is year-end sales being reversed.
SELECT toStartOfMonth(date) AS month, count() AS credit_notes, round(sum(amount)) AS amount
FROM audit_clue.sales WHERE dataset = 'final' AND is_credit_note
GROUP BY month ORDER BY month;

-- 5. December sales credited back in January, per sales rep (bar)
WITH cn AS (SELECT customer, amount FROM audit_clue.sales WHERE dataset = 'final' AND is_credit_note AND date >= '2026-01-01')
SELECT s.rep, any(st.name) AS rep_name, count() AS invoices, round(sum(s.amount)) AS amount
FROM (SELECT extract(memo, '^(.*?) inv ') AS customer, amount, extract(memo, 'SR ([0-9]+)') AS rep
      FROM audit_clue.entries WHERE dataset = 'final' AND source = 'Sales' AND memo NOT LIKE '%credit note%'
        AND date BETWEEN '2025-12-01' AND '2025-12-31') AS s
INNER JOIN cn ON cn.customer = s.customer AND abs(cn.amount - s.amount) < 0.01
LEFT JOIN audit_clue.staff AS st ON st.dataset = 'final' AND st.employee_no = s.rep
GROUP BY s.rep ORDER BY amount DESC;

-- 6. Service charges moved into assets: reversed after the controller's query vs left in place (stacked bar)
SELECT t.preparer, countIf(r.entry != '') AS reversed, countIf(r.entry = '') AS left_in_place, round(sumIf(t.amount, r.entry = '')) AS amount_left
FROM (SELECT entry, preparer, amount FROM audit_clue.entries
      WHERE dataset = 'final' AND memo LIKE 'Transfer to property and equipment%' AND memo NOT LIKE '%own labour%' AND preparer_id = approver_id) AS t
LEFT JOIN (SELECT extract(memo, 'Reversal of (GJ-[0-9-]+)') AS reversed_entry, entry FROM audit_clue.entries
           WHERE dataset = 'final' AND memo LIKE 'Reversal of GJ-%') AS r ON r.reversed_entry = t.entry
GROUP BY t.preparer ORDER BY amount_left DESC;

-- 7. Expense claims by amount near the 500 second-approval limit (histogram)
SELECT floor(amount / 10) * 10 AS bucket, count() AS claims
FROM audit_clue.entries WHERE dataset = 'final' AND source = 'Expense Claims' AND amount BETWEEN 300 AND 600
GROUP BY bucket ORDER BY bucket;

-- 8. Small invoices paid within days by suppliers normally paid after a month (table)
WITH paid AS (
  SELECT i.supplier, i.amount, dateDiff('day', i.date, p.date) AS lag
  FROM audit_clue.invoices AS i
  INNER JOIN audit_clue.payments AS p ON p.dataset = i.dataset AND p.supplier = i.supplier AND p.invoice_no = i.invoice_no
  WHERE i.dataset = 'final'),
usual AS (SELECT supplier, median(lag) AS usual_days, median(amount) AS usual_amount FROM paid GROUP BY supplier)
SELECT p.supplier, any(u.usual_days) AS usual_days, round(any(u.usual_amount)) AS usual_amount,
       countIf(p.lag <= 2 AND p.amount < u.usual_amount / 2) AS small_and_paid_within_2_days
FROM paid AS p INNER JOIN usual AS u ON u.supplier = p.supplier
GROUP BY p.supplier HAVING usual_days >= 25 AND small_and_paid_within_2_days >= 2
ORDER BY small_and_paid_within_2_days DESC;
