CREATE OR REPLACE VIEW audit_clue.entries AS
SELECT dataset, entry, min(date) AS date, any(source) AS source, any(doc_no) AS doc_no, any(memo) AS memo,
       sum(debit) AS amount, any(preparer) AS preparer, any(preparer_id) AS preparer_id,
       any(approver) AS approver, any(approver_id) AS approver_id
FROM audit_clue.ledger
GROUP BY dataset, entry;

CREATE OR REPLACE VIEW audit_clue.invoices AS
SELECT dataset, entry, date, doc_no AS invoice_no, extract(memo, '^(.*) inv ') AS supplier, amount,
       preparer, preparer_id, approver, approver_id
FROM audit_clue.entries
WHERE source = 'Accounts Payable' AND position(memo, ' - ') = 0;

CREATE OR REPLACE VIEW audit_clue.payments AS
SELECT dataset, entry, date, extract(memo, '^AP pymt - (.*) inv ') AS supplier, extract(memo, ' inv (.*)$') AS invoice_no,
       amount, preparer, preparer_id, approver, approver_id
FROM audit_clue.entries
WHERE source = 'Cash Disbursements' AND startsWith(memo, 'AP pymt - ');

CREATE OR REPLACE VIEW audit_clue.sales AS
SELECT dataset, entry, date, extract(memo, '^(.*?) (?:inv|credit note) ') AS customer,
       extract(memo, '(INV-[0-9]+|CN-[0-9]+)') AS document_no, position(memo, 'credit note') > 0 AS is_credit_note,
       amount, preparer, preparer_id, approver, approver_id
FROM audit_clue.entries
WHERE source = 'Sales';
