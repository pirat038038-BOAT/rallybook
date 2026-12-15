"""V6.47: canonical league A/B odds bridge over existing daily archives.

Read-only: no price collection, source activation, automatic ID matching,
retimestamping or DB writes. Identity reviews may be retrospective; quote
times are the original observed times. Only explicit, same-provider IDs.
"""
import argparse
import gzip
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_source_integration_v2 import _stamp, resolve
from volleyball_upcoming_inventory_v638 import TH
from volleyball_odds_history_v648 import series_id,summarize

ROOT=Path(__file__).resolve().parents[1]/"dist"/"odds-history"/"volleyball"
BAD_BOOKS={"","-","—","unknown","n/a","none","null","tbd","undefined","not_disclosed","ไม่ระบุ","ไม่ระบุ bookmaker","ไม่มีข้อมูล"}

def dates(start_day,days):
    d=date.fromisoformat(start_day)
    if d.isoformat()!=start_day or type(days) is not int or not 1<=days<=31:
        raise ValueError("Invalid archive date range")
    return [(d+timedelta(days=i)).isoformat() for i in range(days)]

def load_archives(start_day,days,root=ROOT):
    """Bounded local file reads. Missing files are explicitly reported."""
    docs=[];missing=[];invalid=[]
    for day in dates(start_day,days):
        path=Path(root)/(day+".json.gz")
        if not path.is_file():missing.append(day);continue
        try:
            with gzip.open(path,"rb") as f:raw=f.read(32*1024*1024+1)
            if len(raw)>32*1024*1024:raise ValueError("Archive too large")
            doc=json.loads(raw)
            if not isinstance(doc,dict) or doc.get("sport")!="volleyball" or doc.get("date")!=day or not isinstance(doc.get("records"),list):
                raise ValueError("Archive identity mismatch")
            docs.append(doc)
        except (OSError,EOFError,ValueError,UnicodeError):invalid.append(day)
    return docs,missing,invalid

