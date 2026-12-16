# Football League Center V13

New read-only entry: dist/football-leagues.html. Uses existing footballLeagueDirectory and retained history/tables via RallybookHubCore. Country/category/league navigation, search, season and snapshot filters, overview, standings, results, upcoming fixtures, calendar grouped by Thai date, teams and coverage. Existing Football V11/V12 pages remain available.

Season filters use explicit single ESPN league-season keys; records without evidence remain visible in all-period view. Future fixtures require scheduled status, a timezone-qualified future kickoff and no explicit conflict or unconfirmed kickoff. Standings are provider snapshots, not reconstructed. No new API calls to external providers. No claim of full worldwide coverage.

Run: node scripts/check-football-leagues-v13.cjs. Follow-up: timeline chart, favorite leagues, team/player deep links, official bracket data, independent browser smoke test and coverage audit.

## V13.2
Adds browser-local favorites, Thai-date presets, kickoff timeline (not inferred match duration), week/month summaries and sport-center entry. Synced latest main to preserve concurrent standings/form and badminton navigation changes. Legacy page guard checks actual body ID. Timeline displays up to 31 dates; table pagination remains independent.

## V13.3
Observed standings history: previous calendar week, prior numeric season, or explicit older snapshot of the same ESPN competition. Exact provider league key and verified team ID required; scope must match for rank deltas. Cross-season points deltas are not calculated. Weekly chart uses the latest actual observation in each Thai week; duplicate latest observations are ambiguous, no synthetic data or interpolation across missing weeks. Best/worst refers only to observed weekly samples. Existing standalone standings form and season comparison remain available. Main synchronized again to preserve concurrent work.

## V13.4
League form table 5/10/15/20/25, overall/verified home/away, cutoff at selected source snapshot observation. Rejects duplicate IDs, aliases, pair/time, inconsistent scores, uncertain identity, ambiguous season and mismatched Thai date. Only full windows ranked within group; query does not change ranks. Points are form-only 3/1/0. Weekly points chart and CSV exports with formula escaping. Restores static anchor for dynamically rendered Five-Sport Coverage panel to resolve navigation regression without removing the existing panel.

## V13.5
Team A/B comparison with verified source team identities, common league-season, form 5–25, overall/verified home/away, goal and W/D/L charts, two-team weekly rank/points chart for matching scopes, same-season all-venue H2H, CSV and source-bound links to existing club profiles. The form index checks duplicates against the full loaded match archive. Historical form uses kickoff cutoff, not a claim that the current archived result was already known at the snapshot time. Main now includes the Five-Sport Coverage anchor fix independently; preserve its newer dashboard files.

## V13.6
Player & Squad tab: lazy-loaded latest source roster, verified feed and team identity, search and CSV. Separate observed season statistics from accepted match records, validated metadata and unique lineup player IDs. Player identity scoped to club, no merging transfers. Goals, assists, minutes, appearances and cards only from explicit matchStats; missing values remain null. Counts of known metrics and validated team lineups are displayed. Sort observed totals, not official leaderboard ranks. Match detail and player history CSV. No inferred goalkeeper metrics or historical squads.

## V13.7
Advanced Player Analytics tab compares two verified player-club identities in one league-season, last 5/10/15/20/25 listed matches or all available. Explicit totals with known sample counts, goals/assists per 90 using only paired positive-minute observations, separate match histories and CSV. Chart aligns by recency (not dates), latest 25, labels above bars, missing values shown as gaps. Roster listing does not prove appearance. No inferred goalkeeper metrics or cross-season transfers. Shared player model cache reused.

## V13.8
Career tab: latest unambiguous snapshot per exact ESPN league feed, up to eight seasons, excluding future and ambiguous observations. Search verified provider player ID across seasons, show separate club observations and observed season totals only if match IDs are unique. Compare two seasons and chart goals, assists, appearances, minutes, paired per-90 rates. No inferred transfer date or cross-league career claim. CSV season totals and observed club history. Shared archive identity index preserves global duplicate/alias checks while avoiding repeated full scans for each season. Goalkeeper metrics deferred: the current exporter only whitelists minutes, goals, assists and cards; team clean sheets are not individual goalkeeper statistics.

## V13.9
Goalkeeper Center: exact match lineup position G/GK/Goalkeeper, explicit per-match saves, shotsOnTargetFaced, goalsConceded and cleanSheets added to the source normalizer. No additional API calls or inference from team results. Missing and conflicting values omitted, zero is retained only with appearance evidence. Save percentage and conceded per 90 use paired observations only. Observed metric coverage, sorting, A/B comparison, match chart, CSV. Existing archived rows may not contain the new metrics; live field availability and backfill remain unverified. Python parser regression tests added.

## V14.0
Daily Data Quality tab: hourly pipeline publishes derived gzip report for Bangkok today and next two days, reusing the canonical V9.13 audit. Global duplicate exclusion before grouping, exact observed country/competition labels (not canonical league identity), per-column eligible/available/missing and exact integer 90% target, freshness at audit time, report age, priority by selected column gap, CSV. Missing report or no denominator is unknown. Existing archive coverage remains separate. No provider calls, no fixture mutation, no guarantee of worldwide schedule completeness. CI prints retained-data measurement and runs offline grouping tests.
