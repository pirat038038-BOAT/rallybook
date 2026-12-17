# Football Daily: missing-only recovery from retained evidence

The three day-case is based on the committed Bangkok-date boards and archive,
not new provider requests. Do not interpret these counts as worldwide
fixture completeness or new market-price observations.

| Bangkok date | Fixtures | Team sides with new W/D/L form | Added DC / handicap / total quotes | Added gender / round |
| --- | ---: | ---: | ---: | ---: |
| 2026-12-17 | 329 | 264 | 0 / 0 / 0 | 18 / 10 |
| 2026-12-18 | 52 | 2 | 0 / 0 / 0 | 36 / 15 |
| 2026-12-19 | 173 | 0 | 99 / 32 / 99 | 74 / 3 |

`recover-football-daily-columns.py` reads only committed JSON gzip snapshots.
Run without `--write` to preview the count. For W/D/L it matches only exact
native provider, team identifier, name and gender scope against validated
archived completed results. Old kickoffs are strictly before the fixture day.
At most the newest ten distinct results within 120 days are displayed as
prior form, not league-season standings. Existing verified cells are kept.
Round/competition aliases apply only with matching native identity.
Prices use the existing archive bridges, import missing cells only, retain
source times, and do not populate a market if no validated records exist.
The audit separates saved from stage-verified recent A/X/B odds.
