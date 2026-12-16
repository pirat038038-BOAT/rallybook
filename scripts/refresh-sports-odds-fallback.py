"""Expand daily winner odds from verified public source catalogues with durable bindings."""
import argparse,concurrent.futures,datetime as dt,pathlib,runpy,time,json,re,urllib.parse
from lxml import etree
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];C=runpy.run_path(str(ROOT/'scripts/refresh-sports-context.py'));G=runpy.run_path(str(ROOT/'scripts/goldedge-sports.py'));TZ=ZoneInfo('Asia/Bangkok')
def fair_jobs(jobs,limit,key):
 # Round-robin sport lanes; a large football catalogue cannot consume every slot.
 lanes={}
 for job in sorted(set(jobs),key=lambda j:(key(j),j)):
  lanes.setdefault(job[0],[]).append(job)
 order=sorted(lanes,key=lambda sport:(key(lanes[sport][0]),sport))
 out=[]
 while order and len(out)<limit:
  remaining=[]
  for sport in order:
   if len(out)>=limit:break
   out.append(lanes[sport].pop(0))
   if lanes[sport]:remaining.append(sport)
  order=remaining
 return out

def select_jobs(league_jobs,event_jobs,current_known,slots,age,relevance):
 event_jobs=set(event_jobs);league_jobs=set(league_jobs)-event_jobs
 event_slots=min(len(event_jobs),max(0,slots)//2)
 league_slots=max(0,slots)-event_slots
 # A bounded priority lane and oldest-attempt lane protect both recovery and rotation.
 target=[j for j in league_jobs if relevance(j)>0]
 priority=fair_jobs(target,league_slots//2,lambda j:(-relevance(j),age(j)))
 chosen=set(priority)
 rotation=fair_jobs([j for j in league_jobs if j not in chosen],league_slots-len(priority),age)
 events=fair_jobs(event_jobs,event_slots,lambda j:(-relevance(j),j not in current_known,age(j)))
 remaining=max(0,slots)-len(events)-len(priority)-len(rotation)
 extra=fair_jobs([j for j in event_jobs if j not in set(events)],remaining,lambda j:(-relevance(j),j not in current_known,age(j)))
 # Interleave discovery and detail lanes so a time cutoff cannot consume only detail pages.
 lanes=[priority,events,rotation,extra];out=[]
 while any(lanes):
  for lane in lanes:
   if lane:out.append(lane.pop(0))
 return out

def basketball_active(row,now):
 # Invalid or elapsed scheduled fixtures need identity/status review,
 # not another price request. Do not count them as recovered prices.
 if not isinstance(row,dict) or row.get('status') not in ('scheduled','live') or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False or row.get('discipline')=='ebasketball':return False
 if not isinstance(row.get('id'),str) or not row['id'].strip():return False
 ids=[str(row.get(k)).strip().lower() for k in ('aId','bId')]
 if ids[0]==ids[1] or any(v in ('','none','null','0','-1','-2','unknown','undefined') for v in ids):return False
 try:
  kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
  if kickoff.tzinfo is None or kickoff.astimezone(TZ).date().isoformat()!=row.get('date'):return False
  if row['status']=='scheduled':return kickoff>now
  return kickoff<=now and now-kickoff<=dt.timedelta(hours=4)
 except (KeyError,AttributeError,TypeError,ValueError):return False

def football_active(row,now):
 # Count only canonical, uniquely identifiable active football fixtures.
 if not isinstance(row,dict) or row.get('status') not in ('scheduled','live') or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return False
 if not isinstance(row.get('id'),str) or '-football-' not in row['id']:return False
 ids=[str(row.get(k)).strip().casefold() for k in ('aId','bId')]
 if ids[0]==ids[1] or any(v in ('','none','null','0','-1','-2','unknown','undefined') for v in ids):return False
 names=[str(row.get(k) or '').strip().casefold() for k in ('a','b')]
 if names[0]==names[1] or any(v in ('','tbd','tba','unknown','to be determined','to be announced') for v in names):return False
 try:
  kick=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
  if kick.utcoffset() is None or kick.astimezone(TZ).date().isoformat()!=row.get('date'):return False
  return kick>now if row['status']=='scheduled' else dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4)
 except (KeyError,AttributeError,TypeError,ValueError):return False

def active_gap_map(rows,sport,now):
 if sport=='football':
  from collections import Counter
  ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
  return {r['id']:winner_gap(r,sport,now) for r in rows if football_active(r,now) and ids[r['id']]==1}

 if sport!='basketball':
  return {r['id']:winner_gap(r,sport,now) for r in rows if str(r.get('status') or '').strip().lower() in ('scheduled','live')}
 from collections import Counter
 ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
 return {r['id']:winner_gap(r,sport,now) for r in rows if basketball_active(r,now) and ids[r['id']]==1}

def winner_gap(row,sport,now):
 # The priority is a recovery hint, not an assertion that a provider offers odds.
 # Only explicitly active fixtures consume the gap-priority lane.
 if str(row.get('status') or '').strip().lower() not in ('scheduled','live'):return 0
 # Keep fallback and exact-event recovery priorities consistent. A stale,
 # anonymous, wrong-phase or conflicting quote must not suppress retries.
 if sport=='basketball':
  if not basketball_active(row,now):return 0
  # Measure the actual selectable pair, not anonymous or incompatible offers.
  probe=dict(row)
  C['C']['basketball_select_active'](probe,now)
  q=probe.get('priceInfo')
  if not q:return 2
  stamp=dt.datetime.fromisoformat(q['checkedAt'].replace('Z','+00:00'))
  return 0 if (now-stamp).total_seconds()<=3600 else 1
 if sport=='volleyball':return C['P']['winner_coverage_gap'](row,sport,now)
 football=sport=='football'
 if football:
  if not football_active(row,now):return 0
  if row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return 0
  try:
   kickoff=dt.datetime.fromisoformat(row.get('start','').replace('Z','+00:00'))
   if kickoff.tzinfo is None:return 0
  except (AttributeError,TypeError,ValueError):return 0
  status=row['status'].strip().lower()
  # Status/clock disagreements need fixture verification, not price requests.
  if (status=='scheduled' and kickoff<=now) or (status=='live' and (kickoff>now or now-kickoff>dt.timedelta(hours=4))):return 0
 offers=list(row.get('priceQuotes') or []) if isinstance(row.get('priceQuotes'),list) else []
 if isinstance(row.get('priceInfo'),dict):offers.append(row['priceInfo'])
 if football:
  # A valid archived offer does not mean the selected daily A/X/B cells
  # are complete. Prioritize the visible selected triplet only.
  selected=row.get('priceInfo')
  offers=[selected] if isinstance(selected,dict) else []
 def valid_price(v):return type(v) in (int,float) and 1<v<100000
 def book(v):return v.strip().casefold() if isinstance(v,str) and v.strip() and v.strip().casefold() not in ('ไม่ระบุ bookmaker','unknown','not disclosed','not_disclosed','n/a','-') else None
 has_old=False
 for q in offers:
  if not isinstance(q,dict) or q.get('market')!='match_winner' or q.get('identityVerified') is False or q.get('sameBookmaker') is False:continue
  if any(str(q.get(k) or '').strip().lower() in ('open','opening','previous','close','closing','final') for k in ('phase','stage')):continue
  sides=q.get('sides') or []
  if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(x,dict) and valid_price(x.get('price')) for x in sides):continue
  name=book(sides[0].get('bookmaker'))
  if not name or book(sides[1].get('bookmaker'))!=name:continue
  if sport=='football' and (not valid_price(q.get('draw')) or book(q.get('drawBookmaker'))!=name):continue
  if str(q.get('observationBasis') or '').strip().lower()=='last_price_change':continue
  try:
   t=dt.datetime.fromisoformat(q.get('checkedAt','').replace('Z','+00:00'))
   if t.tzinfo is None or t>now:continue
  except (AttributeError,TypeError,ValueError):continue
  if football:
   if q.get('identityVerified') is not True or q.get('sameBookmaker') is not True or q.get('sourceConflicts') or row.get('prices')!=[x['price'] for x in sides]:continue
   if name in ('none','null','undefined','tbd','—','ไม่ระบุ','ไม่มีข้อมูล'):continue
   phase=str(q.get('phase') or '').strip().lower()
   stage=str(q.get('stage') or '').strip().lower()
   markers={phase,stage}
   live=bool(markers&{'live','inplay','in_play'}) or q.get('inPlay') is True
   pre=bool(markers&{'prematch','pre_match','pregame','pre_game'}) or q.get('inPlay') is False
   if live==pre or (status=='live')!=live or (live and t<kickoff) or (pre and t>=kickoff):continue
   if q.get('period') not in (None,'','match' if pre else 'match-inplay'):continue
   if q.get('conflict'):continue
   binding=q.get('rowBinding')
   if binding is not None and (not isinstance(binding,dict) or any(binding.get(k)!=row.get(k) for k in ('id','aId','bId','start'))):continue
  has_old=True
  if (now-t).total_seconds()<=3600:return 0
 # Both missing and stale fixtures need another look; missing gets first priority.
 return 1 if has_old else 2

