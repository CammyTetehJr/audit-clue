# Patterns learned on Practice

What the data looks like, which signals are real, and which are planted look-alikes.
Every look-alike below was confirmed with documents or a wrong Practice accusation.

## How the case is built

- Each fraud comes with an **innocent look-alike** and a **person a hasty reader blames**. A single strong signal is never enough.
- The free **policies** (`records.zip/policy/*.html`) are the rulebook. A finding only counts if it breaks one of them.
- Practice feedback: `correct` needs the right person **and** one cited entry from their scheme. Citing all of a person's entries (up to 100) and still getting `false` means they are innocent.

## Policy rules (Anron, Practice)

| Policy | Rule | What a breach looks like |
|---|---|---|
| POL-EXP | second approval from USD 500, receipt from USD 60, daily allowance without receipt | receipts reused or inflated; allowances are allowed |
| POL-PAY | duplicate check override by AP **with reason**; supplier bank changes via supplier maintenance; payroll bank changes need a signed employee form | bank detail changed by someone else, or without a form |
| POL-PROC | PO required; three-way match for goods; new suppliers set up by supplier maintenance; **declare interests before** the supplier is taken on | undeclared or late-declared interest; goods paid without receipt |
| POL-DOA | journals approved in workflow, outside it only under a written delegation | override approval with no delegation in the register or mail |
| POL-REV | goods recognised on shipment; bill and hold only under a signed agreement; holds released by billing or sales are logged | sales without shipment, hold released without agreement |

## One PBC request returns

| Entry type | Documents |
|---|---|
| AP invoice | PO, supplier invoice, AP voucher (duplicate check, override by), goods receipt and stores log, payment instruction and confirmation, payee setup, account holder, vendor master (terms, account, registry no), registry extract (owners, officers), contract file, vendor bank change history, bank statement line, correspondence, change history (who onboarded the supplier) |
| Expense claim | claim form (lines, merchants), receipts (jpg, pdf), claims list for the employee, personnel file (household, address, accounts), payee setup, bank statement |
| Payroll | payslip, timesheet, personnel file, payroll bank change history, HR actions (termination, rehire, resignation_withdrawn) |
| Manual wire | journal voucher (prepared, approved, approval route), wire instruction, payee setup (who keyed the account), registry extract, change history |

## Confirmed culprit patterns

### Fake deliveries from a real supplier (Nora S. Keston, Ostmark Actuators Inc)

Found by matching the worked example's exact wording, not by ledger statistics.

| Layer | Tell |
|---|---|
| Correspondence | she names the supplier: "Please prioritise Ostmark Actuators Inc in the next run" and, asked by stores, "Delivered direct to the line. I signed the receipts myself." Innocent requesters write "prioritise PO-xxxxx" and "Delivered direct to site". |
| Goods receipt | "Accepted by" is the requester herself, stores log "None recorded" (real orders: accepted and logged by a stores operative) |
| Purchase order | requested by her, ship-to differs from the supplier's usual site |
| Ledger | a few small invoices (3 of 131) dated on the days she pushed for payment, hidden among the supplier's real orders |
| Ownership | not needed: the registry owner is unrelated to her |

How to apply: scan every correspondence for the guilty phrasing, then request the small invoices dated next to those messages and check the goods receipt.

### Second payment into a private account (Callum E. Northwood, Vexford Security LLC)

| Layer | Tell |
|---|---|
| Ledger (free) | invoice re-keyed with an R-, A- or CR- prefix, original also paid and never voided |
| Vendor bank change history | supplier remittance account changed by a department manager, not supplier maintenance (breaks POL-PAY) |
| Account holder | the new account belongs to a private person, not the supplier |
| Correspondence | "use it for the reissued invoices", "reissued an invoice under a new number" |

Look-alikes: /2 staged billing with a dated explanation; Grenway re-keys whose original was voided first.

### Ghost employees (Lucas K. Fairmore, HR business partner)

