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
