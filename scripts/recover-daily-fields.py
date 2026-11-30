"""Bounded metadata recovery for actual daily tennis rows; preserve existing evidence."""
import datetime as dt,json,pathlib,runpy,re
from urllib.parse import urlsplit
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
EVENT_FIELDS=('surface','prize','currency','venue','hostName','level')
def safe_url(url,kind):
 try:
  u=urlsplit(url)
  return u.scheme=='https' and u.netloc in ('www.tennisexplorer.com','tennisexplorer.com') and not u.query and not u.fragment and (u.path.startswith('/player/') if kind=='player' else bool(re.search(r'/20\d{2}/',u.path)))
 except (TypeError,ValueError,AttributeError):return False
def event_gaps(e,row):
 return sum(not e.get(k) for k in ('surface','prize','currency','hostName'))+int(not row[9] or row[9]=='-')
def profile_gaps(p):
 return sum(not p.get(k) for k in ('birthDate','country','rank'))
def recover(docs,today,state,fetch,now=None,event_limit=8,player_limit=12):
 now=now or dt.datetime.now(dt.timezone.utc)
 stamp=now.isoformat();attempts=state.setdefault('attempts',{})
 jobs={};report={'attempted':0,'failed':0,'filled':Counter(),'deferred':0}
 def add(kind,url,gap,day):
  if not gap or not safe_url(url,kind):return
  key=kind+'|'+url
  j=jobs.setdefault(key,{'kind':kind,'url':url,'gap':0,'today':0})
  j['gap']+=gap;j['today']+=gap if day==today else 0
 for doc in docs:
  day=doc['date']
  for row in doc.get('matches',[]):
   if len(row)<17:continue
   e=doc.get('events',{}).get(row[2],{})
   if e.get('eventIdentity')!='unlinked_source_group':add('event',e.get('url'),event_gaps(e,row),day)
   if row[10]=='singles':
    for key in row[3:5]:
     p=doc.get('players',{}).get(key,{})
     add('player',p.get('url'),profile_gaps(p),day)
 def instant(v):
  try:
   t=dt.datetime.fromisoformat(v);return t if t.tzinfo else None
  except (ValueError,TypeError):return None
 pause=instant(state.get('pauseUntil'))
 if pause and pause>now:
  report.update(deferred=len(jobs),pausedUntil=pause.isoformat());return report
 results={}
 for kind,limit in [('event',event_limit),('player',player_limit)]:
  chosen=[]
  for key,j in jobs.items():
   if j['kind']!=kind:continue
   prior=instant(attempts.get(key))
   # Rotate gaps, and avoid repeating unavailable metadata hourly.
   if prior and now-prior<dt.timedelta(hours=24):continue
   chosen.append((key,j))
  chosen.sort(key=lambda x:(-x[1]['today'],attempts.get(x[0],''),-x[1]['gap'],x[0]))
  for key,j in chosen[:limit]:
   attempts[key]=stamp;report['attempted']+=1
   result=fetch(j['url'],kind)
   if not isinstance(result,dict) or result.get('url')!=j['url'] or result.get('error'):
    report['failed']+=1
    if isinstance(result,dict) and result.get('httpStatus') in (403,429):
     until=now+dt.timedelta(hours=24 if result['httpStatus']==403 else 1)
     retry=result.get('retryAfter')
     if isinstance(retry,str):
      try:until=max(until,now+dt.timedelta(seconds=max(0,int(retry))))
      except (ValueError,OverflowError):
       try:
        import email.utils
        parsed=email.utils.parsedate_to_datetime(retry)
        if parsed.tzinfo:until=max(until,parsed)
       except (ValueError,TypeError,OverflowError):pass
     state['pauseUntil']=until.isoformat();report['pausedUntil']=state['pauseUntil'];break
    continue
   results[key]=result
  if report.get('pausedUntil'):break
 for doc in docs:
  for e in doc.get('events',{}).values():
   if e.get('eventIdentity')=='unlinked_source_group':continue
   r=results.get('event|'+str(e.get('url')),{})
   for k in EVENT_FIELDS:
    v=r.get(k)
    if not e.get(k) and v:
     if k=='currency' and e.get('prize') and r.get('prize')!=e.get('prize'):continue
     if k=='prize' and (type(v) not in (int,float) or not 0<v<1e10):continue
     e[k]=v;e['metadataSource']=r.get('source') or r['url'];report['filled'][k]+=1
  for row in doc.get('matches',[]):
   if len(row)<17:continue
   e=doc.get('events',{}).get(row[2],{})
   r=results.get('event|'+str(e.get('url')),{})
   rnd=r.get('rounds',{}).get(row[0])
   if e.get('eventIdentity')!='unlinked_source_group' and (not row[9] or row[9]=='-') and rnd not in (None,'','-'):
    row[9]=rnd;row[16]=dict(row[16] or {},roundSource=r.get('source') or r['url']);report['filled']['round']+=1
  for p in doc.get('players',{}).values():
   r=results.get('player|'+str(p.get('url')),{})
   if not r or p.get('members'):continue
   for k,v in [('birthDate',r.get('birthDate')),('country',r.get('countryName'))]:
    if not p.get(k) and v:p[k]=v;p['profileSource']=r['url'];report['filled'][k]+=1
   # Current observed rank is not match-time rank; never write tuple[13].
   if not p.get('rank') and type(r.get('rank')) is int and r['rank']>0 and doc['date']>=today:
    p.update(rank=r['rank'],rankDate=today,profileSource=r['url']);report['filled']['currentRank']+=1
 report['deferred']=max(0,len(jobs)-report['attempted'])
 cutoff=now-dt.timedelta(days=30)
 state['attempts']={k:v for k,v in attempts.items() if (instant(v) or now)>=cutoff}
 return report
def run(docs,today):
 path=ROOT/'data/daily-field-recovery-state.json'
 state=json.loads(path.read_text()) if path.exists() else {}
 fetch=runpy.run_path(str(ROOT/'scripts/enrich-schedule.py'))['fetch']
 report=recover(docs,today,state,fetch)
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(state,ensure_ascii=False));tmp.replace(path)
 print('Hourly missing tennis fields:',json.dumps(report,ensure_ascii=False),flush=True)
 return report
