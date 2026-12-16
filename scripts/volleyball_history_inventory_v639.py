"""V6.39: historical results inventory for all 250 roadmap targets.

Current stored results are not a historical as-of reconstruction. Evidence
is independently checked against reviewed source identity and observation time.
No writes, provider calls, or fabricated season completeness.
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve
from volleyball_performance_v655 import season_rows
from volleyball_archive_import_v3 import verified_sets
from volleyball_upcoming_inventory_v638 import TH

def build(conn,now,*,start_day=None,days=90,priority=None,country=None,
          gender=None,league_key=None,season=None,team_id=None,page=1,page_size=50,registries=None):
    clock=_stamp(now)
    if type(days) is not int or not 1<=days<=3660:raise ValueError("Invalid days")
    start_day=start_day or (clock.astimezone(TH).date()-timedelta(days=days-1)).isoformat()
    day=date.fromisoformat(start_day)
    if day.isoformat()!=start_day:raise ValueError("Invalid date")
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W"):raise ValueError("Invalid scope")
    if team_id is not None and (type(team_id) is not int or team_id<1):raise ValueError("Invalid team")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:
        raise ValueError("Invalid pagination")
    start=datetime.combine(day,datetime.min.time(),TH)
    end=start+timedelta(days=days)
    base=audit(conn,registries)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_matches","vb2_teams","vb2_set_scores"}-tables)
    if missing:return {"version":"6.39","state":"schema_missing","missingTables":sorted(missing),
                       "targetCompetitions":base["targetCompetitions"],"verifiedSeasonCoveragePct":None}
    selected=[r for r in base["rows"] if (priority is None or priority==r["priority"])
        and (country is None or country==r["country"]) and (gender is None or gender==r["gender"])
        and (league_key is None or league_key==r["key"])]
    seasons={s["id"]:(r,s["label"]) for r in selected for s in r["seasons"] if season is None or season==s["label"]}
    links=defaultdict(set)
    for source,kind,external,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,
      a.canonical_id,a.observed_at,b.reviewed_at FROM vb2_source_records a
      JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id) JOIN vb2_sources s ON s.id=a.source_id
      WHERE a.entity_type IN ('competition','season','team','match')
      AND s.import_permission IN ('owned','licensed','open_license')
      AND trim(s.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,source,kind,external)==cid:
                links[(kind,cid)].add(source)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    output=[];gaps=Counter()
    for mid,sid,hid,aid,raw,h,a,hn,an,hg,ag,hd,ad in season_rows(conn,"""SELECT m.id,m.season_id,m.home_id,m.away_id,
      m.start_utc,m.home_sets,m.away_sets,h.name,a.name,h.gender,a.gender,h.discipline,a.discipline
      FROM vb2_matches m LEFT JOIN vb2_teams h ON h.id=m.home_id LEFT JOIN vb2_teams a ON a.id=m.away_id
      WHERE {scope} AND m.status='completed'""",seasons):
        if sid not in seasons or (team_id is not None and team_id not in (hid,aid)):continue
        league,label=seasons[sid]
        try:dt=_stamp(raw)
        except (ValueError,TypeError,AttributeError,OverflowError):
            gaps["undatedCompleted"]+=1;continue
        if dt>clock:
            gaps["futureCompleted"]+=1;continue
        if not start<=dt<end:continue
        if hg!=league["gender"] or ag!=league["gender"] or hd!="indoor" or ad!="indoor" or not hn or not an or hid==aid:
            gaps["scopeConflicts"]+=1;continue
        valid=type(h) is int and type(a) is int and max(h,a)==3 and 0<=min(h,a)<3
        parts=[]
        if valid:
            raw_sets=list(conn.execute("SELECT set_no,home_points,away_points FROM vb2_set_scores WHERE match_id=? ORDER BY set_no",(mid,)))
            try:
                if [x[0] for x in raw_sets]==list(range(1,h+a+1)):
                    parts=verified_sets([[x[1] for x in raw_sets],[x[2] for x in raw_sets]],h,a,"indoor")
            except ValueError:pass
        common=(links[("competition",league["canonicalId"])] & links[("season",sid)]
                & links[("team",hid)] & links[("team",aid)] & links[("match",mid)])
        proofs=set();conflicts=False
        if "vb2_result_observations" in tables:
            for source,seen,url,oh,oa in conn.execute("SELECT source_id,observed_at,evidence_url,home_sets,away_sets FROM vb2_result_observations WHERE match_id=?",(mid,)):
                try:
                    parsed=urlsplit(url)
                    if source not in common or not dt<=_stamp(seen)<=clock or parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password:continue
                    if valid and (oh,oa)==(h,a):proofs.add(source)
                    else:conflicts=True
                except (ValueError,TypeError,AttributeError,OverflowError):continue
        # A valid score sequence alone does not establish source provenance.
        set_proofs=set();set_conflict=False
        if parts and "vb6_set_score_observations" in tables:
            groups=defaultdict(list)
            for source,seen,url,no,hp,ap in conn.execute("""SELECT source_id,observed_at,evidence_url,set_no,home_points,away_points
                FROM vb6_set_score_observations WHERE match_id=?""",(mid,)):
                try:
                    parsed=urlsplit(url)
                    if source not in proofs or not dt<=_stamp(seen)<=clock or parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password:continue
                    groups[(source,seen,url)].append((no,hp,ap))
                except (ValueError,TypeError,AttributeError,OverflowError):continue
            expected=sorted(tuple(p) for p in parts)
            for (source,seen,url),observed in groups.items():
                if any(tuple(p) not in expected for p in observed):set_conflict=True
                elif sorted(observed)==expected:set_proofs.add(source)
        set_state="conflicting_observation" if set_conflict or conflicts else "reviewed_matching_sets" if set_proofs else "set_evidence_missing"
        local=dt.astimezone(TH)
        row={"id":mid,"key":league["key"],"priority":league["priority"],"country":league["country"],
            "gender":league["gender"],"league":league["league"],"season":label,
            "date":local.date().isoformat(),"time":local.strftime("%H:%M"),
            "homeId":hid,"awayId":aid,"teamA":hn,"teamB":an,
            "score":f"{h}:{a}" if valid else None,"winnerId":(hid if h>a else aid) if valid else None,
            "resultA":("W" if h>a else "L") if valid else None,"resultB":("L" if h>a else "W") if valid else None,
            **{f"set{i}":f"{parts[i-1][1]}:{parts[i-1][2]}" if len(parts)>=i else None for i in range(1,6)},
            "pointsA":sum(x[1] for x in parts) if parts else None,"pointsB":sum(x[2] for x in parts) if parts else None,
            "evidenceState":"conflicting_observation" if conflicts else "reviewed_matching_result" if proofs else "result_evidence_missing",
            "reviewedResultSourceCount":len(proofs),"setSequenceValid":bool(parts),"setEvidenceState":set_state,"reviewedSetSourceCount":len(set_proofs)}
        output.append((dt,row))
    output.sort(key=lambda x:(x[0],x[1]["id"]),reverse=True)
    n=len(output)
    fields={"finalScore":sum(r["score"] is not None for _,r in output),
            "completeSetSequence":sum(r["setSequenceValid"] for _,r in output),
            "reviewedMatchingSets":sum(r["setEvidenceState"]=="reviewed_matching_sets" for _,r in output),
            "reviewedMatchingResult":sum(r["evidenceState"]=="reviewed_matching_result" for _,r in output)}
    coverage={k:{"available":v,"applicableStored":n,"percent":round(100*v/n,2) if n else None,
                 "additionalTo90":max(0,(9*n+9)//10-v)} for k,v in fields.items()}
    per=defaultdict(Counter)
    for _,r in output:
        c=per[r["key"]];c["stored"]+=1;c["validScore"]+=int(r["score"] is not None);c["validSetSequence"]+=int(r["setSequenceValid"]);c["reviewedResult"]+=int(r["evidenceState"]=="reviewed_matching_result");c["reviewedSets"]+=int(r["setEvidenceState"]=="reviewed_matching_sets")
    offset=(page-1)*page_size
    return {"version":"6.39","state":"audited","asOf":clock.isoformat(),"timezone":"Asia/Bangkok",
        "startDay":start_day,"days":days,"targetCompetitions":base["targetCompetitions"],
        "selectedCompetitions":len(selected),"selectedStoredSeasons":len(seasons),
        "total":n,"leaguesWithResults":len({r["key"] for _,r in output}),
        "gaps":{k:gaps[k] for k in ("undatedCompleted","futureCompleted","scopeConflicts")},
        "storedCoverage":coverage,"perLeague":{k:dict(c) for k,c in per.items()},"page":page,"pageSize":page_size,
        "rows":[r for _,r in output[offset:offset+page_size]],"verifiedSeasonCoveragePct":None,
        "note":"Current stored completed results only; coverage denominator is dated in-scope stored results. Undated and future-completed counts cover selected scope. Valid set sequence is not independent set-score evidence. No official season total verified."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--start-day");p.add_argument("--days",type=int,default=90)
    p.add_argument("--priority",choices=list("ABCD"));p.add_argument("--country")
    p.add_argument("--gender",choices=["M","W"]);p.add_argument("--league-key")
    p.add_argument("--season");p.add_argument("--team-id",type=int);p.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now,start_day=a.start_day,days=a.days,priority=a.priority,
          country=a.country,gender=a.gender,league_key=a.league_key,season=a.season,team_id=a.team_id,page=a.page),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
