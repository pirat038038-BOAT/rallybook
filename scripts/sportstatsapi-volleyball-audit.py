"""In-memory diagnostic for potential recovery from SportStatsAPI's documented match list.
No mutation or persistence of raw provider rows. Optional private review records contain only proposed missing set values.
"""
import datetime as dt
import gzip
import json
import unicodedata
from collections import Counter,defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

def norm(value):
    return unicodedata.normalize("NFC",value).strip().casefold() if isinstance(value,str) else ""

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (AttributeError,TypeError,ValueError):
        return None

def integer(value):
    if type(value) is int and 0<=value<=999:return value
    if isinstance(value,str) and value.isascii() and value.isdigit() and len(value)<=3:return int(value)
    return None

def identity(a,b,league,start):
    a,b,league=map(norm,(a,b,league));start=instant(start)
    if not a or not b or a==b or not league or not start:return None
    return (*sorted((a,b)),league,start)

def final_sets(m):
    """Conservative best-of-five final. Reject partial, placeholder and contradictory scores."""
    if m.get("status")!="Finished" or m.get("status_code") not in (None,"finished","completed"):return None
    a,b=m.get("home_team"),m.get("away_team")
    if not isinstance(a,dict) or not isinstance(b,dict):return None
    score=(integer(a.get("score")),integer(b.get("score")))
    if None in score or max(score)!=3 or min(score)>=3:return None
    parts=m.get("set_scores")
    if not isinstance(parts,dict):return None
    n=sum(score);wins=[0,0];out=[[],[]]
    for i in range(1,6):
        p=parts.get("s"+str(i))
        if i>n:
            if p not in (None,{}) and p!={"home":0,"away":0}:return None
            continue
        if not isinstance(p,dict) or max(wins)>=3:return None
        x,y=integer(p.get("home")),integer(p.get("away"))
        if x is None or y is None:return None
        target=15 if i==5 else 25
        if max(x,y)<target or abs(x-y)<2 or (max(x,y)>target and abs(x-y)!=2):return None
        wins[int(y>x)]+=1;out[0].append(x);out[1].append(y)
    return (score,out) if tuple(wins)==score else None

def compare(rows,local,day,preview=None):
    result=Counter(localFixtures=0,sourceRows=len(rows),sourceIdentityValid=0,uniqueExactMatches=0,ambiguousMatches=0,unmatchedLocal=0,potentialFinalSetRecovery=0,conflictingFinals=0)
    src=defaultdict(list);dst=defaultdict(list)
    def in_day(t):return t is not None and t.date().isoformat()==day
    for r in rows:
        if not isinstance(r,dict) or r.get("sport")!="volleyball":continue
        a,b=r.get("home_team"),r.get("away_team")
        if not all(isinstance(x,dict) and type(x.get("id")) is int and x["id"]>0 for x in (a,b)):continue
        if a["id"]==b["id"] or type(r.get("league_id")) is not int or r["league_id"]<=0:continue
        if type(r.get("match_id")) is not int or r["match_id"]<=0:continue
        k=identity(a.get("name"),b.get("name"),r.get("league_name"),r.get("start_at"))
        if k and in_day(k[-1]):src[k].append(r);result["sourceIdentityValid"]+=1
    ids=Counter(r.get("id") for r in local if isinstance(r,dict) and isinstance(r.get("id"),str))
    remote_ids=Counter(r.get("match_id") for g in src.values() for r in g)
    for r in local:
        if not isinstance(r,dict) or not in_day(instant(r.get("start"))):continue
        result["localFixtures"]+=1
        k=identity(r.get("a"),r.get("b"),r.get("competition"),r.get("start"))
        if k:dst[k].append(r)
    for k,group in dst.items():
        candidates=src.get(k,[])
        if not candidates:continue
        if len(group)!=1 or len(candidates)!=1 or ids[group[0].get("id")]!=1 or remote_ids[candidates[0]["match_id"]]!=1 or group[0].get("sourceConflicts"):
            result["ambiguousMatches"]+=len(group);continue
        r,m=group[0],candidates[0]
        result["uniqueExactMatches"]+=1
        # Only diagnostic candidates with an existing independently confirmed final
        # and identical overall score; gender and discipline are absent in API list.
        if r.get("status")!="completed":continue
        f=final_sets(m)
        if f is None:continue
        score,parts=f
        if norm(r.get("a"))!=norm(m["home_team"]["name"]):score=score[::-1];parts=parts[::-1]
        prior=r.get("score")
        if not isinstance(prior,list) or len(prior)!=2 or tuple(map(integer,prior))!=score:
            result["conflictingFinals"]+=1;continue
        if r.get("winner")!=(1 if score[0]>score[1] else 2):
            result["conflictingFinals"]+=1;continue
        old=r.get("periodScores") or [[],[]]
        if not isinstance(old,list) or len(old)!=2 or any(not isinstance(x,list) for x in old):
            result["conflictingFinals"]+=1;continue
        conflict=any(len(side)>len(parts[i]) or any(v not in (None,"") and integer(v)!=parts[i][j] for j,v in enumerate(side)) for i,side in enumerate(old))
        if conflict:result["conflictingFinals"]+=1;continue
        if any(len(side)!=len(parts[i]) or any(v in (None,"") for v in side) for i,side in enumerate(old)):
            result["potentialFinalSetRecovery"]+=1
            if preview is not None:
                # Only emit individual absent cells, not a duplicate source dataset.
                for i,side in enumerate(old):
                    for j,value in enumerate(parts[i]):
                        if j>=len(side) or side[j] in (None,""):
                            preview.append({"matchId":r["id"],"startUtc":k[-1].isoformat(),"competition":r["competition"],"teamA":r["a"],"teamB":r["b"],"set":j+1,"side":"AB"[i],"points":value,"providerMatchId":m["match_id"]})
    result["unmatchedLocal"]=result["localFixtures"]-result["uniqueExactMatches"]
    return dict(result)

def read_local(day,root=None):
    root=Path(root) if root else Path(__file__).resolve().parents[1]
    start=dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc)
    thai=ZoneInfo("Asia/Bangkok")
    days={(start+dt.timedelta(hours=h)).astimezone(thai).date().isoformat() for h in (0,23)}
    rows=[]
    for date in sorted(days):
        p=root/"dist"/"sports-daily"/"volleyball"/(date+".json.gz")
        if not p.exists():continue
        doc=json.loads(gzip.decompress(p.read_bytes()))
        if doc.get("sport")!="volleyball" or doc.get("date")!=date or not isinstance(doc.get("matches"),list):continue
        rows.extend(doc["matches"])
    return rows
