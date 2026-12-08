"""Authorized, reviewed Volleybox league standings snapshots. No network I/O."""
import re
from urllib.parse import urlsplit
from volleyball_source_integration_v2 import migrate as migrate_bindings, resolve, _source, _stamp, _text

DDL="""
CREATE TABLE IF NOT EXISTS vb2_league_tables (
 id INTEGER PRIMARY KEY,
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 season_id INTEGER NOT NULL REFERENCES vb2_seasons(id),
 scope TEXT NOT NULL,
 observed_at TEXT NOT NULL,
 source_url TEXT NOT NULL,
 expected_teams INTEGER NOT NULL CHECK(expected_teams>0),
 permission_ref TEXT NOT NULL,
 reviewer TEXT NOT NULL,
 UNIQUE(source_id,season_id,scope,observed_at)
);
CREATE TABLE IF NOT EXISTS vb2_league_table_entries (
 table_id INTEGER NOT NULL REFERENCES vb2_league_tables(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 rank INTEGER CHECK(rank>0),
 points INTEGER CHECK(points>=0),
 played INTEGER CHECK(played>=0),
 wins INTEGER CHECK(wins>=0),
 losses INTEGER CHECK(losses>=0),
 PRIMARY KEY(table_id,team_id)
);
"""
def migrate(conn):
    migrate_bindings(conn)
    conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")

def count(v,positive=False):
    if v is None:return None
    if type(v) is not int or not int(positive)<=v<=100000:
        raise ValueError("Invalid table metric")
    return v

def official_url(v):
    u=urlsplit(_text(v,2048))
    if u.scheme!="https" or u.netloc not in ("volleybox.net","women.volleybox.net") or not u.path.strip("/") or u.query or u.fragment:
        raise ValueError("Expected exact Volleybox HTTPS evidence page")
    return u.netloc