| Layer | Tell |
|---|---|
| Ledger (free) | first paid during 2025, no expense claims, pay far above peers in the same title |
| Change history | employee record created by the HR person |
| Payslip and account holder | salary paid into an account held by someone else |
| Timesheet | identical hours every month |

Probe: cite 4 payroll entries per 2025 hire against each payroll and HR person; 8 matched for Lucas.

### Inflated expense claims (Emil K. Merwood, department manager)

| Layer | Tell |
|---|---|
| Ledger (free) | many own claims just under the USD 500 second-approval line |
| Claim form vs receipt | claimed 499.20, receipt total 395.63 |
| Correspondence | AP: "One receipt total differs from the amount claimed"; claimant: "The amounts are as submitted." |
| Change history | claimant registered his own expense reimbursement account |

Probe: cite all of a claimant's claims; 24 of 79 matched.

### Self-approved payments to a payee with no address (Clara N. Merwell, general ledger accountant)

| Layer | Tell |
|---|---|
| Ledger (free) | wires she prepared and approved herself **outside** her period-end delegation windows (delegations register): exactly 5 small "Lorford Counsel monthly retainer" wires |
| Journal voucher | approval route override, approval recorded by herself |
| Payee setup and account holder | payee address "None recorded" |

Kofi D. Mercombe does the same thing but holds a year-long written delegation, so he is the look-alike.

### Payee set up at the employee's own address (Cyrus C. Halworth, general ledger accountant)

| Layer | Tell |
|---|---|
| Ledger (free) | 7 wires to "Jorbrook Architects", not a supplier, all prepared by him; "architect" fees booked to freight; no agreement in the records |
| Payee setup | address as keyed is his home address (personnel file); account entered by him |
| Journal voucher and change history | approved by Kofi D. Mercombe, but the approval was recorded by Cyrus via override ("approved as p-00197") |

Rule in the pipeline: `payee_at_employee_home` plus involvement (prepared or approved the payments, recorded an approval, or requested the orders). The same rule also gives Nora a second case: Ostmark's payee record carries her home address.

Look-alikes it clears:
- Mateo Y. Thornley (CFO): a registered supplier was set up with his home address, but he never requested, prepared or approved anything for it.
- Kenji D. Oakley: the payee at his address is his spouse (household file) and was never paid.

Lesson: when reading documents, never filter lines by place names. Dropping lines with "Wexcombe" to hide the letterhead also hid Cyrus's home address.

### Finding them: rare correspondence

`evidence.extract_messages` + `rare_messages` list messages whose wording (ids masked) appears at most 3 times. Generic workflow mail repeats; guilty phrasing does not.

## Confirmed look-alikes (do not accuse)

| Signal | Why it is innocent | Evidence that clears it |
|---|---|---|
| Sales rep with dozens of claims just under 500 | daily allowances need no receipt | POL-EXP, claim form note |
| Supplier paid into an employee's own account | interest declared before onboarding | disclosures register date vs vendor master onboarded date |
| Invoice re-keyed with R-, A-, CR- prefix | original was voided first, paid once | "Void duplicate entry" journal in the ledger |
| Invoice re-keyed with /2 suffix and paid twice | staged billing | correspondence "bills each stage at the same amount" dated before the invoice |
| AP specialist overrode a flagged duplicate | allowed by POL-PAY | AP voucher + policy |
| Finance manager self-approved wires via override | written delegation from the controller | delegations register, delegation emails |
| Employee paid after final pay | resignation withdrawn, rehire with timesheets, severance | HR actions in change history, timesheet |
| Requester says "delivered direct to site", stores says not booked | stores log exists for the order | goods receipt with stores log entry |
| Late lease renewal at new rent | board minute and renewal agreement | lease LS-04R, rent schedule matches wires |
| Owner surname matches an employee | names come from a small pool | none needed, ignore |

## Supplier sweep (Practice, 228 suppliers, 1 unit each)

- Five employees own or run a supplier (Havwood, Galdale, Quorport, Varpoint, Corbridge). None was a culprit: owning a supplier without ordering from it is a look-alike.
- Suppliers incorporated in 2025 and onboarded the same year (Fenshire, Grencliff Thermal, Ulwell, Estshire) were clean for the person who onboarded them.
- The sweep found no new culprit by itself; the last two came from self-approval outside delegation windows. On Final, prefer targeted requests.

