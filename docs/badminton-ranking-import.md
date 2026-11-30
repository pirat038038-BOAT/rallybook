# Badminton ranking evidence

Official reference: https://bwfbadminton.com/rankings/ . Ranking categories are MS, WS, MD, WD, XD. The importer does not fetch or scrape the website; use a permitted, verified export. Never publish fabricated rows.

CSV header: `publishedDate,discipline,bwfId,participantKey,rank,points,source`.

Use the publication date, not download date. For doubles, use a verified stable pair ID (not either player's ID). Bind `participantKey` only when identity is independently verified against the archive `aKey` / `bKey`. Unmapped rows remain stored but do not attach to matches. The source field is a provenance URL, not proof of verification by the importer.

Run `python scripts/badminton-ranking.py verified.csv` to merge the export into `data/badminton-ranking-snapshots.json`, then `python scripts/build-sports-details.py` to regenerate the match archive. Import is atomic, rejects contradictory snapshots and does not use a same-day publication because the timestamp is unknown. Rankings older than 14 days are not attached. This is a conservative project policy, not a BWF rule.

Run `python scripts/check-badminton-ranking.py` and `node scripts/check-monitor-charts.cjs`. No live BWF data is bundled. Automated weekly fetching, verified identity mapping, complete ranking coverage, ranking-center browsing and ranking-point trend graphs remain separate tasks.
