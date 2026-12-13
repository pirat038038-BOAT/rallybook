"""Source-scoped team statistics. No provider requests or inferred totals."""
from volleyball_source_integration_v2 import resolve, _source, _stamp, _id, _text, migrate as migrate_bindings
from volleyball_priority_mapping_v6 import mapping
from volleyball_match_detail_v5 import migrate as migrate_detail
from volleyball_database_center import _rows
from urllib.parse import urlsplit

METRICS=("total_points","attack_points","attack_attempts","attack_errors","block_points","serve_aces","serve_attempts","serve_errors","reception_attempts","reception_positive","reception_errors","digs","assists")
DDL="""CREATE TABLE IF NOT EXISTS vb6_team_stats (
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 set_no INTEGER NOT NULL CHECK(set_no BETWEEN 0 AND 5),
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 """+",\n ".join(k+" INTEGER CHECK("+k+">=0)" for k in METRICS)+""",
 PRIMARY KEY(match_id,team_id,source_id,set_no)
);"""

def migrate(conn):
    migrate_bindings(conn)
    migrate_detail(conn)
    with conn:conn.execute(DDL)

def clean(values):
    if not isinstance(values,dict) or not values or set(values)-set(METRICS):raise ValueError("Unsupported metrics")
    m={k:values.get(k) for k in METRICS}
    if all(v is None for v in m.values()):raise ValueError("Empty metrics")
    if any(v is not None and (type(v) is not int or not 0<=v<=100000) for v in m.values()):raise ValueError("Invalid metric")
    for nums,den in ((("attack_points","attack_errors"),"attack_attempts"),(("serve_aces","serve_errors"),"serve_attempts"),(("reception_positive","reception_errors"),"reception_attempts")):
        if m[den] is not None and sum(m[k] for k in nums if m[k] is not None)>m[den]:raise ValueError("Counts exceed attempts")
    if m["total_points"] is not None and sum(m[k] for k in ("attack_points","block_points","serve_aces") if m[k] is not None)>m["total_points"]:raise ValueError("Scoring components exceed total")
    return m

def import_team_stats(conn,registry_key,source_id,external_season_id,external_match_id,*,rows,observed_at,evidence_url,now,dry_run=True):
    """Rows contain external_team_id, set_no (0=whole match), metrics.
    Both teams required for each supplied period; existing rows immutable.
    """
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    seen=_stamp(observed_at)
    if seen>_stamp(now):raise ValueError("Future observation")
    evidence=_text(evidence_url,2048)
    u=urlsplit(evidence)
    if u.scheme!="https" or not u.hostname or u.username or u.password:raise ValueError("HTTPS evidence required")
    if not isinstance(rows,list) or not 2<=len(rows)<=12:raise ValueError("Invalid paired batch")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:raise PermissionError("League/source not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:raise ValueError("Season mismatch")
        mid=resolve(conn,source_id,"match",external_match_id)
        m=conn.execute("""SELECT m.season_id,m.home_id,m.away_id,m.start_utc,m.status,m.home_sets,m.away_sets,c.gender,c.discipline
          FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id WHERE m.id=?""",(mid,)).fetchone()
        if not m or m[0]!=sid or m[4]!="completed" or not m[3] or _stamp(m[3])>seen or m[8]!="indoor":raise ValueError("Completed indoor fixture in season required")
        if type(m[5]) is not int or type(m[6]) is not int or max(m[5:7])!=3 or not 0<=min(m[5:7])<3:raise ValueError("Invalid final sets")
        count=m[5]+m[6]
        incoming={}
        for row in rows:
            tid=resolve(conn,source_id,"team",row["external_team_id"])
            no=row["set_no"]
            if tid not in m[1:3] or type(no) is not int or not 0<=no<=count or (tid,no) in incoming:raise ValueError("Team, set or duplicate conflict")
            scope=conn.execute("SELECT gender,discipline FROM vb2_teams WHERE id=?",(tid,)).fetchone()
            if not scope or tuple(scope)!=tuple(m[7:9]):raise ValueError("Team scope mismatch")
            incoming[tid,no]=clean(row["metrics"])
        for no in {n for _,n in incoming}:
            if any((tid,no) not in incoming for tid in m[1:3]):raise ValueError("Both teams required for each period")
        prior=_rows(conn,"SELECT * FROM vb6_team_stats WHERE match_id=? AND source_id=?",(mid,source_id))
        merged={(r["team_id"],r["set_no"]):{k:r[k] for k in METRICS} for r in prior}
        for key,values in incoming.items():
            if key in merged and merged[key]!=values:raise ValueError("Conflicting stored statistics")
            merged[key]=values
        for tid in m[1:3]:
            whole=merged.get((tid,0),{})
            for k,v in whole.items():
                if v is None:continue
                known=[merged[tid,n][k] for n in range(1,count+1) if (tid,n) in merged and merged[tid,n][k] is not None]
                if sum(known)>v or (len(known)==count and sum(known)!=v):raise ValueError("Set metrics contradict match total")
        added=0
        for (tid,no),values in incoming.items():
            key=(mid,tid,source_id,no)
            old=conn.execute("SELECT 1 FROM vb6_team_stats WHERE match_id=? AND team_id=? AND source_id=? AND set_no=?",key).fetchone()
            if old:continue
            payload=key+(seen.isoformat(),evidence)+tuple(values[k] for k in METRICS)
            conn.execute("INSERT INTO vb6_team_stats VALUES("+",".join("?" for _ in payload)+")",payload)
            added+=1
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"version":"6.12","dry_run":dry_run,"match_id":mid,"rows_added":added}
    except Exception:
        conn.rollback()
        raise

def comparison(conn,match_id,source_id,now,*,set_no=0):
    _id(match_id);_source(conn,source_id)
    if type(set_no) is not int or not 0<=set_no<=5:raise ValueError("Invalid period")
    cutoff=_stamp(now)
    m=conn.execute("SELECT home_id,away_id,start_utc,status FROM vb2_matches WHERE id=?",(match_id,)).fetchone()
    if not m:return None
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_team_stats'").fetchone():return None
    by_team={}
    for r in _rows(conn,"SELECT * FROM vb6_team_stats WHERE match_id=? AND source_id=? AND set_no=?",(match_id,source_id,set_no)):
        if m[2] and m[3]=="completed" and r["team_id"] in m[:2] and _stamp(m[2])<=_stamp(r["observed_at"])<cutoff:
            by_team[r["team_id"]]=r
    def metrics(r):
        v={k:r.get(k) for k in METRICS}
        def ratio(nums,den):
            return round(100*sum(v[k]*sign for k,sign in nums)/v[den],2) if v[den] and all(v[k] is not None for k,_ in nums) else None
        return {**v,"attack_success_percent":ratio((("attack_points",1),),"attack_attempts"),
            "attack_efficiency_percent":ratio((("attack_points",1),("attack_errors",-1)),"attack_attempts"),
            "serve_ace_percent":ratio((("serve_aces",1),),"serve_attempts"),
            "positive_reception_percent":ratio((("reception_positive",1),),"reception_attempts")}
    a,b=(metrics(by_team.get(t,{})) for t in m[:2])
    rows=[{"metric":k,"team_a":a[k],"team_b":b[k],"comparable":a[k] is not None and b[k] is not None} for k in a]
    return {"version":"6.12","match_id":match_id,"source_id":source_id,"set_no":set_no,"team_a_id":m[0],"team_b_id":m[1],"rows":rows,
        "paired_metrics":sum(r["comparable"] for r in rows),"metric_count":len(rows),
        "note":"Single source; null means unavailable. No inferred whole-match totals."}
