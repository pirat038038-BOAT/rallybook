# Volleyball integration / runbook

## Current state
- Daily fixtures, team charts, provisional standings and H2H use the normalized report.
- Price coverage only counts matched A/B quotes from the same bookmaker and instant, observed within 60 minutes of report generation. Provider IDs must be globally unique. Cross-provider identity reconciliation is not yet implemented.
- No configured production data source, confirmed coverage, or live deployment is assumed.

## Local tests
From repository root:
```sh
python -m unittest discover -s scripts -p 'test_volleyball*.py' -v
```

## Direct provider evaluation (fixtures only)
The VolleyballAPI.com adapter follows https://volleyballapi.com/documentation/matches.
The documented free plan allows today and yesterday; do not assume future or historical access.
Set VOLLEYBALLAPI_KEY in your local environment using the provider-issued key. Never commit it.
Run the following from the repo root to generate a separate evaluation report:
```sh
python -c 'import sys,os; from datetime import datetime,timezone; sys.path.insert(0,"scripts"); from volleyball_provider_vba import fetch_dates; from volleyball_report import build_report,publish; from volleyball_daily import TH; now=datetime.now(timezone.utc); data=fetch_dates([now.astimezone(TH).date().isoformat()],os.environ["VOLLEYBALLAPI_KEY"],max_pages=5); publish(build_report(data["fixtures"],data["odds"],now),"volleyball-evaluation.json")'
```
The adapter does not supply odds, league country metadata, or player statistics. Missing fields must remain unknown; do not replace a richer production report with this evaluation. The date parameter uses venue-local dates, so the evaluation may miss fixtures near the Thai date boundary. A full production adapter must address adjacent dates and plan constraints.

## Production normalized feed (existing opt-in workflow)
After review and merge to the default branch, configure repository Actions secrets VOLLEYBALL_FEED_URL and optional VOLLEYBALL_FEED_TOKEN for a licensed normalized HTTPS feed. Set repository variable VOLLEYBALL_FEED_ENABLED=true only after reviewing source and quota, and manually test first. Do not enable until a source is confirmed. The workflow runs hourly at minute 17, subject to GitHub scheduling delays. Production hosting deployment is separate.

## Acceptance gates
- All regression tests pass and browser pages render with actual report.
- Data source permission, quota, pagination completeness and timezone boundaries verified.
- No stale or missing prices counted as fresh. Confirm coverage from actual data (goal >=80%, not guaranteed).
- Confirm provider IDs, official league rules and deployment path before merging or publishing.

## Cross-provider odds mapping
The normalized feed may include a match_aliases array. Each alias must use globally unique, namespaced IDs and must be reviewed against both teams, competition, start time and discipline. Example schema (illustrative IDs only):
```json
{"match_aliases":[{"external_match_id":"odds-provider:42","match_id":"fixture-provider:123","reverse_sides":true}]}
```
reverse_sides is true only when the external A corresponds to the canonical B. Handicap lines must already be expressed from the external A perspective; reversing a match reverses the handicap sign, but never the total-points or total-sets line. Do not use name-only fuzzy matching. A mapping conflict aborts the refresh. Unmapped quotes are skipped and counted on the dashboard. Mapping counts refer to quote rows, not fixture counts or coverage.

## Frontend syntax check
Run `python scripts/check_volleyball_frontend.py` with Node installed. This checks JavaScript syntax, not browser layout or real API behavior.

## Optional player and rally data
The authorized normalized feed can supply these optional arrays in addition to fixtures, odds and match_aliases. Example shape only:
```json
{
  "players": [
    {"source":"provider","player_id":"p1","name":"Example",
     "nationality":"TH","position":"setter","height_cm":180,
     "current_team":{"team_id":"t1","name":"Example club","as_of":"2026-11-30T10:00:00Z"},
     "appearances":[{"match_id":"provider:m1","team_id":"t1","points":0,"assists":20}]}
  ],
  "point_history":[
    {"source":"provider","match_id":"provider:m1","set":1,"scores":[[1,0],[1,1],[2,1]]}
  ]
}
```
The player source and match source must agree. Appearances must refer to completed matches and a participating team. Metrics are optional nonnegative integer counts: points, attack_points, block_points, aces, digs, assists and receptions. Missing values are excluded from the average, not treated as zero. The current-team field must be explicitly dated; team appearances do not establish transfer dates or current contractual affiliation.

Rally scores are cumulative A/B scores from the beginning of each set; exactly one side must gain a point on each rally. Missing sequences are not fabricated. Only a terminal score matching the provider set result is labeled complete. Rules currently assume standard indoor best-of-five and beach best-of-three; other formats need a separate rules adapter.

Player profiles and rally history are retained in the report for matches still available. Both pages require actual provider data; neither uses demo data in production.

## Data quality monitoring
Open dist/volleyball/quality.html via the site server after a report is generated. Coverage is grouped by Thai match date, discipline, fixture provider, country and league ID. Only scheduled and live fixtures in the input feed are counted; this is not a measure of completeness against all worldwide volleyball fixtures. No-data groups do not count as 100% coverage.

The missing-price table distinguishes no accepted quotes, wrong phase, stale quotes and incomplete pairs. A missing quote may reflect provider coverage, a rejected price, an unmapped ID or retention limits; inspect mapping counters before concluding that the upstream source has no prices. The reason is a diagnostic category rather than a guaranteed root cause. Filter to below 80% and export the issue rows as CSV for investigation.

## Coverage history
The report retains the last successful snapshot in each Thai-local hour for 90 days, separately for all, indoor and beach. Daily/monthly percentages are weighted by eligible fixture observations (covered observations divided by eligible observations), not unique fixtures, and not a simple average of percentages. Missing hours are not fabricated; zero eligible fixtures yield null coverage. The quality page graphs the latest 30 recorded periods per scope and marks the 80% threshold. This history starts only once successful refreshes occur.

## Secure feed URL
Both normalized-feed and direct-provider fetchers reject HTTP redirects, including cross-origin redirects, to prevent forwarding bearer credentials. Configure the final HTTPS endpoint; do not embed credentials in the URL. Do not treat a rejected redirect as a transient server error.
