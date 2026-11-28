INSERT INTO audit_clue.ledger
SELECT
    '{dataset}',
    `Entry number`,
    toUInt32(`Line`),
    `Line ID`,
    `Parent line ID`,
    parseDateTime(`Posting date`, '%m/%d/%Y')::Date,
    `Source`,
    `Document number`,
    `Memo`,
    `Account`,
    toDecimal64OrZero(`Debit`, 2),
    toDecimal64OrZero(`Credit`, 2),
    `Preparer`,
    `Approver`,
    `Status`,
    `Company`,
    `Company code`,
    `Preparer ID`,
    `Approver ID`
FROM url(
    'https://audit-clue.exe.xyz/api/{dataset}/downloads/ledger',
    'CSVWithNames',
    '`Entry number` String, `Line` String, `Line ID` String, `Parent line ID` String, `Posting date` String, `Source` String, `Document number` String, `Memo` String, `Account` String, `Debit` String, `Credit` String, `Preparer` String, `Approver` String, `Status` String, `Company` String, `Company code` String, `Preparer ID` String, `Approver ID` String',
    'gzip'
)
