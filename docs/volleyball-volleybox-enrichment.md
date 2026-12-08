# Volleybox authorized fixture enrichment

Volleybox is a useful reference for team/player records, competition results,
standings and schedules. The documented free integration is the latest-transfers
display API, not a general match-data feed: https://volleybox.net/widgets .
Terms at https://volleybox.net/terms prohibit unauthorized scraping/harvesting.
Request data-feed and storage/publication rights at https://volleybox.net/contact .
Recheck the terms announced to change on 2026-12-12 before any integration.

## Current scope

The offline importer accepts an operator-reviewed normalized manifest derived
from an authorized export, not an assumed Volleybox API response. No real
Volleybox data is bundled. No scraping, API calls, scheduler changes or live
publishing. The free transfer display API cannot supply the missing standings,
set scores, historical ranks or odds by itself.

Supported fields: gender, round, pool and complete best-of-five regulation set
scores agreeing with an already recorded final result. Only explicitly approved
fields, exact ordered local fixture IDs, team names, competition, date, kickoff
and source are accepted. Existing conflicting values or evidence are untouched.
The operator must independently establish the external-to-local binding and
permission; the software does not prove a grant or validate a remote page.

## Local manifest shape

Use an authorized local file, outside the repository. The example below names
keys, not actual source records or an actual permission grant.

- source: Volleybox
- permission: durableStorage (true only with actual permission), redistribution
  (separate explicit approval), reference, reviewer, reviewedAt, expiresAt,
  fields (subset of gender, round, pool, periodScores)
- fixtures: externalId, binding (exact id/provider/source/aId/bId/a/b/competition/
  country/discipline/start/date from retained Rallybook row), sourceUrl (HTTPS
  Volleybox match page), observedAt, start, gender, fields (approved values).
  For periodScores include score and winner matching the retained final result.

Dry-run, reporting aggregate counts without changing the input:
```sh
python scripts/volleyball_volleybox_enrichment.py /private/daily.json.gz /private/reviewed.json
```

For an explicitly authorized private output, add
`--output-private /private/new-snapshot.json`. Existing files are not overwritten;
output inside the repository is refused. Nothing is published automatically.

## Next integration gates

1. Obtain written permission and actual documented match/standings feed schema.
2. Review provider IDs and mappings for the largest missing-column leagues first.
3. Dry-run against retained fixtures and measure additional verified fields.
4. Extend to season standings/ranks/points only after defining their source
   timestamps and competition scope. Odds require another authorized source.
5. Approve production publication separately.


## Licensed standings storage

`scripts/volleyball_volleybox_standings.py` adds two isolated SQLite tables.
Run its `migrate(conn)` on an existing local V2 database outside a transaction.
Register a genuinely licensed Volleybox source and review the season and team
bindings with the existing source-integration module before importing.

`import_table(conn, source_id, manifest, now, dry_run=True)` accepts a
normalized local manifest with permission (durableStorage, standings,
reference, reviewer, reviewedAt, expiresAt), externalSeasonId, seasonLabel,
gender (M/W), scope, sourceUrl, observedAt, expectedTeams and rows. Each row
has externalTeamId and optional integer rank, points, played, wins, losses.
Use null for absent values, not zero; a genuine zero is retained.
These keys define Rallybook's local import contract, not a remote API schema.

The default dry run rolls back all writes. A committed observation is immutable;
an identical retry is safe. Partial tables are explicitly counted, and
`latest_table(conn, source_id, season_id, scope, as_of)` returns one whole
observation at or before the requested time, without mixing dates.
League table ranks are not world rankings or automatically previous-season
final ranks. No public daily board or live scheduler is wired to this module.


## Private pre-match standings fill

The pre-match bridge exposes `preview(conn, source_id, document, manifest, now)`
for aggregate candidate counts and `enrich_private(conn, source_id, document,
manifest, now)` for a separate in-memory enriched copy and report. Both require
current private-use permission and exact reviewed fixture, team and season
bindings. The latter also requires explicit standings and durable-storage
permission. It does not write SQLite, archive files, or public site assets.

A missing standings side may receive rank, points, wins and losses from one
table observation at or before both kickoff and the retained match observation.
Existing nonempty sides are untouched, genuine zeros are preserved, and the
table's original observation timestamp and source are retained. No standings
are represented as live, and no prior-season final ranking is inferred.
The returned representation is private only; no production/UI adapter is
enabled and no actual Volleybox records are included.
