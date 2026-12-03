# Sports Research Foundation V8.4.54

Public read-only companion to the existing private Sports Research V8.4.53.7 at port 8766. Not a replacement. No login changes, research notebook, financial data or provider calls. 25 module navigation entries distinguish existing pages, RC and planned modules.

## Data contracts
- Tennis daily/index.json dates.matches and dates.priced; non-tennis sports-daily/index.json dates.matches and enrichment-health dates pricedMatches only if counts and source timestamps agree and enrichment is not older.
- Date filters include only indexed dates; missing dates are not zero. Snapshot coverage uses all indexed matches in selected dates only when every date has price evidence. This is not worldwide coverage or all markets.
- Fresh primary report is separate, uses today's Asia/Bangkok date and a report no older than 60 minutes; 1x2 football, moneyline otherwise. Not a fresh quote recheck. Research targets 90% tennis / 80% other are goals, not report thresholds.
- Existing Elo RC is not promoted; tennis identity adapter remains pending. No private database or session handling in public repository.

## Verify
Run node tests/sports-research-foundation.cjs and node --check dist/sports-research-ui.js. Run Python static server on localhost with dist as directory and open sports-research.html; then verify actual Sites source publication and hosted routes separately. GitHub commit is not proof of deployment.

Next: verify browser and source parity, then canonical tennis ID mapping, leakage-safe archive, and authenticated local RC integration. Do not upload private databases or credentials.
