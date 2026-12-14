# Ranking recovery V20

This is a local, conservative recovery workflow for the four ranking archive categories. It does not call providers or publish data.

## Dry run

From the repository root, using Node.js 22:

```sh
node scripts/rank-recovery-v20.cjs men-singles dist/rank-chart-history/men-singles.json.gz dist/daily/rankings dist/official-ranking-history
```

Replace both category and archive filename together for women-singles, men-doubles or women-doubles. The compact archive does not contain its category internally; use the matching file. Candidate directories may also contain independently reviewed original-format snapshots. Only gzip JSON snapshots are read.

The report lists missing and incomplete expected publications up to the archive's as-of date. A candidate must have the exact category and date, a complete flag, a valid HTTPS source, positive integer rankings, and consistent ranking rows. The flags and URLs do not independently prove provenance: verify the source and its completeness before using any candidate.

| State | Meaning |
|---|---|
| ready_missing | Missing date, candidate meets structural checks |
| ready_upgrade | Incomplete date, candidate preserves all existing positive ranks |
| candidate_missing | No candidate |
| candidate_invalid | Candidates fail structural checks |
| candidate_conflict | Eligible candidates disagree |
| archive_conflict | Multiple archived publications for that date |
| would_change_verified_rank | Candidate disagrees with or omits an existing positive rank |
| calendar_unverified | Calendar needs verification before recovery |

Complete existing publications are not replaced. Future dates are excluded. Existing malformed ranking references stop the planner rather than silently rewriting them.

## Stage after review

```sh
node scripts/rank-recovery-v20.cjs men-singles dist/rank-chart-history/men-singles.json.gz dist/daily/rankings dist/official-ranking-history --stage-dir recovery-review
```

This writes original-format candidate snapshots only into the specified review directory outside dist, with SHA-256 checksums in the report. Existing staged files are not overwritten. Inspect all staged files and competing originals before any manual import into the original snapshot store. The normal build-rank-chart-history.py builder selects snapshots from the two original directories; confirm it selects the reviewed candidate and preserves existing ranks after rebuilding. Staging itself does not restore the live database. Do not commit staged files or overwrite source snapshots without review.

Run `node scripts/check-rank-history-charts.cjs` to check the recovery fixtures together with existing chart checks. No additional provider quota is used by this utility.
