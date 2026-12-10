# Private ranking observation timeline

After importing authorized ranking HTML snapshots into the private history database, run `python scripts/badmintonstatistics-ranking-timeline.py --db PRIVATE_DB --category MS --member-id SOURCE_ID --authorized-private-use`. Doubles require a second `--member-id` for the exact pair. The command returns observation timestamps, rank, points, changes in rank and points, and explicit nulls where the identity was absent. A positive rankChange means an improved rank (smaller numerical position). Changes are calculated only between adjacent observed snapshots containing the same exact member identity; no interpolation across missing observations. This is a graph-ready private JSON series, not a chart or web UI. Dates indicate capture times, not BWF publication weeks. Unified Rankings remain separate from official rankings. The command uses the existing archive read-only, rejects inconsistent snapshots, and does not make network requests or publish records. Synthetic tests include reversed doubles member order and missing observations.


### Private ranking chart (V8.6)

```sh
python3 scripts/badmintonstatistics-ranking-chart.py --db /private/history.sqlite --category MS --member-id 101 --days 90 --output /private/rank-chart.html --authorized-private-use
```

For doubles supply two member IDs. Open the generated HTML in a local browser. The rank axis has better (lower) ranks at the top; ranking points have a separate chart. The time axis uses UTC observation timestamps. Missing observations break the line rather than inventing a value. Best observed rank is limited to the chosen 1–366-day window, not a verified career-high or official BWF rank. This reads the capture timeline archive, not the selected historical ranking-page archive, and does not merge those date semantics. The file is created exclusively with private permissions outside the repository; no network requests or live publication.
