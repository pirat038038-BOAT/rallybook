"""Source-scoped ranking snapshots. No network access or provider scraping."""
from datetime import date
import math
import sqlite3
from volleyball_database_center import _rows
from volleybox_database_v2 import initialize

DDL = """
CREATE TABLE IF NOT EXISTS vb2_rank_series (
 id INTEGER PRIMARY KEY,
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 code TEXT NOT NULL,
 title TEXT NOT NULL,
 entity_type TEXT NOT NULL CHECK(entity_type IN ('team','player')),
 gender TEXT NOT NULL CHECK(gender IN ('M','W')),
 discipline TEXT NOT NULL CHECK(discipline IN ('indoor','beach')),
 team_kind TEXT NOT NULL CHECK(team_kind IN ('club','national','other','none')),
 CHECK((entity_type='player' AND team_kind='none') OR
       (entity_type='team' AND team_kind!='none')),
 UNIQUE(source_id,code)
);
CREATE TABLE IF NOT EXISTS vb2_rank_snapshots (
 id INTEGER PRIMARY KEY,
 series_id INTEGER NOT NULL REFERENCES vb2_rank_series(id),
 as_of TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 UNIQUE(series_id,as_of)
);
CREATE TABLE IF NOT EXISTS vb2_rank_entries (
 snapshot_id INTEGER NOT NULL REFERENCES vb2_rank_snapshots(id),
 entity_id INTEGER NOT NULL,
 rank INTEGER NOT NULL CHECK(rank>0),
 points REAL,
 PRIMARY KEY(snapshot_id,entity_id)
);
CREATE INDEX IF NOT EXISTS vb2_rank_entries_order
 ON vb2_rank_entries(snapshot_id,rank,entity_id);
CREATE INDEX IF NOT EXISTS vb2_rank_entries_entity
 ON vb2_rank_entries(entity_id,snapshot_id);
"""

