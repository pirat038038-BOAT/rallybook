# Volleyball daily recovery — operations

The hourly workflow checks the existing providers first. The optional VolleyballAPI fallback requires the GitHub Actions secret VOLLEYBALLAPI_FREE_KEY and the repository variable VOLLEYBALLAPI_PUBLICATION_APPROVED=true (or yes), only after publication rights are verified. Do not place the key in source code.

Official references:
- https://volleyballapi.com/documentation/matches
- https://volleyballapi.com/documentation/competition-standings
- https://volleyballapi.com/documentation/plans

The free plan documents today/yesterday reads, 50 calls per day, numbered pages of up to 50 matches and a 10/minute rate limit. It does not include the dedicated live-score endpoint. The recovery currently uses indoor matches and computed league/pool standings, not prices, beach matches, or player data. Computed standings may differ from official standings when special rules apply.

The fallback uses one match page per attempt and at most one additional standings request if quota permits. The next page is saved per selected date; on the last page the cursor returns to page one. It rotates today/yesterday when past results are incomplete. The attempt guard is 55 minutes; HTTP 429 Retry-After is persisted (minimum fallback one hour if missing or invalid). The provider's quota headers are authoritative. On a failed publication the local recovery state may not persist to the next runner. Never bypass a provider restriction.

Read data/volleyball-api-recovery-state.json after a configured execution for lastAttempt, queryDate, page, next pages, status, remaining, recoveredResults, recoveredSides and retryAfter. These are metadata, not credentials. A successful query with zero recovered values is not a guarantee that all matches are covered. The daily column audit distinguishes recorded odds from fresh coherent pairs and marks non-applicable fields separately. Candidate source names do not indicate a successful query.

Production verification: CI for the actual PR head must pass, then verify the main hourly run and live website readback. No API activation or paid plan is performed by this change.

## Permission boundary and price diagnostics (2026-12-01)

The VolleyballAPI terms (https://volleyballapi.com/terms, section 4) distinguish displaying results to site users from redistributing data as a feed, in bulk, or rebuilding the provider database. Rallybook publishes machine-readable snapshots and offers exports. Keep the VolleyballAPI fallback disabled unless the provider explicitly permits the intended storage, public snapshot distribution and export use; ordinary website-display permission is not enough. Do not use extra accounts, keys or website scraping to bypass quota. The matches/standings endpoints are not an odds feed.

MoviOdds review evidence is stored in data/moviodds-verified-links.json. Each reviewed fixture is bound only to its exact signatures; a disputed fixture, changed identity, duplicated canonical ID or invalid review is quarantined. A source-side current pair report is not proof of archive acceptance or live website publication. Inspect data/moviodds-mapping/volleyball.json (per-match quoteAudit) and dist/odds-history/free-quota-plan.json (volleyballMatchedQuoteAudit) after the next authorized collection. Distinguish missing source quotes, invalid quote containers, rejected markets, unsupported winner markets, and incomplete/unconfirmed pairs before attempting additional recovery. No extra provider requests are required for this report.

### Automatic connection preflight

The existing hourly runner now checks the configured key using the quota-exempt `GET /v1/usage` endpoint (https://volleyballapi.com/documentation/usage). Inspect the private Actions step summary for `free_key_verified`, `missing_secret`, `unauthorized`, or another sanitized status. Only a verified free plan, explicit publication permission, and more than five remaining calls permit the existing data recovery adapter to proceed. The preflight does not publish account data or change permissions. A persisted provider cooldown also defers this check. No new scheduled workflow or data request budget is introduced.
