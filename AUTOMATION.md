# Active update path: GitHub Actions → existing Rallybook Site

As of 2026-11-26, routine updates use `.github/workflows/hourly-tennis-data.yml`
on PRIVATE `pirat038038-BOAT/rallybook`, branch `main`. The Site project and URL
are unchanged. Do not create a Site, change its audience/URL, make GitHub public,
or delete historical records. The former Work hourly task
`Automation_85b3312e2abc8191a5af55d65a5ac76b` is paused. GitHub now owns
routine data publication; do not re-enable that task.

- Hourly cron `17 * * * *` (UTC, also minute 17 in Bangkok) refreshes verified
  daily snapshots for tennis, football, basketball, volleyball and badminton.
  Ordinary hourly runs update the four additional sports for Bangkok today minus
  two days through today plus two days, then run bounded context/odds checks and
  rebuild detail routes and odds history. Earlier archives and already fetched
  farther-ahead dates are retained. GitHub schedules are best effort and may start late.
- The first scheduled run of each Bangkok day also runs the existing `--fast`
  full enrichment (wider sports fixture window, history, rankings, and roster work).
  A manual `scope: full` run can retry this. Individual provider failures retain prior
  evidence and connection status. A completed script does not mean every upstream
  supplied every field. A crashing hourly writer or mismatched current-day snapshot
  prevents publication; the last public revision stays active.
- Every publication checks the four extra sports' current-day index counts, identities,
  detail routes and attempt date, and reads back the sports index plus all four dated
  gzip assets from the existing public Site by SHA-256. The private readback record
  distinguishes a verified published snapshot from actual provider coverage. The
  workflow path and OIDC authorization are unchanged.
- `publish-github-data.py` acquires a short-lived GitHub OIDC token with the Site
  origin as audience. The Worker verifies issuer, signature, repository ID, owner ID,
  main ref and exact workflow. Never add a PAT or a Sites/Work token to client code.
- Hash-verified batches go to durable R2. Only a complete manifest is activated
  using a conditional pointer write. Prior blobs/manifests remain retained. Failed
  uploads do not change the active snapshot. Existing static assets are fallback.
- The workflow reads back every changed public file and checks its SHA-256.
  `/api/updates/status` reports the actual active revision, commit, source date,
  activation time and GitHub run. `/api/updates/manifest` is the public asset index.
- Routine data updates require neither Work nor a Site redeployment. Actions
  minutes remain subject to GitHub's account allowance/billing.
- Keep `data/site-static-baseline.json` matched to the fallback assets of the
  last runtime publication. Do not regenerate it from later data without publishing
  those same fallback assets. Never overwrite Site-only code with an older mirror.
- UI changes still use the native Sites source/save/deploy workflow. Preserve R2
  and the existing Worker. `scripts/package-runtime.py` packages the unchanged
  public assets and Worker; it checks the expanded archive limit separately.

The retained notes below document source-specific import rules and the previous
Work-based publication process. They DO NOT authorize re-enabling Work, creating
another schedule, or publishing a static build over the active runtime.

---

# Rallybook unattended result refresh

Use the Sites-linked source repository for this project; obtain its latest revision and a fresh source credential using Sites tools. Never depend on a previous task's workspace or cached credentials. Keep the same public Site and URL. Read `.openai/hosting.json` for its exact project ID.

1. Install Python `lxml` if unavailable. Run `PYTHONDONTWRITEBYTECODE=1 python scripts/refresh-daily.py --fast`. This refreshes a rolling window from live dated TennisExplorer listings, rechecks overdue details, audits the archive, applies verified ranking data, updates player histories, upcoming fixtures, entry lists and coverage. The fast path skips optional metadata and historical detail scans so they cannot delay current results. Never remove earlier seasons.
2. Run `node scripts/check-daily-ui.cjs` and `PYTHONDONTWRITEBYTECODE=1 python scripts/check-daily-reconcile.py`. The updater runs structural/history checks itself. Pending source listings must not erase verified final results. Unknown results remain unconfirmed; never infer winners from elapsed time or odds. Preserve exact A/B identity and paired quotes. Include Challenger as currently supported.
3. Commit and push the updated source using Sites-supported access, package `.openai/hosting.json` and `dist` from that exact commit, save and deploy to the SAME public Site. A static snapshot only changes for visitors after deployment. Do not claim success from a local file write.
4. Confirm the native deployment succeeded and read back `daily/index.json` and the current Bangkok date's gzip snapshot from the published Site when accessible. Verify the published update timestamp and recorded results match the saved revision. If readback is unavailable, report that limit separately; never call it verified readback.
5. Mirror changed files to the existing private GitHub repository `pirat038038-BOAT/rallybook` when GitHub access is available; preserve its README and unrelated configuration. Report failures and retain last successful data. Never store tokens in files or commits.

