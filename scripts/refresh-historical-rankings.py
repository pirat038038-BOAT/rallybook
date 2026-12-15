"""Verify complete dated singles/doubles ranking publications for archive weeks.
Every page must confirm its requested date, with unique source profile URLs.
An unavailable publication is reported, never substituted with today's ranking.
"""
import collections,concurrent.futures,datetime as dt,gzip,hashlib,json,pathlib,re,sys,urllib.request,runpy,time
from zoneinfo import ZoneInfo
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';OUT=DIST/'daily';SNAP=OUT/'rankings';SNAP.mkdir(exist_ok=True)
NOW=dt.datetime.now(ZoneInfo('Asia/Bangkok'));TODAY=NOW.date();BASE='https://www.tennisexplorer.com'
CACHE=pathlib.Path('/tmp/rally-rank-pages');CACHE.mkdir(exist_ok=True)
def canonical_profile(u):return u.split('?')[0].rstrip('/')+'/' if u else None
def text(e):return ' '.join(e.text_content().split())
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def save(p,x):
 b=encode(x);temp=p.with_suffix(p.suffix+'.tmp');temp.write_bytes(gzip.compress(b,mtime=0) if p.suffix=='.gz' else b);temp.replace(p)
def parse(body,day):
 doc=html.fromstring(body);head=doc.xpath('//h1');stamp=re.search(r'(\d\d)\.(\d\d)\.(20\d\d)',text(head[0]) if head else '')
 if not stamp or f'{stamp[3]}-{stamp[2]}-{stamp[1]}'!=day:raise ValueError('Requested publication date not confirmed')
 rows={}
 for tr in doc.xpath('//table[contains(@class,"result")]//tr[.//a[contains(@href,"/player/")]]'):
  cells=tr.xpath('./td');links=tr.xpath('.//a[contains(@href,"/player/")]')
  if not cells or not links:continue
  rank=re.match(r'^(\d+)\.',text(cells[0]))
  if not rank:continue
  a=links[0];flag=tr.xpath('.//span[contains(@class,"fl-")]/@class');country=re.search(r'fl-([a-z]{2})',flag[0] if flag else '')
  url=canonical_profile(BASE+a.get('href'));points=text(cells[-1]).replace(',','').replace(' ','');rows[url]={'rank':int(rank[1]),'name':text(a),'country':country[1].upper() if country else None,'points':int(points) if points.isdigit() else None}
 return rows
def valid_complete_publication(data,job):
 day,gender,draw=job
 tour='atp-men' if gender=='men' else 'wta-women'
 root=BASE+'/ranking/'+tour+'/'
 suffix=f'?date={day}&t={draw}'
 if not isinstance(data,dict) or data.get('complete') is not True or (data.get('date'),data.get('gender'),data.get('discipline'))!=job or data.get('source') not in (root+suffix,root+day[:4]+'/'+suffix):
  return False
 players=data.get('players')
 if not isinstance(players,dict) or len(players)<100:
  return False
 if not all(isinstance(p,dict) and type(p.get('rank')) is int and p['rank']>0 and re.fullmatch(r'https://www\.tennisexplorer\.com/player/[a-z0-9-]+/',url) for url,p in players.items()):
  return False
 return min(p['rank'] for p in players.values())==1

