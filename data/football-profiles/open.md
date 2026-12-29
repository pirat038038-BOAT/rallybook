# Historical club match sheets

Rallybook uses the [CC0 football records published by David Cariboo, version 679](https://www.kaggle.com/datasets/davidcariboo/player-scores/versions/679). The [collection paused in July 2026](https://github.com/dcaribou/transfermarkt-datasets/discussions/383). This historical supplement does not supply live events. Each accepted fixture links to its original Transfermarkt match report.

## Evidence

* The source files are clubs, games, game_lineups and appearances. Their release hashes are pinned in the open and transfer importers. The initial run streamed the two large CSVs and retained the necessary columns for players in the existing transfer archive. A separate entry in a squad list alone never counts as a match.
* Only the player identities already linked by the [transfer importer](transfers.md) are eligible. The national team and club career totals remain separate. Each affiliation is checked against the player's verified season and historical club ID. Birth dates and provider IDs are checked again at staging.
* Each club crosswalk requires a unique reciprocal leader with at least three times the support of any alternative. It needs six distinct ID-confirmed players from the same season or ten using the 2026 roster against the last available 2025 season as additional evidence. Both fixture sides require resolved club IDs. The club mapping is a corroborated cross-reference between two providers, not an official shared ID.
* A fixture requires two different teams, a dated final score and a matching source report ID. The competition season comes from the same rules as the transfer archive, including the English League Cup adjustment. Dates are as printed by the source. No kickoff or Thai date is reconstructed from a calendar date.
* The lineup and appearance must agree on fixture, player, date and the player's actual club in that match. A substitute must have recorded minutes played. Impossible or inconsistent counts are discarded. Neither substitution minutes nor scoring timestamps are derived from total minutes. Goal counts are individually credited and can exclude own goals.
* The snapshot includes only known players. A roster, match sheet or player absent from it does not imply a bench or absence decision. This publication covers only some competitions and seasons.

## Serving policy

At every site build, the registry loads existing reports first, resolves conflicting athlete identities, then calls `apply(registry)`. Later ESPN reports take precedence automatically. Fixtures sharing either team within one day in either direction are blocked to avoid midnight duplicates. Player appearances within the same window are also protected. Only a uniquely matched score-only fixture may receive extra player rows. Competition, season, date, ordered team IDs and both scores must all agree. The original source stays in place. The additional evidence is exposed in `appearanceSource`. A source-only fixture has `sourceDay=true` and a distinct `tm-` ID.

The compact file stores the source, frozen as-of date, athlete and club mappings, and game rows. Each match row contains match ID, source date, competition, season year, home and away club IDs, goals per side, venue, referee, attendance, report slug and participation rows. Each participation stores ESPN player ID, side (0 home, 1 away), starter flag, minutes, goals, assists, yellow cards, red cards and shirt number.

## Reproduction

Run `python3 scripts/football-career-open.py --refresh` to initialize an absent archive. Existing verified snapshots of this frozen release skip network access. To rebuild using a newer local player roster, supply the four source files as CSV or CSV.gz with `--refresh --csv-dir PATH`. Inputs are bounded, streamed and verified before saving the packet. Run `python3 tests/football-career-open.py` for offline verification.
