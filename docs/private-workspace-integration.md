# Rallybook Workspace integration / 2026-12-01

This phase connects navigation, not databases. Existing sports data remains on its hourly GitHub pipeline. Finance and Project Timeline are not yet installed in this repository. The earlier Library release archives could be located but not copied into this environment, so this change deliberately does not reconstruct or replace them.

## Restore the existing private modules

1. Download the original archives from Library: Rallybook_Master_Project_Backup_20261127_R3.zip, Rallybook_Sports_V8.4.53.6_Elo_Dynamic_Strength_RC.zip, Rallybook_Sports_V8.4.31_Financial_Integration_RC.zip, and Rallybook_Sports_V8.4.39_Advanced_Dependency_RC.zip. Inspect each archive and its release notes; do not blindly overlay one archive on another or on main.
2. In a separate private working directory/repository, inventory existing finance, planning and timeline source, server routes, migrations and tests. Restore the latest compatible modules, preserving user IDs, currency precision, transaction history, project dependencies and baselines. Back up existing databases and perform migration on a copy first.
3. Serve the restored modules from an authenticated private HTTPS application. Check access control at every server route and record, not just the UI. Store API keys server-side. No actual accounts, transaction exports, financial snapshots, project records, SQLite databases, session tokens or secrets may be added to dist/ or any publicly served asset. Do not send these to the sports publishing workflow.
4. After testing sign-in, unauthenticated denial, backup/restore, financial reconciliation and timeline calculations, open the Rallybook Workspace panel in the existing sports hub, and enter the finance and timeline login URLs. These are browser-local links only. The launcher does not authenticate or assert that the destination is secure.
5. Native HTML changes require separate publication to the original Sites project. The existing hub.js loads workspace-connect.js as an independently publishable JS asset. Do not bypass the existing publisher's verified readback or HTML safeguards. Check real browser navigation after publication.

## Deployment boundary

The integration is not a production finance backend or a unified data migration. Use only private or synthetic test data for integration testing. Preserve the hourly five-sport workflow. Keep original archives until migration and reconciliation have been verified.
