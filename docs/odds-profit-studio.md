# Odds & Profit Studio — Excel 2024 concept
Source concept: user-supplied Odds_Profit_Studio_Latest_Download.xlsx (15 worksheets; do not commit the workbook or its actual records). The static page is dist/odds-profit-studio.html, linked from rallybook-systems.html. It is a standalone client-side educational simulator, not a real wagering service or a private authenticated workspace. No API keys, provider requests, server writes, storage, database migration, or hourly job changes.

## Worksheet parity
| Source worksheet | Web module |
|---|---|
| 00 Dashboard | 12 KPI cards and realized cumulative chart |
| 01 Inputs | All 23 source settings; decimal odds, independent model probability, stake, scenario, AH/OU |
| 02 Odds Analysis | Implied probability, overround/excess, theoretical hold, proportional no-vig and fair odds |
| 03 Fair EV | Independent model, market comparison, EV and edge, break-even probability |
| 04 Hedge | Equal-return and manual two-way payoff, minimum, ROI |
| 05 Scenarios | 60 default B odds scenarios, configurable 1–500, chart |
| 06 Profit Target | Required exit price and mathematical feasibility |
| 07 Break Even | Exit threshold, probability and minimum P/L |
| 08 Arbitrage | Theoretical two-way math before fees; not cross-book live matching |
| 09 Score Sim | Original 30 full-time score examples, custom score, 1X2, AH Home, O/U, split quarter lines |
| 10 Bankroll | Mathematical Kelly fractions, flat stakes and possible loss |
| 11 Bet Log | Manual add/edit by unique ID, six statuses, computed P/L and return, searchable up to 10,000 records |
| 12 Profit Review | Realized P/L, ROI, settled/pending counts, date/sport/market/status filters, grouped summaries, filtered CSV, cumulative and drawdown graphs |
| 13 Import Export | XLSX values from the exact template, CSV import/export, XLSX values export, JSON backup/restore, staged preview and duplicate validation |
| 14 Guide Tests | Formulas, assumptions, five source examples and core assertions |

## Import contract
XLSX: Open XML only, 1900 date system, exact `01 Inputs` labels A6:A28 and numeric values B6:B28; `11 Bet Log` row 6 headers, records from row 7. A:H and K are inputs; I:J are derived, ignored even if cached. Other 13 sheet names are displayed, derived modules recompute from inputs/log; charts/styles/formulas are not copied. The import reads values, never executes workbook formulas or macros. XLSX archive/file sizes bounded; encrypted files, legacy XLS, unsupported compression and other layouts rejected. Modern browser needs DOMParser, Blob and DecompressionStream deflate-raw. CSV UTF-8 has header aliases ID/Match ID/Bet ID, Date/Date YYYY-MM-DD, Sport, Market, Selection, Decimal odds/Odds, Stake, Status; Notes optional. P/L and Return ignored. Dates ISO YYYY-MM-DD or XLSX integer serial dates. Status exact Win/Loss/Void/Half Win/Half Loss/Pending. Invalid rows and duplicates prevent entire staged commit; Append checks existing IDs, Replace requires confirmation. No imported file is uploaded. Nothing is persisted by default; optional explicit local snapshot described below. Maximum 10,000 records, 10 MB source. CSV export neutralizes formula-like text; JSON backup schema 1 can be restored through the same preview and Append/Replace flow. XLSX export uses the existing Rallybook writer to generate three value-only sheets (01 Inputs, 11 Bet Log, 12 Profit Review); it does not recreate the original 15 formula sheets. Inputs/Bet Log are re-importable. XLSX output exceeding the 10 MB import limit is rejected. Unsaved in-memory Inputs and Bet Log disappear on reload; manually load a saved local snapshot or import a backup. No direct live fixture-to-log mapping yet.

## Assumptions and review gates
The original two-way equations assume exhaustive complementary outcomes with identical settlement, full win/loss and no fees, push, commission, limits, or slippage. Score simulation implements full-time examples, not sport/bookmaker-specific rules, retirement, overtime, or real settlement. The source fee field is preserved but not applied, as in the workbook. Model probabilities are independent assumptions; no-vig is not objectively true probability. No live odds, provider identity matching, actual money, or automatic bet execution. Demo input defaults are labelled; Bet Log starts empty. Imports may include demo records; preview warns accordingly. Drawdown is ordered by log row, not time of settlement. Check browser with actual source XLSX before merging or publishing; CI now includes a local Chromium round-trip test with a synthetic compressed XLSX fixture, duplicate checks, export, JSON and XLSX restore; optional actual source workbook path can be passed to node tests/odds-profit-browser.cjs without committing it. Verify latest CI result, then run the optional source-file test privately. Public GitHub source contains no workbook attachment or private logs. Publication to Sites is distinct from GitHub PR/merge; confirm path and static scripts after deployment.

## Follow-up
Fixed a floating-point strict-equality failure (44.99999999999999 vs 45) using tolerance, and aligned scripts with the existing runtime-data/API asset path contract. No modification to hourly data refresh. Explicit confirmation required if importing XLSX/JSON inputs as well as log records. No automatic persistent storage or login yet. Optional explicit IndexedDB snapshot is now available.

## Local snapshot and filtered reports
One versioned IndexedDB snapshot per origin/browser profile. User explicitly saves, loads or deletes it; overwrite and restore require confirmation. Data is not encrypted, authenticated or synced, and other same-origin scripts can access it. Do not save sensitive information or use shared profiles; keep JSON backups because browsers can clear storage. No autosave or implicit restoration. Delete affects only the saved snapshot, not working memory. Date filters use Bet Log record date, not settlement timestamps. Group by sport, market, month or status; filtered totals, ROI and drawdown are recalculated over selected records in original row order. Export filtered CSV separately. CI exercises filter reconciliation, invalid ranges, filtered CSV and local save/reload/delete with a synthetic fixture. Actual user attachment remains private and requires separate browser validation.

## Match reference extension and calendar reports
Bet Log keeps all 11 original columns in the original order, with five optional appended fields: Match ID, Country, League, Team A and Team B. Bet ID remains the unique record key; multiple records may reference one match. Legacy 11-column XLSX/CSV and schema 1 JSON remain supported. In CSV, an explicit ID or Bet ID takes precedence; legacy Match ID-only files use that column as the record key, not a new reference. Extended metadata is preserved in XLSX, CSV, JSON and local snapshots. Country and league filters and group-by day, ISO week (Monday start, ISO week-year), month, year, country, league or Match ID use the manually entered data. Missing optional metadata is grouped as Unknown. Match ID is a user-entered reference, not an automatically verified fixture association; no live data, price or settlement is imported from the sports pages yet. No network requests are enabled by this extension.

Fixed the previous browser test timeout by explicitly labeling the filter selects for accessibility. Added tests for original and extended layouts, match ID versus record ID, year boundaries and round-trip backup; latest CI should be reviewed before merge.