def recover_selected_football(row,now):
 # A newer incomplete offer can displace a valid triplet in the generic
 # selector. Restore only a fresh, independently bound full observation.
 if not football_active(row,now) or winner_gap(row,'football',now)==0:return False
 offers=row.get('priceQuotes')
 if not isinstance(offers,list):return False
 groups={}
 for q in offers:
  if not isinstance(q,dict) or q.get('observationBasis') not in ('market_polled_at','provider_snapshot_update'):continue
  binding=q.get('rowBinding')
  keys=('id','provider','aId','bId','start')
  if not isinstance(binding,dict) or set(binding)!=set(keys) or any(binding[k]!=row.get(k) for k in keys):continue
  if not isinstance(q.get('source'),str) or not q['source'].startswith('https://') or not isinstance(q.get('provider'),str) or not q['provider'].strip():continue
  sides=q.get('sides')
  if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(s,dict) for s in sides):continue
  prices=[s.get('price') for s in sides]
  probe={**row,'priceInfo':q,'prices':prices}
  if winner_gap(probe,'football',now)!=0:continue
  t=dt.datetime.fromisoformat(q['checkedAt'].replace('Z','+00:00'))
  book=sides[0]['bookmaker'].strip().casefold()
  key=(t,q['provider'],book)
  groups.setdefault(key,[]).append((tuple(prices+[q['draw']]),q))
 candidates=[]
 for key,observations in groups.items():
  if len({v for v,_ in observations})!=1:continue
  candidates.append((key,observations[0][1]))
 if not candidates:return False
 _,best=max(candidates,key=lambda item:item[0])
 row['priceInfo']=best
 row['prices']=[s['price'] for s in best['sides']]
 return True

