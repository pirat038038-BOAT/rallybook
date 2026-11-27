# Free odds supplement (football, basketball, volleyball, badminton, tennis)

TennisExplorer remains the primary tennis source. MoviOdds is a supplemental source only, appended to the odds history after exact match binding. Keep the existing hourly workflow and existing sources.

## Budget

MoviOdds publishes a single-sport board endpoint. Use at most one request per sport per UTC hour (120/day, 3,720 in a 31-day month). Budget conservatively against the documented 5,000/month free allowance even if a transitional plan is currently more generous. Internal ceilings: 120/day and 4,000/month, including reservations for failed calls. Never call a paid endpoint or retry in a loop. The board collector runs server-side only. Other uses of the same provider account consume its allowance too; dedicate the free account allowance to this workload and verify the actual subscription and terms. A 429 pauses the supplement through the end of that UTC month.

API-Sports future supplement: direct free dashboard account, 100/day per API; aim at most 90/day (2,790 in 31 days) leaving 10/day unused. Football: 2 fixture-list calls plus up to 88 odds pages/day (rotate pages, 10 results/page). A 46-page board cannot be fully retrieved twice with only 88 pages; prioritize broad daily coverage rather than promising hourly complete scans. Basketball: group by league/season, use at most one odds refresh per league daily; source odds update daily. Volleyball: confirm the documented endpoint and its plan-specific availability before implementing. API-Sports is design only here, not a connected importer. No API-Sports for badminton.

## Activation (not required for existing sources)

1. Check the actual MoviOdds free account plan, data provenance, and permissions for local retention, public display, and CSV/Excel redistribution. Do not enable if the required rights are unavailable.
2. Obtain one free API key from the provider. In the private GitHub repository go to Settings > Secrets and variables > Actions. Add secret `MOVIODDS_FREE_KEY`. Do not paste the key in chat, URLs, logs or front-end files.
3. Only after confirming the free allowance and publication rights, set repository Actions variable `MOVIODDS_FREE_AND_PUBLICATION_APPROVED` to `yes`. Both must be present. Removing approval disables the new adapter. The existing providers keep working.
4. The serialized main workflow reserves the call count in the private Git history before making calls. A push conflict fails closed. Per-run tickets prevent duplicate calls from scheduled or manual reruns. Tennis uses one additional request per hour, within the same shared free account cap. TennisExplorer data and daily fixture files are not overwritten.
5. Inspect `/api/data/odds-history/free-quota-plan.json` after a verified publication. The report includes all five sports and measures any-price presence and complete same-bookmaker/same-scope/same-line/same-observation selection sets separately; Correct Score presence is not proof of complete score inventory. The 80% target is a KPI, not a guarantee. Unmatched or ambiguous fixtures, suspended quotes and unmapped market scopes are not guessed. Data published from this supplement is limited to recognized existing markets. No prices are fabricated; all odds have timestamps and source attribution.

Official references: https://moviodds.com/doc ; https://moviodds.com/pricing/ ; https://moviodds.com/terms/ ; https://api-sports.io/terms ; https://www.api-football.com/documentation-v3 ; https://api-sports.io/documentation/basketball/basketball-v1.yaml .
