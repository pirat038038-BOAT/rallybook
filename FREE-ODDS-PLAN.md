# Free odds supplement (football, basketball, volleyball, badminton, tennis)

TennisExplorer remains the primary tennis source. MoviOdds is a supplemental source only, appended to the odds history after exact match binding. Keep the existing hourly workflow and existing sources.

## Budget

MoviOdds publishes a single-sport board endpoint. Use at most one request per sport per UTC hour (120/day, 3,720 in a 31-day month). Budget conservatively against the documented 5,000/month free allowance even if a transitional plan is currently more generous. Internal ceilings: 120/day and 4,000/month, including reservations for failed calls. Never call a paid endpoint or retry in a loop. The board collector runs server-side only. Other uses of the same provider account consume its allowance too; dedicate the free account allowance to this workload and verify the actual subscription and terms. A 429 pauses the supplement through the end of that UTC month.

API-Sports future supplement: direct free dashboard account, 100/day per API; aim at most 90/day (2,790 in 31 days) leaving 10/day unused. Football: 2 fixture-list calls plus up to 88 odds pages/day (rotate pages, 10 results/page). A 46-page board cannot be fully retrieved twice with only 88 pages; prioritize broad daily coverage rather than promising hourly complete scans. Basketball: group by league/season, use at most one odds refresh per league daily; source odds update daily. Volleyball: confirm the documented endpoint and its plan-specific availability before implementing. API-Football has a separate optional adapter; basketball and volleyball remain private diagnostic probes only (see below). No API-Sports for badminton.

## Activation (not required for existing sources)

1. Check the actual MoviOdds free account plan, data provenance, and permissions for local retention, public display, and CSV/Excel redistribution. Do not enable if the required rights are unavailable.
2. Obtain one free API key from the provider. In the private GitHub repository go to Settings > Secrets and variables > Actions. Add secret `MOVIODDS_FREE_KEY`. Do not paste the key in chat, URLs, logs or front-end files.
3. Only after confirming the free allowance and publication rights, set repository Actions variable `MOVIODDS_FREE_AND_PUBLICATION_APPROVED` to `yes`. Both must be present. Removing approval disables the new adapter. The existing providers keep working.
4. The serialized main workflow reserves the call count in the private Git history before making calls. A push conflict fails closed. Per-run tickets prevent duplicate calls from scheduled or manual reruns. Tennis uses one additional request per hour, within the same shared free account cap. TennisExplorer data and daily fixture files are not overwritten.
5. Inspect `/api/data/odds-history/free-quota-plan.json` after a verified publication. The report includes all five sports and measures any-price presence and complete same-bookmaker/same-scope/same-line/same-observation selection sets separately; Correct Score presence is not proof of complete score inventory. The 80% target is a KPI, not a guarantee. Unmatched or ambiguous fixtures, suspended quotes and unmapped market scopes are not guessed. Data published from this supplement is limited to recognized existing markets. No prices are fabricated; all odds have timestamps and source attribution.

Official references: https://moviodds.com/doc ; https://moviodds.com/pricing/ ; https://moviodds.com/terms/ ; https://api-sports.io/terms ; https://www.api-football.com/documentation-v3 ; https://api-sports.io/documentation/basketball/basketball-v1.yaml .

## Additional API-Sports capability checks (V2)

The existing API-Football adapter is documented separately in API-FOOTBALL-FREE.md. Basketball and volleyball are **private diagnostic probes only**, not production odds adapters. Both are disabled by default. The provider lists a free plan with 100 daily requests per API, with limited available data; verify the actual account plan and any rights required before enabling the probes.

- Use the existing server-side `API_SPORTS_FREE_KEY`. Never place it in frontend code or chat.
- After the account owner confirms free-tier access for the specific API, set `API_BASKETBALL_FREE_PROBE_APPROVED=yes` and/or `API_VOLLEYBALL_FREE_PROBE_APPROVED=yes` under GitHub Actions Variables. The code does not set these flags itself.
- Each selected sport reserves at most two requests per UTC day before accessing the provider. The private ledger prevents duplicate reservations, including failed requests. The second request is skipped when quota headers are missing, the free tier is unconfirmed, or the remaining allowance is at most 10.
- Check the private `data/api-sports-extra-probe-report.json` after an approved run: game count, odds response count, presence of bookmakers and source update metadata, and connection status. No raw odds, names, source game IDs, or credentials are persisted by this probe. An empty or denied response is not a successful odds import.
- Basketball documentation states pre-match odds update once daily; an hourly site refresh cannot make a daily source hourly fresh. Volleyball endpoint shape and actual odds availability still need confirmation against the live account. Publication and export rights must be separately confirmed before implementing or activating a public importer.

## V2 coverage diagnostics

The existing `coverage` report now adds `providerFullMatchContributions` per sport. Each provider/market reports unique canonical matches with complete comparable full-match selection sets, the fresh subset within 60 minutes, and matches exclusive among named providers. Correct Score is presence only; missing provider labels are not inferred. Supplemental-only fixtures do not inflate the original denominator. Overlap across providers means percentages cannot simply be added. No additional external calls are needed for this audit.

References: https://api-sports.io/sports/basketball ; https://api-sports.io/sports/volleyball ; https://api-sports.io/documentation/volleyball/v1 ; https://api-sports.io/terms .

## V4 recovery and mapping diagnostics

The private review queue prioritizes today's nearest fixtures rather than consuming its bounded review budget on the first entries of a multi-day provider board. Suggested links still require existing exact mapping or explicit reviewed approval. The public aggregate `lastAttempt.sports.<sport>.todayMapping` separates same-day distinct source IDs, same-day matched IDs, eligible canonical IDs and linked canonical IDs. These are mapping diagnostics, not verified odds coverage or worldwide fixture completeness.

The recovery plan now uses the full-match scope of the KPI. For each market it separates missing prices on active/upcoming fixtures, missing prices on terminal fixtures, missing prices on fixtures whose status requires confirmation, and stale complete sets. The active-only ceiling is an optimistic mathematical bound assuming every active missing set can be recovered; it is not a prediction, source capability or reduction of the 80% denominator. If even that bound is below 80%, historical recovery or status verification is also necessary. Correct Score remains presence-only. No additional provider calls are made by these diagnostics.

## V6 optional pre-match import adapters

API-Basketball and API-Volleyball now have an experimental importer, separate from the private probe. It stays disabled until account access, actual response shape, free quota and redistribution rights are verified. Only then set `API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED=yes` or `API_VOLLEYBALL_FREE_AND_PUBLICATION_APPROVED=yes`. No credentials or flags are set by this change.

The existing private probe and approved importer share a persisted quota: maximum 2 reserved requests per sport per UTC hour for approved imports, 48 per sport/day including private probes. The first request retrieves today's fixtures; the second requests one mapped basketball league+season (documented endpoint) or one mapped volleyball game. The cursor avoids rechecking the same target on the same Bangkok day. The source can update less frequently than the site's hourly job. No retries, and stop on unknown free-plan headers or low remaining allowance. Source IDs, exact scoped fixture identity, named bookmaker, supported explicit market, and a timezone-aware source snapshot update before kickoff are mandatory. A response without that timestamp is withheld, not called fresh. Existing fixtures, prices, and provider labels remain intact. No live account response has yet been validated for this importer; volleyball response details in particular remain a conditional contract, not a verified production integration.