def publication(job,max_pages=100,deadline=None):
 day,gender,discipline=job;path=SNAP/(day+'-'+gender+'-'+discipline+'.json.gz')
 if path.exists():
  try:old=json.loads(gzip.decompress(path.read_bytes()))
  except (OSError,EOFError,ValueError):old={}
  if valid_complete_publication(old,job):return old
 kind='atp-men' if gender=='men' else 'wta-women';route=f'/ranking/{kind}/'+(day[:4]+'/' if day[:4]!=str(NOW.year) else '');players={};proofs=[]
 try:
  for page in range(1,max_pages+1):
   if deadline is not None and time.monotonic()>=deadline:raise TimeoutError('Bounded ranking collection deadline')
   url=BASE+route+f'?date={day}&t={discipline}&page={page}';cache=CACHE/(hashlib.sha256(url.encode()).hexdigest()+'.html')
   # Current-week pages may change while the new publication is appearing.
   # Never combine pages cached during separate bounded attempts.
   use_cache=deadline is None and cache.exists()
   if use_cache:body=cache.read_bytes()
   else:
    timeout=18 if deadline is None else min(18,max(0.1,deadline-time.monotonic()))
    body=urllib.request.urlopen(url,timeout=timeout).read()
   rows=parse(body,day)
   if not rows and page==1:raise ValueError('Empty publication')
   if players.keys() & rows.keys():raise ValueError('Repeated ranking page; publication incomplete')
   if deadline is None and not use_cache and rows:cache.write_bytes(body)
   players.update(rows);proofs.append({'page':page,'sha256':hashlib.sha256(body).hexdigest()})
   if len(rows)<50:
    if len(players)<100 or min(p['rank'] for p in players.values())!=1:raise ValueError('Suspiciously small or filtered publication')
    result={'date':day,'gender':gender,'discipline':discipline,'source':BASE+route+f'?date={day}&t={discipline}','checkedAt':NOW.isoformat(),'complete':True,'players':players,'pageProofs':proofs}
    if not valid_complete_publication(result,job):raise ValueError('Invalid complete ranking publication')
    save(path,result);return result
  raise ValueError('Pagination exceeded safety bound')
 except Exception as e:
  result={'date':day,'gender':gender,'discipline':discipline,'source':BASE+route+f'?date={day}&t={discipline}','complete':False,'error':str(e),'verifiedPages':len(proofs),'players':players,'pageProofs':proofs}
  if players:save(path,result)
  return result
