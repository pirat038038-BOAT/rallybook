# Badminton tournament and data quality dashboard

The existing sports detail build produces `dist/sports-detail/badminton/data-quality.json.gz`. No additional provider requests are made. The daily subset uses canonical match IDs resolved from the daily fixture archive, excluding supplemental-only fixtures that have not been incorporated into the archive.

Odds coverage = eligible scheduled/live/completed non-conflicting fixtures with two finite decimal prices >1 and source/check timestamp, divided by eligible fixtures. This is a two-way A/B price measure only, not all bookmakers or all markets. The target marker is 80%. Score and rank coverage use confirmed completed matches as denominator; the game check covers regular 21-point best-of-three matches only. Zero denominators display no sample, not 0%. Global match coverage cannot be inferred from the archive.

The calendar groups reported upcoming fixtures by competition label and country, with observed dates and status counts. These are not authoritative tournament edition dates or confirmed bookings. Cancelled and postponed fixtures are separate statuses. No invented event dates. The page shows 7/30/90/all observed future days and links to the daily fixture board.

Tests: `python scripts/check-badminton-data-quality.py` and `node scripts/check-badminton-data-quality.cjs`. Rebuild through `python scripts/build-sports-details.py` or the existing hourly data workflow. No new scheduler or live BWF feed is added.

## Freshness monitoring
Separate from historical A/B availability, active scheduled/live canonical fixtures from today onward are classified as fresh (selected current match-winner quote from the same named bookmaker checked at most 3600 seconds ago), stale, missing, or unverified. Opening/closing observations, future or invalid timestamps and last-price-change observations do not qualify. This measures the selected archive quote, not every available quote; provider grouping identifies the fixture source, not the bookmaker. The dashboard exposes searchable gaps and match detail links. No additional API requests are made.

Freshness additionally requires explicit identity verification and exact equality of both displayed prices with the ordered quote sides. Existing prices without valid metadata are unverified, not missing. The CSV export includes all rows matching the reason/search filters (not the 100-row display cap) and escapes spreadsheet formula-like strings.
