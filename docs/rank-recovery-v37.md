# V37 — Recovery downstream verification

The new read-only check exercises the production chart, exact publication observation, history export, master coverage, career-high resolver, current profile rank and daily rank renderer with a synthetic before/after fixture. An older recovered rank must appear in the history and export without replacing the independently saved official Career High; better archival evidence is flagged for review.

```sh
node scripts/check-ranking-recovery-integration-v37.cjs
node scripts/check-ranking-recovery-integration-v37.cjs --preview recovery-preview
```

The second command accepts the V32 output directory (or the V36 preview output). It checks backup and preview SHA-256, rejects a changed current archive or calendar, compares exact added dates and coverage, checks the latest two existing publications, verifies latest movement remains unchanged when neither of the last two due dates was restored, and checks restored ranks through the same exact-date observation logic as the player chart. It is a supplemental read-only verification, not a publisher or replacement for V32's comparison of every existing publication.

The fixture tests the Daily renderer using match-time ranks supplied by the test; it does not backfill match records or rebuild the production daily data, and the preview check does not verify every browser interaction. The saved Career High remains unchanged in the fixture, and the resolver's warning is tested with explicit archive evidence; rebuilding actual profile evidence and verifying browser output are separate tasks. No new authorized 2024 source files are present; no actual historical records or website data were changed by V37.
