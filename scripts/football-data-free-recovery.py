"""Bounded Football-Data.org free-tier standings fallback.
Only selected league tables; never import odds, images, or historic results.
Publication requires confirmation that FOOTBALLDATA is the registered token
for this application/domain and the subscription is active.
"""
import collections,datetime as dt,gzip,json,os,pathlib,unicodedata,urllib.request,urllib.error
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'dist/football-data-standings.json'
STATE=ROOT/'data/football-data-recovery-health.json'
TZ=ZoneInfo('Asia/Bangkok')
BASE='https://api.football-data.org/v4/competitions/'
FEEDS={'soccer/eng.1':'PL','soccer/eng.2':'ELC','soccer/esp.1':'PD','soccer/ger.1':'BL1','soccer/ita.1':'SA','soccer/fra.1':'FL1','soccer/ned.1':'DED','soccer/por.1':'PPL','soccer/bra.1':'BSA'}
CREDIT='Football data provided by the Football-Data.org API'
def read(path,default):
    if not path.exists():return default
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw)
def save(path,doc):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(path)
def integer(v,minimum=0,maximum=10000):
    return type(v) is int and minimum<=v<=maximum
def identity(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(v or '')).casefold() if c.isalnum() and not unicodedata.combining(c))
def target(row):
    if row.get('status') not in ('scheduled','live') or row.get('gender')=='women' or row.get('gender')=='mixed' or row.get('sourceConflicts') or row.get('supplemental'):return None
    keys=set()
    for c in row.get('sourceContexts',[]):
        feed=c.get('feed');year=c.get('seasonYear');ids=c.get('teamIds')
        if c.get('provider')=='ESPN' and feed in FEEDS and integer(year,1900,2100) and c.get('tableEligible') is not False and c.get('tableKey')==f'ESPN|{feed}|{year}' and isinstance(ids,list) and len(ids)==2 and all(isinstance(v,str) and v.strip() and v not in ('0','-1','-2') for v in ids) and ids[0]!=ids[1]:keys.add((feed,year))
    return next(iter(keys)) if len(keys)==1 else None
def missing(row):
    result=0
    for side in range(2):
        sides=row.get('standings') or []
        r=(sides[side] if side<len(sides) else None) or {}
        overall=(r.get('views') or {}).get('overall') or {}
        rank=r.get('rank')
        result+=not (type(rank) in (int,float) and 0<rank<10000 and int(rank)==rank)
        for v in (r.get('points'),*(overall.get(k,r.get(k)) for k in ('wins','draws','losses'))):
            result+=not (type(v) in (int,float) and 0<=v<10000 and int(v)==v)
    return result
def normalize(doc,feed,year,stamp):
    if not isinstance(doc,dict) or feed not in FEEDS:return None
    c=doc.get('competition') or {};s=doc.get('season') or {}
    if c.get('code')!=FEEDS[feed] or c.get('type')!='LEAGUE':return None
    try:
        start=dt.date.fromisoformat(s['startDate']);end=dt.date.fromisoformat(s['endDate'])
    except (KeyError,TypeError,ValueError):return None
    if start.year!=year or not 0<(end-start).days<=550:return None
    tables=[x for x in doc.get('standings',[]) if isinstance(x,dict) and x.get('type')=='TOTAL' and x.get('stage')=='REGULAR_SEASON' and x.get('group') in (None,'')]
    if len(tables)!=1:return None
    entries=tables[0].get('table')
    if not isinstance(entries,list) or not 8<=len(entries)<=30:return None
    rows=[];ids=set();ranks=set()
    for entry in entries:
        if not isinstance(entry,dict):return None
        team=entry.get('team') or {};tid=team.get('id');rank=entry.get('position')
        if not integer(tid,1,1000000000) or tid in ids or not integer(rank,1,len(entries)) or rank in ranks:return None
        names=[v for v in (team.get('name'),team.get('shortName')) if isinstance(v,str) and identity(v)]
        vals={k:entry.get(src) for k,src in [('played','playedGames'),('wins','won'),('draws','draw'),('losses','lost'),('points','points')]}
        if not names or not all(integer(v) for v in vals.values()) or vals['played']!=sum(vals[k] for k in ('wins','draws','losses')):return None
        ids.add(tid);ranks.add(rank);rows.append({'teamId':tid,'aliases':names,'rank':rank,**vals})
    return {'feed':feed,'seasonYear':year,'start':start.isoformat(),'end':end.isoformat(),'source':BASE+FEEDS[feed]+'/standings?season='+str(year),'checkedAt':stamp,'rows':rows}
