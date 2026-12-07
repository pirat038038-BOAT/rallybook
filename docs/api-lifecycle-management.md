# API lifecycle and fallback (five main sports)

The existing hourly collectors continue independently. This change is a policy
layer that disables individual account credentials before the main refresh,
rather than replacing the verified source pipeline. It does not grant access
or change existing publication approvals. Independent private checks still
enforce their own entitlement requirements. Existing historical retention rules
are unchanged.

## Administrator configuration

Create an Actions **repository variable** (not a Secret) named
`RALLYBOOK_API_LIFECYCLE_JSON` at Settings → Secrets and variables → Actions →
Variables. Use confirmed subscription dates, not a guessed trial start.
All dates are timezone-aware ISO 8601 timestamps. Expiry is exclusive:
requests are disabled from the first refresh at or after the timestamp.

Example only (replace these illustrative dates with the provider's actual dates):

```json
{
  "sportradar_badminton": {
    "plan": "trial",
    "enabled": true,
    "startsAt": "2026-12-05T15:00:00+07:00",
    "expiresAt": "2027-01-04T15:00:00+07:00"
  },
  "sportsapi_badminton": {
    "plan": "unknown",
    "enabled": true
  }
}
```

Supported account IDs: sportradar_badminton, sportsapi_badminton, badmintonapi,
api_sports (shared by football, basketball and volleyball), football_data,
volleyballapi, tennis_rapidapi, moviodds, sportapi_ai. Fields are optional except
that a trial requires a confirmed expiry for activation. An unconfigured
existing account retains its previous eligibility; a malformed configuration
fails closed for managed accounts, leaving independent sources unchanged.
A paid plan label does not purchase or activate a subscription.

Sportradar remains a one-request manual evaluation on reviewed main in a private
repository only, and is never a production source. An unknown expiry blocks
its trial check. After expiry it makes no new request through this workflow.
Do not change the repository visibility just to bypass source rights.

## Dashboard

Open `api-management.html` from the monitoring hub. The existing hourly
refresh writes `api-management.json` after successful snapshot verification.
It shows the recorded policy, days remaining, warnings at 7/3/1 days, latest
dated source reports where available, and five-sport existing fallback lists.
Quota counters use local safety limits, not authoritative provider balances.
The two badminton ledgers count UTC-day attempts. MoviOdds and SportAPI.ai
show reserved calls for UTC day/month/hour; Tennis RapidAPI shows rolling 24h
and 1h reservations when its ledger exists. A reservation is not proof of
successful data retrieval. Missing/invalid ledgers stay unknown, and the
remaining balance never goes below zero. Other balances remain unknown. Warning
badges are in-page only, not push/email notifications.

Expiry or disabled state suppresses future requests through the integrated
hourly, Tennis RapidAPI collector and Sportradar manual paths. Existing
provider-specific cooldowns, 401/403/429 handling, quotas, publication gates
and independently scheduled collectors remain unchanged; other diagnostic
workflows are not claimed to be centrally gated. No additional schedule,
automatic paid renewal or data licensing change. Availability and coverage
after a source stops are not guaranteed.

## Source snapshot history

The dashboard retains at most seven days and 168 distinct dated board snapshots per sport. The original source snapshot timestamp, not the dashboard generation timestamp, determines the sample and Bangkok board date. Repeated snapshots are not new observations. Only allowlisted provider names and status codes are retained. The summary separates all-ok, all-failed, partial or mixed, and deferred or unconfigured snapshots. This is neither a count of actual network requests nor an uptime or world coverage measurement. Tennis now uses the TennisExplorer listing evidence from its own reconciliation report, bound to the exact daily index attempt and the dated source page. All accepted listing rows count as ok; fewer accepted than raw rows counts as partial; a failed or invalid listing counts as failed. The source-page date is not the Bangkok fixture date, and the sample does not certify match, price, or detail coverage. Other tennis providers remain unmeasured unless comparable source reports exist. History begins when the new report is generated and does not backfill unseen observations.

## Source recovery monitor

Within the retained seven-day history, an all-failed snapshot opens a failure episode. Repeated failures do not start another episode. Only a subsequent all-ok snapshot of the same sport and provider closes it. Partial, mixed, deferred, unconfigured or missing reports do not establish recovery. The monitor shows the latest observed failure, recovery and success, counts episodes and observed recoveries, and flags observations more than two hours old as of report generation. The dashboard can filter by sport and show only sources needing attention. These counts are bounded by retained evidence and do not measure outage duration, actual API calls, or uptime. No network retries or automatic reactivation are introduced.

## Daily source performance chart

The dashboard compares observed source snapshot statuses by sport, provider, and Bangkok calendar date over the latest seven calendar dates. Each stacked bar uses the four mutually exclusive counts (all-ok, partial/mixed, all-failed, deferred/unconfigured) divided by the observed sample total for that date. Missing dates are omitted, not assigned zero or success. Exact counts and all-ok share accompany the bars; selectors filter sport and provider. This measures the composition of retained source observations, not API uptime, individual HTTP requests, or worldwide fixture/price coverage. No additional requests or schedules are introduced.

## Observed source coverage comparison

Compare the dated source reports by sport, provider and explicit feed scope. The number of accepted rows is not a distinct match union across providers or ESPN feeds. Only ESPN observed event counts and validated TennisExplorer raw listing counts are used as acceptance denominators. The advertised total of a provider, the archive match count, or a different date is not substituted. Failed and deferred requests have unknown accepted counts, while an observed successful empty board can report zero. A zero denominator has no percentage. Conflicting duplicate scope reports are shown as conflicting, not summed. This does not measure worldwide fixture or odds coverage. No new requests are required.

## Monthly quota pacing

For MoviOdds and SportAPI.ai only, use the existing verified UTC monthly and daily reservation counts to compute remaining monthly allowance per remaining fractional UTC day. The linear scenario extrapolates the observed month-to-date average only after the first 24 hours; the maximum daily-cap scenario adds the remaining allowance for the current UTC day and the full daily cap for each subsequent day. Both are hypothetical, not predictions, provider balances or charges. The actual monthly cap and existing authorization and cooldown rules remain enforced. Unknown or inconsistent counts remain unknown. No new API requests, paid plan, or quota changes.

## Actionable API alerts

The dashboard lists current actionable observations from the most recent management report: invalid lifecycle policy, expired or approaching expiry, unconfirmed trial expiry, provider cooldowns, daily/monthly/rolling-24-hour local quota at or above 80%, unresolved source failures and stale source observations. A payment-required cooldown is critical; the redundant unresolved SportsAPI failure is suppressed while that cooldown is known. Routine hourly reservation limits do not create alerts. A disabled or not-started account does not generate an approaching-expiry alert. Stable alert IDs deduplicate issues within a report; they do not establish acknowledgement, delivery or persistent notification history. No email, push, new network calls, schedules or automatic subscription changes are introduced. The absence of an alert is not evidence that every provider is healthy.

## Source Health Score

The historical evidence score is 100 times all-ok snapshots divided by evaluated snapshots, using the existing retained seven-day source history. Snapshots containing only deferred/unconfigured states are excluded; partial/mixed and failed snapshots count as evaluated but not all-ok. Require at least five evaluated snapshots spanning at least two Bangkok calendar dates; otherwise score is unknown. Show counts and the most recent evidence status separately. A known SportsAPI badminton account restriction or cooldown takes precedence over its current evidence status. The score is descriptive, not an API uptime guarantee, worldwide coverage percentage, provider ranking for automatic selection, or authority to make requests. No new requests, schedules or changes to authorization are introduced.

## Source priority review

For the five sports, order existing candidate sources for administrator review by current evidence class: nonempty observed, partial evidence, observed empty, unverified, unresolved failure, restricted. A nonempty observation needs an accepted positive count in a current Bangkok-day scope no older than two hours plus an all-ok latest report. An empty successful board does not establish fixture availability. Exact managed badminton account restrictions, cooldown and exhausted local quota take precedence. Unknown or unmeasured sources remain visible. Within a class retain the configured candidate order; health score is context only, not a comparison of incompatible feed sizes. This is a read-only review order, not an automatic failover switch, new request schedule, coverage promise or permission grant.

## Hourly stage-boundary lifecycle enforcement

The hourly orchestration applies the lifecycle policy at job start and again immediately before each child process, including between reservation and collection stages. Accounts blocked at job start cannot be reactivated during that job; if their start time arrives they remain deferred until the next refresh. The final management report reevaluates the effective lifecycle state at report generation. This removes expired credentials from later children even when the job began before expiry; it does not interrupt a child already running or guarantee enforcement at every individual HTTP request. Existing adapters, authorization and quota gates, independent workflows and schedules are unchanged. No new calls or subscriptions are introduced.

## Request-boundary lifecycle enforcement

In addition to the orchestrator stage guard, SportsAPI Badminton and Badminton API check the current policy immediately before their network request or local reservation. MoviOdds checks before reservation and each reserved sport download; API-Football checks before reservation and again after its inter-call delay. A blocked request does not consume a new reservation. Already committed reservations are not refunded or reused. The existing source authorization, quota, ticket and cooldown gates remain unchanged. This does not interrupt an in-flight HTTP request, or cover independent adapters not listed here. No paid plan or new network calls are introduced.

The SportAPI.ai fixture collector also checks lifecycle before reservation, each fixture download and optional standings request. Football-Data.org checks lifecycle before the match-feed and standings attempts are reserved, including after the first feed has completed. Expiry reported by the adapter does not create a new quota attempt. Existing publication-disabled cache clearing and retention rules are unchanged; the guard does not grant permission to retain or publish data. Already running HTTP requests are not interrupted.

## Automatic dated source recovery queue

The normal multi-sport refresh now retains unresolved dated ESPN, Scores24 and Betapilive scope observations keyed by sport, provider, exact feed and Bangkok board date. An all-ok report for that exact scope removes it; partial, failed, deferred and mixed reports retain it, and an absent report never implies recovery. Retain up to seven days in the past, the existing supported future horizons (football 120 days, badminton 14, basketball/volleyball 7) and up to 14 days from first observation. Reorder at most one already scheduled dated job after the current-day, next-day and undated work; use oldest promotion time to rotate. A pending date outside the current job window remains diagnostic, not an extra request. Preserve existing date rotation, source backoff, quotas, deadlines and publication rights. This is feed-level self-healing, not proof of match-level completeness, automatic identity repair or a new historical backfill schedule. Tennis and optional private API collectors keep their existing independent recovery logic. The dashboard displays pending scopes and their observation/promotion times; the first new report is required before it has values.
