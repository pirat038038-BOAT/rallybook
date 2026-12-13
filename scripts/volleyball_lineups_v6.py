"""Source-reviewed indoor starting rotations and observed substitutions.
No inferred player appearances, automatic roster selection or network calls.
"""
from volleyball_source_integration_v2 import resolve, _source, _stamp, _id, _text, migrate as migrate_bindings
from volleyball_priority_mapping_v6 import mapping
from volleyball_match_detail_v5 import migrate as migrate_detail
from volleyball_database_center import _rows
from urllib.parse import urlsplit

DDL="""
CREATE TABLE IF NOT EXISTS vb6_lineup_snapshots (
 id INTEGER PRIMARY KEY,
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 set_no INTEGER NOT NULL CHECK(set_no BETWEEN 1 AND 5),
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 UNIQUE(match_id,team_id,source_id,set_no,observed_at)
);
CREATE TABLE IF NOT EXISTS vb6_lineup_players (
 snapshot_id INTEGER NOT NULL REFERENCES vb6_lineup_snapshots(id),
 person_id INTEGER NOT NULL REFERENCES vb2_people(id),
 role TEXT NOT NULL CHECK(role IN ('starter','reserve','libero')),
 rotation_position INTEGER CHECK(rotation_position BETWEEN 1 AND 6),
 jersey TEXT,
 PRIMARY KEY(snapshot_id,person_id),
 CHECK((role='starter' AND rotation_position IS NOT NULL) OR (role<>'starter' AND rotation_position IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS vb6_rotation_unique ON vb6_lineup_players(snapshot_id,rotation_position) WHERE role='starter';
CREATE TABLE IF NOT EXISTS vb6_substitution_events (
 snapshot_id INTEGER NOT NULL REFERENCES vb6_lineup_snapshots(id),
 sequence INTEGER NOT NULL CHECK(sequence>0),
 outgoing_id INTEGER NOT NULL REFERENCES vb2_people(id),
 incoming_id INTEGER NOT NULL REFERENCES vb2_people(id),
 home_points INTEGER CHECK(home_points>=0),
 away_points INTEGER CHECK(away_points>=0),
 PRIMARY KEY(snapshot_id,sequence),
 CHECK(outgoing_id<>incoming_id)
);
"""
def migrate(conn):
    migrate_bindings(conn)
    migrate_detail(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:conn.rollback()
        raise

def stamp(v):
    return _stamp(v).isoformat(timespec="microseconds")

def import_lineup(conn,registry_key,source_id,external_season_id,external_match_id,external_team_id,
                  *,set_no,players,substitutions,observed_at,evidence_url,now,starting_six_confirmed,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    if starting_six_confirmed is not True:raise ValueError("Verified starting six required")
    if type(set_no) is not int or not 1<=set_no<=5:raise ValueError("Invalid set")
    if not isinstance(players,list) or not 6<=len(players)<=30:raise ValueError("Invalid lineup size")
    if not isinstance(substitutions,list) or len(substitutions)>100:raise ValueError("Invalid substitutions")
    seen=stamp(observed_at)
    if seen>stamp(now):raise ValueError("Future observation")
    u=urlsplit(_text(evidence_url,2048))
    if u.scheme!="https" or not u.hostname or u.username or u.password:raise ValueError("HTTPS evidence required")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:raise PermissionError("League/source not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:raise ValueError("Season mismatch")
        mid=resolve(conn,source_id,"match",external_match_id)
        tid=resolve(conn,source_id,"team",external_team_id)
        m=conn.execute("""SELECT m.season_id,m.home_id,m.away_id,m.start_utc,m.status,m.home_sets,m.away_sets,c.gender,c.discipline
          FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id WHERE m.id=?""",(mid,)).fetchone()
        if not m or m[0]!=sid or tid not in m[1:3] or m[8]!="indoor" or m[4]!="completed" or not m[3] or stamp(m[3])>seen:raise ValueError("Completed indoor fixture required")
        if type(m[5]) is not int or type(m[6]) is not int or max(m[5:7])!=3 or not 0<=min(m[5:7])<3 or set_no>m[5]+m[6]:raise ValueError("Invalid final sets")
        team=conn.execute("SELECT gender,discipline FROM vb2_teams WHERE id=?",(tid,)).fetchone()
        if not team or tuple(team)!=tuple(m[7:9]):raise ValueError("Team scope mismatch")
        clean={}
        for r in players:
            pid=resolve(conn,source_id,"person",r["external_person_id"])
            if pid in clean or not conn.execute("SELECT 1 FROM vb2_people WHERE id=? AND role='player'",(pid,)).fetchone():raise ValueError("Duplicate or unreviewed player")
            role=r["role"];pos=r.get("rotation_position")
            if role not in ("starter","reserve","libero"):raise ValueError("Invalid role")
            if role=="starter":
                if type(pos) is not int or not 1<=pos<=6:raise ValueError("Invalid starter rotation")
            elif pos is not None:raise ValueError("Only starting positions supported")
            jersey=_text(r["jersey"],10) if r.get("jersey") is not None else None
            clean[pid]=(role,pos,jersey)
        if sorted(v[1] for v in clean.values() if v[0]=="starter")!=list(range(1,7)):raise ValueError("Exactly six distinct starting rotations required")
        events={}
        for r in substitutions:
            seq=r["sequence"]
            out=resolve(conn,source_id,"person",r["outgoing_external_id"])
            inc=resolve(conn,source_id,"person",r["incoming_external_id"])
            hp,ap=r.get("home_points"),r.get("away_points")
            if type(seq) is not int or seq<1 or seq in events or out not in clean or inc not in clean or out==inc:raise ValueError("Invalid substitution identity")
            if clean[out][0]=="libero" or clean[inc][0]=="libero":raise ValueError("Libero replacements are not regular substitutions")
            if (hp is None)!=(ap is None) or any(v is not None and (type(v) is not int or v<0 or v>999) for v in (hp,ap)):raise ValueError("Invalid substitution score")
            final=conn.execute("SELECT home_points,away_points FROM vb2_set_scores WHERE match_id=? AND set_no=?",(mid,set_no)).fetchone()
            if final and hp is not None and (hp>final[0] or ap>final[1]):raise ValueError("Substitution beyond final set score")
            events[seq]=(out,inc,hp,ap)
        key=(mid,tid,source_id,set_no,seen)
        old=conn.execute("SELECT id,evidence_url FROM vb6_lineup_snapshots WHERE match_id=? AND team_id=? AND source_id=? AND set_no=? AND observed_at=?",key).fetchone()
        if old:
            snap=old[0]
            prior={r[0]:tuple(r[1:]) for r in conn.execute("SELECT person_id,role,rotation_position,jersey FROM vb6_lineup_players WHERE snapshot_id=?",(snap,))}
            prior_events={r[0]:tuple(r[1:]) for r in conn.execute("SELECT sequence,outgoing_id,incoming_id,home_points,away_points FROM vb6_substitution_events WHERE snapshot_id=?",(snap,))}
            if prior!=clean or prior_events!=events or old[1]!=evidence_url:raise ValueError("Conflicting lineup observation")
        else:
            snap=conn.execute("INSERT INTO vb6_lineup_snapshots(match_id,team_id,source_id,set_no,observed_at,evidence_url) VALUES(?,?,?,?,?,?)",key+(evidence_url,)).lastrowid
            conn.executemany("INSERT INTO vb6_lineup_players VALUES(?,?,?,?,?)",((snap,pid,*v) for pid,v in clean.items()))
            conn.executemany("INSERT INTO vb6_substitution_events VALUES(?,?,?,?,?,?)",((snap,n,*v) for n,v in events.items()))
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"version":"6.13","dry_run":dry_run,"snapshot_id":None if dry_run else snap,"players":len(clean),"substitutions":len(events),"created":old is None}
    except Exception:
        conn.rollback()
        raise

def lineups(conn,match_id,source_id,now,*,set_no=1):
    _id(match_id);_source(conn,source_id)
    if type(set_no) is not int or not 1<=set_no<=5:raise ValueError("Invalid set")
    m=conn.execute("SELECT home_id,away_id FROM vb2_matches WHERE id=?",(match_id,)).fetchone()
    if not m:return None
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_lineup_snapshots'").fetchone():return None
    teams=[]
    for tid in m:
        snapshots=_rows(conn,"SELECT * FROM vb6_lineup_snapshots WHERE match_id=? AND team_id=? AND source_id=? AND set_no=? AND observed_at<? ORDER BY observed_at DESC LIMIT 1",(match_id,tid,source_id,set_no,stamp(now)))
        if not snapshots:
            teams.append({"team_id":tid,"snapshot":None,"players":[],"substitutions":[]});continue
        s=snapshots[0]
        players=_rows(conn,"SELECT p.person_id,n.name,p.role,p.rotation_position,p.jersey FROM vb6_lineup_players p JOIN vb2_people n ON n.id=p.person_id WHERE p.snapshot_id=? ORDER BY p.rotation_position IS NULL,p.rotation_position,p.role,n.name",(s["id"],))
        events=_rows(conn,"SELECT e.sequence,e.outgoing_id,o.name AS outgoing,e.incoming_id,i.name AS incoming,e.home_points,e.away_points FROM vb6_substitution_events e JOIN vb2_people o ON o.id=e.outgoing_id JOIN vb2_people i ON i.id=e.incoming_id WHERE e.snapshot_id=? ORDER BY e.sequence",(s["id"],))
        teams.append({"team_id":tid,"snapshot":s,"players":players,"substitutions":events})
    return {"version":"6.13","set_no":set_no,"teams":teams,"note":"Starting rotations and reported regular substitutions only; reserve membership does not prove appearance. Substitution sequence may be incomplete; libero replacements not inferred."}
