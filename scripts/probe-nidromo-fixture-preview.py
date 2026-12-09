"""Private comparison of Nidromo match samples with retained daily fixtures.

Only aggregate readiness counts leave memory; no mapping, raw export or public
enrichment. Exact names and kickoff are candidates, not reviewed ID bindings.
"""
import argparse
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import re
import runpy
import unicodedata
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Bangkok")
ROOT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(str(ROOT / "scripts/probe-nidromo-volleyball.py"))
MAX_LOCAL_BYTES = 8 * 1024 * 1024
MAX_PAGES = 3

def name(v):
    if not isinstance(v,str) or len(v)>250 or any(ord(c)<32 for c in v):
        return None
    v=" ".join(unicodedata.normalize("NFC",v).casefold().split())
    return v if v and v not in {"unknown","n/a","-","tbd","none","null","ไม่ระบุ"} else None

def spelling_key(v):
    """Diagnostic-only spelling normalization; retain all letters and digits.

    Never strip club, reserve, age, gender or geographic qualifiers.
    A shared key is not identity evidence and is never accepted as a match.
    """
    v=name(v)
    if v is None:return None
    v=unicodedata.normalize("NFKD",v)
    v="".join(c for c in v if unicodedata.category(c)[0] in ("L","N"))
    return v if len(v)>=4 else None

def spelling_pair(a,b):
    a,b=spelling_key(a),spelling_key(b)
    return tuple(sorted((a,b))) if a and b and a!=b else None

def signature(a,b,kickoff):
    a,b=name(a),name(b)
    t=BASE["stamp"](kickoff)
    if not a or not b or a==b or t is None:return None
    return tuple(sorted((a,b)))+(t.astimezone(dt.timezone.utc),)

def gap_reason(sig,local_pairs,local_teams,local_times):
    """Diagnostic only. Time proximity or a shared name never permits a join."""
    pair=sig[:2];kickoff=sig[2]
    alternatives=local_pairs.get(pair,[])
    if alternatives:
        minutes=min(abs((t-kickoff).total_seconds())/60 for t in alternatives)
        if minutes<=5:return "same_pair_time_gap_le5m"
        if minutes<=30:return "same_pair_time_gap_le30m"
        if minutes<=120:return "same_pair_time_gap_le120m"
        return "same_pair_time_gap_gt120m"
    same_time=local_times.get(kickoff,set())
    if any(x in same_time for x in pair):return "one_shared_team_at_exact_time"
    overlap=sum(x in local_teams for x in pair)
    if overlap==2:return "both_names_seen_in_other_pairs"
    if overlap==1:return "one_team_name_seen"
    if same_time:return "same_time_no_shared_team_names"
    return "no_shared_team_names_or_exact_time"