def build(conn,now,documents,*,start_day=None,days=1,priority=None,country=None,
          gender=None,league_key=None,season=None,match_id=None,page=1,page_size=50,
          history=False,source_id=None,bookmaker=None,phase_filter=None,selected_series=None,
          graph_match_ids=None,daily_pairs=False):
    clock=_stamp(now)
    start_day=start_day or clock.astimezone(TH).date().isoformat()
    wanted=set(dates(start_day,days))
    if priority not in (None,"A","B","C","D") or gender not in (None,"M","W"):raise ValueError("Invalid scope")
    if match_id is not None and (type(match_id) is not int or match_id<1):raise ValueError("Invalid match ID")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:raise ValueError("Invalid pagination")
    if source_id is not None and (type(source_id) is not int or source_id<1):raise ValueError("Invalid source")
    if phase_filter not in (None,"prematch","live"):raise ValueError("Invalid phase")
    if selected_series is not None and (not isinstance(selected_series,str) or len(selected_series)!=64 or any(c not in "0123456789abcdef" for c in selected_series)):raise ValueError("Invalid series ID")
    if graph_match_ids is not None and (not isinstance(graph_match_ids,(set,list,tuple)) or len(graph_match_ids)>25 or any(type(i) is not int or i<1 for i in graph_match_ids) or source_id is None or not bookmaker or phase_filter!="prematch"):
        raise ValueError("Graph requires at most 25 match IDs, one source, bookmaker and prematch phase")
    if daily_pairs and (source_id is None or not bookmaker or phase_filter not in ("prematch","live")):raise ValueError("Daily pairs require explicit source, bookmaker and phase")
    base=audit(conn)
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(base.get("missingTables",[])) | ({"vb2_matches","vb2_teams"}-tables)
    if missing:return {"version":"6.47","state":"schema_missing","missingTables":sorted(missing),"targetCompetitions":base["targetCompetitions"]}
    selected=[r for r in base["rows"] if (not priority or r["priority"]==priority) and (not country or r["country"]==country)
        and (not gender or r["gender"]==gender) and (not league_key or r["key"]==league_key)]
    seasons={s["id"]:(r,s["label"]) for r in selected for s in r["seasons"] if not season or s["label"]==season}
    providers=defaultdict(list)
    for sid,name in conn.execute("SELECT id,name FROM vb2_sources WHERE import_permission IN ('owned','licensed','open_license') AND trim(permission_note)<>''"):
        providers[name].append(sid)
    ids={};links=defaultdict(set)
    for src,kind,ext,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,a.canonical_id,a.observed_at,b.reviewed_at
        FROM vb2_source_records a JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources s ON s.id=a.source_id WHERE a.entity_type IN ('competition','season','team','match')
        AND s.import_permission IN ('owned','licensed','open_license') AND trim(s.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,src,kind,ext)==cid:
                ids[src,kind,ext]=cid
                links[kind,cid].add(src)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    fixtures={}
    for mid,sid,h,a,start,status,hn,an,hg,ag,hd,ad in conn.execute("""SELECT m.id,m.season_id,m.home_id,m.away_id,m.start_utc,m.status,
        h.name,a.name,h.gender,a.gender,h.discipline,a.discipline FROM vb2_matches m
        LEFT JOIN vb2_teams h ON h.id=m.home_id LEFT JOIN vb2_teams a ON a.id=m.away_id"""):
        if sid not in seasons or (match_id is not None and mid!=match_id) or (graph_match_ids is not None and mid not in graph_match_ids):continue
        r,label=seasons[sid]
        try:dt=_stamp(start)
        except (ValueError,TypeError,AttributeError,OverflowError):continue
        if dt.astimezone(TH).date().isoformat() not in wanted or h==a or not hn or not an or hg!=r["gender"] or ag!=r["gender"] or hd!="indoor" or ad!="indoor":continue
        common=links["competition",r["canonicalId"]] & links["season",sid] & links["match",mid] & links["team",h] & links["team",a]
        local=dt.astimezone(TH)
        fixtures[mid]=({"id":mid,**{k:r[k] for k in ("key","priority","country","gender","league")},"season":label,
            "date":local.date().isoformat(),"time":local.strftime("%H:%M"),"startUtc":dt.isoformat(),
            "teamA":hn,"teamB":an,"teamAId":h,"teamBId":a,"status":status},dt,h,a,common)
    groups=defaultdict(lambda:defaultdict(set));reasons=Counter();seen_days=set()
    for doc in documents:
        if not isinstance(doc,dict) or doc.get("sport")!="volleyball" or doc.get("date") not in wanted or not isinstance(doc.get("records"),list):raise ValueError("Archive document outside scope")
        seen_days.add(doc["date"])
        for q in doc["records"]:
            if not isinstance(q,dict):reasons["invalid_record"]+=1;continue
            if q.get("market")!="moneyline" or q.get("period") not in ("match","match-inplay") or q.get("unit")!="winner" or q.get("line") not in ("",None):continue
            try:
                if q.get("identityVerified") is not True or q.get("sourceConflicts") or q.get("conflict") or q.get("sameBookmaker") is False:raise ValueError("identity_not_verified")
                b=q.get("dailyBinding")
                if not isinstance(b,dict) or set(b)!={"id","provider","aId","bId","start"} or any(not isinstance(v,str) or not v.strip() for v in b.values()) or b["id"]!=q.get("matchId") or b["provider"]!=q.get("provider") or any(q.get(k)!=b[k] for k in ("aId","bId","start")):raise ValueError("explicit_binding_missing")
                srcs=providers.get(b["provider"],[])
                if len(srcs)!=1:raise ValueError("source_not_reviewed")
                src=srcs[0]
                ext=q.get("sourceMatchId")
                if type(ext) not in (str,int) or not str(ext).strip():raise ValueError("external_match_missing")
                mid=ids.get((src,"match",str(ext)))
                if mid is None:raise ValueError("match_not_reviewed")
                if mid not in fixtures:reasons["outside_selected_fixture_scope"]+=1;continue
                meta,kickoff,h,a,common=fixtures[mid]
                if src not in common:raise ValueError("scope_binding_missing")
                ta,tb=(ids.get((src,"team",b[k])) for k in ("aId","bId"))
                if (ta,tb) not in ((h,a),(a,h)):raise ValueError("team_binding_mismatch")
                if _stamp(b["start"])!=kickoff or meta["date"]!=doc["date"]:raise ValueError("kickoff_mismatch")
                observed=_stamp(q.get("checkedAt"))
                if observed>clock:raise ValueError("future_quote")
                norm=lambda x:str(x or "").strip().casefold().replace("-","_").replace(" ","_")
                phase=norm(q.get("phase"));stage=norm(q.get("stage"))
                pre=phase in ("prematch","pre_match","pregame","pre_game") or stage in ("prematch","pre_match","pregame","pre_game") or q.get("inPlay") is False
                live=phase in ("live","inplay","in_play") or stage in ("live","inplay","in_play") or q.get("inPlay") is True
                historical={"open","opening","previous","close","closing","final","historical","history"}
                if pre==live or phase in historical or stage in historical or norm(q.get("observationBasis")) in ("last_price_change","archive_verified_pair"):raise ValueError("stage_unknown_or_conflicting")
                if (pre and (observed>=kickoff or q["period"]!="match")) or (live and observed<kickoff):raise ValueError("stage_time_mismatch")
                book=q.get("bookmaker")
                if not isinstance(book,str) or " ".join(book.split()).casefold() in BAD_BOOKS or q.get("bookmakerStatus")=="not_disclosed":raise ValueError("bookmaker_missing")
                url=q.get("source");u=urlsplit(url)
                if u.scheme!="https" or not u.hostname or u.username or u.password:raise ValueError("invalid_evidence_url")
                p=q.get("price");side=q.get("selection")
                if type(p) not in (int,float) or not 1<p<100000 or side not in ("A","B"):raise ValueError("invalid_price")
                canonical_side=side if ta==h else ("B" if side=="A" else "A")
                key=(mid,src,observed,"prematch" if pre else "live",q["period"]," ".join(book.split()),url,str(ext),b["id"],b["aId"],b["bId"],str(q.get("observationBasis") or ""))
                groups[key][canonical_side].add(p)
            except (ValueError,TypeError,AttributeError,OverflowError) as exc:
                reason=str(exc)
                reasons[reason if reason in {"identity_not_verified","explicit_binding_missing","source_not_reviewed","external_match_missing","match_not_reviewed","scope_binding_missing","team_binding_mismatch","kickoff_mismatch","future_quote","stage_unknown_or_conflicting","stage_time_mismatch","bookmaker_missing","invalid_evidence_url","invalid_price"} else "invalid_record"]+=1
    rows=[]
    for key,sides in groups.items():
        mid,src,observed,phase,period,book,url,ext,*_=key
        if set(sides)!={"A","B"}:reasons["incomplete_pair"]+=1;continue
        if any(len(v)!=1 for v in sides.values()):reasons["conflicting_pair"]+=1;continue
        sid=series_id(key)
        if (source_id is not None and src!=source_id) or (bookmaker is not None and book!=bookmaker) or (phase_filter is not None and phase!=phase_filter) or (selected_series is not None and sid!=selected_series):continue
        meta,kickoff,*_=fixtures[mid]
        age=(clock-observed).total_seconds()
        fresh=(phase=="prematch" and meta["status"]=="scheduled" and clock<kickoff or phase=="live" and meta["status"]=="live") and age<=3600
        rows.append({**meta,"sourceId":src,"provider":next(name for name,s in providers.items() if src in s),
            "bookmaker":book,"phase":phase,"period":period,"checkedAt":observed.isoformat(),
            "priceA":next(iter(sides["A"])),"priceB":next(iter(sides["B"])),"ageMinutes":round(age/60,2),"fresh":bool(fresh),
            "sourceMatchId":ext,"evidenceUrl":url,"seriesId":sid})
    rows.sort(key=lambda r:(r["checkedAt"],r["id"],r["sourceId"],r["bookmaker"]),reverse=True)
    by=defaultdict(lambda:{"storedMatches":0,"matchesWithPairs":set(),"freshMatches":set(),"pairs":0})
    for meta,*_ in fixtures.values():by[meta["key"]]["storedMatches"]+=1
    for r in rows:
        x=by[r["key"]];x["pairs"]+=1;x["matchesWithPairs"].add(r["id"])
        if r["fresh"]:x["freshMatches"].add(r["id"])
    summary=[{"key":r["key"],"league":r["league"],"country":r["country"],"gender":r["gender"],
        "storedMatches":by[r["key"]]["storedMatches"],"matchesWithPairs":len(by[r["key"]]["matchesWithPairs"]),
        "freshMatches":len(by[r["key"]]["freshMatches"]),"pairs":by[r["key"]]["pairs"]} for r in selected]
    offset=(page-1)*page_size
    history_rows=summarize(rows) if history else []
    graph_rows={}
    if graph_match_ids is not None or daily_pairs:
        by_match=defaultdict(list)
        for r in rows:by_match[r["id"]].append(r)
        for mid in (graph_match_ids if graph_match_ids is not None else fixtures):
            observations=by_match[mid]
            if not observations:graph_rows[mid]={"state":"no_reviewed_pair"}
            elif len({r["seriesId"] for r in observations})!=1:graph_rows[mid]={"state":"ambiguous_series"}
            else:
                latest=max(observations,key=lambda r:r["checkedAt"])
                graph_rows[mid]={"state":"available",**{k:latest[k] for k in ("priceA","priceB","checkedAt","sourceId","bookmaker","seriesId","fresh","ageMinutes","phase")}}
    return {"version":"6.47","state":"audited","asOf":clock.isoformat(),"startDay":start_day,"days":days,
        "targetCompetitions":base["targetCompetitions"],"selectedCompetitions":len(selected),"archiveDays":sorted(seen_days),
        "missingArchiveDays":sorted(wanted-seen_days),"storedMatches":len(fixtures),
        "matchesWithPairs":len({r["id"] for r in rows}),"freshMatches":len({r["id"] for r in rows if r["fresh"]}),
        "total":len(rows),"page":page,"pageSize":page_size,"rejections":dict(reasons),"leagues":summary,
        "rows":rows[offset:offset+page_size],"verifiedSeasonCoveragePct":None,
        **({"graphRows":graph_rows} if graph_match_ids is not None or daily_pairs else {}),
        **({"seriesTotal":len(history_rows),"series":history_rows[offset:offset+page_size]} if history else {}),
        "note":"Read-only canonical bridge. Explicit same-provider reviewed match/team/season/competition IDs required. Legacy, cross-provider and ambiguous quotes are excluded. Price age uses original observation time; no forecast, official completeness or new data collection."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True);p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--start-day");p.add_argument("--days",type=int,default=1)
    p.add_argument("--priority",choices=list("ABCD"));p.add_argument("--country");p.add_argument("--gender",choices=["M","W"])
    p.add_argument("--league-key");p.add_argument("--season");p.add_argument("--match-id",type=int);p.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing database required")
    day=a.start_day or _stamp(a.now).astimezone(TH).date().isoformat()
    docs,missing,invalid=load_archives(day,a.days)
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        r=build(conn,a.now,docs,start_day=day,days=a.days,priority=a.priority,country=a.country,gender=a.gender,
            league_key=a.league_key,season=a.season,match_id=a.match_id,page=a.page)
        r["unavailableFiles"]=missing;r["invalidFiles"]=invalid
        print(json.dumps(r,ensure_ascii=False,indent=2))
    finally:conn.close()
if __name__=="__main__":main()
