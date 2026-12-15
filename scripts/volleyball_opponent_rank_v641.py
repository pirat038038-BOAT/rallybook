"""V6.41 point-in-time opponent ranks for stored volleyball matches.

Both effective and observed standings timestamps must precede kickoff.
No current-rank substitution, cross-source merge, or inferred official rank.
Retrospective identity review is allowed as of report generation, not evidence
that the binding was known at kickoff. Results are current stored outcomes.
"""
import argparse
import json
import sqlite3
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve
from volleyball_upcoming_inventory_v638 import TH

def build(conn,now,*,start_day=None,days=90,priority=None,country=None,gender=None,
          league_key=None,season=None,team_id=None,source_id=None,phase=None,pool=None,
          page=1,page_size=50,registries=None):
    clock=_stamp(now)
    if type(days) is not int or not 1<=days<=3660:raise ValueError("Invalid days")
    start_day=start_day or (clock.astimezone(TH).date()-timedelta(days=days-1)).isoformat()
    day=date.fromisoformat(start_day)
    if day.isoformat()!=start_day:raise ValueError("Invalid date")
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W"):raise ValueError("Invalid scope")
    for v in (team_id,source_id):
        if v is not None and (type(v) is not int or v<1):raise ValueError("Invalid ID")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:
        raise ValueError("Invalid pagination")
    start=datetime.combine(day,datetime.min.time(),TH)
    end=start+timedelta(days=days)
    base=audit(conn,registries)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_matches","vb2_teams","vb6_standing_snapshots","vb6_standing_entries"}-tables)
    if missing:return {"version":"6.41","state":"schema_missing","missingTables":sorted(missing),
                       "targetCompetitions":base["targetCompetitions"],"verifiedSeasonCoveragePct":None}
    selected=[r for r in base["rows"] if (priority is None or priority==r["priority"])
        and (country is None or country==r["country"]) and (gender is None or gender==r["gender"])
        and (league_key is None or league_key==r["key"])]
    seasons={s["id"]:(r,s["label"]) for r in selected for s in r["seasons"] if season is None or season==s["label"]}
    links=defaultdict(set)
    for source,kind,external,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,
        a.canonical_id,a.observed_at,b.reviewed_at FROM vb2_source_records a
        JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources s ON s.id=a.source_id
        WHERE a.entity_type IN ('competition','season','team','match')
        AND s.import_permission IN ('owned','licensed','open_license')
        AND trim(s.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,source,kind,external)==cid:
                links[(kind,cid)].add(source)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    snapshots=defaultdict(lambda:defaultdict(list))
    for snap,sid,source,ph,po,effective,observed,url,name in conn.execute("""SELECT t.id,t.season_id,t.source_id,
        t.phase,t.pool,t.effective_at,t.observed_at,t.evidence_url,s.name FROM vb6_standing_snapshots t
        JOIN vb2_sources s ON s.id=t.source_id WHERE t.scope='overall'"""):
        if sid not in seasons or (source_id is not None and source!=source_id) or (phase is not None and phase!=ph) or (pool is not None and pool!=po):continue
        league,_=seasons[sid]
        if source not in (links[("competition",league["canonicalId"])] & links[("season",sid)]):continue
        try:
            eff,obs=_stamp(effective),_stamp(observed)
            if not eff<=obs<=clock or not ph.strip() or not po.strip():continue
            u=urlsplit(url)
            valid_url=u.scheme=="https" and bool(u.hostname) and not u.username and not u.password
        except (ValueError,TypeError,AttributeError,OverflowError):continue
        snapshots[sid][(source,ph,po)].append((obs,eff,snap,name,valid_url))
    for groups in snapshots.values():
        for values in groups.values():values.sort()
    cache={}
    def read_ranks(snap,source,g):
        key=(snap,source,g)
        if key not in cache:
            ranks={}
            for tid,rank,tg,disc in conn.execute("""SELECT e.team_id,e.rank,t.gender,t.discipline
                FROM vb6_standing_entries e LEFT JOIN vb2_teams t ON t.id=e.team_id WHERE e.snapshot_id=?""",(snap,)):
                if source not in links[("team",tid)] or tg!=g or disc!="indoor" or type(rank) is not int or rank<1:
                    ranks={};break
                ranks[tid]=rank
            cache[key]=ranks
        return cache[key]
    output=[];gaps=Counter();bands=defaultdict(Counter)
    for mid,sid,hid,aid,raw,h,a,hn,an,hg,ag,hd,ad in conn.execute("""SELECT m.id,m.season_id,m.home_id,m.away_id,
        m.start_utc,m.home_sets,m.away_sets,h.name,a.name,h.gender,a.gender,h.discipline,a.discipline
        FROM vb2_matches m LEFT JOIN vb2_teams h ON h.id=m.home_id LEFT JOIN vb2_teams a ON a.id=m.away_id
        WHERE m.status='completed'"""):
        if sid not in seasons or (team_id is not None and team_id not in (hid,aid)):continue
        league,label=seasons[sid]
        try:dt=_stamp(raw)
        except (ValueError,TypeError,AttributeError,OverflowError):
            gaps["undatedCompleted"]+=1;continue
        if dt>clock:gaps["futureCompleted"]+=1;continue
        if not start<=dt<end:continue
        if hg!=league["gender"] or ag!=league["gender"] or hd!="indoor" or ad!="indoor" or not hn or not an or hid==aid:
            gaps["scopeConflicts"]+=1;continue
        candidates=[]
        for group,values in snapshots[sid].items():
            # Tuple prefix strictly excludes observations at kickoff.
            eligible=values[:bisect_left(values,(dt,))]
            if eligible:candidates.append((group,max(eligible,key=lambda v:(v[1],v[0],v[2]))))
        rank_a=rank_b=snap_id=source_name=effective_at=observed_at=selected_phase=selected_pool=None
        state="no_pre_match_snapshot"
        if len(candidates)>1:state="ambiguous_table_scope"
        elif candidates:
            (source,ph,po),(obs,eff,snap,name,valid_url)=candidates[0]
            ranks=read_ranks(snap,source,league["gender"]) if valid_url else {}
            if not ranks:state="invalid_latest_snapshot"
            elif source not in (links[("match",mid)] & links[("team",hid)] & links[("team",aid)]):state="match_identity_review_required"
            elif hid not in ranks or aid not in ranks:state="team_missing_in_snapshot"
            else:
                state="rank_pair_available";rank_a,rank_b=ranks[hid],ranks[aid]
                snap_id,source_name=snap,name
                effective_at,observed_at=eff.isoformat(),obs.isoformat()
                selected_phase,selected_pool=ph,po
        valid=type(h) is int and type(a) is int and max(h,a)==3 and 0<=min(h,a)<3
        result_a=("W" if h>a else "L") if valid else None
        result_b=("L" if h>a else "W") if valid else None
        local=dt.astimezone(TH)
        row={"id":mid,"key":league["key"],"priority":league["priority"],"country":league["country"],"gender":league["gender"],
            "league":league["league"],"season":label,"date":local.date().isoformat(),"time":local.strftime("%H:%M"),
            "startUtc":dt.isoformat(),"homeId":hid,"awayId":aid,"teamA":hn,"teamB":an,
            "rankA":rank_a,"rankB":rank_b,"rankDifference":rank_b-rank_a if rank_a is not None else None,
            "score":f"{h}:{a}" if valid else None,"resultA":result_a,"resultB":result_b,
            "rankState":state,"snapshotId":snap_id,"source":source_name,"phase":selected_phase,"pool":selected_pool,
            "effectiveAt":effective_at,"observedAt":observed_at}
        output.append((dt,row))
        if state=="rank_pair_available" and valid and team_id is not None:
            opponent=rank_b if hid==team_id else rank_a
            outcome=result_a if hid==team_id else result_b
            band="1-5" if opponent<=5 else "6-10" if opponent<=10 else "11-20" if opponent<=20 else "21+"
            bands[band][outcome]+=1
    output.sort(key=lambda x:(x[0],x[1]["id"]),reverse=True)
    n=len(output);available=sum(r["rankState"]=="rank_pair_available" for _,r in output)
    per=defaultdict(Counter)
    for _,r in output:
        c=per[r["key"]];c["stored"]+=1;c["rankPairs"]+=int(r["rankState"]=="rank_pair_available")
    offset=(page-1)*page_size
    return {"version":"6.41","state":"audited","asOf":clock.isoformat(),"startDay":start_day,"days":days,
        "targetCompetitions":base["targetCompetitions"],"selectedCompetitions":len(selected),"total":n,
        "rankPairsAvailable":available,"rankPairStoredCoveragePct":round(100*available/n,2) if n else None,
        "additionalPairsTo90":max(0,(9*n+9)//10-available),
        "rankStates":dict(Counter(r["rankState"] for _,r in output)),"perLeague":{k:dict(c) for k,c in per.items()},
        "gaps":{k:gaps[k] for k in ("undatedCompleted","futureCompleted","scopeConflicts")},
        "opponentBands":[{"band":k,"wins":bands[k]["W"],"losses":bands[k]["L"],
            "played":sum(bands[k].values()),"winRatePct":round(100*bands[k]["W"]/sum(bands[k].values()),2)}
            for k in ("1-5","6-10","11-20","21+") if bands[k]],
        "page":page,"pageSize":page_size,"rows":[r for _,r in output[offset:offset+page_size]],
        "verifiedSeasonCoveragePct":None,
        "note":"Rank pair requires one unambiguous reviewed overall table observed and effective strictly before kickoff; select source/phase/pool when ambiguous. Rank difference is B minus A. Opponent bands use selected team's current stored valid results, not independently verified outcomes. Coverage is stored matches only."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--start-day");p.add_argument("--days",type=int,default=90)
    p.add_argument("--priority",choices=list("ABCD"));p.add_argument("--country");p.add_argument("--gender",choices=["M","W"])
    p.add_argument("--league-key");p.add_argument("--season");p.add_argument("--team-id",type=int)
    p.add_argument("--source-id",type=int);p.add_argument("--phase");p.add_argument("--pool");p.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now,start_day=a.start_day,days=a.days,priority=a.priority,country=a.country,
          gender=a.gender,league_key=a.league_key,season=a.season,team_id=a.team_id,source_id=a.source_id,
          phase=a.phase,pool=a.pool,page=a.page),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
