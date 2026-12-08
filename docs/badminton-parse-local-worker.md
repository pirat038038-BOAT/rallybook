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

## Read-only quota health

Run `python scripts/badminton-parse-health.py --db PATH_TO_EXISTING_PRIVATE_LEDGER` to inspect the local estimated monthly reserved credits, remaining allowance, endpoint attempt counts, rolling-minute activity, last reservation and per-scope next eligible time. This command does not need the API key, call any endpoint, initialize the ledger or reserve credits. It distinguishes missing/unreadable ledger, inconsistent ledger, clock regression and exhausted budget. A ready ledger does not mean the API is online or a request is currently due; reservations are not proof of a successful collection or provider billing. The report is not an account-wide usage report. Keep the ledger private. No automatic scheduler or publication changes.

## Diagnostic outcome and shared cooldown

The local worker records fixed outcome labels against existing reservations. Authentication/access errors pause all cooperating Parse endpoint reservations for 24 hours; HTTP 429 pauses them for six hours. These are conservative local intervals, not verified provider reset times. Existing due-only intervals still apply. No automatic retry and no credit refunds. Health distinguishes latest observed outcome from last successful diagnostic preview (not a verified official ranking or successful import). The cooldown is enforced once the outcome has been persisted; in-flight requests and other applications/manual GitHub probes are outside this protection. A crash or failed outcome write may leave a reservation without an outcome; review this before continuing. No raw data, secrets, schedule installation or live verification.

## Interrupted request recovery

New local worker reservations atomically register a guarded attempt. Further cooperating reservations are blocked while its outcome is unresolved for up to six hours from the reservation, even after a process restart. A recorded outcome releases the in-flight guard; any provider-specific cooldown and due interval still apply. After six hours an unresolved attempt stops blocking, but remains counted and is never refunded or treated as success. The read-only health report exposes unresolvedGuardedAttempts, unresolvedGuardActive and unresolvedGuardUntil. This protects new guarded local attempts only; earlier reservations and other applications are not tracked as in-flight. It is not an account-wide lock, and does not install a scheduler or prove API access.
