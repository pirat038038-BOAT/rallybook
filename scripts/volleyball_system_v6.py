"""Unified VB2/V6 schema setup. Explicit apply to existing or new local database.
Verification uses read-only SQLite; no provider calls or scheduler changes.
"""
import argparse
import json
import sqlite3
from pathlib import Path
from volleyball_source_integration_v2 import migrate as bindings
from volleyball_ranking_center_v2 import migrate as ranking
from volleyball_historical_results_v6 import migrate as historical
from volleyball_official_standings_v6 import migrate as standings
from volleyball_player_directory_v6 import migrate as directory
from volleyball_player_stats_v6 import migrate as players
from volleyball_team_stats_v6 import migrate as teams
from volleyball_lineups_v6 import migrate as lineups
from volleyball_rally_history_v6 import migrate as rallies
from volleyball_performance_v6 import install_indexes

REQUIRED=(
 "vb2_sources","vb2_teams","vb2_people","vb2_competitions","vb2_seasons",
 "vb2_matches","vb2_set_scores","vb2_rosters","vb2_rankings","vb2_transfers",
 "vb2_source_records","vb2_binding_reviews","vb2_result_observations",
 "vb6_fixture_observations","vb6_set_score_observations",
 "vb6_standing_snapshots","vb6_standing_entries","vb6_player_profiles",
 "vb6_roster_snapshots","vb6_roster_entries","vb2_player_match_stats",
 "vb6_player_set_stats","vb6_team_stats","vb6_lineup_snapshots","vb6_lineup_players",
 "vb6_substitution_events","vb6_rally_snapshots","vb6_rally_points",
)
def verify(conn):
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=sorted(set(REQUIRED)-tables)
    integrity=[r[0] for r in conn.execute("PRAGMA quick_check")]
    # Count only: no personal details or production records in reports.
    violations=sum(1 for _ in conn.execute("PRAGMA foreign_key_check"))
    return {"version":"6.19","required_tables":len(REQUIRED),"present_tables":len(REQUIRED)-len(missing),
            "missing_tables":missing,"quick_check":integrity,"foreign_key_violations":violations,
            "ready":not missing and integrity==["ok"] and violations==0,
            "note":"Schema integrity only; not provider availability, coverage or deployment."}

def initialize(conn,*,indexes=False):
    if conn.in_transaction or type(indexes) is not bool:raise ValueError("Clean connection required")
    # Individual migrations are idempotent and commit their own transactions.
    # This is not an all-or-nothing schema migration; back up the database first.
    for migration in (bindings,ranking,historical,standings,directory,players,teams,lineups,rallies):
        migration(conn)
    if indexes:install_indexes(conn,dry_run=False)
    return verify(conn)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("database",type=Path)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--indexes",action="store_true")
    a=p.parse_args()
    if a.indexes and not a.apply:p.error("--indexes requires --apply")
    if not a.apply and not a.database.is_file():p.error("Existing database required for verification")
    uri=a.database.resolve().as_uri()+("?mode=rwc" if a.apply else "?mode=ro")
    with sqlite3.connect(uri,uri=True,timeout=5) as conn:
        result=initialize(conn,indexes=a.indexes) if a.apply else verify(conn)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if not result["ready"]:raise SystemExit(1)
if __name__=="__main__":main()
