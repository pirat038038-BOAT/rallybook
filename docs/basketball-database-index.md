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
