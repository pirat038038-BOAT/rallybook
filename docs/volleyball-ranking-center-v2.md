# Volleyball Database V2.4 — Ranking Center

The ranking center adds three isolated tables: series, snapshots, entries.
Each series belongs to one source and one declared entity category, gender,
discipline and (for teams) club/national/other scope. Existing vb2_rankings is
not modified or automatically migrated, so old and new rankings are separate.

Features:
- Latest or as-of leaderboard with stable pagination and previous observed rank.
- Positive rank_change means improvement; null means no preceding observation.
- Weekly (ISO weeks), monthly and yearly history chooses the last observed
  snapshot within each period, not an interpolated or predicted rank.
- A missing entity in a snapshot yields a null rank, not rank zero.
- Atomic snapshot import via savepoint, identical retries idempotent, conflicting
  same-date snapshots rejected for review. No deletion when an import fails.
- Display-only sources blocked from durable imports by the import function.

Limits: the calling administrator must verify license, identity mapping, gender
and discipline of players (not represented in the person table), source
category and completeness of each supplied snapshot. Team scope is checked
against team records. Tied ranks are allowed. The evidence URL is recorded but
not fetched or independently verified. The import guard applies to this function,
not unrestricted SQL access. Do not expose internal permission notes publicly.
No official ranking data has been fetched; no live route, chart or scheduled
provider job is installed.

Offline tests: `python scripts/test-volleyball-ranking-center-v2.py`.
The added PR CI workflow runs all four V2 test scripts using synthetic data and
a sparse checkout. It does not deploy or contact volleyball data providers.
Local raw GitHub downloads failed DNS resolution; CI outcome must be checked.
