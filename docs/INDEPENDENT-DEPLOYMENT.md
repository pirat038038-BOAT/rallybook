# Rallybook Sports — independent hosting migration
Preparation only; not deployed and no Cloudflare credentials created.

Private repository pirat038038-BOAT/rallybook, main, remains source of truth. Cloudflare Workers Static Assets hosts tracked public files with read-only /api/data aliases. No ChatGPT/Work runtime and no public write API. Existing legacy site remains unchanged until cutover. R2 is a later archive migration, not needed initially. Current inventory ~15.8k files/~271 MB fits the free 20,000-file / 25 MiB per-file limits; the guard refuses growth past the limit, never prunes history. One hidden temporary file is excluded. GitHub Actions minutes and Worker request quotas apply; no paid upgrade is automatic.

## Owner setup (do not share credentials in chat)
1. In Cloudflare enable Workers & Pages and a workers.dev subdomain. Create a narrowly scoped API token for Workers Scripts edit in your account (account read if Wrangler requires it).
2. In GitHub Settings > Secrets and variables > Actions > Secrets, add CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID.
3. Under Variables add RALLYBOOK_SITE_URL = https://rallybook-sports.<actual-subdomain>.workers.dev. Do not set RALLYBOOK_DEPLOY_TARGET yet.
4. After merging this PR, manually run Rallybook independent website deploy on main. No provider requests. The workflow tests and deploys public assets, checks actual release identity and representative hashes. Inspect the URL and Actions result.
5. Verify real browser navigation, match/odds pages, rankings, In-Play and exports. Favorites stored in the old origin's browser storage are not migrated automatically.
6. Only after successful verification set RALLYBOOK_DEPLOY_TARGET=cloudflare. The existing hourly workflow (17 * * * * UTC) then commits verified data and deploys the independent site instead of publishing legacy. Code pushes to listed UI/deployment paths also deploy. Both workflows share concurrency group. Do not add a second provider schedule, Cloudflare Git Builds or ChatGPT/Work updater.
7. Run hourly once manually and confirm a later scheduled run. /api/updates/status displays the served commit and actual source timestamp; not a real-time feed.
8. Custom domain later: configure Cloudflare and update origin validation in a reviewed change. No domain purchased here.

## Rollback and limitations
Unset target or set legacy to suspend future independent automatic deployment; does not remove new site. Cloudflare deployment history can restore prior versions after checking source date. A failed post-deploy readback is an alarm, not automatic rollback. GitHub history retained. The independent build validates staging and samples public bytes, not every remote file; real credentials and browser verification remain required. No automatic R2 migration or paid upgrade. The legacy publishing script still rejects changed HTML; the independent build publishes HTML with its code/data. Keep repository private and honor provider publication rights.
