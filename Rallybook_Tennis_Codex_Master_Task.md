# RALLYBOOK TENNIS — CODEX MASTER DEVELOPMENT TASK

## 0. Mission

Act as a senior full-stack, data engineering and QA engineer working in the existing repository `pirat038038-BOAT/rallybook`. Implement, debug, test and integrate the entire Tennis product and all 53 Tennis-capable Sport Research modules. Do not merely write a proposal, scaffold, mock dashboard or progress report. Work on real source files and real retained Rallybook Tennis data. Preserve all existing functionality and existing data.

Primary user interface: Thai with existing English technical labels. Timezone: Asia/Bangkok. Existing website: `https://rallybook-sports.pirat038038.workers.dev/sports-research.html?sport=tennis#research-module-1`. Keep the original site and routes working. The intended V4.0 release name is a target, not a claim that every module is complete.

Verified baseline at task preparation: `dist/sports-research.html` reports `Tennis 53-Module Data Audit V3.26`, blob `e6e16ab1ec2ffaf011a87ce77f26c42a13b63140`. This is only a reference: inspect current HEAD and retain any newer changes. The previous browser smoke test is not a complete functional certification. Recent Tennis Daily live verification runs have failed, including run 48945041579; investigate the actual logs rather than assume the cause.

## 1. Working rules and execution order

1. Inspect `git status --short`, current branch, `git log -n 15 --oneline`, repository instructions, source layout, workflow files, relevant test scripts and actual compressed JSON schemas before changing code. Identify which paths are generated and their authoritative source. Never overwrite other work, reset a dirty tree, force-push, delete retained archives or bulk rewrite unrelated sports.
2. Start by reproducing existing failures. Fix blocking startup/loader/runtime bugs and existing Tennis Daily live test failures before large feature expansion. Distinguish data/provider/network failure from a software defect. Do not silently weaken tests to make them pass.
3. Make small, cohesive changes with tests; follow existing repository conventions. Use a dedicated branch such as `codex/tennis-complete-v4` if permitted and preserve the user's existing branch and uncommitted files. Do not invent a branch or permission if the environment is read-only. Do not deploy to production, merge to main, activate scheduled jobs or change secrets without authorization and passing checks; use existing CI/preview when available. No new paid API, account or external service without explicit approval.
4. Maintain a development matrix (53 rows plus core Tennis features) with requirement, input schema/path, UI control, output, tests, observed sample count, data gaps, status, evidence and commit. Update it from actual results. Never mark PASS for merely having a heading, button, static syntax check or generated placeholder. If a required source is unavailable, keep the feature honest and report BLOCKED_DATA / BLOCKED_ENV with exact cause and a safe next step. Continue independent work.
5. Deliver working code, automated tests, reproducible build/run instructions, migration/rollback notes, documentation and test evidence. Use existing source data and limit new dependencies. Keep data files unchanged unless the task needs a validated, additive, reproducible migration. Do not expose credentials, personal account data or private repository content in public artifacts.

## 2. Inspect and reuse the existing data and code

The following paths were confirmed in the repository; inspect real contents and current schemas. Other paths below are glob patterns or expected areas, not an instruction to assume their existence.

| Dataset / application | Existing location |
|---|---|
| Sports Research 53 modules | `dist/sports-research.html` |
| Daily Tennis UI and retained source | `dist/daily.js`, `dist/daily/index.json`, `dist/daily/dates/*.json.gz`, `dist/daily/upcoming-registry.json` |
| Daily overview and source documentation | `dist/daily-overview.html`, `dist/tennis-research-sources.html`, `dist/research-source-center.html` |
| Player directory/profile/history | `dist/players.html`, `dist/player.html`, `dist/career.html`, `dist/players-directory.js`, `dist/career-page.js`, `dist/career-matches.js`, `dist/players.js`, `dist/careers/` |
| Ranking | `dist/ranking-history.json`, `dist/ranking-bios.json.gz`, `dist/rank-chart-history/*.json.gz`, `dist/daily/rankings/`, `dist/official-ranking-history/`, `dist/rank-history-charts.js`, `dist/rankings-view.js`, `dist/doubles-ranks.js` |
| Career High | `dist/career-high.json`, `dist/career-high-resolver.js` |
| Historical price data | `dist/odds-history/tennis/*.json.gz`, `dist/markets/`, `dist/odds-history.html`, `dist/odds-history.js`, `dist/odds-metadata.json`, `dist/match-markets.js`, retained Daily A/B fields |
| Existing builders | `scripts/refresh-daily.py`, `scripts/build-daily-data.py`, `scripts/refresh-historical-rankings.py`, `scripts/build-rank-chart-history.py`, `scripts/build-ranking-history.py`, `scripts/build-odds-history.py`, `scripts/refresh-career-high.py`, `scripts/refresh-explorer-career-high.py` |
| Existing test and release gates | `scripts/check-research-online.cjs`, `scripts/check-independent.py`, `research-api/*.test.mjs`, `tests/tennis-research-archive.cjs`, `.github/workflows/research-online-readiness.yml` |

