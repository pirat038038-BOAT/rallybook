# Local Vault Gate — V1.9.1

Experimental optional local owner login. Keep the current encrypted vault and its browser storage origin. Do not deploy this HTTP server publicly or expose port 8767 to another computer. Use synthetic data until browser/security tests pass.

## Start

1. Install a supported Node.js LTS. Download the branch with `scripts/local-vault-gate.cjs` and `dist/account-database.html` in their existing relative locations.
2. Stop the previous Python static server on port 8767. In the repository folder run `node scripts/local-vault-gate.cjs`.
3. Open `http://127.0.0.1:8767/login` in the same browser profile as the existing vault. Enter the temporary access code printed in the terminal. Do not share it or save it in GitHub. Enter the separate Master Password on the vault page.
4. Session expires after 15 minutes by default, independently of vault timeout settings. Client checks the session every 15 seconds while unlocked and before sensitive writes/unlock/restore. Server restart revokes all sessions. Locking the vault alone does not revoke server login; use the server logout button to revoke the session.

## Boundaries

- Single local owner, not SSO or server-side multi-user RBAC. Server serves only the login, protected vault HTML, session and audit endpoints, plus public minimal health. No personal records or passwords transmitted to the server, no vault storage migration, no bank integration. Audit is transient RAM, up to 200 events, not a durable compliance log.
- HTTP loopback assumes a trusted operating system, browser and local processes. Cookies are not port-isolated; other services on the same loopback host must also be trusted. This does not protect against a local administrator or malicious scripts/processes. The temporary access code is distinct from the vault Master Password. No production or Internet security claim.
- Legacy static HTML mode remains available for compatibility and does not enforce server login. Server login does not control separately served copies, already downloaded data, or browser storage. Master Password remains required; no guest mode for sensitive records.
- Run `node scripts/test-local-vault-gate.cjs` for the HTTP test and `node scripts/test-account-database.cjs` for the vault logic. Browser, WebCrypto, local multi-tab behavior and threat model review are required before real-data use.

## V1.9.1 Owner Session Control

After server login and vault unlock, open Universal Access Center, then inspect active server sessions or revoke every other session. The list contains only current/not-current, issue time and expiry; it never returns session tokens. Revocation is immediate on the server; a previously unlocked client detects it on the next successful check (poll normally every 15 seconds, or before a write). It cannot erase already disclosed or downloaded data. Tabs sharing the current cookie are the same session, not separate users.

Optional launch-only policies: `RALLYBOOK_SESSION_MINUTES` (5, 15, 30; default 15), `RALLYBOOK_MAX_SESSIONS` (1, 2, 4, 8; default 8). Invalid values reject startup. When the cap is reached the oldest session is evicted. On Windows PowerShell, for example:

```powershell
$env:RALLYBOOK_SESSION_MINUTES = '5'
$env:RALLYBOOK_MAX_SESSIONS = '2'
node scripts/local-vault-gate.cjs
```

Only the Owner role is implemented. No-login access is limited to the login page and minimal health endpoint in server mode. The server authenticates access to the HTML/session/audit endpoints, not individual vault records or client-side actions. A future multi-user implementation requires separated vaults or a redesigned authenticated data service; a client-side role toggle cannot securely restrict data already decrypted in the browser. Legacy local static mode remains an explicit compatibility option, not an authenticated server mode.
