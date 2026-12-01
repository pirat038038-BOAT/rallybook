# Same-site private workspaces (deployment contract)

Keep the existing sports site and hourly GitHub data workflow unchanged. The owner requested separate pages under the same website, not an overlay on sports.

- /workspace/finance — original project-linked income/expense module, not the full personal-finance ledger.
- /workspace/timeline — restored project planning, Gantt, baselines, forecast and CPM.
- /workspace/research — restored sports research RC, with its own SQLite database; not synchronized to the current live sports feed.
- /workspace/health — public non-sensitive route contract only.

The separately delivered deployment package restores runtime source from the supplied V8.4.53.6 archive, with a prefix adapter. The GitHub PR only adds an optional hub link checker; it does not install the Python backend or publish the package. Install the server on a trusted persistent Python/SQLite host; configure the existing authorized HTTPS host to reverse-proxy /workspace and /workspace/* to the backend, preserving path, Host and Origin. Current Sites static data publishing is not a Python deployment method. If the existing host cannot support those routes, do not claim same-origin deployment or change domains without owner approval.

Keep the database, accounts, source archives, credentials and backups outside dist/ and all public assets. Create the first user interactively on the backend. Disable duplicate provider polling. Verify secure cookies, authenticated and anonymous access, origin checks, member isolation, session binding, backups, real browser flows and routes before production. Same-origin sports JS and private apps must all be trusted; cookie Path is not a security isolation boundary. Prefer isolated origins if the owner later permits them. The hub exposes the links only after an exact health contract response; that check is not an authentication or security audit.

Missing from the four original archives: full standalone Personal Finance ledger and complete My Bet module; original master backup explicitly identifies these gaps. Retain all archives privately. Do not overwrite current Main or restore migration/test SQLite fixtures as user data.