Do not create a second divergent historical database. A normalized, read-only analysis index, cache or derived artifact is allowed if it is reproducible and tied to source versions. Read GZIP and JSON correctly under existing worker/static delivery. Reuse actual provider IDs and exact canonical profile URLs. No fuzzy match or name-only identity join without reviewed evidence. Validate A/B orientation and doubles membership.

## 3. Unified Tennis data contract and data access

Build or improve the shared Tennis adapter and validated snapshot so the core Tennis pages and Research modules can consistently reuse it without duplicate archive requests or conflicting definitions. Prefer incremental refactoring into tested local JS modules where compatible with existing build/worker routing. Preserve 53 heading IDs `research-module-1` through `research-module-53` and the existing explorer route `#research-explorer-v35`.

Inspect actual tuple layouts and builders before implementing. Document canonical fields: Match ID, Thai local date and time, source date/time/timezone, event ID and name, country, tour/level, gender, discipline, surface and venue, participants IDs and exact profile links, doubles member IDs, match status, winner, score, set-by-set score with units, round, source/provider/checkedAt, quality/conflict flags, singles and individual doubles ranking evidence, source-listing price A/B, verified bookmaker quote groups. Nullable fields stay null; display `—`. Never invent a rank, score, odds, venue, time, source, or career high. Keep incompatible sources separate and log discrepancies.

- Separate completed valid results from scheduled/live/retired/walkover/abandoned/disputed fixtures. Do not treat unfinished scores as completed results or future fixtures as historical results. Preserve raw source status for display. Distinguish confirmed unranked from missing rank.
- Support 30/60/90/180/365-day presets and custom inclusive date range; add longer multi-batch archival browsing only after load and memory tests. Maintain existing 365-day / 200,000 source-row bound or justify and test a change. Read at most four day files concurrently by default; bounded retries, cancellation tokens/AbortController where possible, in-flight dedupe and progress. Cancelled/stale responses cannot alter the new selection. Retain last valid same-scope snapshot on failed refresh; never combine snapshots from different date ranges unnoticed.
- Clearly distinguish all-snapshot, selected category, selected tour/league/surface, selected player/window and date-filtered results. Ensure per-module scope labels and CSV metadata match actual inputs. A module needing a different scope must explicitly show it; never silently pretend a filter applies everywhere.
- Date windows and odds/rank joins use verified event/publication timestamps and source date where relevant; never use later ranks or quotes as pre-match evidence. For model validation, use only information available before the evaluated event and split chronologically, with same-day leakage prevention.
- Validate actual set format evidence. Keep ordinary games, extended sets and match tie-break points separate; do not mix incompatible units in averages or models. Do not infer exact tie-break points from 7–6; do not invent Set 4/5.
- Quality reports distinguish missing archive date, empty day, unreadable file, invalid result, duplicate/ambiguous identity, missing field, source disagreement and not-applicable fields. Calculate percentages from correct eligible denominators; never report a worldwide coverage percentage from only the retained dataset. Aim for >=90% verified coverage on eligible fields where attainable from existing sources, report measured numerator/denominator and source limits, and never manufacture the target.

## 4. Complete core Tennis website functionality

Implement or repair these areas in addition to all 53 Research modules. Inspect current implementation and extend rather than duplicate features.

