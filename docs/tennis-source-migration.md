# Tennis source migration

## Verified break

On 2026-12-17 both the TennisExplorer homepage and its dated
`/matches/?type=all&year=2026&month=12&day=17` URL returned an HTTP 301
to the same [Flashscore tennis homepage](https://www.flashscore.com/tennis/),
without preserving the requested date. The existing collector stopped rather
than treating a different site's response as a verified empty or fresh day.
Flashscore's [terms, sections 10–11](https://www.livesport.eu/terms-of-use/en)
require express consent for extraction/reuse as described there. No
Flashscore collector or undocumented endpoint is introduced.

## Field recovery order

| Data | Use now | Limits and next check |
| --- | --- | --- |
| Today/tomorrow fixtures and reported statuses | LiveTennisAPI documented Free `/fixtures` sidecars, by Bangkok start date | Shared first page and one optional quota-checked continuation (limit 200 per page); stable provider match ID and both names required. Counts are not worldwide coverage. A missing date or row is not proof of no match. |
| Live scores and match details | Keep verified archive values; evaluate documented Free live routes separately | Do not infer scores or winners from a terminal status. Match IDs must agree before combining endpoint replies. |
| Player profiles | Preserve current records and provenance; evaluate Free provider profiles and official tour profile pages | Link by stable IDs or reviewed identity, not names alone. Field availability and permission to automate have to be verified per source. |
| Tournament metadata/draws | Preserve current tournament IDs; evaluate Free catalogue and official tour event pages | Provider-specific IDs do not automatically replace existing IDs. Surface and rounds may be missing. |
| Rankings, high ranks and ranks at match time | Retain verified point-in-time archives; use [ATP](https://www.atptour.com/en/rankings/singles/) and [WTA](https://www.wtatennis.com/rankings/singles) as references | A current table is not historical ranking evidence. LiveTennisAPI rankings are not a Free replacement. Check official access terms and missing ATP/WTA/ITF categories separately. |
| Historical results, H2H and prices | Preserve the existing archive and existing separately sourced prices | [Provider documentation](https://docs.livetennisapi.com/reference.html) limits Free history sampling, and market odds are tier gated. Do not backfill missing results or prices with guessed values or scrape another site. |

On the first verified Workers run, the API returned 200 rows with more pages
available. The raw Bangkok-date breakdown was 168 rows for 17 December and 32
for 18 December; the next-day published count is subject to validation and
does not imply complete next-day coverage. New observations may request one continuation after checking quota again.
The first page survives a refused or malformed continuation, and repeated fixture
and match IDs across pages are not counted twice. At 24 collections/day this uses
at most 48 data calls, or up to 72 at 36 collections, below the local ceiling of 96.
The result is an observation of the API, not proof that all matches are covered. Free `/usage` is quota-exempt and runs before the one page
request. See [the API limits](https://docs.livetennisapi.com/errors-and-rate-limits.html)
and [license](https://livetennisapi.com/terms) before adding more endpoints,
fields, storage or publishing modes.

The Daily supplement displays the provider's explicit qualifying label or a
known main-draw code when it explicitly states non-qualifying. Unknown draw
types remain unknown. This metadata comes from the fixture response, at no
additional quota cost, and does not identify a canonical player or tournament.