If source fetches fail, retry once and retain prior data. Do not make schema or design changes during routine runs. Report genuine fetch/deploy failures, including unresolved matches, rather than silently calling them successful. Hourly cadence is controlled by the linked automation in Asia/Bangkok; the browser's 2-minute snapshot polling is a separate step.

## Health publication and scheduler observations

Before running the updater, read the linked Site automation with Sites get_site and automations peek if available. Write ONLY non-secret observations to scripts/data/automation-observation.json: observedAt, isEnabled, scheduleStart (ISO with +07:00), lastRunStatus, lastRunCompletedAt, lastReadbackAt, lastVerifiedVersion. Include only verified values; retain an older observation with its ORIGINAL timestamp if controls are unavailable. Never put tokens, prompts, personal IDs or credentials in that file. After refresh, scripts/write-update-health.py creates dist/daily/update-health.json for the status page. After successful publication/readback, the NEXT run can record that verified deployment; do not claim publication before it occurs. Keep the linked hourly task enabled; report any externally observed paused state without inventing its cause. Do not create duplicate tasks.

## Doubles history and detailed metrics

The updater now builds doubles-data separately for men, women and mixed, with four individual match-date doubles rankings. Do not combine these results with singles or invent a team/mixed ranking. refresh-official-event-stats.py --recent supplements official team and singles metrics under a time budget; failures retain previous data. build-doubles.py and bind-doubles-stats.py run after reconciliation. Their exact four-member identity/date/score matching must remain intact. TennisTemple result-only records must not count as serve-stat coverage. Unknown fields remain explicit. Historical ranking publications more than 21 days old are not treated as match-date rankings. For an explicitly requested broad backfill only, run refresh-official-event-stats.py and refresh-tt-doubles-stats.py without the recent restriction; do not repeat that broad historical import every hour.

## Compressed static statistics

Provider records are retained as plain JSON under data/set-details in the source repository. The public build uses lossless gzip under dist/set-details. After any detailed-stat writer or binding, run python scripts/compress-static-stats.py before committing/packaging (refresh-daily.py does this). Do not copy plain provider JSON into dist: the hosting expanded-archive limit is 256 MiB. Both singles and doubles readers use the compressed public files. Keep source data in Git; package only .openai/hosting.json and dist.

The verified biography/profile catalog is also source-only at data/profile-catalog.json. It is not needed by the browser. Keep it tracked in the source repository and out of the static deployment to leave room for future history growth.

## Annual player ledgers and doubles photos

`refresh-daily.py --fast` also runs `build-careers.py` and the bounded doubles portrait refresh. Keep `dist/careers` and `dist/doubles-data/portraits.json` in every publication. Annual ledgers combine archived singles and doubles by exact profile identity, keep disciplines separate, and label missing event dates/rounds explicitly. Never substitute observed player match dates for full tournament dates. Verify `python scripts/check-careers.py` and `node scripts/check-career-ui.cjs` after rebuilding these files.

Annual tournament rows now retain deduplicated match references in `dist/careers/details`. Include these shards in publication. Match count means completed matches with a verified outcome (including retirement); W/O and unresolved matches are separate. Run `node scripts/check-career-matches.cjs` to verify selected-player/team orientation and partial-load reporting. Never count the same player/match ID in two tournament groups.

Keep per-year native history bucket and player ID metadata in `careers/index.json.gz`. The tournament detail view reads dated A/B ranks and paired prices from the archive, individual doubles publications, and exact native history references; never substitute current profile ranks for historical ranks.

Player history supports combined singles/doubles tournament editions and all archived matches of the selected year. Keep discipline and gender as separate source fields; never infer mixed doubles from names or merge different years/cities by name. The history UI paginates all retained match references; pagination must not trim stored history.

Main men/women history pages now use the same all-discipline match-history component with global filtering and sorting before pagination. Keep `history-controls.js` in the static publication. Sorting must preserve original A/B identities, pair prices, dated ranks and per-discipline summaries; unknown sort values remain last in both directions. Optional filters and cached normalized histories do not change archived source records. Relevant checks: `node scripts/check-history-controls.cjs` and `node scripts/check-history-main.cjs`.

## Singles directories and bookmaker market comparisons (15 November 2026)

`refresh-daily.py --fast` checks weekly singles publications, enriches inline handedness only by exact full name + birth date + country, and builds the men's/women's directories from complete verified publications plus retained player archives. Rank movement compares the same provider's complete publication exactly seven days earlier; never use absent partial feeds as a rank drop. Run `check-singles-directory.py`, `check-directory-ui.cjs`, `check-athlete-links.cjs`, and `check-freshness.cjs`. Retain source-only `data/biography` inputs and `data/legacy-registry.json`; the unused legacy registry must stay outside dist to keep deployment under 256 MiB.

