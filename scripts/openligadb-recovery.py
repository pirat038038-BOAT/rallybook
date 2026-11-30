"""OpenLigaDB standings fallback: separate ODbL dataset, no fixture or odds edits."""
import datetime as dt, gzip, json, os, pathlib, urllib.request, urllib.error, unicodedata
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'dist/openligadb-standings.json'
HEALTH=ROOT/'data/openligadb-recovery-health.json'
BASE='https://api.openligadb.de/getbltable/'
LEAGUES={'soccer/ger.1':'bl1','soccer/ger.2':'bl2','soccer/ger.3':'bl3'}
LICENSE='https://opendatacommons.org/licenses/odbl/1-0/'
TZ=ZoneInfo('Asia/Bangkok')
def read(path,default):
    if not path.exists():return default
    data=path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix=='.gz' else data)
def save(path,doc):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(path)
def name(s):return ''.join(c for c in unicodedata.normalize('NFKD',str(s or '')).casefold() if c.isalnum() and not unicodedata.combining(c))
def integer(v):return type(v) in (int,float) and 0<=v<10000 and int(v)==v
def target(row,day):
    if row.get('sourceConflicts') or row.get('gender') in ('women','mixed'):return None
    year=day.year-(day.month<7)
    matches=set()
    for c in row.get('sourceContexts',[]):
        feed=c.get('feed')
        if c.get('provider')=='ESPN' and feed in LEAGUES and c.get('tableEligible') is not False and c.get('seasonYear')==year and c.get('tableKey')==f'ESPN|{feed}|{year}':
            matches.add((feed,year))
    return next(iter(matches)) if len(matches)==1 else None
def missing(row):
    standings=row.get('standings') or [None,None]
    gaps=0
    for side in range(2):
        s=(standings[side] if side<len(standings) else None) or {}
        overall=(s.get('views') or {}).get('overall') or {}
        gaps+=not integer(s.get('points'))
        gaps+=sum(not integer(overall.get(k,s.get(k))) for k in ('wins','draws','losses'))
    return gaps
def normalize(payload,feed,year,stamp):
    if not isinstance(payload,list) or not 10<=len(payload)<=24:return None
    rows=[];ids=set()
    for item in payload:
        if not isinstance(item,dict):return None
        # Both identity fields occur in the real endpoint; reject contradictions.
        if item.get('teamId') is not None and item.get('teamInfoId') is not None and item['teamId']!=item['teamInfoId']:return None
        tid=item.get('teamId') or item.get('teamInfoId')
        label=item.get('teamName')
        if type(tid) is not int or not integer(tid) or tid==0 or tid in ids or not isinstance(label,str) or not name(label):return None
        vals={k:item.get(raw) for k,raw in [('points','points'),('played','matches'),('wins','won'),('draws','draw'),('losses','lost')]}
        if not all(type(v) is int and integer(v) for v in vals.values()) or vals['played']!=sum(vals[k] for k in ('wins','draws','losses')):return None
        ids.add(tid)
        aliases=[v for v in (label,item.get('shortName')) if isinstance(v,str) and name(v)]
        rows.append({'teamId':tid,'name':label,'aliases':aliases,**vals})
    return {'feed':feed,'seasonYear':year,'checkedAt':stamp,'source':BASE+LEAGUES[feed]+'/'+str(year),'rows':rows}
def elapsed(stamp,now):
    try:
        t=dt.datetime.fromisoformat(stamp)
        return (now-t).total_seconds() if t.tzinfo else None
    except (ValueError,TypeError):return None
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
def main():
    now=dt.datetime.now(dt.timezone.utc);day=now.astimezone(TZ).date()
    health=read(HEALTH,{})
    contact=os.environ.get('OPENLIGADB_CONTACT','').strip()
    # No network until a maintainer supplies a contact and confirms the
    # public, separately attributed ODbL dataset publication policy.
    if os.environ.get('OPENLIGADB_ODBL_APPROVED')!='yes' or not contact or not contact.isascii() or any(c in contact for c in '\r\n') or not ('@' in contact or contact.startswith('https://')):
        print('OpenLigaDB disabled: contact or ODbL publication approval missing');return
    cache=read(OUT,{'provider':'OpenLigaDB','license':'ODbL-1.0','licenseUrl':LICENSE,'attribution':'Data: OpenLigaDB (ODbL 1.0)','tables':{}})
    scores={}
    for offset in (0,1,2):
        d=day+dt.timedelta(days=offset)
        doc=read(ROOT/'dist/sports-daily/football'/(d.isoformat()+'.json.gz'),{})
        for row in doc.get('matches',[]):
            t=target(row,d)
            if t and row.get('status') in ('scheduled','live') and missing(row):
                scores[t]=scores.get(t,0)+missing(row)
    candidates=[]
    for (feed,year),gap in scores.items():
        key=f'{feed}|{year}';check=health.get(key,{})
        age=elapsed(check.get('attemptedAt'),now)
        cooldown=check.get('cooldownSeconds',28800)
        if age is not None and 0<=age<cooldown:continue
        candidates.append((check.get('attemptedAt',''),-gap,key,feed,year))
    # At most one request per run, no more than one per league per eight hours;
    # no retries within a run, longer pause for repeated failures.
    if not candidates:
        print('OpenLigaDB recovery: no eligible league outside cooldown',flush=True);return
    _,_,key,feed,year=min(candidates)
    url=BASE+LEAGUES[feed]+'/'+str(year);old=health.get(key,{})
    attempt={'attemptedAt':now.isoformat(),'source':url,'status':'failed','cooldownSeconds':28800}
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0 (+'+contact+')','Accept':'application/json'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=12) as res:
            data=res.read(500001)
        if len(data)>500000:raise ValueError('size')
        table=normalize(json.loads(data),feed,year,dt.datetime.now(dt.timezone.utc).isoformat())
        if not table:raise ValueError('invalid table')
        cache['tables'][key]=table
        save(OUT,cache)
        attempt['status']='ok';attempt['teams']=len(table['rows'])
    except urllib.error.HTTPError as exc:
        attempt['httpStatus']=exc.code
        attempt['cooldownSeconds']=max(86400,min(604800,old.get('cooldownSeconds',28800)*2))
        if exc.code==429:
            retry=exc.headers.get('Retry-After','')
            if retry.isdigit():attempt['cooldownSeconds']=max(attempt['cooldownSeconds'],int(retry))
    except (OSError,ValueError,TypeError) as exc:
        attempt['errorType']=type(exc).__name__;attempt['cooldownSeconds']=max(86400,min(604800,old.get('cooldownSeconds',28800)*2))
    health[key]=attempt;save(HEALTH,health)
    print('OpenLigaDB recovery',key,attempt['status'],flush=True)
if __name__=='__main__':main()
