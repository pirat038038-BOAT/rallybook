"""V6.38 roadmap upcoming fixtures: read-only canonical schedule and gap audit.

A stored fixture is not proof of official schedule completeness. Reviewed match
identity is distinct from a current, independently verified kickoff observation.
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve

TH=ZoneInfo("Asia/Bangkok")

from volleyball_performance_v655 import season_rows

def build(conn, now, *, start_day=None, days=30, priority=None, country=None,
          gender=None, league_key=None, season=None, team_id=None, page=1,
          page_size=50, registries=None):
    clock=_stamp(now)
    start_day=start_day or clock.astimezone(TH).date().isoformat()
    day=date.fromisoformat(start_day)
    if day.isoformat()!=start_day or type(days) is not int or not 1<=days<=366:
        raise ValueError("Invalid date range")
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W"):
        raise ValueError("Invalid scope")
    if team_id is not None and (type(team_id) is not int or team_id<1):
        raise ValueError("Invalid team ID")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:
        raise ValueError("Invalid pagination")
    start=datetime.combine(day,datetime.min.time(),TH)
    end=start+timedelta(days=days)
    lower=max(start,clock)
    base=audit(conn,registries)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_matches","vb2_teams"}-tables)
    if missing:
        return {"version":"6.38","state":"schema_missing","missingTables":sorted(missing),
                "targetCompetitions":base["targetCompetitions"],"verifiedScheduleCoveragePct":None}
    selected=[r for r in base["rows"] if (priority is None or r["priority"]==priority)
              and (country is None or r["country"]==country) and (gender is None or r["gender"]==gender)
              and (league_key is None or r["key"]==league_key)]
    season_map={s["id"]:(r,s["label"]) for r in selected for s in r["seasons"]
                if season is None or s["label"]==season}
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
        except (ValueError,TypeError,PermissionError,OverflowError):
            continue
    counts=Counter()
    output=[]
    groups={}
    for mid,sid,home,away,raw,status,hn,an,hg,ag,hd,ad in season_rows(conn,"""SELECT m.id,m.season_id,m.home_id,m.away_id,m.start_utc,m.status,
        h.name,a.name,h.gender,a.gender,h.discipline,a.discipline
        FROM vb2_matches m LEFT JOIN vb2_teams h ON h.id=m.home_id
        LEFT JOIN vb2_teams a ON a.id=m.away_id
        WHERE {scope} AND m.status IN ('scheduled','postponed','unknown')""",season_map):
        if sid not in season_map or (team_id is not None and team_id not in (home,away)):continue
        league,label=season_map[sid]
        try:dt=_stamp(raw)
        except (ValueError,TypeError,AttributeError,OverflowError):
            counts["undatedOpenFixtures"]+=1
            continue
        if status=="scheduled" and dt<clock:
            counts["pastScheduled"]+=1
            continue
        if not lower<=dt<end:continue
        if status!="scheduled":
            counts["postponedOrUnknownInWindow"]+=1
            continue
        if hg!=league["gender"] or ag!=league["gender"] or hd!="indoor" or ad!="indoor" or not hn or not an or home==away:
            counts["scopeConflictsInWindow"]+=1
            continue
        common=(links[("competition",league["canonicalId"])] & links[("season",sid)]
                & links[("team",home)] & links[("team",away)] & links[("match",mid)])
        local=dt.astimezone(TH)
        row={"id":mid,"key":league["key"],"priority":league["priority"],"country":league["country"],
             "gender":league["gender"],"league":league["league"],"season":label,"seasonId":sid,
             "date":local.date().isoformat(),"time":local.strftime("%H:%M"),"startUtc":dt.isoformat(),
             "homeId":home,"awayId":away,"teamA":hn,"teamB":an,"status":status,
             "identityState":"reviewed_common_source" if common else "identity_review_required",
             "reviewedCommonSourceCount":len(common),"officialScheduleVerified":False}
        output.append((dt,row))
    output.sort(key=lambda item:(item[0],item[1]["id"]))
    for dt,row in output:
        key=(row["key"],row["seasonId"],row["date"])
        g=groups.setdefault(key,{"key":row["key"],"country":row["country"],"league":row["league"],
            "gender":row["gender"],"season":row["season"],"date":row["date"],"matches":0,
            "firstTime":row["time"],"lastTime":row["time"]})
        g["matches"]+=1
        g["lastTime"]=row["time"]
    offset=(page-1)*page_size
    return {"version":"6.38","state":"audited","asOf":clock.isoformat(),"timezone":"Asia/Bangkok",
        "startDay":start_day,"endDayExclusive":end.date().isoformat(),"days":days,
        "targetCompetitions":base["targetCompetitions"],"selectedCompetitions":len(selected),
        "selectedStoredSeasons":len(season_map),"total":len(output),
        "leaguesWithUpcoming":len({r["key"] for _,r in output}),
        "reviewedIdentityFixtures":sum(r["identityState"]=="reviewed_common_source" for _,r in output),
        "gaps":{k:counts[k] for k in ("undatedOpenFixtures","pastScheduled","postponedOrUnknownInWindow","scopeConflictsInWindow")},
        "groups":list(groups.values()),"page":page,"pageSize":page_size,
        "rows":[r for _,r in output[offset:offset+page_size]],
        "verifiedScheduleCoveragePct":None,
        "note":"Stored scheduled fixtures only. Undated and overdue counts cover the selected league/season/team scope, not the date window. No stored fixtures does not prove no official fixtures. Reviewed identity does not verify current kickoff or schedule completeness."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--start-day");p.add_argument("--days",type=int,default=30)
    p.add_argument("--priority",choices=list("ABCD"));p.add_argument("--country")
    p.add_argument("--gender",choices=["M","W"]);p.add_argument("--league-key")
    p.add_argument("--season");p.add_argument("--team-id",type=int)
    p.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(build(conn,a.now,start_day=a.start_day,days=a.days,priority=a.priority,
            country=a.country,gender=a.gender,league_key=a.league_key,season=a.season,
            team_id=a.team_id,page=a.page),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
