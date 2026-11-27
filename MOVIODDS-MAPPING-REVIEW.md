# MoviOdds isolated match reconciliation

The canonical Rallybook fixture, results, rankings, finance, exports and primary providers are not modified by the reconciliation module. The target is 100% correct linkage of events shared by both data sources, not 100% of a board that may include events absent from Rallybook. Never inflate the match rate by excluding unresolved rows.

Each successful sport board records every eligible source row in `data/moviodds-mapping/<sport>.json` under sourceCatalog, including review-only/unmatched rows. Public free-quota-plan reports mappingPct, matched and unmatched counts. Review suggestions do not authorize imports. Duplicate source IDs and multiple source IDs proposing the same canonical fixture are quarantined.

Explicit review links may be stored in private `data/moviodds-verified-links.json`, with an object keyed by sport and then by source fixture ID. No real links are approved by this change. Each entry must have:
- sport, status = approved, matchId (existing Rallybook canonical fixture ID)
- source: home, away, league, kickoffUtc (exact ISO UTC)
- fixture: a, b, competition, startUtc (exact ISO UTC)
- reversed: boolean describing orientation of source home relative to canonical A
- reviewedBy, reviewedAt and at least two distinct HTTPS evidence URLs independently checked by the reviewer.

A change in either identity snapshot requires a new review. Contradictory contextual data, conflicting automatic links, duplicate links and differences over 24 hours are rejected. An approval is not a claim that the system checked the URLs automatically; human review must confirm identity, tournament, discipline, gender, and date. Do not approve ambiguous names or conflicting tournaments merely to improve a percentage.

The normal hourly quota is unchanged: one board per sport per UTC hour. No extra requests are made by mapping or review planning. Prices enter only the existing supplemental archive after identity and market validation; unmatched source rows remain private and never create duplicate fixtures.