A refresh also runs the bounded `refresh-market-odds.py` importer. It validates all individual participant URLs, including doubles members, before orienting A/B prices, handicap signs, or correct scores. Files under `dist/markets/matches` contain actual bookmaker quotes grouped by period, unit and line; they are not generated from daily average prices. The normal job limits work to 240 oldest-needed records in the recent/upcoming window and retains last verified data on failure. Completed records with stored quotes are retained. `--all` is only for explicit broad backfills. Never invent unsupported Odd/Even quotes or imply that OddsPortal is connected: its public landing page was reachable but a usable match-price feed was not verified. Relevant checks: `python scripts/check-market-odds.py` (real cached source fixtures required) and `node scripts/check-market-ui.cjs`.

`updatedAt`/`lastSuccessAt` advance only after successful dated source checks. Failed attempts belong to `daily/last-attempt.json`. Keep last successful source coverage distinct from browser reload time and scheduler observations. An enabled task or a no_update run does not prove successful publication. If the live source is over two hours old, actually fetch/build/push/publish and report failures explicitly instead of silently returning NO_UPDATE. Preserve the existing hourly task; do not create a duplicate schedule.

Before pushing/packaging, run `python scripts/check-hosting-size.py`. It measures estimated expanded tar bytes and the 25 MiB per-asset limit; `refresh-daily.py` also runs it. The 15 November scheduled run refreshed/pushed source but failed publication because of the expanded archive limit. Moving the unused legacy registry out of dist resolves this known failure while preserving it in source. Confirm the actual packaged tar length remains below 256 MiB before saving the version.

## Complete ranking navigation and resumable market coverage

The ranking directory now supports all 46 calendar weeks intersecting 2026 through the current day, monthly selection, men's/women's singles and doubles, and mixed participants using their individual ATP/WTA doubles ranks. `refresh-ranking-history.py` retrieves actual publication calendars and missing full snapshots; `build-ranking-history.py` creates navigation and shared biographies. A week without a new provider publication may retain the last published rank with its actual date clearly displayed. A missing/unverified publication must yield unknown movement, never a fabricated zero. Weekly movement and monthly movement use their respective previous periods. Latest WTA doubles may use exact official-ID positive mappings plus WTA-reported movement from `refresh-official-rank-movement.py`; never infer unranked/new/out status from an unmapped official identity or compare numerical deltas across providers. Mixed is not a separate combined world ranking. Keep singles, doubles and mixed season stats separate. Run `node scripts/check-ranking-history.cjs` and `node scripts/check-directory-ui.cjs`.

Reuse genuine local native ATP/WTA portraits as well as verified exact-profile additions. `enrich-ranking-portraits.py` saves small genuine WebP portraits and provenance to `player-portraits.json.gz`; missing photos use an explicitly labelled generic symbol, never a generated athlete face.

`refresh-market-odds.py` now inventories ALL archive matches, including rows without aggregate odds. Normal runs resume at unexamined records, fairly across disciplines, and recheck incomplete results on a bounded schedule; a completed match with only moneyline no longer stops further checks forever. `data/market-refresh-state.json.gz` is tracked source state. Public records are losslessly grouped by day under `dist/markets/dates/YYYY-MM-DD.json.gz`; `dist/markets/index.json` is a coverage summary, not a per-match manifest. Retain last verified market quotes and their original evidence timestamps when a later source check loses them. Distinguish not checked, source explicitly offers zero, unconfirmed parsing and failed retrieval. Source absence is not a zero price. Save progress after every batch; do not run overlapping market writers. The default 600-record/105-second writer fits the existing hourly refresh timeout. Use a larger `--limit` and `--seconds` only for an explicitly requested broad backfill. Run `python scripts/check-market-odds.py`, `python scripts/check-market-refresh.py`, and `node scripts/check-market-ui.cjs`.

Entry declarations are now losslessly compressed at `daily/entries.json.gz`; both `refresh-entries.py` and `player-entries.js` use that canonical asset. Do not restore the redundant 5.7 MiB plain file. `python scripts/check-entries.py` verifies failure preservation with the compressed path. Keep running the hosting size preflight before publication.

## Weekly and monthly player ranking graphs

`build-ranking-history.py` also runs `build-rank-chart-history.py`, generating four compact gzip publications histories for men's/women's singles/doubles. Keep these artifacts in `dist/rank-chart-history/` and rebuild after ranking snapshots change. The shared `rank-history-charts.js` widget supports weekly/monthly/year/discipline selection with optional visible point ranks and exact source publication dates. Months select the final verified publication through month-end (current month through the snapshot date); weeks select through Sunday. Missing expected publications remain gaps, and absence from positive-only snapshots must remain unknown. Reuse only calendar-verified no-publication weeks; do not interpolate or infer team rankings. Run `node scripts/check-rank-history-charts.cjs` after changes.

