# Football match evidence

`games.json.gz` contains an array `games` keyed by the numeric string ESPN soccer event ID. A player ID belongs to the ESPN soccer player namespace. A team ID belongs to the ESPN soccer team namespace. The team of an appearance is taken from the match lineup only. An athlete can therefore have valid appearances with several teams.

Sources

* ESPN soccer schedules and final summaries from `https://site.api.espn.com/apis/site/v2/sports/soccer/{feed}/teams/{teamId}/schedule?season={year}` and `https://site.api.espn.com/apis/site/v2/sports/soccer/{feed}/summary?event={eventId}`. The `source` of each game opens its match page. For regular updates, the local ESPN fixtures archive provides the candidate match list.
* [Football-Data English Premier League 2026/27](https://www.football-data.co.uk/mmz4281/2627/E0.csv) and corresponding 2019/20 through 2021/22 archives supply missing referee names where the home and away team IDs, exact UK kickoff converted to UTC, league, season and final scores uniquely agree. This is recorded separately as `refereeSource`. Abbreviated names are preserved.

Only full-time games with two verified lineups, eleven starters per side and distinct player IDs are retained. Appearances and substitutions must agree with the reported statistics when available. Goal totals, including opponents' own goals, are checked against the final result. Only individually credited events with recorded times contribute to the minute-by-minute history. Stoppage time stays visible as e.g. `90+3`. Missing or contradictory times are never inferred from a nominal 90-minute match.

The initial snapshot covers samples from the English Premier League, English Women's Super League, LaLiga, Serie A, Bundesliga, Ligue 1 and MLS. The English Premier League backfill reconciles prior seasons with both teams’ ESPN schedules, original kickoffs, team IDs, final scores and ESPN game IDs. Matches already stored, including earlier Liverpool fixtures, were retained without duplication. The continental extension includes the AFC Champions League / Elite, AFC Cup / Champions League Two, UEFA Champions League and UEFA Europa League. Season labels follow the source calendar. Asian club competitions up to 2022 use single years and 2023/24 onward uses split seasons.

The domestic backfill uses the club schedules to find candidate events. It rejects conflicting schedule records and requires a matching final summary for the competition, season, kickoff, team IDs, home and away roles, and score. Previously stored event IDs take priority. A second check excludes another event for the same pair of clubs on the same UTC date. This check applies to the one-time backfill.

| Competition | 2023/24 | 2024/25 | 2025/26 |
| --- | ---: | ---: | ---: |
| English Premier League | 380 | 380 | 380 |
| LaLiga | 380 | 380 | 380 |
| Serie A | 379 | 378 | 380 |
| Bundesliga | 306 | 305 | 306 |
| Ligue 1 | 305 | 306 | 305 |
| Women's Super League | 132 | 132 | 132 |

These are counts of accepted match sheets in the base archive as of 29 December 2026. MLS follows the calendar year, with 511 sheets in 2024 and 533 in 2025. A club's season totals can differ from the number of match sheets available for an individual. Keep both figures visible and count starts and substitute appearances separately. Never fill gaps by assigning a season total to inferred fixtures.

The 2026/27 expansion includes the English Championship, Eredivisie, Primeira Liga, Scottish Premiership, Turkish Süper Lig, Belgian Pro League, both Australian A-Leagues, Japanese J1, Saudi Pro League, Danish Superliga, Greek Super League, 2. Bundesliga, Ligue 2 and Serie B. The Japanese feed grouped fixtures from February–June 2026 under the same label as the regular 2026/27 season. The backfill excluded those 136 transitional match sheets. Its 193 retained J1 sheets cover August through December 2026.

Cross-checks against the 2025/26 club-season records in `rosters.json.gz` include Kylian Mbappé (231388, Real Madrid, 29 starts + 2 substitute appearances, 25 goals), Harry Kane (142200, Bayern Munich, 25 + 6, 36 goals) and Alessia Russo (263683, Arsenal, 21 + 1, 13 goals). A matching appearance count does not guarantee that other statistics agree. For example, the 2025 Inter Miami season record for Lionel Messi (45843) lists 34 appearances and 29 assists. The 34 available match sheets on which he played credit 23 assists.

Thai clubs are included through confirmed continental match sheets. Thai domestic schedules alone do not establish starters, appearances or substitutes and are excluded where lineups were unavailable. The automatic feed also rotates clubs with continental appearances in the previous year. Knockout fixtures concluded via extra time or a shootout remain excluded from this supplement.

For each player, count appearances within a single competition, season and club. A named substitute contributes only if the match sheet records entry. For a reproducible check, ESPN player 323110 (Milos Kerkez) has 17 appearances for Liverpool in the first 17 league fixtures of 2026/27, 34 in 2025/26 and 38 and 28 for AFC Bournemouth in 2024/25 and 2023/24 respectively. The 2023/24 records include three unused substitutions and seven matches without a team-sheet listing. Neither counts toward his 28 appearances. Champions League records are kept separate.

Coverage is incomplete. An absent player or an absent fixture does not establish that the player sat out a match.

The shared collector uses `refresh(read_committed)` and checks the base archive and the `games-extra.json.gz` index before extending numbered `games-part-*.json.gz` files. The index records the SHA-256 digest and match count of each part. Read all indexed parts together with `games.json.gz` for the full history. For a manual update, run `python3 scripts/football-career-games.py --refresh` or use `--bootstrap 2025 --limit 100` to check archived team schedules by season start year. Run `python3 tests/football-career-games.py` to validate identities, substitutions, scorer attribution, cross-source checks and the stored archive offline.

## Incremental history and verification

The 29 December 2026 supplement adds 2,332 validated fixtures to the first seven incremental reports. The additional fixtures comprise MLS (485 in 2022 and 511 in 2023), Segunda División (198), League One (242), League Two (250) for 2026/27, Norway (231) and Colombia (415) for 2026. The importer checked both club schedules, final results, team IDs, two starting elevens and distinct player IDs. The club/date and event-ID checks exclude overlaps with the base archive.

The hourly collector schedules checks for recent fixtures, registered club seasons and older seasons in rotating batches. A batch can skip a source in a cooldown period. A schedule or an unused substitute alone cannot confirm participation. Archived schedules are requested back to 1990 where possible. Source availability limits the actual range. The frozen [historical supplement](open.md) is rechecked against the primary reports during each build.

The published index includes the same aggregate totals as the offline audit. Run
`python3 scripts/audit-football-appearances.py PUBLIC_ROOT --csv clubs.csv --players players.csv`
to reproduce the comparison. The denominator uses explicitly reported season appearance totals. The numerator caps the observed count at the reported total for each player, competition, team and season separately. A transfer, a difference in competition scope or a missing lineup can all cause discrepancies. Extra rows without a comparison total still contribute to the overall confirmed appearance count.

MLS 2022 has an additional discrepancy. In this import, 326 player/club pairs had one more confirmed appearance on game sheets than in the published season totals. Both records are retained for inspection. A season total alone cannot disprove an individually documented appearance.

## Supplemental records and automatic collection

The shared hourly job runs the collectors in `scripts/refresh-primary.py`. Each collector has its own due time. A run that cannot verify new data keeps the previous publication. All projections are rebuilt offline by `scripts/stage-football-career.py`.

* The daily coverage check reads the released index and quality report together. Two additional ESPN team/season schedule checks rotate over registered identities with a positive shortfall. The rest of the historical rotation continues. A listed substitute with contradictory appearance flags stays unconfirmed. A substitution can override a zero summary only with matching incoming and outgoing player IDs, team, flags and event times on both individual logs.
* [American Soccer Analysis](https://app.americansocceranalysis.com/api/v1/mls/) provides MLS fixtures, team xG, player minutes, xG and xA. The daily job checks the active calendar year and rotates through historical years from 2013. Each completed fixture must have matching teams, goals and xG in the two team reports. Player evidence needs a unique registration with normalized name, club and full birth date. Keep time on the pitch as recorded including injury time. Missing lineup roles stay unspecified. Only the joined evidence is shown on the website.
* ESPN observations expire after seven days. Senior national team results may use [FIFA](https://inside.fifa.com/fifa-world-ranking) announcements preceding kickoff by up to 120 days. Store previous rounds from the frozen Player Scores release and reconstructions based on [OpenFootball](https://github.com/openfootball/football.json) or complete local schedules separately. Check two OpenFootball season archives every six hours. Reconstructed positions omit sanctions and competition-specific tie breakers.
* [Football-Data](https://www.football-data.co.uk/) provides 1X2 prices and match statistics. Check the active European season daily and one additional country every six hours. Keep the source of each price together with its market. TVEvents archive and pre-kickoff ESPN prices can supply missing market evidence. A single observation cannot establish a closing price.
* [Arkadiusz Karos, 2018–23](https://www.kaggle.com/datasets/arkadiuszkaros/soccer-data-of-teams-players-and-shots-2018-2023/versions/1) under [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) and [Fahrisyaifullah, European league statistics](https://www.kaggle.com/datasets/fahrisyaifullah/european-football-leagues-match-statistics-dataset) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) supply additional team metrics. The archive projects only matching competition, clubs, dates and scores. xA aggregates player evidence where available. The first release is fixed. The second is checked weekly for compatible updates and attribution terms.
* See [profile sources](bio.md) for the historical absence archive and daily availability bulletins.

The frozen comparison in the quality view follows the 3,135 short rows of the 29 December 2026 audit. Each record in `shortfalls-20261229.json.gz` holds competition, season, club ID, player ID, original target and original confirmed count. The original shortfall sums to 14,715. New rosters affect the general report. They never change the original target. An unmatched baseline row keeps its original gap and carries no new credit. Use the original player export to verify the baseline before changing any audit keys.
