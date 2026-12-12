# Volleyball set analysis V4.7

The analysis route is `sports.html?sport=volleyball&section=analysis`.
It reads a compressed projection from the retained public daily archives through
the same data endpoint as the existing sports pages. The hourly five-sport
workflow rebuilds the projection after its existing collectors complete. The
projection uses no API credentials and makes no provider requests. The derived
feed preserves its last published copy if input validation fails. The archived
results, prices, provider evidence and SQLite schemas are preserved.

## Eligibility and denominators

- Match results require an explicit indoor or beach format, a regulation final,
  two stable participant IDs, an exact Bangkok archive day and a timezone-aware
  observation after kickoff. Participating teams stay in their provider,
  discipline and gender scopes. Published match aliases can deduplicate a
  previously linked fixture. Contradictory finals are excluded.
- Wins, sets won/lost, straight-set results and deciding sets can use the final
  set totals. Point averages, deuce and first-set statistics use only complete
  valid set sequences. Average points use the actual number of observed sets.
  Comeback frequency uses all matches with a verified full sequence.
- Team form and H2H filters use the time the result was observed, not the
  kickoff, as the earliest inclusion time. Missing earlier snapshots cannot be
  reconstructed from a later archive. Home and away mean the listed sides.
- Season values come from an explicit season field or an ESPN season context
  with the same participant IDs and verified feed key. Future or cross-scope
  data is not used as a fallback.
- League standings use the already published provider tables and their own
  observation timestamps. The local SQLite ranking center draws trends from
  existing dated snapshots scoped by series and entity. Calculated set
  statistics never populate those ranking series.
- Dashboard inventory describes the local archive. Coverage has no worldwide
  denominator. Odds remain available in the existing odds history.

## Verify locally

From a checkout with the retained archive files:

```sh
python scripts/build-volleyball-set-analysis.py --report
python scripts/test-volleyball-set-statistics-v47.py
python scripts/test-volleyball-daily-monitor-v4.py
node scripts/check-volleyball-set-analysis.cjs
```

To exercise the website in Chromium, build the local gzip without `--report`,
then run `scripts/check-volleyball-analysis-browser.py` with Python Playwright
and Chromium installed. Set `RALLYBOOK_BROWSER_BIN` for an installed system
Chromium. The test serves assets from the local checkout, checks desktop and
mobile layouts and verifies that the Daily page does not eagerly download
the analysis bundle.

The existing monitor can measure the current Bangkok-day archive without
making a provider request:

```sh
python scripts/volleyball_daily_monitor_v4.py --archive-root dist/sports-daily/volleyball --require-fresh
```

The monitor emits an explicit missing, invalid, empty, stale or fresh state.
The freshness gate continues to fail when the current archive has no observed
row in the preceding 60 minutes.
