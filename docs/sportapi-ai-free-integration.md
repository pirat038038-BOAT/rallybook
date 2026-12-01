# SportAPI.ai free football integration
Configuration: repository secret SPORTAPI_AI_FREE_KEY (never paste it into chat, logs or client JavaScript).
Official documentation: https://sportapi.ai/docs
Terms: https://sportapi.ai/terms
Pricing: https://sportapi.ai/pricing
As of 2026-12-01, free plan is 1,000 requests/day and 7,000/calendar month UTC. Errors count too. No betting odds endpoint is advertised. The provider permits use in own products but prohibits competing raw data redistribution and quota evasion.
 
## Connection test
After this PR merges, open Actions > SportAPI.ai free football connection check > Run workflow on main. One authenticated GET to the current CET/CEST calendar date endpoint; no automatic retries, redirects, secret printing, raw response logging or publication. The job summary reports response validity, distinct leagues, final-score records and numeric remaining daily/monthly quota if supplied. PR runs are offline only. An empty valid feed is not proof of match coverage.
 
## Proposed later collector (not active)
Translate UTC kickoff times to Bangkok calendar dates; fetch both adjacent source calendar dates when necessary. Start with at most 3 requests/hour across all sports and a shared conservative daily/monthly budget, reserving quota before calling and honoring provider headers and 429 cooldown. Cache standings and team metadata separately. Preserve current canonical rows; use exact identity evidence before matching, and keep unresolved source fixtures separate. Publish only the site's needed normalized fields after review, not raw feeds. Verify actual coverage before claiming improvement. Do not add any paid plan or key.

A change to the connection-check workflow merged into main also triggers one initial private connection probe, without a manual click. Ordinary hourly data commits do not trigger it. Automatic reruns skip the API request; manual workflow_dispatch remains available. This is not the recurring collector. The provider confirms that its date calendar uses CET/CEST, while kickoff timestamps use UTC. No possession percentage, xG or betting odds are supplied by this provider.

## Fixture normalization stage

The connection probe uses the same source-scoped fixture parser intended for future ingestion. It preserves provider match, league and team IDs; maps explicit source statuses; converts timezone-aware UTC kickoff timestamps to Bangkok local dates; rejects duplicate IDs and wrong source calendar dates; and preserves unknown or live scores as null instead of presenting them as final. The source-calendar planner returns the CET/CEST dates intersecting a Bangkok day, including daylight-saving changes. This stage remains internal and does not write fixtures to the website, activate additional requests, or merge with existing provider identities. Regression cases use synthetic fixtures until the live schema has been verified.

## Verified connection and private hourly staging

Push workflow run 46636637951 on 2026-12-01 at 11:27 UTC confirmed a successful real fixture request: 78 received, 76 validated, 2 rejected, 14 league IDs, 1 final score; reported remaining quota 998 daily / 6998 monthly. This is one provider calendar date, not 76 newly added canonical matches.

The new optional collector stages only normalized rows in the private repository under data/sportapi-ai-fixtures.json and aggregate diagnostics in data/sportapi-ai-fixture-health.json. It requests the two source dates intersecting today's Bangkok date, at most two reserved requests per UTC hour, with local ceilings of 120/day and 3600/month (actual hourly maximum 48/day), sharing the provider key with manual probes. The reservation is committed and pushed before calls. Invalid plan headers, low remaining quota and authorization/rate-limit failures stop further collection; there are no retries. The main hourly workflow enables private staging when the existing key is set, unless repository variable SPORTAPI_AI_PRIVATE_COLLECTION_ENABLED is set to no. No raw payload or credential is logged, and no dist file or canonical match is modified. Recent validated source-date caches are retained on failures. The public website integration remains a separate future step requiring source identity reconciliation and publication review. CI and production checks required.

## Private fixture overlap audit

The hourly diagnostic writes `data/sportapi-ai-overlap-report.json`. It compares only source snapshots checked within two hours, on the Bangkok date, against the primary daily football file. It reports the source calendar window as complete, partial or unavailable, exact oriented team/league/time candidates, ambiguous or invalid rows, and rows without an exact candidate, grouped by provider league label. No fuzzy matching, reversed teams or shifted times are accepted. An unmatched source row is not proof of a new fixture; an exact candidate is not an authorized cross-provider binding. This diagnostic performs no network requests and changes neither public files nor canonical match identities.

