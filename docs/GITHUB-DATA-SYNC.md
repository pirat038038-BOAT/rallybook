# Rallybook independent updates

Existing Site: https://rallybook-wta-th.primebead25.chatgpt.site

Private source: `pirat038038-BOAT/rallybook`, branch `main`.

The published Site uses its original assets and URL. Its Worker reads an R2
manifest overlay before falling back to the original static files. Browser data and script requests
use `/api/data/…`, because hosting can serve original static paths before invoking
the Worker; do not use raw `/daily/…` paths to assess the live data revision. Pages, menus,
charts and the five-sport data formats have not been replaced.

## Routine operation

`hourly-tennis-data.yml` runs at minute 17 of each hour, UTC. GitHub can delay a
scheduled start. Verified tennis data updates hourly. The first scheduled run of
each Bangkok day also runs the original full `--fast` pipeline, including the
other four sports and detailed tennis history/rankings. A manual run can select
`hourly` or `full`. Upstream gaps remain explicit; failed imports retain evidence.

`publish-github-data.py` uses a GitHub-issued OIDC identity, sends only changed
public assets, verifies SHA-256 hashes, and activates the completed snapshot.
An interrupted upload does not replace the current snapshot. Missing local
baseline files, unknown identity, a stale parent, or a backwards verified date
stop publication. No files or prior manifests are deleted from R2.

After activation the workflow reads every changed data asset back and compares
its bytes. Hosting may inject per-request scripts into HTML, so HTML requires native
Site publication and is checked separately from data SHA-256 verification. The data
publisher refuses changed HTML rather than claiming to publish it through the overlay. Migration evidence in `data/runtime-migration-readback.json` records the verified
retained snapshot. If neither that exact snapshot nor a prior automatic readback
is available, the runner also rechecks every retained override. The runner
records `data/github-readback.json` after successful readback; the next refresh
shows that observed result on the existing status page. A successful green job includes a readback summary with the Site URL,
source commit, revision and verified date. A GitHub commit alone is not proof
that the Site received data.

## Inspection and recovery

- `GET /api/updates/status`: current active revision, source date, activation time,
  GitHub run link, and a stale indicator. These are observed facts, not an uptime
  guarantee. `awaiting-first-sync` means no data overlay has been activated yet.
- `GET /api/updates/manifest`: published asset hashes; no repository credentials.
- A failed workflow is retried by the next hourly run. Fix a source/network error
  and rerun the workflow manually when necessary. Never advance timestamps merely
  to hide source failure.
- Preserve `.openai/hosting.json` project ID and `r2: "BUCKET"`. Never publish the
  old static-only manifest over this runtime.
- Native Sites publishing is needed for Worker/UI revisions, not hourly data.
  Keep `data/site-static-baseline.json` matched to the fallback publication.
- Do not re-enable the old Work hourly task after this path is verified.

No GitHub PAT, Sites credential, Work session or browser session is required by
routine runs. GitHub Actions usage remains subject to the account's allowance.

The live static fallback is the published version 120 snapshot, commit
`c4e1eff415526f444bbc51d028b0bb69fcdda7db`. Native source may contain newer
unpublished data, while GitHub main owns routine updates. Sync code and
documentation deliberately. Never copy an older
native checkout wholesale over GitHub main or regenerate the fallback baseline
from un-deployed data. Queued Actions check out current main when execution starts.

## Verified migration evidence

On 27 November 2026 (Bangkok), full run
[45868690446](https://github.com/pirat038038-BOAT/rallybook/actions/runs/45868690446)
successfully updated the existing public Site and read back all 1,914 overridden
data assets with exact SHA-256 checks. It uploaded 899 changed files. The run
used only GitHub OIDC and the Site data API. The original Work task is paused.

`data/site-history-preservation.json.gz` records the preservation check: all
285,298 original tennis match IDs remain; the 12 changed identifiers in other
sports are traced to the same upstream match in retained source contexts. All
16 original HTML pages preserve content and resolved script targets apart from
the new data bridge. Existing sports UI and match-detail checks passed.
Interactive browser testing was not available in the migration environment.

Source coverage remains partial where providers do not supply data or reject
requests; successful publication does not imply complete worldwide coverage.

The immediately following hourly-only run
[45871903751](https://github.com/pirat038038-BOAT/rallybook/actions/runs/45871903751)
also completed successfully in 1 minute 44 seconds, including another actual
public readback. Both runs were dispatched for migration testing; the active
recurring cron remains `17 * * * *`. No later scheduled execution is claimed
as observed by this verification.
