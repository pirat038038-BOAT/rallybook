# Badminton daily and weekly data integration

## Current architecture

- Daily source refresh: `scripts/refresh-sports-daily.py`; canonical date
  archives `dist/sports-daily/badminton/YYYY-MM-DD.json.gz` (Bangkok date).
- Tournament center: `dist/badminton-league-center.html`; retained season
  calendar `dist/badminton-season-calendar.json`. Calendar events are not
  match fixtures and must not create fictitious players, kickoff times or results.
- Official rank archive/import: `scripts/badminton-ranking.py`, authorized inbox,
  `dist/badminton-ranking/index.json` and dated discipline snapshots/history.
  Daily fixtures use the exact identity and date-bound rank sidecar beneath
  `dist/sports-detail/badminton/ranks`.
- The official ranking center keeps the previous-week and monthly columns,
  with a separate arbitrary selected-publication comparison, both rank and
  points change, filters and export. Select any available earlier publication
  in the same discipline; compare all observed ranks or top 200. Missing
  observations are not confirmed new entries/dropped ranks.
- Badmintok private library keeps its own source identity and local profile,
  results, ranking history and exports. Arbitrary selected-date comparison
  uses verified member profile IDs, including both members of doubles; no
  source-reported weekly movement is reused for a different reference date.

## Configure authorized BWF feeds

The existing hourly workflow checks the ranking feed when both GitHub
repository Actions variables are configured:

- `RALLYBOOK_BWF_RANKING_FEED_APPROVED=yes`
- `RALLYBOOK_BWF_RANKING_FEED_URL`: explicitly approved HTTPS normalized JSON
  feed (schema 1, authorized true, rows with publishedDate, discipline, bwfId,
  rank, points, source, optional verified participantKey/name/country).
  Preserve publication date; rank observations are not inferred from a
  calendar or copied from a previous week.

New order-of-play adapter checks at most once per hour when:

- `RALLYBOOK_BWF_ORDER_FEED_APPROVED=yes`
- `RALLYBOOK_BWF_ORDER_FEED_URL`: explicitly approved HTTPS normalized JSON
  feed (schema 1, authorized true, matches). Match keys: source, checkedAt,
  start (timezone-aware), eventId, matchId, category, competition, country,
  optional round, status, a and b with playerIds and names. Completed regular
  matches require explicit resultType, winner, score and periodScores. Source
  must satisfy the existing BWF public tournament URL validator.

No keys, private credentials or unlicensed data may be committed or placed in the
URL. These flags attest to collection **and publication** rights; enabling a
flag alone does not create or authorize a feed. The staging file is public
repository data. No access is attempted without configuration, and no redirects
or paid calls are performed. On zero/failed/invalid response the adapter retains
the prior export. The existing importer validates/merges actual fixtures and
checks rescheduling and final-score conflicts. No odds are synthesized. The
adapter's bounded staging file retains prior observations, so manual review of
retention/size is needed before a high-volume long-running rollout.

## Verification

```sh
python3 scripts/check-badminton-order-feed.py
python3 scripts/badminton-daily-column-check.py --self-test
node scripts/check-badminton-ranking-center.cjs
node scripts/check-badmintok-private-library.cjs
python3 scripts/badminton-daily-column-check.py --date YYYY-MM-DD
```

The hourly column monitor reports the coverage of each observed eligible
column and separately for MS, WS, MD, WD, XD and unknown. A zero-row board,
missing source, or ineligible column is N/A, not 0% or 100%. The known boards
are not proof of complete worldwide fixture coverage.
