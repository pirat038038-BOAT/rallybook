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

## Phase 23: Automatic historical recovery

The existing historical workflow now schedules one daily run at 03:43 UTC (10:43 Thailand time), plus manual dispatch. Push runs only execute tests. GitHub scheduled runs are best effort, not a guarantee of punctual execution.

- Maximum 12 ESPN scoreboard requests per run, one window per eligible native season.
- Up to eight adjacent 14-day windows before the earliest verified archived match, never before January 1 of the native season year. This is a bounded research range, not a claim of the true season start.
- Prioritize never-attempted seasons, then the least recently attempted season; break ties by missing team-match count. Within each season, prefer unseen windows.
- Retry transient failures after 2–24 hours, invalid source boards after two days, empty/duplicate boards after three days, and windows with new candidates after seven days.
- Stop the historical collector on HTTP 403/429 and retain a 24-hour cooldown. This does not control other collectors or guarantee provider quota.
- Retry state is advisory and stored in GitHub Actions cache, which may expire or be evicted. Candidate artifacts are retained for 14 days. No automatic import, no modification to the shared hourly data collector.
- Successful scheduled/manual collection triggers the existing validation center; test-only pushes do not. A candidate can still be quarantined or require independent review.

The missing standings collector remains separate; its report now includes the explicit zero canonical-write field required by the validator.
