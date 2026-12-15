# Tennis external watchdog

Optional read-only monitoring outside GitHub Actions, on an existing Windows PC or server. Requires Python 3.9+ and network access, no GitHub token or sports API key. It does not resume paused ChatGPT automations, create a hosting account or dispatch a data refresh.

## Test

From the local Rallybook repository:

```powershell
py -3 scripts/tennis-external-watchdog.py --self-test
py -3 scripts/tennis-external-watchdog.py --verify-snapshot --log tennis-watchdog.jsonl
```

With --verify-snapshot, the watchdog also downloads today's compressed match file, checks date, row and tournament counts, and player/event references, then rechecks the index to avoid mixing releases. It does not validate all source fields or browser rendering.

Exit 0 = fresh; 2 = stale/invalid evidence; 3 = endpoint or log unavailable. Coverage is the count of priced fixtures, not proof of current bookmaker quotes.

## Optional Windows Task Scheduler

Create a daily task repeating every hour indefinitely. Set the action to the full path of Python, with arguments `"C:\path\to\rallybook\scripts\tennis-external-watchdog.py" --log "C:\path\to\rallybook\tennis-watchdog.jsonl"`. Replace the example paths with actual local paths. Set Start in to the repository directory, choose Do not start a new instance, and set a five-minute execution limit. Run once and inspect Last Run Result and the local log before enabling. Keep the PC awake and online; rotate local logs as needed.

This commit does not install or enable an external schedule. A sleeping or powered-off PC cannot monitor 24 hours.

## Incident response

Check the existing hourly workflow and public monitor. Do not start another refresh while one is active. When appropriate, use the existing manual workflow dispatch with hourly for stale source data or publish_only for validated recent saved data not yet published. Recheck the public index afterwards.

An independent read-only check detects missing updates but does not guarantee recovery, send notifications, or provide a 60-minute SLA.
