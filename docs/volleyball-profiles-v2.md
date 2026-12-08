# Volleyball Database V2.2 — Player and team profiles

Added `scripts/volleyball_profiles_v2.py` with:
- Player identity, nationality, position, observed roster history by season and
  competition, source and observation date; separately listed reported,
  confirmed or cancelled transfer history.
- Team identity, roster including coaches/staff, match history and source-specific
  ranking history. Optional season filter applies to roster and matches only.
- Conservative team win/loss summary: indoor BO5 and beach BO3 regulation totals
  only. Indoor BO3, missing, inconsistent and otherwise unsupported completed
  results remain unclassified. Win rate denominator is classified matches only.
- Pagination and validated numeric identifiers. No writes or network requests.

Individual appearances, points, attacks, blocks, aces, physical measurements and
individual rankings are not available in the current schema. Roster membership
must never be treated as match participation. No inferred individual statistics.

Run from the repository root:

    python scripts/test-volleybox-database-v2.py
    python scripts/test-volleyball-database-center.py
    python scripts/test-volleyball-profiles-v2.py

Tests added, not executed in this session. No production UI or recurring job
modified. No Volleybox historical imports. Next: authorized data ingestion,
explicit match format, individual appearance evidence and UI integration.
