# Football player evidence

The published football profile combines four independent historical datasets with the daily availability observations below. Each source has its own effective date. A missing record never establishes a zero, a medical clearance, or a current contract.

## Historical sources

* [David Cariboo, Player Scores 679](https://www.kaggle.com/datasets/davidcariboo/player-scores/versions/679), CC0, archive dated 6 July 2026. Match the roster's existing ESPN and Transfermarkt crosswalk to the player CSV by ID, name and birth date. Store a contract expiry together with the original club's name. An expiry may have already passed. A valuation is an estimate in EUR on a specific date and is independent of the fees on the transfers tab. Exclude zero, negative, missing, conflicting or future valuations. The graph covers only the dated observations, so the observed peak may differ from a separate career-high field.
* [Football Datasets 2](https://www.kaggle.com/datasets/xfkzujqjvx97n/football-datasets/versions/2), CC0, 15 September 2025. Use the same Transfermarkt ID and a matching date of birth in the second player file. Public sporting absence records include reported injuries, illness and rest periods. Only completed, non-inverted intervals in the source window are shown. Do not add overlapping absence counts. Historical national statistics use a national team ID also listed in the team dictionary below. They may differ from more recent national career totals.
* [Marwan Mahmoud, More Football Data 7](https://www.kaggle.com/datasets/marwanmahmoud42/more-football-data/versions/7), CC0, 11 November 2026. The team name dictionary resolves historical national IDs. The championship rows require a unique winner identified by competition and exact season and at least one actual player appearance for that winning team in the [open game archive](open.md). Counts include only those corroborated appearances. This evidence does not establish a personal medal.
* [Wikidata](https://www.wikidata.org/), CC0, dated at ingestion. Match the Transfermarkt ID (P2446), date of birth (P569) and a unique Wikidata person. Preserve selected football awards found in P166 claims with a link to the original person. Use the year only with an explicit P585 qualifier. These are community-contributed statements with incomplete coverage.

The initial packet includes 196,675 dated estimates for 11,782 players, 11,208 recorded contract expiries, 39,824 historical absence periods for 7,395 players, 2,596 profiles with historical national statistics, 1,101 profiles linked to team titles and 61 profiles with award records. These are overlapping groups.

## Availability observations

[Fantasy Premier League](https://fantasy.premierleague.com/api/bootstrap-static/) reports the status of Premier League players. The collector reads the public snapshot at most once per successful UTC day under the existing hourly job. The status log accepts injuries, suspensions and doubts only with a matching season, team, birth date and unique normalized full name in the ESPN roster. A doubtful flag is separate from a confirmed injury. FPL's news date and the most recent observation are distinct. Past observations remain after a status disappears. No return date is inferred. A failed source or an insufficient match rate leaves the previous archive intact.

On 29 December 2026, the collector matched 524 roster identities and recorded 64 injuries, 26 doubts and 7 suspensions. A player missing from that report has no positive evidence of availability.

## Staging and updates

Run `python3 scripts/football-profile-evidence.py --historical` for a manual refresh of the historical archive. Use `--csv-dir PATH` for verified input CSVs already on disk. The importer pins the CSV versions and hashes and rechecks Wikidata during a manual build. Use `--availability` to run just the availability collector. Production staging uses the committed packets offline. Historical rows are rechecked against the published player ID and birth date before splitting into 16 small shards. The page loads a single shard for the requested player. Run `python3 tests/football-profile-evidence.py` for offline checks.

## Additional football absence evidence

Two different kinds of date are visible in the football profile.

* The interval table contains completed dates and the number of missed games as reported by the source. Missing counts remain unknown. The older evidence takes priority over any overlapping interval added here. Absence intervals may include illness and rest periods. Do not infer a medical diagnosis, return date or the players missing from a specific match from these records.
* The league table contains public bulletin observations. The update date of an English bulletin is the date of the individual news entry's last edit, in UTC. MLS supplies the published round. The observation date records when the item was still visible. A later report can change a player's status. A doubt is distinct from an injury and an OUT listing does not establish which games were missed. These observations can overlap Fantasy Premier League.

### Frozen interval sources

[Transfermarkt Injuries, Irrazional, Kaggle version 1](https://www.kaggle.com/datasets/irrazional/transfermarkt-injuries/versions/1), 16 May 2025, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), supplies dated public sports absences. Rallybook filters records by identity, complete dates and existing intervals, normalizes dates and displays selected Thai translations. An accepted row requires the published Transfermarkt ID and matching player name in a previously verified crosswalk. This source is credited separately on the player page.

[Football Datasets 2](https://www.kaggle.com/datasets/xfkzujqjvx97n/football-datasets/versions/2), 15 September 2025, CC0, supplies additional historical intervals and a crosswalk beyond the older transfer archive. For these additional identities the ESPN registration must uniquely match the normalized multi-part name, exact birth date and citizenship. Reject conflicting registrations. The release rechecks the player ID and birth date and checks the binding again against the transfer record or the exported name.

Run `python3 scripts/football-absences.py --historical` to rebuild from the pinned CSVs. An optional `--csv-dir` reads verified CSV files in gzip format. Changes to a historical publication require reviewing its schema, license, date and digest before updating the pinned version.

### Automatic bulletin updates

The hourly refresh checks each feed until one successful collection for the UTC date. It preserves previously recorded bulletins when a source fails or no player can be identified and coalesces repeated observations of the same bulletin. Run `python3 scripts/football-absences.py --reports` for the same refresh locally. Staging runs offline. Run `python3 tests/football-absences.py` to test identity checks, dates, overlap handling and refresh behavior.

* [Premier League injury news](https://www.premierleague.com/en/latest-player-injuries) publishes a list of 20 club bulletins. The index and each club report must load successfully. Use the player's FPL code where supplied and reject conflicting codes. Require a unique exact full name, same club and matching date of birth across the FPL and ESPN rosters for the season. Accept reversed name order only when corroborated in the roster. A missing injury description stays blank.
* [MLS Player Availability Report](https://www.mlssoccer.com/league-reports/player-availability-report/) supplies a named round and individual OUT and QUESTIONABLE statements. Use unique exact full names and the same club in a verified season roster with a birth date on file. Reject reports without a season signal or a recognizable round.

On 31 December 2026 the initial supplement added 5,616 dated Transfermarkt Injuries rows and 2,276 Football Datasets rows to the earlier staged profiles, along with 82 Premier League and 7 MLS observations. These are historical counts for that staging run. The profiles can change when rosters or evidence change.
