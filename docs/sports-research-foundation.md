# Sports Research Foundation V8.4.54

Public read-only companion to the existing private Sports Research V8.4.53.7 at port 8766. Not a replacement. No login changes, research notebook, financial data or provider calls. 25 module navigation entries distinguish existing pages, RC and planned modules.

## Data contracts
- Tennis daily/index.json dates.matches and dates.priced; non-tennis sports-daily/index.json dates.matches and enrichment-health dates pricedMatches only if counts and source timestamps agree and enrichment is not older.
- Date filters include only indexed dates; missing dates are not zero. Snapshot coverage uses all indexed matches in selected dates only when every date has price evidence. This is not worldwide coverage or all markets.
- Fresh primary report is separate, uses today's Asia/Bangkok date and a report no older than 60 minutes; 1x2 football, moneyline otherwise. Not a fresh quote recheck. Research targets 90% tennis / 80% other are goals, not report thresholds.
- Existing Elo RC is not promoted; tennis identity adapter remains pending. No private database or session handling in public repository.

## Verify
Run node tests/sports-research-foundation.cjs and node --check dist/sports-research-ui.js. Use an API-compatible preview server: `/api/data/*` must serve files from `dist/` and `/runtime-data.js` from `dist/runtime-data.js` (same routing as the existing site). A plain Python static server without the API mapping is not sufficient. Verify actual Sites source publication and hosted routes separately. GitHub commit is not proof of deployment.

Next: verify browser and source parity, then canonical tennis ID mapping, leakage-safe archive, and authenticated local RC integration. Do not upload private databases or credentials.

## V8.4.55 RC
Daily, Monday-based weekly, and monthly quality trends, weighted coverage, explicit calendar missing days, invalid counts and missing price evidence, integer gap to research target and UTF-8 BOM CSV export. Coverage denominator is indexed fixtures only. Empty or unavailable reports do not become 0%. The 3660-day limit protects rendering. Fresh report age is checked every 30 seconds without provider requests. Fixed page script paths to comply with existing runtime data bridge. No change to private workspace or hourly workflow.

## V8.4.56 RC
Match-level public explorer reads existing daily gzip snapshots for selected sport and 14 calendar days maximum, two concurrent fetches and 24 MiB compressed/decompressed limits. Per-day failures are explicit. Filters, 100-row pagination and formula-safe UTF-8 CSV; excludes repeated source-scoped match IDs, not inferred cross-source aliases. Tennis registry keys are source IDs only. Snapshot status, score and A/B prices are descriptive, not model training evidence; conflicted score/price hidden and blanked in CSV. No supplements, no source requests, no private data. CI checks real tracked 2026-12-03 daily fixtures of all five sports. Tennis canonical identity, point-in-time evidence and Elo remain pending.

## V8.4.57–58 RC: tennis Elo and experimental dynamic strength
Read at most 31 past calendar days, require every selected day loaded before calculation, two concurrent bounded archive fetches. Exact TennisExplorer HTTPS registry URL and gender-scoped identity; doubles are source team IDs, not individual player ratings. No cross-provider identity promotion. Require Thailand date basis, valid source date, completed score consistent with winner and best-of, reject explicit conflicts. Batch by later of source and Thai day; all ratings start 1500 within the selected window; not point-in-time, no warmup before selection, no live prediction. Select K on training only (30 evaluated examples minimum), require 20 held-out examples and both sides five previous matches. Dynamic uses shared K multiplier by experience (1.5/1/0.75), not optimized on test. No automatic model promotion. Separate genders, discipline and surface. Fixed and dynamic daily history and sample ranking; real tracked fixture smoke tests in CI. Canonical cross-source identity, individual doubles Elo and long-range archive remain pending.

## V8.4.59 RC
CI found 0 eligible tennis records: existing source status code is FINISHED, not COMPLETED. Adapter now matches actual source contract, keeps terminal conflict checks and rejects duplicates even if the competing copy fails eligibility. Real archive acceptance remains a required CI gate. Performance and H2H use exact source-scoped identity, four existing sports history archives and the fully loaded tennis Elo sample, explicit gender/discipline, cutoff exclusive by day and W/D/L. For date-only tennis, expand a latest-N boundary to whole day; no invented intra-day ordering. No home/away, historical rankings, predictions, or point-in-time claims. Real archive CI checks row reconciliation and nonzero eligible results for each sport.

## V8.4.60–63 RC
Odds snapshot audit consumes the filtered, reconciled daily Match Explorer sample, reports loaded/requested days, grouped counts and complete-pair descriptive A/B mean/min/max. Unknown/conflict makes coverage unavailable; no quote timing, opening/closing, implied probability, betting recommendation, or bookmaker claim. Existing Odds History handles timestamped quote/market drilldown. Tennis diagnostics collect only pre-update heldout predictions for identical match IDs/outcomes across Fixed, Dynamic, and neutral baseline; 10-bin reliability, ECE, Brier, log loss, accuracy, weekly prequential reporting and CSV. Weekly grouping is descriptive, not re-training or full rolling/walk-forward optimization. No model promotion. No provider calls or private storage. Existing reconstructed archive limitations apply.
