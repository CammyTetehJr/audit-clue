"""Ask the ledger: a plain-English question becomes one read-only ClickHouse query over every journal line."""

import re

import httpx

from . import config, warehouse
from .narrate import generate

SCHEMA = """ClickHouse database audit_clue (the default). Every table and view has a `dataset` column: always filter
dataset = '{dataset}'. Prefer the views; use ledger only for account-level questions.

entries (one row per journal entry): entry, date, source, doc_no, memo, amount, preparer, preparer_id, approver, approver_id
  source is one of: Sales, Accounts Payable, Cash Disbursements, Cash Receipts, Inventory, Payroll, General,
  Expense Claims, Bank, Property, Treasury. System postings have preparer 'SYSTEM' and an empty preparer_id.
invoices (supplier invoices): entry, date, invoice_no, supplier, amount, preparer, preparer_id, approver, approver_id
payments (payments of supplier invoices): entry, date, supplier, invoice_no, amount, preparer, preparer_id
  Days to pay: join invoices i and payments p ON i.supplier = p.supplier AND i.invoice_no = p.invoice_no,
  then dateDiff('day', i.date, p.date).
sales (sales invoices and credit notes): entry, date, customer, document_no, is_credit_note, amount, preparer, preparer_id
ledger (one row per journal line): entry, line, date, source, memo, account, debit, credit, preparer, approver,
  preparer_id, approver_id. account looks like 'Source account INVENTORY ADJ 001 Stock count variance'.
  Stock count gain (stock found): credit on the account containing 'INVENTORY ADJ'; loss: debit on it.
  Entries have several lines, so count entries with uniqExact(entry).
staff: person_id, employee_no, name, title, department, site, manager (a person_id)
suppliers: supplier_id, name, category (goods, services, equipment), city. Join invoices.supplier = suppliers.name.
delegations: from_id, to_id, valid_from, valid_to, scope. Self-approval is preparer_id = approver_id; outside the
  workflow it needs a delegation with to_id = that person and the date between valid_from and valid_to.
Other memo formats in entries: 'Stock count adjustment SC-2025-Q<n>-SITE-<nn>', 'Expense claim EC-<n> employee <no>',
  'Payroll 2025-MM employee <no>', 'Transfer to property and equipment - <supplier> <kind> charges <quarter>',
  'Wire payment - <payee> <purpose>'."""

# Verified question and query pairs: few-shot examples for the model, and suggested questions in the workbench.
EXAMPLES = [
    ('Which people outside Finance keyed sales, with their title, number of sales and total?',
     "SELECT st.name, st.title, st.department, uniqExact(s.entry) AS sales, round(sum(s.amount), 2) AS total\nFROM sales AS s JOIN staff AS st ON st.dataset = s.dataset AND st.person_id = s.preparer_id\nWHERE s.dataset = '{dataset}' AND NOT s.is_credit_note AND st.department != 'Finance'\nGROUP BY st.name, st.title, st.department ORDER BY total DESC LIMIT 50"),
    ('Stock count adjustments by approver: gains and losses, with totals',
     "SELECT approver, uniqExactIf(entry, credit > 0) AS gains, round(sumIf(credit, credit > 0), 2) AS gained,\n       uniqExactIf(entry, debit > 0) AS losses, round(sumIf(debit, debit > 0), 2) AS lost\nFROM ledger WHERE dataset = '{dataset}' AND position(account, 'INVENTORY ADJ') > 0\nGROUP BY approver ORDER BY gained DESC LIMIT 50"),
    ('Which suppliers had invoices paid within 2 days although they are usually paid after about a month?',
     "WITH paid AS (\n  SELECT i.supplier AS supplier, i.entry AS entry, i.amount AS amount, dateDiff('day', i.date, p.date) AS days\n  FROM invoices AS i JOIN payments AS p ON p.dataset = i.dataset AND p.supplier = i.supplier AND p.invoice_no = i.invoice_no\n  WHERE i.dataset = '{dataset}')\nSELECT supplier, countIf(days <= 2) AS paid_within_2_days, round(sumIf(amount, days <= 2), 2) AS amount_paid_fast,\n       median(days) AS usual_days, count() AS invoices\nFROM paid GROUP BY supplier HAVING paid_within_2_days > 0 AND usual_days >= 25\nORDER BY paid_within_2_days DESC LIMIT 50"),
    ('Who approved their own entries on dates no delegation covers?',
     "SELECT e.preparer, e.preparer_id, count() AS entries, round(sum(e.amount), 2) AS total\nFROM entries AS e\nLEFT JOIN delegations AS d ON d.dataset = e.dataset AND d.to_id = e.preparer_id AND e.date >= d.valid_from AND e.date <= d.valid_to\nWHERE e.dataset = '{dataset}' AND e.preparer_id != '' AND e.preparer_id = e.approver_id AND d.to_id = ''\nGROUP BY e.preparer, e.preparer_id ORDER BY entries DESC LIMIT 50"),
]

PROMPT = """Write one ClickHouse SQL query that answers an auditor's question about the company's books.
Rules: a single SELECT (WITH is allowed); ClickHouse functions only (e.g. dateDiff, countIf, sumIf, groupArray,
extract, toStartOfMonth); give every column in a WITH clause a plain alias (i.supplier AS supplier); filter every table on dataset; LIMIT 200 or fewer; clear column aliases; round money to 2
decimals; order the result so the most relevant rows come first. Return only the SQL, without markdown or comments.

{schema}

Examples:
{examples}

Question: {question}"""

REPAIR = """This ClickHouse query failed. Return a corrected query only, without markdown or comments.

{schema}

Question: {question}
Query: {sql}
Error: {error}"""

READ_ONLY_START = re.compile(r"^\s*(SELECT|WITH)\b", re.I)


class AskError(RuntimeError):
    pass


def ask(question):
    question = " ".join(question.split())
    if not question:
        raise AskError("Ask a question about the ledger")
    if not config.GEMINI_API_KEY:
        raise AskError("Ask the ledger needs a Gemini key (GEMINI_API_KEY)")
    schema = SCHEMA.format(dataset=config.DATASET)
    examples = "\n\n".join(f"Question: {q}\n{sql.format(dataset=config.DATASET)}" for q, sql in EXAMPLES)
    sql = _write(PROMPT.format(schema=schema, examples=examples, question=question))
    try:
        result = warehouse.query(sql)
    except warehouse.Unavailable as e:
        raise AskError(str(e)) from e
    except warehouse.QueryError as e:  # one repair attempt, showing Gemini what ClickHouse said
        sql = _write(REPAIR.format(schema=schema, question=question, sql=sql, error=str(e)))
        try:
            result = warehouse.query(sql)
        except warehouse.QueryError as again:
            raise AskError(f"The query could not run: {again}") from again
    return {"question": question, "sql": sql, **result}


def _write(prompt):
    try:
        text = generate(prompt, model=config.GEMINI_SQL_MODEL)
    except (httpx.HTTPError, KeyError, IndexError) as e:
        raise AskError(f"Gemini could not write the query ({type(e).__name__})") from e
    return clean_sql(text)


def clean_sql(text):
    # Strip a markdown fence and a trailing semicolon; refuse anything that is not one read query.
    sql = re.sub(r"^```(?:sql)?\s*|\s*```$", "", text.strip(), flags=re.I).strip().rstrip(";").strip()
    if not READ_ONLY_START.match(sql) or ";" in sql:
        raise AskError("The question did not turn into a single read-only query; try rephrasing it")
    return sql
