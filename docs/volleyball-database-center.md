# Volleyball Database Center — V2 query contract

Implemented on the Volleybox V2 draft branch:
- Read-only query functions for teams, people, competitions, seasons, matches,
  transfers and team rankings, with bounded pagination (1–200 records).
- Literal Unicode-normalized search, fixed SQL fragments and bound parameters.
- Entity-specific filters; matches support team ID, competition, season,
  gender, discipline, status and inclusive UTC date range.
- Match detail joins competition and team names and returns ordered set scores.
- Inventory counts local records and completed matches with any set data.
  Coverage percentage is null until an independent denominator exists; having
  any set data does not establish that a complete match score is valid.

Example (from repository root):

    PYTHONPATH=scripts python -c "import sqlite3; from volleybox_database_v2 import initialize; from volleyball_database_center import search; db=sqlite3.connect(':memory:'); initialize(db); print(search(db,'teams',filters={'gender':'W'}))"

Offline checks:

    python scripts/test-volleybox-database-v2.py
    python scripts/test-volleyball-database-center.py

These tests use synthetic data. The current branch has not executed them in
the development session; a local raw GitHub download failed DNS resolution.
The database center is not yet exposed as a web route or connected to the
existing production fixtures. Match dates are UTC; the future web layer must
convert Bangkok day boundaries explicitly rather than relabel UTC dates.

Provider scope verified 2026-12-08:
- https://volleybox.net/widgets documents JSON transfer display for men/women,
  1–20 records per request, optional league IDs, up to five-minute caching.
- https://volleybox.net/terms and https://volleybox.net/terms/upcoming
  (effective 2026-12-12) prohibit automated harvesting without permission.
- A direct JSON endpoint request through the available browsing tool did not
  return a payload. This does not establish that the endpoint itself is down.
- No Volleybox historical data has been imported, no scraping enabled and
  no new recurring request scheduled. Validate permissions and actual payload
  before adding live transfer display. Use separately authorized sources for
  durable database records.

Next: test, build web routes/UI, and implement source-permission checks and
reviewed identity reconciliation before any durable import.