## Free bookmaker quotes

Keep using the existing no-paid-API TennisExplorer importer on each hourly refresh. Display 1xBet, bet365 and Pinnacle individually when the source supplies them, retain other bookmakers, and keep A/B from the same bookmaker and market/period/line. Missing quotes are unknown, never zero or invented. Show the actual checkedAt time (original retained-market time when applicable), source provenance via TennisExplorer, and distinguish this from direct bookmaker feeds. Do not buy API plans or claim continuous/live polling. Run node scripts/check-market-ui.cjs. Keep the existing hourly cadence.

## Daily football, basketball, volleyball and badminton

The existing refresh-daily.py now also invokes refresh-sports-daily.py with a bounded timeout. Keep the same hourly schedule. This free ESPN importer stores Bangkok-dated daily snapshots for football (combined ESPN soccer scoreboard), NBA/WNBA/NCAA men's and women's basketball, and NCAA men's/women's volleyball. Coverage is explicitly limited; never describe it as all worldwide leagues. It retains earlier snapshots and verified terminal results on partial failures, never derives a final winner from scheduled 0-0, and does not invent prices. Badminton now uses dated public Scores24 pages through scores24-sports.py; no API key is needed. ESPN remains complementary. Public source pages can be partial: do not claim worldwide coverage or exact Flashscore equivalence. Regenerate the rolling day window automatically, preserve older days, and run python scripts/check-sports-daily.py and node scripts/check-sports-daily.cjs. Sports data lives under dist/sports-daily and UI is sports.html. Preserve tennis unchanged.

## Expanded free sports sources — Scores24

The multisport importer also reads public dated Scores24 HTML for soccer, basketball, volleyball and badminton. It extracts only the sportLeagues JSON from the serialized React Query state; never execute source scripts, reuse page API tokens, or save unrelated page/user settings. It verifies the requested source sport/date, converts UTC timestamps to Bangkok, validates ordered participants and complete terminal scores, and stores per-row source links and periods. Fetches have a shared time budget and per-request timeout. Keep old rows on failure. Deduplicate exact same-date/time names with compatible known genders; arrange reversed A/B consistently and keep corroborating evidence. Do not fuzzy-merge unfamiliar team aliases. Multiple providers can disagree; retain primary evidence with a visible conflict notice. Only visible public-page fixtures are claimed, not complete Flashscore/OddsPortal coverage. Normal refresh-sports-daily.py executes this automatically; do not run an overlapping writer. Badminton is no longer unavailable if its dated Scores24 request succeeds. Checks: python scripts/check-scores24-sports.py, python scripts/check-sports-daily.py, node scripts/check-sports-daily.cjs.

## Broader daily sports board — 16 November 2026

`refresh-sports-daily.py` now combines ESPN, dated Scores24, AiScore's public today lists and the dated public Betapilive lists. The normal rolling window is Bangkok today minus 3 days through today plus 7 days. A source UTC day preceding the window is included for midnight rollover. The CLI has a 150-second normal budget; `refresh-daily.py` allows 190 seconds for this subprocess. Keep the existing hourly task and retain all earlier snapshots; do not create a duplicate schedule or describe this as real-time Flashscore coverage.

AiScore HTML is decoded with the restricted literal parser in `nuxt-literal.py`, without running any source JavaScript. Public participant IDs, rendered names/scores, sport ID and Unix timestamps are matched exactly. Its today list can cover a different provider timezone; import by each actual Bangkok timestamp, never by the page label. Betapilive JSON hydration must confirm requested sport/date/page in its key. Follow every accessible page, record expected versus loaded counts, and flag partial results when any page is unavailable. Do not take a tournament calendar, ad count, or overall site count as a match list.

Use ordinary identifiable Python HTTP access, with no source API credentials or copied tokens. Preserve `data/sports-source-backoff.json`: HTTP 429 sets a Retry-After backoff (one hour when no header is available), and a conservative eight-request hourly budget applies to Betapilive. Never rotate identities or bypass the source limit. Previously read cached evidence retains its original checkedAt; partial/backoff conditions remain visible. Continue updating the other independent providers when one source is limited. A day with zero fixtures in these sources does not prove there are no matches worldwide.