def preview(native,doc,day,now):
    if not isinstance(doc,dict) or doc.get("date")!=day or not isinstance(doc.get("matches"),list) or not all(isinstance(r,dict) for r in doc["matches"]):
        raise ValueError("Invalid local daily document")
    local=doc["matches"]
    ids=Counter(r.get("id") for r in local if isinstance(r.get("id"),str))
    local_index=defaultdict(list);native_index=defaultdict(list)
    local_pairs=defaultdict(list);local_teams=set();local_times=defaultdict(set)
    rejected=Counter();gap_counts=Counter();spelling_counts=Counter();scope_counts=Counter()
    local_leagues=defaultdict(list);local_time_leagues=defaultdict(set)
    spelling_index=defaultdict(list)
    for r in local:
        if not isinstance(r.get("id"),str) or not r["id"] or ids[r["id"]]!=1 or r.get("provider") not in ("Betapilive","Scores24","ESPN","VolleyballAPI"):
            continue
        if r.get("date")!=day or r.get("sourceConflicts") or r.get("timeValid") is False or r.get("kickoffConfirmed") is False or r.get("discipline") not in ("teams","indoor") or r.get("status") not in ("scheduled","live","completed"):
            continue
        if not isinstance(r.get("source"),str) or not r["source"].startswith("https://"):
            continue
        observed=BASE["stamp"](r.get("checkedAt"))
        if observed is None or observed>now:continue
        if any(type(r.get(k)) not in (str,int) or not str(r[k]).strip() or str(r[k]).strip() in ("0","-1","-") for k in ("aId","bId")) or str(r["aId"])==str(r["bId"]):continue
        sig=signature(r.get("a"),r.get("b"),r.get("start"))
        if sig is None or sig[-1].astimezone(TZ).date().isoformat()!=day:continue
        local_index[sig].append(r)
        local_pairs[sig[:2]].append(sig[2])
        league=name(r.get("competition"))
        if league:
            local_leagues[league].append(sig)
            local_time_leagues[sig[2]].add(league)
        local_teams.update(sig[:2]);local_times[sig[2]].update(sig[:2])
        key=spelling_pair(r["a"],r["b"])
        if key is not None:spelling_index[key].append(sig)
    for r in native:
        sig=signature(r.get("home_team"),r.get("away_team"),r.get("scheduled_at"))
        if sig is None or sig[-1].astimezone(TZ).date().isoformat()!=day:
            rejected["missing_comparable_names_or_time"]+=1
            continue
        native_index[sig].append(r)
    fields=Counter()
    for sig,group in native_index.items():
        rows=local_index.get(sig,[])
        if len(group)!=1 or len(rows)>1:
            rejected["ambiguous_identity"]+=len(group);continue
        if not rows:
            rejected["no_exact_team_time_candidate"]+=1
            gap_counts[gap_reason(sig,local_pairs,local_teams,local_times)]+=1
            league=name(group[0].get("competition"))
            if not league:scope_counts["native_competition_missing"]+=1
            elif league not in local_leagues:scope_counts["no_exact_competition_name"]+=1
            elif league not in local_time_leagues.get(sig[2],set()):scope_counts["same_competition_other_time"]+=1
            else:scope_counts["same_competition_exact_time_other_teams"]+=1
            key=spelling_pair(*sig[:2])
            alternatives=spelling_index.get(key,[]) if key is not None else []
            # Separate spelling-only candidates from already identical pairs.
            alternatives=[x for x in alternatives if x[:2]!=sig[:2]]
            if not alternatives:spelling_counts["no_spelling_pair_candidate"]+=len(group)
            elif len(alternatives)!=1:spelling_counts["ambiguous_spelling_pair"]+=len(group)
            elif alternatives[0][2]==sig[2]:spelling_counts["unique_spelling_pair_exact_time"]+=len(group)
            else:spelling_counts["unique_spelling_pair_other_time"]+=len(group)
            continue
        n,r=group[0],rows[0]
        league=name(n.get("competition"))
        if not league or league!=name(r.get("competition")):
            rejected["competition_name_differs_or_missing"]+=1;continue
        reversed_order=name(n["home_team"])!=name(r["a"])
        fields["exact_candidate"]+=1
        fields["reversed_orientation" if reversed_order else "same_orientation"]+=1
        if name(r.get("gender")) is None:fields["missing_local_gender"]+=1
        if name(r.get("round")) is None:fields["missing_local_round"]+=1
        for k in ("rankA","rankB","pointsA","pointsB","winsA","winsB","lossesA","lossesB"):
            if r.get(k) is None or isinstance(r[k],str) and name(r[k]) is None:
                fields["missing_local_"+k]+=1
    return {"status":"ok","date":day,"nativeSampleFixtures":len(native),"localFixtures":len(local),
            "eligibleLocalFixtures":sum(map(len,local_index.values())),
            "candidateCounts":dict(fields),"notCandidate":dict(rejected),"exactMatchGapReasons":dict(gap_counts),"spellingDiagnostic":dict(spelling_counts),"competitionOverlapDiagnostic":dict(scope_counts),
            "scope":"private_aggregate_only_unreviewed_identity_candidates_no_enrichment"}

def collect_pages(params,key,fetch):
    """Bounded documented cursor pagination; never follow arbitrary URLs."""
    all_rows=[];seen=set();cursor=None;requests=0;pages=0;has_more=None
    while pages<MAX_PAGES:
        query=dict(params)
        if cursor is not None:query["cursor"]=cursor
        status,doc=fetch("/v1/matches",query,key)
        requests+=1
        if status!="ok":return {"status":status,"requests":requests,"pages":pages,"rows":all_rows,"hasMore":has_more}
        try:data=BASE["rows"](doc,BASE["LIMIT"])
        except ValueError:return {"status":"invalid_page_schema","requests":requests,"pages":pages,"rows":all_rows,"hasMore":has_more}
        all_rows.extend(data);pages+=1
        meta=doc.get("meta")
        if not isinstance(meta,dict) or "next_cursor" not in meta:
            return {"status":"invalid_pagination_metadata","requests":requests,"pages":pages,"rows":all_rows,"hasMore":None}
        cursor=meta["next_cursor"]
        has_more=cursor is not None
        if cursor is None:break
        if not isinstance(cursor,str) or not re.fullmatch(r"[A-Za-z0-9_+=/-]{1,2048}",cursor) or cursor in seen or not data:
            return {"status":"invalid_or_repeated_cursor","requests":requests,"pages":pages,"rows":all_rows,"hasMore":has_more}
        seen.add(cursor)
    return {"status":"ok","requests":requests,"pages":pages,"rows":all_rows,"hasMore":has_more}

