# Dynamic Menu Management (Phase 12)

The left-hand badminton navigation remains country → level → series → edition. Browser-local presentation settings can rename, order and hide any native node; hiding a parent hides its descendants. The original calendar, IDs, filters, match associations, breadcrumbs, dashboards and source labels are unchanged. Lower priority numbers appear first within siblings; ties preserve the original order. Edition overrides include the year. A temporary preview shows hidden nodes. Custom folders contain shortcuts to existing edition IDs and years, not new competitions; shortcuts respect the current season and filters, but are independent of native menu visibility. No source data is deleted.

Settings use versioned localStorage, with validated JSON import/export, reset and a session-only fallback if persistence is blocked. Imports replace the whole configuration only after confirmation. Limits: 500 overrides, 30 folders, 100 links per folder, 100-character labels, 1 MB import. Editor search displays up to 300 matching nodes; refine the query to locate others. Settings are not shared between browsers or users. No new API calls, database writes, authentication or server-side menu editing.

Regression: node scripts/check-badminton-league-center.cjs. Browser interaction and deployment require separate verification.
