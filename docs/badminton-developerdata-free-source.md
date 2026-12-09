# DeveloperData badminton free-results source (V8.3)

Source: https://badmintonapi.com/ (not the existing Badminton API calendar provider).
Documentation reviewed 2026-12-09: https://badmintonapi.com/pricing, https://badmintonapi.com/documentation/results-yesterday, https://badmintonapi.com/documentation/responses, https://badmintonapi.com/terms.

The advertised free plan is 50 calls/day and 10/minute, no card, with previous UTC day's results and calendar. Today's fixtures, dated ranking data and prices require paid plans. Actual coverage and account access have not been measured. Use only the documented free yesterday endpoint for this diagnostic, one call per explicitly dispatched run, no pagination, no retries. Data shape and points parser are provisional; a date-only start does not verify kickoff. Missing round or unsupported values are reported as gaps, not inferred. Page completeness is not worldwide coverage or a verified Bangkok-date board.

Setup: obtain a key at https://badmintonapi.com/login and store it in repository Actions secret DEVELOPERDATA_BADMINTON_API_KEY. Do not paste the key in chat or source code; do not replace the existing Parse or Badminton API keys. After merge, manually dispatch the Badminton DeveloperData free results diagnostic workflow on main. It performs offline tests first, then a single authenticated request and uploads only aggregate field coverage. No live requests are made on pull requests. No data is imported into the public board, no raw result archive is published and no scheduler or paid plan is activated.

Terms permit app/site display but prohibit bulk redistribution, bulk database reconstruction and competing products. Obtain permission for the intended storage/export/publication workflow before integrating this source into Rallybook. Treat it as independent, not official BWF evidence. Verify exact fixture and player IDs and score orientation before any integration.
## V8.4 authentication adjustment

Use the `X-API-Key` header as displayed on the provider's account API keys page, with the full secret value (no Bearer prefix). The account dashboard only displays key identifiers/prefixes; use the full value provided at creation or rotation. The diagnostic reports the header name but never the secret value. It still attempts at most one request and does not retry using an alternative header. Re-run manually on main after merging and updating the existing secret. Authentication success has not yet been confirmed by this patch.
