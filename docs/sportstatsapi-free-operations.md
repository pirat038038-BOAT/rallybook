# SportStatsAPI: personal use and free quota

Verified repository visibility: private (GitHub repository metadata, 2026-12-01).
The live site's access control is not established by this fact. Keep raw provider responses out of the public data publisher. The current workflow produces aggregate diagnostics only, not imported data, and is restricted to the private main branch. Existing Rallybook website footer links to SportStatsAPI.

Provider references:
- https://sportstatsapi.com/legal/terms/ (sections 7, 9, 10, 12, 15)
- https://sportstatsapi.com/docs/api/volleyball-matches/
- https://sportstatsapi.com/faq/

The current terms announce a change effective 2027-01-01: shared free daily quota falls from 100 to 30 calls, date access becomes +/-3 days and live scores are removed from the Free plan. Rate remains 5/minute. Never treat 30 calls as per-sport quota.

The scheduled volleyball capability diagnostic uses one authenticated list request every four hours (6 planned calls/day), in addition to explicitly requested manual checks. It does not retry 429, pay for a request, publish source rows, or schedule additional calls for other sports. This is not an account-wide hard quota ledger: other jobs and manual requests may consume the shared budget. The provider's limit remains authoritative. If quota headers do not match the documented Free plan, stop and investigate rather than assuming a paid plan is acceptable.

Suggested future shared 30/day allocation: 6 each for football, tennis, basketball and volleyball, with 6 reserved for other checks. Do not enable additional schedules until their allocation is coordinated. Existing independent hourly website update is unchanged. Use the real connection diagnostic to validate the schema before implementing a data-writing adapter; do not assume matching candidate counts represent imported records.
