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
| 12 Profit Review | Realized P/L, ROI, settled/pending counts, cumulative and drawdown graphs |
| 13 Import Export | XLSX values from the exact template, CSV import/export, XLSX values export, JSON backup/restore, staged preview and duplicate validation |
| 14 Guide Tests | Formulas, assumptions, five source examples and core assertions |

## Import contract
XLSX: Open XML only, 1900 date system, exact `01 Inputs` labels A6:A28 and numeric values B6:B28; `11 Bet Log` row 6 headers, records from row 7. A:H and K are inputs; I:J are derived, ignored even if cached. Other 13 sheet names are displayed, derived modules recompute from inputs/log; charts/styles/formulas are not copied. The import reads values, never executes workbook formulas or macros. XLSX archive/file sizes bounded; encrypted files, legacy XLS, unsupported compression and other layouts rejected. Modern browser needs DOMParser, Blob and DecompressionStream deflate-raw. CSV UTF-8 has header aliases ID/Match ID/Bet ID, Date/Date YYYY-MM-DD, Sport, Market, Selection, Decimal odds/Odds, Stake, Status; Notes optional. P/L and Return ignored. Dates ISO YYYY-MM-DD or XLSX integer serial dates. Status exact Win/Loss/Void/Half Win/Half Loss/Pending. Invalid rows and duplicates prevent entire staged commit; Append checks existing IDs, Replace requires confirmation. No imported file is uploaded or saved. Maximum 10,000 records, 10 MB source. CSV export neutralizes formula-like text; JSON backup schema 1 can be restored through the same preview and Append/Replace flow. XLSX export uses the existing Rallybook writer to generate three value-only sheets (01 Inputs, 11 Bet Log, 12 Profit Review); it does not recreate the original 15 formula sheets. Inputs/Bet Log are re-importable. XLSX output exceeding the 10 MB import limit is rejected. Inputs and Bet Log disappear on reload. No direct live fixture-to-log mapping yet.

## Assumptions and review gates
The original two-way equations assume exhaustive complementary outcomes with identical settlement, full win/loss and no fees, push, commission, limits, or slippage. Score simulation implements full-time examples, not sport/bookmaker-specific rules, retirement, overtime, or real settlement. The source fee field is preserved but not applied, as in the workbook. Model probabilities are independent assumptions; no-vig is not objectively true probability. No live odds, provider identity matching, actual money, or automatic bet execution. Demo input defaults are labelled; Bet Log starts empty. Imports may include demo records; preview warns accordingly. Drawdown is ordered by log row, not time of settlement. Check browser with actual source XLSX before merging or publishing; CI now includes a local Chromium round-trip test with a synthetic compressed XLSX fixture, duplicate checks, export, JSON and XLSX restore; optional actual source workbook path can be passed to node tests/odds-profit-browser.cjs without committing it. Verify latest CI result, then run the optional source-file test privately. Public GitHub source contains no workbook attachment or private logs. Publication to Sites is distinct from GitHub PR/merge; confirm path and static scripts after deployment.

## Follow-up
Fixed a floating-point strict-equality failure (44.99999999999999 vs 45) using tolerance, and aligned scripts with the existing runtime-data/API asset path contract. No modification to hourly data refresh. Explicit confirmation required if importing XLSX/JSON inputs as well as log records. No automatic persistent storage or login yet.
