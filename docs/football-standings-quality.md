# Football standings quality center (Phase 24)

Public page: `football-standings-quality.html`. Links are available from the existing standings and daily quality pages.

The derived report `sports-detail/football/standings-quality.json.gz` is generated during independent website staging, not committed into the canonical source archive. It uses the retained tables, history and league master, records SHA-256 input digests and is verified by public release readback. No provider requests or canonical data writes are made.

## Measures

- Nine numeric standings columns, separately for Overall, Home and Away. Valid zero counts; negative points and goal difference are valid integers. Denominator is the team rows of the selected latest unambiguous source snapshots, not the number of teams in the world.
- Six existing audit metrics: fields, identity, history, halves, pre-kickoff ranks and venue. Keep their denominators and review status separate. Do not average different metrics or treat unknown denominators as zero.
- Missing/unknown/conflicting league-season directory entries are separate from numeric coverage. The master is a retained inventory, not worldwide coverage.
- Filter by country, league, season, provider and search. Sort review/below/unknown/pass, then missing count. CSV exports the complete filtered metric queue, not only the visible page.
- Source timestamps and report generation timestamps are separate. The report is refreshed from the published website hourly while the page is visible; a failed refresh retains the last valid report in memory. No claim that the provider was refreshed.

## Verification

```sh
node scripts/check-football-standings-quality.cjs --retained
node scripts/build-football-standings-quality.cjs --public dist --output /tmp/standings-quality.json.gz
```

The staging report is optional if input files are invalid or the asset limit is reached; the existing website remains deployable. The dashboard explicitly reports unavailable data. Unapproved recovery candidates are excluded. The next priority is increasing verified source coverage, not adding artificial statistics.
