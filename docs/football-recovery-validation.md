# Football Recovery Validation Center (Phase 22)

This gate validates recovery artifacts against the current retained football archive. It is not a publishing job.

## Workflow

1. Historical season backfill and missing standings recovery produce separate candidate and report artifacts.
2. On successful completion of a trusted main-branch recovery workflow, Football recovery validation center downloads the exact named artifact. A manual dispatch can also select a successful source run ID and candidate type.
3. The validator checks artifact counts, exact native season identity, source/queue receipts, current canonical team IDs, duplicate match IDs and native participant pairs, score/winner consistency, optional regulation half scores, and known standings totals.
4. The validation report records SHA-256 digests of the candidate document, collection report, canonical archives and individual records. The report is retained for 14 days.

## Decisions

- `no_candidates`: collector supplied no candidate records. This is not a coverage pass.
- `review_required`: structurally consistent with the current canonical archive; independent source review is still required.
- `quarantined`: one or more checks failed. Review reason codes; do not import.
- `all_quarantined`: no structurally acceptable candidates.
- Invalid artifact schemas/counts fail the job closed.

No candidate is automatically approved. Approved count, canonical writes and validation network requests remain zero. A source response hash is a collector receipt, not independent proof of the original response. Existing collectors do not retain raw response bodies.

## Manual review before any future import

Open the source run and validation run in GitHub Actions. Match the candidate digest, native season key, source URL and observation time. Review the source evidence independently and resolve quarantined records. Re-run validation against the latest canonical archives immediately before any proposed import. Do not backdate odds, ranks, or observation timestamps. A later observation cannot prove a result was known before an older standings snapshot. Preserve canonical data until a separately implemented and authorized import process passes its own readback checks.

## Commands

```sh
python scripts/football-recovery-validation.py --self-test
python scripts/football-recovery-validation.py --kind history --input /tmp/recovery-input --output /tmp/football-recovery-validation.json
```

Use `--kind standings` for the missing standings artifact. The output must not be inside `dist` or `data`. This job does not change the shared hourly collector, provider quota, website data, or deployment.
