# Guarded Parse diagnostic worker

This optional private-host runner wires the persistent reservation helper to the calendar and ranking diagnostic probes. It does not publish data, import rankings, install a scheduler or access GitHub Secrets from a local machine. Configure PARSE_API_KEY securely in the local process environment separately; never enter it into command arguments, repository files, or reports.

On a trusted Windows host, with the repository checked out and a private existing directory outside the repository:

```powershell
$script = 'C:\Rallybook\rallybook\scripts\badminton-parse-local-worker.py'
$db = 'C:\RallybookPrivate\parse-ledger.sqlite'
$report = 'C:\RallybookPrivate\parse-health.json'
# Initialize once, never delete/reset the ledger to bypass quotas.
python $script --db $db --initialize
# Inspect existing local ledger without consuming credits or requiring an API key.
python $script --db $db --status
# Explicit one-shot diagnostic only; costs up to one or two listed credits.
python $script --db $db --report $report --operation calendar --year 2026 --live
# Optional separate run, after reviewing the calendar result and account balance:
python $script --db $db --report $report --operation ranking --live
```

The local ledger reserves credits before network I/O and does not refund failures. Limit 160 attempted weighted credits per UTC calendar month and four requests in a rolling minute. GitHub manual diagnostics and other applications are outside this ledger; avoid concurrent use and check the provider balance and actual reset policy. Aggregate reports only; no verified ranking week, live fixture data, global coverage or publication permission established. Keep both paths private and use a single durable ledger. A local API key, authorized live test and host setup are still needed; the offline self-test uses no network.

The `--status` snapshot shows locally reserved weighted credits, remaining budget, rolling-minute usage, clock regression and per-endpoint allowance at the time of inspection. It neither reserves nor guarantees credits; the next request must still reserve atomically. The displayed UTC month rollover is the local ledger boundary, not a verified provider billing reset. Missing or invalid ledgers fail closed.

Each `endpointStatus` now includes `allowed`, `reason` and `earliestLocalRetryUTC`. A minute-budget block reports the first locally eligible instant; a monthly-budget block reports the later of pacing and the next UTC ledger month. Clock regression reports no safe retry timestamp. These timestamps assume no further reservations and are not an API-provider retry guarantee. A remaining credit of one can permit calendar diagnostics while blocking the two-credit rankings endpoint. Status inspection itself makes no request and never creates a missing ledger.

The live diagnostic report now includes a `recoveryPlan` recommendation. Authentication/access failures require credential or permission review; a provider 429 requires provider quota verification before retrying; local budget blocks require `--status`; ledger failures require restoring access to the existing ledger (never resetting it). Connection/JSON failures, request failures and HTTP 5xx receive a conservative 30-minute review-before-retry recommendation. Other HTTP errors and unexpected responses require review. This is advisory only: no sleeping, automatic retries, scheduling, account reset, data imports or publication are enabled. Every subsequent live attempt still requires explicit authorization and an atomic quota reservation.

### Persistent provider holds

After updating the checkout, run `python $script --db $db --initialize` on the existing private ledger to add the provider-hold table without deleting reservations. A 401, 403 or 429 now blocks subsequent local reservations across both operations until the operator verifies provider access or balance and explicitly runs `python $script --db $db --clear-provider-hold`. This does not reset or refund credits. Transient connection/JSON failures and HTTP 5xx impose a 30-minute local hold, after which a separately invoked operation can reserve normally if budget permits. `--status` exposes the hold and retry eligibility without using credits. An indefinite hold survives month rollover; external GitHub manual probes, older workers and already in-flight requests are not controlled by this local hold. Use a single worker and ledger. If hold persistence fails, the report flags a storage problem; stop live requests until the ledger is repaired. No scheduler, fallback provider, official-data ingestion or publication is activated by this change.
