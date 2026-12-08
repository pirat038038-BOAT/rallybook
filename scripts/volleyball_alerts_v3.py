"""V3.3 persistent local alert center. No network delivery or scheduler."""
import json
from volleyball_refresh_v2 import migrate as migrate_refresh, _utc
from volleyball_quality_v2 import quality_report
from volleyball_database_center import _rows
from volleyball_source_integration_v2 import _stamp

DDL="""
CREATE TABLE IF NOT EXISTS vb2_alerts (
 alert_key TEXT PRIMARY KEY,
 severity TEXT NOT NULL CHECK(severity IN ('warning','critical')),
 code TEXT NOT NULL,
 detail_json TEXT NOT NULL,
 first_seen TEXT NOT NULL,
 last_seen TEXT NOT NULL,
 resolved_at TEXT,
 occurrences INTEGER NOT NULL CHECK(occurrences>0)
);
CREATE TABLE IF NOT EXISTS vb2_alert_runs (
 checked_at TEXT PRIMARY KEY,
 match_count INTEGER NOT NULL CHECK(match_count>=0)
);
CREATE INDEX IF NOT EXISTS vb2_alert_active ON vb2_alerts(resolved_at,severity,last_seen);
"""

def migrate(conn):
    migrate_refresh(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise

def evaluate(conn, now, *, stale_after_minutes=120, minimum_set_percent=80,
             drop_percent=10, backup_state=None):
    """Evaluate one monitoring run transactionally; repeated timestamps rejected.

    backup_state is an optional operator-supplied verified status, not a probe.
    No assumptions about provider quota, credentials, or global coverage.
    """
    if conn.in_transaction:
        raise ValueError("Monitoring requires a connection outside a transaction")
    if type(minimum_set_percent) is not int or not 0<=minimum_set_percent<=100:
        raise ValueError("Invalid completeness threshold")
    if type(drop_percent) is not int or not 1<=drop_percent<=100:
        raise ValueError("Invalid drop threshold")
    if backup_state not in (None,"verified","failed"):
        raise ValueError("Invalid backup state")
    stamp=_utc(now)
    pending={}
    def add(key,severity,code,detail):
        pending[key]=(severity,code,json.dumps(detail,sort_keys=True,ensure_ascii=False))
    conn.execute("BEGIN IMMEDIATE")
    try:
        old=conn.execute("SELECT checked_at,match_count FROM vb2_alert_runs ORDER BY checked_at DESC LIMIT 1").fetchone()
        if old and stamp<=old[0]:
            raise ValueError("Monitoring clock must advance")
        report=quality_report(conn,now,stale_after_minutes)
        for s in report["sources"]:
            state=s["health_state"]
            if state in ("stale","recent_failure","never_successful","invalid_timestamp"):
                add("source:"+str(s["source_id"]),"critical" if state in ("stale","invalid_timestamp") else "warning",
                    "source_health",{"source_id":s["source_id"],"name":s["name"],"state":state,
                    "last_success":s["last_success"],"consecutive_failures":s["consecutive_failures"]})
        for g in report["groups"]:
            rate=g["complete_set_percent"]
            if rate is not None and rate<minimum_set_percent:
                add("sets:"+str(g["season_id"]),"warning","low_set_completeness",
                    {"season_id":g["season_id"],"competition":g["competition"],"percent":rate,
                     "completed":g["completed"],"threshold":minimum_set_percent})
        count=report["totals"]["matches"]
        # Preserve the previous baseline while the loss remains unresolved.
        prior_drop=conn.execute("SELECT detail_json FROM vb2_alerts WHERE alert_key='match_drop' AND resolved_at IS NULL").fetchone()
        baseline=old[1] if old else 0
        if prior_drop:
            baseline=max(baseline,json.loads(prior_drop[0])["baseline"])
        if baseline and (baseline-count)*100>=baseline*drop_percent:
            add("match_drop","critical","match_count_drop",{"baseline":baseline,"current":count,"threshold":drop_percent})
        if backup_state=="failed":
            add("backup","critical","backup_failed",{"state":"failed"})
        existing={r[0] for r in conn.execute("SELECT alert_key FROM vb2_alerts WHERE resolved_at IS NULL")}
        for key,(severity,code,detail) in pending.items():
            conn.execute("""INSERT INTO vb2_alerts VALUES(?,?,?,?,?,?,NULL,1)
                ON CONFLICT(alert_key) DO UPDATE SET severity=excluded.severity,code=excluded.code,
                detail_json=excluded.detail_json,
                first_seen=CASE WHEN vb2_alerts.resolved_at IS NOT NULL THEN excluded.first_seen ELSE vb2_alerts.first_seen END,
                last_seen=excluded.last_seen,resolved_at=NULL,
                occurrences=CASE WHEN vb2_alerts.resolved_at IS NOT NULL THEN 1 ELSE vb2_alerts.occurrences+1 END""",
                (key,severity,code,detail,stamp,stamp))
        resolved=existing-set(pending)
        if backup_state is None:
            resolved.discard("backup")
        for key in resolved:
            conn.execute("UPDATE vb2_alerts SET resolved_at=? WHERE alert_key=?",(stamp,key))
        conn.execute("INSERT INTO vb2_alert_runs VALUES(?,?)",(stamp,count))
        conn.commit()
        return {"checked_at":stamp,"new_or_reopened":len(set(pending)-existing),
                "resolved":len(resolved),"active":conn.execute("SELECT count(*) FROM vb2_alerts WHERE resolved_at IS NULL").fetchone()[0]}
    except Exception:
        conn.rollback()
        raise

def alerts(conn, active_only=True, page=1, page_size=50):
    if type(active_only) is not bool or type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=200:
        raise ValueError("Invalid pagination or filter")
    where=" WHERE resolved_at IS NULL" if active_only else ""
    total=conn.execute("SELECT count(*) FROM vb2_alerts"+where).fetchone()[0]
    rows=_rows(conn,"SELECT * FROM vb2_alerts"+where+" ORDER BY (resolved_at IS NOT NULL), CASE severity WHEN 'critical' THEN 0 ELSE 1 END,last_seen DESC,alert_key LIMIT ? OFFSET ?",(page_size,(page-1)*page_size))
    return {"total":total,"page":page,"page_size":page_size,"rows":rows}
