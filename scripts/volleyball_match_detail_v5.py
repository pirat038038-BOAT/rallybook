"""Volleyball match detail: player stats, team stats, lineups and rally history.
Explicit migration only. No synthetic production records or network requests.
"""
from volleyball_database_center import match_detail, _rows
from volleybox_database_v2 import initialize
from volleyball_player_statistics_v2 import migrate as migrate_players

DDL = """
CREATE TABLE IF NOT EXISTS vb5_team_set_stats (
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 set_no INTEGER NOT NULL CHECK(set_no BETWEEN 0 AND 5),
 attack_points INTEGER CHECK(attack_points>=0),
 attack_attempts INTEGER CHECK(attack_attempts>=0),
 attack_errors INTEGER CHECK(attack_errors>=0),
 block_points INTEGER CHECK(block_points>=0),
 serve_aces INTEGER CHECK(serve_aces>=0),
 serve_errors INTEGER CHECK(serve_errors>=0),
 reception_attempts INTEGER CHECK(reception_attempts>=0),
 reception_positive INTEGER CHECK(reception_positive>=0),
 evidence_url TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(match_id,team_id,source_id,set_no)
);
CREATE TABLE IF NOT EXISTS vb5_lineups (
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 person_id INTEGER NOT NULL REFERENCES vb2_people(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 set_no INTEGER NOT NULL CHECK(set_no BETWEEN 1 AND 5),
 rotation_position INTEGER CHECK(rotation_position BETWEEN 1 AND 6),
 role TEXT NOT NULL CHECK(role IN ('starter','substitute','libero')),
 jersey TEXT, evidence_url TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(match_id,team_id,person_id,source_id,set_no)
);
CREATE UNIQUE INDEX IF NOT EXISTS vb5_lineup_position
 ON vb5_lineups(match_id,team_id,source_id,set_no,rotation_position)
 WHERE role='starter' AND rotation_position IS NOT NULL;
CREATE TABLE IF NOT EXISTS vb5_rallies (
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 set_no INTEGER NOT NULL CHECK(set_no BETWEEN 1 AND 5),
 sequence INTEGER NOT NULL CHECK(sequence>0),
 home_points INTEGER NOT NULL CHECK(home_points>=0),
 away_points INTEGER NOT NULL CHECK(away_points>=0),
 scoring_team_id INTEGER REFERENCES vb2_teams(id),
 evidence_url TEXT NOT NULL, observed_at TEXT NOT NULL,
 PRIMARY KEY(match_id,source_id,set_no,sequence)
);
"""
def migrate(conn):
    migrate_players(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:conn.rollback()
        raise

def available(conn, table):
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone())

def detail(conn, match_id, source_id):
    if any(type(v) is not int or v<1 for v in (match_id,source_id)):
        raise ValueError("Positive IDs required")
    base=match_detail(conn,match_id)
    if base is None:return None
    match=conn.execute("SELECT home_id,away_id FROM vb2_matches WHERE id=?",(match_id,)).fetchone()
    if match is None:return None
    home,away=match
    approved=conn.execute("SELECT import_permission FROM vb2_sources WHERE id=?",(source_id,)).fetchone()
    if not approved or approved[0] not in ("owned","licensed","open_license"):
        raise PermissionError("Approved stored data source required")
    params=(match_id,source_id,home,away)
    def team_rows(table,order):
        if not available(conn,table):return []
        return _rows(conn,"SELECT * FROM "+table+" WHERE match_id=? AND source_id=? AND team_id IN (?,?) ORDER BY "+order,params)
    players=team_rows("vb2_player_match_stats","team_id,person_id")
    stats=team_rows("vb5_team_set_stats","set_no,team_id")
    lineups=team_rows("vb5_lineups","set_no,team_id,rotation_position,person_id")
    raw=_rows(conn,"SELECT * FROM vb5_rallies WHERE match_id=? AND source_id=? ORDER BY set_no,sequence",(match_id,source_id)) if available(conn,"vb5_rallies") else []
    history={}
    for r in raw:
        a,b=r["home_points"],r["away_points"]
        if r["scoring_team_id"] not in (None,home,away):continue
        history.setdefault(r["set_no"],[]).append({**r,"lead":abs(a-b),"leading_team_id":home if a>b else away if b>a else None})
    # A score observation is not proof of a complete rally sequence.
    return {"version":"5.21","summary":base,"source_id":source_id,
        "player_stats":players,"stats":stats,"lineups":lineups,"match_history":history,
        "availability":{"player_stats":bool(players),"stats":bool(stats),"lineups":bool(lineups),"match_history":bool(history)},
        "history_complete":None,"note":"Stored source observations only. Missing values remain unknown; no inferred lineups or rallies."}