def age(v,now):
    try:
        t=dt.datetime.fromisoformat(v)
        return (now-t).total_seconds() if t.tzinfo else None
    except (ValueError,TypeError):return None
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def inspect_targets(docs):
    scores=collections.Counter();summary=collections.Counter()
    for doc in docs:
        for row in doc.get('matches',[]):
            summary['fixtures']+=1
            if row.get('status') not in ('scheduled','live'):continue
            summary['activeFixtures']+=1
            t=target(row)
            if not t:continue
            summary['eligibleFixtures']+=1
            gap=missing(row)
            if gap:
                summary['fixturesWithGaps']+=1
                scores[t]+=gap
    return scores,dict(summary)

def main():
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TZ).date()
    token=os.environ.get('FOOTBALLDATA','').strip()
    state=read(STATE,{})
    def report(status,**extra):
        state['latestCheck']={'checkedAt':now.isoformat(),'status':status,**extra};save(STATE,state)
    if os.environ.get('FOOTBALLDATA_PUBLICATION_APPROVED')!='yes' or not token:
        # Overwrite any prior public cache when disabled; do not keep serving it.
        if OUT.exists():save(OUT,{'provider':'Football-Data.org','enabled':False,'tables':{}})
        report('disabled',keyPresent=bool(token),publicationApproved=os.environ.get('FOOTBALLDATA_PUBLICATION_APPROVED')=='yes')
        print('Football-Data.org disabled: key or publication confirmation missing');return
    if not token.isascii() or any(c.isspace() for c in token):report('invalid_token_format');print('Football-Data.org token format invalid');return
    cache=read(OUT,{'tables':{}})
    cache={'provider':'Football-Data.org','enabled':True,'attribution':CREDIT,'tables':{k:v for k,v in cache.get('tables',{}).items() if (a:=age(v.get('checkedAt'),now)) is not None and 0<=a<=86400}}
    docs=[read(ROOT/'dist/sports-daily/football'/((today+dt.timedelta(days=offset)).isoformat()+'.json.gz'),{}) for offset in range(3)]
    scores,summary=inspect_targets(docs)
    summary['targetLeagues']=len(scores)
    summary['targetMissingFields']=sum(scores.values())
    if not scores:report('no_eligible_gaps',**summary);save(OUT,cache);return
    last=age(state.get('attemptedAt'),now)
    if last is not None and 0<=last<max(3600,state.get('cooldownSeconds',3600)):report('global_cooldown',**summary);save(OUT,cache);return
    checks=state.setdefault('checks',{})
    choices=[]
    for (feed,year),gap in scores.items():
        key=f'{feed}|{year}';prior=checks.get(key,{})
        a=age(prior.get('attemptedAt'),now)
        if a is not None and 0<=a<max(14400,prior.get('cooldownSeconds',14400)):continue
        choices.append((prior.get('attemptedAt',''),-gap,key,feed,year))
    if not choices:report('league_cooldown',**summary);save(OUT,cache);return
    _,_,key,feed,year=min(choices)
    url=BASE+FEEDS[feed]+'/standings?season='+str(year)
    attempt={'attemptedAt':now.isoformat(),'status':'reserved','cooldownSeconds':14400,'source':url}
    state.update(attemptedAt=now.isoformat(),cooldownSeconds=3600);checks[key]=attempt;save(STATE,state)
    try:
        request=urllib.request.Request(url,headers={'X-Auth-Token':token,'Accept':'application/json','User-Agent':'Rallybook/1.0'})
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=12) as response:raw=response.read(1000001)
        if len(raw)>1000000:raise ValueError('oversize')
        table=normalize(json.loads(raw),feed,year,dt.datetime.now(dt.timezone.utc).isoformat())
        if not table:raise ValueError('invalid table or season')
        cache['tables'][key]=table;attempt.update(status='ok',teams=len(table['rows']))
    except urllib.error.HTTPError as e:
        attempt.update(status='http_error',httpStatus=e.code,cooldownSeconds=86400)
        if e.code in (401,403,429):
            wait=86400
            retry=e.headers.get('Retry-After','')
            if retry.isdigit():wait=max(wait,int(retry))
            state['cooldownSeconds']=wait
    except (OSError,ValueError,TypeError,KeyError):
        attempt.update(status='invalid_or_unavailable',cooldownSeconds=86400)
    report(attempt['status'],tableKey=key,**summary);save(OUT,cache)
    print('Football-Data.org recovery',key,attempt['status'],flush=True)
if __name__=='__main__':main()
