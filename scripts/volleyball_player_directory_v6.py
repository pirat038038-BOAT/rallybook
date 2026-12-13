"""Public sporting profiles and roster observations; no downloads or inferred transfers."""
from datetime import date
from itertools import islice
from urllib.parse import urlsplit
from volleyball_source_integration_v2 import migrate as migrate_bindings, resolve, _source, _stamp, _text, _id
from volleyball_priority_mapping_v6 import mapping
from volleyball_database_center import _rows

DDL="""
CREATE TABLE IF NOT EXISTS vb6_player_profiles (
 person_id INTEGER NOT NULL REFERENCES vb2_people(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 birth_date TEXT,
 nationality TEXT,
 position TEXT,
 height_cm INTEGER CHECK(height_cm BETWEEN 80 AND 270),
 weight_kg INTEGER CHECK(weight_kg BETWEEN 25 AND 250),
 spike_cm INTEGER CHECK(spike_cm BETWEEN 80 AND 450),
 block_cm INTEGER CHECK(block_cm BETWEEN 80 AND 450),
 photo_url TEXT,
 PRIMARY KEY(person_id,source_id,observed_at)
);
CREATE TABLE IF NOT EXISTS vb6_roster_snapshots (
 id INTEGER PRIMARY KEY,
 season_id INTEGER NOT NULL REFERENCES vb2_seasons(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 UNIQUE(season_id,team_id,source_id,observed_at)
);
CREATE TABLE IF NOT EXISTS vb6_roster_entries (
 snapshot_id INTEGER NOT NULL REFERENCES vb6_roster_snapshots(id),
 person_id INTEGER NOT NULL REFERENCES vb2_people(id),
 jersey TEXT,
 position TEXT,
 PRIMARY KEY(snapshot_id,person_id)
);
CREATE INDEX IF NOT EXISTS vb6_roster_person ON vb6_roster_entries(person_id,snapshot_id);
"""
def migrate(conn):
    migrate_bindings(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:conn.rollback()
        raise

def stamp(v):
    return _stamp(v).isoformat(timespec="microseconds")

def https(v):
    u=urlsplit(_text(v,2048))
    if u.scheme!="https" or not u.hostname or u.username or u.password:
        raise ValueError("HTTPS URL required")
    return v

def optional_text(v,limit):
    return _text(v,limit) if v is not None else None

def measure(v,low,high):
    if v is not None and (type(v) is not int or not low<=v<=high):
        raise ValueError("Invalid physical measurement")
    return v

def import_profile(conn,source_id,external_person_id,*,observed_at,evidence_url,fields,now,public_confirmed,photo_rights_confirmed=False,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    if public_confirmed is not True:raise PermissionError("Public sporting profile evidence required")
    seen=stamp(observed_at)
    if seen>stamp(now):raise ValueError("Future observation")
    evidence=https(evidence_url)
    allowed=("birth_date","nationality","position","height_cm","weight_kg","spike_cm","block_cm","photo_url")
    if not isinstance(fields,dict) or not fields or set(fields)-set(allowed):raise ValueError("Unsupported profile fields")
    dob=fields.get("birth_date")
    if dob is not None:
        d=date.fromisoformat(dob)
        if d.isoformat()!=dob or not date(1900,1,1)<=d<=_stamp(observed_at).date():raise ValueError("Invalid birth date")
    photo=fields.get("photo_url")
    if photo is not None:
        if photo_rights_confirmed is not True:raise PermissionError("Photo display rights required")
        https(photo)
    values=(evidence,dob,optional_text(fields.get("nationality"),120),optional_text(fields.get("position"),120),
        measure(fields.get("height_cm"),80,270),measure(fields.get("weight_kg"),25,250),
        measure(fields.get("spike_cm"),80,450),measure(fields.get("block_cm"),80,450),photo)
    conn.execute("BEGIN IMMEDIATE")
    try:
        pid=resolve(conn,source_id,"person",external_person_id)
        if not conn.execute("SELECT 1 FROM vb2_people WHERE id=? AND role='player'",(pid,)).fetchone():raise ValueError("Reviewed player required")
        key=(pid,source_id,seen)
        old=conn.execute("SELECT evidence_url,birth_date,nationality,position,height_cm,weight_kg,spike_cm,block_cm,photo_url FROM vb6_player_profiles WHERE person_id=? AND source_id=? AND observed_at=?",key).fetchone()
        if old is not None and tuple(old)!=values:raise ValueError("Profile observation conflict")
        if old is None:conn.execute("INSERT INTO vb6_player_profiles VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",key+values)
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"dry_run":dry_run,"person_id":pid,"created":old is None}
    except Exception:
        conn.rollback()
        raise

def import_roster(conn,registry_key,source_id,external_season_id,external_team_id,*,observed_at,evidence_url,entries,now,complete_confirmed,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    if complete_confirmed is not True:raise ValueError("Complete roster evidence required")
    seen=stamp(observed_at)
    if seen>stamp(now):raise ValueError("Future observation")
    evidence=https(evidence_url)
    rows=list(islice(entries,101))
    if not 1<=len(rows)<=100:raise ValueError("Roster must contain 1–100 players")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:raise PermissionError("League/source not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:raise ValueError("Season mismatch")
        tid=resolve(conn,source_id,"team",external_team_id)
        team=conn.execute("SELECT gender,discipline FROM vb2_teams WHERE id=?",(tid,)).fetchone()
        scope=conn.execute("SELECT c.gender,c.discipline FROM vb2_seasons s JOIN vb2_competitions c ON c.id=s.competition_id WHERE s.id=?",(sid,)).fetchone()
        if not team or not scope or tuple(team)!=tuple(scope):raise ValueError("Team scope mismatch")
        # A roster requires independent evidence of season participation.
        if not conn.execute("SELECT 1 FROM vb2_matches WHERE season_id=? AND (home_id=? OR away_id=?) UNION SELECT 1 FROM vb2_rosters WHERE season_id=? AND team_id=?",(sid,tid,tid,sid,tid)).fetchone():raise ValueError("Season team not established")
        clean={}
        for r in rows:
            pid=resolve(conn,source_id,"person",r["external_person_id"])
            if pid in clean or not conn.execute("SELECT 1 FROM vb2_people WHERE id=? AND role='player'",(pid,)).fetchone():raise ValueError("Duplicate or unreviewed player")
            clean[pid]=(optional_text(r.get("jersey"),10),optional_text(r.get("position"),120))
        key=(sid,tid,source_id,seen)
        old=conn.execute("SELECT id,evidence_url FROM vb6_roster_snapshots WHERE season_id=? AND team_id=? AND source_id=? AND observed_at=?",key).fetchone()
        if old:
            snapshot=old[0]
            prior={p:(j,pos) for p,j,pos in conn.execute("SELECT person_id,jersey,position FROM vb6_roster_entries WHERE snapshot_id=?",(snapshot,))}
            if prior!=clean or old[1]!=evidence:raise ValueError("Roster observation conflict")
        else:
            snapshot=conn.execute("INSERT INTO vb6_roster_snapshots(season_id,team_id,source_id,observed_at,evidence_url) VALUES(?,?,?,?,?)",key+(evidence,)).lastrowid
            conn.executemany("INSERT INTO vb6_roster_entries VALUES(?,?,?,?)",((snapshot,p,*v) for p,v in clean.items()))
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"dry_run":dry_run,"players":len(clean),"snapshot_id":None if dry_run else snapshot,"created":old is None}
    except Exception:
        conn.rollback()
        raise

def profile_observations(conn,person_id,now):
    _id(person_id)
    cutoff=stamp(now)
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_player_profiles'").fetchone():return []
    return _rows(conn,"""SELECT p.*,s.name AS source FROM vb6_player_profiles p JOIN vb2_sources s ON s.id=p.source_id
        WHERE p.person_id=? AND p.observed_at<=? AND s.import_permission IN ('licensed','owned','open_license')
        AND trim(s.permission_note)<>'' AND EXISTS(SELECT 1 FROM vb2_source_records b JOIN vb2_binding_reviews r USING(source_id,entity_type,external_id)
        WHERE b.source_id=p.source_id AND b.entity_type='person' AND b.canonical_id=p.person_id)
        AND p.observed_at=(SELECT max(q.observed_at) FROM vb6_player_profiles q WHERE q.person_id=p.person_id AND q.source_id=p.source_id AND q.observed_at<=?)
        ORDER BY p.observed_at DESC,p.source_id""",(person_id,cutoff,cutoff))

def roster_at(conn,season_id,team_id,source_id,now):
    _id(season_id);_id(team_id);_source(conn,source_id)
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_roster_snapshots'").fetchone():return None
    snapshots=_rows(conn,"SELECT * FROM vb6_roster_snapshots WHERE season_id=? AND team_id=? AND source_id=? AND observed_at<=? ORDER BY observed_at DESC LIMIT 1",(season_id,team_id,source_id,stamp(now)))
    if not snapshots:return None
    snapshot=snapshots[0]
    rows=_rows(conn,"SELECT e.person_id,p.name,e.jersey,e.position FROM vb6_roster_entries e JOIN vb2_people p ON p.id=e.person_id WHERE e.snapshot_id=? ORDER BY p.name,e.person_id",(snapshot["id"],))
    return {"snapshot":snapshot,"rows":rows,"note":"Observed roster only; no inferred current contract or match appearance."}
