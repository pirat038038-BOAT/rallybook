"""Build badminton tournament calendar and measurable archive quality (no global coverage claim)."""
import collections,datetime as dt,math,re
def valid_price(v):
 return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>1
def priced(r):
 p=r.get('prices');info=r.get('priceInfo')
 return isinstance(p,list) and len(p)==2 and all(valid_price(v)for v in p) and isinstance(info,dict) and bool(info.get('source')) and bool(info.get('checkedAt')) and not r.get('sourceConflicts')
def timestamp(value):
 try:
  t=dt.datetime.fromisoformat(str(value).replace('Z','+00:00'))
  return t if t.tzinfo is not None else None
 except (TypeError,ValueError):return None
def bookmaker_key(v):
 if not isinstance(v,str):return None
 name=' '.join(v.split()).casefold()
 placeholder=' '.join(re.sub(r'[_\-–—]+',' ',name).split())
 if not placeholder or placeholder in ('unknown','n/a','na','n.a.','not disclosed','none','null','tbd','tba','not available','no data','ไม่ระบุ bookmaker','ไม่ระบุ','ไม่มีข้อมูล'):return None
 return name
def quote_state(q,now):
 if not isinstance(q,dict):return 'missing'
 sides=q.get('sides')
 if q.get('market')!='match_winner':return 'missing'
 if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(x,dict) and valid_price(x.get('price'))for x in sides):return 'missing'
 if not q.get('source') or q.get('identityVerified') is not True or q.get('sameBookmaker') is False or q.get('sourceConflicts') or q.get('conflict'):return 'unverified'
 if not bookmaker_key(sides[0].get('bookmaker')) or bookmaker_key(sides[0].get('bookmaker'))!=bookmaker_key(sides[1].get('bookmaker')):return 'unverified'
 norm=lambda v:re.sub(r'[\s_-]+','_',str(v or '').strip().casefold())
 if {norm(q.get(k)) for k in ('phase','stage')} & {'open','opening','previous','close','closing','final','historical','history'} or norm(q.get('observationBasis')) in ('last_price_change','historical','history'):return 'unverified'
 checked=timestamp(q.get('checkedAt'))
 if not checked or not now or checked>now:return 'unverified'
 return 'fresh' if (now-checked).total_seconds()<=3600 else 'stale'
def phase_compatible(r,q):
 # Use the same stage vocabulary as the archived market audit. Unknown
 # legacy stages can be scheduled evidence, but never prove a live quote.
 def norm(v):return str(v or '').strip().lower().replace('-','_').replace(' ','_')
 phases={norm(q.get(k)) for k in ('phase','stage')}
 live=bool(phases & {'live','inplay','in_play'}) or q.get('inPlay') is True
 pre=bool(phases & {'prematch','pre_match','pre_game','pregame'}) or q.get('inPlay') is False
 if live and pre:return False
 return not ((r.get('status')=='live' and not live) or (r.get('status')=='scheduled' and live))
def row_binding_matches(r,q):
 # Direct archive bridges use four fields; the Scores24 cross-source
 # board collector also includes the canonical provider. Validate both
 # exact schemas, including the provider whenever supplied.
 if 'rowBinding' not in q:return True
 b=q['rowBinding']
 if not isinstance(b,dict):return False
 keys=('id','aId','bId','start')
 if set(b) not in (set(keys),set(keys)|{'provider'}):return False
 return all(isinstance(r.get(k),str) and bool(r[k].strip()) and b[k]==r[k] for k in b)
def selected_quote_state(r,now):
 p=r.get('prices');q=r.get('priceInfo')
 if not isinstance(p,list) or len(p)!=2 or not all(valid_price(v)for v in p):return 'missing'
 if not isinstance(q,dict):return 'unverified'
 sides=q.get('sides')
 if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(x,dict) and valid_price(x.get('price'))for x in sides):return 'unverified'
 if [x['price']for x in sides]!=p:return 'unverified'
 if not row_binding_matches(r,q):return 'unverified'
 state=quote_state(q,now)
 if not phase_compatible(r,q):return 'unverified'
 return 'unverified' if state=='missing' else state
def fresh_state(r,now,extra=()):
 if r.get('sourceConflicts'):return 'unverified'
 candidates=[selected_quote_state(r,now)]
 for q in extra:candidates.append(quote_state(q,now) if isinstance(q,dict) and phase_compatible(r,q) else 'unverified')
 return next((k for k in ('fresh','stale','unverified') if k in candidates),'missing')