def apply():
 index_path=SNAP/'index.json';date_index=json.loads(index_path.read_text()).get('publications',{}) if index_path.exists() else {}
 snapshots={};people={}
 for file in SNAP.glob('*.json.gz'):
  data=json.loads(gzip.decompress(file.read_bytes()))
  if not data.get('complete') and not data.get('players'):continue
  normalized={canonical_profile(u):p for u,p in data['players'].items()}
  if len(normalized)!=len(data['players']):raise ValueError('Duplicate canonical player profiles in '+str(file))
  if normalized!=data['players']:data['players']=normalized;save(file,data)
  snapshots[(data['date'],data['gender'],data['discipline'])]=data
  for u,p in data['players'].items():people.setdefault(u,{}).update({**{k:v for k,v in p.items() if v is not None and k in ('name','country')},'gender':data['gender']})
 official={}
 for path in (DIST/'doubles-data/official-rankings').glob('*.json.gz'):
  data=json.loads(gzip.decompress(path.read_bytes()));official[data['date']]=data
 rank_rules=runpy.run_path(str(ROOT/'scripts/build-doubles.py'));rank_for=rank_rules['rank_for'];match_rank_day=rank_rules['match_rank_day']
 double_publications={gender:{day:pub for (day,g,kind),pub in snapshots.items() if g==gender and kind=='doubles'} for gender in ['men','women']}
 def select(day,gender,discipline):
  calendar=date_index.get(gender+'-'+discipline,[]);effective=max((d for d in calendar if d<=min(day,TODAY.isoformat())),default=None)
  if effective is None:
   date=dt.date.fromisoformat(day);effective=(date-dt.timedelta(days=date.weekday())).isoformat()
  if effective and (dt.date.fromisoformat(min(day,TODAY.isoformat()))-dt.date.fromisoformat(effective)).days>21:return None
  return snapshots.get((effective,gender,discipline))
 count=collections.Counter()
 for file in sorted((OUT/'dates').glob('*.json.gz')):
  doc=json.loads(gzip.decompress(file.read_bytes()));before=encode(doc);doc.pop('rankingCorrections',None);day=dt.date.fromisoformat(doc['date']);monday=(day-dt.timedelta(days=day.weekday())).isoformat()
  for row in doc['matches']:
   event=doc['events'][row[2]];gender=(row[15] if len(row)>15 else None) or event.get('gender');discipline='doubles' if row[10]=='doubles' else 'singles'
   if '/mix/' in event.get('url','') or 'type=mixed' in event.get('url',''):gender='mixed';row[15]='mixed';event['gender']='mixed'
   snapshot=select(doc['date'],gender,discipline)
   for side,key in enumerate(row[3:5]):
    p=doc['players'][key]
    if p.get('members'):
     for member in p['members']:
      bio=people.get(canonical_profile(member['url']),{})
      if not member.get('country') and bio.get('country'):member['country']=bio['country'];count['filled_country']+=1
      member_gender=people.get(canonical_profile(member['url']),{}).get('gender') or member.get('gender') or (gender if gender in ('men','women') else None)
      verified=rank_for(match_rank_day(doc['date'],row[1] if row[11]=='Thailand' else None,row[12]),member['url'],member_gender,double_publications,official,TODAY.isoformat()) if member_gender else None
      if member_gender:member['gender']=member_gender
      if verified and member.get('url','').startswith(BASE+'/player/'):
       member.update(matchRank=verified['rank'],matchRankDate=verified['date'],matchRankSource=verified['source']);count['verified_doubles_rank_cells']+=1
      else:
       for field in ['matchRank','matchRankDate','matchRankSource']:member.pop(field,None)
    elif snapshot and discipline=='singles' and p.get('url','').startswith(BASE+'/player/'):
     ranked=snapshot['players'].get(canonical_profile(p['url']));ranks=(list(row[13] or [])+[None,None])[:2]
     # Existing match-specific ranks retain priority; fill only missing cells.
     if ranked or snapshot.get('complete'):
      verified=ranked['rank'] if ranked else 0
      if ranks[side]!=verified:
       if ranks[side] is not None:count['corrected_singles_rank_cells']+=1
       else:count['filled_singles_rank_cells']+=1
       ranks[side]=verified;row[13]=ranks
      doc.setdefault('rankingPublications',{})[gender+'-'+discipline]={'date':snapshot['date'],'source':snapshot['source'],'complete':snapshot.get('complete',False)}
     if ranked and not p.get('country') and ranked.get('country'):p['country']=ranked['country'];count['filled_country']+=1
  if encode(doc)!=before:save(file,doc);count['changed_days']+=1
 # Fill history metadata without changing match results or existing recorded ranks.
 for gender,filename,decl,folders in [('men','male-data.js','malePlayers',[(2025,'men/2025/matches'),(2026,'men/2026/matches')]),('women','players.js','players',[(2025,'2025/matches'),(2026,'matches')])]:
  declarations={k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(DIST/filename).read_text())}
  for year,folder in folders:
   roster=declarations[decl+('25' if year==2025 else '')];urls={str(p['id']):canonical_profile(p.get('explorerUrl') or p.get('profileUrl')) for p in roster if str(p.get('explorerUrl') or p.get('profileUrl','')).startswith(BASE+'/player/')}
   for file in (DIST/folder).glob('*.json'):
    bucket=json.loads(file.read_bytes());before=encode(bucket)
    for pid,record in bucket.items():
     monthly_dates=declarations.get(('maleDates25' if year==2025 else 'maleDates') if gender=='men' else ('dates25' if year==2025 else 'monthlyDates'),[])
     monthly=record.get('monthly')
     if isinstance(monthly,list) and pid in urls:
      for i,date in enumerate(monthly_dates):
       if i>=len(monthly) or monthly[i] is not None or not date or date>TODAY.isoformat():continue
       publication=select(date,gender,'singles')
       if not publication or publication['date']!=date:continue
       ranked=publication['players'].get(urls[pid])
       if ranked or publication.get('complete'):monthly[i]=ranked['rank'] if ranked else 0;count['monthly_rank_cells_filled']+=1
     for row in record['rows']:
      day=dt.date.fromisoformat((row[16] if len(row)>16 else None) or row[0]);monday=(day-dt.timedelta(days=day.weekday())).isoformat();snapshot=select(day.isoformat(),gender,'singles')
      if not snapshot:continue
      while len(row)<22:row.append(None)
      own=snapshot['players'].get(canonical_profile(urls.get(pid)));other=snapshot['players'].get(canonical_profile(urls.get(str(row[10]))))
      if row[6] is None and row[12] not in ('unranked','weekly_unranked') and str(row[10]) in urls and (other or snapshot.get('complete')):
       row[6]=other['rank'] if other else None;row[12]='weekly' if other else 'weekly_unranked';row[17]=snapshot['date'];count['history_rank_cells_filled']+=1
      if not row[18] and other and other.get('country'):row[18]=other['country'];count['history_countries_filled']+=1
      if not row[21] and pid in urls and (own or snapshot.get('complete')):row[21]=[own['rank'] if own else 0,snapshot['date'],'weekly' if own else 'weekly_unranked'];count['history_own_rank_cells_filled']+=1
    if encode(bucket)!=before:save(file,bucket)
 catalog_path=(ROOT/'data/profile-catalog.json') if DIST==ROOT/'dist' else OUT/'profile-catalog.json';catalog=json.loads(catalog_path.read_text())
 for old_url,old in list(catalog['players'].items()):
  canonical=old_url.split('?')[0].rstrip('/')+'/'
  if canonical!=old_url:
   target=catalog['players'].setdefault(canonical,{})
   for field,value in old.items():
    if not target.get(field):target[field]=value
   del catalog['players'][old_url]
 for u,p in people.items():
  old=catalog['players'].setdefault(u,{})
  for k,v in p.items():
   if k=='name' and len(old.get('name','').split())>=2 and not re.search(r'\b[A-Z]\.',old.get('name','')):continue
   if not old.get(k) or k=='name' and re.search(r'\b[A-Z]\.',old.get('name','')):old[k]=v
 for profile in catalog['players'].values():
  for member in profile.get('members',[]):
   for key in ['matchRank','matchRankDate','matchRankSource']:member.pop(key,None)
 save(catalog_path,catalog);print(json.dumps(dict(count)),flush=True)
 return dict(count)
