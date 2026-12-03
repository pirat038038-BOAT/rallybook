# V1.6.1 — Local Personal Finance Bridge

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
- Cash is now supported as a fourth account kind; five-level categories, budgets, subscription matching, asset/liability net worth and bidirectional import are future steps.

## Tests

Run `node scripts/test-account-database.cjs`. Use synthetic data until browser and security tests are completed.

## V1.6.1 — Cash accounts

Existing vaults initialize empty cash column settings on validation; no existing account is reclassified automatically. Create Cash under the account register. Cash uses enabled fiat currencies in FX Master and two decimal places. Cash-specific fields are cash type and storage reference (masked); optional account class and purpose apply across all four kinds. Use classification/date/unit/status filters in the new group overview. Cash-count comparison is read-only and does not persist a count or generate an adjustment. Cash transfers to other accounts require identical unit and scale. Cash is included in the existing dashboard, portfolio, finance bridge and CSV import/export. The receiver still needs explicit support for account_kind=cash. Cash ledger balances may be negative to expose discrepancies; a cash count cannot be negative. No direct bank or R3.57 integration is performed.