def daily_quote_index(raw_rows,lookup,canonical):
 # Match-level coverage is symmetric, so reversed aliases do not need price swapping.
 # Never assemble a quote out of different observations or unmatched fixtures.
 by_id=collections.defaultdict(list)
 for r in raw_rows:
  mid=lookup.get(r.get('id'));match=canonical.get(mid)
  if not match or r.get('sourceConflicts') or r.get('date')!=match.get('date') or r.get('status') not in ('scheduled','live'):continue
  if timestamp(r.get('start')) is None or timestamp(r.get('start'))!=timestamp(match.get('start')):continue
  q=r.get('priceQuotes')
  if isinstance(q,list):
   usable=[x for x in q if isinstance(x,dict) and row_binding_matches(r,x) and phase_compatible(r,x)]
   if usable:by_id[mid].extend(usable)
  # A selected observation must match the displayed pair before being reused.
  if selected_quote_state(r,timestamp((r.get('priceInfo')or {}).get('checkedAt')) if isinstance(r.get('priceInfo'),dict) else None)=='fresh':by_id[mid].append(r['priceInfo'])
 return by_id
def freshness(rows,generated_at,today,quotes=None):
 quotes=quotes or {}
 now=timestamp(generated_at)
 active=[r for r in rows if r.get('date','')>=today and r.get('status')in ('scheduled','live') and not r.get('sourceConflicts')]
 totals=collections.Counter();providers=collections.defaultdict(collections.Counter);gaps=[]
 for r in active:
  state=fresh_state(r,now,quotes.get(r['id'],()));totals[state]+=1;providers[r.get('provider')or 'unknown'][state]+=1
  if state!='fresh':gaps.append({k:r.get(k)for k in ('id','date','time','a','b','competition','provider')}|{'reason':state})
 fields=('fresh','stale','missing','unverified')
 def counts(c):return {k:c[k]for k in fields}
 return {'eligible':len(active),**counts(totals),'providers':[{'provider':p,'eligible':sum(c.values()),**counts(c)}for p,c in sorted(providers.items())],'gaps':sorted(gaps,key=lambda r:(r['date']or '',r['time']or '',r['id']or ''))}
def regular_game_eligible(r):
 return r.get('status')=='completed' and not r.get('sourceConflicts') and not re.search(r'retir|walkover|walk.over|withdraw|abandon|cancel|awarded|default',str(r.get('statusDetail') or ''),re.I)
def valid_games(r):
 if not regular_game_eligible(r) or type(r.get('winner')) is not int or r.get('winner')not in (1,2) or r.get('periodScoreConflict'):return False
 p=r.get('periodScores')
 if not isinstance(p,list) or len(p)!=2 or not all(isinstance(s,list)for s in p) or len(p[0])!=len(p[1]) or len(p[0])not in (2,3):return False
 def n(v):
  if isinstance(v,bool) or not re.fullmatch(r'[0-9]+',str(v)):return None
  return int(v)
 a=b=0
 for x,y in zip(*p):
  x,y=n(x),n(y)
  if x is None or y is None or a==2 or b==2:return False
  hi,lo=max(x,y),min(x,y)
  if not ((hi==21 and lo<=19)or(21<hi<30 and hi-lo==2)or(hi==30 and lo in (28,29))):return False
  a+=x>y;b+=y>x
 return max(a,b)==2 and r.get('winner')==(1 if a==2 else 2) and isinstance(r.get('score'),list) and list(map(n,r['score']))==[a,b]
def stats(rows):
 confirmed=[r for r in rows if r.get('status')=='completed' and type(r.get('winner')) is int and r.get('winner')in (1,2) and not r.get('sourceConflicts')]
 games=[r for r in rows if regular_game_eligible(r)]
 eligible=[r for r in rows if r.get('status')in ('scheduled','live','completed') and not r.get('sourceConflicts')]
 def ranked(r):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and all(isinstance(x,dict) and type(x.get('rank')) is int and x['rank']>0 for x in p)
 return dict(records=len(rows),confirmed=len(confirmed),eligibleOdds=len(eligible),priced=sum(priced(r)for r in eligible),eligibleGames=len(games),validGames=sum(valid_games(r)for r in games),rankedBoth=sum(ranked(r)for r in confirmed),unconfirmed=sum(r.get('status')=='unconfirmed' or bool(r.get('sourceConflicts'))for r in rows))