def migrate(conn):
    """Add tables only; leave legacy vb2_rankings unchanged."""
    initialize(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise

def _id(value):
    if type(value) is not int or value <= 0:
        raise ValueError("Positive integer ID required")
    return value

def _day(value):
    if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
        raise ValueError("Date must be YYYY-MM-DD")
    return value

def _series(conn, series_id):
    _id(series_id)
    rows=_rows(conn,"SELECT r.*,s.name AS source,s.import_permission,s.permission_note FROM vb2_rank_series r JOIN vb2_sources s ON s.id=r.source_id WHERE r.id=?",(series_id,))
    if not rows:
        raise ValueError("Unknown ranking series")
    return rows[0]

def _entity(conn, series, entity_id):
    _id(entity_id)
    if series["entity_type"]=="player":
        row=conn.execute("SELECT 1 FROM vb2_people WHERE id=? AND role='player'",(entity_id,)).fetchone()
    else:
        row=conn.execute("SELECT 1 FROM vb2_teams WHERE id=? AND gender=? AND discipline=? AND kind=?",(entity_id,series["gender"],series["discipline"],series["team_kind"])).fetchone()
    if not row:
        raise ValueError("Entity missing or outside ranking scope")

def import_snapshot(conn, series_id, as_of, evidence_url, entries):
    """Import an explicitly authorized, complete supplied snapshot.

    Caller must verify rights, ranking category, completeness and identity
    mapping against evidence. No downloads. Existing snapshots immutable.
    Returns snapshot ID; an identical retry returns the same ID.
    """
    _day(as_of)
    from urllib.parse import urlsplit
    if not isinstance(evidence_url,str) or len(evidence_url)>2048:
        raise ValueError("Evidence URL required")
    url=urlsplit(evidence_url)
    if url.scheme!="https" or not url.hostname or url.username or url.password:
        raise ValueError("HTTPS evidence URL required")
    entries=list(entries)
    if not entries or len(entries)>50000:
        raise ValueError("Nonempty bounded snapshot required")
    conn.execute("SAVEPOINT vb2_rank_import")
    try:
        series=_series(conn,series_id)
        if series["import_permission"] not in ("licensed","owned","open_license") or not series["permission_note"].strip():
            raise PermissionError("Source not approved for durable import")
        clean={}
        for row in entries:
            entity_id=_id(row["entity_id"])
            rank=_id(row["rank"])
            points=row.get("points")
            if points is not None and (type(points) not in (float,int) or not math.isfinite(points)):
                raise ValueError("Points must be finite or null")
            if entity_id in clean:
                raise ValueError("Duplicate entity in snapshot")
            _entity(conn,series,entity_id)
            clean[entity_id]=(rank,points)
        prior=conn.execute("SELECT id,evidence_url FROM vb2_rank_snapshots WHERE series_id=? AND as_of=?",(series_id,as_of)).fetchone()
        if prior:
            old={r[0]:(r[1],r[2]) for r in conn.execute("SELECT entity_id,rank,points FROM vb2_rank_entries WHERE snapshot_id=?",(prior[0],))}
            if old!=clean or prior[1]!=evidence_url:
                raise ValueError("Conflicting snapshot: manual review required")
            snapshot_id=prior[0]
        else:
            snapshot_id=conn.execute("INSERT INTO vb2_rank_snapshots(series_id,as_of,evidence_url) VALUES(?,?,?)",(series_id,as_of,evidence_url)).lastrowid
            conn.executemany("INSERT INTO vb2_rank_entries(snapshot_id,entity_id,rank,points) VALUES(?,?,?,?)",((snapshot_id,e,r,p) for e,(r,p) in clean.items()))
        conn.execute("RELEASE vb2_rank_import")
        return snapshot_id
    except Exception:
        conn.execute("ROLLBACK TO vb2_rank_import")
        conn.execute("RELEASE vb2_rank_import")
        raise

def list_series(conn):
    return _rows(conn,"SELECT r.*,s.name AS source, (SELECT max(as_of) FROM vb2_rank_snapshots a WHERE a.series_id=r.id) AS latest_as_of FROM vb2_rank_series r JOIN vb2_sources s ON s.id=r.source_id ORDER BY r.title,r.id")

def leaderboard(conn,series_id,as_of=None,page=1,page_size=50):
    series=_series(conn,series_id)
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=200:
        raise ValueError("Invalid pagination")
    sql="SELECT id,as_of,evidence_url FROM vb2_rank_snapshots WHERE series_id=?"
    params=[series_id]
    if as_of is not None:
        sql+=" AND as_of<=?"
        params.append(_day(as_of))
    snapshots=_rows(conn,sql+" ORDER BY as_of DESC LIMIT 2",params)
    if not snapshots:
        return {"series":series,"snapshot":None,"previous_as_of":None,"total":0,"rows":[],"page":page,"page_size":page_size}
    current=snapshots[0]
    previous=snapshots[1] if len(snapshots)>1 else None
    table="vb2_teams" if series["entity_type"]=="team" else "vb2_people"
    rows=_rows(conn,"SELECT e.entity_id,n.name,e.rank,e.points,p.rank AS previous_rank,p.rank-e.rank AS rank_change FROM vb2_rank_entries e JOIN "+table+" n ON n.id=e.entity_id LEFT JOIN vb2_rank_entries p ON p.snapshot_id=? AND p.entity_id=e.entity_id WHERE e.snapshot_id=? ORDER BY e.rank,e.entity_id LIMIT ? OFFSET ?",(previous["id"] if previous else None,current["id"],page_size,(page-1)*page_size))
    total=conn.execute("SELECT count(*) FROM vb2_rank_entries WHERE snapshot_id=?",(current["id"],)).fetchone()[0]
    return {"series":series,"snapshot":current,"previous_as_of":previous["as_of"] if previous else None,"total":total,"rows":rows,"page":page,"page_size":page_size}

def history(conn,series_id,entity_id,frequency="all",date_from=None,date_to=None):
    """Last observed snapshot per calendar period. Missing entries remain null."""
    series=_series(conn,series_id)
    _entity(conn,series,entity_id)
    if frequency not in ("all","weekly","monthly","yearly"):
        raise ValueError("Invalid frequency")
    sql="SELECT s.as_of,s.evidence_url,e.rank,e.points FROM vb2_rank_snapshots s LEFT JOIN vb2_rank_entries e ON e.snapshot_id=s.id AND e.entity_id=? WHERE s.series_id=?"
    params=[entity_id,series_id]
    if date_from is not None:
        sql+=" AND s.as_of>=?"
        params.append(_day(date_from))
    if date_to is not None:
        sql+=" AND s.as_of<=?"
        params.append(_day(date_to))
    if date_from is not None and date_to is not None and date_from>date_to:
        raise ValueError("Invalid date range")
    rows=_rows(conn,sql+" ORDER BY s.as_of",params)
    periods={}
    for row in rows:
        day=date.fromisoformat(row["as_of"])
        key=day.isoformat()
        if frequency=="weekly":
            year,week,_=day.isocalendar()
            key=f"{year}-W{week:02d}"
        elif frequency=="monthly":
            key=key[:7]
        elif frequency=="yearly":
            key=key[:4]
        periods[key]={"period":key,**row}
    return list(periods.values())
