# Missing-column recovery (football daily board)

The hourly GitHub workflow already attempts known fixture, table and odds sources.
PR #122 adds missing-field prioritization and historical ESPN table recovery.
OpenLigaDB is a separate optional dataset for German leagues, not a new odds source.

## OpenLigaDB activation

In repository Settings > Secrets and variables > Actions > Variables, set:
- OPENLIGADB_ODBL_APPROVED = yes, after confirming the ODbL publication obligations.
- OPENLIGADB_CONTACT = a maintainer-controlled contact URL or email for the API User-Agent.

Terms: https://www.openligadb.de/en/terms-of-use
License: https://www.openligadb.de/en/license
API: https://api.openligadb.de/index.html

The collector uses the league table endpoint for selected missing fields only, with at most one request per run and eight-hour per-league minimum interval. The provider's change-date endpoint applies to individual matchdays, not a complete table; do not assume unchanged matchday means unchanged season table. No client-side provider calls. The separate cache is labeled ODbL; no logo reuse or rank inference. Review attribution and availability of the freely accessible separate database before activation.

## Other candidate sources (not activated)

- Football-data.org: https://www.football-data.org/pricing and https://docs.football-data.org/general/v4/policies.html — fixtures, standings, results in supported competitions. Free registered access needs an API token, attribution and plan/terms review. Do not assume odds availability.
- API-Football: existing optional collector; retain its authorization and quota gates.

## Verify production recovery

After successful merge and hourly run, verify source attempts in data/openligadb-recovery-health.json, published dist/openligadb-standings.json, and actual daily-board missing-column counts. An approved request, successful parser test, or fresh cache does not prove that any missing cell was filled. Never substitute zero for missing data, use a future final table for a historical match, or call an unavailable price a fresh price.

Endpoint schema independently checked against the public OpenLigaDB Bundesliga 2025 table: teamInfoId/teamId, teamName, shortName, points, matches, won, draw, lost. This verifies schema availability only, not current-season recovery or publication.
