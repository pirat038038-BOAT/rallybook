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

## Hourly delivery fallback

The collector's native schedule is minute 11, 31 and 51 UTC. A first-attempt
completion of the same repository's scheduled five-sport refresh, public
freshness monitor or Tennis Daily coverage watchdog can also wake it if its
own cron did not arrive. Failures can act as a wake; no files, artifacts or
other output from the upstream run are consumed. Pushes, PRs, manual runs,
reruns, forks and other chains cannot activate this fallback. Both scheduled
paths share production concurrency, the 38-minute observation reuse gate and
the existing free usage check before each of at most two data requests.
Readback and browser verification still run on the actual Workers output.
If GitHub delays all qualifying schedules, this is not a separate scheduler and
cannot guarantee a 60-minute interval.

## Daily schedule and future source checks

Daily ingestion uses the same free fixture response for today, tomorrow and
timed schedules through day 90 in Bangkok. A missing day is unknown. The
published count excludes price-only offers and includes separately flagged
team ties. A tie cannot supply individual rankings. Longer-range schedules
can move, so verify start times again closer to play.

A prospective feed can be evaluated offline after its sample is authorized
for local use. Run `python scripts/tennis-source-preview.py /path/to/sample.json`
outside the public directory. Use one source per file. The JSON object must
have `schema` equal to `tennis-preview-v1` and an array called `fixtures`.

| Field | Constraint |
| --- | --- |
| sourceId | Unique source event ID as a string |
| observedAt, start | ISO timestamps with offset |
| date | Start date in Bangkok, YYYY-MM-DD |
| title | Exact Rallybook tournament edition title |
| gender | men, women or mixed |
| ids | Verified Rallybook profile slugs in A,B or A1,A2,B1,B2 order |

Use reviewed identity mappings only. Leave unknown members null to record a
rejection. Keep keys, URLs and original provider payloads out of this file.
The command reads the local Daily build and prints aggregate counts only.
Exact overlap measures comparable records. Missing references require review
and cannot be counted as new matches. The preview has no network client,
publication path or switch to enable a provider. Future activation requires
separate cost approval, collection and publication rights, quota policy,
a verified native adapter and a review of identity mappings.
