"""Bounded public match history imports with explicit finished-state proof and source IDs."""
import argparse,concurrent.futures,datetime as dt,gzip,json,pathlib,runpy,time
from zoneinfo import ZoneInfo
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/sports-daily';STATE=ROOT/'data/sports-history.json.gz';TZ=ZoneInfo('Asia/Bangkok');C=runpy.run_path(str(ROOT/'scripts/refresh-sports-context.py'));S=C['S'];N=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'));E=runpy.run_path(str(ROOT/'scripts/expanded-sports.py'))
F=runpy.run_path(str(ROOT/'scripts/football-history-demand.py'))
BADMINTON_FINAL=runpy.run_path(str(ROOT/'scripts/badminton-final-recovery.py'))
def scores24(body,sport,slug,checked,expected=None):
 queries=C['queries'](body);mains=[q['state']['data']['data']for q in queries if q['queryKey'][0].get('_id')=='matchesShow' and q['queryKey'][0].get('path')=={'sportSlug':S['SLUG'][sport],'matchSlug':slug}];main=mains[0] if mains else None
 if not main or main.get('slug')!=slug or main.get('sportSlug')!=S['SLUG'][sport]:raise ValueError('History current fixture identity mismatch')
 binding=None
 if sport=='football':
  binding=F['verify_main'](expected,'https://scores24.live/en/soccer/m-'+slug,main) if len(mains)==1 else None
  if not binding:raise ValueError('Football history current native fixture binding mismatch')
 rows=[]
 for q in queries:
  key=q['queryKey'][0]
  if key.get('_id')not in ['matchesH2H','matchesTeamMatches']or key.get('path')!={'sportSlug':S['SLUG'][sport],'matchSlug':slug}:continue
  for edge in q['state']['data'].get('data',{}).get('edges',[]):
   raw=dict(edge.get('node',{}));status=raw.get('status',{})
   if str(status.get('code'))=='100'and str(status.get('name')).lower()=='ended' and not raw.get('isLive'):raw['isFinished']=True
   if not raw.get('isFinished'):continue
   if raw.get('sportSlug')not in [None,S['SLUG'][sport]]:continue
   tournament=raw.get('uniqueTournament')or {};league={'name':tournament.get('name'),'slug':tournament.get('slug')or raw.get('leagueSlug'),'country':raw.get('country',{})}
   try:
    row=S['normalize'](raw,league,sport,checked)
    if row['status']=='completed':row['historySource']='https://scores24.live/en/'+S['SLUG'][sport]+'/m-'+slug;rows.append(row)
   except (ValueError,TypeError,KeyError):continue
 if sport=='badminton' and expected and len(mains)==1:
  # The page's own result is not one of its H2H/previous-match edges.
  # Require an exact native binding and complete game evidence first.
  try:
   event=BADMINTON_FINAL['detail'](main,checked,S['normalize'])
   BADMINTON_FINAL['verified'](expected,event,dt.datetime.now(TZ))
   rows.append(event)
  except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):pass
 if binding:rows=F['filter_rows'](rows,'Scores24',binding['native'],'scores24-football-'+binding['matchId'],F['instant'](checked) or dt.datetime.now(TZ))
 return rows

def aiscore(body,expected,checked):
 doc=html.fromstring(body);scripts=doc.xpath('//script[contains(text(),"window.__NUXT__")]')
 if len(scripts)!=1:raise ValueError('No unique match history hydration')
 detail=N['decode'](scripts[0].text)['state']['football']['detail'];main=detail.get('WebMatchData',{}).get('match',{});mid=expected['id'].removeprefix('aiscore-football-')
 if main.get('id')!=mid or main.get('sportId')!=1 or [main.get(k,{}).get('id')for k in ['homeTeam','awayTeam']]!=[expected['aId'],expected['bId']]:raise ValueError('History current A/B match identity mismatch')
 data=detail.get('HISTORY_DETAIL_DATA',{});teams={t['id']:t for t in data.get('teams',[])};comps={c['id']:c for c in data.get('comps',[])};rows=[]
 for m in data.get('home',[])+data.get('away',[])+data.get('h2h',[]):
  if m.get('sportId')!=1 or m.get('matchStatus')!=3 or m.get('statusId')!=8:continue
  try:
   a,b=[teams[m[k]['id']]for k in ['homeTeam','awayTeam']];scores=[m[k][0]for k in ['homeScores','awayScores']];status,winner=E['outcome']('football','completed',scores)
   if status!='completed':continue
   start=dt.datetime.fromtimestamp(m['matchTime'],dt.timezone.utc).astimezone(TZ);comp=comps[m['competition']['id']];link=expected['source'].rstrip('/')+'/h2h'
   rows.append({'id':'aiscore-football-'+m['id'],'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':start.isoformat(),'a':a['name'],'b':b['name'],'aId':a['id'],'bId':b['id'],'competition':comp['name'],'country':'','gender':E['gender'](comp['name']),'discipline':'teams','status':status,'score':[str(s)for s in scores],'winner':winner,'provider':'AiScore','source':link,'historySource':link,'checkedAt':checked,'prices':[None,None],'sourceContexts':[{'provider':'AiScore','leagueName':comp['name'],'teamIds':[a['id'],b['id']],'tableKey':'AiScore|football|'+comp['id'],'source':link}]})
  except (KeyError,TypeError,ValueError,IndexError):continue
 return F['filter_rows'](rows,'AiScore',[expected['aId'],expected['bId']],expected['id'],F['instant'](checked) or dt.datetime.now(TZ))