Exact same kickoff and both participant names may be deduplicated across providers despite translated league titles, provided known genders are compatible. An exact reversed pairing reverses scores and winner together; do not fuzzy-merge unfamiliar aliases. Conflicting final scores leave the winner unconfirmed even if a third source matches one score. Keep corroborating links and each provider's original timestamp. The board preserves date when switching sports, shows per-day counts and status counters, groups by country/league, filters providers, and keeps all-league mode when new leagues appear on refresh. Verified winner prices are now shown by default; the optional price checkbox can hide them. Missing prices remain explicit; no odds are invented.

Checks: `python scripts/check-expanded-sports.py`, `python scripts/check-scores24-sports.py`, `python scripts/check-sports-daily.py`, and `node scripts/check-sports-daily.cjs`. Fixture tests store only match hydration and visible rows, not unrelated source settings. Before committing/publishing, run the hosting size preflight as usual.

Expanded-sports cache policy: current/recent and future dated Betapilive pages expire after 15 minutes, while completed historical source days older than yesterday may reuse a 24-hour cache. Cache reuse never replaces the original checkedAt with a new clock. The source backoff/request budget takes priority over cache expiry; display retained evidence until a permitted retry.


## League ranks, points and A/B prices — 16 November 2026

The existing hourly refresh now also runs `refresh-sports-context.py --recent` with a 130-second internal budget and 160-second subprocess timeout. It loads public ESPN season standings and Scores24 league tables plus dated public winner-odds lists (`/odds?date=YYYY-MM-DD`). No extra schedule or credential is required. `data/sports-context.json.gz` retains source evidence for later refreshes. `dist/sports-daily/enrichment-health.json` reports confirmed coverage and partial errors; a failed table/quote request must retain previously verified evidence, not replace it with synthetic zeros.

Ranks are **latest verified league/conference table snapshots**, explicitly dated, not claimed to be historical kickoff ranks. NBA/NCAA show the actual conference/league scope, season wins and losses; ESPN basketball spread/points differential and AP poll ranks must never become league points or league ranks. Football/volleyball show published table points when available. Knockout events and badminton without league tables remain explicitly unconfirmed; do not manufacture league rankings from BWF world ranks.

Match identity uses exact timestamp and both participant names, including reversed A/B orientation. Table fallback accepts only unique official team aliases in the same sport, canonical league and compatible gender, with both teams matched. Ambiguous aliases/scopes stay unknown. Public odds must be match-winner decimals greater than 1, with bookmaker/source/time per side. Convert American moneylines explicitly; never treat handicap spreads as prices. ESPN A/B phases must match. Scores24 may display different bookmakers on the two sides: retain and visibly label that distinction, without calculating a bookmaker payout. Cached checks retain the original source timestamp. Core refreshes preserve proven enrichment when fixture identities remain unchanged.

All four sports share country/league/club-or-player input suggestions, combined typed filtering, dropdown or typed Sort, ascending/descending numeric rank, points, wins and decimal price sorts. Unknown values sort last in both directions; zero league points are valid. The flat-list view preserves the selected global ordering; grouped view orders within country/league groups.

Checks: `python scripts/check-sports-context.py`, `python scripts/check-sports-daily.py`, `python scripts/check-expanded-sports.py`, `python scripts/check-scores24-sports.py`, `node scripts/check-sports-daily.cjs`. Source fixtures contain only needed standings/quote fields, with affiliate links removed. These are source/data/render regression checks, not browser visual QA.

## Missing A/B coverage and independent update stages — 16 November 2026 repair

The linked hourly task was actually observed paused during the repair and was explicitly resumed at the user's request. Never infer continuity from the last successful run or from a browser reload. Read actual task controls and save only observed state before each run. Keep this task enabled, preserve its hourly Asia/Bangkok schedule, and report an externally changed pause without inventing a cause. A saved enabled schedule is not evidence that a particular later run succeeded.

`refresh-daily.py --fast` now executes multisport fixtures and multisport context **before** optional tennis enrichment. They have separate subprocess timeouts; fixture failure/timeout cannot suppress the rank/odds stage. `refresh-lock.py` uses an OS lock to prevent concurrent local daily writers and a separate shared lock for sports writers. Lock contention reports a skipped run, not a successful fresh update. Locks release on process exit. Retain validated snapshots and source timestamps on all failures; report a failed stage and publish only the successfully validated retained/new data, never an invented success timestamp.

AiScore fixture normalization now retains exact league ID, league page URL and ordered team IDs. `aiscore-context.py` reads public football/basketball league standings, confirming sport ID, competition ID, current season and participant IDs. It includes named `fbDetail`/`bkDetail` fields and teams nested under `tables.teams`. NBA uses conference positions, excluding Cup groups and divisions. Standings pages with no verified current-season data remain missing, even if the site's title advertises standings. Volleyball and badminton continue using complementary verified sources; do not manufacture a league table or a composite doubles world rank. A team missing from a table stays explicit (for example a source may not yet include every team in a lower division).

