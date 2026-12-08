"""Offline overlap audit: OpenFootball vs retained Football-Data.org fixtures.
No network, fixture creation, date correction, score or odds writes.
"""
import datetime as dt
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCOPES={"de.1":"BL1","en.1":"PL","en.2":"ELC","es.1":"PD","fr.1":"FL1","it.1":"SA","nl.1":"DED","pt.1":"PPL"}

def key(s):
    if not isinstance(s,str) or not 0<len(s.strip())<=160 or re.search(r"[\x00-\x1f<>]",s):return ""
    return "".join(c for c in unicodedata.normalize("NFKD",s).casefold() if c.isalnum() and not unicodedata.combining(c))

# Explicit provider-pair vocabulary; never add these to global binding rules.
# The retained Dec 6 PPL fixture has the same home side and date, with
# Vitória SC / Vitória Guimarães naming differences. Review only.
REVIEW_NAMES={"PPL":[("Vitória SC","Vitória Guimarães")]}

def review_key(scope,name):
    normalized=key(name)
    for a,b in REVIEW_NAMES.get(scope,[]):
        if normalized in (key(a),key(b)):return key(a)
    return normalized

def day(s):
    try:
        d=dt.date.fromisoformat(s)
        return d if d.isoformat()==s else None
    except (ValueError,TypeError):return None

def instant(s):
    try:
        t=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (ValueError,TypeError,AttributeError):return None

def score(s):
    return isinstance(s,list) and len(s)==2 and all(type(v) is int and 0<=v<=99 for v in s)

def compare(staged,reference):
    if not isinstance(staged,dict) or staged.get("source")!="OpenFootball football.json" or staged.get("season")!="2026-27" or staged.get("canonicalImport") is not False or not isinstance(staged.get("sourceRevision"),str) or not re.fullmatch(r"[0-9a-f]{40}",staged["sourceRevision"]) or not isinstance(staged.get("leagues"),list):raise ValueError("invalid staging")
    if not isinstance(reference,dict) or reference.get("provider")!="Football-Data.org" or not instant(reference.get("checkedAt")) or not isinstance(reference.get("matches"),list):raise ValueError("invalid reference")
    ix=defaultdict(list);alias_ix=defaultdict(list);source_rows=0;codes=set()
    for league in staged["leagues"]:
        if not isinstance(league,dict) or league.get("code") not in SCOPES or league["code"] in codes or not isinstance(league.get("matches"),list):raise ValueError("invalid league")
        codes.add(league["code"])
        for row in league["matches"]:
            if not isinstance(row,dict):raise ValueError("invalid staged row")
            h,a=key(row.get("home")),key(row.get("away"));d=day(row.get("sourceDate"))
            if not h or not a or h==a or d is None:raise ValueError("invalid staged identity")
            scope=SCOPES[league["code"]]
            ix[(scope,h,a)].append((d,row))
            alias_ix[(scope,review_key(scope,row["home"]),review_key(scope,row["away"]))].append((d,row))
            source_rows+=1
    if codes!=set(SCOPES) or source_rows!=staged.get("sourceRows"):raise ValueError("incomplete staging")
    rows=reference["matches"];ids=Counter(r["sourceMatchId"] for r in rows if isinstance(r,dict) and type(r.get("sourceMatchId")) is int)
    provisional=[];counts=Counter();by_league=defaultdict(Counter)
    for r in rows:
        if not isinstance(r,dict):counts["invalid_reference"]+=1;continue
        scope=r.get("competitionCode")
        if not isinstance(scope,str) or scope not in SCOPES.values():counts["outside_scope"]+=1;continue
        sid=r.get("sourceMatchId");t=instant(r.get("start"));h,a=key(r.get("a")),key(r.get("b"))
        if type(sid) is not int or sid<=0 or ids[sid]!=1 or not t or not h or not a or h==a:
            counts["invalid_reference"]+=1;by_league[scope]["invalid_reference"]+=1;continue
        # UTC date +/-1 is an advisory window, not an inferred local kickoff.
        found=[(d,s) for d,s in ix[(scope,h,a)] if abs((d-t.date()).days)<=1]
        # Alias candidates are distinct from exact-name candidates. Include
        # any additional candidate from the alias scope when checking ambiguity.
        alias_found=[(d,s) for d,s in alias_ix[(scope,review_key(scope,r["a"]),review_key(scope,r["b"]))] if abs((d-t.date()).days)<=1]
        if len(found)>1 or len(alias_found)>1:
            counts["ambiguous_candidate"]+=1;by_league[scope]["ambiguous_candidate"]+=1;continue
        if not found and not alias_found:
            counts["no_candidate"]+=1;by_league[scope]["no_candidate"]+=1;continue
        d,s=(found or alias_found)[0]
        mode="exact_names" if found else "scoped_name_review"
        provisional.append((r,scope,d,s,t,mode))
    claims=Counter((scope,d,key(s["home"]),key(s["away"])) for r,scope,d,s,t,mode in provisional)
    examples=[];score_states=Counter();date_states=Counter();name_modes=Counter()
    for r,scope,d,s,t,mode in provisional:
        identity=(scope,d,key(s["home"]),key(s["away"]))
        if claims[identity]!=1:
            counts["competing_reference"]+=1;by_league[scope]["competing_reference"]+=1;continue
        counts["review_candidate"]+=1;by_league[scope]["review_candidate"]+=1;name_modes[mode]+=1
        offset=(d-t.date()).days;date_states[str(offset)]+=1
        rs=r.get("score");ss=s.get("ft")
        if not score(ss):state="source_ft_missing"
        elif r.get("status")!="FINISHED" or not score(rs):state="reference_final_unverified"
        elif rs==ss:state="ft_agrees"
        else:state="ft_conflicts"
        score_states[state]+=1
        examples.append({"competitionCode":scope,"home":s["home"],"away":s["away"],"sourceDate":d.isoformat(),"referenceUtcDate":t.date().isoformat(),"utcDateOffsetDays":offset,"scoreState":state,"nameMode":mode})
    examples.sort(key=lambda r:(r["competitionCode"],r["sourceDate"],r["home"],r["away"]))
    return {"schemaVersion":1,"mode":"review_only","sourceRevision":staged["sourceRevision"],"referenceCheckedAt":reference["checkedAt"],"stagedRows":source_rows,"referenceRows":len(rows),"counts":dict(counts),"byLeague":{k:dict(v) for k,v in sorted(by_league.items())},"utcDateOffsets":dict(date_states),"scoreStates":dict(score_states),"nameModes":dict(name_modes),"reviewRows":examples[:100],"truncated":len(examples)>100,"networkRequests":0,"canonicalImport":False,"timezoneVerified":False}

