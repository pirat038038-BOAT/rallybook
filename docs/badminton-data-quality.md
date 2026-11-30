# Badminton tournament and data quality dashboard

The existing sports detail build produces `dist/sports-detail/badminton/data-quality.json.gz`. No additional provider requests are made. The daily subset uses canonical match IDs resolved from the daily fixture archive, excluding supplemental-only fixtures that have not been incorporated into the archive.

Odds coverage = eligible scheduled/live/completed non-conflicting fixtures with two finite decimal prices >1 and source/check timestamp, divided by eligible fixtures. This is a two-way A/B price measure only, not all bookmakers or all markets. The target marker is 80%. Score and rank coverage use confirmed completed matches as denominator; the game check covers regular 21-point best-of-three matches only. Zero denominators display no sample, not 0%. Global match coverage cannot be inferred from the archive.

The calendar groups reported upcoming fixtures by competition label and country, with observed dates and status counts. These are not authoritative tournament edition dates or confirmed bookings. Cancelled and postponed fixtures are separate statuses. No invented event dates. The page shows 7/30/90/all observed future days and links to the daily fixture board.

Tests: `python scripts/check-badminton-data-quality.py` and `node scripts/check-badminton-data-quality.cjs`. Rebuild through `python scripts/build-sports-details.py` or the existing hourly data workflow. No new scheduler or live BWF feed is added.

## Freshness monitoring
Separate from historical A/B availability, active scheduled/live canonical fixtures from today onward are classified as fresh (selected current match-winner quote from the same named bookmaker checked at most 3600 seconds ago), stale, missing, or unverified. Opening/closing observations, future or invalid timestamps and last-price-change observations do not qualify. This measures the selected archive quote, not every available quote; provider grouping identifies the fixture source, not the bookmaker. The dashboard exposes searchable gaps and match detail links. No additional API requests are made.

## Multi-quote coverage (v2)
The freshness report considers the selected archive quote plus independently complete match-winner observations on raw daily rows that resolve to the same canonical ID, date and start timestamp. It never combines individual sides across quotes. Conflicting or unmatched rows are excluded; a stale selected quote does not mask another fresh eligible offer. The selected display price is not changed. The dashboard offers today-only and today-forward scopes, measured at report generation. This is not a claim of market-wide coverage and makes no additional API requests.

## Verification and export
All offers must have explicit identityVerified=true. Selected offers also require exact ordered equality to the displayed A/B pair (including raw selected alias observations). Existing A/B without evidence is unverified, not missing. CSV exports the entire filtered scope, protects spreadsheet formula-like strings, and uses UTF-8 BOM for Thai Excel compatibility. A stale report or report from a different Bangkok date is clearly warned; its figures remain as-of generation, not live. No extra provider calls.

## Daily ingestion recovery
Scores24 dated fixture boards now retain complete, non-conflicting named-bookmaker W1/W2 pairs from the verified ordered fixture. Already-requested dated odds boards may recover missing daily fixtures within the loaded Bangkok date window; exact source identity is required for existing fixtures and unbound aliases are not duplicated. Daily index counts and recovery outcome counters are refreshed. Existing provider quotas and backoff remain unchanged. No promise that an odds board contains every fixture or current price.

Badminton daily board follow-up: partial odds pages retain valid rows even when another record is malformed; rejected records are counted. The selected price prefers a verified same-bookmaker observation (current phase on active fixtures, closing phase on completed fixtures). Legacy observations remain stored; no new odds source or request volume is introduced.

The dated federation event watchlist is curated, not an automatic federation feed. Daily board displays event window and observed alias-matched fixture counts, without generating fixtures or odds. Sources checked 2026-11-30: PBSI (Guwahati Masters) and Badminton Asia (FELET Vietnam International Series). A zero observed count is a gap for order-of-play verification, not proof of a match on that date.

## Authorized official order-of-play import
The existing daily refresh reads optional `data/badminton-order-of-play.json`. This is a local export supplied by an authorized data holder, not a live BWF API. Root: `{"schema":1,"authorized":true,"matches":[]}`. Each match must supply source tournament URL (BWF or TournamentSoftware approved host), checkedAt and start ISO timestamps with offsets, stable eventId/matchId, category MS/WS/MD/WD/XD, a/b objects with playerIds and names arrays of length 1 or 2, competition, country, explicit scheduled/postponed/cancelled status, optional round. It rejects placeholders, overlapping participant IDs, malformed dates and conflicting latest observations. Rescheduling across existing archive days is flagged for reconciliation rather than duplicated. No example matches are committed as production data. No odds/results are generated, no additional provider requests, and an absent input is reported as not configured. Only use data you have permission to republish.
