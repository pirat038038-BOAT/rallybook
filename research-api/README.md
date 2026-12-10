# Rallybook Sports Research workspace API (prototype)

This is an independent, single-owner Cloudflare Worker / D1 prototype, not a deployed service. It is not linked to the public sports page or to any finance, project or personal database.

## Setup prerequisites

- A dedicated D1 database (never reuse a personal or finance database); apply schema.sql there.
- Bind it as RESEARCH_DB to the separately deployed worker.mjs.
- Configure RESEARCH_API_TOKEN as a secret, with at least 32 cryptographically random bytes encoded as unpadded base64url. Never put the token in GitHub, a URL, browser storage or the static frontend.
- Require HTTPS, restrict access and rate-limit requests before enabling internet access. Do not mount this route until deployment and security tests have passed. The current static site does not provide a verified authenticated proxy to this API.

## Contract

GET /api/research/workspace returns revision 0 and workspace null when no record exists; otherwise revision, updatedAt and validated workspace.

PUT /api/research/workspace requires Authorization: Bearer <secret>, Content-Type: application/json and X-Research-Revision (0 for first creation, or the last revision returned by GET). The body is the existing rallybook-unified-research-v1 JSON backup. It contains up to 100 comparison rows and 50 model experiments. The API accepts at most 1,000,000 UTF-8 bytes. Existing browser backups can exceed this limit; they need reducing first.

Writes use a single conditional insert/update; revision mismatch returns 409 without overwriting. Re-read before retrying. Successful creation returns 201, updates return 200. No CORS access, no public listing, no deletion endpoint, no multi-user isolation or automatic syncing. A valid token grants access to the single workspace; this is not an account/login system.

## Verification still required

Run real D1 migration, worker integration, streaming and byte-limit tests, simultaneous write tests, secret rotation and access-control review, deployment and rollback checks. Current tests use mocked database and request/response adapters. No live database has been provisioned or published.

## Optional cloud workspace console

The standalone Worker console at /research-workspace is disabled by default. After provisioning the isolated database and completing security tests, set both RESEARCH_API_ENABLED=1 and RESEARCH_CONSOLE_ENABLED=1 in the Worker environment to serve it over HTTPS. Bundle worker.mjs together with console.mjs. The console contains no saved data or embedded credential; the password input keeps the entered token only in the current page. The same-origin API still requires bearer authentication on every request. No CORS, third-party scripts, local storage, or automatic retries are used. The restrictive CSP prevents framing and external connections. Restrict public access and apply rate limits before enabling the service.

1. In Sports Research section 39, export Unified Workspace JSON.
2. Open the console at the separately deployed Worker origin, enter the research API token and choose Cloud Load.
3. Review the revision and optionally download the current cloud backup.
4. Select the exported JSON file (maximum 1 MB) and confirm Cloud Save.
5. Load again to confirm the updated revision. For another device, load and download cloud JSON, then restore it in section 39.

A stale revision or uncertain write outcome requires a fresh GET before retrying. Lock clears the page credentials and data but cannot revoke an already submitted request; token rotation is a separate administrative action. This is a manual file-based transfer workflow, not automatic sync or user login. The console is not deployed or linked to the public site. Browser integration, actual HTTPS/D1 and access tests are still outstanding.

## Deployment configuration and repeatable tests

Use wrangler.example.toml as a reviewed template, not an active deployment configuration. Both API and console are now disabled unless explicitly enabled. Both require HTTPS. The template disables workers.dev and preview URLs and contains no route or real database ID. Create a separate research-only D1 database, replace the placeholder ID locally, apply schema.sql to that database, and configure the token as a Worker secret. Do not store real tokens in source or commit a local secret file. Configure a protected custom route and rate limits before enabling access. Do not reuse any existing site or finance/project database.

For the local regression harness, use Node 22+ with node:sqlite support: from research-api, run node --test integration.test.mjs. The harness uses in-memory SQLite and native HTTP request/response objects, not D1. No live resources or secrets are required. The harness is supplied for reproducible execution; the full Node harness has not yet been executed in the repository environment. Separate local SQLite checks and mocked Worker checks passed. A real D1 staging deployment, migration, browser integration and security review remain prerequisites for production. No deployment is triggered by this change.

## Automatic revision history and recovery

Apply the updated schema.sql to the dedicated research database before using these endpoints. A database trigger archives the previous successful revision in the same SQL statement as every accepted update. Retention is the latest ten replaced revisions, in addition to the current workspace. The first creation has no previous version; rejected or failed updates do not archive or prune. This is rolling same-database history, not a separate disaster-recovery backup. Do not rely on it for database deletion or long-term retention.

