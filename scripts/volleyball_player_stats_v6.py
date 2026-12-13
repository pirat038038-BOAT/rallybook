"""Read and import evidence-backed player statistics; no provider calls."""
from volleyball_source_integration_v2 import resolve, _source, _stamp, _id, migrate as migrate_bindings
from volleyball_player_statistics_v2 import METRICS, migrate as migrate_players, import_appearance
from volleyball_database_center import _rows
from volleyball_priority_mapping_v6 import mapping

SET_METRICS=tuple(k for k in METRICS if k!="sets_played")+("serve_errors","digs","assists")
DDL="""CREATE TABLE IF NOT EXISTS vb6_player_set_stats (
 match_id INTEGER NOT NULL,
 person_id INTEGER NOT NULL,
 source_id INTEGER NOT NULL,
 set_no INTEGER NOT NULL CHECK(set_no BETWEEN 1 AND 5),
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 """+",\n ".join(k+" INTEGER CHECK("+k+">=0)" for k in SET_METRICS)+""",
 PRIMARY KEY(match_id,person_id,source_id,set_no),
 FOREIGN KEY(match_id,person_id,source_id) REFERENCES vb2_player_match_stats(match_id,person_id,source_id)
);"""
def migrate(conn):
    migrate_bindings(conn)
    migrate_players(conn)
    with conn:conn.execute(DDL)

def clean_metrics(metrics,keys):
    if not isinstance(metrics,dict) or set(metrics)-set(keys):raise ValueError("Unsupported metrics")
    m={k:metrics.get(k) for k in keys}
    if any(v is not None and (type(v) is not int or not 0<=v<=100000) for v in m.values()):raise ValueError("Invalid metric")
    for a,b in (("attack_points","attack_attempts"),("attack_errors","attack_attempts"),("reception_positive","reception_attempts")):
        if m[a] is not None and m[b] is not None and m[a]>m[b]:raise ValueError("Metric exceeds attempts")
    if all(m[k] is not None for k in ("attack_points","attack_errors","attack_attempts")) and m["attack_points"]+m["attack_errors"]>m["attack_attempts"]:raise ValueError("Attack counts conflict")
    if all(m[k] is not None for k in ("total_points","attack_points","block_points","serve_aces")) and m["total_points"]!=m["attack_points"]+m["block_points"]+m["serve_aces"]:raise ValueError("Points conflict")
    return m

