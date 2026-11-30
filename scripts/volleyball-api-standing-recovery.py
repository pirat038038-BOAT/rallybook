"""Optional VolleyballAPI.com standing recovery, using exact match identity only.

Free plan: at most two calls per hourly execution, stop on absent quota
headers or when fewer than five calls remain. No odds endpoint is assumed.
"""
import datetime as dt
import gzip,json,os,pathlib,re,tempfile,time,unicodedata,runpy
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE="https://api.volleyballapi.com/v1"
TH=ZoneInfo("Asia/Bangkok")
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (ValueError,TypeError,AttributeError): return None

def key(v):
    return unicodedata.normalize("NFC",str(v or "")).casefold().strip()

def bind(rows,external):
    """Match exact ordered or reversed team names, start, competition, gender.
    Do not assume aliases or combine records from distinct leagues."""
    found={}
    for m in external:
        if not isinstance(m,dict) or m.get("discipline")!="indoor":continue
        a,b=m.get("team_a") or {},m.get("team_b") or {}
        comp=m.get("competition") or {}
        t=stamp(m.get("start_utc"))
        if not t or not all(isinstance(x,str) and x for x in (a.get("id"),b.get("id"),comp.get("id"),m.get("id"))):continue
        if a["id"]==b["id"] or not key(a.get("name")) or key(a.get("name"))==key(b.get("name")):continue
        candidates=[]
        for r in rows:
            if r.get("status") not in ("scheduled","live") or r.get("sourceConflicts"):continue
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
            found.setdefault(mid,[]).append((comp["id"],comp.get("season"),m["gender"],ids))
    return {mid:links[0] for mid,links in found.items() if len(links)==1}

def record(raw,comp,scope,checked,url):
    if not isinstance(raw,dict):return None
    vals=[raw.get(k) for k in ("rank","played","won","lost","points")]
    if any(type(v) is not int or v<0 for v in vals) or vals[0]<1:return None
    rank,played,wins,losses,points=vals
    team=raw.get("team") or {}
    if played!=wins+losses or not team.get("id") or not team.get("name"):return None
    return dict(teamId=team["id"],name=team["name"],rank=rank,points=points,wins=wins,losses=losses,
                scope=scope,season=str(comp["season"]),league=comp["name"],gender=comp["gender"],
                source=url,provider="VolleyballAPI",checkedAt=checked,basis="provider_computed_table",
                views={"overall":{"played":played,"wins":wins,"draws":0,"losses":losses}})

def complete(s):
    if not isinstance(s,dict):return False
    overall=(s.get('views') or {}).get('overall') or {}
    return all((overall.get(k) if overall.get(k) is not None else s.get(k)) is not None for k in ('wins','losses')) and s.get('rank') is not None and s.get('points') is not None

def fill(doc,links,payload,checked):
    comp=payload.get("competition") or {}
    if comp.get("discipline")!="indoor" or comp.get("season") is None:return 0
    url=BASE+"/competitions/"+str(comp.get("id"))+"/standings"
    changed=0
    for r in doc["matches"]:
        link=links.get(r["id"])
        if not link or link[:3]!=(comp.get("id"),comp.get("season"),comp.get("gender")):continue
        pairs=[]
        for table in payload.get("tables") or []:
            rows=table.get("rows") or []
            scope=" / ".join(str(table[k]) for k in ("stage","pool") if table.get(k)) or "league"
            pair=[]
            for tid in link[3]:
                matches=[x for x in rows if (x.get("team") or {}).get("id")==tid]
                pair.append(record(matches[0],comp,scope,checked,url) if len(matches)==1 else None)
            if all(pair):pairs.append(pair)
        if len(pairs)!=1:continue
        old=list(r.get("standings") or [None,None])
        if len(old)!=2:continue
        # Keep coherent source/scope: only replace empty sides, never splice metrics.
        for i,new in enumerate(pairs[0]):
            if not old[i] or (not complete(old[i]) and old[i].get('provider')=='VolleyballAPI' and old[i].get('teamId')==new['teamId'] and old[i].get('season')==new['season'] and old[i].get('scope')==new['scope']):
                old[i]=new
                changed+=1
        r["standings"]=old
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
        data=json.loads(raw)["data"]
        remaining=res.headers.get("X-Quota-Remaining")
        limit=res.headers.get("X-Quota-Limit")
    return data,int(remaining) if remaining and remaining.isdigit() else None,int(limit) if limit and limit.isdigit() else None

def main():
    token=os.environ.get("VOLLEYBALLAPI_FREE_KEY")
    if not token or os.environ.get("VOLLEYBALLAPI_PUBLICATION_APPROVED")!="yes":return
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("GITHUB_REF")!="refs/heads/main":return
    now=dt.datetime.now(dt.timezone.utc);day=now.astimezone(TH).date().isoformat()
    p=ROOT/"dist/sports-daily/volleyball"/(day+".json.gz")
    if not p.exists():return
    doc=read(p)
    if doc.get("sport")!="volleyball" or doc.get("date")!=day:return
    gaps=[r for r in doc["matches"] if r.get("status") in ("scheduled","live") and not all(complete(s) for s in (r.get("standings") or [None,None]))]
    if not gaps:return
    try:
        # Venue-local date can differ from Bangkok; strict timestamp binding prevents a false join.
        matches,remaining,limit=fetch("/matches",token,{"date":day,"discipline":"indoor","per_page":50})
        if not isinstance(matches,list) or limit!=50 or remaining is None or remaining<=5:return
        # Bind against every daily row to reject ambiguous matches, even if another row has no gap.
        all_links=bind(doc['matches'],matches)
        gap_ids={r['id'] for r in gaps}
        links={k:v for k,v in all_links.items() if k in gap_ids}
        counts={}
        for v in links.values():counts[v[0]]=counts.get(v[0],0)+1
        if not counts:return
        cid=min(counts,key=lambda k:(-counts[k],k))
        if not re.fullmatch(r"cp_[a-zA-Z0-9]+",cid):return
        time.sleep(7)
        data,_,_=fetch("/competitions/"+cid+"/standings",token)
        if not isinstance(data,dict) or (data.get("competition") or {}).get("id")!=cid:return
        checked=dt.datetime.now(dt.timezone.utc).isoformat()
        n=fill(doc,links,data,checked)
        if n:
            doc["volleyballApiStandingRecovery"]={"checkedAt":checked,"filledSides":n}
            save(p,doc)
        print(json.dumps({"volleyballApiStandingRecovery":n,"matchedFixtures":len(links)}),flush=True)
    except HTTPError as e:
        print("VolleyballAPI recovery stopped: HTTP "+str(e.code),flush=True)
    except (ValueError,KeyError,TypeError,TimeoutError,OSError):
        print("VolleyballAPI recovery stopped safely",flush=True)

if __name__=="__main__":main()
