# Verified Wikidata live connection evidence — 2026-12-08

Observed in PR #964, head 609bc03071c2f0bde1d97755a81958c3a899831d, run 47966295934, live job 147140981702 (success):
```json
{
  "schema": 1,
  "scope": "public_example_connection_only",
  "checkedAt": "2026-12-08T01:54:02.974462+00:00",
  "requestedIds": 2,
  "requestsAttempted": 2,
  "lookup": "response_valid",
  "profile": "response_valid",
  "candidateCount": 2,
  "profileFieldCount": 8,
  "profileFieldTotal": 8,
  "runId": 47966295934,
  "jobId": 147140981702
}
```
Log result timestamp 2026-12-08 08:54:02.974 Thai time. Both offline and live jobs succeeded. The two public example BWF IDs resolved and one candidate profile had all eight measured fields. This is evidence of a bounded successful live request from GitHub Actions, not proof of population coverage, BWF rankings, verified athlete identity, production scheduler operation or future availability. No raw profile, image or production data stored.

Evidence: https://github.com/pirat038038-BOAT/rallybook/actions/runs/47966295934/job/147140981702

The Ranking Center shows the dated aggregate alongside, but independently of, the BWF source report. Historical evidence remains historical even if BWF is empty or later requests fail. No new requests, schedule, paid API or authorization changes. The temporary diagnostic PR is not merged; the original main-only manual workflow is retained. No automatic Wikidata worker activation without durable private state and approved input. Update the historical evidence only from another verified run, never by changing the timestamp on an old result.