def live(day,key,fetch=None):
    d=dt.date.fromisoformat(day)
    if d.isoformat()!=day:raise ValueError("ISO date required")
    if not isinstance(key,str) or not re.fullmatch(r"[\x21-\x7e]{1,512}",key):
        return {"status":"missing_or_invalid_secret","requests":0}
    p=ROOT/"dist/sports-daily/volleyball"/(day+".json.gz")
    if not p.is_file():return {"status":"local_daily_unavailable","requests":0}
    with gzip.open(p,"rb") as f:raw=f.read(MAX_LOCAL_BYTES+1)
    if len(raw)>MAX_LOCAL_BYTES:return {"status":"local_daily_too_large","requests":0}
    try:doc=json.loads(raw)
    except (ValueError,UnicodeError):return {"status":"local_daily_invalid","requests":0}
    start=dt.datetime.combine(d,dt.time.min,TZ).astimezone(dt.timezone.utc)
    end=start+dt.timedelta(days=1)-dt.timedelta(microseconds=1)
    fetch=fetch or BASE["paced_fetch"]()
    batch=collect_pages({"sport":"volleyball","from":start.isoformat(),"to":end.isoformat(),"official":"true","limit":BASE["LIMIT"]},key,fetch)
    summary={"requests":batch["requests"],"pages":batch["pages"],"returnedRows":len(batch["rows"]),"hasMore":batch["hasMore"]}
    if not batch["pages"]:return {"status":batch["status"],**summary}
    scopes={}
    try:
        sample,_=BASE["matches"]({"data":batch["rows"]},day,season_fixtures=scopes,page_count=batch["pages"])
        report=preview([r for rows in scopes.values() for r in rows],doc,day,dt.datetime.now(dt.timezone.utc))
    except ValueError:return {"status":"invalid_match_or_local_schema",**summary}
    return {**report,**summary,"status":batch["status"],"sampleIdentityCount":sample["verifiedSampleIdentities"],"sampleExhausted":batch["status"]=="ok" and batch["hasMore"] is False}

