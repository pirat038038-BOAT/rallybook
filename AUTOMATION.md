# Rallybook unattended result refresh

Use the Sites-linked source repository for this project; obtain its latest revision and a fresh source credential using Sites tools. Never depend on a previous task's workspace or cached credentials. Keep the same public Site and URL. Read `.openai/hosting.json` for its exact project ID.

1. Install Python `lxml` if unavailable. Run `PYTHONDONTWRITEBYTECODE=1 python scripts/refresh-daily.py --fast`. This refreshes a rolling window from live dated TennisExplorer listings, rechecks overdue details, audits the archive, applies verified ranking data, updates player histories, upcoming fixtures, entry lists and coverage. The fast path skips optional metadata and historical detail scans so they cannot delay current results. Never remove earlier seasons.
2. Run `node scripts/check-daily-ui.cjs` and `PYTHONDONTWRITEBYTECODE=1 python scripts/check-daily-reconcile.py`. The updater runs structural/history checks itself. Pending source listings must not erase verified final results. Unknown results remain unconfirmed; never infer winners from elapsed time or odds. Preserve exact A/B identity and paired quotes. Include Challenger as currently supported.
3. Commit and push the updated source using Sites-supported access, package `.openai/hosting.json` and `dist` from that exact commit, save and deploy to the SAME public Site. A static snapshot only changes for visitors after deployment. Do not claim success from a local file write.
4. Confirm the native deployment succeeded and read back `daily/index.json` and the current Bangkok date's gzip snapshot from the published Site when accessible. Verify the published update timestamp and recorded results match the saved revision. If readback is unavailable, report that limit separately; never call it verified readback.
5. Mirror changed files to the existing private GitHub repository `pirat038038-BOAT/rallybook` when GitHub access is available; preserve its README and unrelated configuration. Report failures and retain last successful data. Never store tokens in files or commits.

If source fetches fail, retry once and retain prior data. Do not make schema or design changes during routine runs. Report genuine fetch/deploy failures, including unresolved matches, rather than silently calling them successful. Hourly cadence is controlled by the linked automation in Asia/Bangkok; the browser's 2-minute snapshot polling is a separate step.

## Health publication and scheduler observations

Before running the updater, read the linked Site automation with Sites get_site and automations peek if available. Write ONLY non-secret observations to scripts/data/automation-observation.json: observedAt, isEnabled, scheduleStart (ISO with +07:00), lastRunStatus, lastRunCompletedAt, lastReadbackAt, lastVerifiedVersion. Include only verified values; retain an older observation with its ORIGINAL timestamp if controls are unavailable. Never put tokens, prompts, personal IDs or credentials in that file. After refresh, scripts/write-update-health.py creates dist/daily/update-health.json for the status page. After successful publication/readback, the NEXT run can record that verified deployment; do not claim publication before it occurs. Keep the linked hourly task enabled; report any externally observed paused state without inventing its cause. Do not create duplicate tasks.

## Doubles history and detailed metrics

The updater now builds doubles-data separately for men, women and mixed, with four individual match-date doubles rankings. Do not combine these results with singles or invent a team/mixed ranking. refresh-official-event-stats.py --recent supplements official team and singles metrics under a time budget; failures retain previous data. build-doubles.py and bind-doubles-stats.py run after reconciliation. Their exact four-member identity/date/score matching must remain intact. TennisTemple result-only records must not count as serve-stat coverage. Unknown fields remain explicit. Historical ranking publications more than 21 days old are not treated as match-date rankings. For an explicitly requested broad backfill only, run refresh-official-event-stats.py and refresh-tt-doubles-stats.py without the recent restriction; do not repeat that broad historical import every hour.

## Compressed static statistics

Provider records are retained as plain JSON under data/set-details in the source repository. The public build uses lossless gzip under dist/set-details. After any detailed-stat writer or binding, run python scripts/compress-static-stats.py before committing/packaging (refresh-daily.py does this). Do not copy plain provider JSON into dist: the hosting expanded-archive limit is 256 MiB. Both singles and doubles readers use the compressed public files. Keep source data in Git; package only .openai/hosting.json and dist.

The verified biography/profile catalog is also source-only at data/profile-catalog.json. It is not needed by the browser. Keep it tracked in the source repository and out of the static deployment to leave room for future history growth.

## Annual player ledgers and doubles photos

`refresh-daily.py --fast` also runs `build-careers.py` and the bounded doubles portrait refresh. Keep `dist/careers` and `dist/doubles-data/portraits.json` in every publication. Annual ledgers combine archived singles and doubles by exact profile identity, keep disciplines separate, and label missing event dates/rounds explicitly. Never substitute observed player match dates for full tournament dates. Verify `python scripts/check-careers.py` and `node scripts/check-career-ui.cjs` after rebuilding these files.

Annual tournament rows now retain deduplicated match references in `dist/careers/details`. Include these shards in publication. Match count means completed matches with a verified outcome (including retirement); W/O and unresolved matches are separate. Run `node scripts/check-career-matches.cjs` to verify selected-player/team orientation and partial-load reporting. Never count the same player/match ID in two tournament groups.

Keep per-year native history bucket and player ID metadata in `careers/index.json.gz`. The tournament detail view reads dated A/B ranks and paired prices from the archive, individual doubles publications, and exact native history references; never substitute current profile ranks for historical ranks.

Player history supports combined singles/doubles tournament editions and all archived matches of the selected year. Keep discipline and gender as separate source fields; never infer mixed doubles from names or merge different years/cities by name. The history UI paginates all retained match references; pagination must not trim stored history.

Main men/women history pages now use the same all-discipline match-history component with global filtering and sorting before pagination. Keep `history-controls.js` in the static publication. Sorting must preserve original A/B identities, pair prices, dated ranks and per-discipline summaries; unknown sort values remain last in both directions. Optional filters and cached normalized histories do not change archived source records. Relevant checks: `node scripts/check-history-controls.cjs` and `node scripts/check-history-main.cjs`.