## Seven-day future fixture window

The verified first hourly collection at 2026-12-01 11:45 UTC returned 101 normalized rows across two source dates. Their Bangkok dates were November 30 (12), December 1 (33), and December 2 (56); the latter is not a complete day. The optional new planner preserves both current-day source-date requests and rotates at most one future source date per UTC hour, prioritizing missing dates then oldest snapshots aged at least six hours, through Bangkok day +7. It reports the current-day window separately from the optional future attempt. The hourly reservation cap becomes three (maximum 72/day, 2232 per 31-day month), within existing local daily/monthly ceilings 120/3600 and provider limits 1000/7000. Unused reservations remain charged locally. No publication or automatic cross-provider merging is enabled. Date-specific coverage remains to be measured; empty source responses do not establish global absence of matches.

## Separate schedule on Rallybook's own website

Terms of Use dated 2026-11-27 section 4 permits use in one's own website/app and prohibits competing raw data feeds, quota evasion and key sharing. The board is a minimal normalized schedule projection (no source IDs, credentials, raw payload, standalone API or export), with source attribution. The maintainer enables `SPORTAPI_AI_PUBLICATION_APPROVED=yes` as a repository Actions variable only after confirming intended own-site use; default is no. With the collection switch off or publication gate removed, the next successful projection clears the display. Today and the next seven Bangkok days are eligible; current rows expire after two hours, future rows after twelve hours, and the board itself after two hours. Incomplete source windows are explicitly labeled, including zero returned fixtures. The independent panel works even if the main daily snapshot is absent, and does not change canonical counts, odds, or historical exports. No additional API requests. Verify CI and actual live readback after activation.

## Standings validation

The official documentation at https://sportapi.ai/docs#standings describes `/api/standings/{leagueId}` with season, scope, team IDs, position, W/D/L, points and goals. League ID 1 (Spanish La Liga) also appears in the verified private fixture cache. A new separate workflow tests one private request for that league after merge; only aggregate results are logged. The validator accepts zero and negative points (deductions), checks match and goal arithmetic and rejects duplicate teams/ranks, wrong league IDs and grouped or cup table scopes. Current standings are not historical ranks at the date of a past match. No recurring standings collection or canonical changes yet; live schema evidence is required first.

## Hourly standings staging

Actual main workflow run 46645897660 (2026-12-01 12:25 UTC) verified league ID 1, season 2026/27, 20 of 20 valid team rows, quota remaining 992/day and 6992/month. The optional fourth reserved call per hour rotates one observed domestic league ID from ten explicitly reviewed league labels when both current fixture source dates have been collected successfully. Missing tables take priority, then tables not attempted for 24 hours; unsupported grouped/cup scopes have a seven-day cooldown. Only tables with all received rows valid and contiguous ranks (at least two rows) replace the previous private table cache. The shared reservation limit remains 120/day and 3600/month, with a four-call hourly limit (96/day, 2976 per 31-day month). Provider quota and cooldown safeguards apply. Current tables must not be used as historical match-time standings. No publication or cross-provider mapping of standings is enabled yet. CI and live verification required.

## Current team standings on the separate source board

The source board may display a pair of current standings for scheduled/live fixtures only when both SportAPI.ai team IDs occur in the same validated league table, with a nonempty season and a table age of at most 24 hours. Missing or duplicate team IDs, wrong league, incomplete table or invalid arithmetic leave the cells blank. The board shows rank, points, W/D/L, season and check time. It never substitutes current tables for historical match-time standings, modifies canonical records, or requests additional API data. The existing publication approval switch remains in force. Live coverage depends on the hourly table collection and website readback.

## Standings coverage monitoring

The separate SportAPI.ai source board reports complete current standings pairs by league and selected Bangkok date. The denominator is source fixtures in scheduled/live status that pass the existing freshness filter; the numerator requires both teams to have current rank, points and W/D/L. Completed matches are excluded. Empty active windows show no percentage, not 100%. The checksum-verified publication report additionally records the projected active fixture denominator, complete and missing pairs, and per-date coverage as of projection. These measures are neither canonical league coverage nor odds coverage. No new API requests are required.