def publication_calendar(years):
 publications=collections.defaultdict(set);sources=[];verified=collections.defaultdict(set)
 for path in SNAP.glob('*.json.gz'):
  data=json.loads(gzip.decompress(path.read_bytes()))
  if data.get('complete'):verified[data['gender']+'-'+data['discipline']].add(data['date'])
 for gender in ['men','women']:
  kind='atp-men' if gender=='men' else 'wta-women'
  for discipline in ['singles','doubles']:
   for year in years:
    route=f'/ranking/{kind}/'+(str(year)+'/' if year!=NOW.year else '')
    url=BASE+route+f'?t={discipline}'
    try:
     body=urllib.request.urlopen(url,timeout=18).read();doc=html.fromstring(body);dates=doc.xpath('//select[@name="date"]/option/@value')
     dates=[d for d in dates if re.fullmatch(r'20\d\d-\d\d-\d\d',d) and d.startswith(str(year)) and d<=TODAY.isoformat()]
     if not dates:
      anchors=[d for d in verified.get(gender+'-'+discipline,set()) if d.startswith(str(year))] or [d for key,ds in publications.items() for d in ds if d.startswith(str(year))]
      if anchors:
       url+='&date='+max(anchors);body=urllib.request.urlopen(url,timeout=18).read();doc=html.fromstring(body);dates=[d for d in doc.xpath('//select[@name="date"]/option/@value') if re.fullmatch(r'20\d\d-\d\d-\d\d',d) and d.startswith(str(year)) and d<=TODAY.isoformat()]
     if not dates:raise ValueError('No confirmed publication calendar')
     publications[gender+'-'+discipline].update(dates);sources.append({'url':url,'sha256':hashlib.sha256(body).hexdigest()})
    except Exception as e:sources.append({'url':url,'error':str(e),'retainedVerifiedCachedDates':len([d for d in verified.get(gender+'-'+discipline,set()) if d.startswith(str(year))])})
    publications[gender+'-'+discipline].update(d for d in verified.get(gender+'-'+discipline,set()) if d.startswith(str(year)))
 result={'checkedAt':NOW.isoformat(),'publications':{k:sorted(v) for k,v in publications.items()},'sources':sources};save(SNAP/'index.json',result);return result
def current_week_jobs(snapshot_dir,today):
 """Only missing or incomplete publications for this Bangkok match week."""
 week=(today-dt.timedelta(days=today.weekday())).isoformat()
 jobs=[]
 for gender in ('men','women'):
  for draw in ('singles','doubles'):
   path=snapshot_dir/f'{week}-{gender}-{draw}.json.gz'
   try:data=json.loads(gzip.decompress(path.read_bytes()))
   except (OSError,EOFError,ValueError):data={}
   if valid_complete_publication(data,(week,gender,draw)):
    continue
   jobs.append((week,gender,draw))
 return jobs