- GET /api/research/workspace/history returns the ten most recent archived revision metadata entries, not their payloads.
- GET /api/research/workspace/history/{revision} returns the validated historical workspace, or 404 if unavailable. Both routes require the same bearer token and API enablement and HTTPS guards. They accept GET only.
- To recover, download the archived workspace, GET the current revision, and PUT the archived workspace using the current revision header. The restored contents receive a new revision number, preserving the previously current workspace in history. Stale requests return 409. Export important backups separately before they age out of retention.

The rolling archive and conflict/rollback behavior were tested against local SQLite; route contracts were tested using mocks. The extended Node integration harness is supplied but not run here. Real D1 trigger support and staging behavior must be verified before production. No live deployment is enabled yet. The history console now supports preview, comparison, download and restore as a new revision.

## Separate R2 daily backup (disabled by default)

backup.mjs reads only the current research workspace from the dedicated D1 database. A separate private R2 bucket receives a dated revision envelope under research-workspace/v1/{UTC-date}/r{revision}.json. The stored workspace is validated and hashed with SHA-256 over normalized UTF-8 JSON; each write is followed by readback verification. Conditional creation prevents overwriting an existing key, and retry verifies the existing copy instead. The checksum detects corruption, not malicious replacement by a principal with write access. No secret or workspace body is logged by this handler. A failed verification throws so the scheduled execution can report failure; no recovery is performed automatically.

The proposed schedule is 03:15 Thailand time daily (20:15 UTC on the previous calendar day); the key uses UTC date. Enable only after creating a dedicated private R2 bucket and verifying D1/R2 access and limits in staging: uncomment the example binding and cron, configure RESEARCH_BACKUP_ENABLED=1, and deploy with controlled permissions. This is a separate storage service in the same Cloudflare provider, not independent-provider disaster recovery. No bucket, cron or cloud resource has been created here. No public or anonymous backup endpoint, deletion, lifecycle expiration or automated restore is configured; set a reviewed bucket lifecycle policy and export important copies separately before production. Storage and operations may incur provider charges.

Run node --test backup.test.mjs integration.test.mjs with Node 22+ to execute the supplied native SHA-256 and SQLite tests. The backup control flow, conditional write, repeat and corruption handling passed with mocked storage and digest. The native SHA-256 harness and live Cloudflare staging tests have not been executed in this change. The configuration template remains disabled.

## Cloud backup inventory and recovery API

When both RESEARCH_API_ENABLED and RESEARCH_BACKUP_ENABLED equal 1, an authenticated HTTPS client may use:

- GET /api/research/backups/YYYY-MM-DD — list private backup metadata for one UTC date; no workspace payloads. Pagination is processed internally with a maximum of 500 scanned objects; oversized inventory requests fail rather than silently truncate.
- GET /api/research/backups/YYYY-MM-DD/{revision} — read one backup after validating the key, metadata, normalized workspace schema, size and SHA-256. Returns integrity VERIFIED on success. Corrupted or unreadable backups return an error and are never automatically restored.

Dates in object keys are UTC, not Thailand dates. Only the dedicated research prefix is accessible; arbitrary bucket keys and write/delete requests are not supported. The read routes do not need the D1 binding, allowing an authenticated owner to retrieve an existing backup even if D1 is unavailable. The returned checksum detects corruption, not malicious replacement by a bucket writer. To restore manually, extract the workspace field from the verified response, save it as Unified Workspace JSON, then load the current D1 revision and save through the existing console. This round does not add a backup inventory browser UI, bucket lifecycle rules, or automated recovery. The route and inventory tests used mocks, not a deployed R2 bucket. All enablement flags remain off in the template.

## Scheduled backup execution audit

Apply the updated schema.sql to the dedicated research D1 database before deploying the new Worker. Enabled scheduled backup invocations now record sanitized execution outcomes: CREATED_VERIFIED, EXISTING_VERIFIED, NO_WORKSPACE, or FAILED. The latest 100 attempts are retained by a database trigger; retries may generate additional audit rows. Disabled and unrelated cron events do not create rows. Only safe error codes and timestamps/revision metadata are stored; no payload, token, or raw provider error is written to the audit. Failed jobs throw a safe error after audit persistence so the provider can report failure. If D1 itself is unavailable, the audit cannot be persisted and the job fails visibly. A missing audit entry is not evidence of success or failure.

GET /api/research/backups/runs?limit=30 returns the newest audit records plus verified, failed and noWorkspace counts. Allowed limits are 10, 30 and 100. The route requires HTTPS, bearer authentication, both API and backup enablement, and D1. It is read-only. This is execution history, not an external push notification or uptime monitor. The separate inventory review is still available without D1. Before production, verify migration, retention, scheduled invocation, audit failures and external monitoring in staging. No notification service, cron activation, deletion of R2 backups or live deployment is performed here. Tests in this change use mocked database and scheduler adapters.

