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
