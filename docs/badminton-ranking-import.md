# Badminton ranking evidence

Official reference: https://bwfbadminton.com/rankings/ . Ranking categories are MS, WS, MD, WD, XD. The importer does not fetch or scrape the website; use a permitted, verified export. Never publish fabricated rows.

CSV header: `publishedDate,discipline,bwfId,participantKey,rank,points,source`.

Use the publication date, not download date. For doubles, use a verified stable pair ID (not either player's ID). Bind `participantKey` only when identity is independently verified against the archive `aKey` / `bKey`. Unmapped rows remain stored but do not attach to matches. The source field is a provenance URL, not proof of verification by the importer.

Run `python scripts/badminton-ranking.py verified.csv` to merge the export into `data/badminton-ranking-snapshots.json`, then `python scripts/build-sports-details.py` to regenerate the match archive. Import is atomic, rejects contradictory snapshots and does not use a same-day publication because the timestamp is unknown. Rankings older than 14 days are not attached. This is a conservative project policy, not a BWF rule.

Run `python scripts/check-badminton-ranking.py` and `node scripts/check-monitor-charts.cjs`. No live BWF data is bundled. Automated weekly fetching, verified identity mapping, complete ranking coverage, ranking-center browsing and ranking-point trend graphs remain separate tasks.

## Ranking Center

Optional CSV columns `name,country` are published only as provided; missing values are not guessed. The normal sports archive builder now generates the dated ranking index and gzip snapshots under `dist/badminton-ranking/`. The existing badminton daily page loads the center on demand. Weekly movement uses the most recent earlier publication within 14 days; monthly movement compares with an earlier publication 28–42 days old. Unmatched IDs have no change value. Rising Stars means rank improvement, not an age classification. Filter by country, category, date and rank; CSV and XLSX export use the filtered rows.

Source access candidates (not connected): official BWF data API application at https://extranet-api.bwf.sport/ ; Sportradar ranking endpoint documentation at https://developer.sportradar.com/badminton/reference/badminton-rankings ; Badminton API archive tier documentation at https://badmintonapi.com/documentation . Provider credentials and publication rights must be established before enabling automated acquisition. Third-party IDs must not be treated as BWF IDs without verified mapping.

### Ranking history dashboard
The ranking-center builder now emits `dist/badminton-ranking/<category>/history.json.gz` for each category, containing observation dates and rank/points by stable BWF ID. The ranking center lazily loads this file when a participant is selected. Historical views stop at the selected publication date; missing observations are gaps, not zero or interpolated values. The 12/26/52/104 selector counts imported publication dates, not guaranteed calendar weeks. Country summaries and falling/rising rankings describe the filtered imported snapshot only; counts for doubles represent pairs. Country is source-provided, not inferred. No live ranking feed is introduced by this feature.
