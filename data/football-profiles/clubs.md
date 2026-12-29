# Football club directory

Both files are gzip-compressed JSON objects keyed by the numeric ESPN *football team* ID as a string. A same-name men's and women's team, reserve side or national side has its own ID. All coordinates are WGS84 decimal degrees and belong exclusively to the stadium.

- `clubs-source.json.gz` holds the reviewed club and ground records. Each record contains a name, date of review and one or more HTTPS references. Optional fields include the registered full name, founding year, season of the ground record, official site and the club's published contact or postal address. The official site is a reference link and availability can change.
- `clubs.json.gz` is the public export. The builder can supplement missing ground records from repeated ESPN home fixtures. In this case `stadium.observed` is true, `matches` counts distinct event IDs, and `lastMatch` is the most recent date used. These venues are observations and may be temporary. No office address or geographic point is inferred from a fixture.

## Source review

Existing Rallybook football club profiles were linked through the ESPN team identifiers in the club badge register. Only the ESPN identifier namespace was used. Prior league seasons, including the [Premier League](https://en.wikipedia.org/wiki/2026%E2%80%9327_Premier_League) and [Thai League 1](https://en.wikipedia.org/wiki/2025%E2%80%9326_Thai_League_1), have dated capacities and ground names. The ground link identifies the stadium page for the location. Coordinates come from the linked stadium page or its Wikidata item. Factual fields were extracted from individual Wikipedia articles and infoboxes by [Wikipedia contributors](https://en.wikipedia.org/wiki/Wikipedia:Copyrights), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Coordinates were converted to decimal degrees where needed. Capacities vary with season, competition and configuration.

Additional grounds and websites use [Wikidata structured data](https://www.wikidata.org/wiki/Wikidata:Licensing) (CC0). Team identity was checked within the specific domestic competition and gender against ESPN records before assigning the ID. Claims used include home venue P115, coordinates P625, website P856, capacity P1083, location P131 and postal address P6375. Obsolete or disputed grounds found during review were excluded or updated separately. Records from Wikidata reflect the linked reference and do not certify the current capacity.

Club contact addresses were collected separately from published club contact pages, the [11v11 club directory](https://www.11v11.com/teams/liverpool/) and individual Wikidata address claims. A public postal address may differ from the administrative office. The record-level source documents the club contact, or the club reference where no address is available. Website, coordinate and capacity references may also have their own source fields.

## Rebuilding

Run `python3 scripts/football-career-clubs.py` followed by `python3 tests/football-career-clubs.py`. The default build works offline. To replace the reviewed source, supply a gzip JSON object with the same schema using `--source` and inspect a candidate export via `--output` first. Resolve IDs, competition and gender before accepting a new record. Do not copy stadium addresses into the club contact field.

The supplemental pass requires completed non-neutral domestic league games with matching event and team IDs, verified home designation, an ESPN match link, two distinct dates and no competing venue for that team. These observations cannot replace a reviewed record. An invalid URL, incomplete coordinate pair or invalid capacity cancels the import before the export is replaced.

## Contact and registration addresses

The ordinary `address` is a published club contact address. When `addressKind` is `registered`, it is the registered address of the named company in `legalName`. The source URL belongs to the company or club record. It is not evidence of a visitor entrance, a ticket office or a training venue.

The December 2026 review added 11 club-published contact addresses from MLS teams and the [Muangthong United contact page](https://mtutd.com/contact/). Five Thai addresses use the public company listings from DataForThai. Bangkok and Buriram records identify the club site and latest football activity. The BG Sports listing identifies the BG Pathum United brand. Port and Ratchaburi use their active club company names and reported sports club activity. The Buriram football-facility business and older inactive Port entity were excluded. Record-level links identify each listing.
