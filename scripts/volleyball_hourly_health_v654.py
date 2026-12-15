"""V6.54 scoped result refresh runner and hourly health audit.

Trusted adapters supply normalized records. No network or scheduling is enabled
by this module. Execute explicitly against an existing canonical DB; dry-run
by default. A successful retry is not proof that all league data is fresh.
"""
from collections import defaultdict,Counter
from datetime import timedelta
from itertools import islice
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp,resolve,_source
from volleyball_refresh_v2 import migrate as migrate_results,_apply,_utc

DDL="""CREATE TABLE IF NOT EXISTS vb654_refresh_attempts (
 id INTEGER PRIMARY KEY,
 league_key TEXT NOT NULL,
 season_id INTEGER NOT NULL REFERENCES vb2_seasons(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 attempted_at TEXT NOT NULL,
 outcome TEXT NOT NULL CHECK(outcome IN ('success','failed')),
 records INTEGER NOT NULL CHECK(records>=0),
 updated INTEGER NOT NULL CHECK(updated>=0),
 newest_observation TEXT,
 failure_count INTEGER NOT NULL CHECK(failure_count>=0),
 retry_after TEXT,
 error_type TEXT,
 UNIQUE(league_key,season_id,source_id,attempted_at)
);
CREATE INDEX IF NOT EXISTS vb654_refresh_scope ON vb654_refresh_attempts(league_key,season_id,source_id,attempted_at);
"""
def migrate(conn):
    if conn.in_transaction:raise ValueError("Clean connection required")
    migrate_results(conn)
    conn.executescript(DDL)

def scopes(conn,clock,base):
    links=defaultdict(set);ids={}
    for src,kind,ext,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,a.canonical_id,a.observed_at,b.reviewed_at
        FROM vb2_source_records a JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources z ON z.id=a.source_id WHERE a.entity_type IN ('competition','season','match','team')
        AND z.import_permission IN ('owned','licensed','open_license') AND trim(z.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,src,kind,ext)==cid:
                links[kind,cid].add(src);ids[src,kind,ext]=cid
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    eligible={}
    for r in base["rows"]:
        for s in r["seasons"]:
            for src in links["competition",r["canonicalId"]]&links["season",s["id"]]:
                eligible[r["key"],s["id"],src]=r
    return eligible,links,ids

def refresh(conn,now,*,league_key,season_id,source_id,fetch,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool or not callable(fetch):raise ValueError("Clean connection and adapter required")
    clock=_stamp(now);stamp=_utc(now)
    if type(season_id) is not int or season_id<1 or type(source_id) is not int or source_id<1:raise ValueError("Invalid scope ID")
    base=audit(conn)
    if base["state"]!="audited":raise ValueError("Canonical schema unavailable")
    _source(conn,source_id)
    eligible,links,ids=scopes(conn,clock,base)
    key=(league_key,season_id,source_id)
    if key not in eligible:raise PermissionError("Reviewed common competition and season source required")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb654_refresh_attempts'").fetchone():raise ValueError("Run explicit schema migration first")
    previous=conn.execute("SELECT attempted_at,failure_count,retry_after FROM vb654_refresh_attempts WHERE league_key=? AND season_id=? AND source_id=? ORDER BY attempted_at DESC LIMIT 1",key).fetchone()
    if previous and _stamp(previous[0])>=clock:raise ValueError("Attempt time must increase")
    if previous and previous[2] and _stamp(previous[2])>clock:return {"outcome":"cooldown","retryAfter":previous[2],"dryRun":dry_run}
    if previous and not dry_run and clock-_stamp(previous[0])<timedelta(hours=1) and previous[1]==0:
        return {"outcome":"not_due","dryRun":False}
    try:
        rows=list(islice(fetch(),5001))
        if not 1<=len(rows)<=5000:raise ValueError("Empty or oversized batch")
        conn.execute("BEGIN IMMEDIATE")
        for r in rows:
            mid=ids.get((source_id,"match",r["external_id"]))
            m=conn.execute("SELECT season_id,home_id,away_id FROM vb2_matches WHERE id=?",(mid,)).fetchone()
            if not m or m[0]!=season_id or source_id not in links["team",m[1]]&links["team",m[2]]:raise ValueError("Match outside reviewed scope")
            if (ids.get((source_id,"team",r["home_external_id"])),ids.get((source_id,"team",r["away_external_id"])))!=(m[1],m[2]):raise ValueError("Team orientation")
        result=_apply(conn,source_id,rows,stamp)
        latest=max(_utc(r["observed_at"]) for r in rows)
        conn.execute("""INSERT INTO vb654_refresh_attempts(league_key,season_id,source_id,attempted_at,outcome,records,updated,newest_observation,failure_count,retry_after,error_type)
            VALUES(?,?,?,?,'success',?,?,?,0,NULL,NULL)""",(*key,stamp,len(rows),result["updated"],latest))
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"outcome":"success","dryRun":dry_run,"records":len(rows),"newestObservation":latest,**result}
    except Exception as exc:
        if conn.in_transaction:conn.rollback()
        failures=(previous[1] if previous else 0)+1
        retry=_utc((clock+timedelta(minutes=min(360,15*2**min(failures-1,5)))).isoformat())
        if not dry_run:
            with conn:
                conn.execute("""INSERT INTO vb654_refresh_attempts(league_key,season_id,source_id,attempted_at,outcome,records,updated,newest_observation,failure_count,retry_after,error_type)
                    VALUES(?,?,?,?,'failed',0,0,NULL,?,?,?)""",(*key,stamp,failures,retry,type(exc).__name__))
        return {"outcome":"failed","dryRun":dry_run,"failureCount":failures,"retryAfter":retry,"errorType":type(exc).__name__}

