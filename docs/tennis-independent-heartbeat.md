# Independent Tennis Daily wake-up

`rallybook-tennis-heartbeat` is a separate Cloudflare Worker with no public
route. Its ten-minute cron checks the public Bangkok daily fixture timestamp.
It reads the website's existing JSON release status through a same-account
Cloudflare Service Binding. The site builds the supplement timestamps from the
validated fixture files in that same release. The Cron does not decode gzip
responses, and it never treats a deployment timestamp as source freshness.
It does not hold the tennis provider key, read raw provider data, or publish
files. The existing GitHub Actions collector still carries all quota checks,
the 38-minute reuse gate and production readback.

## Enable dispatch

Deploy using **Tennis Daily independent heartbeat** in GitHub Actions.
The deploy uses the existing Cloudflare deployment credentials; the new Worker
is read-only until its own secret is configured.

1. In GitHub, create a *fine-grained* personal access token restricted to
   `pirat038038-BOAT/rallybook`, with repository **Actions: Read and write**
   and the default **Metadata: Read** only. Use a short expiration. Do not
   use a classic token or grant account-wide or Contents write access.
2. In Cloudflare Workers & Pages, select **rallybook-tennis-heartbeat**, open
   **Settings → Variables and Secrets**, and add it as an encrypted **Secret**
   named `GITHUB_TENNIS_ACTIONS_TOKEN`. Do not save it in GitHub source,
   browser JavaScript, screenshots or chat.
3. Confirm the next Cloudflare cron event in the Worker's logs. A
   `dispatch_accepted` log means GitHub accepted the wake-up, not that
   publication succeeded. Open the ensuing **Live Tennis API free collector**
   run and require successful Workers readback for the Bangkok dates. A green
   run that reused existing data is not proof of a new collection.

The cron waits until data is at least 40 minutes old (or a verified Bangkok
date rollover), refuses a burst while GitHub has an active collector or
during a 25-minute dispatch cooldown, and rechecks the public timestamp
before sending. It sends a fixed request for `main` fixtures only. It does
not retry a failed or uncertain dispatch on the same tick. If no sane public
baseline can be verified, it does not dispatch. Without a token, logs report
`stale_observe_only`; there is no GitHub write.

To return to read-only mode, remove the secret. To stop the timer, set the
Worker config's cron list to an empty array and redeploy the heartbeat Worker.
The public site's Worker and native GitHub scheduling are separate and
unchanged. Cloudflare Cron removes dependence on receiving GitHub schedule
events, but does not bypass GitHub Actions queue or deployment outages.

References: [Cloudflare Cron](https://developers.cloudflare.com/workers/configuration/cron-triggers/),
[Cloudflare encrypted secrets](https://developers.cloudflare.com/workers/configuration/secrets/),
[GitHub workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event).
