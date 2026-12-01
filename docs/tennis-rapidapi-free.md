# Tennis RapidAPI free collector

The provider documents 50 calls/day and 4 calls/second for FREE, with REST
fixtures, results, rankings, live events and odds. The real subscription
and all billing limits must be verified in RapidAPI first.

- https://docs.tennis-api.com/getting-started
- https://docs.tennis-api.com/upcoming-and-predictions
- https://docs.tennis-api.com/results
- https://docs.tennis-api.com/live-event-and-odds
- https://docs.rapidapi.com/docs/response-headers
- https://docs.rapidapi.com/v1.0/docs/plans-pricing

## Activation (repository owner only)

In RapidAPI, confirm the active free plan, hard limits that prevent **all**
paid overages, sufficient quota and applicable storage terms. Do not use the
same subscription from other clients while automation is active. The local
ledger cannot measure requests by other apps or charges outside this workflow.
Do not proceed if a provider-side paid overage is possible.

GitHub > Settings > Secrets and variables > Actions:
- Secret: TENNIS_API_FREE_KEY (already configured; never share the value).
- Repository variable TENNIS_API_FREE_HARD_LIMIT_CONFIRMED=true only after
  confirming the billing hard limit.
- TENNIS_API_FREE_AUTOMATION_APPROVED=true to permit hourly collection.
- TENNIS_API_PRIVATE_STORAGE_APPROVED=true only if terms permit retention of
  provider responses. Otherwise aggregate diagnostics only.

First run: Actions > Tennis API free capability check > Run workflow >
main > confirm_free_request. Check offline and private-check jobs. This
uses at most one call with a shared persisted reservation. The hourly job
runs at minute 37 UTC, with at most two calls per rolling hour and 48
reservations per rolling 24h. Reservations are pushed before any call;
failed or cancelled runs do not refund them. If main advances, fail closed.
Unknown remaining quota, low quota, 401/403/429 pause further attempts.
No retry or paid plan activation. Actual schedules may start late.

Hourly families start upcoming singles at page 1; a follow-up page is
requested only when hasNextPage confirms it. Doubles, ATP/WTA results and
ranking pages rotate with targeted archived pre-match odds and player
profiles. Live-list follow-ups rotate recent odds, point-by-point and six-hour
odds history. When no live matches are present, spend the reserved follow-up
on upcoming fixtures or a tournament calendar (including next year in
December). Calendar requests include ranking points and ATP prize money.
Historical odds are sampled, not a complete archive: the endpoint documents
default bookmaker/market filters when omitted. No additional request slots
are allocated. Profile ranking is current, not rank at the date of a match.
The available quota cannot cover all match-detail endpoints every hour.
Data retrieval, source timestamp, and canonical coverage are different.
No provider odds are counted as fresh unless a source timestamp is present;
even the live quote counts are diagnostic, not website coverage.

## Data output

Private Actions artifacts retain summaries and, only with storage approval,
bounded provider JSON responses for one day. They are not committed to dist
or published on the site. Only quota reservations are committed to main.
Public redistribution requires independent approval and a validated mapping
into existing Rallybook match and player IDs. The old hourly site publisher
is unchanged. The live list is singles only. UTR coverage remains unknown.
Do not enable paid model predictions, analysis, or Socket.IO on FREE.

## Completed results diagnostics

Use the documented inclusive two-day results range for each scheduled ATP/WTA
results slot, rather than a single UTC date. Each response is limited to one
page (500 requested rows); `hasNextPage` signals potential missing coverage.
Report results by Bangkok date, with separate normal-score eligibility and
walkover/retirement/default counts. Numeric archive match IDs can change;
compare both participant IDs, tournament edition and round instead. Require
consistent nested IDs and reject ambiguous duplicate identities. Results are
winner-first; historical prices remain in source orientation and are never
counted as fresh quotes. A score syntax check is not validation of tennis
scoring rules. No additional request slots or publication permissions.

## Ranking collection

Use the documented core singles ranking filter `RankingDate:YYYY-MM-DD`
with a Monday cutoff, not the retrieval timestamp, and rotate pages 1–4
(up to 500 rows per page). Each tour has three scheduled ranking slots per
day; the top page is prioritized, with deeper pages rotated and two weekly
slots reserved for the first doubles page. Four requested pages target ranks
through 1800 but do not guarantee that many actual ranked players. Report the
actual list dates separately and do not merge lists from different dates.
Tied positions are possible; distinct player rows and distinct rank positions
are separate counts. The player ranking-history endpoint is sampled with
`months=24` using a stable numeric player ID. Count actual observed months,
without forward-filling missing observations or treating current rank as rank
at match date. No extra requests and no publication of ranking data.
Reference: https://docs.tennis-api.com/rankings

## Live statistics and additional free sources (reviewed 2026-12-01)

The existing live follow-up slot now rotates point-by-point, six-hour odds
history, detailed live match statistics, and recent odds. Statistics use
`/tennis/v2/extend/api/event/get/statistics/{eventId}`, never the core fixture ID.
Report 15 documented paired metrics per observed period (ALL and sets 1–5),
including zero counts, and reject inconsistent sides or invalid denominators.
Missing periods remain unknown; no canonical import and no extra request.
Reference: https://docs.tennis-api.com/live-event-and-odds

Before adding subscriptions, test the existing TENNIS_API_FREE_KEY and its
billing hard limit. Additional provider candidates, not yet connected:

- DataSportsAPI: https://datasportsapi.com/pricing/ — existing DATASPORTSAPI
  secret may already cover this service; confirm the provider and plan before
  use. Free is advertised as 100 requests/day across sports (temporary beta
  1,000/day on some pages), 10/minute, seven days of history; no free odds.
  Useful for fixtures, results, statistics, H2H and rankings. Do not budget
  above 100/day; share a single quota ledger across sports.
- Live Tennis API: https://livetennisapi.com/subscribe/free — 100/day, no
  card; live/upcoming, players and tournaments. Free odds and comprehensive
  historical results are not included. Use only after terms review and
  measured incremental coverage. https://docs.livetennisapi.com/reference.html
- Tennis Database API: https://tennisdatabaseapi.com/documentation/plans —
  50/day, short date window; yesterday's price/statistics access per plan
  table. Verify exact endpoint access and storage/public display rights;
  no bulk replication or competing product. Not recommended for automatic
  archive ingestion without written permission.
  https://tennisdatabaseapi.com/terms
- SportStatsAPI: https://sportstatsapi.com/developers/free-tennis-api/ —
  free non-commercial attribution-required plan; do not use for monetized
  Rallybook without appropriate permission.

No additional account is required for this code change. UTR coverage and
fresh quote improvement remain unverified. Never create duplicate accounts
or bypass limits. Separate source IDs, storage permissions and real observed
coverage must be verified before any public integration.
