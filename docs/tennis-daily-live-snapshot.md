# Tennis Daily: quota-protected in-play set scores

Fixture publication still takes precedence: up to two pages per refresh and
the existing 38-minute reuse gate. On push or scheduled runs, if a collected fixture is potentially
in progress, the collector can read one FREE live slate page (up to 200)
after rechecking /usage. It will not spend the last 78 units below the local
96-call cap on enrichment. No per-match calls, retries, or history allowance.
Manual and heartbeat dispatch stay fixtures-only. Budget denials, errors, and unmatched rows still publish verified fixtures.

An in-play snapshot is eligible only when the match's own supplier ID, both
ordered player IDs, singles, gender, title, and scheduled instant agree.
A live score withdrawn, withheld, stale, or older than 120 seconds at
collection is not published. The UI labels it with source observation time
in Bangkok and explicitly says it is not a final result. The sidecar only
carries normalized game and set counts, never raw API records, prices,
inferred winners, or mappings to TennisExplorer IDs.

Coverage is limited to the fixture pages and the first live page. Final
scores, settled winners, and odds require separately verified permitted feeds.