def refresh(limit=32,seconds=70):
 now=dt.datetime.now(TZ);state=C['read'](STATE)if STATE.exists()else {'matches':{},'checks':{}};jobs={};deadline=time.monotonic()+seconds
 for sport in ['football','basketball','volleyball','badminton']:
  state['matches'].setdefault(sport,{})
  for p in (OUT/sport).glob('*.gz'):
   for row in C['read'](p)['matches']:
    if sport=='football' and not F['valid_fixture'](row):continue
    if abs((dt.date.fromisoformat(row['date'])-now.date()).days)>7:continue
    for ctx in row.get('sourceContexts',[]):
     if ctx.get('provider')=='Scores24' and (sport!='football' or F['scores24_binding'](row,ctx.get('source'))):jobs[(sport,ctx['source'])]=(sport,'Scores24',ctx['source'],row)
    if sport=='football'and row['provider']=='AiScore':jobs[(sport,row['source']+'/h2h')]=(sport,'AiScore',row['source'].rstrip('/')+'/h2h',row)
 def due(job):
  sport,provider,url,row=job;check=state['checks'].get(sport+'|'+url,{})
  if sport=='football':
   stamp=F['instant'](check.get('checkedAt'))
   age=(now-stamp).total_seconds() if stamp else None
   if check.get('status')=='failed' and any(code in str(check.get('error','')) for code in ('403','429')) and age is not None and 0<=age<21600:return False
   return not check or check.get('parserVersion')!=3 or age is None or age>=3600
  if not check or check.get('parserVersion')!=2:return True
  return (now-dt.datetime.fromisoformat(check['checkedAt'])).total_seconds()>=3600
 # Fair round-robin across sports; resume least-recently checked fixtures first.
 groups={s:sorted([j for j in jobs.values()if j[0]==s and due(j)],key=lambda j:(state['checks'].get(s+'|'+j[2],{}).get('checkedAt',''),abs((dt.date.fromisoformat(j[3]['date'])-now.date()).days),j[2]))for s in ['football','basketball','volleyball','badminton']};chosen=[]
 forms={}
 for day in {j[3]['date'] for j in groups['football']}:
  p=ROOT/'dist/sports-detail/football/form'/(day+'.json.gz')
  try:
   doc=C['read'](p);forms[day]=doc['matches'] if isinstance(doc.get('matches'),dict) else {}
  except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError):forms[day]={}
 groups['football']=F['order'](groups['football'],state['checks'],forms,now.date())
 while len(chosen)<limit and any(groups.values()):
  for group in groups.values():
   if group and len(chosen)<limit:chosen.append(group.pop(0))
 def fetch(job):
  sport,provider,url,row=job
  try:
   if time.monotonic()>deadline:raise TimeoutError('History deferred by time budget')
   body,stamp=C['fetch'](url,3600);rows=scores24(body,sport,url.rsplit('/m-',1)[-1],stamp,row)if provider=='Scores24'else aiscore(body,row,stamp);return job,rows,{'status':'ok','checkedAt':stamp,'source':url,'records':len(rows)}
  except Exception as e:return job,[],{'status':'failed','checkedAt':dt.datetime.now(TZ).isoformat(),'source':url,'error':str(e)}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:
  for i,(job,rows,check)in enumerate(pool.map(fetch,chosen),1):
   sport,provider,url,row=job;check['parserVersion']=3 if sport=='football' else 2;state['checks'][sport+'|'+url]=check
   for event in rows:
    old=state['matches'][sport].get(event['id'])
    if sport=='badminton' and old and any(old.get(k)!=event.get(k) for k in ('start','source','aId','bId','competition','winner','score','periodScores')):
     check['identityConflicts']=check.get('identityConflicts',0)+1;continue
    if sport=='football' and old and any(old.get(k)!=event.get(k) for k in ('start','aId','bId','provider')):
     check['identityConflicts']=check.get('identityConflicts',0)+1;continue
    state['matches'][sport][event['id']]=event
   if i%8==0:C['save'](STATE,state);print('History pages checked',i,'/',len(chosen),flush=True)
 state['attemptedAt']=dt.datetime.now(TZ).isoformat();C['save'](STATE,state);print(json.dumps({'pages':len(chosen),'footballDemandPages':len([j for j in chosen if j[0]=='football']),'footballMissingWindowCellsTargeted':sum(F['gaps'](j[3],forms.get(j[3]['date'],{}).get(j[3]['id'],{}))['missingCells'] for j in chosen if j[0]=='football'),'stored':{s:len(v)for s,v in state['matches'].items()}},ensure_ascii=False),flush=True)
 return state
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=32);p.add_argument('--seconds',type=int,default=70);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.limit,a.seconds)
  else:print('Skipped: another sports writer is active')
