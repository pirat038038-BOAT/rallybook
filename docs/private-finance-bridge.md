# V1.6.2 — Local Personal Finance Bridge

The public repository contains code only. The private vault runs at localhost:8767; the R3.57 finance workspace is separately installed at localhost:8765. The existing finance workspace source/import schema was not available in the inspected default branch or finance branch search. No R3.57 database writes, migrations, endpoint calls, credentials or direct import compatibility are claimed.

## Workflow

1. Open the local account vault and reveal the account details. Under Personal Finance Integration, manually pair each account with a unique non-sensitive reference such as FIN_BANK_001. Do not use actual account numbers or login information.
2. Enter a planned ending balance for the account and assessment date. Compare it against the ledger balance as of that date. Missing plans stay unknown. Units and scale must match; no cross-currency aggregation.
3. Select date, account type and unit, then explicitly export the desired CSV. Both exports are plaintext financial data; keep them outside GitHub and do not publish.
4. Use these files for local reconciliation. A receiver adapter must be implemented and tested against the actual R3.57 source before importing them. Do not import the balance snapshot as a transaction or apply the same ledger delta twice.

## Contracts

- `rallybook.balance.v1`: schema, account_ref, account_kind, unit, scale, as_of, actual_balance, planned_balance, variance. Snapshot identity: account_ref + as_of + unit + scale. It is a balance, not a transaction. Blank plan/variance means unavailable.
- `rallybook.ledger.v1`: schema, transaction_id, side, account_ref, date, type, unit, scale, amount, fee, signed_balance_delta. Receiver must deduplicate by transaction_id + side within this source vault; use explicit source-vault namespace if several vaults are imported. Transfer sender and recipient share an ID; receiver fee is zero and sender pays recorded fee. A filtered export may contain only one side. The delta already includes the fee; do not subtract the fee twice.
- Amounts are decimal strings, not binary floats. Current ledger scale is 2 for non-crypto and 8 for crypto; crypto remains coin quantity, not fiat value. Existing opening balance is assumed to precede all transactions.
- No names, addresses, notes, login credentials, wallet addresses or real account numbers are intentionally exported. External account refs are user-entered; never use identifying values. Transaction IDs and balances are sensitive too.
- Corrections, deleted transactions, changed mappings and repeated snapshots require explicit reconciliation in the receiver. This version does not sync tombstones or revisions and does not implement receiver-side deduplication.
- Cash is now supported as a fourth account kind; budgets, subscription matching, asset/liability net worth and bidirectional import are future steps.

## Tests

Run `node scripts/test-account-database.cjs`. Use synthetic data until browser and security tests are completed.

## V1.6.1 — Cash accounts

Existing vaults initialize empty cash column settings on validation; no existing account is reclassified automatically. Create Cash under the account register. Cash uses enabled fiat currencies in FX Master and two decimal places. Cash-specific fields are cash type and storage reference (masked); optional account class and purpose apply across all four kinds. Use classification/date/unit/status filters in the new group overview. Cash-count comparison is read-only and does not persist a count or generate an adjustment. Cash transfers to other accounts require identical unit and scale. Cash is included in the existing dashboard, portfolio, finance bridge and CSV import/export. The receiver still needs explicit support for account_kind=cash. Cash ledger balances may be negative to expose discrepancies; a cash count cannot be negative. No direct bank or R3.57 integration is performed.


## V1.6.2 — Transaction category master

Five fixed roots (income, expense, internal transfer, investment/trading, adjustment/other), with editable children to depth five and up to 2,000 nodes including roots. Optional presets install only missing nodes; legacy transactions remain unclassified. Assign one compatible category to each transaction (including historical records) with stable IDs. Category changes do not change balances. A transfer is classified once, not as both income and expense; its fee stays in the existing ledger. Deposits and withdrawals alone do not prove income or expense. Rename preserves references; delete only unused leaf nodes; no reparenting or automatic historical categorization.

Use Reveal to access the master, cascading transaction selectors and descendant filters. Regular ledger CSV accepts an optional categoryId referring to an existing node in the same vault. Export the separate category master CSV for reference; it is not a category master import. Encrypted backup preserves the complete hierarchy. The Finance Bridge v1 CSV remains unchanged, and R3.57 category synchronization is not implemented. Category names and CSV files may be sensitive; do not publish them. Next: categorized income/expense reports, then budgets.

## V1.6.4 — Expense budgets

Create independent daily, Monday–Sunday weekly, calendar-month or calendar-year expense limits for a category (including its descendants), unit/scale and either a specific account or all accounts in that unit. Each unique scope/period has one editable plan. Actuals count classified expense principal through the selected as-of date, not fees, transfers, investment, adjustments or uncategorized movements. A report date range selects overlapping plans; it does not prorate their amounts or truncate their actuals to the display range. Parent/child, account/all-account and different-period budgets can overlap; never add them together. Zero budget has undefined usage percentage, and any positive actual exceeds it. Near limit starts at 80%. Future plans are explicitly marked. No automatic recurring budget creation, spending controls, alerts outside the page or revision audit history. CSV is plaintext; keep it local. Budget references prevent account/category deletion while still in use. Maximum 5,000 plans; actual browser storage capacity remains unverified.

## V1.6.5 — Planned vs Actual Cash Flow

Create dated manual income, expense, other deposit/withdrawal and same-currency transfer plans, with optional same-currency fees. Only enabled fiat accounts with scale 2 are supported; crypto is excluded. Plans are independent of expense budget limits, balance targets and ledger entries; they do not generate payments or transactions. Compare actual and planned flows through the same as-of date, and separately display the full-period plan. Actual income/expense is determined by explicit category; unclassified flows still affect net cash movement. Internal transfers cancel for selected accounts except fees. Forecast = recorded balance at the as-of date + all subsequent planned movements up to each report endpoint (including plans before the displayed range but after the base). Actual transactions dated after the base are excluded, and elapsed plans are not added to actual balances. Saving rate = (classified income - classified expense - all fees) / income; undefined when income is zero. Forecast minimum and negative flags are sampled period-end balances, not an intraperiod or per-account solvency guarantee. Select yearly reporting for a 30-year range; maximum 120 report points, 10,000 manually dated plans. No interest, inflation, automatic recurrence, plan-to-actual transaction matching, or actual payment execution. Reports are local; CSV is plaintext. Existing account and category structures are retained. No direct R3.57 integration.