`nuxt-literal.py` accepts numeric decimal literals and bounded sparse `Array(n)` serialization plus literal array/object assignments. It interprets this restricted data grammar only: never run source scripts, functions, computed assignments, constructors or network code. Parse strings by offset to avoid quadratic copies of large standings pages. Real source fixtures contain only necessary sports data, not page settings or unrelated user data.

Table refresh checkpoints source state every eight jobs. Reuse parsed successful table evidence for one hour; failed source checks retain their original retry timestamp and earlier valid table. Aliases with existing cached ranks must receive a newer publication from the same verified source. Winner-price selection uses actual checkedAt instants, with quality tie-breaks, rather than pinning an older preferred provider forever. Recent UTC source days, including yesterday and the day before, use a 15-minute cache: these contain today's Bangkok fixtures across midnight. Older archived pages may use 24 hours. An empty new response cannot erase a saved verified quote.

`enrichment-health.json` now reports each sport/day's actual rank and A/B quote coverage, independently from the fixture-check clock. The board shows coverage counts and source-check reasons/links for missing fields. `rankedSides` counts actual non-null ranks, not merely records containing win/loss stats. A successful source request which omits a fixture is labelled “not found in the fetched data”; it does not prove that bookmakers worldwide never offered a price. Source errors are visible and retry through the existing hourly workflow. Never substitute zeros for missing ranks/prices or claim 100% source coverage.

Additional checks: `python scripts/check-aiscore-context.py`, `python scripts/check-sports-context.py`, `python scripts/check-sports-daily.py`, `python scripts/check-expanded-sports.py`, `python scripts/check-scores24-sports.py`, `node scripts/check-sports-daily.cjs`. After publication, read all four sports' current-day snapshots, the coverage report, the Mexican league example and the tennis index/health back from the live URL. Compare them with the exact committed assets; do not claim browser/click QA when only data/render checks were available.

## Clickable sports match centers and additional public prices — 16 November 2026

Every daily match now links to `sports-match.html?sport=...&date=...&id=...`. The detail page is shared by football, basketball, volleyball and badminton. Publish the full `dist/sports-detail` directory: per-sport `history.json.gz` and `tables.json.gz`. `build-sports-details.py` must run after sports refresh/history import, including when a preceding source stage failed and retained data. Its daily-link check must stay at zero missing routes. Older imported matches may not have a daily snapshot; their detail route must still open the retained history record and explicitly label that fallback.

`refresh-daily.py` now runs four independent sports stages before optional tennis work: fixtures (190s), context/quotes (160s), bounded `refresh-sports-histories.py` (100s outer / 70s normal budget, 32 public pages fairly rotated across sports), then `build-sports-details.py` (45s). No new task is needed. The existing hourly task retrieves the latest source and invokes this command. Keep old history across years. `data/sports-history.json.gz` stores normalized sports-only records and resumable source checks. Each history page is verified against the selected source match/sport/participant IDs. Scores24 imports explicit ended records from team histories and H2H; AiScore football imports only `matchStatus=3,statusId=8` records with verified team IDs. Do not infer completion from kickoff time, a nonzero score, a future 0-0 or an unlabelled form array. Ignore unrelated source state/settings.

The public Scores24 frontend fetches additional match-winner prices through an unauthenticated JSON request at `/rapi/localized/matches/markets`, with `lang=en`, `audience=en` and `slugs[SPORT][INDEX]`. `scores24-markets.py` implements that exact public serialization in batches of at most 40. No API key, copied page token, login, affiliate link, payment or source-script execution is used. Verify returned sport, event ID and match slug against the provider context, and preserve original provider team order separately from displayed A/B order. Cached offers must retain participant IDs; refuse them when an event ID has been recycled for a different opponent. Reversed pairings reverse quote sides and participant IDs together. Never add prices by guessing participant-name translations.

Some public market responses contain genuine A/B decimals but **do not disclose a bookmaker**. Keep `bookmaker=null`, `bookmakerStatus=not_disclosed`, `sameBookmaker=null`, source evidence and identity proof. Display “ต้นทางไม่ระบุ Bookmaker”, never a made-up bookmaker, a false “different bookmaker” warning, or a synthetic payout. Timestamp anonymous source prices as fetched snapshots, not bookmaker opening/closing times. API omission/empty results remain explicit; no free source is claimed to cover every lower-division fixture. Source failures preserve earlier evidenced prices and dates, with a visible retention notice.

