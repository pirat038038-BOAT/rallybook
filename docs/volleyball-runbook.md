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
