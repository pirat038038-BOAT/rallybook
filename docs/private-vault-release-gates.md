# Private vault V1.9.0 — security and integration release gates

Use synthetic data only until the applicable gates are verified. A successful regression suite is not a penetration test or production authorization.

| Gate | Verification |
| --- | --- |
| Pure logic | node scripts/test-account-database.cjs |
| Actual Node WebCrypto | node scripts/test-private-vault-crypto.cjs |
| Actual HTTP loopback | node scripts/test-local-vault-gate.cjs |
| CI | Private vault regression, read-only repository access; no deployment |
| Browser | Manual unlock, auto-lock, reveal clearing, logout, session expiry, import, backup verify/restore; check console and storage |
| Concurrency | Two tabs, stale write, hidden tab, server restart; verify no unintended overwrite. Storage checks are not atomic cross-tab locks. |
| Migration | Test a copied encrypted legacy vault; compare record counts and relationships, retain original backup |
| Threat model | Trusted local OS/browser/processes, no public HTTP server, no credential reuse, no real password/OTP/API key in registry |

V1.9.0 checks the vault lifetime before committing saves and restores, rejects an encrypted envelope that would exceed the 20 MiB restore limit, and locks after a failed unlock render. Actual browser storage quotas may be lower. The server session and master password remain separate; no remote SSO/RBAC.

## Manual acceptance cases

1. Start the optional local owner gate; confirm unauthorized access redirects to login and audit/session requests are denied.
2. Unlock with synthetic data, add an email and website relationship, save and reload.
3. Hide the tab, wait for idle/max-session timeout, and expire the server session; verify the workspace is hidden and writes rejected.
4. Open a separate tab with an old snapshot; test conflicting updates and document any lost-write race.
5. Export encrypted backup; verify wrong password, truncated/corrupt ciphertext and unsupported versions fail. Verify-only must not replace personal records. Restore a valid copied backup only after confirming the pre-restore backup exists.
6. Verify transaction balances, payment reconciliation, CAPA history and relationship counts before/after.
7. Check browser storage usage/quota, lock clearing, masked/revealed fields, CSV formula handling and 10,000-row pagination.

Do not merge/deploy on the basis of a queued CI run. Record results and outstanding defects. The existing sports CI is separate; investigate its failures without altering unrelated sports data.