def build(conn,now,*,priority=None,country=None,gender=None,league_key=None,page=1,page_size=50):
    clock=_stamp(now)
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W") or type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:raise ValueError("Invalid filter")
    base=audit(conn)
    if base["state"]!="audited":return base
    eligible,_,_=scopes(conn,clock,base)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    ledger="vb654_refresh_attempts" in tables
    names=dict(conn.execute("SELECT id,name FROM vb2_sources"))
    history=defaultdict(list)
    if ledger:
        for key,sid,src,at,outcome,n,updated,obs,fail,retry,err in conn.execute("SELECT league_key,season_id,source_id,attempted_at,outcome,records,updated,newest_observation,failure_count,retry_after,error_type FROM vb654_refresh_attempts ORDER BY attempted_at DESC,id DESC"):
            try:
                t=_stamp(at)
                if t>clock:continue
                o=_stamp(obs) if obs else None
                rt=_stamp(retry) if retry else None
                if o and o>t:continue
            except (ValueError,TypeError,OverflowError):continue
            history[key,sid,src].append((t,outcome,n,updated,o,fail,rt,err))
    rows=[]
    for r in base["rows"]:
        if any(v is not None and r[k]!=v for k,v in (("priority",priority),("country",country),("gender",gender),("key",league_key))):continue
        meta={k:r[k] for k in ("key","priority","country","gender","league")}
        found=[(sid,src) for k,sid,src in eligible if k==r["key"]]
        if not found:
            rows.append({**meta,"state":"no_reviewed_season_source","seasonId":None,"source":None});continue
        for sid,src in sorted(found):
            h=history[r["key"],sid,src]
            current=h[0] if h else None
            success=next((v for v in h if v[1]=="success"),None)
            last=success[0] if success else None
            newest=max((v[4] for v in h if v[1]=="success" and v[4] is not None),default=None)
            state="ledger_missing" if not ledger else "never_attempted" if not h else "cooldown" if current[6] and current[6]>clock else "retry_due" if current[1]=="failed" else "hourly_attempt_due" if clock-current[0]>=timedelta(hours=1) else "recent_success"
            rows.append({**meta,"seasonId":sid,"sourceId":src,"source":names[src],"state":state,
                "lastAttempt":current[0].isoformat() if current else None,"lastSuccess":last.isoformat() if last else None,
                "lastSuccessAgeMinutes":round((clock-last).total_seconds()/60,2) if last else None,
                "newestResultObservation":newest.isoformat() if newest else None,
                "observationAgeMinutes":round((clock-newest).total_seconds()/60,2) if newest else None,
                "lastRecords":current[2] if current else None,"lastUpdated":current[3] if current else None,
                "consecutiveFailures":current[5] if current else None,"retryAfter":current[6].isoformat() if current and current[6] else None,
                "lastErrorType":current[7] if current else None,"attemptCount":len(h)})
    rows.sort(key=lambda r:(r["priority"],r["key"],r["seasonId"] or 0,r.get("sourceId") or 0))
    return {"version":"6.54","state":"audited","asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],
        "ledgerAvailable":ledger,"states":dict(Counter(r["state"] for r in rows)),"total":len(rows),"page":page,"pageSize":page_size,
        "rows":rows[(page-1)*page_size:page*page_size],"note":"Result refresh scope only. Recent successful import attempt does not prove current fixture, odds, rankings or all-column freshness. No scheduler or adapter activation; missing ledger is not success."}

def main():
    import argparse,json,sqlite3
    from pathlib import Path
    from datetime import datetime,timezone
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--league-key");p.add_argument("--season-id",type=int);p.add_argument("--source-id",type=int)
    p.add_argument("--input",type=Path,help="Trusted normalized JSON result list")
    p.add_argument("--apply",action="store_true",help="Explicitly commit results and attempt history")
    p.add_argument("--init",action="store_true",help="Explicitly migrate existing DB; no import")
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing canonical DB required")
    if a.init and (a.input or a.apply):p.error("Migration must run separately")
    if a.apply and not a.input:p.error("--apply requires an input batch")
    if a.input and not all((a.league_key,a.season_id,a.source_id)):p.error("Explicit league, season and source required")
    mode="rw" if a.init or a.input else "ro"
    c=sqlite3.connect(a.db.resolve().as_uri()+"?mode="+mode,uri=True)
    try:
        if a.init:
            migrate(c);result={"state":"schema_initialized"}
        elif a.input:
            def fetch():
                with a.input.open("rb") as f:raw=f.read(16*1024*1024+1)
                if len(raw)>16*1024*1024:raise ValueError("Oversized input")
                doc=json.loads(raw)
                if not isinstance(doc,list):raise ValueError("JSON list required")
                return doc
            result=refresh(c,a.now,league_key=a.league_key,season_id=a.season_id,source_id=a.source_id,fetch=fetch,dry_run=not a.apply)
        else:
            c.execute("PRAGMA query_only=ON")
            result=build(c,a.now,league_key=a.league_key)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result.get("outcome")=="failed":raise SystemExit(1)
    finally:c.close()
if __name__=="__main__":main()
