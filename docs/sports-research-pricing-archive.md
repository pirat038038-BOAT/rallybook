# Odds A/B Research Studio RC 3

Source design: Odds_AB_Excel2024(1).xlsx, sheets 06 Bookmakers and 09 History Backtest. Original A:E headers and source rows 8–107 retained for the multi-sheet template; the workbook contains 40 populated book quote rows and 30 history rows. No source workbook or personal data is stored in this repository.

- Import Center per module: XLSX, CSV, TSV or paste, header mapping, preview, validation, duplicate rejection, explicit append, filtered CSV export.
- XLSX: named sheet or single-sheet template. Multi-sheet import reads only A:E and the original source range. Formula outputs are recomputed, not trusted. Browser smoke test with the actual workbook remains required.
- Book comparison: each Match ID + bookmaker + recorded timestamp is a distinct quote. Summary uses latest quote per bookmaker in the filtered dataset, not live quotes; ranges are descriptive, no simultaneous executable-price assertion.
- History: Match ID + stage + timestamp; Open/Mid/Close labels are supplied, not inferred. Return no change or ratio when endpoints are absent, repeated or out of order. Open/Close ratios are historical proxies, not entry-price CLV. ROI and entry settlement require a separate verified entry/result dataset and are not implemented here.
- The source spreadsheet has no market field and history has no bookmaker field; use distinct Match IDs for distinct market/source series. Times are local wall-clock source times without timezone conversion. All rows remain in page memory; export before refreshing.
- No private service access, live betting integration, automatic match mapping, or persistent database changes. Existing public research page and hourly updater remain intact.
