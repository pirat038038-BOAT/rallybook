# Local automatic badminton profile worker

This worker is separate from the existing Rallybook hourly GitHub workflow. It requires a durable private computer/server and genuine approved BWF archive rows; no paid key is needed for Wikidata. There is no live endpoint verification yet. Do not use an ephemeral runner or recreate the SQLite database every run.

## One-time preparation (Windows)

Use PowerShell on the computer that will stay on. Adjust both paths to your real repository and a private, access-controlled directory. Python must be installed. Do not use a directory synchronized to a public repository. These commands are installation instructions, not executed remotely.

```powershell
$repo = 'C:\Rallybook\rallybook'
$private = 'C:\RallybookPrivate'
New-Item -ItemType Directory -Force -Path $private
$python = (Get-Command python.exe -ErrorAction Stop).Source
$db = Join-Path $private 'badminton-wikidata.sqlite'
$health = Join-Path $private 'badminton-worker-health.json'
$archive = Join-Path $repo 'data\badminton-ranking-snapshots.json'
$script = Join-Path $repo 'scripts\badminton-wikidata-scheduled.py'
# Only once; an existing database must never be reset.
if (-not (Test-Path $db)) {
  & $python (Join-Path $repo 'scripts\badminton-wikidata-queue.py') --db $db --initialize
  if ($LASTEXITCODE -ne 0) { throw 'Initialization failed' }
}
& $python (Join-Path $repo 'scripts\badminton-wikidata-queue.py') --db $db --archive $archive --check-ready
```

Before registering, check the archive is synchronized from the approved source. The script does not git pull, download private files, or fetch BWF rankings. If the local archive is missing, empty, invalid, or inaccessible, no Wikidata calls are made. A valid nonempty archive permits candidate lookup, not publication.

## Schedule hourly on Windows (optional explicit installation)

```powershell
$arg = ('"{0}" --db "{1}" --archive "{2}" --report "{3}"' -f $script,$db,$archive,$health)
$action = New-ScheduledTaskAction -Execute $python -Argument $arg -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(2)) -RepetitionInterval (New-TimeSpan -Hours 1)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName 'RallybookBadmintonFreeWorker' -Action $action -Trigger $trigger -Settings $settings -Description 'Private persistent candidate lookup; no paid API' 
```

This uses the current user's task context; configure Task Scheduler's account/logon and power settings locally if it must run while logged out. Review permissions before enabling it. If the named task already exists, inspect it rather than force replacement. To disable it: `Disable-ScheduledTask -TaskName 'RallybookBadmintonFreeWorker'`. Keep the existing SQLite ledger.

The local computer must be available and the repository/approved archive kept current. This task does not install itself. It cannot run while the host is powered off. Existing hourly website updates are not modified.

## Health report

The worker produces an atomically replaced local aggregate JSON: UTC check time, input readiness, eligible IDs, queue counters, reserved requests, cooldown/backoff state and candidate profile counts when available. Missing or invalid archive blocks network work even with a previously populated queue. Empty source is a normal waiting state; invalid inputs/missing database return nonzero. The shared persistent cap is two reservations per UTC day, at least one hour apart, at most one request per invocation. A reservation is not proof of a successful API response. Candidate fields remain private, not verified official identities; photos are not published. Use only one durable database and one scheduled worker. No new API subscriptions. CI uses synthetic inputs; Windows task registration must be verified on the intended host.
