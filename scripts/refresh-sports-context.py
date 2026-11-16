"""Bounded public league tables and winner prices; preserve dated source evidence."""
import argparse,concurrent.futures,datetime as dt,gzip,hashlib,json,pathlib,re,runpy,time,urllib.request
from zoneinfo import ZoneInfo
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'sports-daily';C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'));A=runpy.run_path(str(ROOT/'scripts/aiscore-context.py'));TZ=ZoneInfo('Asia/Bangkok');CACHE=pathlib.Path('/tmp/rally-sports-context');CACHE.mkdir(exist_ok=True)
def read(p):
 b=p.read_bytes();return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def save(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);body=json.dumps({k:v for k,v in x.items() if not k.startswith('_')},ensure_ascii=False,separators=(',',':')).encode();tmp=p.with_suffix('.tmp');tmp.write_bytes(gzip.compress(body,mtime=0) if p.suffix=='.gz' else body);tmp.replace(p)
def fetch(url,ttl=1800):
 p=CACHE/(hashlib.sha256(url.encode()).hexdigest()+'.gz')
 if p.exists() and time.time()-p.stat().st_mtime<ttl:return gzip.decompress(p.read_bytes()),dt.datetime.fromtimestamp(p.stat().st_mtime,TZ).isoformat()
 with urllib.request.urlopen(url,timeout=9)as r:body=r.read(10000001)
 if len(body)>10000000:raise ValueError('Source response too large')
 p.write_bytes(gzip.compress(body,compresslevel=1,mtime=0));return body,dt.datetime.now(TZ).isoformat()
def queries(body):
 m=re.search(rb'window\.__REACT_QUERY_STATE__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)',body)
 if not m:raise ValueError('No public match hydration')
 return json.loads(json.loads(m[1].decode()))['queries']
def odds_page(body,sport,day,url,checked):
 wanted=[]
 for q in queries(body):
  key=q['queryKey'][0]
  if key.get('_id')!='sportLeagues':continue
  if key.get('path',{}).get('sportSlug')!=S['SLUG'][sport]:continue
  dates=key.get('query',{}).get('date_between[]',[])
  if len(dates)!=2 or any(not d.startswith(day+' ')for d in dates):continue
  for group in q['state']['data']['data']:
   for m in group.get('matches',[]):
    row=S['normalize'](m,group['league'],sport,checked);row['priceQuotes']=C['score24_quotes'](m,url,checked);wanted.append(row)
  return wanted
 raise ValueError('Requested odds sport/day not confirmed')
def standings_page(body,sport,slug,url,checked):
 for q in queries(body):
  key=q['queryKey'][0]
  if key.get('_id')=='leaguesStandings' and key.get('path',{}).get('sportSlug')==S['SLUG'][sport] and key.get('path',{}).get('leagueSlug')==slug:return C['score24_standings'](q['state']['data']['data'],S['SLUG'][sport],slug,url,checked) if q['state']['data'].get('data') is not None else []
 raise ValueError('Requested league table not confirmed')
def signature(row):
 stamp=int(dt.datetime.fromisoformat(row['start'].replace('Z','+00:00')).timestamp());names=sorted([C['identity'](row['a']),C['identity'](row['b'])]);return (stamp,*names)