def calendar_label(value):
 # Revalidate the exact title and explicit edition independently of the
 # stored association flag. Only strip recognized terminal categories.
 if not isinstance(value,str):return '',None
 title=' '.join(value.split()).casefold()
 title=re.sub(r'(?:[,.]\s*|\s+)(?:(?:men|women|mixed)[,.]?\s+)?(?:singles|doubles)
 # Metadata in the detail archive is a tournament observation, not a
 # new match observation. Reject stale or disputed proof in coverage.
 p=r.get('tournamentCalendar')
 if not isinstance(p,dict) or r.get('sourceConflicts') or not now:return {}
 links=r.get('alsoReportedBy',[])
 if not isinstance(links,list) or any(not isinstance(a,dict) or a.get('mappingConflict') for a in links):return {}
 checked=timestamp(p.get('checkedAt'))
 if not checked or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=24):return {}
 if p.get('provider')!='Badminton API' or p.get('source')!='https://badmintonapi.com/documentation/calendar' or p.get('associationBasis')!='exact_event_title_season_and_confirmed_date_range':return {}
 if not isinstance(p.get('id'),str) or not re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',p['id']):return {}
 try:
  start,day,end=(dt.date.fromisoformat(v) for v in (p['from'],r['date'],p['to']))
  if not start<=day<=end:return {}
 except (KeyError,TypeError,ValueError):return {}
 fixture,fixture_year=calendar_label(r.get('competition'))
 event,event_year=calendar_label(p.get('name'))
 if not fixture or fixture!=event:return {}
 years={v for v in (fixture_year,event_year) if v is not None}
 if len(years)>1 or any(v not in (start.year,end.year) for v in years):return {}
 if r.get('provider')=='Badminton API' and r.get('sourceTournamentId'):
  source_id=r['sourceTournamentId']
  if not isinstance(source_id,str) or p['id']!='badmintonapi-'+source_id:return {}
 country=r.get('country')
 country=country.strip().casefold() if isinstance(country,str) else ''
 if country not in ('','world','international','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล'):
  hosts={p[k].strip().casefold() for k in ('hostCountryCode','hostCountry') if isinstance(p.get(k),str) and p[k].strip()}
  if country not in hosts:return {}
 return p
def column_gaps(rows,generated_at):
 now=timestamp(generated_at);active=[r for r in rows if r.get('status') in ('scheduled','live') and not r.get('sourceConflicts')]
 played=[r for r in rows if r.get('status') in ('live','completed') and not r.get('sourceConflicts')]
 finished=[r for r in rows if regular_game_eligible(r)]
 def text(v):return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('unknown','n/a','-','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล','null','none')
 def calendar_text(r,k):
  return text(calendar_proof(r,now).get(k))
 def prize(r,currency=False):
  v=calendar_proof(r,now).get('prizeMoney')
  return isinstance(v,dict) and type(v.get('amount')) is int and v['amount']>=0 and (not currency or isinstance(v.get('currency'),str) and re.fullmatch(r'[A-Z]{3}',v['currency']) is not None)
 def pair(r):
  v=r.get('score')
  return isinstance(v,list) and len(v)==2 and all(re.fullmatch(r'[0-9]+',str(x)) and int(x)<=2 for x in v)
 def rank(r,i):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and isinstance(p[i],dict) and type(p[i].get('rank')) is int and p[i]['rank']>0
 def points(r,i):
  return rank(r,i) and type(r['bwfRanks'][i].get('points')) is int and r['bwfRanks'][i]['points']>=0
 def price(r,i):
  v=r.get('prices')
  return isinstance(v,list) and len(v)==2 and valid_price(v[i]) and bool(r.get('priceInfo'))
 specs=[('time',rows,lambda r:text(r.get('time')),['Scores24','SportsAPI','BWF']),
 ('competition',rows,lambda r:text(r.get('competition')),['Scores24','SportsAPI','BWF']),
 ('country',rows,lambda r:text(r.get('country')),['SportsAPI','BWF']),
 ('round',rows,lambda r:text(r.get('round')),['SportsAPI','BWF']),
 ('tournamentCalendarId',rows,lambda r:calendar_text(r,'id'),['Badminton API calendar']),
 ('hostCountryCode',rows,lambda r:calendar_text(r,'hostCountryCode'),['Badminton API calendar']),
 ('hostCity',rows,lambda r:calendar_text(r,'city'),['Badminton API calendar']),
 ('venue',rows,lambda r:calendar_text(r,'venue'),['Badminton API calendar']),
 ('prizeMoneyAmount',rows,lambda r:prize(r),['Badminton API calendar']),
 ('prizeMoneyWithCurrency',rows,lambda r:prize(r,True),['Badminton API calendar']),
 ('category',rows,lambda r:text(r.get('gender')) and text(r.get('discipline')),['SportsAPI','BWF']),
 ('participantA',rows,lambda r:text(r.get('a')),['Scores24','SportsAPI','BWF']),
 ('participantB',rows,lambda r:text(r.get('b')),['Scores24','SportsAPI','BWF']),
 ('status',rows,lambda r:r.get('status') in ('scheduled','live','completed','postponed','cancelled'),['Scores24','SportsAPI','Betapilive']),
 ('score',played,pair,['Scores24','SportsAPI','Badminton API']),
 ('gameScores',finished,valid_games,['Scores24','SportsAPI','Badminton API']),
 ('rankA',rows,lambda r:rank(r,0),['BWF approved ranking export']),
 ('rankB',rows,lambda r:rank(r,1),['BWF approved ranking export']),
 ('rankPointsA',rows,lambda r:points(r,0),['BWF approved ranking export']),
 ('rankPointsB',rows,lambda r:points(r,1),['BWF approved ranking export']),
 ('priceA',active,lambda r:price(r,0),['Scores24','MoviOdds']),
 ('priceB',active,lambda r:price(r,1),['Scores24','MoviOdds']),
 ('freshVerifiedWinner',active,lambda r:selected_quote_state(r,now)=='fresh',['Scores24','MoviOdds'])]
 return [{'column':k,'eligible':len(rs),'missing':sum(not ok(r) for r in rs),'sources':src} for k,rs,ok,src in specs]
