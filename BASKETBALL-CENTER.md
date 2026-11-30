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


## Observed league catalog and Excel export

Generate a catalog from the existing canonical archive for a chosen Bangkok date range:

```sh
python scripts/basketball_observed_catalog.py dist/sports-daily/basketball /tmp/basketball-catalog.json --start 2026-11-01 --end 2026-11-30
```

Import the result at `/basketball-center/catalog.html`. Country and gender are kept
as recorded; blank values are unknown. Counts are deduplicated by fixture ID.
Conflicting IDs are withheld. Teams are observed names rather than stable IDs,
and the catalog does not certify league tiers, seasons or worldwide completeness.

To convert a previously generated `basketball-center-v1` bundle to Excel:

```sh
python -m pip install openpyxl==3.1.5
python scripts/basketball_excel_export.py /tmp/center.json /tmp/center.xlsx
```

Twelve worksheets include scope, standings, historical ranks, player summary,
game logs, leaders, team efficiency, observed affiliations, team period logs,
period/H2H summaries, and weekly/monthly team and player leaders. The workbook
has literal text cells, numeric data, filters and frozen headers. Missing
values remain blank. This CLI is not yet a website download endpoint.

Final-score summaries may retain a separately reported non-tied final even when
its period breakdown fails validation. Quarter, half and overtime values remain
missing in that case. Breakdown coverage and reported-final sample count are
separate. Conflicting dated final match IDs are withheld from the dashboard and
its H2H analysis rather than arbitrarily choosing one record.


## Direct archive team history

`/basketball-center/team-history.html` reads up to 31 Bangkok calendar days
from the existing canonical fixture archive (no new provider calls). Numeric
score strings are converted only if they are nonnegative integer strings.
Reported period scores must sum to the final score on both sides.
The page groups period counts without inferring quarters versus halves.

The selected team's form and H2H use the requested final-match window;
missing scores interrupt a streak. Standings and cumulative rank charts
use the entire loaded competition scope, not the H2H/window filter.
Rank order is win fraction, then total point margin, then team name.
Weekly buckets are Monday dates in Bangkok. These are retrospective
observed standings by match start date, not official historical rankings.
Missing archive days are not treated as days without matches. Names are
scoped by recorded country, competition and gender, not stable team IDs.