def import_stats(conn,registry_key,source_id,external_season_id,external_match_id,external_person_id,external_team_id,
                 *,observed_at,evidence_url,metrics,sets,now,appearance_confirmed,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    seen=_stamp(observed_at)
    if seen>_stamp(now):raise ValueError("Future observation")
    if appearance_confirmed is not True:raise ValueError("Explicit appearance required")
    totals=clean_metrics(metrics,METRICS)
    if not isinstance(sets,list) or len(sets)>5:raise ValueError("Invalid set rows")
    detail={}
    for r in sets:
        no=r["set_no"]
        if type(no) is not int or not 1<=no<=5 or no in detail:raise ValueError("Duplicate or invalid set")
        detail[no]=clean_metrics(r["metrics"],SET_METRICS)
    if totals["sets_played"] is not None and len(detail)>totals["sets_played"]:raise ValueError("Set appearances exceed reported total")
    for k in METRICS:
        if k=="sets_played" or totals[k] is None:continue
        known=[m[k] for m in detail.values() if m[k] is not None]
        if sum(known)>totals[k]:raise ValueError("Set sum exceeds match total")
        if totals["sets_played"] is not None and len(known)==totals["sets_played"] and sum(known)!=totals[k]:raise ValueError("Complete set sum contradicts match total")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:raise PermissionError("League/source not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {r["id"] for r in eligible[0]["seasons"]}:raise ValueError("Season mismatch")
        mid=resolve(conn,source_id,"match",external_match_id)
        pid=resolve(conn,source_id,"person",external_person_id)
        tid=resolve(conn,source_id,"team",external_team_id)
        if None in (mid,pid,tid):raise ValueError("Reviewed identities required")
        row=conn.execute("SELECT season_id,start_utc,home_sets,away_sets FROM vb2_matches WHERE id=?",(mid,)).fetchone()
        if not row or row[0]!=sid or not row[1] or _stamp(row[1])>seen:raise ValueError("Match scope or observation mismatch")
        if detail and (row[2] is None or row[3] is None or max(detail)>row[2]+row[3]):raise ValueError("Set outside match")
        import_appearance(conn,match_id=mid,person_id=pid,team_id=tid,source_id=source_id,evidence_url=evidence_url,
            observed_at=seen.isoformat(),metrics=totals,appearance_confirmed=True)
        columns="observed_at,evidence_url,"+",".join(SET_METRICS)
        added=0
        for no,m in detail.items():
            key=(mid,pid,source_id,no)
            values=(seen.isoformat(),evidence_url,*(m[k] for k in SET_METRICS))
            old=conn.execute("SELECT "+columns+" FROM vb6_player_set_stats WHERE match_id=? AND person_id=? AND source_id=? AND set_no=?",key).fetchone()
            if old is not None and tuple(old)!=values:raise ValueError("Set observation conflict")
            if old is None:
                conn.execute("INSERT INTO vb6_player_set_stats(match_id,person_id,source_id,set_no,"+columns+") VALUES("+",".join("?" for _ in key+values)+")",key+values)
                added+=1
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"dry_run":dry_run,"person_id":pid,"match_id":mid,"set_rows_added":added}
    except Exception:
        conn.rollback()
        raise

def summary(rows,keys):
    out={}
    for k in keys:
        vals=[r[k] for r in rows if r[k] is not None]
        out[k]={"sum":sum(vals) if vals else None,"observed":len(vals),
                "average":round(sum(vals)/len(vals),2) if vals else None,
                "coverage_percent":round(100*len(vals)/len(rows),2) if rows else None}
    def ratio(nums,den):
        pairs=[r for r in rows if r[den] is not None and all(r[k] is not None for k,_ in nums)]
        attempts=sum(r[den] for r in pairs)
        return {"percent":round(100*sum(sum(r[k]*sign for k,sign in nums) for r in pairs)/attempts,2) if attempts else None,"paired_rows":len(pairs)}
    return {"rows":len(rows),"metrics":out,"attack_efficiency":ratio((("attack_points",1),("attack_errors",-1)),"attack_attempts"),
            "positive_reception":ratio((("reception_positive",1),),"reception_attempts")}

def player_form(conn,person_id,source_id,now,*,competition_id=None,season_id=None,team_id=None,window=10,side="overall",set_no=None):
    _id(person_id);_source(conn,source_id)
    if window not in (5,10,15,20,25,"all") or side not in ("overall","home","away"):raise ValueError("Invalid filter")
    if set_no is not None and (type(set_no) is not int or not 1<=set_no<=5):raise ValueError("Invalid set")
    clock=_stamp(now)
    params=[person_id,source_id]
    where="p.person_id=? AND p.source_id=? AND m.status='completed' AND p.team_id IN (m.home_id,m.away_id)"
    for key,value in (("s.competition_id",competition_id),("m.season_id",season_id),("p.team_id",team_id)):
        if value is not None:where+=" AND "+key+"=?";params.append(_id(value))
    if side!="overall":where+=" AND p.team_id=m."+("home_id" if side=="home" else "away_id")
    rows=_rows(conn,"SELECT p.*,m.start_utc,m.season_id,s.competition_id,t.name AS team FROM vb2_player_match_stats p JOIN vb2_matches m ON m.id=p.match_id JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_teams t ON t.id=p.team_id WHERE "+where,params)
    eligible=[]
    for r in rows:
        try:
            start,seen=_stamp(r["start_utc"]),_stamp(r["observed_at"])
        except (ValueError,TypeError,AttributeError,OverflowError):continue
        if start<=seen<clock:eligible.append(r)
    eligible.sort(key=lambda r:(_stamp(r["start_utc"]),r["match_id"]),reverse=True)
    selected=eligible if window=="all" else eligible[:window]
    result=summary(selected,METRICS)
    paired=[r for r in selected if r["total_points"] is not None and r["sets_played"] is not None]
    played_sets=sum(r["sets_played"] for r in paired)
    result["points_per_set"]=round(sum(r["total_points"] for r in paired)/played_sets,2) if played_sets else None
    result["points_per_set_paired_matches"]=len(paired)
    per_set=[]
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_player_set_stats'").fetchone():
        match_index={r["match_id"]:r for r in selected}
        for r in _rows(conn,"SELECT * FROM vb6_player_set_stats WHERE person_id=? AND source_id=?",(person_id,source_id)):
            match=match_index.get(r["match_id"])
            if match and _stamp(match["start_utc"])<=_stamp(r["observed_at"])<clock and (set_no is None or r["set_no"]==set_no):
                per_set.append(r)
    return {"version":"6.11","person_id":person_id,"source_id":source_id,"window":window,"side":side,"eligible_matches":len(eligible),
        "match_summary":result,"match_history":selected[:200],"history_truncated":len(selected)>200,
        "set_analysis":{str(n):summary([r for r in per_set if r["set_no"]==n],SET_METRICS) for n in ([set_no] if set_no else range(1,6))},
        "matches_with_set_evidence":len({r["match_id"] for r in per_set}),
        "note":"Coverage is among stored observations only; not all actual appearances. Home/away is nominal."}
