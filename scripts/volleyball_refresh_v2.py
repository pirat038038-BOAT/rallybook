"""V2.8: incremental result refresh through reviewed source IDs.

No provider requests or schedules are configured here. A trusted adapter supplies
normalized results and evidence. Existing completed scores are never overwritten.
"""
from datetime import timedelta
from itertools import islice
from urllib.parse import urlsplit
from volleyball_source_integration_v2 import migrate as migrate_bindings, resolve, _stamp, _source, _id, _text

DDL = """
CREATE TABLE IF NOT EXISTS vb2_result_observations (
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 home_sets INTEGER NOT NULL,
 away_sets INTEGER NOT NULL,
 PRIMARY KEY(source_id,match_id,observed_at)
);
CREATE TABLE IF NOT EXISTS vb2_refresh_health (
 source_id INTEGER PRIMARY KEY REFERENCES vb2_sources(id),
 last_attempt TEXT NOT NULL,
 last_success TEXT,
 consecutive_failures INTEGER NOT NULL DEFAULT 0,
 retry_after TEXT,
 outcome TEXT NOT NULL
);
"""

def migrate(conn):
    migrate_bindings(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise

def _utc(value):
    return _stamp(value).isoformat(timespec="microseconds")

def _apply(conn, source_id, rows, now):
    """Apply completed regulation results only. Caller owns transaction."""
    _source(conn,source_id)
    if not 1<=len(rows)<=5000:
        raise ValueError("Empty or oversized batch")
    seen=set()
    updated=retained=0
    for r in rows:
        mid=resolve(conn,source_id,"match",r["external_id"])
        if mid is None or mid in seen:
            raise ValueError("Unreviewed or duplicate match")
        seen.add(mid)
        obs=_utc(r["observed_at"])
        if obs>now:
            raise ValueError("Future observation")
        evidence=_text(r["evidence_url"],2048)
        url=urlsplit(evidence)
        if url.scheme!="https" or not url.hostname or url.username or url.password:
            raise ValueError("HTTPS evidence required")
        home,away=r["home_sets"],r["away_sets"]
        if type(home) is not int or type(away) is not int:
            raise ValueError("Integer set totals required")
        m=conn.execute("""SELECT m.status,m.home_sets,m.away_sets,m.start_utc,c.discipline,
            m.home_id,m.away_id,c.gender,h.gender,a.gender,h.discipline,a.discipline
            FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id
            JOIN vb2_competitions c ON c.id=s.competition_id
            JOIN vb2_teams h ON h.id=m.home_id JOIN vb2_teams a ON a.id=m.away_id
            WHERE m.id=?""",(mid,)).fetchone()
        if m is None or m[3] is None or _utc(m[3])>obs:
            raise ValueError("Match start must precede observation")
        if not (m[7]==m[8]==m[9] and m[4]==m[10]==m[11]):
            raise ValueError("Competition and team gender or discipline conflict")
        # Both orientation bindings must be explicitly reviewed.
        if (resolve(conn,source_id,"team",r["home_external_id"]),
            resolve(conn,source_id,"team",r["away_external_id"])) != (m[5],m[6]):
            raise ValueError("Team orientation conflict")
        target=3 if m[4]=="indoor" else 2
        if max(home,away)!=target or not 0<=min(home,away)<target:
            raise ValueError("Unsupported regulation totals")
        if m[0] in ("cancelled","postponed"):
            raise ValueError("Match status requires review")
        if m[0]=="completed" and (m[1],m[2])!=(home,away):
            raise ValueError("Completed result conflict")
        prior=conn.execute("SELECT max(observed_at) FROM vb2_result_observations WHERE match_id=?",(mid,)).fetchone()[0]
        if prior is not None and obs<prior:
            raise ValueError("Stale observation")
        old=conn.execute("""SELECT evidence_url,home_sets,away_sets FROM vb2_result_observations
            WHERE source_id=? AND match_id=? AND observed_at=?""",(source_id,mid,obs)).fetchone()
        if old is not None and tuple(old)!=(evidence,home,away):
            raise ValueError("Conflicting observation")
        if old is None:
            conn.execute("INSERT INTO vb2_result_observations VALUES(?,?,?,?,?,?)",(source_id,mid,obs,evidence,home,away))
        if m[0]=="completed":
            retained+=1
        else:
            conn.execute("UPDATE vb2_matches SET status='completed',home_sets=?,away_sets=? WHERE id=?",(home,away,mid))
            updated+=1
    return {"updated":updated,"retained":retained}

def refresh(conn, adapters, now):
    """Try ordered (source_id, fetch_callable) pairs, stopping at first success.

    Fetch callbacks must not write to the DB. Empty payloads are failures; they
    never delete local records. Each source has persistent exponential cooldown.
    Caller supplies a timezone-aware clock and must run one refresh at a time.
    """
    if conn.in_transaction:
        raise ValueError("Refresh requires a connection outside a transaction")
    clock=_stamp(now)
    stamp=_utc(now)
    attempts=[]
    for sid,fetch in adapters:
        _id(sid)
        try:
            _source(conn,sid)
        except PermissionError:
            attempts.append({"source_id":sid,"outcome":"not_authorized"})
            continue
        old=conn.execute("SELECT last_attempt,last_success,consecutive_failures,retry_after FROM vb2_refresh_health WHERE source_id=?",(sid,)).fetchone()
        if old and stamp<old[0]:
            raise ValueError("Refresh clock moved backwards")
        if old and old[3] and stamp<old[3]:
            attempts.append({"source_id":sid,"outcome":"cooldown"})
            continue
        try:
            rows=list(islice(fetch(),5001))
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                result=_apply(conn,sid,rows,stamp)
                conn.execute("""INSERT INTO vb2_refresh_health VALUES(?,?,?,0,NULL,'success')
                    ON CONFLICT(source_id) DO UPDATE SET last_attempt=excluded.last_attempt,
                    last_success=excluded.last_success,consecutive_failures=0,
                    retry_after=NULL,outcome='success'""",(sid,stamp,stamp))
            attempts.append({"source_id":sid,"outcome":"success",**result})
            return {"outcome":"success","source_id":sid,"attempts":attempts}
        except Exception as error:
            if conn.in_transaction:
                conn.rollback()
            failures=(old[2] if old else 0)+1
            retry=(clock+timedelta(minutes=min(360,15*2**min(failures-1,5)))).isoformat(timespec="microseconds")
            with conn:
                conn.execute("""INSERT INTO vb2_refresh_health VALUES(?,?,?,?,?,'failed')
                    ON CONFLICT(source_id) DO UPDATE SET last_attempt=excluded.last_attempt,
                    consecutive_failures=excluded.consecutive_failures,retry_after=excluded.retry_after,
                    outcome='failed'""",(sid,stamp,old[1] if old else None,failures,retry))
            attempts.append({"source_id":sid,"outcome":"failed","error_type":type(error).__name__})
    return {"outcome":"no_update","source_id":None,"attempts":attempts}