def current_week_refresh(now=None,snapshot_dir=SNAP,health_path=OUT/'current-week-ranking-health.json',collector=publication):
 """Bounded optional current-week fetch; never rewrite the historical archive."""
 now=now or dt.datetime.now(ZoneInfo('Asia/Bangkok'))
 today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
 week=(today-dt.timedelta(days=today.weekday())).isoformat()
 jobs=current_week_jobs(snapshot_dir,today)
 try:old=json.loads(health_path.read_text())
 except (OSError,ValueError):old={}
 if not isinstance(old,dict):old={}
 if not jobs:
  if old.get('week')!=week or old.get('status')!='complete':
   save(health_path,{'week':week,'status':'complete','checkedAt':now.isoformat(),'missingPublications':0})
  return
 if old.get('week')==week:
  try:
   previous=dt.datetime.fromisoformat(old['lastAttemptAt'])
   if dt.timedelta(0)<=now-previous<dt.timedelta(hours=6):return
  except (KeyError,TypeError,ValueError):pass
 report={'week':week,'status':'attempted','lastAttemptAt':now.isoformat(),'missingPublications':len(jobs)}
 save(health_path,report)
 deadline=time.monotonic()+65
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  results=list(pool.map(lambda job:collector(job,max_pages=65,deadline=deadline),jobs))
 pending=current_week_jobs(snapshot_dir,today)
 report.update(status='complete' if not pending else 'partial_or_unavailable',
               missingPublications=len(pending),attemptedPublications=len(jobs),
               results=[{'date':job[0],'gender':job[1],'discipline':job[2],
                         'complete':result.get('complete') is True,
                         'verifiedPages':len(result.get('pageProofs',[]))}
                        for job,result in zip(jobs,results)])
 save(health_path,report)
 print('Current week ranking',json.dumps(report),flush=True)

