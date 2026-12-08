# Guarded Parse diagnostic worker

This optional private-host runner wires the persistent reservation helper to the calendar and ranking diagnostic probes. It does not publish data, import rankings, install a scheduler or access GitHub Secrets from a local machine. Configure PARSE_API_KEY securely in the local process environment separately; never enter it into command arguments, repository files, or reports.

On a trusted Windows host, with the repository checked out and a private existing directory outside the repository:

```powershell
$script = 'C:\Rallybook\rallybook\scripts\badminton-parse-local-worker.py'
$db = 'C:\RallybookPrivate\parse-ledger.sqlite'
$report = 'C:\RallybookPrivate\parse-health.json'
# Initialize once, never delete/reset the ledger to bypass quotas.
python $script --db $db --initialize
# Explicit one-shot diagnostic only; costs up to one or two listed credits.
python $script --db $db --report $report --operation calendar --year 2026 --live
# Optional separate run, after reviewing the calendar result and account balance:
python $script --db $db --report $report --operation ranking --live
```

The local ledger reserves credits before network I/O and does not refund failures. Limit 160 attempted weighted credits per UTC calendar month and four requests in a rolling minute. GitHub manual diagnostics and other applications are outside this ledger; avoid concurrent use and check the provider balance and actual reset policy. Aggregate reports only; no verified ranking week, live fixture data, global coverage or publication permission established. Keep both paths private and use a single durable ledger. A local API key, authorized live test and host setup are still needed; the offline self-test uses no network.

## Optional due-only mode

Append `--due-only` to a live local command to reserve an attempt no more frequently than every 24 hours per calendar year or every 7 days for rankings. The next eligible time is persisted atomically in the same SQLite transaction as the credit reservation, including when the actual request fails. Reopening the worker does not reset it. A not-due result is a normal zero-request exit and exposes nextEligibleAt. This is a conservative attempt interval, not a guarantee of a successful refresh or official ranking publication date. The additive schema migration needs no database reset. Existing manual commands without --due-only remain quota-limited but do not share the due interval. Use the due-only mode consistently for scheduled tasks; GitHub manual diagnostics remain separate. No schedule has been installed, no production data changes, and no live key verification.