def football_forward_gap_rows(rows,now):
 days={(now.astimezone(TZ).date()+dt.timedelta(days=i)).isoformat() for i in (1,2)}
 forward=[r for r in rows if isinstance(r,dict) and r.get('date') in days and r.get('status')=='scheduled']
 gaps=active_gap_map(forward,'football',now)
 return [(r,gaps[r['id']]) for r in forward if gaps.get(r.get('id'),0)>0]

def football_daily_gap_maps(rows,now,days):
 return {day:active_gap_map([r for r in rows if isinstance(r,dict) and r.get('date')==day],'football',now) for day in days}

def basketball_forward_gap_rows(rows,now):
 # Tomorrow and the following day are eligible only for verified future fixtures.
 # Never allocate priority to an ambiguous or already-started schedule.
 from collections import Counter
 local=now.astimezone(TZ).date()
 days={(local+dt.timedelta(days=i)).isoformat() for i in (1,2)}
 counts=Counter(str(r.get('id')) for r in rows if isinstance(r,dict))
 result=[]
 for row in rows:
  if not isinstance(row,dict) or row.get('date') not in days or row.get('status')!='scheduled' or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False:continue
  if not isinstance(row.get('id'),str) or not row['id'].strip() or counts[row['id']]!=1:continue
  ids=[str(row.get(k)) for k in ('aId','bId')]
  if ids[0]==ids[1] or any(v.strip().lower() in ('','none','null','0','-1','-2','unknown','undefined') for v in ids):continue
  try:
   t=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
   if t.tzinfo is None or t<=now or t.astimezone(TZ).date().isoformat()!=row['date']:continue
  except (KeyError,TypeError,ValueError,AttributeError):continue
  gap=winner_gap(row,'basketball',now)
  if gap:result.append((row,gap))
 return result

