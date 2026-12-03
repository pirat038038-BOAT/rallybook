# V1.5.4 — Public crypto price collector (local only)

The account vault remains on localhost with `connect-src 'none'`. The independent collector queries **only** a fixed public list of ten CoinGecko IDs and THB/USD/EUR, never holdings, account IDs, wallet addresses, or vault files. Do not publish the cache, API key or private vault to this public repository.

## Setup on Windows

1. Install Node.js 20 or later and obtain a CoinGecko Demo API key from the provider's developer dashboard. Store it locally as the environment variable `COINGECKO_DEMO_API_KEY`. Never put it in code or a commit.
2. In a directory outside the repository, set `RALLYBOOK_PUBLIC_PRICE_DIR` to a dedicated absolute folder containing public market data only.
3. Run `node C:\path\to\rallybook\scripts\update-public-crypto-prices.cjs` from PowerShell. The script makes one batched request normally (at most one retry on network or 5xx failure) and writes `crypto-market.json` in the dedicated folder. Failed requests leave the previous file intact.
4. To collect hourly, configure Windows Task Scheduler to run this same command once an hour with the same local environment and working directory; disable parallel instances. This is opt-in, not a configured or running task. The machine must be awake. Approximately 720–744 requests per month without retries; confirm your current plan quota and other usage on the provider dashboard.
5. Unlock the local vault, open Crypto Market Price & History, import that JSON, review the counts and confirm. Select a crypto account and explicitly map its CoinGecko ID. Never upload the private vault to the collector.
6. For manual prices, continue entering price, quote and price date in the account editor. A manual price on the same day takes precedence. For the historical portfolio chart, only dates with complete same-day prices appear. No prices are invented for missing days.

## Limits
- Collector keeps the latest observed price per coin/currency/Thailand calendar day for 365 days, not hourly ticks or historical backfill. The vault can import up to 12,000 daily points, subject to browser storage limits; no automatic pruning in the vault yet.
- Provider timestamps and collection timestamps are distinct; a timestamp older than 60 minutes is flagged in the market view. Same-day data may still be stale; no live execution or trade recommendations.
- One or two requests per run, counted locally before network access. No verified account-specific credit balance or direct vault auto-sync. The standalone collector does not fetch FX or exchange fees.
- Data source: CoinGecko (https://www.coingecko.com/). See provider's current Demo API documentation and terms before use.
- Tests: `node scripts/test-account-database.cjs` `node scripts/test-public-crypto-prices.cjs` and `node scripts/test-public-crypto-monitor.cjs`. Synthetic data only pending browser/security review.


## V1.5.4 — Local monitoring

- Optional environment variable `RALLYBOOK_PUBLIC_MONTHLY_LIMIT` (default 800). This is a conservative local request budget selected for the hourly schedule, **not** a claim about the provider plan. Set it below the available allocation after accounting for other clients and retries. Counters reset logically by UTC calendar month and survive restarts if the local status file is retained.
- `crypto-monitor.json` records attempts, last successful cache write, local monthly counters, cooldown and the most recent 200 completed run outcomes. A partial response can be a successful cache write; the report separately shows pair coverage and freshness. A crash can leave a counted attempt without a completed run entry.
- One retry after two seconds for network/5xx failures only; HTTP 429 sets a cooldown using valid Retry-After (fallback one hour). Authentication/other HTTP errors, invalid payloads and cache write errors do not retry. No raw response bodies or API keys in the monitor. A local budget or cooldown can block a request.
- The collector uses an exclusive lock file to avoid overlapping runs in the same directory. After abnormal termination, verify no collector process is running before manually removing `crypto-collector.lock`. Preserve the status JSON; do not delete it to reset usage.
- Run `node scripts/report-public-crypto-monitor.cjs` with the same environment and directory. Open generated `crypto-monitor.html` locally. It is a static snapshot, not a live website or background monitor, and contains no private vault data. Regenerate to refresh. The 30 expected pairs are classified fresh (≤60 minutes), stale, missing or future timestamp. Hourly next-run time is an estimate from the last attempted request, not a scheduler-confirmed time.
- No actual API call, configured Windows scheduled task, or provider quota verification was performed during development. Test with your own key locally, and keep the entire cache directory outside the repository.