**4.1 Daily matches and calendar**: fast loading, date/tour/level/country/category/surface/status filters, tournament grouping, match counts and first/last confirmed local match times, sorted Thai time, future fixtures/tournament calendar, result winner and score display. Preserve A/B order and explicit missing times. Price A green, Price B orange, adjacent columns, Win blue and Lose red (consistent with existing design). Current ranks in their own original columns; career highs in blue; rank numerals readable and bold. Keep desktop and mobile usable, avoid layout overflow except intentional table scrolling. Historical CSV with date/time separate and league/country separate; no additional old/Evan price columns on Daily.

**4.2 Player profiles and directory**: existing identity/photo, country, DOB, height, weight, handedness, singles/doubles roles, historical match records, date filters, current rank, verified historical rank at match date and career-high rank. Only display fields with evidence, link sources and dates. Use the existing profile routes. Show monthly/weekly ranking history, clear missing weeks rather than interpolation; line indicators where readable. Distinguish archive best rank from confirmed full-career high. Reuse career-high resolver; don't backfill historical match rank with current or career-best rank. Resolve conflicting evidence explicitly. Preserve existing roster/rank pages and support ranked/unranked players and ranks beyond 1800 where actual sources include them.

**4.3 Competitions and classifications**: ATP, WTA, Grand Slam, ATP Challenger, WTA125, ITF men's/women's levels (including retained historical levels), UTR Pro, and other verified categories. Preserve source labels and unknowns; classify MS/WS/MD/WD/XD without guessing; use verified individual members' rankings for doubles, never a made-up combined official pair rank. Hard, Clay, Grass, Carpet, Unknown; Indoor is a venue condition. Group tournaments with exact event ID, country and year/season, not name alone. Provide event summary, results, historical calendar and source coverage.

**4.4 Historical prices as research evidence**: show retained Daily A/B separately from verified bookmaker quotes. Preserve provider, source URL, named bookmaker (when known), observed/opening/closing status only if supported, checkedAt, quotedAt, timestamp quality and market period. Never mix A/B from different bookmakers or observations. For missing evidence keep null and explicit reason. Historical data browsing/export and descriptive price coverage only; do not add real-money wagering, bet placement, stake recommendations, or profit promises. Reuse local archives, no extra paid API. Extend the current 60-day bookmaker-read limit only via bounded chunking and tests; retain cancellation and memory caps.

**4.5 Navigation and usability**: preserve left sidebar main/subgroups, 53 deep links, search, favorites, active panel, sport selector, explicit saved UI filters, historical explorer and separate dashboards. Ensure all buttons, controls, export files and back/forward navigation work; do not just add menu entries. Preserve other sports (football, basketball, volleyball, badminton). Keep data and UI state local/private as appropriate; saved research files are validated and versioned. No destructive cleanup.

**4.6 Update monitoring**: inspect existing hourly match refresh and 12-hour career-high cadence configurations; preserve the user's current enable/disable settings. Do not silently re-enable stopped jobs. Respect provider terms, throttling, retry backoff and quota. Existing sources preferred. Show last successful update, last attempt, retained snapshot freshness and errors. Never claim a job is running unless verified. Keep scheduled/closed day handling and timezone correct.

## 5. Implement and functionally verify each of the 53 modules

For every module verify actual user action, actual input, real result (or legitimate empty/blocked state), independent expected computation where applicable, correct scope, no errors, and CSV/backup round-trip if relevant. A navigation-only smoke test is insufficient. The following is the minimum acceptance matrix; preserve all existing capabilities.