def basketball_daily_gap_maps(rows,now,days):
 return {day:active_gap_map([r for r in rows if r.get('date')==day],'basketball',now) for day in days}

def recovery_metrics(before,after):
 # Only comparable IDs are counted; missing/stale are distinct from fresh.
 ids=set(before)&set(after)
 return {'comparableMatches':len(ids),
  'missingBefore':sum(before[i]==2 for i in ids),'staleBefore':sum(before[i]==1 for i in ids),
  'missingAfter':sum(after[i]==2 for i in ids),'staleAfter':sum(after[i]==1 for i in ids),
  'missingToFresh':sum(before[i]==2 and after[i]==0 for i in ids),
  'staleToFresh':sum(before[i]==1 and after[i]==0 for i in ids),
  'freshToGap':sum(before[i]==0 and after[i]>0 for i in ids),
  'notComparableBefore':len(set(before)-ids),'notComparableAfter':len(set(after)-ids)}

def blocked_status(error):
 # Respect access denial and rate limiting; never try another URL on the same host.
 m=re.search(r'HTTP Error (403|429)\b',str(error))
 return int(m.group(1)) if m else 429 if 'Retry-After is active' in str(error) else None

def cooldown_active(state,now):
 try:
  until=dt.datetime.fromisoformat(state.get('until',''))
  return until.tzinfo is not None and until>now
 except (AttributeError,TypeError,ValueError):return False

def set_cooldown(state,code,now):
 if code not in (403,429):return
 # Access denial requires a longer pause; existing Retry-After handling also remains.
 until=now+dt.timedelta(hours=24 if code==403 else 1)
 if cooldown_active(state,now) and dt.datetime.fromisoformat(state['until'])>=until:return
 state.update(status='cooldown',httpStatus=code,until=until.isoformat())

