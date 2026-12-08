# Daily board column audit

This change reconciles PR #1118 with merged #1115. The existing per-game (Game 1–3), date, kickoff, winner, source evidence and observation-time columns remain intact. A separate `dailyBoardColumns` report uses stored daily rows and the exact ordered daily rank projection; canonical history statistics remain unchanged. The column monitor, date filters, trends and CSV use the separate report if present, otherwise the legacy report. Counts exclude supplemental browser-only fixtures; do not measure worldwide coverage or independently verify the accuracy of a provider. No actual data refresh or network request is introduced. Synthetic regression checks measure ranking dates, exact binding and unique per-column keys.

The reconciled version retains the separately merged `dailyRankCoverage` report and enforces safe integer limits for projected rank and points. Both reports retain their distinct scopes.