`sports-statistics.py` reads explicit season, home and away columns. NBA/NCAA use W/L records, not league points; averages are labelled as averages. Missing football draws cannot be assumed zero to fabricate played totals. Overall/home/away positions must come from the published table; never renumber absent home/away standings. The match center groups separate Conferences/stages, highlights A/B and links each row to its retained team history. Archive W/D/L and form are explicitly separated from official season totals. Before-match summaries exclude the selected match and any later fixture by actual timestamp; an optional archive-all selector changes this explicitly. Pending/cancelled/conflicted outcomes do not enter wins/losses. A/B direction is based on verified participant identity. Badminton without a league table still has available team/player history and H2H; do not invent a mixed/doubles league ranking.

Check `python scripts/check-scores24-markets.py`, `python scripts/check-sports-statistics.py`, `node scripts/check-sports-match.cjs`, and all existing sports/source/identity checks. Publish source, detail assets, snapshots and health together, then read back current-day data, the actual Mexican example, anonymous prices, the detail page and all four detail bundles. Counts describe the retained connected archive, not complete career history or worldwide coverage. Browser visual QA must be reported separately when unavailable.

The normal sports table cache is now 15 minutes, so a slightly early hourly job cannot accidentally reuse a nearly one-hour-old table for a second hour. Existing verified data is retained on Retry-After. Public context/history requests share persisted host backoff: HTTP 429 stops further uncached requests to that host for its Retry-After duration (one hour fallback); do not rotate identities or bypass it. The tennis market writer's outer allowance is 180 seconds, preserving its bounded 105-second importer and checkpoints; the 09:12 run exposed that 120 seconds could terminate it during final writes. Source failure still cannot erase quotes. Historical source-completed records with an unconfirmed winner remain visible but do not enter verified W/D/L totals. Preserve daily price evidence when a newer result-only history row updates the same participant pairing.


Public GoldEdge fallback: `refresh-daily.py --fast` now runs `refresh-sports-odds-fallback.py` after context and before history (110s outer, 80s importer, 32 pages). Do not duplicate this writer. Parse public embedded JSON only via goldedge-sports.py; retain actual named bookmaker books/ref, never modeled fair odds. Rotate discovered football/basketball league pages; refresh retained event URLs within budget and honor shared Retry-After. Keep prior successful quotes on failure and retain quotedAt separately from checkedAt. Bind cached prices to exact provider/event/ordered participant IDs and kickoff. Join exact pair/country/time; canonical URL aliases require both full names in the URL. A maximum 15-minute kickoff discrepancy is accepted only with exact names and identical verified final results and is disclosed. Reject ambiguous, wrong-country, changed-opponent and mismatched-result events. Correct the five verified Mexican fixtures to Liga TDP per bound event evidence; exclude incompatible original standings contexts. Never globally relabel a league. Daily A/B prices are visible under team names; match details compare real bookmakers and label closing quotes. Check python scripts/check-goldedge-prices.py and node scripts/check-goldedge-ui.cjs. Read back all five data/goldedge-price-fixtures.json.gz examples after publishing, including both prices, named bookmakers and league. This expands connected-source coverage; do not claim every worldwide fixture has a price.


All-league price repair: GoldEdge competition sitemaps now discover all publicly listed football/basketball leagues, not only homepage leagues. Rotate 64 pages per hourly run (80s), half for missing-price competitions and half fairly by oldest check. Discovery uses same-domain strict competition URLs from public XML with entity resolution disabled. Keep the full catalogue, source timestamps and deferred errors in fallback-odds-health.json. Priority league pages in data/sports-odds-priority-leagues.json address reported gaps but are not a whitelist. Exact source-team aliases in data/sports-team-aliases.json are scoped to provider participant ID, country, source league and original full name; alias joins additionally require identical kickoff and verified final score. Never strip state suffixes or guess team translations globally. Check scripts/check-brazil-prices.py along with previous checks; read back all eight reported Mexican/Brazilian examples after publishing. The existing hourly task covers daily refresh for every connected sport and league; no task duplication or schedule change. Source catalogue coverage does not mean every league or bookmaker globally supplies prices. GoldEdge price-provider filters now include attached quote providers, keeping matches whose primary results provider differs.


Persistent all-league price queue: fallback now defaults to 128 pages per run, including reserved archived-event slots. A full initial catalogue backfill was run separately. Record lastAttemptAt for failed pages so an unavailable page cannot monopolize the oldest-first queue; keep successful checkedAt unchanged on errors. Persist sanitized source events under goldedge.events and rejoin them on later runs, retaining each source fetch timestamp. Thus a repaired alias or a newly discovered daily fixture can receive existing source evidence without waiting for its league page again. Source histories, configured priority leagues and fair all-league rotation share the bounded queue. refresh-sports-context.py now uses merge_offers to preserve all other providers when Scores24 returns a new or empty snapshot. Test check-argentina-prices.py, plus the Brazilian/Mexican and all sports checks. Read back all eleven reported examples after publishing. Preserve the enabled hourly schedule; report actual failed requests and never turn attempts into successful timestamps.

