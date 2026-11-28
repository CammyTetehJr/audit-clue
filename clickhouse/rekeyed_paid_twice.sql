WITH
    entries AS (
        SELECT entry, any(memo) AS memo, any(source) AS source, sum(debit) AS amount
        FROM audit_clue.ledger WHERE dataset = '{dataset}' GROUP BY entry),
    invoices AS (
        SELECT entry, extract(memo, '^(.*) inv ') AS supplier, extract(memo, ' inv (.*)$') AS invoice_no, amount
        FROM entries WHERE source = 'Accounts Payable' AND memo NOT LIKE '% - %'),
    payments AS (
        SELECT extract(memo, 'AP pymt - (.*) inv ') AS supplier, extract(memo, ' inv (.*)$') AS invoice_no
        FROM entries WHERE source = 'Cash Disbursements' AND memo LIKE 'AP pymt - %'),
    voided AS (SELECT memo FROM entries WHERE memo LIKE 'Void duplicate entry - %')
SELECT supplier, count() AS rekeyed_paid_twice, round(sum(amount), 2) AS amount, groupArray(entry) AS entries
FROM invoices
WHERE match(invoice_no, '^(R-|A-|CR-)')
  AND (supplier, replaceRegexpOne(invoice_no, '^(R-|A-|CR-)', '')) IN (SELECT supplier, invoice_no FROM payments)
  AND (supplier, invoice_no) IN (SELECT supplier, invoice_no FROM payments)
  AND concat('Void duplicate entry - ', supplier, ' inv ', replaceRegexpOne(invoice_no, '^(R-|A-|CR-)', '')) NOT IN (SELECT memo FROM voided)
GROUP BY supplier
ORDER BY rekeyed_paid_twice DESC
