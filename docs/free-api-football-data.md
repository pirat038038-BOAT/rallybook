# Football-Data.org free standings recovery

Uses the existing repository secret `FOOTBALLDATA` only after the maintainer confirms that it is a valid Football-Data.org token for this site's registered domain and the active subscription permits use. Do not copy tokens into source, logs, or chat.

Set repository Actions variable `FOOTBALLDATA_PUBLICATION_APPROVED=yes` only after confirming these conditions. The default is disabled. To disable, remove the variable or change it to no; the next successful publication clears the separate cache. The browser refuses data older than 24 hours. On subscription cancellation remove the cached dataset from public hosting promptly; do not rely on expiry alone.

Official references:
- https://www.football-data.org/coverage
- https://www.football-data.org/client/register
- https://docs.football-data.org/general/v4/policies.html
- https://docs.football-data.org/general/v4/competition.html

The free plan lists 12 competitions and 10 requests/minute, with basic fixtures, results and tables. This adapter covers nine explicitly scoped domestic league tables and does not request paid odds, cups, historic seasons, logos or player images. The one-standings-request-per-hour maximum and four-hour per-table interval are conservative local limits, not claims about the provider's quota. Authentication/access/rate-limit responses pause requests. No automatic upgrade or payment.

The cache is separate from canonical fixture and history datasets. Only an unambiguous matching pair within a verified ESPN competition/season, current season date window, exact official aliases and complete TOTAL table may supply missing rank/points/W-D-L on the daily board. Existing verified data remains primary; partial fallback records are visibly attributed separately. This first implementation does not change historical ranks or canonical CSV exports. The UI prints the required provider attribution.

After merge and activation, check data/football-data-recovery-health.json and dist/football-data-standings.json, then inspect actual missing-column counts on the published board. A successful table fetch does not by itself establish that any missing cell was filled. Verify live readback separately.

## Independent free fixture feed

One extra request per hour to /v4/matches, covering yesterday through two days ahead in Bangkok local dates, even if there are no missing standings targets. This creates a separate attributed schedule/result panel on the daily football page; it does not duplicate the primary match totals, merge identities by guesswork, or treat delayed free scores as live. Only final scores explicitly returned by the provider are displayed. The maximum is two Football-Data.org requests per hourly invocation, with no paid endpoint requests. Both collectors respect authorization/rate-limit cooldowns. The health file now records every standings selection decision and the match-feed attempt outcome, including an empty queue. If the primary daily index or snapshot is unavailable, the independent feed opens automatically when valid for the selected date. It remains a separate source panel, never a replacement for canonical totals or an estimate of global coverage.

## Diagnostics for remaining missing standings

The hourly health report distinguishes complete eligible fixtures, ineligible fixtures, ineligible fixtures with missing fields and the missing field count. Excluded gap counts are grouped by source conflict, supplemental match, gender outside scope, unsupported league context, or unverified/ambiguous league context. A zero eligible target count does not mean all football fixtures have complete standings. Counts refer to active fixtures across today through two days ahead; fields are rank, points and W/D/L for both teams. No new external requests are added by this diagnostic.

`latestCheck.bySourceLeague` groups observed active rows by primary provider, country, competition and gender; unknown labels stay separate. Each group reports fixture count, fixtures with missing fields, missing field count, eligible fixtures and eligible missing fields, plus field coverage on a denominator of ten cells per fixture (rank, points and W/D/L for both teams). It is not a global league inventory, a match coverage or odds coverage percentage, or a claim that every missing field can be recovered. No new provider calls.

The daily football board also computes a separate, selected-date league monitor from loaded active fixtures. It distinguishes valid primary cells, verified Football-Data.org fallback cells, and missing cells; primary cells always win. The meter uses ten standings fields per fixture and excludes completed fixtures and historical form proxies. This browser report includes supplemental rows if loaded and is distinct from the three-day backend diagnostic.
