# V1.5 — Public crypto price collector (local only)

The account vault remains on localhost with `connect-src 'none'`. The independent collector queries **only** a fixed public list of ten CoinGecko IDs and THB/USD/EUR, never holdings, account IDs, wallet addresses, or vault files. Do not publish the cache, API key or private vault to this public repository.

## Setup on Windows

1. Install Node.js 20 or later and obtain a CoinGecko Demo API key from the provider's developer dashboard. Store it locally as the environment variable `COINGECKO_DEMO_API_KEY`. Never put it in code or a commit.
2. In a directory outside the repository, set `RALLYBOOK_PUBLIC_PRICE_DIR` to a dedicated absolute folder containing public market data only.
3. Run `node C:\path\to\rallybook\scripts\update-public-crypto-prices.cjs` from PowerShell. The script makes one batched request and writes `crypto-market.json` in the dedicated folder. Failed requests leave the previous file intact.
4. To collect hourly, configure Windows Task Scheduler to run this same command once an hour with the same local environment and working directory; disable parallel instances. This is opt-in, not a configured or running task. The machine must be awake. Approximately 720–744 requests per month for a successful hourly schedule; confirm your current plan quota and other usage on the provider dashboard.
5. Unlock the local vault, open Crypto Market Price & History, import that JSON, review the counts and confirm. Select a crypto account and explicitly map its CoinGecko ID. Never upload the private vault to the collector.
6. For manual prices, continue entering price, quote and price date in the account editor. A manual price on the same day takes precedence. For the historical portfolio chart, only dates with complete same-day prices appear. No prices are invented for missing days.

## Limits
- Collector keeps the latest observed price per coin/currency/Thailand calendar day for 365 days, not hourly ticks or historical backfill. The vault can import up to 12,000 daily points, subject to browser storage limits; no automatic pruning in the vault yet.
- Provider timestamps and collection timestamps are distinct; a timestamp older than 60 minutes is flagged in the market view. Same-day data may still be stale; no live execution or trade recommendations.
- One request per run; no verified account-specific credit balance. No FX conversion, exchange catalog, or direct vault auto-sync.
- Data source: CoinGecko (https://www.coingecko.com/). See provider's current Demo API documentation and terms before use.
- Tests: `node scripts/test-account-database.cjs` and `node scripts/test-public-crypto-prices.cjs`. Synthetic data only pending browser/security review.
