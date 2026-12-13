"""Optional VolleyballAPI.com standing recovery, using exact match identity only.

Free plan: at most two calls per hourly execution, stop on absent quota
headers or when fewer than five calls remain. No odds endpoint is assumed.
"""
import datetime as dt
import gzip,json,os,pathlib,re,tempfile,time,unicodedata,runpy,email.utils
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from collections import Counter
from copy import deepcopy

ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE="https://api.volleyballapi.com/v1"
TH=ZoneInfo("Asia/Bangkok")
STATE=ROOT/"data/volleyball-api-recovery-state.json"
META=runpy.run_path(str(ROOT/"scripts/volleyball-metadata-recovery.py"))
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (ValueError,TypeError,AttributeError): return None

def key(v):
    return META["norm"](v)

def bind(rows,external,statuses=('scheduled','live')):
    """Match exact ordered or reversed team names, start, competition, gender.
    Do not assume aliases or combine records from distinct leagues."""
    found={}
    local_ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    remote_ids=Counter(m.get('id') for m in external if isinstance(m,dict) and isinstance(m.get('id'),str))
    for m in external:
        if not isinstance(m,dict) or m.get("discipline")!="indoor":continue
        a,b=m.get("team_a") or {},m.get("team_b") or {}
        comp=m.get("competition") or {}
        if not all(isinstance(x,dict) for x in (a,b,comp)):continue
        t=stamp(m.get("start_utc"))
        if not t or not all(isinstance(x,str) and re.fullmatch(p,x) for x,p in ((a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(comp.get("id"),r"cp_[A-Za-z0-9]+"),(m.get("id"),r"mt_[A-Za-z0-9]+"))):continue
        if remote_ids[m["id"]]!=1 or not key(comp.get("name")) or not key(b.get("name")):continue
        if a["id"]==b["id"] or not key(a.get("name")) or key(a.get("name"))==key(b.get("name")):continue
        candidates=[]
        for r in rows:
            if not isinstance(r,dict) or not isinstance(r.get("id"),str) or not r["id"].strip() or local_ids[r["id"]]!=1:continue
            if r.get("status") not in statuses or r.get("sourceConflicts"):continue
            if r.get("gender") not in ("men","women","mixed") or r["gender"]!=m.get("gender"):continue
            if key(r.get("competition"))!=key(comp.get("name")) or stamp(r.get("start"))!=t:continue
            if r.get("discipline") not in ("teams","indoor"):continue
            names=(key(r.get("a")),key(r.get("b")))
            if names==(key(a.get("name")),key(b.get("name"))): ids=(a["id"],b["id"])
            elif names==(key(b.get("name")),key(a.get("name"))): ids=(b["id"],a["id"])
            else:continue
            candidates.append((r["id"],ids))
        if len(candidates)==1:
            mid,ids=candidates[0]
            found.setdefault(mid,[]).append((comp["id"],comp.get("season"),m["gender"],ids,m["id"]))
    return {mid:links[0] for mid,links in found.items() if len(links)==1}

def record(raw,comp,scope,checked,url):
    if not isinstance(raw,dict):return None
    vals=[raw.get(k) for k in ("rank","played","won","lost","points")]
    if any(type(v) is not int or v<0 for v in vals) or vals[0]<1:return None
    rank,played,wins,losses,points=vals
    team=raw.get("team") or {}
    if not isinstance(team,dict) or played!=wins+losses or not team.get("id") or not team.get("name"):return None
    return dict(teamId=team["id"],name=team["name"],rank=rank,points=points,wins=wins,losses=losses,
                scope=scope,season=str(comp["season"]),league=comp["name"],gender=comp["gender"],
                source=url,provider="VolleyballAPI",checkedAt=checked,basis="provider_computed_table",
                views={"overall":{"played":played,"wins":wins,"draws":0,"losses":losses}})

def complete(s):
    if not isinstance(s,dict):return False
    views=s.get('views')
    overall=views.get('overall') if isinstance(views,dict) else None
    overall=overall if isinstance(overall,dict) else {}
    values=[overall.get(k) if overall.get(k) is not None else s.get(k) for k in ('wins','losses')]
    values.extend((s.get('rank'),s.get('points')))
    return all(type(v) in (int,float) and 0<=v<float('inf') and v==int(v) for v in values) and values[2]>0

def standing_gaps(rows):
    gaps=[]
    for r in rows:
        if r.get("status") not in ("scheduled","live") or r.get("sourceConflicts"):continue
        sides=r.get("standings")
        if not isinstance(sides,list) or len(sides)!=2 or not all(complete(s) for s in sides):
            gaps.append(r)
    return gaps

def report_skip(reason):
    # Fixed reason codes only; no provider payloads or credentials.
    print("VolleyballAPI recovery skipped: "+reason,flush=True)

def fill(doc,links,payload,checked):
    comp=payload.get("competition") or {}
    if not isinstance(comp,dict) or comp.get("discipline")!="indoor" or comp.get("season") is None or not key(comp.get("name")):return 0
    tables=payload.get("tables")
    if not isinstance(tables,list):return 0
    url=BASE+"/competitions/"+str(comp.get("id"))+"/standings"
    changed=0
    for r in doc["matches"]:
        link=links.get(r["id"])
        if not link or link[:3]!=(comp.get("id"),comp.get("season"),comp.get("gender")):continue
        pairs=[]
        for table in tables:
            if not isinstance(table,dict) or not isinstance(table.get("rows"),list):continue
            rows=table["rows"]
            scope=" / ".join(str(table[k]) for k in ("stage","pool") if table.get(k)) or "league"
            pair=[]
            for tid in link[3]:
                matches=[x for x in rows if isinstance(x,dict) and isinstance(x.get("team"),dict) and x["team"].get("id")==tid]
                pair.append(record(matches[0],comp,scope,checked,url) if len(matches)==1 else None)
            if all(pair):pairs.append(pair)
        if len(pairs)!=1:continue
        raw=r.get("standings")
        if raw is None or raw==[]:raw=[None,None]
        if not isinstance(raw,list) or len(raw)>2:continue
        old=(raw+[None,None])[:2]
        if any(v is not None and not isinstance(v,dict) for v in old):continue
        # Never mix standings from incompatible scopes, seasons or providers.
        # If one side is already populated, require the same native table
        # snapshot before filling its missing counterpart.
        pair=pairs[0]
        if r.get("sourceConflicts"):
            continue
        observed,kickoff=stamp(checked),stamp(r.get("start"))
        if not observed or not kickoff or observed>=kickoff or r.get("status")!="scheduled":
            continue
        if r.get("kickoffConfirmed") is False or r.get("timeValid") is False:
            continue
        populated=[i for i,v in enumerate(old) if v]
        if any(any(old[i].get(k)!=pair[i].get(k) for k in
                   ("provider","teamId","season","scope","source","league","gender"))
               for i in populated):
            continue
        # Refresh a partial pair together, but never replace an existing
        # complete side with a later snapshot or conflicting values.
        if any(complete(old[i]) and old[i]!=pair[i] for i in populated):
            continue
        if any(not complete(old[i]) and any(old[i].get(k) is not None and
               old[i].get(k)!=pair[i].get(k) for k in ("rank","points","wins","losses"))
               for i in populated):
            continue
        for i,new in enumerate(pair):
            if not old[i] or not complete(old[i]):
                old[i]=new
                changed+=1
        r["standings"]=old
    return changed

def set_count(v):
    if type(v) is int and v>=0:return v
    if isinstance(v,str) and re.fullmatch(r"[0-9]{1,3}",v):return int(v)
    return None

def final_result(m):
    if m.get("status")!="finished" or m.get("sets_complete") is not True:return None
    score=m.get("score") or {}
    if not isinstance(score,dict):return None
    a,b=score.get("a"),score.get("b")
    if type(a) is not int or type(b) is not int or min(a,b)<0 or max(a,b)!=3 or min(a,b)>=3:return None
    if m.get("winner")!=("a" if a>b else "b"):return None
    sets=m.get("sets")
    if not isinstance(sets,list) or len(sets)!=a+b:return None
    wins=[0,0];parts=[[],[]]
    for i,s in enumerate(sets,1):
        if not isinstance(s,dict) or s.get("set")!=i or max(wins)>=3:return None
        x,y=s.get("a"),s.get("b")
        if type(x) is not int or type(y) is not int or min(x,y)<0:return None
        target=15 if i==5 else 25
        if max(x,y)<target or max(x,y)-min(x,y)<2 or (max(x,y)>target and abs(x-y)!=2):return None
        wins[int(y>x)]+=1
        parts[0].append(str(x));parts[1].append(str(y))
    if wins!=[a,b]:return None
    return [str(a),str(b)],parts,1 if a>b else 2

RESULT_STATUSES=("scheduled","live","completed","unconfirmed","postponed","cancelled")

def fill_results(doc,external,checked,verified_links=None):
    links=bind(doc["matches"],external,RESULT_STATUSES) if verified_links is None else verified_links
    by_id={}
    for m in external:
        if isinstance(m,dict) and isinstance(m.get("id"),str):
            by_id.setdefault(m["id"],[]).append(m)
    changed=0
    for r in doc["matches"]:
        link=links.get(r["id"])
        if not link or r.get("sourceConflicts") or r.get("status") not in ("scheduled","unconfirmed","completed","live"):continue
        matches=by_id.get(link[4],[])
        if len(matches)!=1:continue
        m=matches[0];result=final_result(m)
        if not result or not stamp(r.get("start")) or not stamp(checked) or stamp(r["start"])>stamp(checked):continue
        score,parts,winner=result
        if link[3][0]!=m["team_a"]["id"]:score=score[::-1];parts=parts[::-1];winner=3-winner
        old=r.get("score") or []
        if not isinstance(old,list):continue
        if any(v not in (None,"") for v in old):
            if len(old)!=2:continue
            # A live set-win total may advance, but never decrease. Existing
            # final/unknown-status observations still require exact agreement.
            if any(v not in (None,"") and (set_count(v) is None or (set_count(v)>int(score[i]) if r.get("status")=="live" else set_count(v)!=int(score[i]))) for i,v in enumerate(old)):continue
        prior=r.get("periodScores") or []
        if not isinstance(prior,list):continue
        if any(prior) and prior!=parts:
            if len(prior)!=2 or any(not isinstance(x,list) for x in prior):continue
            if any(len(side)>len(parts[i]) or any(v not in (None,"") and set_count(v)!=int(parts[i][j]) for j,v in enumerate(side)) for i,side in enumerate(prior)):continue
        if r.get("winner") is not None and (type(r["winner"]) is not int or r["winner"]!=winner):continue
        if r.get("status")=="completed" and len(old)==2 and all(v not in (None,"") for v in old) and len(prior)==2 and all(isinstance(x,list) and len(x)==len(parts[i]) and all(set_count(v)==int(parts[i][j]) for j,v in enumerate(x)) for i,x in enumerate(prior)) and r.get("winner")==winner:continue
        r.update(status="completed",score=score,periodScores=parts,winner=winner)
        evidence=dict(provider="VolleyballAPI",source=BASE+"/matches/"+m["id"],checkedAt=checked)
        old_evidence=r.get("alsoReportedBy")
        r["alsoReportedBy"]=[x for x in (old_evidence if isinstance(old_evidence,list) else []) if isinstance(x,dict) and x.get("provider")!="VolleyballAPI"]+[evidence]
        r["volleyballResultRecovery"]=evidence
        changed+=1
    return changed

def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def save(p,doc):
    data=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=pathlib.Path(f.name);f.write(data)
    try:tmp.replace(p)
    finally:tmp.unlink(missing_ok=True)

def fetch(path,token,params=None):
    url=BASE+path+("?"+urlencode(params) if params else "")
    req=Request(url,headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
    with build_opener(NoRedirect()).open(req,timeout=12) as res:
        raw=res.read(8000001)
        if len(raw)>8000000:raise ValueError("Response too large")
        envelope=json.loads(raw)
        data=envelope["data"]
        meta=envelope.get("meta") or {}
        remaining=res.headers.get("X-Quota-Remaining")
        limit=res.headers.get("X-Quota-Limit")
    return data,int(remaining) if remaining and remaining.isdigit() else None,int(limit) if limit and limit.isdigit() else None,meta

def needs_result(row,now):
    if row.get("sourceConflicts") or row.get("status") not in ("scheduled","unconfirmed","completed","live"):return False
    start=stamp(row.get("start"))
    if not start or start>now:return False
    if row.get("status")=="live":return now-start>=dt.timedelta(hours=3)
    score=row.get("score") or []
    parts=row.get("periodScores") or []
    if row.get("status")!="completed" or type(row.get("winner")) is not int or row.get("winner") not in (1,2):return True
    if not isinstance(score,list) or len(score)!=2 or any(set_count(v) is None for v in score):return True
    a,b=map(set_count,score)
    if a==b or row["winner"]!=(1 if a>b else 2):return True
    if not isinstance(parts,list) or len(parts)!=2 or not all(isinstance(v,list) and v for v in parts):return True
    if len(parts[0])!=len(parts[1]) or len(parts[0])!=a+b or any(set_count(v) is None for side in parts for v in side):return True
    pairs=[(set_count(x),set_count(y)) for x,y in zip(*parts)]
    return any(abs(x-y)<2 for x,y in pairs) or (sum(x>y for x,y in pairs),sum(y>x for x,y in pairs))!=(a,b)

def query_day(now, yesterday_has_gaps):
    # Free plan exposes only today and yesterday. Rotate the date without
    # spending additional calls; use UTC for the provider's date allowance.
    utc=now.astimezone(dt.timezone.utc)
    return (utc.date()-dt.timedelta(days=1 if yesterday_has_gaps and utc.hour%3==0 else 0)).isoformat()

def snapshot_days(now):
    # The free UTC today/yesterday window overlaps three Bangkok calendar days.
    # Also retain the preceding two local dates for existing result recovery.
    day=now.astimezone(TH).date()
    return [(day+dt.timedelta(days=i)).isoformat() for i in (-2,-1,0,1)]

def collection_gaps(rows,now):
    today=now.astimezone(dt.timezone.utc).date()
    counts={today.isoformat():0,(today-dt.timedelta(days=1)).isoformat():0}
    standing_ids={r["id"] for r in standing_gaps(rows)}
    for r in rows:
        t=stamp(r.get("start"))
        if not t or r.get("sourceConflicts"):continue
        date=t.date().isoformat()
        if date not in counts:continue
        if r["id"] in standing_ids or needs_result(r,now) or META["needs_metadata"](r):
            counts[date]+=1
    return counts

def collection_day(now,counts,attempts=None):
    today=now.astimezone(dt.timezone.utc).date().isoformat()
    yesterday=(now.astimezone(dt.timezone.utc).date()-dt.timedelta(days=1)).isoformat()
    eligible=[d for d in (today,yesterday) if counts.get(d,0)>0]
    if len(eligible)<2:return eligible[0] if eligible else today
    attempts=attempts if isinstance(attempts,dict) else {}
    floor=dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    def priority(d):
        last=stamp(attempts.get(d))
        if last and last>now:last=None
        return (last or floor,d!=today)
    # Actual attempted dates, not the UTC hour of the queued workflow, decide
    # fairness. This prevents repeated late runs from starving yesterday.
    return min(eligible,key=priority)

def collection_attempts(state,now):
    days={now.astimezone(dt.timezone.utc).date().isoformat(),(now.astimezone(dt.timezone.utc).date()-dt.timedelta(days=1)).isoformat()}
    raw=state.get("dateAttempts")
    raw=raw if isinstance(raw,dict) else {}
    out={}
    for d,v in raw.items():
        t=stamp(v)
        if d in days and t and t<=now:out[d]=t.isoformat()
    legacy=stamp(state.get("lastAttempt"))
    d=state.get("queryDate")
    if isinstance(d,str) and d in days and legacy and legacy<=now and (d not in out or legacy>stamp(out[d])):
        out[d]=legacy.isoformat()
    return out

def standing_targets(rows,external):
    # Bind across snapshots, not just today's Bangkok file. Reject ambiguous
    # joins across dates, and spend one table request on all its bound fixtures.
    all_links=bind(rows,external)
    gap_ids={r["id"] for r in standing_gaps(rows)}
    links={k:v for k,v in all_links.items() if k in gap_ids}
    counts=Counter(v[0] for v in links.values())
    return links,counts

def valid_quota(remaining,limit):
    return type(limit) is int and limit==50 and type(remaining) is int and 0<=remaining<=limit

def identity_gap_analysis(rows,matches,selected_day):
    """Aggregate possible matching obstacles. Never use relaxed matches to write data."""
    relevant=[r for r in rows if isinstance(r,dict) and stamp(r.get("start")) and stamp(r["start"]).date().isoformat()==selected_day]
    counters=Counter()
    def pair(a,b):
        if not all(isinstance(x,str) and x.strip() for x in (a,b)):return None
        p=tuple(sorted((key(a),key(b))))
        return p if p[0]!=p[1] else None
    for m in matches:
        if not isinstance(m,dict):counters["invalidProviderRow"]+=1;continue
        if m.get("discipline")!="indoor":counters["nonIndoorProviderRow"]+=1;continue
        a,b,c=(m.get(k) for k in ("team_a","team_b","competition"))
        if not all(isinstance(x,dict) for x in (a,b,c)):counters["invalidProviderRow"]+=1;continue
        t=stamp(m.get("start_utc"));p=pair(a.get("name"),b.get("name"))
        if not t or not p or not key(c.get("name")):counters["invalidProviderRow"]+=1;continue
        if not all(isinstance(x,str) and re.fullmatch(pat,x) for x,pat in ((m.get("id"),r"mt_[A-Za-z0-9]+"),(a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(c.get("id"),r"cp_[A-Za-z0-9]+"))):counters["invalidProviderIdentity"]+=1;continue
        candidates=[r for r in relevant if pair(r.get("a"),r.get("b"))==p]
        if not candidates:counters["teamNamesNotFound"]+=1;continue
        near=[r for r in candidates if abs((stamp(r["start"])-t).total_seconds())<=3600]
        exact=[r for r in near if stamp(r["start"])==t]
        if not exact:
            counters["nearKickoffOnly" if near else "kickoffNotEqual"]+=1
            continue
        league=[r for r in exact if key(r.get("competition"))==key(c.get("name"))]
        if not league:counters["competitionNotEqual"]+=1;continue
        eligible=[r for r in league if r.get("gender")==m.get("gender") and r.get("gender") in ("men","women","mixed") and r.get("discipline") in ("teams","indoor")]
        if not eligible:counters["genderOrDisciplineNotEqual"]+=1;continue
        if len(eligible)!=1:counters["ambiguousLocalIdentity"]+=1;continue
        if eligible[0].get("sourceConflicts") or eligible[0].get("status") not in RESULT_STATUSES:counters["disputedOrUnsupportedStatus"]+=1;continue
        counters["possibleExactIdentity"]+=1
    return dict(sorted(counters.items()))

def league_alias_candidates(rows,matches,selected_day,checked):
    """Private review only. Never approve an alias from a similar fixture."""
    def name(v):
        return key(v) if isinstance(v,str) and len(v)<=200 and not re.search(r"[\x00-\x1f<>]",v) else ""
    def identity(a,b,start):
        a,b=name(a),name(b);t=stamp(start)
        return (*sorted((a,b)),t) if a and b and a!=b and t else None
    local={};remote={}
    ids=Counter(r.get("id") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
    mids=Counter(m.get("id") for m in matches if isinstance(m,dict) and isinstance(m.get("id"),str))
    for r in rows:
        if not isinstance(r,dict):continue
        k=identity(r.get("a"),r.get("b"),r.get("start"))
        if k and k[-1].date().isoformat()==selected_day:local.setdefault(k,[]).append(r)
    for m in matches:
        if not isinstance(m,dict):continue
        a,b,c=(m.get(x) for x in ("team_a","team_b","competition"))
        if not all(isinstance(x,dict) for x in (a,b,c)):continue
        k=identity(a.get("name"),b.get("name"),m.get("start_utc"))
        if k and k[-1].date().isoformat()==selected_day:remote.setdefault(k,[]).append(m)
    result=[]
    for k,group in local.items():
        candidates=remote.get(k,[])
        if len(group)!=1 or len(candidates)!=1:continue
        r,m=group[0],candidates[0]
        a,b,c=(m[x] for x in ("team_a","team_b","competition"))
        if not isinstance(r.get("id"),str) or not name(r["id"]) or ids[r["id"]]!=1 or not isinstance(m.get("id"),str) or mids[m["id"]]!=1:continue
        if r.get("sourceConflicts") or r.get("status") not in RESULT_STATUSES or r.get("status")=="cancelled":continue
        if r.get("gender") not in ("men","women","mixed") or r["gender"]!=m.get("gender") or r.get("discipline") not in ("teams","indoor") or m.get("discipline")!="indoor":continue
        if not all(isinstance(v,str) and re.fullmatch(p,v) for v,p in ((m.get("id"),r"mt_[A-Za-z0-9]+"),(a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(c.get("id"),r"cp_[A-Za-z0-9]+"))) or a["id"]==b["id"]:continue
        l1,l2=name(r.get("competition")),name(c.get("name"))
        if not l1 or not l2 or l1==l2:continue
        result.append({"localMatchId":r["id"],"providerMatchId":m["id"],"providerCompetitionId":c["id"],"localCompetition":r["competition"],"providerCompetition":c["name"],"gender":r["gender"],"startUtc":k[-1].isoformat(),"checkedAt":checked,"status":"review_required"})
    return sorted(result,key=lambda x:(x["startUtc"],x["localMatchId"]))

def source_review_candidates(rows,matches,selected_day,checked):
    """Fixture-specific review queue for unresolved identities, not bindings.
    Require a unique two-team/time or one-team/league/time anchor in both
    directions. Missing gender is a review reason, never implicit agreement.
    """
    def clean(v):
        return isinstance(v,str) and 0<len(v.strip())<=200 and not re.search(r"[\x00-\x1f<>]",v)
    def info(a,b,league,start):
        if not all(clean(x) for x in (a,b,league)):return None
        t=stamp(start);p=(key(a),key(b))
        return (p,key(league),t) if t and t.date().isoformat()==selected_day and p[0]!=p[1] else None
    locals_=[];sources=[]
    ids=Counter(r.get("id") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
    mids=Counter(m.get("id") for m in matches if isinstance(m,dict) and isinstance(m.get("id"),str))
    for r in rows:
        if not isinstance(r,dict):continue
        ident=info(r.get("a"),r.get("b"),r.get("competition"),r.get("start"))
        if ident:locals_.append((r,ident))
    for m in matches:
        if not isinstance(m,dict):continue
        a,b,c=(m.get(k) for k in ("team_a","team_b","competition"))
        if not all(isinstance(v,dict) for v in (a,b,c)):continue
        ident=info(a.get("name"),b.get("name"),c.get("name"),m.get("start_utc"))
        if ident:sources.append((m,ident))
    edges=[];local_degree=Counter();source_degree=Counter()
    for i,(r,(p,l,t)) in enumerate(locals_):
        for j,(m,(q,league,start)) in enumerate(sources):
            if t!=start:continue
            shared=len(set(p)&set(q))
            if shared!=2 and not (shared==1 and l==league):continue
            # Count even otherwise unusable observations as ambiguity blockers.
            edges.append((i,j,shared,l==league))
            local_degree[i]+=1;source_degree[j]+=1
    out=[]
    for i,j,shared,same_league in edges:
        if local_degree[i]!=1 or source_degree[j]!=1:continue
        r,(p,l,t)=locals_[i];m,(q,league,start)=sources[j]
        a,b,c=(m[k] for k in ("team_a","team_b","competition"))
        if not clean(r.get("id")) or ids[r["id"]]!=1 or r.get("sourceConflicts") or r.get("status") not in RESULT_STATUSES or r.get("status")=="cancelled":continue
        if not all(isinstance(v,str) and re.fullmatch(pattern,v) for v,pattern in ((m.get("id"),r"mt_[A-Za-z0-9]+"),(a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(c.get("id"),r"cp_[A-Za-z0-9]+"))) or a["id"]==b["id"] or mids[m["id"]]!=1:continue
        if m.get("discipline")!="indoor" or m.get("gender") not in ("men","women","mixed") or c.get("gender") not in (None,m["gender"]) or c.get("discipline") not in (None,"indoor"):continue
        if not META["missing"](r.get("gender")) and r["gender"]!=m["gender"]:continue
        if not META["missing"](r.get("discipline")) and r["discipline"] not in ("teams","indoor"):continue
        reasons=[]
        if shared==1:reasons.append("team_name_difference")
        if not same_league:reasons.append("league_name_difference")
        if META["missing"](r.get("gender")):reasons.append("local_gender_missing")
        if META["missing"](r.get("discipline")):reasons.append("local_discipline_missing")
        if not reasons:continue
        out.append({"localMatchId":r["id"],"providerMatchId":m["id"],"providerCompetitionId":c["id"],"localTeams":[r["a"],r["b"]],"providerTeams":[a["name"],b["name"]],"providerTeamIds":[a["id"],b["id"]],"localCompetition":r["competition"],"providerCompetition":c["name"],"gender":m["gender"],"startUtc":t.isoformat(),"checkedAt":checked,"reasons":reasons,"status":"review_required"})
    return sorted(out,key=lambda x:(x["startUtc"],x["localMatchId"]))

def retain_alias_reviews(old,new,now):
    """Keep recent private proposals across rotating query days, bounded to 100."""
    entries={}
    for r in (old if isinstance(old,list) else [])+new:
        if not isinstance(r,dict) or r.get("status")!="review_required":continue
        t=stamp(r.get("checkedAt"));start=stamp(r.get("startUtc"))
        a,b=r.get("localMatchId"),r.get("providerMatchId")
        if not t or not start or not now-dt.timedelta(days=7)<=t<=now or not isinstance(a,str) or not isinstance(b,str):continue
        k=(a,b,start)
        if k not in entries or t>=stamp(entries[k]["checkedAt"]):entries[k]=r
    return sorted(entries.values(),key=lambda r:stamp(r["checkedAt"]),reverse=True)[:100]

def team_spelling_key(value):
    # Only formatting differences in Latin-script names: never remove words,
    # age/gender suffixes, club identifiers or non-Latin combining marks.
    text=key(value)
    if not text or any(ch.isalpha() and "LATIN" not in unicodedata.name(ch,"") for ch in text):return text
    text="".join(ch for ch in unicodedata.normalize("NFD",text) if unicodedata.category(ch)!="Mn")
    return " ".join(re.sub(r"[.\-‐‑–—'’]", " ",text).split())

def official_fixture_metadata(rows,reviews,confirmations,checked,approved=None):
    """Use separately checked official schedules to fill only missing scope.
    The mapping is fixture-specific, never a permanent league/team alias.
    """
    counts=Counter(confirmedFixtures=0,recoveredFields=0)
    now=stamp(checked)
    if not now or not isinstance(reviews,list) or not isinstance(confirmations,list):return dict(counts)
    fields=("localMatchId","providerMatchId","providerCompetitionId","localTeams","providerTeams","providerTeamIds","localCompetition","providerCompetition","startUtc","gender")
    local_ids=Counter(r.get("id") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
    manifest_ids=Counter(c.get("localMatchId") for c in confirmations if isinstance(c,dict) and isinstance(c.get("localMatchId"),str))
    manifest_remote=Counter(c.get("providerMatchId") for c in confirmations if isinstance(c,dict) and isinstance(c.get("providerMatchId"),str))
    for c in confirmations:
        if not isinstance(c,dict) or c.get("scope")!="fixture_only" or c.get("discipline")!="indoor" or c.get("gender") not in ("men","women","mixed"):continue
        lid,mid=c.get("localMatchId"),c.get("providerMatchId")
        if not isinstance(lid,str) or not isinstance(mid,str) or not re.fullmatch(r"mt_[A-Za-z0-9]+",mid) or local_ids[lid]!=1 or manifest_ids[lid]!=1 or manifest_remote[mid]!=1:continue
        official=c.get("officialSource")
        if not isinstance(official,str) or not re.fullmatch(r"https://(?:www\.)?(?:portailfvwb\.be|trentinovolley\.it|lubevolley\.it|praiaclube\.org\.br|cvf\.cz|primevolleyballleague\.com)/[^\s<>]+",official):continue
        try:verified=dt.date.fromisoformat(c.get("verifiedDate"))
        except (ValueError,TypeError):continue
        if not now.date()-dt.timedelta(days=2)<=verified<=now.date():continue
        candidates=[x for x in reviews if isinstance(x,dict) and x.get("status")=="review_required" and all(x.get(k)==c.get(k) for k in fields)]
        if len(candidates)!=1:continue
        observed=stamp(candidates[0].get("checkedAt"));kickoff=stamp(c.get("startUtc"))
        if not observed or not kickoff or not now-dt.timedelta(hours=48)<=observed<=now:continue
        p,q=c.get("localTeams"),c.get("providerTeams")
        if not all(isinstance(v,list) and len(v)==2 and all(isinstance(x,str) and key(x) for x in v) for v in (p,q)):continue
        if len(set(map(key,p)))!=2 or set(map(key,p))!=set(map(key,q)):continue
        matching=[r for r in rows if isinstance(r,dict) and stamp(r.get("start"))==kickoff and {key(r.get("a")),key(r.get("b"))}==set(map(key,p))]
        if len(matching)!=1:continue
        r=matching[0]
        if r.get("id")!=lid or [r.get("a"),r.get("b")]!=p or r.get("competition")!=c.get("localCompetition") or r.get("sourceConflicts") or r.get("status") not in ("scheduled","live","completed","unconfirmed"):continue
        if not META["missing"](r.get("gender")) and r["gender"]!=c["gender"]:continue
        if not META["missing"](r.get("discipline")) and r["discipline"] not in ("teams","indoor"):continue
        evidence=r.get("fieldEvidence")
        if evidence is not None and not isinstance(evidence,dict):continue
        counts["confirmedFixtures"]+=1
        if approved is not None:approved.append(c)
        for field,value in (("gender",c["gender"]),("discipline","teams")):
            if not META["missing"](r.get(field)) or (evidence and field in evidence):continue
            if r.get("fieldEvidence") is None:r["fieldEvidence"]={}
            r[field]=value
            r["fieldEvidence"][field]={"provider":"VolleyballAPI","source":BASE+"/matches/"+mid,"checkedAt":observed.isoformat(),"officialCorroboration":official,"associationBasis":"official_fixture_schedule"}
            counts["recoveredFields"]+=1
    return dict(counts)

def official_fixture_links(rows,matches,approved):
    """Use a fixture-specific official confirmation only with a fresh provider
    observation matching every reviewed ID, label and UTC start. No generic
    alias reuse. Reject even invalid competing observations on the same pair.
    """
    links={}
    for c in approved:
        lid,mid=c["localMatchId"],c["providerMatchId"]
        local=[r for r in rows if isinstance(r,dict) and r.get("id")==lid]
        remote=[m for m in matches if isinstance(m,dict) and m.get("id")==mid]
        if len(local)!=1 or len(remote)!=1:continue
        r,m=local[0],remote[0]
        t=stamp(c["startUtc"])
        p=c["localTeams"];q=c["providerTeams"];team_ids=c["providerTeamIds"]
        if not t or stamp(r.get("start"))!=t or [r.get("a"),r.get("b")]!=p or r.get("competition")!=c["localCompetition"]:continue
        if r.get("sourceConflicts") or r.get("status") not in ("scheduled","live","completed","unconfirmed") or r.get("gender")!=c["gender"] or r.get("discipline") not in ("teams","indoor"):continue
        if stamp(m.get("start_utc"))!=t or m.get("gender")!=c["gender"] or m.get("discipline")!="indoor" or m.get("status") not in ("scheduled","live","finished"):continue
        a,b,comp=(m.get(k) for k in ("team_a","team_b","competition"))
        if not all(isinstance(v,dict) for v in (a,b,comp)):continue
        if [a.get("name"),b.get("name")]!=q or [a.get("id"),b.get("id")]!=team_ids or comp.get("id")!=c["providerCompetitionId"] or comp.get("name")!=c["providerCompetition"]:continue
        if comp.get("gender") not in (None,c["gender"]) or comp.get("discipline") not in (None,"indoor"):continue
        if not all(isinstance(v,str) and re.fullmatch(pat,v) for v,pat in ((mid,r"mt_[A-Za-z0-9]+"),(a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(comp.get("id"),r"cp_[A-Za-z0-9]+"))) or a["id"]==b["id"]:continue
        pair={key(v) for v in p}
        if len(pair)!=2 or pair!={key(v) for v in q}:continue
        rivals=[]
        for other in matches:
            if not isinstance(other,dict) or stamp(other.get("start_utc"))!=t:continue
            oa,ob=other.get("team_a"),other.get("team_b")
            if isinstance(oa,dict) and isinstance(ob,dict) and {key(oa.get("name")),key(ob.get("name"))}==pair:rivals.append(other)
        if len(rivals)!=1:continue
        ordered=(a["id"],b["id"]) if key(p[0])==key(q[0]) else (b["id"],a["id"])
        links[lid]=(comp["id"],comp.get("season"),c["gender"],ordered,mid)
    return links

def merge_fixture_links(exact,official):
    """Exclude conflicts across independently approved and exact associations."""
    merged={}
    conflicts=set()
    for lid in set(exact)|set(official):
        if lid in exact and lid in official and exact[lid]!=official[lid]:
            conflicts.update((exact[lid][4],official[lid][4]));continue
        merged[lid]=exact[lid] if lid in exact else official[lid]
    counts=Counter(v[4] for v in merged.values())
    return {k:v for k,v in merged.items() if v[4] not in conflicts and counts[v[4]]==1}

def corroborated_metadata(rows,matches,selected_day,checked,complete_page):
    """Match finished fixtures with a different league label or a minor team
    spelling variation only when independent complete set scores corroborate
    identity. Never create reusable aliases or import a new result.
    """
    counts=Counter(matchedFixtures=0,recoveredFields=0)
    if not complete_page or not stamp(checked):return dict(counts)
    def identity(a,b,start):
        a,b=team_spelling_key(a),team_spelling_key(b);t=stamp(start)
        return (*sorted((a,b)),t) if a and b and a!=b and t and t.date().isoformat()==selected_day else None
    local={};remote={}
    local_ids=Counter(r.get("id") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
    remote_ids=Counter(m.get("id") for m in matches if isinstance(m,dict) and isinstance(m.get("id"),str))
    for r in rows:
        if not isinstance(r,dict):continue
        k=identity(r.get("a"),r.get("b"),r.get("start"))
        if k:local.setdefault(k,[]).append(r)
    for m in matches:
        if not isinstance(m,dict):continue
        a,b=m.get("team_a"),m.get("team_b")
        if not isinstance(a,dict) or not isinstance(b,dict):continue
        k=identity(a.get("name"),b.get("name"),m.get("start_utc"))
        if k:remote.setdefault(k,[]).append(m)
    for k,group in local.items():
        candidates=remote.get(k,[])
        if len(group)!=1 or len(candidates)!=1:continue
        r,m=group[0],candidates[0]
        a,b,c=m["team_a"],m["team_b"],m.get("competition")
        if not isinstance(c,dict) or not key(c.get("name")) or not key(r.get("competition")):continue
        reversed_sides=team_spelling_key(r.get("a"))!=team_spelling_key(a.get("name"))
        ordered=(b,a) if reversed_sides else (a,b)
        exact_sides=(key(r.get("a"))==key(ordered[0].get("name")),key(r.get("b"))==key(ordered[1].get("name")))
        same_league=key(c["name"])==key(r["competition"])
        if all(exact_sides) and same_league:continue
        if not all(exact_sides):
            # One independently exact team anchor and the original competition
            # are mandatory; do not relax team and league identity together.
            if not any(exact_sides) or not same_league or r.get("gender") not in ("men","women","mixed") or r.get("discipline") not in ("teams","indoor"):continue
        if not isinstance(r.get("id"),str) or not r["id"].strip() or local_ids[r["id"]]!=1:continue
        if not all(isinstance(v,str) and re.fullmatch(p,v) for v,p in ((m.get("id"),r"mt_[A-Za-z0-9]+"),(a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(c.get("id"),r"cp_[A-Za-z0-9]+"))) or a["id"]==b["id"] or remote_ids[m["id"]]!=1:continue
        if r.get("status")!="completed" or r.get("sourceConflicts") or r.get("volleyballResultRecovery") or r.get("provider") not in ("ESPN","Scores24","AiScore","Betapilive"):continue
        if m.get("discipline")!="indoor" or m.get("gender") not in ("men","women","mixed") or c.get("gender") not in (None,m["gender"]) or c.get("discipline") not in (None,"indoor"):continue
        if not META["missing"](r.get("gender")) and r["gender"]!=m["gender"]:continue
        if not META["missing"](r.get("discipline")) and r["discipline"] not in ("teams","indoor"):continue
        if k[-1]>stamp(checked):continue
        result=final_result(m)
        if not result:continue
        score,parts,winner=result
        if reversed_sides:score=score[::-1];parts=parts[::-1];winner=3-winner
        prior=r.get("score");sets=r.get("periodScores")
        if not isinstance(prior,list) or len(prior)!=2 or list(map(set_count,prior))!=list(map(int,score)):continue
        if type(r.get("winner")) is not int or r["winner"]!=winner:continue
        if not isinstance(sets,list) or len(sets)!=2 or any(not isinstance(side,list) or len(side)!=len(parts[i]) or list(map(set_count,side))!=list(map(int,parts[i])) for i,side in enumerate(sets)):continue
        counts["matchedFixtures"]+=1
        # Fixture-specific evidence only; retain local league label. Do not use
        # this association for standings, prices, or other scheduled fixtures.
        local_a,local_b=(r["b"],r["a"]) if reversed_sides else (r["a"],r["b"])
        candidate={**m,"competition":{**c,"name":r["competition"]},"team_a":{**a,"name":local_a},"team_b":{**b,"name":local_b}}
        counts["recoveredFields"]+=META["recover"]([r],[candidate],checked,True)
    return dict(counts)

def fixture_inventory(rows,matches,selected_day,now):
    """Count structurally valid potential additions, not confirmed new fixtures."""
    counts=Counter()
    def names(a,b):
        a,b=key(a),key(b)
        return tuple(sorted((a,b))) if a and b and a!=b else None
    local=[]
    for r in rows:
        if not isinstance(r,dict):continue
        p=names(r.get("a"),r.get("b"));t=stamp(r.get("start"))
        if p and t:local.append((p,t,key(r.get("competition"))))
    ids=Counter(m.get("id") for m in matches if isinstance(m,dict) and isinstance(m.get("id"),str))
    valid=[]
    for m in matches:
        if not isinstance(m,dict) or m.get("discipline")!="indoor" or m.get("gender") not in ("men","women","mixed"):
            counts["invalidOrUnsupported"]+=1;continue
        a,b,c=(m.get(k) for k in ("team_a","team_b","competition"))
        if not all(isinstance(x,dict) for x in (a,b,c)):
            counts["invalidOrUnsupported"]+=1;continue
        t=stamp(m.get("start_utc"));p=names(a.get("name"),b.get("name"));league=key(c.get("name"))
        if not t or not p or not league or not all(isinstance(x,str) and re.fullmatch(pattern,x) for x,pattern in ((m.get("id"),r"mt_[A-Za-z0-9]+"),(a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(c.get("id"),r"cp_[A-Za-z0-9]+"))) or a["id"]==b["id"]:
            counts["invalidOrUnsupported"]+=1;continue
        if ids[m["id"]]!=1:
            counts["duplicateProviderId"]+=1;continue
        valid.append((m,p,t,league))
    identities=Counter((p,t,league,m["gender"]) for m,p,t,league in valid)
    for m,p,t,league in valid:
        if identities[(p,t,league,m["gender"])]!=1:
            counts["duplicateProviderIdentity"]+=1;continue
        if t.date().isoformat()!=selected_day:counts["outsideRequestedUtcDay"]+=1
        # Compare against every loaded Bangkok snapshot, including possible
        # postponed/rescheduled fixtures and conflicting gender observations.
        if any(lp==p and lt==t and ll==league for lp,lt,ll in local):
            counts["existingExactNamesTimeLeague"]+=1;continue
        if any(lp==p and abs((lt-t).total_seconds())<=86400 for lp,lt,ll in local):
            counts["possibleRescheduleOrLeagueAlias"]+=1;continue
        if any(ll==league and abs((lt-t).total_seconds())<=3600 and set(lp)&set(p) for lp,lt,ll in local):
            counts["possibleTeamAlias"]+=1;continue
        counts["unmatchedReviewCandidates"]+=1
        if t>=now:counts["unmatchedFutureReviewCandidates"]+=1
    return dict(sorted(counts.items()))

def unmatched_fixture_reviews(rows,matches,selected_day,checked):
    """Keep minimal provider fixture identities for private review, not import.
    Use conservative name/league/time collision checks; a candidate can still
    be a duplicate under an unknown alias. Never store results or odds here.
    """
    checked_time=stamp(checked)
    if not checked_time:return []
    def clean(v):
        return isinstance(v,str) and 0<len(v.strip())<=200 and not re.search(r"[\x00-\x1f<>]",v)
    def names(a,b):
        a,b=team_spelling_key(a),team_spelling_key(b)
        return tuple(sorted((a,b))) if a and b and a!=b else None
    local=[]
    for r in rows:
        if not isinstance(r,dict):continue
        p,t=names(r.get("a"),r.get("b")),stamp(r.get("start"))
        if p and t:local.append((p,t,key(r.get("competition"))))
    ids=Counter(m.get("id") for m in matches if isinstance(m,dict) and isinstance(m.get("id"),str))
    candidates=[]
    for m in matches:
        if not isinstance(m,dict) or m.get("discipline")!="indoor" or m.get("gender") not in ("men","women","mixed"):continue
        a,b,c=(m.get(k) for k in ("team_a","team_b","competition"))
        if not all(isinstance(v,dict) for v in (a,b,c)):continue
        if not all(clean(v.get("name")) for v in (a,b,c)):continue
        if not all(isinstance(v,str) and re.fullmatch(p,v) for v,p in ((m.get("id"),r"mt_[A-Za-z0-9]+"),(a.get("id"),r"tm_[A-Za-z0-9]+"),(b.get("id"),r"tm_[A-Za-z0-9]+"),(c.get("id"),r"cp_[A-Za-z0-9]+"))) or a["id"]==b["id"] or ids[m["id"]]!=1:continue
        if c.get("gender") not in (None,m["gender"]) or c.get("discipline") not in (None,"indoor"):continue
        t,p,league=stamp(m.get("start_utc")),names(a["name"],b["name"]),key(c["name"])
        if not t or not p or not league:continue
        candidates.append((m,p,t,league))
    identities=Counter((p,t,league) for m,p,t,league in candidates)
    out=[]
    for m,p,t,league in candidates:
        if identities[(p,t,league)]!=1:continue
        if any(lp==p and abs((lt-t).total_seconds())<=86400 for lp,lt,ll in local):continue
        if any(ll==league and abs((lt-t).total_seconds())<=3600 and set(lp)&set(p) for lp,lt,ll in local):continue
        if m.get("status") not in ("scheduled","live","finished","awarded","cancelled"):continue
        a,b,c=(m[k] for k in ("team_a","team_b","competition"))
        out.append({"providerMatchId":m["id"],"providerTeamIds":[a["id"],b["id"]],"providerTeams":[a["name"],b["name"]],"providerCompetitionId":c["id"],"providerCompetition":c["name"],"gender":m["gender"],"discipline":"indoor","startUtc":t.isoformat(),"providerStatus":m["status"],"queryDate":selected_day,"checkedAt":checked,"status":"unmatched_review_required","source":BASE+"/matches/"+m["id"]})
    return sorted(out,key=lambda r:(r["startUtc"],r["providerMatchId"]))

def retain_unmatched_fixture_reviews(old,new,observed,now):
    """Retain individual observations across pages for 48 hours, maximum 300.
    A later observation of the same ID supersedes the earlier one, including
    when it no longer qualifies. Never infer complete pagination from this list.
    """
    observed_ids={m.get("id") for m in observed if isinstance(m,dict) and isinstance(m.get("id"),str)}
    entries={}
    for r in (old if isinstance(old,list) else []):
        if not isinstance(r,dict) or r.get("status")!="unmatched_review_required":continue
        mid=r.get("providerMatchId");t=stamp(r.get("checkedAt"))
        if not isinstance(mid,str) or not re.fullmatch(r"mt_[A-Za-z0-9]+",mid) or mid in observed_ids or not t or not now-dt.timedelta(hours=48)<=t<=now:continue
        if mid not in entries or t>stamp(entries[mid]["checkedAt"]):entries[mid]=r
    for r in new:
        if isinstance(r,dict) and isinstance(r.get("providerMatchId"),str) and stamp(r.get("checkedAt")) and now-dt.timedelta(hours=48)<=stamp(r["checkedAt"])<=now:
            entries[r["providerMatchId"]]=r
    return sorted(entries.values(),key=lambda r:(stamp(r["checkedAt"]),r["providerMatchId"]),reverse=True)[:300]

def cev_review_diagnostics(rows,matches,manifest,checked):
    """Revalidate the private CEV review against current observations only.
    This is not a binding or import path; an unresolved alias or a missing
    provider page never authorizes creating/deleting a fixture.
    """
    out=Counter(reviewed=0,notObserved=0,providerChangedOrAmbiguous=0,
                localChangedOrMissing=0,localDuplicateReview=0,
                currentUniqueReview=0,invalidReview=0,expiredReview=0)
    now=stamp(checked)
    if not now or not isinstance(manifest,dict) or manifest.get("schemaVersion")!=1:return dict(out)
    records=manifest.get("records")
    if not isinstance(records,list) or len(records)>100:return dict(out)
    remote_ids=Counter(c.get("providerMatchId") for c in records if isinstance(c,dict) and isinstance(c.get("providerMatchId"),str))
    official_ids=Counter(c.get("officialMatchId") for c in records if isinstance(c,dict) and isinstance(c.get("officialMatchId"),str))
    local_ids=Counter(v.get("id") for v in rows if isinstance(v,dict) and isinstance(v.get("id"),str))
    def valid_id(value,pattern):
        return isinstance(value,str) and re.fullmatch(pattern,value) is not None
    def pair(value):
        return isinstance(value,list) and len(value)==2 and all(isinstance(v,str) and key(v) for v in value) and key(value[0])!=key(value[1])
    for c in records:
        out["reviewed"]+=1
        if not isinstance(c,dict):out["invalidReview"]+=1;continue
        mid,oid=c.get("providerMatchId"),c.get("officialMatchId")
        p,ids=c.get("providerTeams"),c.get("providerTeamIds")
        t=stamp(c.get("startUtc"));observed=stamp(c.get("providerCheckedAt"))
        candidates=c.get("localCandidates")
        if (not valid_id(mid,r"mt_[A-Za-z0-9]+") or not valid_id(oid,r"[0-9]+")
                or remote_ids[mid]!=1 or official_ids[oid]!=1 or not pair(p)
                or not isinstance(ids,list) or len(ids)!=2 or not all(valid_id(i,r"tm_[A-Za-z0-9]+") for i in ids) or ids[0]==ids[1]
                or not valid_id(c.get("providerCompetitionId"),r"cp_[A-Za-z0-9]+") or not key(c.get("providerCompetition"))
                or c.get("officialSource")!="https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID="+oid
                or c.get("gender")!="women" or c.get("discipline")!="indoor"
                or c.get("status") not in ("existing_fixture_mapping_review","multiple_local_rows_duplicate_review_required")
                or not t or not observed or stamp(c.get("startBangkok"))!=t or stamp(c.get("venueLocalStart"))!=t
                or not isinstance(candidates,list) or not 1<=len(candidates)<=10):
            out["invalidReview"]+=1;continue
        try:verified=dt.date.fromisoformat(c.get("verifiedDate"))
        except (ValueError,TypeError):out["invalidReview"]+=1;continue
        if not now-dt.timedelta(hours=48)<=observed<=now or not now.date()-dt.timedelta(days=2)<=verified<=now.date():
            out["expiredReview"]+=1;continue
        remote=[m for m in matches if isinstance(m,dict) and m.get("id")==mid]
        if not remote:out["notObserved"]+=1;continue
        if len(remote)!=1:out["providerChangedOrAmbiguous"]+=1;continue
        m=remote[0];a,b,comp=(m.get(k) for k in ("team_a","team_b","competition"))
        if (not all(isinstance(v,dict) for v in (a,b,comp)) or stamp(m.get("start_utc"))!=t
                or m.get("gender")!="women" or m.get("discipline")!="indoor" or m.get("status") not in ("scheduled","live","finished")
                or [a.get("name"),b.get("name")]!=p or [a.get("id"),b.get("id")]!=ids
                or comp.get("id")!=c["providerCompetitionId"] or comp.get("name")!=c["providerCompetition"]
                or comp.get("gender") not in (None,"women") or comp.get("discipline") not in (None,"indoor")):
            out["providerChangedOrAmbiguous"]+=1;continue
        known=set();name_pairs=[set(map(key,p))]
        if pair(c.get("officialTeams")):name_pairs.append(set(map(key,c["officialTeams"])))
        good=True
        for v in candidates:
            if not isinstance(v,dict) or not isinstance(v.get("id"),str) or not pair(v.get("teams")) or v["id"] in known or stamp(v.get("startUtc"))!=t or v.get("gender")!="women":
                good=False;break
            lid=v["id"];known.add(lid);name_pairs.append(set(map(key,v["teams"])))
            local=[r for r in rows if isinstance(r,dict) and r.get("id")==lid]
            if local_ids[lid]!=1 or len(local)!=1:good=False;break
            rr=local[0]
            if ([rr.get("a"),rr.get("b")]!=v["teams"] or rr.get("competition")!=v.get("competition")
                    or rr.get("provider")!=v.get("provider") or stamp(rr.get("start"))!=t
                    or rr.get("gender")!="women" or rr.get("discipline") not in ("teams","indoor")
                    or rr.get("sourceConflicts") or rr.get("status") not in ("scheduled","live","completed","unconfirmed")):
                good=False;break
        if not good:out["localChangedOrMissing"]+=1;continue
        rival=any(isinstance(r,dict) and isinstance(r.get("id"),str) and r["id"] not in known and stamp(r.get("start"))==t and {key(r.get("a")),key(r.get("b"))} in name_pairs for r in rows)
        # A known duplicate remains unresolved even if its rows agree exactly.
        if rival or len(known)!=1 or c["status"]=="multiple_local_rows_duplicate_review_required":
            out["localDuplicateReview"]+=1;continue
        out["currentUniqueReview"]+=1
    return dict(out)

def collection_diagnostics(rows,matches,selected_day,now):
    # Count only fixtures in the requested UTC day, not the entire local board.
    relevant=[r for r in rows if stamp(r.get("start")) and stamp(r["start"]).date().isoformat()==selected_day]
    links=bind(rows,matches,("scheduled","live","completed","unconfirmed","postponed","cancelled"))
    needed={r["id"] for r in relevant if not r.get("sourceConflicts") and (needs_result(r,now) or META["needs_metadata"](r))}
    standing={r["id"] for r in standing_gaps(relevant)}
    return {"localFixtures":len(relevant),"providerFixtures":len(matches),
            "exactBoundFixtures":len({r["id"] for r in relevant}&links.keys()),
            "resultOrMetadataGapFixtures":len(needed),"exactBoundResultOrMetadataGaps":len(needed&links.keys()),
            "standingGapFixtures":len(standing),"exactBoundStandingGaps":len(standing&links.keys())}

def retry_deadline(value,now):
    try:
        if isinstance(value,str) and value.isdigit() and int(value)>0:
            return now+dt.timedelta(seconds=int(value))
        t=email.utils.parsedate_to_datetime(value)
        if t.tzinfo and t>now:return t.astimezone(dt.timezone.utc)
    except (ValueError,TypeError,OverflowError,AttributeError):pass
    return now+dt.timedelta(hours=1)

def next_page(meta,current):
    # Follow the documented numbered pagination, with a bounded guard.
    n=meta.get("next_page") if isinstance(meta,dict) else None
    return n if type(n) is int and n==current+1 and n<=100 else 1

def complete_match_pages(pages):
    """Prove complete coverage only from consecutive pages in the same response cycle."""
    if not isinstance(pages,list) or not pages or len(pages)>2:return False
    total_pages=len(pages);total=None;ids=set()
    for i,(meta,rows) in enumerate(pages,1):
        if not isinstance(meta,dict) or not isinstance(rows,list):return False
        if type(meta.get("page")) is not int or meta["page"]!=i:return False
        if type(meta.get("total_pages")) is not int or meta["total_pages"]!=total_pages:return False
        count=meta.get("total")
        if type(count) is not int or count<0 or (total is not None and total!=count):return False
        total=count
        if meta.get("next_cursor"):return False
        following=meta.get("next_page")
        if i<total_pages:
            if type(following) is not int or following!=i+1:return False
        elif following is not None:return False
        if total_pages>1 and not rows:return False
        for row in rows:
            if not isinstance(row,dict):return False
            mid=row.get("id")
            if not isinstance(mid,str) or not re.fullmatch(r"mt_[A-Za-z0-9]+",mid) or mid in ids:return False
            ids.add(mid)
    return len(ids)==total

def official_standing_page_targets(rows,matches,selected_day,checked,reviews,confirmations):
    """Check whether a current page can fill a confirmed standing gap.
    Use a copy: a page-selection decision must never mutate the snapshots.
    Reuse the same fixture-specific validation as the actual recovery.
    """
    if not confirmations or not stamp(checked):return {}
    local=deepcopy(rows)
    fresh=source_review_candidates(local,matches,selected_day,checked)
    retained=retain_alias_reviews(reviews,fresh,stamp(checked))
    approved=[]
    official_fixture_metadata(local,retained,confirmations,checked,approved=approved)
    official=official_fixture_links(local,matches,approved)
    combined=merge_fixture_links(bind(local,matches,RESULT_STATUSES),official)
    gaps={r["id"] for r in standing_gaps(local)}
    return {lid:link for lid,link in official.items()
            if lid in gaps and link[1] is not None and combined.get(lid)==link}

def unmatched_next_page(rows,matches,meta,page,remaining):
    # Spend the otherwise unused standings slot on the next documented page
    # only when the current page has no exact usable match binding.
    following=next_page(meta,page)
    if not valid_quota(remaining,50) or remaining<=5 or following<=page:return None
    if bind(rows,matches,RESULT_STATUSES):return None
    return following

def choose_competition(counts, attempts, now):
    """Prefer untried/oldest competitions so one unfillable table cannot starve others."""
    if not counts:return None
    attempts=attempts if isinstance(attempts,dict) else {}
    floor=dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    eligible={k:v for k,v in counts.items() if re.fullmatch(r"cp_[a-zA-Z0-9]+",k)}
    if not eligible:return None
    def priority(k):
        last=stamp(attempts.get(k))
        if last and last>now:last=None
        return (last or floor,-eligible[k],k)
    return min(eligible,key=priority)

def save_state(state):
    STATE.parent.mkdir(parents=True,exist_ok=True)
    tmp=STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    tmp.replace(STATE)

def rolling_requests(state,now):
    """Conservative 24-hour local request history, independent of response headers."""
    history=state.get("requestAttempts")
    if history is None:
        # Older state retained only the last execution, which could make two calls.
        prior=stamp(state.get("lastAttempt"))
        if state.get("lastAttempt") is not None and prior is None:return None
        history=[prior.isoformat()]*2 if prior else []
    if not isinstance(history,list) or len(history)>100:return None
    parsed=[stamp(v) for v in history]
    if any(t is None or t>now for t in parsed):return None
    return [t.isoformat() for t in parsed if t>now-dt.timedelta(hours=24)]

def reserve_request(state,now):
    history=rolling_requests(state,now)
    if history is None or len(history)>=45:return False
    # Reserve before network I/O, including failed/timeout requests.
    state["requestAttempts"]=history+[now.isoformat()]
    save_state(state)
    return True

def recovery_permission(report,approved):
    if report.get("status")!="free_key_verified":return "free_plan_not_verified"
    if not approved:return "publication_not_approved"
    if type(report.get("remaining")) is not int or report["remaining"]<=5:return "reserve_quota"
    return "allowed"

def connection_preflight(token,approved):
    # /usage is exempt from match data quota. Only its sanitized report
    # enters the Actions log/summary; do not publish account usage as data.
    check=runpy.run_path(str(ROOT/"scripts/volleyballapi-connection-check.py"))
    report=check["probe"](token)
    decision=recovery_permission(report,approved)
    summary=json.dumps({"connection":report,"dataRecovery":decision},ensure_ascii=True)
    print("VolleyballAPI private preflight: "+summary,flush=True)
    if path:=os.environ.get("GITHUB_STEP_SUMMARY"):
        try:
            with open(path,"a",encoding="utf-8") as f:
                f.write("\n### VolleyballAPI hourly preflight (usage only)\n\n```json\n"+summary+"\n```\n")
        except OSError:print("VolleyballAPI summary unavailable",flush=True)
    return decision=="allowed"

def main():
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("GITHUB_REPOSITORY")!="pirat038038-BOAT/rallybook":return
    # This collector persists individual source identity review records. The
    # old publication flag alone does not authorize exposing private reviews
    # or quota information after a repository visibility change.
    check=runpy.run_path(str(ROOT/"scripts/volleyballapi-connection-check.py"))
    if not check["private_main_context"](os.environ):
        report_skip("private_review_repository_required")
        return
    token=os.environ.get("VOLLEYBALLAPI_FREE_KEY")
    approved=os.environ.get("VOLLEYBALLAPI_PUBLICATION_APPROVED","").lower() in ("yes","true")
    now=dt.datetime.now(dt.timezone.utc);day=now.astimezone(TH).date().isoformat()
    try:state=json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    except (OSError,ValueError,TypeError):report_skip("invalid_recovery_state");return
    if not isinstance(state,dict):report_skip("invalid_recovery_state");return
    retry=stamp(state.get("retryAfter"));attempt=stamp(state.get("lastAttempt"))
    if (retry and now<retry) or (attempt and 0<=(now-attempt).total_seconds()<3300):
        print("VolleyballAPI recovery deferred by provider backoff or hourly budget",flush=True)
        return
    docs={}
    loader=runpy.run_path(str(ROOT/"scripts/sync-volleyball-daily-odds.py"))["load_snapshot"]
    for date in snapshot_days(now):
        path=ROOT/"dist/sports-daily/volleyball"/(date+".json.gz")
        snapshot,status=loader(path,"daily",date)
        if snapshot is not None:docs[date]=(path,snapshot)
        elif status!="missing":report_skip("snapshot_"+status)
    if not docs:report_skip("missing_recovery_snapshots");return
    all_rows=[r for _,snapshot in docs.values() for r in snapshot["matches"]]
    date_gaps=collection_gaps(all_rows,now)
    if not any(date_gaps.values()):report_skip("no_recoverable_gaps");return
    history=rolling_requests(state,now)
    if history is None:report_skip("invalid_local_request_history");return
    if len(history)>=45:report_skip("local_rolling_quota_reserve");return
    if not connection_preflight(token,approved):return
    state["requestAttempts"]=history
    date_attempts=collection_attempts(state,now)
    selected_day=collection_day(now,date_gaps,date_attempts)
    date_attempts[selected_day]=now.isoformat()
    print(json.dumps({"volleyballCollectionGapMatchesByUTCDate":date_gaps,"queryDate":selected_day}),flush=True)
    pages=state.get("pages")
    pages=pages if isinstance(pages,dict) else {}
    page=pages.get(selected_day,1)
    if type(page) is not int or not 1<=page<=100:page=1
    state.update(lastAttempt=now.isoformat(),dateAttempts=date_attempts,status="attempting",queryDate=selected_day,page=page,queriedPages=[],recoveredResults=0,recoveredSides=0,recoveredMetadata=0)
    for key in ("collectionDiagnostics","identityGapAnalysis","fixtureInventory","corroboratedMetadata","officialFixtureMetadata","officialFixtureLiveLinks","cevReviewDiagnostics","completeMatchPageEvidence","secondPageStatus","remaining"):
        state.pop(key,None)
    if not reserve_request(state,now):report_skip("local_rolling_quota_reserve");return
    try:
        # Venue-local date can differ from Bangkok; strict timestamp binding prevents a false join.
        matches,remaining,limit,meta=fetch("/matches",token,{"date":selected_day,"discipline":"indoor","per_page":50,"page":page})
        if not isinstance(matches,list) or not valid_quota(remaining,limit):
            state["status"]="invalid_response_or_quota";save_state(state);return
        # Retain the next page across runs, rather than repeating only the first 50 fixtures.
        state.update(pages={selected_day:next_page(meta,page),**{k:v for k,v in pages.items() if k!=selected_day and k in (now.date().isoformat(),(now.date()-dt.timedelta(days=1)).isoformat())}},status="matches_checked",remaining=remaining)
        save_state(state)
        state.pop("secondPageStatus",None)
        evidence_pages=[(meta,matches)]
        state["queriedPages"]=[page]
        save_state(state)
        try:
            manifest=json.loads((ROOT/"data/volleyball-official-fixture-confirmations.json").read_text(encoding="utf-8"))
            confirmations=manifest.get("records",[]) if isinstance(manifest,dict) and manifest.get("schemaVersion")==1 else []
        except (OSError,ValueError,TypeError):confirmations=[]
        second=unmatched_next_page(all_rows,matches,meta,page,remaining)
        if second is not None:
            preliminary_checked=dt.datetime.now(dt.timezone.utc).isoformat()
            targets=official_standing_page_targets(all_rows,matches,selected_day,preliminary_checked,state.get("sourceIdentityReviews"),confirmations)
            if targets:
                second=None
                state["secondPageStatus"]="reserved_for_confirmed_standings"
                save_state(state)
        used_second=False
        if second is not None and reserve_request(state,dt.datetime.now(dt.timezone.utc)):
            used_second=True
            state["queriedPages"].append(second)
            save_state(state)
            time.sleep(7)
            try:
                more,remaining2,limit2,meta2=fetch("/matches",token,{"date":selected_day,"discipline":"indoor","per_page":50,"page":second})
                if isinstance(more,list) and valid_quota(remaining2,limit2):
                    evidence_pages.append((meta2,more))
                    matches=matches+more
                    remaining=remaining2
                    state["remaining"]=remaining
                    state["pages"][selected_day]=next_page(meta2,second)
                    state["secondPageStatus"]="ok"
                else:
                    state["secondPageStatus"]="invalid_response_or_quota"
                save_state(state)
            except HTTPError:
                raise
            except (ValueError,KeyError,TypeError,TimeoutError,OSError):
                state["secondPageStatus"]="failed"
                save_state(state)
        checked=dt.datetime.now(dt.timezone.utc).isoformat()
        recovered=metadata=0
        complete_page=complete_match_pages(evidence_pages) and (not used_second or len(evidence_pages)==2)
        state["completeMatchPageEvidence"]=complete_page
        all_rows=[row for _,snapshot in docs.values() for row in snapshot["matches"]]
        diagnostics=collection_diagnostics(all_rows,matches,selected_day,now)
        state["collectionDiagnostics"]=diagnostics
        try:
            cev=json.loads((ROOT/"data/volleyball-cev-fixture-review-20261202.json").read_text(encoding="utf-8"))
        except (OSError,ValueError,TypeError):cev={}
        state["cevReviewDiagnostics"]=cev_review_diagnostics(all_rows,matches,cev,checked)
        print(json.dumps({"volleyballCevReviewDiagnostics":state["cevReviewDiagnostics"],"diagnosticOnly":True}),flush=True)
        obstacles=identity_gap_analysis(all_rows,matches,selected_day)
        state["identityGapAnalysis"]=obstacles
        inventory=fixture_inventory(all_rows,matches,selected_day,now)
        state["fixtureInventory"]=inventory
        unmatched=unmatched_fixture_reviews(all_rows,matches,selected_day,checked)
        state["unmatchedFixtureReviews"]=retain_unmatched_fixture_reviews(state.get("unmatchedFixtureReviews"),unmatched,matches,dt.datetime.now(dt.timezone.utc))
        print(json.dumps({"volleyballUnmatchedFixtureReviews":len(unmatched),"retainedReviewCount":len(state["unmatchedFixtureReviews"]),"queryDate":selected_day,"diagnosticOnly":True}),flush=True)
        alias_reviews=league_alias_candidates(all_rows,matches,selected_day,checked)
        state["leagueAliasReviews"]=retain_alias_reviews(state.get("leagueAliasReviews"),alias_reviews,dt.datetime.now(dt.timezone.utc))
        review=source_review_candidates(all_rows,matches,selected_day,checked)
        state["sourceIdentityReviews"]=retain_alias_reviews(state.get("sourceIdentityReviews"),review,dt.datetime.now(dt.timezone.utc))
        print(json.dumps({"volleyballSourceIdentityReviewCount":len(review),"reasonCounts":dict(Counter(reason for entry in review for reason in entry["reasons"])),"queryDate":selected_day,"diagnosticOnly":True}),flush=True)
        print(json.dumps({"volleyballLeagueAliasReviewCount":len(alias_reviews),"queryDate":selected_day,"diagnosticOnly":True}),flush=True)
        print(json.dumps({"volleyballFixtureInventory":inventory,"queryDate":selected_day,"diagnosticOnly":True}),flush=True)
        print(json.dumps({"volleyballIdentityGapAnalysis":obstacles,"queryDate":selected_day,"diagnosticOnly":True}),flush=True)
        print(json.dumps({"volleyballCollectionDiagnostics":diagnostics,"queryDate":selected_day}),flush=True)
        approved=[]
        official=official_fixture_metadata(all_rows,state.get("sourceIdentityReviews"),confirmations,checked,approved=approved)
        state["officialFixtureMetadata"]=official
        print(json.dumps({"volleyballOfficialFixtureMetadata":official,"queryDate":selected_day}),flush=True)
        metadata=official["recoveredFields"]+META["recover"](all_rows,matches,checked,complete_page)
        corroborated=corroborated_metadata(all_rows,matches,selected_day,checked,complete_page)
        metadata+=corroborated["recoveredFields"]
        state["corroboratedMetadata"]=corroborated
        print(json.dumps({"volleyballCorroboratedMetadata":corroborated,"queryDate":selected_day}),flush=True)
        official_links=official_fixture_links(all_rows,matches,approved)
        result_links=merge_fixture_links(bind(all_rows,matches,RESULT_STATUSES),official_links)
        state["officialFixtureLiveLinks"]=sum(result_links.get(k)==v for k,v in official_links.items())
        print(json.dumps({"volleyballOfficialFixtureLiveLinks":state["officialFixtureLiveLinks"],"queryDate":selected_day}),flush=True)
        for path,snapshot in docs.values():
            n=fill_results(snapshot,matches,checked,result_links)
            if n or metadata:save(path,snapshot)
            recovered+=n
        print(json.dumps({"volleyballResultRecovery":recovered,"volleyballMetadataRecovery":metadata,"queryDate":selected_day}),flush=True)
        state.update(recoveredResults=recovered,recoveredMetadata=metadata);save_state(state)
        if used_second:report_skip("second_match_page_used_standing_slot");return
        if remaining<=5:report_skip("provider_quota_reserve");return
        gap_ids={r["id"] for r in standing_gaps(all_rows)}
        links={k:v for k,v in result_links.items() if k in gap_ids and v[1] is not None}
        counts=Counter(v[0] for v in links.values())
        if not counts:report_skip("no_exact_standing_target");return
        attempts=state.get("standingAttempts")
        attempts=attempts if isinstance(attempts,dict) else {}
        cid=choose_competition(counts,attempts,now)
        if not cid:report_skip("no_valid_competition_target");return
        # Record attempts before the call; incomplete standings must not starve other leagues.
        attempts={k:v for k,v in attempts.items() if stamp(v) and now-dt.timedelta(days=7)<=stamp(v)<=now}
        attempts[cid]=now.isoformat()
        if not reserve_request(state,dt.datetime.now(dt.timezone.utc)):report_skip("local_rolling_quota_reserve");return
        state["standingAttempts"]=attempts;save_state(state)
        time.sleep(7)
        data,remaining,limit,_=fetch("/competitions/"+cid+"/standings",token)
        if not valid_quota(remaining,limit):
            state["status"]="invalid_standings_quota";save_state(state);return
        competition=data.get("competition") if isinstance(data,dict) else None
        if not isinstance(competition,dict) or competition.get("id")!=cid:
            state.update(status="invalid_standings_identity",remaining=remaining);save_state(state)
            report_skip("invalid_standings_identity");return
        checked=dt.datetime.now(dt.timezone.utc).isoformat()
        n=0
        for path,snapshot in docs.values():
            filled=fill(snapshot,links,data,checked)
            if filled:
                snapshot["volleyballApiStandingRecovery"]={"checkedAt":checked,"filledSides":filled}
                save(path,snapshot)
                n+=filled
        state.update(status="standings_checked",recoveredSides=n,remaining=remaining);save_state(state)
        print(json.dumps({"volleyballApiStandingRecovery":n,"matchedFixtures":len(links)}),flush=True)
    except HTTPError as e:
        state["status"]="http_"+str(e.code)
        error_now=dt.datetime.now(dt.timezone.utc)
        if e.code==429:state["retryAfter"]=retry_deadline(e.headers.get("Retry-After") if e.headers else None,error_now).isoformat()
        elif e.code in (401,403):state["retryAfter"]=(error_now+dt.timedelta(hours=6 if e.code==401 else 24)).isoformat()
        save_state(state)
        print("VolleyballAPI recovery stopped: HTTP "+str(e.code),flush=True)
    except (ValueError,KeyError,TypeError,TimeoutError,OSError):
        state["status"]="failed";save_state(state)
        print("VolleyballAPI recovery stopped safely",flush=True)

if __name__=="__main__":main()