## Optional backup failure notification

The scheduled Worker now has an opt-in failure notification transport. It posts a minimal JSON event to an operator-configured HTTPS webhook only when the enabled daily backup throws. Configure RESEARCH_BACKUP_ALERT_ENABLED=1 only after selecting and testing a trusted receiver; set RESEARCH_BACKUP_ALERT_URL and RESEARCH_BACKUP_ALERT_TOKEN as Worker secrets. The receiver must support bearer authentication, JSON POST and preferably deduplicate the Idempotency-Key header; use a distinct randomly generated 32-byte base64url token. The URL must have no embedded credentials, query or fragment. The request has a five-second timeout and rejects redirects. No workspace payload, raw provider error or research API token is transmitted. The event includes service, scheduled timestamp, safe error code and event key. A 2xx response means receiver acceptance, not confirmed human delivery. Failed delivery logs a fixed diagnostic code without credentials and preserves the original scheduled failure. No retries are initiated by the notification transport; scheduler retries may send another event. No email, LINE or Telegram account or receiver has been configured, and no real notification has been sent. The template remains off by default. Mock tests covered enablement, configuration guards, redaction and preservation of failures; real provider delivery, timeout behavior and deduplication still require staging tests. An external independent uptime monitor is still required to detect a cron invocation that never starts.

## Scheduled integrity review

The independent optional daily integrity cron (45 20 * * *, 03:45 Thailand time on the following day) checks the latest backup per due UTC date for three days. Both RESEARCH_BACKUP_ENABLED and RESEARCH_INTEGRITY_AUDIT_ENABLED must be 1; the example template leaves both disabled. Apply the updated schema.sql before activation. The history stores metadata only, retaining 60 attempts, including retries. VERIFIED means all three selected objects passed the validation and checksum checks at audit time. REVIEW_REQUIRED includes missing backups, failed reads and invalid files; it is not evidence of corruption in every case. FAILED means the audit itself could not produce a valid report. No backup contents, raw errors or secrets enter the history. If D1 cannot persist the result the scheduled invocation fails rather than claiming success. GET /api/research/backups/integrity-runs?limit=30 returns the newest stored reports, with allowed limits 10, 30 and 60; authenticated HTTPS only, read-only. No automatic deletion, recovery or integrity-specific external notification is configured. The dashboard's existing on-demand audit is unchanged. The proposed 30-minute gap from backup is not a guarantee that the backup has completed; REVIEW_REQUIRED may warrant a later manual check. Mock tests passed for schedule routing, enablement, sanitized reports, storage failure and API guards. Live D1/R2 and actual cron execution are untested. No deployment or activation was performed.

## Optional cloud identity mapping library

Apply the updated schema.sql to the dedicated research D1 database before activation. The new research_identity_mapping table stores one independently revisioned mapping per sport (football, tennis, basketball, volleyball, badminton). The route is GET or PUT /api/research/identity-mapping/{sport}. Both RESEARCH_API_ENABLED and RESEARCH_IDENTITY_ENABLED must equal 1; HTTPS and the existing owner bearer token are required. The example configuration stays disabled. Never put the token in a public HTML file or browser localStorage.

GET returns {sport, revision:0, mapping:null} when no mapping is stored, or {sport, revision, updatedAt, mapping}. PUT accepts the reviewed JSON exported by the browser identity library (schema rallybook-identity-mapping-v1). Supply Content-Type: application/json and X-Research-Revision: 0 for first creation or the current revision for updates. A stale revision returns 409; reload and review before retrying. The API validates sport, source identity uniqueness, canonical ID format and within-provider collisions; at most 2,000 entries per sport and 1,000,000 UTF-8 bytes per request and normalized payload. Blank canonical IDs are omitted. No automatic identity approval, deletion route, CORS, or public access is configured. An empty mapping may be explicitly saved with the matching revision; review before saving.

This is an API foundation, not a deployed cloud library. There is no browser cloud identity UI or automatic synchronization yet. The current research workspace revision history and R2 backup/integrity jobs do not include the identity table; keep independent JSON backups until identity-specific backup/recovery is implemented. Review evidence logs are not uploaded by this API. Mock database tests exercised creation, reads, revision conflict, updates, sport separation, disabled feature flag, and validation. Live D1, actual HTTP integration, migrations and authentication must be tested in staging before activation. No secrets, cloud resources or deployment were created.

## Identity revision history and recovery

Apply schema.sql before deploying this change. A BEFORE UPDATE trigger archives the replaced identity mapping in the same transaction and retains ten prior revisions independently per sport. A failed or stale conditional update does not archive a revision. Existing current mappings remain intact; historical revisions from before this migration cannot be reconstructed.

