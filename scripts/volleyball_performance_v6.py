"""Install optional indexes on an existing local VB2 database.
Dry run is default. No provider requests, fixture changes or scheduler changes.
"""
import argparse
import json
import sqlite3
from pathlib import Path

INDEXES=(
    ("vb618_match_home_season","vb2_matches","home_id,season_id,status,start_utc"),
    ("vb618_match_away_season","vb2_matches","away_id,season_id,status,start_utc"),
    ("vb618_match_season_status","vb2_matches","season_id,status,start_utc"),
    ("vb618_result_match","vb2_result_observations","match_id,source_id,observed_at"),
    ("vb618_set_observation_match","vb6_set_score_observations","match_id,source_id,observed_at"),
    ("vb618_fixture_match","vb6_fixture_observations","match_id,source_id,observed_at"),
    ("vb618_player_set_person","vb6_player_set_stats","person_id,source_id,match_id,set_no"),
    ("vb618_player_team","vb2_player_match_stats","person_id,source_id,team_id,match_id"),
    ("vb618_lineup_match","vb6_lineup_snapshots","match_id,source_id,set_no,team_id,observed_at"),
    ("vb618_rally_match","vb6_rally_snapshots","match_id,source_id,set_no,observed_at"),
    ("vb655_match_season_start","vb2_matches","season_id,start_utc"),
    ("vb655_player_match_team","vb2_player_match_stats","team_id,match_id,source_id"),
    ("vb655_roster_season_team","vb2_rosters","season_id,team_id,source_id"),
    ("vb655_standing_scope","vb6_standing_snapshots","season_id,scope,source_id,phase,pool,effective_at,observed_at"),
    ("vb655_team_stats_match","vb6_team_stats","match_id,source_id,team_id,set_no"),
)

def install_indexes(conn,*,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    report=[]
    if not dry_run:conn.execute("BEGIN IMMEDIATE")
    try:
        for name,table,columns in INDEXES:
            if table not in tables:
                report.append({"index":name,"state":"table_missing"});continue
            available={r[1] for r in conn.execute("PRAGMA table_info("+table+")")}
            if not set(columns.split(","))<=available:
                report.append({"index":name,"state":"columns_missing"});continue
            prior=conn.execute("SELECT tbl_name FROM sqlite_master WHERE type='index' AND name=?",(name,)).fetchone()
            if prior:
                actual=[r[2] for r in conn.execute("PRAGMA index_info("+name+")")]
                if prior[0]!=table or actual!=columns.split(","):raise ValueError("Conflicting index definition: "+name)
                state="existing"
            elif dry_run:state="planned"
            else:
                conn.execute("CREATE INDEX "+name+" ON "+table+"("+columns+")")
                state="created"
            report.append({"index":name,"state":state})
        if not dry_run:conn.commit()
    except Exception:
        if not dry_run:conn.rollback()
        raise
    return {"version":"6.55","dry_run":dry_run,"indexes":report}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("database",type=Path)
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if not a.database.is_file():p.error("Existing database required")
    uri=a.database.resolve().as_uri()+("?mode=rw" if a.apply else "?mode=ro")
    with sqlite3.connect(uri,uri=True,timeout=5) as conn:
        print(json.dumps(install_indexes(conn,dry_run=not a.apply),indent=2))
if __name__=="__main__":main()
