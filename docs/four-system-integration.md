# Rallybook four-system integration
The gateway is dist/rallybook-systems.html. It links to the existing Sports daily page and the authenticated local workspace R3.52 (Personal Finance, Project Finance, Timeline). It does not serve or migrate private data; the integrated workspace link redirects to the existing Timeline landing. The local release must already be running on port 8765. No cross-origin fetch, iframe, CORS changes, credentials or databases are added.
 
## Deployment gates
- Verify the three HTML files in the actual Sites source. Preserve existing data and hourly GitHub Actions. GitHub push alone is not proof of publication to the existing chatgpt.site domain (see README).
- Publish via the existing Sites project only if the owner has the publishing capability; verify root, daily-overview.html and rallybook-systems.html after publication.
- Full same-domain integration needs an authorized persistent Python runtime and TLS routing of /workspace/*, with per-user authentication, private SQLite storage, backups, CSRF checks and no caching. The R3.52 release includes example reverse proxy and service configuration, not an installed hosted service. Do not publish SQLite, credentials, member data, or finance exports to this public repository. Do not replace live Sports with the standalone Sports V8.4.53.7 RC: its Elo feature migration is separate and needs compatibility and actual-data validation.
- Until such a runtime exists, the local links are deliberately labelled local-only, not remote services.