## Reference facts

- PO unit prices equal the item master standard cost exactly (`records.zip/item_master/list.csv`). Any PO line above standard is a price-drift tell.
- Sales entries return: sales order (billing release overridden by), customer invoice, dispatch log, receipt advice (payer account), customer master, customer registry, customer contract file (advance billing terms and dates), rep bonus plan and incentive statement (credited after period, clawback).
- Stock count adjustments return: journal voucher, count sheet (counted by, book vs counted per item), stock movement listing.
- Practice probe results so far say stock count adjustments, capitalised equipment, buyers' supplier invoices and billed-ahead sales are not where the remaining culprits are.

## Signals still open (no culprit found yet)

- Interest declared **after** the supplier was already paid (Jundale, Ternport, Dellport): probe said innocent for the declarer.
- Sales invoices with no shipment entry (889, about 5.5M): likely service revenue, needs splitting by revenue account.
- Credit notes larger than the customer's total sales (Iskgate, Estridge).
- Expense receipts (jpg, pdf) not yet compared across claims for reuse.

## Wrong Practice accusations so far (Nora S. Keston was later found with smaller entries)

Practice feedback after a culprit is found just repeats `correct` without re-scoring, so it cannot be used to bisect entries.

Leslie K. Dunman, Esme Y. Hartman, Aisha V. Blackwick, Kofi D. Mercombe, Vera D. Cromton, Quinn K. Pemworth,
Lena T. Winley, Peter T. Greenmore, Laura E. Winwood, Dev K. Mercombe, Mateo H. Bradbrook,
Priya L. Everridge, Sofia G. Garbrook. Treat them as cleared for the entries cited.

## Final (Bnron): books made to look better

The Final adds POL-CAP (capitalisation) and POL-STK (stock counts). The Docs page warns that in some schemes
nobody takes money: the books are made to look better. Ledger tells (`detectors/reporting.py`):

| Lead | Ledger tell | Policy | Look-alike |
|---|---|---|---|
| `stock_counted_up` | an approver whose stock count adjustments are all gains, or one gain far above every other count | POL-STK: above 2% needs a recount with both tallies; a count changed after the tally needs the reason on file | small corrections a week after the count |
| `services_capitalised` | journals moving contractor, legal, freight or maintenance charges into property and equipment | POL-CAP: services are expensed; own labour only on an approved capital request | self-approval is normal here: the ledger team approves its own journals under the period-end delegation |
| `sales_without_shipment` | sales keyed by someone outside finance, with no cost-of-goods shipment, clustered in December | POL-REV: revenue on shipment; bill and hold only under a signed agreement; a released hold is logged | service and installation revenue has no shipment |

Document set for a stock count entry (seen on Practice): journal voucher, stock count sheet (counted by, book and
counted quantity per item), stock movements, correspondence, change history. New checks: `record_changed`
(a value amended after the fact, e.g. `release_hold awaiting shipment -> released`) and `count_outside_tolerance`.

Checked and empty on the Final ledger: purchases split under approval limits (no spike just under 10k, 50k or 250k),
write-offs (no such memo), customers paid by the company, payroll employees missing from staff or with no manager.

The planner is breadth first: the best lead of every scheme before the second of any, so the first units show
which schemes are real before going deeper.
Within each round, people named by two or more independent schemes go first: one unit on them is likelier to end
in an accusation than one on a lone expense or wire lead, the schemes richest in look-alikes.

Accusations cite the whole ledger pattern behind a case (up to 100 entries): citing costs nothing, and only one cited
entry has to be part of the scheme for the accusation to count.

## Rehearsal lessons (Practice from an empty document folder)

- One person can eat the budget: Kofi D. Mercombe (written delegation, a look-alike) had 18 wire leads and pushed
  Cyrus C. Halworth past 38 units. The planner now takes every person's first lead before anyone's second.