def import_table(conn,source_id,manifest,now,*,dry_run=True):
    """Only normalized authorized exports, not a claimed remote API format.
    Store partial observations explicitly; never combine observation dates.
    """
    if conn.in_transaction or type(dry_run) is not bool:
        raise ValueError("Require idle connection and boolean dry_run")
    clock=_stamp(now)
    _source(conn,source_id)
    source=conn.execute("SELECT name,import_permission FROM vb2_sources WHERE id=?",(source_id,)).fetchone()
    if tuple(source)!=("Volleybox","licensed"):raise PermissionError("Licensed Volleybox source required")
    if not isinstance(manifest,dict) or not isinstance(manifest.get("permission"),dict):raise ValueError("Expected reviewed standings manifest")
    grant=manifest["permission"]
    if grant.get("durableStorage") is not True or grant.get("standings") is not True:
        raise PermissionError("Explicit standings retention permission required")
    reference=_text(grant["reference"],500);reviewer=_text(grant["reviewer"],120)
    reviewed=_stamp(grant["reviewedAt"]);expires=_stamp(grant["expiresAt"])
    observed=_stamp(manifest["observedAt"])
    if not reviewed<=observed<=clock<=expires:raise PermissionError("Invalid or expired permission window")
    observed_text=observed.isoformat(timespec="microseconds")
    host=official_url(manifest["sourceUrl"])
    scope=_text(manifest["scope"],120)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,119}",scope):raise ValueError("Invalid table scope")
    season=resolve(conn,source_id,"season",manifest["externalSeasonId"])
    if season is None:raise ValueError("Reviewed season binding required")
    competition=conn.execute("SELECT c.gender,c.discipline,s.label FROM vb2_seasons s JOIN vb2_competitions c ON c.id=s.competition_id WHERE s.id=?",(season,)).fetchone()
    if tuple(competition)!=(manifest["gender"],"indoor",manifest["seasonLabel"]) or (host=="women.volleybox.net")!=(competition[0]=="W"):
        raise ValueError("Season/gender scope conflict")
    expected=count(manifest["expectedTeams"],True)
    if expected is None or expected>5000:raise ValueError("Invalid expected table size")
    rows=manifest["rows"]
    if not isinstance(rows,list) or not 1<=len(rows)<=expected:raise ValueError("Invalid supplied team count")
    clean={}
    for r in rows:
        if not isinstance(r,dict):raise ValueError("Invalid team row")
        tid=resolve(conn,source_id,"team",r["externalTeamId"])
        if tid is None or tid in clean:raise ValueError("Unknown or duplicate reviewed team")
        team=conn.execute("SELECT gender,discipline FROM vb2_teams WHERE id=?",(tid,)).fetchone()
        if tuple(team)!=tuple(competition[:2]):raise ValueError("Team outside table scope")
        values=tuple(count(r.get(k),k=="rank") for k in ("rank","points","played","wins","losses"))
        rank,points,played,wins,losses=values
        if all(v is None for v in values) or rank is not None and rank>expected:raise ValueError("No metrics or invalid rank")
        if played is not None and (any(v is not None and v>played for v in (wins,losses)) or wins is not None and losses is not None and wins+losses!=played):
            raise ValueError("Inconsistent match record")
        clean[tid]=values
    conn.execute("BEGIN IMMEDIATE")
    try:
        prior=conn.execute("SELECT id,source_url,expected_teams,permission_ref,reviewer FROM vb2_league_tables WHERE source_id=? AND season_id=? AND scope=? AND observed_at=?",(source_id,season,scope,observed_text)).fetchone()
        if prior:
            old={r[0]:tuple(r[1:]) for r in conn.execute("SELECT team_id,rank,points,played,wins,losses FROM vb2_league_table_entries WHERE table_id=?",(prior[0],))}
            if old!=clean or tuple(prior[1:])!=(manifest["sourceUrl"],expected,reference,reviewer):raise ValueError("Conflicting immutable table observation")
            table_id=prior[0]
        else:
            table_id=conn.execute("INSERT INTO vb2_league_tables(source_id,season_id,scope,observed_at,source_url,expected_teams,permission_ref,reviewer) VALUES(?,?,?,?,?,?,?,?)",(source_id,season,scope,observed_text,manifest["sourceUrl"],expected,reference,reviewer)).lastrowid
            conn.executemany("INSERT INTO vb2_league_table_entries VALUES(?,?,?,?,?,?,?)",((table_id,tid,*v) for tid,v in clean.items()))
        result={"dryRun":dry_run,"newObservation":prior is None,"observedTeams":len(clean),"expectedTeams":expected,"teamCoveragePct":round(100*len(clean)/expected,2),"availableByColumn":{k:sum(v[i] is not None for v in clean.values()) for i,k in enumerate(("rank","points","played","wins","losses"))},"tableId":None if dry_run and prior is None else table_id}
        if dry_run:conn.rollback()
        else:conn.commit()
        return result
    except Exception:
        conn.rollback();raise

def latest_table(conn,source_id,season_id,scope,as_of):
    """Return the latest whole observation no later than the requested time."""
    cutoff=_stamp(as_of).isoformat(timespec="microseconds")
    _source(conn,source_id)
    source=conn.execute("SELECT name,import_permission FROM vb2_sources WHERE id=?",(source_id,)).fetchone()
    if tuple(source)!=("Volleybox","licensed"):raise PermissionError("Licensed Volleybox source required")
    row=conn.execute("SELECT id,observed_at,expected_teams,source_url FROM vb2_league_tables WHERE source_id=? AND season_id=? AND scope=? AND observed_at<=? ORDER BY observed_at DESC LIMIT 1",(source_id,season_id,scope,cutoff)).fetchone()
    if not row:return None
    items=[dict(zip(("teamId","team","rank","points","played","wins","losses"),r)) for r in conn.execute("SELECT e.team_id,t.name,e.rank,e.points,e.played,e.wins,e.losses FROM vb2_league_table_entries e JOIN vb2_teams t ON t.id=e.team_id WHERE e.table_id=? ORDER BY e.rank IS NULL,e.rank,e.team_id",(row[0],))]
    return {"observedAt":row[1],"expectedTeams":row[2],"observedTeams":len(items),"sourceUrl":row[3],"rows":items}