def self_test():
    day="2026-12-09";now=dt.datetime.fromisoformat("2026-12-09T02:00:00+00:00")
    n={"home_team":"Team A","away_team":"Team B","competition":"League","scheduled_at":"2026-12-09T12:00:00Z"}
    r={"id":"local1","provider":"Scores24","date":day,"a":"Team A","b":"Team B","aId":"1","bId":"2","competition":"League","start":"2026-12-09T19:00:00+07:00","checkedAt":now.isoformat(),"source":"https://scores24.live/test","discipline":"teams","status":"scheduled"}
    doc=lambda rows:{"date":day,"matches":rows}
    x=preview([n],doc([r]),day,now)
    assert x["candidateCounts"]["exact_candidate"]==1 and x["candidateCounts"]["same_orientation"]==1
    assert "Team A" not in json.dumps(x) and "local1" not in json.dumps(x)
    x=preview([dict(n,home_team="team b",away_team="TEAM A")],doc([r]),day,now)
    assert x["candidateCounts"]["reversed_orientation"]==1
    assert preview([n],doc([r,dict(r,id="local2")]),day,now)["notCandidate"]["ambiguous_identity"]==1
    assert preview([n,n],doc([r]),day,now)["notCandidate"]["ambiguous_identity"]==2
    assert preview([n],doc([dict(r,competition="League Women")]),day,now)["notCandidate"]["competition_name_differs_or_missing"]==1
    for patch in ({"status":"postponed"},{"sourceConflicts":["conflict"]},{"timeValid":False},{"start":"2026-12-09T19:01:00+07:00"},{"discipline":"beach"},{"checkedAt":"2026-12-10T00:00:00Z"}):
        assert not preview([n],doc([dict(r,**patch)]),day,now)["candidateCounts"]
    assert not preview([dict(n,home_team="Team A II")],doc([r]),day,now)["candidateCounts"]
    for delta,reason in ((1,"same_pair_time_gap_le5m"),(10,"same_pair_time_gap_le30m"),(60,"same_pair_time_gap_le120m"),(180,"same_pair_time_gap_gt120m")):
        start=(dt.datetime.fromisoformat(r["start"])+dt.timedelta(minutes=delta)).isoformat()
        x=preview([n],doc([dict(r,start=start)]),day,now)
        assert not x["candidateCounts"] and x["exactMatchGapReasons"]=={reason:1}
    x=preview([n],doc([dict(r,b="Team C")]),day,now)
    assert x["exactMatchGapReasons"]=={"one_shared_team_at_exact_time":1}
    x=preview([n],doc([dict(r,a="Team C",b="Team D")]),day,now)
    assert x["exactMatchGapReasons"]=={"same_time_no_shared_team_names":1}
    x=preview([n],doc([dict(r,a="Team C",b="Team D",start="2026-12-09T20:00:00+07:00")]),day,now)
    assert x["exactMatchGapReasons"]=={"no_shared_team_names_or_exact_time":1}
    x=preview([n],doc([dict(r,b="Team C",start="2026-12-09T20:00:00+07:00"),dict(r,id="local2",a="Team D",start="2026-12-09T21:00:00+07:00")]),day,now)
    assert x["exactMatchGapReasons"]=={"both_names_seen_in_other_pairs":1}
    # Names differing in accents/punctuation can be investigated, but do
    # not change strict candidate acceptance or collapse reserve teams.
    alias=dict(r,a="Équipe Alpha",b="Club-Beta")
    n2=dict(n,home_team="Equipe Alpha",away_team="Club Beta")
    x=preview([n2],doc([alias]),day,now)
    assert not x["candidateCounts"] and x["spellingDiagnostic"]=={"unique_spelling_pair_exact_time":1}
    x=preview([n2],doc([alias,dict(alias,id="local2")]),day,now)
    assert x["spellingDiagnostic"]=={"ambiguous_spelling_pair":1}
    x=preview([n2],doc([dict(alias,start="2026-12-09T19:10:00+07:00")]),day,now)
    assert x["spellingDiagnostic"]=={"unique_spelling_pair_other_time":1}
    for other in ("Équipe Alpha II","Équipe Alpha U19","Équipe Alpha Women"):
        x=preview([n2],doc([dict(alias,a=other)]),day,now)
        assert not x["candidateCounts"] and x["spellingDiagnostic"]=={"no_spelling_pair_candidate":1}
    x=preview([n],doc([dict(r,a="Team C",b="Team D")]),day,now)
    assert x["competitionOverlapDiagnostic"]=={"same_competition_exact_time_other_teams":1}
    x=preview([n],doc([dict(r,a="Team C",b="Team D",start="2026-12-09T20:00:00+07:00")]),day,now)
    assert x["competitionOverlapDiagnostic"]=={"same_competition_other_time":1}
    x=preview([n],doc([dict(r,a="Team C",b="Team D",competition="Other League")]),day,now)
    assert x["competitionOverlapDiagnostic"]=={"no_exact_competition_name":1}
    x=preview([dict(n,competition=None)],doc([dict(r,a="Team C",b="Team D")]),day,now)
    assert x["competitionOverlapDiagnostic"]=={"native_competition_missing":1}
    params={"sport":"volleyball","from":"start","to":"end","official":"true","limit":BASE["LIMIT"]}
    calls=[]
    def pages(path,query,key):
        calls.append(query)
        i=len(calls)
        return "ok",{"data":[{"id":i}],"meta":{"next_cursor":None if i==3 else "cursor_"+str(i)}}
    batch=collect_pages(params,"test",pages)
    assert batch["status"]=="ok" and batch["requests"]==3 and batch["pages"]==3 and batch["hasMore"] is False
    assert calls==[params,dict(params,cursor="cursor_1"),dict(params,cursor="cursor_2")]
    assert collect_pages(params,"test",lambda *a:("ok",{"data":[{}],"meta":{"next_cursor":"repeat"}}))["status"]=="invalid_or_repeated_cursor"
    batch=collect_pages(params,"test",lambda *a:("ok",{"data":[{}],"meta":{"next_cursor":"https://example.invalid/"}}))
    assert batch["status"]=="invalid_or_repeated_cursor" and batch["requests"]==1
    calls.clear()
    def limited(path,query,key):
        calls.append(query)
        return ("ok",{"data":[{}],"meta":{"next_cursor":"valid"}}) if len(calls)==1 else ("http_429",None)
    batch=collect_pages(params,"test",limited)
    assert batch["status"]=="http_429" and batch["pages"]==1 and batch["requests"]==2
    assert live(day,"")["requests"]==0
    print("PASS private exact fixture candidate preview; no raw output or enrichment")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--date",default=dt.datetime.now(TZ).date().isoformat())
    a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(live(a.date,os.environ.get("NIDROMO_API_KEY","")),ensure_ascii=False))