Authenticated, opt-in HTTPS routes:
- GET /api/research/identity-mapping/{sport}/history returns {sport,retention:10,history:[{revision,updatedAt,archivedAt}]} in descending revision order.
- GET /api/research/identity-mapping/{sport}/history/{revision} returns the validated mapping and revision metadata, or 404 if absent.
Both are read-only and use the existing identity and research API enablement/authentication gates.

The same-origin research console now supports history listing, backup preview, count comparison, downloading an import-compatible mapping JSON, and staging a backup for explicit saving. The staged restore is bound to the loaded current revision: if a subsequent reload observes another revision, re-stage the backup before saving. Saving uses the existing conditional PUT and creates a new revision rather than rolling back the revision number. Token changes, locking, or changing sport clear the selected backup. This is same-database revision history, not an independent disaster-recovery copy; the R2 workspace backup still does not contain identity mappings. Export important mappings separately. No automatic restore, offsite identity backup, scheduled identity backup, or live deployment has been performed. Mock tests covered API history responses, sport isolation, missing revision, read-only behavior, console response validation and request construction; database triggers, real D1 and browser integration still require verification.

## Independent scheduled identity mapping backup (R2)

The optional identity backup cron is 30 20 * * * (03:30 Thailand time on the following day). Enable RESEARCH_IDENTITY_ENABLED and RESEARCH_IDENTITY_BACKUP_ENABLED only after provisioning the dedicated research D1 database and a separate private R2 bucket bound as RESEARCH_IDENTITY_BACKUP_BUCKET. The example configuration is disabled. The scheduled job reads current mappings for up to five sports; it does not archive the D1 revision history or identity review evidence. Each mapping is normalized and hashed with SHA-256 and stored under research-identity/v1/{sport}/{UTC-date}/r{revision}.json. A conditional create prevents overwrite of an existing object, and a subsequent read validates the expected metadata and checksum. A retry with the same valid object succeeds without replacing it. Missing mappings are reported as NO_MAPPING; a partial failure continues processing other sports but causes the scheduled invocation to fail. No raw error or token is returned. No automatic deletion, persistent execution audit, or notification is implemented for this job.

GET /api/research/identity-backups/{sport}/{UTC-date}/{revision} reads a known backup key and validates its mapping and checksum, independently of D1 availability. This route requires HTTPS, owner bearer authorization, RESEARCH_API_ENABLED, RESEARCH_IDENTITY_ENABLED and RESEARCH_IDENTITY_BACKUP_ENABLED. There is no public bucket access, list endpoint, scheduled integrity review, browser backup dashboard or automatic restoration yet. The stored checksum detects inconsistent content but is not a digital signature or protection against a party with write access to both content and checksum. The existing workspace backup remains separate.

Tests exercised the backup logic with mock R2, D1, byte encoder and deterministic mock digest, including non-overwriting retries, sport isolation, missing mapping, corrupted payload and partial failure. Actual SHA-256 runtime, R2 conditional writes, real cron delivery and D1 access must be verified in staging. No live deployment, bucket creation or cron activation was performed.

## Identity R2 inventory and integrity review

The authenticated GET /api/research/identity-backups/{sport}/{UTC-date} lists object metadata for a selected sport and day. It scans at most 500 objects with bounded pagination, ignores invalid keys/sizes, and reports NOT_CHECKED until a specific backup is read and verified. The cloud console supports inventory, verified preview, comparison, JSON download and revision-bound staged restore. No D1 is required to list or download R2 backups.

The optional integrity cron 0 21 * * * (04:00 Thailand time on the following day) reviews the latest listed revision for each of five sports across three due UTC backup dates. Enable RESEARCH_IDENTITY_INTEGRITY_ENABLED only after enabling identity and its backup and provisioning the private R2 binding; the example configuration stays disabled. The authenticated GET /api/research/identity-backups/integrity?days=3 offers on-demand read-only reports for 1, 3 or 7 days. The cloud console displays and exports those reports. VERIFIED means the selected backup passed verification and there were no ignored inventory objects. NO_BACKUP_FOUND may mean no mapping existed, rather than a failed backup. LIST_FAILED, MISSING_ON_READ, READ_OR_VALIDATION_FAILED and INVALID_OBJECTS_FOUND require review. Only the latest listed valid-size object per sport/day is read; this does not audit all older files or establish authenticity against a malicious writer.

Scheduled runs produce a fixed diagnostic VERIFIED or REVIEW_REQUIRED; no persistent audit history, external alert or automatic recovery/deletion is implemented yet. The thirty-minute gap after the identity backup is not a guarantee that the backup has finished. Logic and console validators were tested with mocks; real browser, D1, R2, SHA-256 and scheduled invocations remain untested. No provisioning, activation or deployment was performed.
