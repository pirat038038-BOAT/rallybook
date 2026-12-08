# Basketball SQLite read model

Canonical daily boards remain the source of truth. The optional local index
uses only existing canonical gzip JSON, not a new data provider.

Python 3.10+; run from repository root:

```sh
python scripts/test-basketball-database-index.py
python scripts/build-basketball-database.py --output local/basketball.sqlite --from 2026-12-06 --to 2026-12-08
python scripts/build-basketball-database.py --output local/basketball.sqlite --from 2026-12-06 --to 2026-12-08 --replace
```

Omit both dates to index all discovered canonical board dates. With explicit
dates, missing boards are recorded as unavailable, not as zero matches.
Use a private local output directory; do not publish the database or commit it.

Tables: board, match, league_coverage. Views: daily_coverage, league_totals, team_matches, team_directory, league_directory. Team directory entries are observed names scoped by league/country/gender, not globally resolved team identities.
For example:

```sql
SELECT * FROM daily_coverage ORDER BY day DESC;
SELECT * FROM league_totals ORDER BY completed_count-complete_count DESC;
SELECT day, team_a, team_b, score_json, period_scores_json, half_scores_json
FROM match WHERE team_a = 'Boston Celtics' OR team_b = 'Boston Celtics'
ORDER BY day DESC;
```

Completeness is the existing canonical completed-result-field measure, not
global fixture coverage. Missing scores are not inferred. Duplicate or invalid
identities are omitted from match indexing but counted in coverage review.
Every build reconstructs a snapshot, verifies totals and SQLite integrity,
then replaces only its own prior generated database when --replace is used.
No provider request, quota consumption or canonical write is performed.
Run after an existing successful refresh in a sequential process, not during
a concurrent writer. Replacement refuses to drop previously readable dates;
use a separate output filename for a narrower scope.

The pull-request CI runs synthetic tests and builds/rebuilds the real retained
boards without network requests to providers. After successful hourly publication,
the existing workflow now builds a temporary index and records aggregate counts
in its GitHub job summary. This does not publish or retain SQLite files between
runner executions. A persistent private database and web API are not yet wired.
No additional schedule or provider calls are introduced.

## Team form (schema 4)

Rebuild the local SQLite index before using the read-only query:

```sh
python scripts/query-basketball-team-form.py --database local/basketball.sqlite --team "A" --competition "League A" --country "Test" --gender men --before 2026-12-08T12:00:00+07:00 --opponent "B"
```

Returns last 5/10/15/20/25 verified completed results, wins, losses, scoring
averages, sample size and optional H2H within the exact team/competition/country/
gender scope. No invented scores, disputed results, unknown start times or
ambiguous simultaneous games. A/B is not necessarily home/away. This is a
retrospective report on the current database, filtered by match start time,
not a point-in-time backtest; historical availability and end time are not verified.
Team names are not globally resolved, and match IDs across dates may still
need further reconciliation. No API requests are made.

## Scoped identities and period statistics

The schema 4 index stores deterministic SHA-256 team IDs based on exact
(name, competition, country, gender) tuples. Incomplete scopes are not assigned
IDs. These are internal scoped IDs, not provider IDs or a global club registry.
Changes in names or scopes require a future alias/identity review.

The query adds Q1–Q4, 1H, 2H and OT statistics for the same recent-match windows
and optional H2H. Every segment reports the actual sample size separately from
the number of matches in its window. OT is the combined overtime score for
games with verified overtime; regulation games are excluded from OT averages.
Only explicit ESPN format verification or coherent, evidence-backed API quarter
sums qualify; men's college two-half games never receive fabricated quarters.
A/B does not establish home/away and neutral venues are not inferred.
Cross-date duplicate match IDs within the selected query are excluded.

## Season directory and observed results

Season records are accepted only from an ESPN basketball context whose feed,
season year, source game URL, team IDs and table key agree with the canonical
match. Calendar year is never substituted for a missing season. Other providers
and unbound contexts remain unclassified.

The `season_directory` view lists available observed seasons; the
`observed_season_results` view aggregates played, wins, losses, win percentage,
points for and points against. It is not an official league table, does not
infer regular-season/playoff membership, and is not a historical snapshot of
the official standings. Only retained eligible games are counted.

Append `--season-feed basketball/nba --season-year 2027` to the team query to
filter its existing form, H2H and period windows. Use the actual source season
year displayed in the directory. Home/away still needs separately verified
venue evidence; side A/B is not a home/away label.

## Private historical standings archive

When provider retention is authorized, run locally after each successful
source refresh, using a persistent private directory outside the repository:

```sh
python scripts/archive-basketball-standings.py --self-test
python scripts/archive-basketball-standings.py --output "$HOME/private-rallybook/standings.sqlite"
```

This separate append-only SQLite archive uses the actual checkedAt timestamp,
not attemptedAt. Existing snapshots are never overwritten; identical repeats
are ignored and conflicting repeats are reported. Retained tables after a
failed request can be archived only under their original observation timestamp.
The snapshot_directory view lists observed scopes and team counts; standing
records retain source team IDs, rank, stage, group and available statistics.
No inferred historical rankings, automatic canonical team mapping, or provider
requests. Past overwritten snapshots cannot be reconstructed by this script.
Do not publish the database, upload it as a public CI artifact, or commit it.
CI tests synthetic fixtures only for this archive; the existing hourly runner
does not yet persist it. Home/away and player records remain separate work.

## Private NBA player directory

The offline `archive-basketball-players.py` imports an explicitly authorized
local BALLDONTLIE NBA player page wrapped with provider, scope, endpoint,
observedAt (actual timezone-aware collection time) and payload (data list).
It does not call the API or collect pages itself.

```sh
python scripts/archive-basketball-players.py --self-test
python scripts/archive-basketball-players.py --input /private/nba-players-page.json --output "$HOME/private-rallybook/players.sqlite"
```

The player_directory view exposes each source ID's latest observed profile.
The player_team_history view retains team observations and the previous
non-null observed team ID, not confirmed transfer events. Duplicate or
conflicting records are rejected or reported; older snapshots remain intact.
No season membership, match-level player performance, injuries or complete
league coverage is inferred. Provider permission and actual saved player pages
are prerequisites for real use; synthetic CI never uses live data or secrets.
Do not publish the private database or commit source pages.
