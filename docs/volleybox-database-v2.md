# Volleyball Database V2 — Volleybox reference

## Scope
This reconciliation includes only the independent core schema and transfer preview;
additional database center modules remain in draft PR #994. No production
migration, data import or network job is enabled by this core pull request.

Additive SQLite schema in scripts/volleybox_database_v2.py, isolated by vb2_ prefixes.
The existing daily refresh, fixtures, odds and retention code are unchanged.
The database is an independent model of teams, people, competition seasons,
rosters, matches, set scores, transfers, team ranking history and source IDs.
It does not include imported Volleybox records.

## Source rights
- https://volleybox.net/widgets documents a free public transfers display API:
  gender M/W, limit 1–20, optional league IDs, five-minute upstream cache.
- https://volleybox.net/terms prohibits scraping/harvesting without permission.
- TransferPreview.fetch returns the documented API's raw JSON for display, with
  a bounded five-minute memory cache. Redirects are refused; HTTP 401, 403,
  429 and redirects pause new requests for at least five minutes, or longer
  if Retry-After requires it. The health method reports local cache count,
  cooldown and last access error without exposing transfer payloads. Its
  available_to_try status is not proof that the provider is online.
  Do not persist, redistribute or normalize
  historical Volleybox data until rights and response shape are verified.
- Do not automatically fetch player profiles, scores, images or rankings from
  the HTML site. Contact Volleybox for an authorized feed and retention terms.
- Source registry records permission type and provenance; application import
  permission enforcement and cross-source entity reconciliation are future work.
- No private contact information or youth biometric data is needed.

## Local test
    python scripts/test-volleybox-database-v2.py

## Integration plan (not deployed)
1. Verify real JSON payload and provider usage conditions. A synthetic mocked
   response is not proof of availability.
2. Integrate transfer preview into the volleyball page without interfering
   with current fixture and price updates; show source and timestamp.
3. Implement reviewed identity bindings and licensed import pipeline with
   transactional upserts, conflict review, and no deletion on provider outage.
4. Validate fixture, season and gender identity; verify regulation set sequences
   and avoid guessing incomplete scores. Retain last verified results.
5. Add filters and data coverage metrics using independently verified reference
   counts. No coverage percentage is claimed for this initial schema.
6. Wire into existing schedule only after CI and provider checks pass.

No new secret is documented for the public preview API. No automatic job is
enabled by this branch.
