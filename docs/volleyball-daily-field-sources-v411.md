# Volleyball Daily Matches field-to-source contract

Baseline branch is main at `2224e92`. The public reader is
`sports.html?sport=volleyball`. The 2026-12-12 Bangkok board and its public
form asset were byte-identical to the repository. The Daily table currently
shows 21 columns.

| Current Daily column | Field data and permitted recovery source |
| --- | --- |
| Date / Bangkok time | Fixture date and original timezone-aware kickoff. An explicit schedule change may move the fixture only with the same verified native match ID. |
| League / tournament | Original competition and country, with round, season and venue as supporting details when independently available. Preserve the original source competition label. |
| Type | Gender and discipline from exact feed, reviewed league, or corroborated prior native team IDs in the same competition. |
| Team A and Team B | Ordered source team identifiers plus the provider's display name. Placeholder IDs require a new native event observation. |
| Status / result | Verified lifecycle state and final winner, or pending review when source observations conflict. |
| Score | Final total and applicable set scores from the same verified result sequence. Do not substitute a later or conflicting total. |
| Current Rank A/B | Exact current league and season table, selected from observations available by kickoff for completed fixtures. |
| Previous league/tournament Rank A/B | Verified previous-season table, already bound by form identity, different from the current league rank. No world rank fallback. |
| Wins and Losses A/B | Published standings with valid counts and scope. Retained completed form is a separate fallback with its own sample. |
| Draw A/B | Not applicable to completed regulation volleyball. |
| Price A/B | Authorized matching market pair, with bookmaker, quote time and credit supplied by the existing source pipeline. Historical retained prices have separate freshness. |
| AI Analysis | Existing placeholder, outside the available fixture facts. |
| Details / source | Source credit, individual observed timestamps, secondary evidence, fixture details and verified form links. |

## Full collection and audit scope

The names below cover all 56 requested data fields without requiring a
corresponding visible Daily column.

| Fields | Evidence and identity requirement |
| --- | --- |
| 1 match ID, 2 date, 3 start time | Provider's native match ID and zoned kickoff, agreeing with the Bangkok board date. |
| 4 country, 5 league, 6 competition | Provider competition metadata or a separately reviewed exact official fixture. A mapping must preserve country and league scope. |
| 7 season | Explicit native event season or approved exact league table context. Coverage stays missing for an unscoped annual label. |
| 8 round, 12 venue | Explicit native event fields or reviewed exact fixture. A generic tournament note cannot establish a round. |
| 9 gender, 10 discipline | Exact native feed, reviewed league rules, or same-provider team identity corroborated in the same scoped competition. |
| 11 match status, 50 completion | Original fixture lifecycle, with completed regulation results attached only when consistent. |
| 13/25 team IDs, 14/26 team names | Exact ordered native participants. Similar spelling alone never establishes a binding. |
| 15/27 current ranks, 17/29 points, 18/30 played, 19/31 wins, 20/32 losses, 21/33 sets won, 22/34 sets lost | Existing authorized standings adapters and their frozen league snapshots. Require same source scope, competition, season, stage, group, gender, discipline and native identities, with an observation no later than kickoff for completed matches. |
| 16/28 previous ranks | Existing reviewed prior-season snapshots with matching identities and explicit prior season. |
| 23/35 recent form, 24/36 win percentage | Eligible completed archive results known before the cutoff; latest 5/10/15/20/25 samples include the observed denominator. Standing percentage uses verified played and wins where available. |
| 37/38 prices, 39 bookmaker, 40 quote time, 41 price source | Existing approved price sources in the five-sport pipeline. Pair and timestamp are verified together. |
| 42 final score, 43–47 set scores, 48 winner, 49 loser | Official or retained native result for the same ordered teams. Explicit regulation format determines applicable sets; a 3–0 match has no fourth or fifth set. |
| 51 primary source, 52 secondary source, 53 last updated | Per-source links and original observation times from the board and field-level evidence. |
| 54 data completeness, 55 verification, 56 conflict status | Derived from stored evidence, with missing, retained, stale, conflict, not applicable, source unavailable and review-required classifications. |

## Replay and publication

Run `python3 scripts/recover-volleyball-daily-v411.py` to inspect the current
five-day batch without writes. Add `--apply --out /path/to/isolated-replay` to
stage copies. The existing refresh calls `--apply` after standings and odds
have run and before detail-index rebuilding. Its provider requests, quota
reservations, and schedule are unchanged. The snapshot cache is keyed by
native NCAA feed, season, scope, team ID, and original observation time.
Completed fixtures use only tables observed before kickoff. The prior-season
link preserves the provider's explicit season ID even if the end timestamp
crosses into January.

Run `python3 scripts/report-volleyball-daily-v411.py --before BEFORE.json.gz
--after AFTER.json.gz --form FORM.json.gz --now TIMESTAMP_WITH_OFFSET --out DIR`
to compare two snapshots. The report includes one CSV with Daily columns and
additional recovery fields, one CSV grouped by country, league, gender,
discipline, date, and provider, and a JSON copy. Archived prices and recent
valid prices have separate rows. Percentages describe the observed Rallybook
board and use applicable records as the denominator.