def refresh(seconds=80,pages=128):
 started=time.monotonic();today=dt.datetime.now(TZ).date().isoformat();state=C['C']['read_state']();source=state.setdefault('goldedge',{'pages':{},'leagues':[]});docs={};rows={s:[]for s in G['SPORTS']};events={};errors=[]
 for key,saved in source.get('events',{}).items():
  sport=saved['event'].get('sport')
  if sport in rows:events[(sport,saved['event']['id'])]=(saved['event'],saved['checkedAt'])
 cooldown=source.setdefault('cooldown',{});deferred=0
 attempted=0;attempted_by_sport={s:0 for s in rows};successful_by_sport={s:0 for s in rows}
 for sport in rows:
  for path in (ROOT/'dist/sports-daily'/sport).glob('*.gz'):
   doc=C['read'](path);docs[(sport,doc['date'])]=(path,doc);rows[sport].extend(doc['matches'])
 seed=[(s,G['BASE']+'/odds/'+s)for s in sorted(rows)]
 for url in C['read'](ROOT/'data/sports-odds-priority-leagues.json'):
  sport=url.split('/odds/',1)[-1].split('/',1)[0]
  if sport in rows and re.fullmatch(r'https://www\.goldedge\.net/odds/'+sport+r'/[a-z0-9-]+/[a-z0-9-]+',url):seed.append((sport,url))
 # Bound board/detail page jobs including seeds. Catalogue checks are tracked separately.
 seed=fair_jobs(seed,max(0,pages),lambda j:(j[1]!=G['BASE']+'/odds/'+j[0],j[1]))
 catalogue_attempts=0
 # Complete public competition directories, rather than only the few leagues on the home page.
 for sport in rows:
  url=G['BASE']+'/sitemaps/'+sport+'-competitions.xml'
  if cooldown_active(cooldown,dt.datetime.now(TZ)) or time.monotonic()-started>seconds or pages<=0:continue
  catalogue_attempts+=1
  try:
   body,stamp=C['fetch'](url,86400);tree=etree.fromstring(body,etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False));links=[]
   for value in tree.xpath('//*[local-name()="loc"]/text()'):
    parsed=urllib.parse.urlparse(value)
    if parsed.scheme=='https' and parsed.netloc=='www.goldedge.net' and re.fullmatch('/odds/'+sport+r'/[a-z0-9-]+/[a-z0-9-]+',parsed.path):links.append(value)
   for link in links:
    if link not in source['leagues']:source['leagues'].append(link)
   source.setdefault('catalogues',{})[sport]={'source':url,'checkedAt':stamp,'leagues':len(links)}
  except Exception as e:
   errors.append({'source':url,'error':str(e)});set_cooldown(cooldown,blocked_status(e),dt.datetime.now(TZ))
 def get(job):
  sport,url=job
  try:
   if time.monotonic()-started>seconds:raise TimeoutError('Source catalogue deferred by time budget')
   body,stamp=C['fetch'](url,900);found,leagues=G['extract'](body,sport);return job,found,leagues,stamp,None
  except Exception as e:return job,[],[],None,str(e)
 def process(results):
  nonlocal attempted
  for (sport,url),found,leagues,stamp,error in results:
   if error and 'budget' in error.lower():errors.append({'source':url,'error':error});continue
   attempted+=1;attempted_by_sport[sport]+=1;record=source['pages'].setdefault(url,{});record['lastAttemptAt']=dt.datetime.now(TZ).isoformat();record['status']='failed'if error else 'ok'
   if error:
    errors.append({'source':url,'error':error});record['error']=error;set_cooldown(cooldown,blocked_status(error),dt.datetime.now(TZ));continue
   successful_by_sport[sport]+=1;record.update(checkedAt=stamp,events=len(found));record.pop('error',None)
   for link in leagues:
    if link not in source['leagues']:source['leagues'].append(link)
   for event in found:
    key=(sport,event['id']);old=events.get(key)
    if old and dt.datetime.fromisoformat(old[1])>dt.datetime.fromisoformat(stamp):continue
    events[key]=(event,stamp);source.setdefault('events',{})[sport+'|'+str(event['id'])]={'event':event,'checkedAt':stamp}
 def dispatch(queue):
  nonlocal deferred
  # Submit bounded batches instead of queuing the entire catalogue before detecting denial.
  with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:
   for i in range(0,len(queue),4):
    if cooldown_active(cooldown,dt.datetime.now(TZ)) or time.monotonic()-started>seconds:
     deferred+=len(queue)-i;break
    process(pool.map(get,queue[i:i+4]))
 dispatch(seed)
 jobs=[]
 for url in source['leagues']:
  sport=url.split('/odds/',1)[-1].split('/',1)[0]
  if sport in rows and (sport,url)not in seed:jobs.append((sport,url))
 age=lambda j:source['pages'].get(j[1],{}).get('lastAttemptAt')or source['pages'].get(j[1],{}).get('checkedAt','')
 # Today's fixtures and bounded football/basketball forward gaps guide priority.
 current={sport:[r for r in rs if r.get('date')==today] for sport,rs in rows.items()}
 priority_now=dt.datetime.now(TZ)
 gaps={sport:active_gap_map(rs,sport,priority_now) for sport,rs in current.items()}
 basketball_days=[(dt.date.fromisoformat(today)+dt.timedelta(days=n)).isoformat() for n in range(3)]
 basketball_before=basketball_daily_gap_maps(rows.get('basketball',[]),priority_now,basketball_days)
 forward=basketball_forward_gap_rows(rows.get('basketball',[]),priority_now)
 forward_ids={r['id']:gap for r,gap in forward}
 football_before=football_daily_gap_maps(rows.get('football',[]),priority_now,basketball_days)
 football_forward=football_forward_gap_rows(rows.get('football',[]),priority_now)
 football_forward_ids={r['id']:gap for r,gap in football_forward}
 def relevance(job):
  sport,url=job;parts=url.split('/');country=G['country'](parts[-2]);league=G['C']['league'](parts[-1]);score=0
  for row in current[sport]:
   gap=gaps[sport].get(row['id'],0)
   if not gap or G['country'](row.get('country',''))!=country:continue
   target=G['C']['league'](row.get('competition',''))
   if league and target and (league in target or target in league):score+=gap*(3 if sport=='basketball' else 1)
  if sport in ('basketball','football'):
   for row,gap in (forward if sport=='basketball' else football_forward):
    target=G['C']['league'](row.get('competition',''))
    if G['country'](row.get('country',''))==country and league and target and (league in target or target in league):score+=gap
  return score
 scores={j:relevance(j) for j in jobs}
 known=set();current_known=set()
 for sport in rows:
  for row in rows[sport]:
   for q in row.get('priceQuotes',[]):
    if q.get('provider')=='GoldEdge'and q.get('source'):
     job=(sport,q['source']);known.add(job)
     if row.get('date')==today:
      current_known.add(job);scores[job]=max(scores.get(job,0),gaps[sport].get(row['id'],0)*(3 if sport=='basketball' else 1))
     elif sport=='basketball' and row['id'] in forward_ids:
      scores[job]=max(scores.get(job,0),forward_ids[row['id']])
     elif sport=='football' and row['id'] in football_forward_ids:
      scores[job]=max(scores.get(job,0),football_forward_ids[row['id']])
 slots=max(0,pages-len(seed))
 jobs=select_jobs(jobs,known-set(seed),current_known,slots,age,lambda j:scores.get(j,0))
 dispatch(jobs)
 indices={s:G['index_rows'](rs)for s,rs in rows.items()};matched={s:0 for s in rows};quotes=0;corrections=0
 for (sport,event_id),(event,stamp)in events.items():
  try:match=G['associate'](event,rows[sport],indices[sport])
  except (ValueError,TypeError,KeyError)as e:errors.append({'source':G['BASE']+event.get('path',''),'error':str(e)});continue
  if not match:continue
  row,reverse,proof=match;fresh=G['quotes'](event,row,reverse,proof,stamp)
  if not fresh:continue
  row['priceQuotes']=row.get('priceQuotes',[])+fresh;state.setdefault('offers',{})[row['id']]=[q for q in state['offers'].get(row['id'],[])if q.get('provider')!='GoldEdge']+fresh;state.setdefault('marketChecks',{})[row['id']]={'status':'ok','source':fresh[0]['source'],'checkedAt':stamp};matched[sport]+=1;quotes+=len(fresh)
  if sport=='football'and event['countrySlug']=='mexico'and event['leagueSlug']=='liga-tdp'and proof['finalScoreVerified']:
   state.setdefault('eventMetadata',{})[row['id']]={'rowBinding':fresh[0]['rowBinding'],'competition':'Liga TDP','source':fresh[0]['source'],'checkedAt':stamp};corrections+=1
 C['save'](C['C']['STATE'],state)
 coverage={};daily={};football_selected_recovered=0
 for (sport,day),(path,doc)in docs.items():
  eligible_recovery=active_gap_map(doc['matches'],'football',dt.datetime.now(TZ)) if sport=='football' and day in basketball_days else {}
  for row in doc['matches']:
   C['C']['apply'](row,state,sport)
   if row.get('id') in eligible_recovery and recover_selected_football(row,dt.datetime.now(TZ)):
    football_selected_recovered+=1
  actual=[r['priceInfo']['checkedAt']for r in doc['matches']if r.get('priceInfo',{}).get('checkedAt')]
  if doc.get('enrichedAt'):actual.append(doc['enrichedAt'])
  if actual:doc['enrichedAt']=max(actual,key=lambda s:dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp())
  doc['fallbackOddsAttemptedAt']=dt.datetime.now(TZ).isoformat();C['save'](path,doc)
  counts={'matches':len(doc['matches']),'rankedSides':sum(sum(bool(s and s.get('rank')is not None)for s in r.get('standings',[]))for r in doc['matches']),'pricedMatches':sum(bool(r.get('priceInfo'))for r in doc['matches'])}
  total=coverage.setdefault(sport,{k:0 for k in counts})
  for key in counts:total[key]+=counts[key]
  daily.setdefault(sport,{})[day]={**counts,'sourceUpdatedAt':doc['attemptedAt'],'enrichedAt':doc.get('enrichedAt')}
 measured_at=dt.datetime.now(TZ)
 after={sport:active_gap_map(rs,sport,measured_at) for sport,rs in current.items()}
 recovery={sport:recovery_metrics(gaps[sport],after[sport]) for sport in rows}
 basketball_after=basketball_daily_gap_maps(rows.get('basketball',[]),measured_at,basketball_days)
 basketball_recovery=[]
 for day in basketball_days:
  a,b=basketball_before[day],basketball_after[day]
  basketball_recovery.append({'date':day,'beforeEligible':len(a),'afterEligible':len(b),'beforeFresh':sum(v==0 for v in a.values()),'afterFresh':sum(v==0 for v in b.values()),'afterMissing':sum(v==2 for v in b.values()),'afterStale':sum(v==1 for v in b.values()),'afterFreshPct':round(100*sum(v==0 for v in b.values())/len(b),2) if b else None,'pairsTo90':max(0,(9*len(b)+9)//10-sum(v==0 for v in b.values())) if b else None,**recovery_metrics(a,b)})
 football_after=football_daily_gap_maps(rows.get('football',[]),measured_at,basketball_days)
 football_recovery=[]
 for day in basketball_days:
  a,b=football_before[day],football_after[day]
  fresh=sum(v==0 for v in b.values())
  football_recovery.append({'date':day,'beforeEligible':len(a),'afterEligible':len(b),'beforeFresh':sum(v==0 for v in a.values()),'afterFresh':fresh,'afterMissing':sum(v==2 for v in b.values()),'afterStale':sum(v==1 for v in b.values()),'afterFreshPct':round(100*fresh/len(b),2) if b else None,'tripletsTo90':max(0,(9*len(b)+9)//10-fresh) if b else None,**recovery_metrics(a,b)})
 report={'footballSelectedTripletsRecovered':football_selected_recovered,'footballForwardGapFixtures':len(football_forward),'footballDailyRecovery':football_recovery,'checkedAt':measured_at.isoformat(),'recoveryBaselineAt':priority_now.isoformat(),'recoveryMeasuredAt':measured_at.isoformat(),'activeWinnerRecovery':recovery,'boardPageBudget':max(0,pages),'deferredPagesThisRun':deferred,'providerCooldown':dict(cooldown) if cooldown_active(cooldown,measured_at) else None,'catalogueChecksThisRun':catalogue_attempts,'attemptedPagesBySport':attempted_by_sport,'successfulPagesBySport':successful_by_sport,'pages':len(source['pages']),'sourceEvents':len(events),'matched':matched,'bookmakerQuotes':quotes,'leagueCorrections':corrections,'catalogues':source.get('catalogues',{}),'queuedLeagues':len(source['leagues']),'attemptedPagesThisRun':attempted,'plannedPagesBySport':{sport:sum(j[0]==sport for j in seed+jobs) for sport in rows},'priorityMode':'today_active_plus_football_basketball_next_two_days_fair_sport_rotation','basketballForwardGapFixtures':len(forward),'basketballDailyRecovery':basketball_recovery,'activeWinnerGaps':{sport:{'missing':sum(v==2 for v in g.values()),'stale':sum(v==1 for v in g.values())} for sport,g in gaps.items()},'archivedEvents':len(source.get('events',{})),'errors':errors};C['save'](ROOT/'dist/sports-daily/fallback-odds-health.json',report)
 healthpath=ROOT/'dist/sports-daily/enrichment-health.json'
 if healthpath.exists():
  health=C['read'](healthpath);health['coverage'].update(coverage);health.setdefault('dates',{}).update(daily);health['fallbackOdds']={k:report[k]for k in ['checkedAt','matched','bookmakerQuotes']};C['save'](healthpath,health)
 print(json.dumps(report,ensure_ascii=False),flush=True);return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=80);p.add_argument('--pages',type=int,default=128);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.seconds,a.pages)
  else:print('Skipped: another sports writer is active')