## Explicit career highs and recent-context timeout repair

`refresh-career-high.py` reads WTA's public profile `data-player-stats` career object, verifying the official player ID and birth date. It stores separate singles/doubles highs and the source's explicit highRankDate in `dist/career-high.json`; missing dates stay null. Do not substitute a minimum from partial ranking history for a career high. The bounded hourly importer rotates up to 24 profiles with two requests in flight; HTTP 429 stops queued requests and persists Retry-After (at least one hour), retaining successful records. New player comparisons and daily A/B cells share this evidence; doubles shows each member's doubles career high, never a fabricated combined rank. Preserve the file and run `python scripts/check-career-high.py`, `node scripts/check-player-profile.cjs`, and `node scripts/check-daily-ui.cjs`.

The recent sports context importer previously loaded and rewrote all archived dates despite computing a recent-date selection, causing its outer timeout and stale publication health. `--recent` now limits document work to that selection and preserves older health-date entries; hourly network work uses a 70-second budget to leave time for persistence. Keep old snapshots and original evidence timestamps. A genuinely failed context stage may be retried once after other writers have finished; rebuild sports details after a successful recovery, then run the usual context/identity/detail checks and live readback.

## Daily Excel columns
Football, basketball and volleyball share the 45-column Sports Matches Excel order. Correct the repeated A W/D/L headers after team B to B. Badminton uses the tennis 45-column order. Missing season/prior-season/highest ranks and unlabelled HT remain unconfirmed; never derive them from partial archives. All source period scores remain visible. Preserve source-linked match navigation, individual A/B quotes and timestamps. Run check-sports-daily.cjs for all four sports and check-sports-match.cjs. Ignore the mistakenly supplied Sports_Odds_Import_Export_v2.4.1 file.

## Append-only observed odds history
Run build-odds-history.py automatically after sports stages and after tennis market imports. It appends deduplicated source observations for recent/pending fixtures to dist/odds-history/<sport>/<day>.json.gz; never clear older files or replace source timestamps with build time. Retain Bookmaker, provider, selection, period, unit, line, price, quotedAt, checkedAt, phase, match ID and ordered participants. Source times without a timezone remain explicitly unconfirmed. This records available hourly snapshots, not all intrahour market ticks. Publish odds-history.html/js and the whole history directory. Markets not returned by connected providers stay missing; do not label match-winner quotes as double chance, handicaps, or totals. Read back odds files and test check-odds-history.py. Keep the existing hourly schedule enabled.

Football center uses verified archive matches and league tables; all-world completeness is not claimed. refresh-football-rosters.py rotates 16 official ESPN league/team-ID roster requests each hourly run, validates response team ID, and retains previous rosters on failure. Do not infer transfers from changes in squad membership. Publish football.html/js and football-rosters.json.gz.

### Basketball daily boards in the independent release

The hourly workflow runs the shared collector with `--basketball-ahead 7`.
Only basketball extends through the seventh day after today in Asia/Bangkok.
The collector requests both US dates intersecting each local day, reuses
ESPN and Scores24 boards across days and leaves the shared Betapilive limit
unchanged. One standings fetch per active ESPN league is shared by the window.
A scoreboard W/L fallback has no league position. After collection, the
independent publisher also checks up to two missing closed ESPN seasons and
refreshes up to four native Scores24 tables per pass. It rotates league
requests, verifies the team identities and season, and retains confirmed
observations if a source is unavailable. For an unconfirmed tip-off only
a verified prior season may populate a new form entry. Recheck that binding
when the provider confirms the time.

The home dashboard reads the same daily index. Basketball uses the daily
table's country and competition groups and keeps the original provider clocks.
Basketball full-game results and exports show wins and losses with Win %.
Quarter ties remain in the source results. Unconfirmed tip-offs have
a blank time. Missing sources never prove that a schedule is empty.

The independent publisher validates the native event ID, ordered teams, date
and observation time before adding an ESPN fixture. AiScore rolling evidence
is valid only for the fixtures actually returned. The canonical board is
`dist/sports-daily/basketball/YYYY-MM-DD.json.gz`. The index, detail lookup
and per-day form files are derived in the same publication. The web table
and export retain the existing column layout. The independent release checks
the published daily and form files for all eight days when present.

Offline checks run from the repository root.

```sh
python scripts/check-basketball-daily-window.py
python scripts/check-basketball-scoreboard-records.py
python scripts/check-basketball-previous-season.py
python scripts/check-basketball-scores24-tables.py
python scripts/check-hourly-sport-recovery.py
node scripts/basketball-daily-column-audit.cjs --self-test
```