def build(matches,daily_ids,lookup,today,generated_at,raw_daily=()):
 daily_canonical={lookup[i]for i in daily_ids if i in lookup}
 daily=[r for r in matches if r['id']in daily_canonical]
 quotes=daily_quote_index(raw_daily,lookup,{r['id']:r for r in daily})
 by_day=collections.defaultdict(list);calendar=collections.defaultdict(list)
 for r in daily:
  day=r.get('date')or ''
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day):continue
  by_day[day].append(r)
  if day>=today and r.get('status')in ('scheduled','live','postponed','cancelled','unconfirmed') and r.get('competition'):
   calendar[(r['competition'],r.get('country')or '')].append(r)
 events=[]
 for (name,country),rows in calendar.items():
  dates=collections.defaultdict(collections.Counter)
  for r in rows:dates[r['date']][r['status']]+=1
  events.append(dict(name=name,country=country,dates=[dict(date=day,counts=dict(c))for day,c in sorted(dates.items())],providers=sorted({str(r['provider'])for r in rows if r.get('provider')})))
 events.sort(key=lambda r:(r['dates'][0]['date'],r['name'],r['country']))
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),columnGapsToday=column_gaps([r for r in daily if r.get('date')==today],generated_at),columnGapsUpcoming=column_gaps([r for r in daily if r.get('date','')>=today],generated_at),freshness=freshness(daily,generated_at,today,quotes),freshnessToday=freshness([r for r in daily if r.get('date')==today],generated_at,today,quotes),days=[dict(date=d,**stats(rs),columnGaps=column_gaps(rs,generated_at))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
,'',title)
 title=re.sub(r'[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)
 # Metadata in the detail archive is a tournament observation, not a
 # new match observation. Reject stale or disputed proof in coverage.
 p=r.get('tournamentCalendar')
 if not isinstance(p,dict) or r.get('sourceConflicts') or not now:return {}
 checked=timestamp(p.get('checkedAt'))
 if not checked or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=24):return {}
 if p.get('provider')!='Badminton API' or p.get('source')!='https://badmintonapi.com/documentation/calendar' or p.get('associationBasis')!='exact_event_title_season_and_confirmed_date_range':return {}
 if not isinstance(p.get('id'),str) or not re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',p['id']):return {}
 try:
  if not dt.date.fromisoformat(p['from'])<=dt.date.fromisoformat(r['date'])<=dt.date.fromisoformat(p['to']):return {}
 except (KeyError,TypeError,ValueError):return {}
 return p
