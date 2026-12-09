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