def self_test():
    from copy import deepcopy
    leagues=[{"code":c,"matches":[]} for c in SCOPES]
    leagues[1]["matches"]=[{"sourceDate":"2026-12-08","home":"Á FC","away":"B","ft":[2,1]}]
    staged={"source":"OpenFootball football.json","season":"2026-27","sourceRevision":"a"*40,"canonicalImport":False,"sourceRows":1,"leagues":leagues}
    r={"sourceMatchId":1,"competitionCode":"PL","a":"A FC","b":"B","start":"2026-12-09T00:00:00Z","status":"FINISHED","score":[2,1]}
    ref={"provider":"Football-Data.org","checkedAt":"2026-12-09T01:00:00Z","matches":[r]}
    out=compare(staged,ref)
    assert out["counts"]=={"review_candidate":1} and out["scoreStates"]=={"ft_agrees":1} and out["utcDateOffsets"]=={"-1":1}
    assert not out["canonicalImport"] and not out["timezoneVerified"]
    assert compare(staged,{**ref,"matches":[{**r,"score":[3,1]}]})["scoreStates"]=={"ft_conflicts":1}
    assert compare(staged,{**ref,"matches":[{**r,"status":"LIVE"}]})["scoreStates"]=={"reference_final_unverified":1}
    assert compare(staged,{**ref,"matches":[r,{**r,"sourceMatchId":2}]})["counts"]=={"competing_reference":2}
    assert compare(staged,{**ref,"matches":[r,r]})["counts"]=={"invalid_reference":2}
    for change in ({"competitionCode":"ELC"},{"a":"A FC U21"},{"a":"B","b":"A FC"},{"start":"2026-12-11T00:00:00Z"}):
        assert compare(staged,{**ref,"matches":[{**r,**change}]})["counts"]=={"no_candidate":1}
    x=deepcopy(staged);x["leagues"][1]["matches"].append({**leagues[1]["matches"][0],"sourceDate":"2026-12-09"});x["sourceRows"]=2
    assert compare(x,ref)["counts"]=={"ambiguous_candidate":1}
    assert sum(out["counts"].values())==out["referenceRows"]
    # Test the real retained name difference without making it a global alias.
    z=deepcopy(staged)
    for l in z["leagues"]:
        l["matches"]=[{"sourceDate":"2026-12-06","home":"GD Estoril Praia","away":"Vitória Guimarães","ft":None}] if l["code"]=="pt.1" else []
    v={**r,"competitionCode":"PPL","a":"GD Estoril Praia","b":"Vitória SC","start":"2026-12-06T18:00:00Z"}
    p=compare(z,{**ref,"matches":[v]})
    assert p["nameModes"]=={"scoped_name_review":1} and p["scoreStates"]=={"source_ft_missing":1}
    assert compare(z,{**ref,"matches":[{**v,"competitionCode":"PL"}]})["counts"]=={"no_candidate":1}
    assert compare(z,{**ref,"matches":[{**v,"b":"Vitória SC U21"}]})["counts"]=={"no_candidate":1}
    exact={**v,"sourceMatchId":2,"b":"Vitória Guimarães"}
    assert compare(z,{**ref,"matches":[v,exact]})["counts"]=={"competing_reference":2}
    for l in z["leagues"]:
        if l["code"]=="pt.1":l["matches"].append({**l["matches"][0],"away":"Vitória SC"})
    z["sourceRows"]=2
    assert compare(z,{**ref,"matches":[exact]})["counts"]=={"ambiguous_candidate":1}
    print("PASS OpenFootball scoped name review, ambiguity and exclusive ownership")

if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:self_test()
    elif sys.argv[1:]==["--report"]:
        staged=json.loads((ROOT/"data/openfootball/2026-27.json").read_text(encoding="utf-8"))
        ref=json.loads((ROOT/"dist/football-data-matches.json").read_text(encoding="utf-8"))
        print(json.dumps(compare(staged,ref),ensure_ascii=False,indent=2))
    else:raise SystemExit("Specify --self-test or --report")