def column_gaps(rows,generated_at):
 now=timestamp(generated_at);active=[r for r in rows if r.get('status') in ('scheduled','live') and not r.get('sourceConflicts')]
 played=[r for r in rows if r.get('status') in ('live','completed') and not r.get('sourceConflicts')]
 finished=[r for r in rows if regular_game_eligible(r)]
 def text(v):return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('unknown','n/a','-','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล','null','none')
 def calendar_text(r,k):
  return text(calendar_proof(r,now).get(k))
 def prize(r,currency=False):
  v=calendar_proof(r,now).get('prizeMoney')
  return isinstance(v,dict) and type(v.get('amount')) is int and v['amount']>=0 and (not currency or isinstance(v.get('currency'),str) and re.fullmatch(r'[A-Z]{3}',v['currency']) is not None)
 def pair(r):
  v=r.get('score')
  return isinstance(v,list) and len(v)==2 and all(re.fullmatch(r'[0-9]+',str(x)) and int(x)<=2 for x in v)
 def rank(r,i):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and isinstance(p[i],dict) and type(p[i].get('rank')) is int and p[i]['rank']>0
 def points(r,i):
  return rank(r,i) and type(r['bwfRanks'][i].get('points')) is int and r['bwfRanks'][i]['points']>=0
 def price(r,i):
  v=r.get('prices')
  return isinstance(v,list) and len(v)==2 and valid_price(v[i]) and bool(r.get('priceInfo'))
 specs=[('time',rows,lambda r:text(r.get('time')),['Scores24','SportsAPI','BWF']),
 ('competition',rows,lambda r:text(r.get('competition')),['Scores24','SportsAPI','BWF']),
 ('country',rows,lambda r:text(r.get('country')),['SportsAPI','BWF']),
 ('round',rows,lambda r:text(r.get('round')),['SportsAPI','BWF']),
 ('tournamentCalendarId',rows,lambda r:calendar_text(r,'id'),['Badminton API calendar']),
 ('hostCountryCode',rows,lambda r:calendar_text(r,'hostCountryCode'),['Badminton API calendar']),
 ('hostCity',rows,lambda r:calendar_text(r,'city'),['Badminton API calendar']),
 ('venue',rows,lambda r:calendar_text(r,'venue'),['Badminton API calendar']),
 ('prizeMoneyAmount',rows,lambda r:prize(r),['Badminton API calendar']),
 ('prizeMoneyWithCurrency',rows,lambda r:prize(r,True),['Badminton API calendar']),
 ('category',rows,lambda r:text(r.get('gender')) and text(r.get('discipline')),['SportsAPI','BWF']),
 ('participantA',rows,lambda r:text(r.get('a')),['Scores24','SportsAPI','BWF']),
 ('participantB',rows,lambda r:text(r.get('b')),['Scores24','SportsAPI','BWF']),
 ('status',rows,lambda r:r.get('status') in ('scheduled','live','completed','postponed','cancelled'),['Scores24','SportsAPI','Betapilive']),
 ('score',played,pair,['Scores24','SportsAPI','Badminton API']),
 ('gameScores',finished,valid_games,['Scores24','SportsAPI','Badminton API']),
 ('rankA',rows,lambda r:rank(r,0),['BWF approved ranking export']),
 ('rankB',rows,lambda r:rank(r,1),['BWF approved ranking export']),
 ('rankPointsA',rows,lambda r:points(r,0),['BWF approved ranking export']),
 ('rankPointsB',rows,lambda r:points(r,1),['BWF approved ranking export']),
 ('priceA',active,lambda r:price(r,0),['Scores24','MoviOdds']),
 ('priceB',active,lambda r:price(r,1),['Scores24','MoviOdds']),
 ('freshVerifiedWinner',active,lambda r:selected_quote_state(r,now)=='fresh',['Scores24','MoviOdds'])]
 return [{'column':k,'eligible':len(rs),'missing':sum(not ok(r) for r in rs),'sources':src} for k,rs,ok,src in specs]
