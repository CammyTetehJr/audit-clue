CREATE DATABASE IF NOT EXISTS audit_clue;

CREATE TABLE IF NOT EXISTS audit_clue.ledger
(
    dataset        LowCardinality(String),
    entry          String,
    line           UInt32,
    line_id        String,
    parent_line_id String,
    date           Date,
    source         LowCardinality(String),
    doc_no         String,
    memo           String,
    account        LowCardinality(String),
    debit          Decimal(18, 2),
    credit         Decimal(18, 2),
    preparer       String,
    approver       String,
    status         LowCardinality(String),
    company        LowCardinality(String),
    company_code   LowCardinality(String),
    preparer_id    String,
    approver_id    String
)
ENGINE = MergeTree
PARTITION BY dataset
ORDER BY (dataset, entry, line);