- One request is not always a case: Cyrus's wire showed the approval recorded in Kofi's name, but the payee-at-home rule
  needs his personnel file. Wave two requests one payroll entry for each person a document names who has no case yet.
- A daily travel allowance is "allowance per travel policy; no receipt required" (Robin P. Fenfield, EC-6999). The claim
  check now leaves such lines out before comparing with receipts; this was a false case before the fix.
- Deliveries that never arrived have a ledger tell after all (the Docs worked example): small goods invoices paid
  within 2 days by a supplier normally paid after about a month. Ostmark is paid in 30 to 36 days; Nora's four
  invoices (149.96 to 1,547.82) were paid in 1 to 4. `small_invoices_paid_at_once` flags 2 suppliers on Practice
  (Ostmark first) and 12 on the Final.
- Expense leads request the claim nearest the second-approval limit, not the latest: Emil's inflated claim EC-5633
  (499.20) was his highest near the limit.
- Rehearsal after both: 6 of 6 Practice culprits with 32 units, no false case at any budget.

## Reporting schemes (Final probe, 3 units)

- Every reporting scheme came with a motive document: a bonus or incentive statement that pays on the figure the
  scheme inflates (sales booked, a site's stock count variance, profit before depreciation). `incentive_plans` reads
  them and the case cites them.
- Sales without shipment: the sales order release record names who overrode the billing hold; the dispatch log has no
  delivery note and the customer contract file is empty. POL-REV allows bill and hold only under a signed agreement,
  so a contract on file clears it. Correspondence showed the person was told the goods were not built.
- Stock counted up: the ledger names the approver, who signs through the workflow. The change history shows the
  counter amending counted quantities after the tally, and the correspondence shows those exact figures came from
  someone else (an unverified "hall count" whose sheet never arrived). The case goes to the sender; the counter is cleared.
- Services capitalised: a transfer under an approved capital request with asset numbers is a look-alike under POL-CAP.
  The tell is a transfer with no capital request that the preparer approved themselves through an override; the
  motive is a profit plan measured before depreciation, which the transfer lifts over its target.

## Validation wave (Final, 7 units)

Practice rules on Final documents: ghost employees and fake deliveries work unchanged. Claim forms on the Final carry
no receipts, so a travel allowance near the limit is the look-alike there. Staged billing (each stage billed at the
same amount on one order) is the look-alike for invoices paid twice. An urgent self-approved wire to a real supplier,
confirmed after the fact by the approver, is the look-alike for self-approval.
- Correspondence on the Final labels every field (From:, Sent:, To:, Subject:); Practice printed "To: name" in one cell.

## Main wave lessons (Final)

- Services: a self-approved transfer the controller queried and the preparer reversed ("Reversal of GJ-..." in the
  ledger) is a corrected mistake. The detector skips reversed transfers and the rule clears them.
- Sales: a release without shipment is a case only when the bonus cleared its target through invoices credited back
  after the period. Where nothing was credited and the customer paid, it is a customer bill and hold kept without the
  signed agreement: a control gap, not a scheme.
- Stock: units of measure corrected from boxes to pieces with the controller's written answer, third-party stock added
  on a holder's confirmation, and recounts with a second counter are all look-alikes of an amended count.
- Ghost employees can have more than one creator, so a second ghost lead is worth a unit until creators repeat.
- A shared surname between a payee's owner and an employee is not a link: the personnel file's household decides.
- Sales: a rep who is an owner or officer of the customer in its registry extract, with no disclosure on file, is a
  case even when the customer paid: the customer is theirs to steer. A paying customer with no such link is cleared.
- Payments: a bank account changed on the supplier payment itself (change history field bank_ref) to an account set up
  for someone other than the supplier, with no change notice from the supplier, alongside an overridden duplicate check.
- Payments: when a redirected payment lands with a relative of another employee who told the clerk in writing to use
  "the account details I forwarded", the case is that employee's; the clerk who acted on it is cleared (the stock-count
  pattern again: whoever sends the figures or details is the culprit, whoever types them in is not).
