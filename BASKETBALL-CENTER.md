# Basketball Center (preview)

This feature branch adds read-only basketball pages without changing the production collector.
Serve the checkout with `python3 -m http.server 8000 --directory dist`.
Open `/basketball-center/` for the league/player JSON dashboard,
`/basketball-analytics/` for quarter analytics, `/basketball-center/archive.html`
for canonical daily fixtures and archived odds, and `/basketball-center/coverage.html`
for the current published coverage report.

## Archive chart semantics

- Select a Bangkok calendar date, league and match, then a market and period.
- Exact comparisons never combine different markets, periods, phases, units or lines.
- Bookmaker view plots named provider/bookmaker series, with a separate graph per selection.
- Overview plots the median per selection and exact observation timestamp, with sample count.
  A bookmaker with the same quote from two named providers counts once. Conflicting
  cross-provider values at that timestamp are excluded; there is no interpolation or carry-forward.
  Bookmaker labels must be identical after case/whitespace normalization to deduplicate them.
- Charts show up to 20 series per selection and 100 observations per series.
  The table shows up to 1,000 latest observations. Filtered CSV exports the whole
  selected market/period table, not just chart points or the chart-only time window.
- CSV uses UTF-8 BOM and separate ICT date/time columns, retaining the UTC timestamp.
  String cells beginning with spreadsheet formula markers are prefixed with an apostrophe.
- The page refreshes from existing files every hour while visible; there is no new
  provider API access, scheduling change, or guarantee of fresh prices.
- Unknown/ambiguous match status is preserved. Missing data is not zero.
- Browser gzip decompression support is required when serving raw compressed assets.
  Missing archive files are shown as unavailable.

## Tests

```sh
python scripts/basketball_period_analytics.py
python scripts/basketball_catalog.py
python scripts/basketball_player_analytics.py
python scripts/basketball_weekly_reports.py
python scripts/basketball_efficiency.py
python -m unittest discover -s scripts -p 'test_basketball*.py' -v
node scripts/test_basketball_coverage.js
node scripts/test_basketball_archive.js
```

CI additionally checks JavaScript syntax. A passing CI run is not an end-to-end browser
or production deployment test. Coverage is measured using the canonical report;
these pages do not themselves increase it. The normalized league/player box-score
bundle still needs a verified source integration.