def build(matches,daily_ids,lookup,today,generated_at,raw_daily=()):
 daily_canonical={lookup[i]for i in daily_ids if i in lookup}
 daily=[r for r in matches if r['id']in daily_canonical]
 quotes=daily_quote_index(raw_daily,lookup,{r['id']:r for r in daily})
 by_day=collections.defaultdict(list);calendar=collections.defaultdict(list)
 for r in daily:
  day=r.get('date')or ''
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day):continue
  by_day[day].append(r)
  if day>=today and r.get('status')in ('scheduled','live','postponed','cancelled','unconfirmed') and r.get('competition'):
   calendar[(r['competition'],r.get('country')or '')].append(r)
 events=[]
 for (name,country),rows in calendar.items():
  dates=collections.defaultdict(collections.Counter)
  for r in rows:dates[r['date']][r['status']]+=1
  events.append(dict(name=name,country=country,dates=[dict(date=day,counts=dict(c))for day,c in sorted(dates.items())],providers=sorted({str(r['provider'])for r in rows if r.get('provider')})))
 events.sort(key=lambda r:(r['dates'][0]['date'],r['name'],r['country']))
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),columnGapsToday=column_gaps([r for r in daily if r.get('date')==today],generated_at),columnGapsUpcoming=column_gaps([r for r in daily if r.get('date','')>=today],generated_at),freshness=freshness(daily,generated_at,today,quotes),freshnessToday=freshness([r for r in daily if r.get('date')==today],generated_at,today,quotes),days=[dict(date=d,**stats(rs),columnGaps=column_gaps(rs,generated_at))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
,'',title)
 tokens=title.split()
 if not tokens:return '',None
 years={int(x) for x in (tokens[0],tokens[-1]) if re.fullmatch(r'(?:19|20)\d{2}',x)}
 if len(years)>1:return '',None
 year=next(iter(years),None)
 if year is not None:
  title=re.sub(r'^'+str(year)+r'\s+','',title)
  title=re.sub(r'\s+'+str(year)+r'
 # Metadata in the detail archive is a tournament observation, not a
 # new match observation. Reject stale or disputed proof in coverage.
 p=r.get('tournamentCalendar')
 if not isinstance(p,dict) or r.get('sourceConflicts') or not now:return {}
 checked=timestamp(p.get('checkedAt'))
 if not checked or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=24):return {}
 if p.get('provider')!='Badminton API' or p.get('source')!='https://badmintonapi.com/documentation/calendar' or p.get('associationBasis')!='exact_event_title_season_and_confirmed_date_range':return {}
 if not isinstance(p.get('id'),str) or not re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',p['id']):return {}
 try:
  if not dt.date.fromisoformat(p['from'])<=dt.date.fromisoformat(r['date'])<=dt.date.fromisoformat(p['to']):return {}
 except (KeyError,TypeError,ValueError):return {}
 return p
def column_gaps(rows,generated_at):
 now=timestamp(generated_at);active=[r for r in rows if r.get('status') in ('scheduled','live') and not r.get('sourceConflicts')]
 played=[r for r in rows if r.get('status') in ('live','completed') and not r.get('sourceConflicts')]
 finished=[r for r in rows if regular_game_eligible(r)]
 def text(v):return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('unknown','n/a','-','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล','null','none')
 def calendar_text(r,k):
  return text(calendar_proof(r,now).get(k))
 def prize(r,currency=False):
  v=calendar_proof(r,now).get('prizeMoney')
  return isinstance(v,dict) and type(v.get('amount')) is int and v['amount']>=0 and (not currency or isinstance(v.get('currency'),str) and re.fullmatch(r'[A-Z]{3}',v['currency']) is not None)
 def pair(r):
  v=r.get('score')
  return isinstance(v,list) and len(v)==2 and all(re.fullmatch(r'[0-9]+',str(x)) and int(x)<=2 for x in v)
 def rank(r,i):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and isinstance(p[i],dict) and type(p[i].get('rank')) is int and p[i]['rank']>0
 def points(r,i):
  return rank(r,i) and type(r['bwfRanks'][i].get('points')) is int and r['bwfRanks'][i]['points']>=0
 def price(r,i):
  v=r.get('prices')
  return isinstance(v,list) and len(v)==2 and valid_price(v[i]) and bool(r.get('priceInfo'))
 specs=[('time',rows,lambda r:text(r.get('time')),['Scores24','SportsAPI','BWF']),
 ('competition',rows,lambda r:text(r.get('competition')),['Scores24','SportsAPI','BWF']),
 ('country',rows,lambda r:text(r.get('country')),['SportsAPI','BWF']),
 ('round',rows,lambda r:text(r.get('round')),['SportsAPI','BWF']),
 ('tournamentCalendarId',rows,lambda r:calendar_text(r,'id'),['Badminton API calendar']),
 ('hostCountryCode',rows,lambda r:calendar_text(r,'hostCountryCode'),['Badminton API calendar']),
 ('hostCity',rows,lambda r:calendar_text(r,'city'),['Badminton API calendar']),
 ('venue',rows,lambda r:calendar_text(r,'venue'),['Badminton API calendar']),
 ('prizeMoneyAmount',rows,lambda r:prize(r),['Badminton API calendar']),
 ('prizeMoneyWithCurrency',rows,lambda r:prize(r,True),['Badminton API calendar']),
 ('category',rows,lambda r:text(r.get('gender')) and text(r.get('discipline')),['SportsAPI','BWF']),
 ('participantA',rows,lambda r:text(r.get('a')),['Scores24','SportsAPI','BWF']),
 ('participantB',rows,lambda r:text(r.get('b')),['Scores24','SportsAPI','BWF']),
 ('status',rows,lambda r:r.get('status') in ('scheduled','live','completed','postponed','cancelled'),['Scores24','SportsAPI','Betapilive']),
 ('score',played,pair,['Scores24','SportsAPI','Badminton API']),
 ('gameScores',finished,valid_games,['Scores24','SportsAPI','Badminton API']),
 ('rankA',rows,lambda r:rank(r,0),['BWF approved ranking export']),
 ('rankB',rows,lambda r:rank(r,1),['BWF approved ranking export']),
 ('rankPointsA',rows,lambda r:points(r,0),['BWF approved ranking export']),
 ('rankPointsB',rows,lambda r:points(r,1),['BWF approved ranking export']),
 ('priceA',active,lambda r:price(r,0),['Scores24','MoviOdds']),
 ('priceB',active,lambda r:price(r,1),['Scores24','MoviOdds']),
 ('freshVerifiedWinner',active,lambda r:selected_quote_state(r,now)=='fresh',['Scores24','MoviOdds'])]
 return [{'column':k,'eligible':len(rs),'missing':sum(not ok(r) for r in rs),'sources':src} for k,rs,ok,src in specs]