| No. | Existing module | Required functional acceptance |
|---:|---|---|
| 01 | ขอบเขตข้อมูล / Data Scope | Load real historical Tennis snapshot; 30–365 days; category and filter selections; progress/cancel; same-scope failure retention; audit all 53. |
| 02 | เปรียบเทียบฟอร์มและ Elo | Player/pair A/B selection, 5/10/15/20/25/50/100/all as supported, W/L/N, Elo sample count; verify computations, chronological order, clear Elo vs official ranking. |
| 03 | Head to Head | Exact identities, match orientation, historical meetings, result and score; correct reverse orientation, no-meeting case. |
| 04 | ประวัติการแข่งขัน | Player/pair historical match list, pagination, result/rank/set/price evidence, CSV, filter/sort. |
| 05 | Score & League Research | Score distributions, league stats, own/opponent historical ranking bands, doubles-member rank evidence; correct eligible denominators. |
| 06 | Elo Ranking Center | Chronological ranking replay, same-day leakage guard, minimum samples, search, trends. |
| 07 | Model Training & Backtesting | Date-ordered training/holdout, reproducible baseline, no future-data leakage, metrics and export; insufficient-data state. |
| 08 | Multi-window Form Research | Multi-window W/L/N with dates, sample sufficiency, correct interval estimates and filters. |
| 09 | Research Data Quality | Field coverage including ranks, set scores, surface, country, prices and doubles identities; proper denominators. |
| 10 | Advanced Head to Head | H2H windows, orientation, scores, tour/surface/rank breakdown where applicable; clear empty history. |
| 11 | Research Archive Explorer | Real match retrieval by date/country/league/tour/level/surface/category/name; pagination, exports; Tour and Surface dashboard arithmetic. |
| 12 | Score Distribution & Uncertainty | Verified score distribution, frequencies, N and uncertainty; exclude incompatible or incomplete score units. |
| 13 | Dynamic Strength Research | Historical strength trend with actual dates, baseline and sample warnings. |
| 14 | Model Calibration Center | Run calibration only after valid backtest; calibration bins/counts, error metrics, correct holdout basis. |
| 15 | Odds Archive Research | Retained A/B and verified bookmaker archives distinctly labelled; evidence, coverage, missing reasons, CSV, no fabricated quote. |
| 16 | Historical Score Resampling Lab | Reproducible seeded historical resampling as descriptive statistical research; observed-score support, N and limitations. |
| 17 | Research Update Monitor | Read actual index/status timestamps and report missing/stale/failed sources; no fake freshness. |
| 18 | Research Report & Comparison | Add/remove selected comparison, scope/provenance retained, CSV; no silent cross-scope mixing. |
| 19 | In-Play Snapshot Research | Load existing observed snapshots only; distinguish stale/live/completed and missing timestamps; no fabricated in-play state. |
| 20 | Research Workspace File | Versioned save/open round-trip with validation; reject corrupt/oversize/mismatched schema safely. |
| 21 | Research Data Import Preview | JSON/CSV/XLSX preview, validate IDs/types/date/score/duplicates; preview does not silently mutate canonical data. |
| 22 | Import History & Quality Dashboard | Record real preview/import outcomes, errors and counts; CSV and clear with explicit action. |
| 23 | Research Report Generator | Generate real report/export with correct scope, source and data quality; open and inspect generated file. |
| 24 | Statistical Analysis Engine | Descriptive historical statistics, correct samples/dispersion/intervals, rank/surface filters and insufficient-data messages. |
| 25 | Historical Score Monte Carlo Lab | Reproducible educational historical score simulation, verified units and sample limits, no real-money action guidance. |
| 26 | Historical Period Score Research | Real Set 1–5 scores from shared snapshot; first-set outcomes, comeback, straight sets, decider, 7–6 score patterns and coverage; separate match tie-break units. |
| 27 | Period Score Distribution Lab | Per-set distribution with compatible units, frequencies and counts. |
| 28 | Period Score Monte Carlo Research | Seeded statistical experiments using observed compatible set scores; N and limitations. |
| 29 | Historical Period Score Trend | Ordered per-set dated trend, missing dates explicit, correct aggregation. |
| 30 | Statistical Trend & Anomaly Review | Robust historical baseline, minimum windows, no division by zero, distinguish missing and anomaly. |
| 31 | Statistical Correlation & Feature Analysis | Valid paired observations, N, missingness and correlation; no causality claims or incompatible units. |
| 32 | Statistical Regression & Holdout Lab | Train/test isolation, baseline, held-out metrics, deterministic test, insufficiency state. |
| 33 | Walk-Forward Model Validation | Chronologically rolling folds, no overlapping information leakage, export and reproducible evidence. |
| 34 | Model Performance & Reliability Center | Compare models on the same held-out records; metrics/sample sizes, no fabricated confidence. |
| 35 | Model Error History & Drift Review | Real historical evaluation errors, rolling comparison, minimum samples, missing/zero-baseline handling. |
| 36 | Model Explainability & Feature Contribution | Document actual model features and contribution method, no unsupported explanation claims. |
| 37 | Statistical Model Experiment Registry | Real run metadata, scope, data fingerprint, method/version/seed/metrics; list/export. |
| 38 | Research Experiment Storage & Backup | Save/load/delete with explicit actions, validation, backup and restore round-trip, error handling. |
| 39 | Unified Research Workspace | Save/load versioned research state and data references; safe migration/restore, no secret storage. |
| 40 | Automatic Sports Data Import | Shared Tennis snapshot, cancellation, validation, date coverage and non-destructive refresh; no duplicate full reload. |
| 41 | Automatic Statistical Analysis | Actual snapshot summaries, selected grouping and closed-day rule, correct counts. |
| 42 | Automatic Data Quality Monitoring | Field-specific coverage and thresholds, issues and source evidence; no false 100%. |
| 43 | Automatic Data Coverage Monitoring | Indexed days vs loaded days vs observed completed matches; audit missing files and actual archive coverage. |
| 44 | Multi-source Data Validation | Compare independent provider evidence only, preserve conflicting records; show BLOCKED_DATA if only one source. |
| 45 | Missing Data Recovery Review | Candidate differences, old/new counts, approve/discard explicitly; preserve valid prior snapshot. |
| 46 | Safe Automatic Refresh & Recovery | Guard against removed/changed rows, failure/cancellation, maintain audit log, no partial corrupt replacement. |
| 47 | Automatic Recovery Scheduling | Existing bounded retry policy; visible page-session versus server schedule; respect disabled state, test timer cancellation. |
| 48 | Multi-source Identity Mapping | Exact IDs and reviewed cross-source mapping, scope checks and duplicate/conflict rejection. |
| 49 | Data Source Reliability Analysis | Real provenance/comparison evidence, sample threshold; blocked when independent evidence unavailable. |
| 50 | Automatic Identity Matching Review | Candidate proposals with evidence, never silently merge ambiguous identities. |
| 51 | Persistent Identity Mapping Library | Validated mapping save/load/backup/delete, scoped to Tennis, round-trip and local-storage errors. |
| 52 | Fuzzy Name Matching Review | Bounded candidate search, explicit similarity and ambiguity, no automatic identity merge. |
| 53 | Identity Review & Approval | Human approval/rejection with evidence and audit record, reject stale proposals and duplicate/conflicting mappings. |

