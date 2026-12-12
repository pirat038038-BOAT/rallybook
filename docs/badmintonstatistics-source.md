# BadmintonStatistics supplementary source

Public pages examined December 8, 2026:
- https://badmintonstatistics.net/Rankings : Unified Rankings table (Players, Rk, Category, Points). The site explicitly describes Unified Rankings as experimental and not a replacement for official BWF rankings. The visible page does not establish a publication date.
- https://badmintonstatistics.net/Tournament : tournament names, ranges, places and grades; visible recent events extend to May 3, 2026, not necessarily the latest stored records.
- https://badmintonstatistics.net/Tournament?tournamentid=1A1AB550-BF1E-4CE9-A774-82414E3D4405 : tournament details and match tables with categories, rounds, players, scores, rank markers and duration. No exact match date or kickoff shown in that table. Unofficial ranks and special results (retirement/walkover) must not be misrepresented.
- https://badmintonstatistics.net/FAQ : archive coverage from 1989, selected earlier world championships, acknowledged missing tournaments and errors.

The independent adapter reads authorized saved HTML, not a network endpoint:
`python scripts/badmintonstatistics-preview.py --input PRIVATE_HTML --kind ranking --source https://badmintonstatistics.net/Rankings --authorized-private-use`
or `--kind matches --source "https://badmintonstatistics.net/Tournament?tournamentid=EVENT_ID"`. Optional `--private-output PRIVATE_NEW_JSON` saves candidate rows to a new file outside the checkout. It uses website-native player links rather than guessed identities. It does not translate native IDs to BWF IDs, invent ranking dates, infer match dates, or publish scores, rankings, or odds. A valid 21-point sequence is only a candidate. The parser's exact HTML structure is tested on synthetic representative tables, not a raw live page; direct live integration requires verification of permitted collection and the actual HTML structure. No public API or redistribution authorization has been established. No crawling, automatic refresh, live provider request, or production publication is included. Use the FAQ contact form to request permission for ongoing collection/redistribution.

Prefer this site as supplementary historical/statistical evidence, not the sole source of today's fixtures or official weekly BWF ranking. Do not use the historical tournament date range as the match date.

## Tournament catalog candidate import

The source page `/Tournament` was rechecked: its Recent Tournaments table exposes Tournament, Dates, Place and Grade, including events crossing April–May 2026. It lists 20 visible rows, ending May 3 at the newest date; this is not evidence of an up-to-date December 8 fixture feed. Use `--kind tournaments --source https://badmintonstatistics.net/Tournament` with an authorized saved HTML file. Dates are parsed strictly as D/M/YYYY; native tournament links identify editions, identical duplicate rows are collapsed and conflicting IDs quarantined. Blank grades remain missing. Place is retained as source text, not inferred country or venue; tournament range is never a match date. This mode provides candidates only and does not modify the verified calendar or published data. No live request or permission assertion is added.

## Player or pair report from authorized captures

Import saved Unified Rankings pages with `scripts/badmintonstatistics-ranking-page-archive.py` and saved tournament match pages with `scripts/badmintonstatistics-history.py --kind matches` into separate private SQLite archives. Then build a local HTML report:

```sh
python3 scripts/badmintonstatistics-player-report.py \
  --ranking-db /private/periods.sqlite --matches-db /private/matches.sqlite \
  --category MS --member-id SOURCE_PLAYER_ID \
  --output /private/player-report.html --authorized-private-use
```

Either archive may be omitted if it is unavailable. Supply both source member IDs for doubles. The report uses the source's selected period, compares only periods seven days apart with a matching native identity, and shows the latest retained match page per tournament. Tournament ranges and raw scores are labeled with their source semantics. Conflicting rank observations and ambiguous fixtures remain unfilled. The HTML stays local and links to source player profiles and tournaments.

A public-page check on Dec 12, 2026 observed 25 men's singles rows for the latest visible Unified period, May 5, 2025. BadmintonStatistics' robots.txt disallows automated access to the rankings and native player profile URLs. Recurring acquisition and public display of source records require a suitable feed or export and the maintainer's permission. The local report works with authorized captures and uses no network requests.
