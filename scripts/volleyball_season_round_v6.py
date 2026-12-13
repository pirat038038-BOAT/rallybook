"""Append-only, reviewed fixture metadata; never overwrite canonical results."""
from volleyball_source_integration_v2 import migrate as migrate_sources, resolve, _stamp, _text
from urllib.parse import urlsplit

DDL="""
CREATE TABLE IF NOT EXISTS vb6_fixture_observations (
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 observed_at TEXT NOT NULL,
 start_utc TEXT,
 round_label TEXT,
 phase TEXT,
 venue TEXT,
 status TEXT NOT NULL CHECK(status IN ('scheduled','live','completed','postponed','cancelled','unknown')),
 evidence_url TEXT NOT NULL,
 PRIMARY KEY(match_id,source_id,observed_at)
);
"""
def migrate(conn):
    migrate_sources(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:conn.rollback()
        raise

def record(conn,source_id,external_match_id,external_season_id,observation,now):
    """Caller verifies evidence and provider rights; both bindings must be reviewed."""
    mid=resolve(conn,source_id,"match",external_match_id)
    sid=resolve(conn,source_id,"season",external_season_id)
    if mid is None or sid is None:raise ValueError("Reviewed match and season required")
    row=conn.execute("SELECT season_id FROM vb2_matches WHERE id=?",(mid,)).fetchone()
    if not row or row[0]!=sid:raise ValueError("Season mismatch")
    seen=_stamp(observation["observed_at"])
    if seen>_stamp(now):raise ValueError("Future observation")
    start=observation.get("start_utc")
    start=_stamp(start).isoformat() if start is not None else None
    status=observation["status"]
    if status not in ("scheduled","live","completed","postponed","cancelled","unknown"):raise ValueError("Invalid status")
    if status in ("live","completed") and (start is None or _stamp(start)>seen):raise ValueError("Invalid result observation time")
    url=_text(observation["evidence_url"],2048)
    u=urlsplit(url)
    if u.scheme!="https" or not u.hostname or u.username or u.password:raise ValueError("HTTPS evidence required")
    values=tuple(_text(observation[k],250) if observation.get(k) is not None else None for k in ("round_label","phase","venue"))
    key=(mid,source_id,seen.isoformat())
    payload=(start,*values,status,url)
    conn.execute("SAVEPOINT vb6_observation")
    try:
        old=conn.execute("SELECT start_utc,round_label,phase,venue,status,evidence_url FROM vb6_fixture_observations WHERE match_id=? AND source_id=? AND observed_at=?",key).fetchone()
        if old is not None and tuple(old)!=payload:raise ValueError("Conflicting observation")
        if old is None:conn.execute("INSERT INTO vb6_fixture_observations VALUES(?,?,?,?,?,?,?,?,?)",key+payload)
        conn.execute("RELEASE vb6_observation")
        return old is None
    except Exception:
        conn.execute("ROLLBACK TO vb6_observation")
        conn.execute("RELEASE vb6_observation")
        raise

def latest_round(conn,match_id,now):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_fixture_observations'").fetchone():return None
    cutoff=_stamp(now)
    rows=conn.execute("""SELECT o.source_id,o.observed_at,o.round_label,o.start_utc,o.status FROM vb6_fixture_observations o JOIN vb2_sources s ON s.id=o.source_id
        WHERE o.match_id=? AND s.import_permission IN ('owned','licensed','open_license') AND trim(s.permission_note)<>''""",(match_id,))
    latest={}
    for source,seen,label,start,status in rows:
        t=_stamp(seen)
        if t<=cutoff and (source not in latest or t>latest[source][0]):latest[source]=(t,label,start,status)
    canonical=conn.execute("SELECT start_utc,status FROM vb2_matches WHERE id=?",(match_id,)).fetchone()
    if not canonical:return None
    # Do not project metadata from a stale or rescheduled observation.
    values=list(latest.values())
    if not values or not canonical[0]:return None
    if any(not v[1] or not v[2] or _stamp(v[2])!=_stamp(canonical[0]) or v[3]!=canonical[1] for v in values):return None
    labels={v[1] for v in values}
    return next(iter(labels)) if len(labels)==1 else None
