# Tennis Daily: quota-protected in-play set scores

Fixture publication still takes precedence: up to two pages per refresh and
the existing 38-minute reuse gate. On push or scheduled runs, if a collected fixture is potentially
in progress, the collector can read one FREE live slate page (up to 200)
after rechecking /usage. The collector caps data requests at four per run
and 96 per provider day. It protects 78 fixture reads by default. A fresh
UTC usage receipt matching the current day, calls and errors in the final
history bucket lets it budget two pages per remaining 38-minute window
plus two spare attempts. A clock alone never replenishes quota.

A missing native qualifying draw can share the run with an individual
settlement or live check. The collector checks one upcoming page for
Bangkok today and tomorrow and reuses it for ranking enrichment. If a
subsequent read fails it keeps the successful page. The next eligible
automatic run recomputes both dates. There are no per-player requests,
immediate retries or automatic history samples.
Manual and heartbeat dispatch stay fixtures-only. Budget denials, errors, and unmatched rows still publish verified fixtures.

An in-play snapshot is eligible only when the match's own supplier ID, both
ordered player IDs, singles, gender, title, and scheduled instant agree.
A live score withdrawn, withheld, stale, or older than 120 seconds at
collection is not published. The UI labels it with source observation time
in Bangkok and explicitly says it is not a final result. The sidecar only
carries normalized game and set counts, never raw API records, prices,
inferred winners, or mappings to TennisExplorer IDs.

Coverage is limited to the fixture pages and the first live page. Odds and broad final-result coverage require separately verified permitted feeds.

## Limited final-result confirmation

An automatic refresh may spend one additional quota-protected FREE match-detail
read for a Bangkok-today completed singles fixture. It uses the same fixture
reserve. Manual and heartbeat dispatches cannot start these calls.
Only a completed settlement with matching tournament, kickoff, draw and ordered
native player IDs and a consistent explicit winner, result version, and set
scores can populate the final result. Prior confirmed entries are reused only
when that exact fixture remains completed and bound to the same identity.
This is not a full results feed, uses no monthly history trials, and does not
automatically recheck previously confirmed versions for later corrections.

The Fixture schema does not promise a `draw` property. Missing draw on a
candidate does not prove singles or block the bounded read. The live slate or
match detail must explicitly identify singles, with exact source/player IDs,
kickoff, gender and tournament as before. A rejected result logs only a
fixed reason code, not provider payloads or credentials.
