# Badminton tournament and data quality dashboard

The existing sports detail build produces `dist/sports-detail/badminton/data-quality.json.gz`. No additional provider requests are made. The daily subset uses canonical match IDs resolved from the daily fixture archive, excluding supplemental-only fixtures that have not been incorporated into the archive.

Odds coverage = eligible scheduled/live/completed non-conflicting fixtures with two finite decimal prices >1 and source/check timestamp, divided by eligible fixtures. This is a two-way A/B price measure only, not all bookmakers or all markets. The target marker is 80%. Score and rank coverage use confirmed completed matches as denominator; the game check covers regular 21-point best-of-three matches only. Zero denominators display no sample, not 0%. Global match coverage cannot be inferred from the archive.

The calendar groups reported upcoming fixtures by competition label and country, with observed dates and status counts. These are not authoritative tournament edition dates or confirmed bookings. Cancelled and postponed fixtures are separate statuses. No invented event dates. The page shows 7/30/90/all observed future days and links to the daily fixture board.

Tests: `python scripts/check-badminton-data-quality.py` and `node scripts/check-badminton-data-quality.cjs`. Rebuild through `python scripts/build-sports-details.py` or the existing hourly data workflow. No new scheduler or live BWF feed is added.

## Freshness monitoring
Separate from historical A/B availability, active scheduled/live canonical fixtures from today onward are classified as fresh (selected current match-winner quote from the same named bookmaker checked at most 3600 seconds ago), stale, missing, or unverified. Opening/closing observations, future or invalid timestamps and last-price-change observations do not qualify. This measures the selected archive quote, not every available quote; provider grouping identifies the fixture source, not the bookmaker. The dashboard exposes searchable gaps and match detail links. No additional API requests are made.

## Multi-quote coverage (v2)
The freshness report considers the selected archive quote plus independently complete match-winner observations on raw daily rows that resolve to the same canonical ID, date and start timestamp. It never combines individual sides across quotes. Conflicting or unmatched rows are excluded; a stale selected quote does not mask another fresh eligible offer. The selected display price is not changed. The dashboard offers today-only and today-forward scopes, measured at report generation. This is not a claim of market-wide coverage and makes no additional API requests.

## Verification and export
All offers must have explicit identityVerified=true. Selected offers also require exact ordered equality to the displayed A/B pair (including raw selected alias observations). Existing A/B without evidence is unverified, not missing. CSV exports the entire filtered scope, protects spreadsheet formula-like strings, and uses UTF-8 BOM for Thai Excel compatibility. A stale report or report from a different Bangkok date is clearly warned; its figures remain as-of generation, not live. No extra provider calls.

## Daily ingestion recovery
Scores24 dated fixture boards now retain complete, non-conflicting named-bookmaker W1/W2 pairs from the verified ordered fixture. Already-requested dated odds boards may recover missing daily fixtures within the loaded Bangkok date window; exact source identity is required for existing fixtures and unbound aliases are not duplicated. Daily index counts and recovery outcome counters are refreshed. Existing provider quotas and backoff remain unchanged. No promise that an odds board contains every fixture or current price.

Badminton daily board follow-up: partial odds pages retain valid rows even when another record is malformed; rejected records are counted. The selected price prefers a verified same-bookmaker observation (current phase on active fixtures, closing phase on completed fixtures). Legacy observations remain stored; no new odds source or request volume is introduced.

The dated federation event watchlist is curated, not an automatic federation feed. Daily board displays event window and observed alias-matched fixture counts, without generating fixtures or odds. Sources checked 2026-11-30: PBSI (Guwahati Masters) and Badminton Asia (FELET Vietnam International Series). A zero observed count is a gap for order-of-play verification, not proof of a match on that date.

## Authorized official order-of-play import
The existing daily refresh reads optional `data/badminton-order-of-play.json`. This is a local export supplied by an authorized data holder, not a live BWF API. Root: `{"schema":1,"authorized":true,"matches":[]}`. Each match must supply source tournament URL (BWF or TournamentSoftware approved host), checkedAt and start ISO timestamps with offsets, stable eventId/matchId, category MS/WS/MD/WD/XD, a/b objects with playerIds and names arrays of length 1 or 2, competition, country, explicit scheduled/postponed/cancelled status, optional round. It rejects placeholders, overlapping participant IDs, malformed dates and conflicting latest observations. Rescheduling across existing archive days is flagged for reconciliation rather than duplicated. No example matches are committed as production data. No odds/results are generated, no additional provider requests, and an absent input is reported as not configured. Only use data you have permission to republish.

## Missing-column recovery
Daily badminton page reports missing fields by eligible rows (time, country, round, category, status, results, game scores, A/B prices). The optional SportsAPI fixtures adapter uses https://sportsapi.app/docs/fixtures/list with Bangkok time, at most six page requests per refresh, stops on 401/403/429, and only runs with SPORTSAPI_BADMINTON_KEY and SPORTSAPI_BADMINTON_PUBLICATION_APPROVED=true. The provider advertises a free tier; verify account entitlement and redistribution permission before enabling. No prices are inferred. AI analysis is not a source field. BWF ranks remain a separate historical evidence process. Missing score before kickoff is not a defect.

### Field-level recovery
Daily badminton reconciliation now requires exact time, names, competition and compatible known category before filling missing fields from a distinct source. Country, round, gender, discipline and validated completed game scores retain field-level provider/source/checkedAt evidence. Conflicting scores, different events and ambiguous identities are not silently filled. SportsAPI country falls back to the documented league country if venue country is absent; doubles member lists supply explicit pair evidence. Source counts retain BWF import and SportsAPI. Provider docs: https://sportsapi.app/docs/reference . SportsAPI odds require Business or higher and are unattributed to a named bookmaker; do not enable paid access or treat these as named bookmaker prices. Badminton API free plan provides yesterday results but not prices/current fixtures; ranking and odds plans require payment (https://badmintonapi.com/pricing).