For modules 44, 48–53, use independent retained sources if actually available; do not count two copies of TennisExplorer as two providers. Synthetic cases may test the code but may not count as real-data readiness. Do not invent external sources or mark blocked modules as complete.

## 6. Implement V3.27 onward and verify V3.17–3.26

- V3.27: integrate existing `career-high-resolver.js` and retained `career-high.json` into selected-player Research and profile links. Display current singles/doubles rank with publication date, match-date rank, confirmed career high, archive-best-only and evidence source distinctly. Do not use post-match career high in historical model training. Handle missing date and conflicting gender/profile identities. Use lazy loading because the career-high archive is large.
- V3.28: Tournament Research Center using event IDs, year, country, tour/category/surface, completed match count, actual set and ranking evidence, historical coverage, search and CSV. Keep tournaments with same display name distinct.
- V3.29: performance and correctness. Benchmark first load and 365-day load, repeated filters, A/B selection and archive reads. Profile long tasks, reduce repeated scans, cache by snapshot and filter fingerprint, debounce inputs, paginate large tables and lazily render inactive panels. Record before/after measured values on the same environment. No unmeasured speed-up claims.
- V3.30: add functional integration tests for all 53 modules and real archive cases per category. Preserve tests for other four sports. Resolve V3.26 audit startup, scope staleness and accurate evidence reporting. Improve the audit to distinguish output present, action required, insufficient sample, blocked data, not loaded, stale/mismatched scope and separately actual test PASS/FAIL/NOT_RUN. Do not derive software test status from DOM row count. Check that an empty-state placeholder never counts as output. Test boot when saved preference selects Tennis and when another sport is selected. Report dated evidence in both machine-readable JSON and human-readable table.
- V4.0: release only with documented acceptance evidence. If any required real data is absent, report PARTIAL / BLOCKED rather than all 53 PASS. Retain the existing release/version if gates fail; do not label incomplete work V4.0 Complete.

## 7. Required testing and evidence

First inspect `package.json`, actual dependencies and workflow instructions. Existing checks (run only when present and supported, install approved dependencies as required):

