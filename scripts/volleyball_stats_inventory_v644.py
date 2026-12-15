"""V6.44 source-scoped player/team statistics and lineup readiness.

Read only. Count only authorized reviewed records with valid timing and identity.
A match with player stats is not necessarily a complete roster or box score.
"""
import json
import argparse
import sqlite3
from collections import defaultdict, Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve
from volleyball_player_stats_v6 import METRICS as PLAYER_METRICS, clean_metrics
from volleyball_team_stats_v6 import METRICS as TEAM_METRICS, clean as clean_team

def build(conn,now,*,priority=None,country=None,gender=None,league_key=None,season=None,
          source_id=None,match_id=None,page=1,page_size=50,registries=None):
    clock=_stamp(now)
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W"):raise ValueError("Invalid scope")
    for v in (source_id,match_id):
        if v is not None and (type(v) is not int or v<1):raise ValueError("Invalid ID")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:raise ValueError("Invalid page")
    base=audit(conn,registries)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_matches","vb2_teams","vb2_people"}-tables)
    if missing:return {"version":"6.44","state":"schema_missing","missingTables":sorted(missing),"targetCompetitions":base["targetCompetitions"]}
    optional={"vb2_player_match_stats","vb6_team_stats","vb6_lineup_snapshots","vb6_lineup_players","vb6_substitution_events"}
    selected=[r for r in base["rows"] if (priority is None or r["priority"]==priority) and (country is None or r["country"]==country)
        and (gender is None or r["gender"]==gender) and (league_key is None or r["key"]==league_key)]
    seasons={s["id"]:(r,s["label"]) for r in selected for s in r["seasons"] if season is None or s["label"]==season}
    links=defaultdict(set)
    for src,kind,ext,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,a.canonical_id,a.observed_at,b.reviewed_at
        FROM vb2_source_records a JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources s ON s.id=a.source_id WHERE s.import_permission IN ('owned','licensed','open_license')
        AND trim(s.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,src,kind,ext)==cid:links[(kind,cid)].add(src)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    matches={};gaps=Counter()
    for mid,sid,h,a,start,hs,aws,hn,an,hg,ag,hd,ad in conn.execute("""SELECT m.id,m.season_id,m.home_id,m.away_id,m.start_utc,m.home_sets,m.away_sets,
        h.name,a.name,h.gender,a.gender,h.discipline,a.discipline FROM vb2_matches m
        LEFT JOIN vb2_teams h ON h.id=m.home_id LEFT JOIN vb2_teams a ON a.id=m.away_id WHERE m.status='completed'"""):
        if sid not in seasons or (match_id is not None and mid!=match_id):continue
        r,label=seasons[sid]
        try:dt=_stamp(start)
        except (ValueError,TypeError,AttributeError,OverflowError):gaps["invalidFixture"]+=1;continue
        if dt>=clock or hg!=r["gender"] or ag!=r["gender"] or hd!="indoor" or ad!="indoor" or not hn or not an or h==a or type(hs) is not int or type(aws) is not int or max(hs,aws)!=3 or not 0<=min(hs,aws)<3:
            gaps["invalidFixture"]+=1;continue
        common=links[("competition",r["canonicalId"])] & links[("season",sid)] & links[("match",mid)] & links[("team",h)] & links[("team",a)]
        matches[mid]=({"id":mid,**{k:r[k] for k in ("key","priority","country","gender","league")},"season":label,"startUtc":dt.isoformat(),"teamA":hn,"teamB":an},dt,h,a,hs+aws,common)
    people={r[0]:r[1] for r in conn.execute("SELECT id,name FROM vb2_people WHERE role='player'")}
    sources=dict(conn.execute("SELECT id,name FROM vb2_sources"))
    data=defaultdict(lambda:{"players":[],"team":{},"lineup":{}})
    def eligible(mid,tid,src,seen,url):
        m=matches.get(mid)
        if m is None or (source_id is not None and src!=source_id):return False
        try:
            u=urlsplit(url)
            return tid in m[2:4] and src in m[5] and m[1]<=_stamp(seen)<clock and u.scheme=="https" and bool(u.hostname) and not u.username and not u.password
        except (ValueError,TypeError,AttributeError,OverflowError):return False
    if "vb2_player_match_stats" in tables:
        for mid,pid,tid,src,seen,url,*vals in conn.execute("SELECT match_id,person_id,team_id,source_id,observed_at,evidence_url,"+",".join(PLAYER_METRICS)+" FROM vb2_player_match_stats"):
            if mid not in matches or (source_id is not None and src!=source_id):continue
            try:
                if not eligible(mid,tid,src,seen,url) or pid not in people or src not in links[("person",pid)]:raise ValueError("Identity")
                metrics=clean_metrics(dict(zip(PLAYER_METRICS,vals)),PLAYER_METRICS)
                if metrics["sets_played"] is not None and not 1<=metrics["sets_played"]<=matches[mid][4]:raise ValueError("Sets")
                if all(v is None for v in metrics.values()):raise ValueError("Empty metrics")
            except ValueError:gaps["rejectedPlayerRows"]+=1;continue
            data[mid,src]["players"].append({"personId":pid,"player":people[pid],"teamId":tid,**metrics})
    if "vb6_team_stats" in tables:
        for mid,tid,src,no,seen,url,*vals in conn.execute("SELECT match_id,team_id,source_id,set_no,observed_at,evidence_url,"+",".join(TEAM_METRICS)+" FROM vb6_team_stats"):
            if mid not in matches or (source_id is not None and src!=source_id):continue
            try:
                if not eligible(mid,tid,src,seen,url) or type(no) is not int or not 0<=no<=matches[mid][4]:raise ValueError("Scope")
                metrics=clean_team(dict(zip(TEAM_METRICS,vals)))
            except ValueError:gaps["rejectedTeamRows"]+=1;continue
            data[mid,src]["team"][tid,no]=metrics
    if {"vb6_lineup_snapshots","vb6_lineup_players","vb6_substitution_events"}<=tables:
        latest={}
        for snap,mid,tid,src,no,seen,url in conn.execute("SELECT id,match_id,team_id,source_id,set_no,observed_at,evidence_url FROM vb6_lineup_snapshots"):
            if mid not in matches or (source_id is not None and src!=source_id):continue
            try:
                t=_stamp(seen)
                if t>=clock:continue
            except (ValueError,TypeError,AttributeError,OverflowError):gaps["rejectedLineups"]+=1;continue
            k=(mid,tid,src,no)
            if k not in latest or (t,snap)>latest[k][:2]:latest[k]=(t,snap,seen,url)
        for (mid,tid,src,no),(t,snap,seen,url) in latest.items():
            players=list(conn.execute("SELECT person_id,role,rotation_position,jersey FROM vb6_lineup_players WHERE snapshot_id=?",(snap,)))
            if not eligible(mid,tid,src,seen,url) or type(no) is not int or not 1<=no<=matches[mid][4] or len(players)>30 or any(p not in people or src not in links[("person",p)] for p,_,_,_ in players) or sorted(pos for _,role,pos,_ in players if role=="starter")!=list(range(1,7)):
                gaps["rejectedLineups"]+=1;continue
            data[mid,src]["lineup"][tid,no]={"snapshotId":snap,"players":len(players),"starters":6,"reserves":sum(r[1]=="reserve" for r in players),"liberos":sum(r[1]=="libero" for r in players)}
    rows=[];available=defaultdict(set);details=[]
    for (mid,src),d in sorted(data.items()):
        meta,dt,h,a,n,_=matches[mid]
        paired=[k for k in range(n+1) if (h,k) in d["team"] and (a,k) in d["team"]]
        paired_lineups=[k for k in range(1,n+1) if (h,k) in d["lineup"] and (a,k) in d["lineup"]]
        whole=sum(d["team"][h,0][k] is not None and d["team"][a,0][k] is not None for k in TEAM_METRICS) if 0 in paired else 0
        if d["players"]:available["playerStats"].add(mid)
        if whole:available["pairedMatchTeamStats"].add(mid)
        if any(k>0 for k in paired):available["pairedSetTeamStats"].add(mid)
        if paired_lineups:available["pairedLineups"].add(mid)
        if len(paired_lineups)==n:available["allSetLineups"].add(mid)
        rows.append({**meta,"sourceId":src,"source":sources[src],"playerRowsA":sum(p["teamId"]==h for p in d["players"]),
            "playerRowsB":sum(p["teamId"]==a for p in d["players"]),"pairedMatchMetrics":whole,
            "pairedSetPeriods":sum(k>0 for k in paired),"pairedLineupSets":len(paired_lineups),"playedSets":n})
        if match_id is not None:
            details.append({"matchId":mid,"sourceId":src,"players":d["players"],
                "teamStats":[{"teamId":tid,"setNo":no,**v} for (tid,no),v in sorted(d["team"].items())],
                "lineups":[{"teamId":tid,"setNo":no,**v} for (tid,no),v in sorted(d["lineup"].items())]})
    observed_ids={mid for mid,_ in data}
    for mid,m in matches.items():
        if mid not in observed_ids:
            rows.append({**m[0],"sourceId":None,"source":None,"playerRowsA":0,"playerRowsB":0,"pairedMatchMetrics":0,"pairedSetPeriods":0,"pairedLineupSets":0,"playedSets":m[4]})
    rows.sort(key=lambda r:(r["startUtc"],r["id"],r["sourceId"] or 0),reverse=True)
    n=len(matches);offset=(page-1)*page_size
    coverage={k:{"available":len(available[k]),"applicableStored":n,"percent":round(100*len(available[k])/n,2) if n else None,
        "additionalTo90":max(0,(9*n+9)//10-len(available[k]))} for k in ("playerStats","pairedMatchTeamStats","pairedSetTeamStats","pairedLineups","allSetLineups")}
    per=defaultdict(Counter)
    for mid,m in matches.items():
        c=per[m[0]["key"]];c["stored"]+=1
        for k in coverage:c[k]+=int(mid in available[k])
    return {"version":"6.44","state":"audited","targetCompetitions":base["targetCompetitions"],"storedMatches":n,
        "missingOptionalTables":sorted(optional-tables),"gaps":dict(gaps),"coverage":coverage,"perLeague":{k:dict(c) for k,c in per.items()},"total":len(rows),
        "page":page,"pageSize":page_size,"rows":rows[offset:offset+page_size],"details":details,"verifiedSeasonCoveragePct":None,
        "note":"Counts are per stored valid completed match. Player rows do not establish complete appearances; paired team metrics and lineups use one source only. Optional tables absent means unavailable, not zero real-world statistics. No official season coverage verified."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True);p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--match-id",type=int);p.add_argument("--source-id",type=int);p.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now,match_id=a.match_id,source_id=a.source_id,page=a.page),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