def refresh(seconds=130,recent=False):
 start=time.monotonic();today=dt.datetime.now(TZ).date();state=C['read_state']();errors=[];docs={};table_jobs={};odds_jobs=[];rows_by_sport={};index=read(OUT/'index.json')
 for sport,meta in index['sports'].items():
  rows_by_sport[sport]={}
  days=sorted(meta['dates']);chosen=[d for d in days if not recent or today-dt.timedelta(days=2)<=dt.date.fromisoformat(d)<=today+dt.timedelta(days=3)]
  for day in days:
   p=OUT/sport/(day+'.json.gz');doc=read(p);docs[(sport,day)]=(p,doc)
   for row in doc['matches']:
    rows_by_sport[sport].setdefault(signature(row),[]).append(row)
    if row.get('sourceContexts'):state.setdefault('contexts',{})[row['id']]={k:row.get(k)for k in ['aId','bId','start','sourceContexts']}
    for ctx in row.get('sourceContexts',[]):
     if ctx.get('tableKey'):table_jobs[ctx['tableKey']]={'sport':sport,**ctx}
  for day in chosen:
   for source_day in [day,(dt.date.fromisoformat(day)-dt.timedelta(days=1)).isoformat()]:odds_jobs.append((sport,source_day))
 odds_jobs=sorted(set(odds_jobs),key=lambda j:(abs((dt.date.fromisoformat(j[1])-today).days),j))
 def get_odds(job):
  sport,day=job;url='https://scores24.live/en/'+S['SLUG'][sport]+'/odds?date='+day
  try:
   if time.monotonic()-start>=seconds:raise TimeoutError('Odds check deferred by time budget')
   b,stamp=fetch(url,900 if day>=(today-dt.timedelta(days=2)).isoformat() else 86400);rows=odds_page(b,sport,day,url,stamp);return job,rows,{'status':'ok','source':url,'checkedAt':stamp,'matches':len(rows)}
  except Exception as e:return job,[],{'status':'failed','source':url,'error':str(e),'checkedAt':dt.datetime.now(TZ).isoformat()}
 for offset in range(0,len(odds_jobs),24):
  if time.monotonic()-start>=seconds:break
  with concurrent.futures.ThreadPoolExecutor(max_workers=6)as pool:
   for (sport,day),fresh,error in pool.map(get_odds,odds_jobs[offset:offset+24]):
    if error:
     state.setdefault('oddsChecks',{})[sport+'|'+day]=error
     if error.get('status')=='failed':errors.append(error)
    for m in fresh:
     for ctx in m['sourceContexts']:
      if ctx.get('tableKey'):table_jobs[ctx['tableKey']]={'sport':sport,**ctx}
     for row in rows_by_sport[sport].get(signature(m),[]):
      if row.get('gender') and m.get('gender') and row['gender']!=m['gender']:continue
      quotes=json.loads(json.dumps(m['priceQuotes']));contexts=json.loads(json.dumps(m['sourceContexts']))
      if C['identity'](m['a'])!=C['identity'](row['a']):
       for q in quotes:q['sides']=q['sides'][::-1]
       for c in contexts:c['teamIds']=c['teamIds'][::-1]
      # Exact fixture proves price orientation; table application additionally checks league.
      row['sourceContexts']=list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in row.get('sourceContexts',[])+contexts}.values());state['offers'][row['id']]=quotes or state['offers'].get(row['id'],[])
  print('Odds source days checked',min(offset+24,len(odds_jobs)),'/',len(odds_jobs),flush=True)
 # Explicit current NCAA/NBA tables also serve unique official school aliases across providers.
 for feed,year in [('basketball/nba',today.year+(today.month>=7)),('basketball/wnba',today.year),('basketball/mens-college-basketball',today.year+(today.month>=7)),('basketball/womens-college-basketball',today.year+(today.month>=7)),('volleyball/womens-college-volleyball',today.year),('volleyball/mens-college-volleyball',today.year)]:
  key='ESPN|'+feed+'|'+str(year);table_jobs.setdefault(key,{'provider':'ESPN','sport':feed.split('/')[0],'feed':feed,'seasonYear':year,'tableKey':key,'leagueName':{'nba':'NBA','wnba':'WNBA','mens-college-basketball':"Men's NCAA Basketball",'womens-college-basketball':"Women's NCAA Basketball",'womens-college-volleyball':"Women's NCAA Volleyball",'mens-college-volleyball':"Men's NCAA Volleyball"}[feed.split('/')[1]]})
 def table_fetch(item):
  key,ctx=item;sport=ctx['sport']
  if ctx['provider']=='ESPN':url='https://site.api.espn.com/apis/v2/sports/'+ctx['feed']+'/standings?season='+str(ctx['seasonYear'])+'&groups=50&limit=1000'
  elif ctx['provider']=='AiScore':url=ctx['leagueURL'].rstrip('/')+'/standings'
  elif ctx['provider']=='Scores24':url='https://scores24.live/en/'+S['SLUG'][sport]+'/l-'+ctx['leagueSlug']+'/standings'
  else:return key,None,None
  try:
   cached=state.get('tables',{}).get(key);last=state.get('tableChecks',{}).get(key,{})
   if cached and cached.get('source')==url and (dt.datetime.now(TZ)-dt.datetime.fromisoformat(cached['checkedAt'])).total_seconds()<3600:return key,cached,None
   if last.get('status')=='failed' and (dt.datetime.now(TZ)-dt.datetime.fromisoformat(last['checkedAt'])).total_seconds()<3600:return key,None,{'source':url,'error':last['error'],'checkedAt':last['checkedAt']}
   if time.monotonic()-start>=seconds:raise TimeoutError('Table check deferred by time budget')
   b,stamp=fetch(url,3600)
   if ctx['provider']=='AiScore':return key,A['standings_page'](b,sport,ctx,url,stamp),None
   rows=C['espn_standings'](json.loads(b),sport,url,stamp)if ctx['provider']=='ESPN' else standings_page(b,sport,ctx['leagueSlug'],url,stamp)
   if not rows and sport!='badminton':raise ValueError('No verified league-table rows')
   return key,{'sport':sport,'provider':ctx['provider'],'leagueName':(ctx['leagueName'] if 'college' in ctx.get('feed','') else json.loads(b).get('name',ctx['leagueName'])) if ctx['provider']=='ESPN' else ctx['leagueName'],'gender':'women' if 'womens-' in ctx.get('feed','') or '/wnba' in ctx.get('feed','') else 'men' if 'mens-' in ctx.get('feed','') or '/nba' in ctx.get('feed','') else None,'notApplicable':not rows,'rows':rows,'checkedAt':stamp,'source':url},None
  except Exception as e:return key,None,{'source':url,'error':str(e)}
 jobs=sorted(table_jobs.items(),key=lambda i:(i[1]['provider']!='ESPN',i[0]))
 with concurrent.futures.ThreadPoolExecutor(max_workers=6)as pool:
  for j,(key,table,error) in enumerate(pool.map(table_fetch,jobs),1):
   if error:errors.append(error)
   state.setdefault('tableChecks',{})[key]={'status':'ok' if table else 'failed','checkedAt':table['checkedAt'] if table else (error or {}).get('checkedAt') or dt.datetime.now(TZ).isoformat(),'source':table['source'] if table else (error or {}).get('source'),'error':(error or {}).get('error')}
   if table:state['tables'][key]=table
   if j%8==0:save(C['STATE'],state);print('Standing tables checked',j,'/',len(jobs),flush=True)
 save(C['STATE'],state);counts={};daily={}
 for (sport,day),(path,doc)in docs.items():
  for row in doc['matches']:C['apply'](row,state,sport)
  actual=[]
  for row in doc['matches']:
   actual.extend(r['checkedAt']for r in row.get('standings',[])if r and r.get('checkedAt'))
   if row.get('priceInfo',{}).get('checkedAt'):actual.append(row['priceInfo']['checkedAt'])
   if row.get('priceCheck',{} ) and row['priceCheck'].get('status')=='ok':actual.append(row['priceCheck']['checkedAt'])
  if not actual:
   for source_day in [day,(dt.date.fromisoformat(day)-dt.timedelta(days=1)).isoformat()]:
    check=state.get('oddsChecks',{}).get(sport+'|'+source_day,{})
    if check.get('status')=='ok':actual.append(check['checkedAt'])
  doc['enrichmentAttemptedAt']=dt.datetime.now(TZ).isoformat();doc['enrichedAt']=max(actual,key=lambda s:dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()) if actual else None;save(path,doc);c=counts.setdefault(sport,{'matches':0,'rankedSides':0,'pricedMatches':0});c['matches']+=len(doc['matches']);c['rankedSides']+=sum(sum(bool(r and r.get('rank') is not None)for r in m.get('standings',[]))for m in doc['matches']);c['pricedMatches']+=sum(all(p is not None for p in m.get('prices',[]))for m in doc['matches'])
  daily.setdefault(sport,{})[day]={'matches':len(doc['matches']),'rankedSides':sum(sum(bool(r and r.get('rank') is not None)for r in m.get('standings',[]))for m in doc['matches']),'pricedMatches':sum(bool(m.get('priceInfo'))for m in doc['matches']),'sourceUpdatedAt':doc['attemptedAt'],'enrichedAt':doc['enrichedAt']}
 report={'schemaVersion':2,'dates':daily,'checkedAt':dt.datetime.now(TZ).isoformat(),'coverage':counts,'tables':len(state['tables']),'errors':errors};save(OUT/'enrichment-health.json',report);print(json.dumps(report,ensure_ascii=False),flush=True);return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=130);p.add_argument('--recent',action='store_true');a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.seconds,a.recent)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