def build(matches,daily_ids,lookup,today,generated_at,raw_daily=()):
 daily_canonical={lookup[i]for i in daily_ids if i in lookup}
 daily=[r for r in matches if r['id']in daily_canonical]
 quotes=daily_quote_index(raw_daily,lookup,{r['id']:r for r in daily})
 by_day=collections.defaultdict(list);calendar=collections.defaultdict(list)
 for r in daily:
  day=r.get('date')or ''
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day):continue
  by_day[day].append(r)
  if day>=today and r.get('status')in ('scheduled','live','postponed','cancelled','unconfirmed') and r.get('competition'):
   calendar[(r['competition'],r.get('country')or '')].append(r)
 events=[]
 for (name,country),rows in calendar.items():
  dates=collections.defaultdict(collections.Counter)
  for r in rows:dates[r['date']][r['status']]+=1
  events.append(dict(name=name,country=country,dates=[dict(date=day,counts=dict(c))for day,c in sorted(dates.items())],providers=sorted({str(r['provider'])for r in rows if r.get('provider')})))
 events.sort(key=lambda r:(r['dates'][0]['date'],r['name'],r['country']))
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),columnGapsToday=column_gaps([r for r in daily if r.get('date')==today],generated_at),columnGapsUpcoming=column_gaps([r for r in daily if r.get('date','')>=today],generated_at),freshness=freshness(daily,generated_at,today,quotes),freshnessToday=freshness([r for r in daily if r.get('date')==today],generated_at,today,quotes),days=[dict(date=d,**stats(rs),columnGaps=column_gaps(rs,generated_at))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
,'',title)
 title=' '.join(title.split())
 if not title or title in ('unknown','n/a','-','tbd','tba','null','none','ไม่ระบุ','ไม่มีข้อมูล') or re.fullmatch(r'(?:19|20)\d{2}',title):return '',None
 return title,year

def calendar_proof(r,now):
 # Metadata in the detail archive is a tournament observation, not a
 # new match observation. Reject stale or disputed proof in coverage.
 p=r.get('tournamentCalendar')
 if not isinstance(p,dict) or r.get('sourceConflicts') or not now:return {}
 checked=timestamp(p.get('checkedAt'))
 if not checked or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=24):return {}
 if p.get('provider')!='Badminton API' or p.get('source')!='https://badmintonapi.com/documentation/calendar' or p.get('associationBasis')!='exact_event_title_season_and_confirmed_date_range':return {}
 if not isinstance(p.get('id'),str) or not re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',p['id']):return {}
 try:
  if not dt.date.fromisoformat(p['from'])<=dt.date.fromisoformat(r['date'])<=dt.date.fromisoformat(p['to']):return {}
 except (KeyError,TypeError,ValueError):return {}
 return p