```bash
node scripts/check-research-online.cjs
python scripts/check-independent.py
node --test research-api/*.test.mjs
# Existing workflow uses Playwright 1.52.0 and Chromium; follow repository's current version/pin.
node tests/tennis-research-archive.cjs
```

Add real-data tests to the existing workflow or an equivalent local CI job without weakening existing tests. Inspect and run appropriate Tennis Daily, player/career, rankings, career-high and market check scripts. When a live test requires auth/network, do not fake it: record blocked status and reproduce locally against retained data where possible. Verify actual deployment run for the exact commit before claiming the live website is updated.

Test checklist:

- Static: 53 exact heading IDs, unique HTML IDs, JS syntax, local script dependencies, no bootstrap ReferenceError / temporal dead zone, no pageerror.
- Actual archive: choose recent closed days and a 365-day window from index; dynamically select real existing player profiles, real match IDs and categories MS/WS/MD/WD/XD when available; validate independently calculated totals and values against gzip source. Record fixture provenance and counts. Missing categories must be explicit data gaps, not fabricated fixtures.
- Actions: test actual selectors, buttons, table values, dates, filters, CSV rows/headers and escaped cells, JSON/XLSX preview, workspace and backup round-trip, malformed imports and local-storage failures. Check 53 deep links and sidebar search/favorites; browser back/forward and mobile layouts.
- Data validation: A/B reverse, duplicate IDs, wrong player IDs, mixed doubles, missing publications, future rank exclusion, career high vs archive best, source conflict, incomplete set/walkover, extended/match tie-break units, missing odds, partial prices, mismatched bookmaker/time. No made-up values in production.
- Reliability: HTTP 404/503, corrupt GZIP/JSON, offline/slow response, cancelled request, scope change during load, same-scope retention, old candidate review, timer cancellation, data limit; verify stale responses don't overwrite new state. Synthetic failures must be marked test fixtures only.
- Models: independent small deterministic mathematical fixtures and real historical holdouts; no leakage; adequate sample checks, null/zero denominators, deterministic seed where needed. Historical descriptive research only.
- Regression: test other four sports' loader, filters, explorer and navigation. No accidental change to their semantics.
- Performance: measure network request count, initial usable render, 365-day render time, repeated filtering and approximate memory where available; record environment and limits, avoid unsupported claims.
- Security: validate import schemas and sizes, guard HTML injection, CSV formula injection, safe local-storage parsing, safe links, avoid secrets, protect stored research data. No private data in CI logs or screenshots.

For each test label actual result PASS / FAIL / NOT_RUN / BLOCKED_DATA / BLOCKED_ENV and separate synthetic logic tests, real archive functional tests, and live deployment verification. Save reproducible reports and screenshots under the existing evidence directory conventions; do not commit large transient screenshots or archives unless repository policy requires it. Do not fabricate metrics or green check marks.

## 8. Required deliverables and end-of-run report

Add or update concise repository documentation (use existing docs convention, suggested `docs/tennis-research-v4-status.md` and `docs/tennis-module-matrix.csv` if appropriate). Include:

1. Exact starting and final commit/branch, changed files and why.
2. Actual work completed and actual tests executed, commands, exit codes, evidence paths, CI links if verified.
3. 53-row per-module matrix: ID, name, data source, functionality, real-data N, coverage denominator, test status, unresolved issue. Separate module output presence from software verification. Add a summary for core Daily/player/ranking/tournament/price/monitor pages.
4. Real dataset inventory and missing data by category/tour/date/field, not invented percentages. State whether actual results are from source index counts or validated completed matches.
5. Actual performance measurements, data limits, release and rollback instructions, deployment status, remaining blockers and any changes made without explicit user direction.
6. User-facing summary in Thai and link to the existing site/preview when verified. Do not imply that pushing code automatically deployed it. Do not say work will run in the background or promise completion later. If the execution environment cannot finish the whole scope, leave a coherent tested increment and a precise remaining-task matrix for the next run.

Start now with repository inspection and reproducible failure diagnosis. Implement actual improvements in dependency order, validate every change, and continue through the complete acceptance matrix within available execution resources. Do not stop at a plan. Do not certify a feature until its relevant tests actually pass.