### Additional results source (free key)
Badminton API documents GET https://api.badmintonapi.com/v1/results/yesterday; its free plan allows 50 calls/day and yesterday UTC results, not odds or live fixtures. One request per hourly refresh when the independent BADMINTONAPI_FREE_KEY and BADMINTONAPI_PUBLICATION_APPROVED=true are supplied. The parser is conservative: exact event IDs, explicit start instant, two sides, complete consistent games and timestamped response. Unsupported payloads are rejected (no date-only start invention, no prices). No account or publication rights have been verified. Docs https://badmintonapi.com/documentation/results-yesterday and https://badmintonapi.com/documentation/dates. Regression uses synthetic fixtures; live schema needs confirmation after activation.

### Upcoming price-gap priority
Hourly exact-match market jobs prioritize missing/stale today, followed by active missing-price fixtures for the next two Bangkok days before terminal records. Badminton requires explicit identity verification and a live-specific quote for a live fixture. The existing 40-event batches, provider backoff, and shared quota are unchanged. The latest 30 Nov 22:44 Bangkok snapshot contained 24 December 1 fixtures and no displayed winner prices; this is observed coverage, not a global schedule denominator. No additional API calls are introduced by reordering.

### Exact fixture detail recovery
SportsAPI documents GET /v2/fixtures/{id} on all plans (https://sportsapi.app/docs/fixtures/get). After the dated board fetch, at most two additional requests target actual missing country/round/category/confirmed game-score fields, within the existing deadline. Require identical source event ID, ordered participants, league ID, and kickoff. Only fill blanks with timestamped source evidence; do not overwrite a disagreeing score. Awarded outcomes are not treated as played matches. The ranking catalogue (https://sportsapi.app/docs/discovery/rankings-list) does not list BWF badminton rankings, so this adapter cannot fill official world ranks. Activation still requires approved API credentials; no live data or coverage increase asserted.

The optional SportsAPI and Badminton API requests now begin alongside public fixture jobs in two independent bounded workers instead of competing for the last seconds of the refresh. The existing overall runner deadline and provider request caps remain in place. Detail requests rotate eligible IDs hourly, including a next-day or previous-day candidate where available; unattempted dates are explicitly deferred. A stale provider fixture cannot replace earlier verified results. The documented `finalResultOnly` flag restricts live coverage, not completed score retrieval; complete final game scores may still be recovered. This is a code change only, pending CI and authorized credentials.

Per-day source health now distinguishes a checked dated board from another day's response or a detail-only success. Deferred requests remain visible as incomplete, and date-less providers count as a successful board only when they supplied an actual row for that day. Historical badminton game-score fallback must pass validated score evidence rather than the old generic unchecked period-copy path. GitHub Actions runner provisioning remains blocked: both main hourly jobs and PR jobs returned runner_id=0, no steps, failure within seconds. The last successful main refresh was run 46452997288; check repository Actions annotations and owner Billing and licensing before retrying. No billing settings changed.

### Free-plan quota correction (30 November 2026)
SportsAPI changed the Free quota to 100 requests per UTC day on 25 November (https://sportsapi.app/docs/changelog/2026-11-25; https://sportsapi.app/docs/limits). The prior 6+2 request allowance per refresh could exceed this. This branch now uses one combined maximum of 4 board/detail calls per refresh, a conservative 90-attempt UTC-day local ledger in data/badminton-sportsapi-quota.json, and stops when the documented RateLimit-Remaining header is zero. Board dates rotate after today; one request is reserved for details on non-primary boards. Manual runs also consume the local counter. The existing sports-writer lock serializes the local refresh, and the existing hourly job commits data/ on success. The ledger is not an account-wide reservation service: failed jobs whose local changes are never committed or calls from another application may consume quota outside it. Provider-side limits still apply. No increase in plan or cost is authorized.

### Bangkok local-day evidence and quota utilization (1 December 2026)
The documented /v2/fixtures local-date query uses tz=Asia/Bangkok and echoes the timezone in meta (https://sportsapi.app/docs/fixtures/list). Reject mismatched/missing timezone and contradictory pagination, even for an empty result, and never mark a response complete without explicit completion evidence. When no detail gap exists, the final reserved request can read another dated board instead of remaining unused. Caps remain four per run and 90 recorded attempts per UTC day. SportsAPI terms dated 27 November distinguish showing data in a product from redistributing raw datasets or downloads (https://sportsapi.app/terms); keep approval disabled unless the site's publication/export arrangement is authorized. Latest hourly run 46535619655 failed before a runner was assigned (runner_id 0, no steps), so no live data improvement is claimed.

### Exact same-round MoviOdds price projection (1 December 2026)
Reconcile PR #116 against current main after #135 and other sport updates. Only newly collected, canonical event-bound market-polled observations from the existing authorized MoviOdds collector qualify. Require unique fixture ID, ordered participant IDs, exact start, source event and market group, separate selection IDs, identical poll/download times, valid phase, and a complete same-bookmaker pair. Conflicting equally recent groups are not selected. The general archive bridge skips badminton so weaker legacy matches cannot bypass this validation. The dedicated projector runs before freshness reporting and rebuilds detail files when daily prices change. No new source calls or quota increase. Existing standing request restrictions from #126 are preserved rather than replaced. Last verified live readback at 09:04 Bangkok had 46 fixtures and no recorded current-day A/B price; actual recovery remains unproven until real eligible source observations exist.

### Pipeline reconciliation (1 December 2026, 09:16 Bangkok)
The current main already builds sports details once after daily odds projections (#140). Insert the strict badminton archive projector before that single rebuild, not a second expensive rebuild. Offline orchestration assertions cover hourly/full modes, stage ordering, and fail-closed behavior. Add per-day projection health distinguishing missing archive, missing fixture file, and checked archive. Latest stored snapshot: 52 fixtures, zero displayed winner prices, exact source batch 46/46 returned with 5 verified quotes across the recovery window, 41 no-price responses. Last MoviOdds board had zero source matches, so no identity mapping improvement alone can fill those prices. No source calls added and no claim of a real recovered pair.

### Shared bridge integration
Supersedes the earlier separate runner-step plan: dispatch the strict badminton projection inside the existing archive bridge to avoid competing edits and duplicate detail rebuilds. Preserve current football, basketball and volleyball producer/bridge code. The existing single details rebuild and freshness report run after this bridge. Dedicated offline CI covers exact fixture date, legacy rejection, updated-match counts and preservation of independent newer quotes. Shared bridge report records availability, candidates, updated rows and retained newer quotes.


### Daily gap consistency (1 December 2026)
Daily missing-column checks now include tournament and both participant labels, reject placeholder text and unrecognized statuses, and require numeric score pairs. Awarded outcomes do not count as played-game evidence in archive checks. Boolean values are not ranking numbers. Fresh selected A/B evidence requires an explicitly offset timestamp and excludes whitespace-padded historical phases or last-change observations. This is a diagnostic correction only; it adds no provider calls and does not generate missing values. The archive multi-quote freshness metric is still distinct from the selected-pair metric.


### SportsAPI placeholder recovery
Normalize unavailable metadata (including whitespace, unknown, TBD, N/A and null-like labels) to missing rather than preventing exact fixture detail retrieval. A placeholder venue country may fall back to a real league country; retain the documented country basis. Reject placeholder participant and competition names. Exact identity and category checks, the 4-call hourly cap, 90-attempt daily ledger, and the no-gain cooldown remain unchanged. No paid calls or ranking/price inference.


### Calendar observation freshness
Per-tournament observations now retain their own source timestamp. Partial refreshes keep previous entries explicitly marked as retained, without assigning them the new season timestamp. Legacy entries lacking individual observation evidence stay unknown. The daily season table and event watch display these distinctions. No additional API calls, no fabricated 2027 dates, and no claim of authoritative order of play.


### Free reference retry fairness
Persist the last optional calendar/catalog attempt independently of successful source observations. A failed or deferred optional scope receives a two-hour local cooldown, allowing other due years, country/series references or player search to use the existing second request on subsequent runs. The successful six-hour calendar and daily catalog cache periods remain unchanged. The cache never advances checkedAt on a failed request. At most one optional request per run and the existing 45-attempt UTC-day ledger remain in force. No API plan or credential changes.


### Archive price-gap diagnostics
Expose record rejection reasons, incomplete/conflicting pair groups, and ambiguous fixture counts inside the existing shared bridge health JSON for badminton. These are separate denominators (archive records, groups, fixtures) and must not be added together. No new API requests or relaxed identity/time validation. An unavailable archive remains distinct from an archive with no qualifying pairs. Latest inspected bridge snapshot at 19:25 Bangkok on December 1 reported 132 daily rows, 36 eligible scheduled fixtures, and zero recent selected pairs; this is not global coverage or all-market coverage.


### Column quality monitor
Expose existing canonical daily column gaps in the badminton quality panel, with today/upcoming/last 90 observed dates, missing-only filter, per-field coverage bars, and aggregate CSV. Preserve distinct eligible denominators and show zero samples as unavailable. Source labels describe recovery targets, not successful downloads. Match score coverage rejects malformed or out-of-range best-of-three game counts. Existing CI now runs the dedicated UI regression. No new provider requests, export of raw source rows, or ranking inference.


### Exact cached tournament country recovery
Retain the Badminton API tournament ID in verified yesterday-result rows. Fill a missing country from an already downloaded calendar entry only on unique same-provider ID, equal normalized tournament name, known date interval containing the match, valid provider country code and non-retained individual observation within 24 hours. Preserve original field-level timestamp and source on cross-provider recovery. Legacy/ambiguous entries stay missing. Adds no new provider requests or fabricated results. Actual country gains require qualifying live results.


### Badminton game performance situations
Add first-game conversion, two-game match win rate, deciding-game match win rate and close-game win rate (final margin at most 3 points) to the existing verified 21-point historical analysis. Separate game and match denominators and label overlapping samples. Awarded/default outcomes do not enter these game statistics. Duplicate archive IDs with different date, time, tournament or discipline are conflicting for game analysis. No new data, provider requests or prediction claims.


### Cross-provider metadata recovery guards
Treat placeholder category/metadata values as missing when exact date, kickoff, participant labels and tournament identity agree. Never copy another placeholder; retain known conflicting category guards. Isolate malformed field evidence containers and require a proper best-of-three score pair before recovering game evidence. Awarded outcomes remain excluded from played-game recovery. No extra requests, fuzzy identity matching or fabricated scores.


### Regular game coverage and column trends
Use a dedicated eligibleGames denominator for completed, non-disputed matches excluding non-regular outcomes (including awarded/default); missing or invalid scores in eligible matches remain gaps. Legacy reports retain their original confirmed denominator. Show the last 30 observed daily snapshots for each selected field, without inventing zero-percent values for absent denominators. No API calls or changes to canonical match results.


### Persistent SportsAPI rate-limit backoff
A SportsAPI HTTP 429 now records a persistent cooldown in the existing quota ledger (at least two hours, or longer if the provider supplies Retry-After). Subsequent scheduled/manual collections defer without sending a request or consuming another attempt, including across UTC midnight. The original 90-attempt local daily and four-call per-run limits remain unchanged. The last inspected report (December 1, 2026 20:26 Bangkok) showed HTTP 429 while the ledger recorded 88 attempts, so local headroom is not proof of provider availability. No bypass, new subscription or additional live provider call is introduced.


### Missing SportsAPI final match score
Recover missing match-level game totals from a contiguous complete best-of-three regular 21-point game series only when the provider explicitly confirms regular completion and the winner agrees. Any supplied current game total must agree; malformed, contradictory, incomplete or extra games cannot recover a result. Save score field provenance with basis complete_regular_game_counts. No additional provider requests and no inferred prices or winners. This increases recoverable result types, not a verified live coverage gain.


### Free player search retry fairness
Persist the optional player query attempt separately from successful candidate observations. An unchanged query is deferred for six hours after an attempt, so malformed responses or transient errors cannot repeatedly consume the optional slot and starve other players. Successful candidate refresh intervals remain seven days (one day for empty responses), with a bounded retry cache and the original 45-attempt daily ledger. Placeholder names are excluded. Candidate identities remain unbound; no profile, rank or price is inferred. No extra requests or changes to other sports.


### Detail retry and duplicate observation integrity
Record failed individual SportsAPI detail attempts (malformed response, network error, or non-auth/non-rate-limit HTTP error) in the existing six-hour no-gain cooldown without claiming any recovered fields. Authentication and provider quota failures retain their existing stop/backoff behavior. Isolate invalid history timestamps instead of discarding all valid attempt records. Across repeated fixture pages, compare actual fixture and field evidence content independently of observation timestamps; contradictory values or provenance still conflict. No additional API calls, quotas or changes to other sports.


### Validated doubles member discovery and yesterday-result completeness
Store an unordered source player ID/name list from the already validated Badminton API yesterday result. Seed the existing optional player lookup from explicit members of doubles fixtures as well as singles, checking the four IDs against both source side IDs; never split a pair label or bind a search candidate automatically. Include newly collected results in the eligible search pool without another API slot. Check conflicting valid source IDs before applying the requested Bangkok-date filter. Mark results partial when pagination metadata indicates further rows/pages, and report received and conflicting ID counts. No additional calls, prices, ranking claims or changes to other sports.


### Retained badminton field evidence guards
Recover metadata and complete game series only with timezone-aware original observation evidence. Invalid or unbound field proofs cannot be silently replaced with the current board timestamp. Preserve independently recorded cross-provider provenance when filling a gap; malformed target proof containers do not abort collection. Skip the generic metadata carry-forward path for badminton so it cannot bypass the dedicated guards, and do not overwrite fresh field evidence with older matching values. No new provider calls or changes to other sports.


### Badminton API free quota backoff
Persist HTTP 429 cooldown in the Badminton API local ledger for at least two hours, respecting a longer Retry-After. Explicit zero daily remaining quota pauses requests until at least the next UTC day. Keep successful results and cached tournament evidence; avoid optional calendar/catalog/player lookup attempts after a provider block. Existing 45/day limit and publication approval gate remain unchanged. Offline network mocks cover repeated hourly/manual calls and UTC rollover. This is preventative protection, not evidence of a new provider failure or an increase in live coverage.


### Partial free calendar recovery
A current, correctly structured but paginated/truncated season calendar now keeps independently validated tournament entries rather than rejecting the entire page. Mark the season partial, report paginationIncomplete and conflictingIds, retain unobserved prior entries with their original timestamps, and quarantine contradictory IDs. The collector still uses at most one optional request per run, does not follow undocumented pagination, and does not create fixtures or unknown dates. No new requests or provider entitlement assumptions.


### Scores24 badminton dated fixture validation
The public dated board rejects badminton fixtures without an explicit kickoff timezone, valid source identity or non-placeholder distinct participants. Boolean winners are not final winner evidence. Duplicate identical fixtures on a board collapse; conflicting fixture IDs are quarantined within that board, and malformed individual rows do not abort other valid fixtures. No extra requests or fabricated results. Bangkok date conversion remains based on the actual source instant, not the requested page date.


### Same-source badminton final contradictions
Before replacing an archived completed badminton fixture with a later completed observation of the exact same source ID, date, kickoff and ordered participant IDs, compare valid final match scores and known winners. On disagreement retain the original evidence, suppress the confirmed winner, and store the contradictory source observation for review. Repeated identical contradictions do not grow the log and a later matching observation cannot silently clear a dispute. Other identities and normal agreeing updates use the existing paths. No provider requests or other-sport changes; offline tests only.


### Persistent badminton game-score disputes
When two verified regular completed observations agree on the match total and winner but differ on complete valid individual game scores, mark periodScoreConflict without replacing the stored games or suppressing the independently agreed match winner. Retain the dispute on subsequent agreeing observations so a refresh cannot silently restore the series to game-level statistics. Numeric representations of the same points are equivalent; incomplete/invalid game series and invalid original proof do not establish new disputes. Applies to the existing same-event retention and exact cross-source fill paths; no new calls or other sports changed. Offline regressions included.


### Hourly badminton upcoming-board sampling
The hourly daily collector uses a two-day ahead window. Rotate the existing D+2 Scores24 badminton public-board job through D+2 to D+7 by UTC hour, immediately after today's badminton board, retaining the same job count, D0/D+1 and historical board jobs. Only badminton publishes a successfully observed sampled date and actual local fixture dates within the seven-day horizon. Failed samples do not create new empty date archives. Report the selected board and source status separately; this is sampled coverage, not proof of every date being complete. Wider manual windows are unchanged; no additional provider requests or subscription changes. The shared worker ordering of other jobs is preserved but some may start slightly later.


### Same-source retained fixture identity
Before copying older badminton metadata, aliases, standings or price observations into a newly observed fixture, require the same nonempty provider/source/match and ordered participant IDs, exact participant labels, compatible category and competition, and agreeing explicit tournament/league IDs when present. Disputed rows cannot contribute retained fields via this path. New observations still follow the existing result-retention policy; changed identity does not prove a reschedule or permit reuse of unrelated data. No added requests, no UI or other-sport changes. Offline identity regressions included.


### Upcoming board observation history
The badminton index retains bounded Scores24 source observations for Bangkok D0..D+7 separately from archive write timestamps. Each attempted date records its result; last usable timestamp, status and row count change only on an actual ok/partial board report. Unsampled dates keep prior observation evidence, failed dates preserve last usable evidence, and old dates expire. An empty usable page means zero source rows, not zero worldwide fixtures. The overall badminton connection status now refers to the center date, rather than the last iterated future date. No new calls or other-sport changes.


### Fair upcoming board rotation
Use the persisted per-date Scores24 attemptedAt ledger to choose the never-attempted or least-recently-attempted upcoming date among Bangkok D+2..D+7. The previous UTC-hour rotation remains the tie breaker and fallback for an empty ledger. Failures consume a turn without changing last usable observations. Invalid or future attempt timestamps cannot starve a date. This avoids repeated manual checks of one offset and missed hourly offsets, with the same single sampled public-board slot and unchanged wider/manual windows. No extra API calls or changes to other sports.


### Preserve unsampled upcoming snapshot timestamps
When the hourly badminton Scores24 D+2 slot rotates to another date, do not rewrite the displaced date's daily archive or status unless another usable dated fixture feed or a newly observed fixture provides evidence for that date. A successful empty sampled board still records its source observation; failed samples do not create new archives. Preserve genuine Bangkok-date spillovers and retain the BWF source identity check across the original window. Other sports and wider/manual windows are unchanged. No extra calls. Offline regressions cover the displaced date, successful alternative sources, failed sampled boards and cross-midnight fixtures.


### SportsAPI detail game-gap eligibility
Align the SportsAPI collector's game validation with the archive rules: strict integer winner, no awarded/retired/other irregular or disputed result. Do not request a detail solely to clear a game-score dispute or an ineligible result; still allow independent missing metadata to be filled. A changed conflict or finish status invalidates the old detail attempt signature. No extra requests and no other sports changed. Offline regression covers invalid winners, disputes, non-regular results and metadata-only recovery.


### Betapilive badminton page evidence
Validate non-placeholder ordered participants, match identity and kickoff input; regular completed badminton totals must be 2:0 or 2:1 (either side), with strict integer scores and no boolean winner. Contradictory rows with the same source ID within the loaded board pages are quarantined, identical rows retain their actual newer observation, and malformed individual records do not abort valid rows. Partial pagination remains explicit; no additional requests, no changes to other sports, and no claims of coverage beyond loaded public pages. Offline two-page regression included.


### Explicit cross-provider badminton name formatting
The published 2026-12-02 archive showed Betapilive full given-name-first labels, Scores24 comma-delimited surname-first labels, and SportsAPI initial abbreviations and category suffixes. Normalize only explicit comma-delimited full-name formatting and terminal singles/doubles/mixed competition category labels; do not infer initials or change kickoff times. Category evidence from titles and structured fields must agree. Check uniqueness against both providers' original observations before merging, preserve side-aligned source fixture and participant identifiers for new links. No new provider calls, no UI or other-sport changes. Existing abbreviations and differing kickoff times remain unresolved rather than guessed.


### Source mapping retention on merged fixtures
Keep explicit source match, ordered participant and available tournament/league identifiers when exact matches are merged, including when a completed observation replaces a scheduled canonical row. Preserve inherited source links from both observations; reverse inherited participant ID pairs with A/B reversal. Conflicting inherited bindings are marked instead of selecting an arbitrary ID. These links are fixture-scoped evidence, not a global player alias registry. No new requests or abbreviation guesses. Offline regressions added.


### Free result rejection diagnosis
The December 2 result report showed 12 received, 12 rejected, and no accepted rows. Preserve the strict validation and existing single request, but expose fixed-vocabulary rejection reason counts (missing fields, identity, category, time, match/game result, and conflicting source ID). Never publish raw exception text or source payload values. This allows the next actual response to distinguish schema issues from missing or invalid sporting evidence; it does not imply the rejected records are recoverable. Offline regression added.

### Initial-name candidate review
Port the review-only portion of #391 after the result diagnostics were merged in #393. Require matching timezone-aware kickoff, normalized competition, compatible category and explicit singles evidence, with bilateral uniqueness per provider and no disputed source bindings. Exclude cancelled or unconfirmed fixtures and already represented providers. Daily snapshots and index expose review counts; no guessed aliases, automatic merges, extra provider requests or changes to other sports. Offline regression cases cover reversal, ambiguity, missing category and conflicts.


### DataSportsAPI account-wide quota and access diagnostics
The manual badminton probe reads documented numeric RateLimit-Limit, RateLimit-Remaining, RateLimit-Reset and Retry-After headers. It distinguishes documented plan, history, IP, rate and quota errors using a fixed code allowlist; raw error messages and credentials are never included. Quota is shared across all sports on the account. Plan for 100 requests/day total and 10/minute, not 100 per sport; the temporary beta allowance is not assumed. Free quota resets at UTC midnight (07:00 Bangkok). The reported notBefore is advisory, not a persisted reservation or automatic retry. Production collection remains disabled until live response validation and shared quota coordination are established. Source: https://datasportsapi.com/docs/limits/ .

### Game-score gap monitor
Each existing hourly detail build reports game-score completeness across the observed canonical archive, grouped by MS/WS/MD/WD/XD/unknown and primary fixture provider. The denominator is the same regular completed-match population as `eligibleGames`, excluding retirement, walkover, default, awarded and disputed results. Gaps distinguish missing arrays, incomplete arrays, explicit game-score conflict, unknown winner, malformed shape and invalid score/result under the existing 21-point validator. All group counts cover the entire eligible archive; detail links are limited to the most recent 200 gap records. Zero eligible matches means no sample, not zero-percent coverage. No external requests, schedule change, score fabrication or automatic repair of result fields is introduced. Other scoring formats are not verified by this monitor.

### Automatic historical game-gap follow-up
Every third hourly refresh may use the existing rotating third optional SportsAPI board date for a retained regular completed game-score gap in the existing past-date window. Dates rotate among eligible retained native SportsAPI records with exact source IDs; today's and tomorrow's board slots are preserved. Only freshly observed eligible rows from that board can receive prioritized exact fixture detail recovery, under the existing four requests/hour and 90/day limits, lifecycle, publication approval, deadline, identity/score compatibility and cooldown checks. No stale retained row can directly initiate a detail request. Other rotating dates continue on other hours. The source index records the selected historical date and board status; the exact detail report records the priority and actual recovered results. This is not an unrestricted historical backfill and may be deferred by quota or source failure.

### Coverage by match-date period
The existing hourly archive build aggregates canonical match-date cohorts by calendar day, Monday-start week, calendar month and calendar year, through the report date. Each period sums eligible matches and verified field counts before calculating rates, rather than averaging daily percentages. Invalid/future match dates are excluded; missing dates are not represented as zero matches, and observed-day counts distinguish the retained sample from a complete calendar. The current period is marked ongoing. The Data Quality panel provides period selection, the latest 100 periods on screen and CSV export of all recorded periods in the selected granularity. These are current archive completeness measures by historical match date, not historical uptime or worldwide match coverage. Result confirmation uses all observed records as denominator, including records not yet completed; odds, regular 21-point games and both BWF ranks retain their existing separate denominators. No new API requests or schedule changes.

### Grouped coverage drilldown
The hourly quality report partitions canonical match records by primary fixture provider, MS/WS/MD/WD/XD/unknown category, or exact observed tournament label and country. Scope options are through-today archive, today, last seven or thirty calendar days including today, and upcoming scheduled/live from today. Each dimension reconciles to its scope total without counting aliases as additional matches. Grouped rates use existing field-specific denominators; zero eligible records are shown as no sample. The panel includes search, coverage bar indicators, latest report counts, up to 100 visible groups and full filtered CSV export. Tournament labels do not prove official edition identity and primary provider attribution does not measure API request performance or odds-source attribution. No network requests, quota or schedule changes.

### Actual hourly coverage trend
Each normal serialized detail build carries forward the previous valid coverage report and its actual hourly samples in the same atomically published data-quality file. Retain the newest observation per UTC hour, up to 168 observations within the preceding seven days. The chart displays Bangkok report times, counts and percentages for results, evidenced A/B prices, regular game scores and both BWF ranks. Missing hours are not fabricated or bridged by lines; zero eligible samples do not become zero percent. Change is a percentage-point comparison between the first and last retained observations, not a causal measurement of automatic recovery. A missing or unreadable previous report starts a new trend, without aborting the normal rebuild. The historical match-date period view remains separate. No added API requests, schedule or quota changes.

### Calendar edition review and native identity
The hourly calendar audit groups explicit conflicting edition years by primary provider, unchanged fixture title and candidate calendar IDs/date ranges. It exposes counts for all groups and up to 50 groups with five example match IDs each. Calendar candidates are diagnostic, not confirmed fixture metadata. An exact native Badminton API tournament ID may resolve otherwise ambiguous matching title/date candidates only if the existing year, freshness, country and source evidence checks pass; no mismatched edition year is overwritten. The quality panel also exposes tournament ID, city, venue, host country, prize amount and currency-qualified prize coverage separately. No new requests or paid access. Cross-provider year conflicts remain unresolved until independent evidence identifies the correct edition.

### Source performance monitor
Each serialized detail build reads the existing badminton source reports from the daily index. It records the latest actual source refresh and up to 168 hourly samples within seven days, deduplicating rebuilds of the same refresh and retaining only the latest observation per UTC hour. Counts are reported scopes (date boards, detail and other reported tasks), not HTTP requests, quota consumption, or worldwide fixture coverage. Separate OK, partial, failed, deferred, not configured and retained observations; success percentage is OK divided by OK + partial + failed. Empty successful boards count as successful checks, not newly acquired fixtures. The panel offers latest and rolling seven-day scope results with count and percentage indicators. No new network calls, quota changes or paid activation. Missing/invalid source index leaves historical samples available without claiming a new refresh.

### Badminton public source access-denial cooldown
A reported HTTP 403 from the badminton AiScore today board now starts a six-hour persisted cooldown in the daily source index. The next hourly cycles report an explicit deferral rather than repeatedly requesting the denied endpoint. Existing Scores24, Betapilive and authorized optional-provider jobs continue normally, and previously stored fixtures remain in the archive. A deferred report does not extend the cooldown. A genuine successful observation clears it; after expiry the normal existing board job can check again. Other sports, provider endpoints, request limits, credentials and schedules are unchanged. No attempt to bypass access controls or activate paid access is made. This is a bounded fallback policy, not proof that alternative providers cover every missing match.

### Existing-slot fallback priority
During the persisted AiScore access-denial cooldown, move the existing Scores24 current-day badminton board into the independent first wave, ahead of the locally deferred AiScore placeholder. If tomorrow's last successful exact-date observation is missing, invalid, partial, or at least two hours old, prioritize the existing tomorrow board next. Other sports' relative job order, current-day Betapilive barrier, source limits, rotating future boards and all job counts remain unchanged. The daily index records `publicFallbackPriority` for inspection; ordering does not guarantee successful retrieval or a fresh source response. No extra requests, alternate restricted endpoints or paid activation.

### Proactive winner-price refresh priority
The existing exact-market queue now promotes current-day badminton winner quotes older than 45 minutes into its recovery lane before the unchanged 60-minute published freshness threshold. The existing 2:1 recovery/regular ordering remains, with one position after each eight current-day targets reserved for eligible D+1/D+2 price gaps when present. Upcoming gaps rotate by oldest genuine attempt across both dates. This only changes ordering, not quote acceptance, request counts, batching, cooldowns, source limits or time budget. Actual recovery depends on the provider returning independently verified same-bookmaker A/B prices.

### Local exact-market identity quarantine
Before building badminton market batches, exclude slugs already proven ambiguous by the existing identity guard. Recompute each run; a corrected unique mapping automatically returns to the request queue. Record blocked slugs and unique fixture/date pairs separately from actual request results, with up to 50 slug details and ten fixture examples per slug. The fixture-scope audit retains the ambiguous_identity reason, without manufacturing a market request timestamp. No identity guard is weakened, no new quotes or fixtures are inferred, and other sports' queues are unchanged. This reduces unusable targets, not a guarantee of extra price coverage or fewer billed requests.

### Exact Market Review dashboard
The detail builder reads the existing enrichment-health report and exposes validated daily fixture-scope partitions for today through D+7. Original report time is retained, and a report older than one hour is marked stale at build time. Separate scheduled, live and other outcomes; display counts and within-status percentages for all source-attempt reasons, including locally quarantined targets. The quarantine summary covers all dates examined by the source collector, not only the selected date. The review does not certify current selected-price coverage. Up to 50 blocked slugs and ten example fixture links per slug are shown. No additional source requests or changes to price acceptance.

### Full-name doubles mapping
MoviOdds badminton matching additionally accepts a unique same-competition, same-category candidate with all four distinct complete player names, allowing reordered name tokens, partners and A/B sides. The existing less-than-60-second kickoff tolerance and one-hour ambiguity window are unchanged for automatic matches. No initials or surname-only pair expansions, and no edition-year stripping is introduced. Badminton reviewed links require exact kickoff and fail closed if a recorded approval is invalid. Duplicate canonical IDs, explicit source conflicts and explicitly unconfirmed kickoff cannot be linked. Existing review-only suggestions are not approvals; the December 8 source catalog needs independent evidence for its abbreviated and mismatched-edition records.

### Daily column recovery from the existing Scores24 board (2026-12-08)

The 20:05 ICT observed board contained 63 rows, 17 recorded as scheduled, 41 completed, 23 completed rows with valid game scores, no verified BWF rank projection and no current named price pair among scheduled rows. The new context recovery uses an already downloaded Scores24 dated board to fill missing country, round and category metadata, promote an exactly bound scheduled row with no recorded score to a regular completed result, and fill absent game scores only when the winner and match totals agree. The original checkedAt remains unchanged and each recovered field records the new source observation. Existing conflicting or terminal results are not overwritten; reversed sides require exact ordered ID proof. No extra API request or invented values. The 42 event-edition conflicts and 9 possible duplicate pairs remain review-only. Ranking, current prices and official tournament association remain dependent on real source evidence and approved imports. No live coverage increase is claimed until the next actual snapshot is measured.

### Explicit category-code recovery

The December 8 daily archive contains Scores24 titles such as `Odisha Masters 2024, MD`, `Odisha Masters 2024, MS` and `Odisha Masters 2024, WS`. The daily refresh now recognizes explicit terminal comma/period-delimited MS/WS/MD/WD/XD codes in its category recovery and exact association checks, retaining the complete edition label. Blank fields may be filled using the original source observation; existing conflicting category evidence is not overwritten. Generic event names, bare words and impossible mixed singles are not treated as reliable category bindings. This does not establish the real edition of any disputed row or guarantee that the ten previously incomplete category rows contain explicit codes. No API call or live coverage improvement is claimed.

### Additional daily match column recovery

Reuse the already retrieved exact Scores24 board for missing completed-match winner, final totals and incomplete matching game prefixes. Full valid regular game evidence must agree with every retained total, winner and recorded prefix; never overwrite disputed results or existing field proofs. Explicit unknown category placeholders may be filled without treating them as contradictory category claims. Preserve original fixture observation time and record each recovered field's incoming source evidence. No new source requests or changes to other sports. This does not establish live coverage improvement or fill unsupported ranking, odds or calendar fields without evidence.

### Separate game and provenance column checks

The daily quality report measures Game 1 and Game 2 on regular completed observations; Game 3 only on verified 2:1 totals with compatible winner. A valid prefix can be counted independently of full-series completeness. Date, Bangkok kickoff consistency, source label and observation time are separate metrics. No source request or invented data is introduced.

### Historical field recovery within existing free quota

Extend the existing every-third-hour SportsAPI historical board turn to independent missing country, round, gender and discipline, as well as eligible missing winner, final totals and game series. Prioritize a newly observed eligible result gap on the selected date; use an independent metadata gap when no result gap qualifies. Retained exact native fixture evidence selects a date only; it cannot authorize direct detail retrieval. Preserve the existing dated board slots, per-fixture cooldown, publication approval, lifecycle guards, four-per-hour and 90-per-day local caps. The report adds historicalFieldPriorityDate and retains historicalGamePriorityDate for compatibility. No additional requests or provider entitlement change; actual recovery depends on fresh source evidence. Ranking and price recovery remain separate.

### Exact daily ranking and points coverage

The hourly detail build now counts the actual daily ranking projection separately from canonical history ranks. Each day reports rank A/B, points A/B and both sides, based on matching ordered fixture identity, valid official as-of rank and points, and a 1–14 day publication age. Conflicting duplicate identities are excluded and counted separately; supplemental-only rows are outside this denominator. The panel shows the latest 30 observed dates. This is an audit of eligible projected daily records, not proof that external rankings were acquired or that worldwide fixtures are complete. The existing projection, authorized imports and historical ranking logic are unchanged; no extra requests or costs.

### Missing daily country recovery from verified tournament host

Reuse the existing uniquely associated, freshly observed tournament calendar proof to fill genuinely absent fixture country fields. Preserve explicit source country claims, generic World/International labels, existing field proofs and the original fixture observation time. Do not guess currency, participant nationality, tournament identifiers or edition changes. The new countryFilled counter reports actual successful fills within the daily/detail build; stale, ambiguous and disputed associations are excluded. No additional external requests or schedule change.

### Daily tournament metadata display

Display verified calendar level, series, city, venue and prize amount within the existing badminton tournament cell without changing shared table/export column layout. Recheck source, date interval, title/edition, country, conflicts and 24-hour freshness at display time. Prize currency remains explicitly unknown. Add separate level and series quality metrics and local daily metadata gap counts. No new provider calls or live coverage claim.

### Actual daily board column audit

The existing visible daily missing-column panel now uses badminton-specific validated counts, individual Game 1/2/3 and winner, tournament metadata, source and observation time. Game 3 is eligible only for confirmed regular 2:1 results; a zero denominator displays a dash, not a percentage. The daily fresh-pair check rejects conflicting phase/stage, placeholder bookmakers, disputed quotes, historic observations and inconsistent exact row bindings. The backend archive audit remains separate. No additional provider requests.

Observed baseline on 8 Dec 2026: main daily index at 20:44:32 ICT reported 63 retained daily fixtures, partial connection, 21 calendar-bound venues and prize amounts and 42 edition-year conflicts. Enrichment health at 20:45:21 reported 16 scheduled fixtures all classified ambiguous_identity in the exact-market scope (not proof that all selected quotes were absent); across its wider 228-match enrichment scope, 17 priced matches and zero ranked sides. Ranking source health at 20:47:27 recorded zero stored observations in all five categories. These are published repository report snapshots, not worldwide match counts, nor results after this patch.

### Automatic edition conflict evidence triage

For each disputed calendar edition, the existing daily rebuild now searches already ingested, fresh authorized BWF order-of-play rows with the candidate calendar ID, same Bangkok date and exact timezone-aware kickoff, explicit category and full names on both sides. Doubles member and side ordering may differ, but abbreviated names, cancelled fixtures, conflicting mappings, stale official observations and non-approved URLs cannot qualify. Count unique, ambiguous, missing and insufficient evidence separately, retaining at most 50 candidate examples. This is review-only: no source edition, identity, result, price or tournament metadata is automatically rewritten; automaticCorrections is always zero. No additional source requests. The previously measured Odisha discrepancy (42 fixtures on 8 Dec 2026) is not resolved until independent evidence is supplied and verified.

### Edition evidence review dashboard

Display the V5.7 review counts and exact candidate fixture links in the existing quality dashboard. Validate that the four review outcomes sum to the disputed-row count, which must match the calendar audit, and that no automatic corrections occurred. Legacy reports remain explicitly unmeasured; zero eligible rows show a dash. This does not edit fixtures or call providers. The retained daily index observation at 20:56:57 ICT on 8 Dec 2026 still reported 63 fixtures, 21 calendar associations and 42 edition conflicts; BWF import was not configured and the report predated the new review fields.

## Automatic Bangkok board checks

The main hourly workflow is scheduled at minute 17 UTC every hour. GitHub may queue it. The badminton job runs after the shared refresh, including when that refresh fails or is skipped. A cancelled run or a publish-only request makes no new provider calls. A Bangkok date change opens a new check even inside the usual 50-minute suppression window.

The worker reuses recent receipts, checks missing Betapilive and Scores24 slots for today and tomorrow, and looks for delayed results on dated boards. The oldest Scores24 slot rotates through days three to six. A fresh rolling AiScore board can supply individual rows and links to the five supported Chinese Super League disciplines. A recent link is only a discovery hint. League and schedule data must be fetched again. Doubles also require verified members on both sides. The collector checks robots rules, uses at most 16 requests and two leagues per run, and stops on access denials or rate limits. No account or odds key is used by this job.

Inspect the latest run under `badminton_auto`, the per-source counters in `data/badminton-fixture-receipts.json`, and the rotation, pauses, and before/after counts in `data/badminton-auto-state.json`. Empty or failed responses leave match clocks and confirmed data untouched. Updated daily boards, index and detail history are committed together after a concurrent-change check. The deployment job reads the latest main tree. A missing schedule remains possible until the providers release usable evidence.

Run `python3 scripts/check-badminton-autofetch.py` for a network-free replay. The collector itself performs real public reads and reserves provider quota even without publication. Only the main workflow uses `--apply`.
