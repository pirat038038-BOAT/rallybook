"""Priority A league standings from reviewed, authorized source snapshots."""
from itertools import islice
from urllib.parse import urlsplit
from volleyball_priority_mapping_v6 import mapping
from volleyball_source_integration_v2 import migrate as migrate_bindings, resolve, _source, _stamp, _text, _id
from volleyball_database_center import _rows

DDL="""
CREATE TABLE IF NOT EXISTS vb6_standing_snapshots (
 id INTEGER PRIMARY KEY,
 season_id INTEGER NOT NULL REFERENCES vb2_seasons(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 scope TEXT NOT NULL CHECK(scope IN ('overall','home','away')),
 phase TEXT NOT NULL,
 pool TEXT NOT NULL,
 effective_at TEXT NOT NULL,
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 UNIQUE(season_id,source_id,scope,phase,pool,effective_at,observed_at)
);
CREATE TABLE IF NOT EXISTS vb6_standing_entries (
 snapshot_id INTEGER NOT NULL REFERENCES vb6_standing_snapshots(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 rank INTEGER NOT NULL CHECK(rank>0),
 played INTEGER NOT NULL CHECK(played>=0),
 wins INTEGER NOT NULL CHECK(wins>=0),
 losses INTEGER NOT NULL CHECK(losses>=0),
 sets_for INTEGER CHECK(sets_for>=0),
 sets_against INTEGER CHECK(sets_against>=0),
 points INTEGER,
 PRIMARY KEY(snapshot_id,team_id),
 CHECK(played=wins+losses)
);
CREATE INDEX IF NOT EXISTS vb6_standing_lookup ON vb6_standing_snapshots
 (season_id,source_id,scope,phase,pool,effective_at,observed_at);
"""
def migrate(conn):
    migrate_bindings(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:conn.rollback()
        raise

def stamp(value):
    return _stamp(value).isoformat(timespec="microseconds")

def import_snapshot(conn,registry_key,source_id,external_season_id,*,scope,phase,pool,
                    effective_at,observed_at,evidence_url,entries,now,official_confirmed,
                    complete_confirmed,dry_run=True):
    """Caller must verify official origin, table completeness and storage rights."""
    if conn.in_transaction or type(dry_run) is not bool:
        raise ValueError("Clean connection and explicit dry_run required")
    if official_confirmed is not True or complete_confirmed is not True:
        raise ValueError("Official complete table evidence required")
    if scope not in ("overall","home","away"):raise ValueError("Invalid table scope")
    phase,pool=_text(phase,120),_text(pool,120)
    effective,observed,clock=map(stamp,(effective_at,observed_at,now))
    if not effective<=observed<=clock:raise ValueError("Invalid observation time")
    url=urlsplit(_text(evidence_url,2048))
    if url.scheme!="https" or not url.hostname or url.username or url.password:
        raise ValueError("HTTPS evidence required")
    rows=list(islice(entries,501))
    if not 1<=len(rows)<=500:raise ValueError("Invalid table size")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:
            raise PermissionError("Priority league/source mapping not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:
            raise ValueError("Reviewed season not in priority league")
        season=conn.execute("SELECT c.gender,c.discipline FROM vb2_seasons s JOIN vb2_competitions c ON c.id=s.competition_id WHERE s.id=?",(sid,)).fetchone()
        clean={}
        for r in rows:
            tid=resolve(conn,source_id,"team",r["external_team_id"])
            team=conn.execute("SELECT gender,discipline FROM vb2_teams WHERE id=?",(tid,)).fetchone()
            if not team or tuple(team)!=tuple(season) or tid in clean:raise ValueError("Team scope or duplicate conflict")
            rank=_id(r["rank"])
            played,wins,losses=(r[k] for k in ("played","wins","losses"))
            if any(type(v) is not int or v<0 for v in (played,wins,losses)) or played!=wins+losses:
                raise ValueError("Invalid match counts")
            sf,sa,points=(r.get(k) for k in ("sets_for","sets_against","points"))
            if any(v is not None and (type(v) is not int or v<0) for v in (sf,sa)) or (points is not None and type(points) is not int):
                raise ValueError("Invalid sets or league points")
            clean[tid]=(rank,played,wins,losses,sf,sa,points)
        key=(sid,source_id,scope,phase,pool,effective,observed)
        prior=conn.execute("SELECT id,evidence_url FROM vb6_standing_snapshots WHERE season_id=? AND source_id=? AND scope=? AND phase=? AND pool=? AND effective_at=? AND observed_at=?",key).fetchone()
        if prior:
            snapshot=prior[0]
            old={r[0]:tuple(r[1:]) for r in conn.execute("SELECT team_id,rank,played,wins,losses,sets_for,sets_against,points FROM vb6_standing_entries WHERE snapshot_id=?",(snapshot,))}
            if old!=clean or prior[1]!=evidence_url:raise ValueError("Conflicting snapshot")
        else:
            snapshot=conn.execute("INSERT INTO vb6_standing_snapshots(season_id,source_id,scope,phase,pool,effective_at,observed_at,evidence_url) VALUES(?,?,?,?,?,?,?,?)",key+(evidence_url,)).lastrowid
            conn.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",((snapshot,tid,*v) for tid,v in clean.items()))
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"dry_run":dry_run,"snapshot_id":None if dry_run else snapshot,"teams":len(clean),"created":prior is None}
    except Exception:
        conn.rollback()
        raise

def standings(conn,season_id,source_id,*,scope,phase,pool,cutoff):
    """Strictly pre-cutoff effective AND observed dates; previous distinct effective snapshot."""
    _id(season_id);_source(conn,source_id)
    if scope not in ("overall","home","away"):raise ValueError("Invalid scope")
    phase,pool=_text(phase,120),_text(pool,120)
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_standing_snapshots'").fetchone():return None
    limit=stamp(cutoff)
    snapshots=_rows(conn,"""SELECT id,effective_at,observed_at FROM vb6_standing_snapshots
      WHERE season_id=? AND source_id=? AND scope=? AND phase=? AND pool=? AND effective_at<? AND observed_at<?
      ORDER BY effective_at DESC,observed_at DESC,id DESC""",(season_id,source_id,scope,phase,pool,limit,limit))
    if not snapshots:return None
    current=snapshots[0]
    previous=next((s for s in snapshots if s["effective_at"]!=current["effective_at"]),None)
    rows=_rows(conn,"""SELECT e.team_id,t.name,e.rank,e.played,e.wins,e.losses,e.sets_for,e.sets_against,e.points,
      p.rank AS previous_rank,p.rank-e.rank AS rank_change
      FROM vb6_standing_entries e JOIN vb2_teams t ON t.id=e.team_id
      LEFT JOIN vb6_standing_entries p ON p.snapshot_id=? AND p.team_id=e.team_id
      WHERE e.snapshot_id=? ORDER BY e.rank,e.team_id""",(previous["id"] if previous else None,current["id"]))
    return {"season_id":season_id,"source_id":source_id,"scope":scope,"phase":phase,"pool":pool,
            "snapshot":current,"previous":previous,"rows":rows,"rank_basis":"official_source_snapshot",
            "previous_rank_basis":"previous distinct effective snapshot in same season and scope"}

def prematch_pair(conn,match_id,source_id,*,phase,pool,now):
    _id(match_id)
    m=conn.execute("SELECT season_id,home_id,away_id,start_utc FROM vb2_matches WHERE id=?",(match_id,)).fetchone()
    if not m or not m[3]:return None
    cutoff=min(_stamp(m[3]),_stamp(now)).isoformat()
    table=standings(conn,m[0],source_id,scope="overall",phase=phase,pool=pool,cutoff=cutoff)
    if not table:return None
    by_id={r["team_id"]:r for r in table["rows"]}
    if m[1] not in by_id or m[2] not in by_id:return None
    return {**{k:v for k,v in table.items() if k!="rows"},"team_a":by_id[m[1]],"team_b":by_id[m[2]]}