def historical_snapshot_inventory(index,snapshot_dir,today):
 """Measure validated local snapshots, not the published chart archive."""
 inventory={}
 for gender in ('men','women'):
  for draw in ('singles','doubles'):
   key=gender+'-'+draw;pending=[];expected=0
   dates=sorted({d for d in index.get('publications',{}).get(key,[]) if isinstance(d,str)},reverse=True)
   for day in dates:
    if not isinstance(day,str) or not re.fullmatch(r'20\d\d-\d\d-\d\d',day):continue
    try:date=dt.date.fromisoformat(day)
    except ValueError:continue
    if date>today:continue
    expected+=1
    job=(day,gender,draw)
    try:data=json.loads(gzip.decompress((snapshot_dir/f'{day}-{gender}-{draw}.json.gz').read_bytes()))
    except (OSError,EOFError,ValueError):data={}
    if not valid_complete_publication(data,job):pending.append(job)
   complete=expected-len(pending)
   inventory[key]={'expected':expected,'complete':complete,'missing':len(pending),'coveragePct':round(100*complete/expected,2) if expected else None,'neededFor90':max(0,(9*expected+9)//10-complete) if expected else None,'pending':pending}
 return inventory

def snapshot_coverage(inventory):
 categories={k:{field:value for field,value in row.items() if field!='pending'} for k,row in inventory.items()}
 expected=sum(r['expected'] for r in categories.values());complete=sum(r['complete'] for r in categories.values())
 return {'basis':'valid local TennisExplorer snapshots against recorded calendar; not chart archive coverage','categories':categories,'expected':expected,'complete':complete,'missing':expected-complete,'coveragePct':round(100*complete/expected,2) if expected else None,'neededFor90PerCategory':sum(r['neededFor90'] or 0 for r in categories.values()) if expected else None}

def historical_gap_jobs(index,snapshot_dir,today,limit=8,previous=None,inventory=None):
 """Select missing publication dates fairly across the four lists."""
 if not 1<=limit<=32:raise ValueError('limit must be 1..32')
 inventory=historical_snapshot_inventory(index,snapshot_dir,today) if inventory is None else inventory
 attempted={tuple(r['job']) for r in (previous or {}).get('results',[]) if isinstance(r,dict) and isinstance(r.get('job'),list) and len(r['job'])==3 and all(isinstance(v,str) for v in r['job'])}
 queues=[collections.deque(sorted(r['pending'],key=lambda j:j in attempted)) for r in inventory.values()]
 jobs=[]
 while len(jobs)<limit and any(queues):
  for queue in queues:
   if queue and len(jobs)<limit:jobs.append(queue.popleft())
 return jobs

def historical_gap_refresh(limit=8,execute=False):
 """Explicit bounded recovery only; do not apply results to match history."""
 index=json.loads((SNAP/'index.json').read_text())
 try:previous=json.loads((OUT/'historical-gap-recovery.json').read_text())
 except (OSError,ValueError):previous={}
 if not isinstance(previous,dict):previous={}
 inventory=historical_snapshot_inventory(index,SNAP,TODAY)
 before=snapshot_coverage(inventory)
 jobs=historical_gap_jobs(index,SNAP,TODAY,limit,previous,inventory)
 print(json.dumps({'mode':'collect' if execute else 'plan','jobs':jobs,'snapshotCoverage':before},ensure_ascii=False),flush=True)
 if not execute:return
 deadline=time.monotonic()+180
 results=[]
 for job in jobs:
  if time.monotonic()>=deadline:break
  result=publication(job,max_pages=100,deadline=min(deadline,time.monotonic()+max(1,180/len(jobs))))
  results.append({'job':job,'complete':valid_complete_publication(result,job),'error':result.get('error')})
 after=snapshot_coverage(historical_snapshot_inventory(index,SNAP,TODAY))
 report={'checkedAt':NOW.isoformat(),'planned':len(jobs),'attempted':len(results),'complete':sum(r['complete'] for r in results),'results':results,'before':before,'after':after,'netCompleteChange':after['complete']-before['complete']}
 save(OUT/'historical-gap-recovery.json',report)
 print(json.dumps(report,ensure_ascii=False),flush=True)

def refresh():
 dates=sorted({file.name[:10] for file in (OUT/'dates').glob('*.json.gz')});weeks=sorted({(dt.date.fromisoformat(day)-dt.timedelta(days=dt.date.fromisoformat(day).weekday())).isoformat() for day in dates if day<=TODAY.isoformat()},reverse=True)
 if '--recent' in sys.argv:weeks=weeks[:2]
 calendar=publication_calendar(sorted({int(d[:4]) for d in dates}))
 jobs=set()
 for day in dates:
  for g in ['men','women']:
   for kind in ['singles','doubles']:
    publication_date=max((d for d in calendar['publications'].get(g+'-'+kind,[]) if d<=min(day,TODAY.isoformat())),default=None)
    if publication_date:jobs.add((publication_date,g,kind))
 jobs=sorted(jobs,reverse=True)
 if '--retry-failed' in sys.argv:
  prior=json.loads((OUT/'ranking-coverage.json').read_text());jobs=[(r['date'],r['gender'],r['discipline']) for r in prior['unavailable']]
 failures=[];done=0
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  for result in pool.map(publication,jobs):
   done+=1
   if not result.get('complete'):failures.append(result)
   if done%4==0:print('Ranking publications',done,'/',len(jobs),'unavailable',len(failures),flush=True)
 total=prior['requestedPublications'] if '--retry-failed' in sys.argv else len(jobs)
 save(OUT/'ranking-coverage.json',{'checkedAt':NOW.isoformat(),'calendarFailures':[source for source in calendar['sources'] if source.get('error')],'attemptedThisRun':len(jobs),'requestedPublications':total,'completePublications':total-len(failures),'unavailable':[{k:v for k,v in r.items() if k not in ('players','pageProofs')} for r in failures]});apply()
if __name__=='__main__':
 if '--historical-gaps' in sys.argv:
  at=sys.argv.index('--limit') if '--limit' in sys.argv else -1
  historical_gap_refresh(int(sys.argv[at+1]) if at>=0 else 8,'--collect' in sys.argv)
 elif '--current-week-only' in sys.argv:current_week_refresh()
 elif '--apply-only' in sys.argv:apply()
 else:refresh()
