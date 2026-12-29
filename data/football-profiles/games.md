# Football match evidence

`games.json.gz` contains an array `games` keyed by the numeric string ESPN soccer event ID. A player ID belongs to the ESPN soccer player namespace. A team ID belongs to the ESPN soccer team namespace. The team of an appearance is taken from the match lineup only. An athlete can therefore have valid appearances with several teams.

Sources

* ESPN soccer schedules and final summaries from `https://site.api.espn.com/apis/site/v2/sports/soccer/{feed}/teams/{teamId}/schedule?season={year}` and `https://site.api.espn.com/apis/site/v2/sports/soccer/{feed}/summary?event={eventId}`. The `source` of each game opens its match page. For regular updates, the local ESPN fixtures archive provides the candidate match list.
* [Football-Data English Premier League 2026/27](https://www.football-data.co.uk/mmz4281/2627/E0.csv) and corresponding 2019/20 through 2021/22 archives supply missing referee names where the home and away team IDs, exact UK kickoff converted to UTC, league, season and final scores uniquely agree. This is recorded separately as `refereeSource`. Abbreviated names are preserved.

Only full-time games with two verified lineups, eleven starters per side and distinct player IDs are retained. Appearances and substitutions must agree with the reported statistics when available. Goal totals, including opponents' own goals, are checked against the final result. Only individually credited events with recorded times contribute to the minute-by-minute history. Stoppage time stays visible as e.g. `90+3`. Missing or contradictory times are never inferred from a nominal 90-minute match.

The initial snapshot covers samples from the English Premier League, English Women's Super League, LaLiga, Serie A, Bundesliga, Ligue 1 and MLS. The English Premier League backfill reconciles prior seasons with both teams’ ESPN schedules, original kickoffs, team IDs, final scores and ESPN game IDs. Matches already stored, including earlier Liverpool fixtures, were retained without duplication. The continental extension includes the AFC Champions League / Elite, AFC Cup / Champions League Two, UEFA Champions League and UEFA Europa League. Season labels follow the source calendar. Asian club competitions up to 2022 use single years and 2023/24 onward uses split seasons.

Thai clubs are included through confirmed continental match sheets. Thai domestic schedules alone do not establish starters, appearances or substitutes and are excluded where lineups were unavailable. The automatic feed also rotates clubs with continental appearances in the previous year. Knockout fixtures concluded via extra time or a shootout remain excluded from this supplement.

For each player, count appearances within a single competition, season and club. A named substitute contributes only if the match sheet records entry. For a reproducible check, ESPN player 323110 (Milos Kerkez) has 17 appearances for Liverpool in the first 17 league fixtures of 2026/27, 34 in 2025/26 and 38 and 28 for AFC Bournemouth in 2024/25 and 2023/24 respectively. The 2023/24 records include three unused substitutions and seven matches without a team-sheet listing. Neither counts toward his 28 appearances. Champions League records are kept separate.

Coverage is incomplete. An absent player or an absent fixture does not establish that the player sat out a match.

Run `python3 scripts/football-career-games.py --refresh` for a bounded incremental update, or use `--bootstrap 2025 --limit 100` to check archived team schedules by season start year. Previously matched games are retained. Run `python3 tests/football-career-games.py` to validate identities, substitutions, scorer attribution, cross-source checks and the stored archive offline.