def column_gaps(rows,generated_at):
 now=timestamp(generated_at);active=[r for r in rows if r.get('status') in ('scheduled','live') and not r.get('sourceConflicts')]
 played=[r for r in rows if r.get('status') in ('live','completed') and not r.get('sourceConflicts')]
 finished=[r for r in rows if regular_game_eligible(r)]
 def text(v):return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('unknown','n/a','-','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล','null','none')
 def calendar_text(r,k):
  return text(calendar_proof(r,now).get(k))
 def prize(r,currency=False):
  v=calendar_proof(r,now).get('prizeMoney')
  return isinstance(v,dict) and type(v.get('amount')) is int and v['amount']>=0 and (not currency or isinstance(v.get('currency'),str) and re.fullmatch(r'[A-Z]{3}',v['currency']) is not None)
 def pair(r):
  v=r.get('score')
  return isinstance(v,list) and len(v)==2 and all(re.fullmatch(r'[0-9]+',str(x)) and int(x)<=2 for x in v)
 def rank(r,i):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and isinstance(p[i],dict) and type(p[i].get('rank')) is int and p[i]['rank']>0
 def points(r,i):
  return rank(r,i) and type(r['bwfRanks'][i].get('points')) is int and r['bwfRanks'][i]['points']>=0
 def price(r,i):
  v=r.get('prices')
  return isinstance(v,list) and len(v)==2 and valid_price(v[i]) and bool(r.get('priceInfo'))
 specs=[('time',rows,lambda r:text(r.get('time')),['Scores24','SportsAPI','BWF']),
 ('competition',rows,lambda r:text(r.get('competition')),['Scores24','SportsAPI','BWF']),
 ('country',rows,lambda r:text(r.get('country')),['SportsAPI','BWF']),
 ('round',rows,lambda r:text(r.get('round')),['SportsAPI','BWF']),
 ('tournamentCalendarId',rows,lambda r:calendar_text(r,'id'),['Badminton API calendar']),
 ('hostCountryCode',rows,lambda r:calendar_text(r,'hostCountryCode'),['Badminton API calendar']),
 ('hostCity',rows,lambda r:calendar_text(r,'city'),['Badminton API calendar']),
 ('venue',rows,lambda r:calendar_text(r,'venue'),['Badminton API calendar']),
 ('prizeMoneyAmount',rows,lambda r:prize(r),['Badminton API calendar']),
 ('prizeMoneyWithCurrency',rows,lambda r:prize(r,True),['Badminton API calendar']),
 ('category',rows,lambda r:text(r.get('gender')) and text(r.get('discipline')),['SportsAPI','BWF']),
 ('participantA',rows,lambda r:text(r.get('a')),['Scores24','SportsAPI','BWF']),
 ('participantB',rows,lambda r:text(r.get('b')),['Scores24','SportsAPI','BWF']),
 ('status',rows,lambda r:r.get('status') in ('scheduled','live','completed','postponed','cancelled'),['Scores24','SportsAPI','Betapilive']),
 ('score',played,pair,['Scores24','SportsAPI','Badminton API']),
 ('gameScores',finished,valid_games,['Scores24','SportsAPI','Badminton API']),
 ('rankA',rows,lambda r:rank(r,0),['BWF approved ranking export']),
 ('rankB',rows,lambda r:rank(r,1),['BWF approved ranking export']),
 ('rankPointsA',rows,lambda r:points(r,0),['BWF approved ranking export']),
 ('rankPointsB',rows,lambda r:points(r,1),['BWF approved ranking export']),
 ('priceA',active,lambda r:price(r,0),['Scores24','MoviOdds']),
 ('priceB',active,lambda r:price(r,1),['Scores24','MoviOdds']),
 ('freshVerifiedWinner',active,lambda r:selected_quote_state(r,now)=='fresh',['Scores24','MoviOdds'])]
 return [{'column':k,'eligible':len(rs),'missing':sum(not ok(r) for r in rs),'sources':src} for k,rs,ok,src in specs]
def build(matches,daily_ids,lookup,today,generated_at,raw_daily=()):
 daily_canonical={lookup[i]for i in daily_ids if i in lookup}
 daily=[r for r in matches if r['id']in daily_canonical]
 quotes=daily_quote_index(raw_daily,lookup,{r['id']:r for r in daily})
 by_day=collections.defaultdict(list);calendar=collections.defaultdict(list)
 for r in daily:
  day=r.get('date')or ''
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day):continue
  by_day[day].append(r)
  if day>=today and r.get('status')in ('scheduled','live','postponed','cancelled','unconfirmed') and r.get('competition'):
   calendar[(r['competition'],r.get('country')or '')].append(r)
 events=[]
 for (name,country),rows in calendar.items():
  dates=collections.defaultdict(collections.Counter)
  for r in rows:dates[r['date']][r['status']]+=1
  events.append(dict(name=name,country=country,dates=[dict(date=day,counts=dict(c))for day,c in sorted(dates.items())],providers=sorted({str(r['provider'])for r in rows if r.get('provider')})))
 events.sort(key=lambda r:(r['dates'][0]['date'],r['name'],r['country']))
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),columnGapsToday=column_gaps([r for r in daily if r.get('date')==today],generated_at),columnGapsUpcoming=column_gaps([r for r in daily if r.get('date','')>=today],generated_at),freshness=freshness(daily,generated_at,today,quotes),freshnessToday=freshness([r for r in daily if r.get('date')==today],generated_at,today,quotes),days=[dict(date=d,**stats(rs),columnGaps=column_gaps(rs,generated_at))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
