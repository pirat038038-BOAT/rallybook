"""Build badminton tournament calendar and measurable archive quality (no global coverage claim)."""
import collections,datetime as dt,math,re
import pathlib,runpy
TITLE_LEVEL=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-title-level.py')))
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
def game_category(r):
 d=str(r.get('discipline') or '').strip().lower()
 g=str(r.get('gender') or '').strip().lower()
 return {('men','singles'):'MS',('women','singles'):'WS',('men','doubles'):'MD',('women','doubles'):'WD',('mixed','doubles'):'XD'}.get((g,d),'unknown')
def game_gap_reason(r):
 if not regular_game_eligible(r):return 'excluded'
 if r.get('periodScoreConflict'):return 'conflicting_games'
 if type(r.get('winner')) is not int or r['winner'] not in (1,2):return 'unknown_winner'
 if valid_games(r):return 'valid'
 p=r.get('periodScores')
 if p is None or p==[] or p==[[],[]]:return 'missing_games'
 if not isinstance(p,list) or len(p)!=2 or not all(isinstance(s,list) for s in p):return 'invalid_shape'
 if len(p[0])!=len(p[1]) or len(p[0])<2:return 'incomplete_games'
 return 'invalid_games_or_result'
def game_quality(rows,today):
 # Report only the observed canonical archive, never infer absent fixtures.
 # Historical gap details are bounded; group totals include every eligible row.
 groups={k:collections.Counter() for k in ('MS','WS','MD','WD','XD','unknown')}
 providers=collections.defaultdict(collections.Counter)
 gaps=[];total=collections.Counter()
 for r in rows:
  reason=game_gap_reason(r)
  if reason=='excluded':continue
  cat=game_category(r);provider=r.get('provider') or 'unknown'
  groups[cat][reason]+=1;providers[str(provider)][reason]+=1;total[reason]+=1
  if reason!='valid':
   gaps.append({k:r.get(k) for k in ('id','date','time','a','b','competition','provider')}|{'category':cat,'reason':reason})
 def summary(c):
  return {'eligible':sum(c.values()),'valid':c['valid'],'missing':sum(c.values())-c['valid'],'reasons':dict(sorted((k,v) for k,v in c.items() if k!='valid'))}
 gaps.sort(key=lambda r:(str(r['date'] or ''),str(r['time'] or ''),str(r['id'] or '')),reverse=True)
 return {**summary(total),'categories':[{'category':k,**summary(c)} for k,c in groups.items()],
 'providers':[{'provider':k,**summary(c)} for k,c in sorted(providers.items())],
 'gapCount':len(gaps),'gaps':gaps[:200],'gapLimit':200}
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
 # Preserve the explicit season while removing a delimited category before it.
 title=re.sub(r'[,\.]\s*(?:ms|ws|md|wd|xd|(?:men|women|mixed)[,.]?\s+(?:singles|doubles))\s+((?:19|20)\d{2})
 title=re.sub(r'[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)$','',title)
 tokens=title.split()
 if not tokens:return '',None
 years={int(x) for x in (tokens[0],tokens[-1]) if re.fullmatch(r'(?:19|20)\d{2}',x)}
 if len(years)>1:return '',None
 year=next(iter(years),None)
 if year is not None:
  title=re.sub(r'^'+str(year)+r'\s+','',title)
  title=re.sub(r'\s+'+str(year)+r'$','',title)
 title=' '.join(title.split())
 if not title or title in ('unknown','n/a','-','tbd','tba','null','none','ไม่ระบุ','ไม่มีข้อมูล') or re.fullmatch(r'(?:19|20)\d{2}',title):return '',None
 return title,year

def calendar_proof(r,now):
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
 def confirmed_winner(r):
  return type(r.get('winner')) is int and r['winner'] in (1,2) and pair(r) and str(r['score'][r['winner']-1])=='2' and str(r['score'][2-r['winner']]) in ('0','1')
 def game_cell(r,index):
  if r.get('periodScoreConflict'):return False
  p=r.get('periodScores')
  if not isinstance(p,list) or len(p)!=2 or not all(isinstance(s,list) and index<len(s) for s in p):return False
  # Validate the prefix of both sides, not an isolated shifted game.
  wins=[0,0]
  for i in range(index+1):
   a,b=p[0][i],p[1][i]
   if 2 in wins or not all(re.fullmatch(r'[0-9]{1,2}',str(v)) for v in (a,b)):return False
   a,b=int(a),int(b);hi,lo=max(a,b),min(a,b)
   if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):return False
   wins[int(b>a)]+=1
  if confirmed_winner(r) and any(wins[i]>int(r['score'][i]) for i in (0,1)):return False
  return True
 def date_present(r):
  try:return dt.date.fromisoformat(r.get('date')).isoformat()==r['date']
  except (ValueError,TypeError):return False
 def kickoff_present(r):
  start=timestamp(r.get('start'))
  if not start or r.get('kickoffConfirmed') is False:return False
  local=start.astimezone(dt.timezone(dt.timedelta(hours=7)))
  return r.get('date')==local.date().isoformat() and r.get('time')==local.strftime('%H:%M')
 def observation_present(r):
  stamp=timestamp(r.get('checkedAt'))
  return bool(now and stamp and stamp<=now)
 three_games=[r for r in finished if confirmed_winner(r) and sorted(map(str,r['score']))==['1','2']]
 def rank(r,i):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and isinstance(p[i],dict) and type(p[i].get('rank')) is int and p[i]['rank']>0
 def points(r,i):
  return rank(r,i) and type(r['bwfRanks'][i].get('points')) is int and r['bwfRanks'][i]['points']>=0
 def price(r,i):
  v=r.get('prices')
  return isinstance(v,list) and len(v)==2 and valid_price(v[i]) and bool(r.get('priceInfo'))
 specs=[('date',rows,date_present,['Scores24','SportsAPI','BWF']),
 ('time',rows,lambda r:text(r.get('time')),['Scores24','SportsAPI','BWF']),
 ('verifiedKickoff',rows,kickoff_present,['Scores24','SportsAPI','BWF']),
 ('sourceEvidence',rows,lambda r:text(r.get('provider')) and text(r.get('source')),['Rallybook source archive']),
 ('observedAt',rows,observation_present,['Rallybook source archive']),
 ('competition',rows,lambda r:text(r.get('competition')),['Scores24','SportsAPI','BWF']),
 ('country',rows,lambda r:text(r.get('country')),['SportsAPI','BWF']),
 ('round',rows,lambda r:text(r.get('round')),['SportsAPI','BWF']),
 ('tournamentCalendarId',rows,lambda r:calendar_text(r,'id'),['Badminton API calendar']),
 ('hostCountryCode',rows,lambda r:calendar_text(r,'hostCountryCode'),['Badminton API calendar']),
 ('hostCity',rows,lambda r:calendar_text(r,'city'),['Badminton API calendar']),
 ('tournamentLevel',rows,lambda r:calendar_text(r,'level') or bool(TITLE_LEVEL['retained_level'](r,now)),['Badminton API calendar','Scores24 native title']),
 ('tournamentSeries',rows,lambda r:calendar_text(r,'series'),['Badminton API calendar']),
 ('venue',rows,lambda r:calendar_text(r,'venue'),['Badminton API calendar']),
 ('prizeMoneyAmount',rows,lambda r:prize(r),['Badminton API calendar']),
 ('prizeMoneyWithCurrency',rows,lambda r:prize(r,True),['Badminton API calendar']),
 ('category',rows,lambda r:text(r.get('gender')) and text(r.get('discipline')),['SportsAPI','BWF']),
 ('participantA',rows,lambda r:text(r.get('a')),['Scores24','SportsAPI','BWF']),
 ('participantB',rows,lambda r:text(r.get('b')),['Scores24','SportsAPI','BWF']),
 ('status',rows,lambda r:r.get('status') in ('scheduled','live','completed','postponed','cancelled'),['Scores24','SportsAPI','Betapilive']),
 ('score',played,pair,['Scores24','SportsAPI','Badminton API']),
 ('winner',finished,confirmed_winner,['Scores24','SportsAPI','Badminton API']),
 ('gameScores',finished,valid_games,['Scores24','SportsAPI','Badminton API']),
 ('game1',finished,lambda r:game_cell(r,0),['Scores24','SportsAPI','Badminton API']),
 ('game2',finished,lambda r:game_cell(r,1),['Scores24','SportsAPI','Badminton API']),
 ('game3',three_games,lambda r:game_cell(r,2),['Scores24','SportsAPI','Badminton API']),
 ('rankA',rows,lambda r:rank(r,0),['BWF approved ranking export']),
 ('rankB',rows,lambda r:rank(r,1),['BWF approved ranking export']),
 ('rankPointsA',rows,lambda r:points(r,0),['BWF approved ranking export']),
 ('rankPointsB',rows,lambda r:points(r,1),['BWF approved ranking export']),
 ('priceA',active,lambda r:price(r,0),['Scores24','MoviOdds']),
 ('priceB',active,lambda r:price(r,1),['Scores24','MoviOdds']),
 ('freshVerifiedWinner',active,lambda r:selected_quote_state(r,now)=='fresh',['Scores24','MoviOdds'])]
 return [{'column':k,'eligible':len(rs),'missing':sum(not ok(r) for r in rs),'sources':src} for k,rs,ok,src in specs]
def period_coverage(matches,today):
 # Match-date cohorts from the canonical archive, not saved historical
 # measurements of provider uptime. Sum numerators/denominators, never
 # average percentages. Exclude future dates and invalid calendar dates.
 as_of=dt.date.fromisoformat(today)
 groups={k:collections.defaultdict(list) for k in ('daily','weekly','monthly','yearly')}
 for row in matches:
  value=row.get('date')
  if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):continue
  try:day=dt.date.fromisoformat(value)
  except ValueError:continue
  if day>as_of:continue
  monday=day-dt.timedelta(days=day.weekday())
  groups['daily'][day].append(row)
  groups['weekly'][monday].append(row)
  groups['monthly'][day.replace(day=1)].append(row)
  groups['yearly'][day.replace(month=1,day=1)].append(row)
 def end_date(start,kind):
  if kind=='daily':return start
  if kind=='weekly':return start+dt.timedelta(days=6)
  if kind=='monthly':return (start.replace(day=28)+dt.timedelta(days=4)).replace(day=1)-dt.timedelta(days=1)
  return start.replace(month=12,day=31)
 result={}
 for kind,buckets in groups.items():
  result[kind]=[]
  for start,rows in sorted(buckets.items(),reverse=True):
   end=end_date(start,kind)
   result[kind].append(dict(start=start.isoformat(),end=end.isoformat(),partial=end>=as_of,
    observedDays=len({r['date'] for r in rows}),**stats(rows)))
 return result

def coverage_groups(matches,today):
 # Three disjoint partitions per scope, not counts of independent provider
 # requests or verified tournament editions. Keep exact observed labels.
 as_of=dt.date.fromisoformat(today)
 scopes={k:[] for k in ('archive','today','upcoming','last7','last30')}
 for r in matches:
  try:day=dt.date.fromisoformat(r['date'])
  except (KeyError,TypeError,ValueError):continue
  if day<=as_of:
   scopes['archive'].append(r)
   if day>=as_of-dt.timedelta(days=6):scopes['last7'].append(r)
   if day>=as_of-dt.timedelta(days=29):scopes['last30'].append(r)
  if day==as_of:scopes['today'].append(r)
  if day>=as_of and r.get('status') in ('scheduled','live'):scopes['upcoming'].append(r)
 def label(value):
  if not isinstance(value,str) or not value.strip() or value.strip().casefold() in ('unknown','n/a','na','-','none','null','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล'):return ''
  return value.strip()
 result={}
 for scope,rows in scopes.items():
  groups={k:collections.defaultdict(list) for k in ('provider','category','tournament')}
  for r in rows:
   groups['provider'][(label(r.get('provider')) or 'unknown','')].append(r)
   groups['category'][(game_category(r),'')].append(r)
   groups['tournament'][(label(r.get('competition')) or 'unknown',label(r.get('country')))].append(r)
  result[scope]={'total':stats(rows)}
  for kind,buckets in groups.items():
   result[scope][kind]=[dict(label=k[0],country=k[1],**stats(rs)) for k,rs in sorted(buckets.items(),key=lambda kv:(-len(kv[1]),kv[0]))]
 return result

def market_review(report,generated_at,today):
 # This is a source-attempt audit, not a count of currently missing prices.
 now=timestamp(generated_at)
 if not isinstance(report,dict):return None
 stamp=timestamp(report.get('checkedAt'))
 if now is None or stamp is None or stamp>now:return None
 health=report.get('exactMarketBatchHealth')
 bad=health.get('badminton') if isinstance(health,dict) else None
 if not isinstance(bad,dict):return None
 scope=bad.get('fixtureScope')
 dates=scope.get('dates') if isinstance(scope,dict) and scope.get('policy')=='unique_archive_rows_per_day_not_complete_price_coverage' else None
 if not isinstance(dates,dict):return None
 days={}
 for day,entry in sorted(dates.items()):
  try:date=dt.date.fromisoformat(day)
  except (TypeError,ValueError):continue
  if not 0<=(date-dt.date.fromisoformat(today)).days<=7 or not isinstance(entry,dict):continue
  raw=entry.get('byStatus')
  if not isinstance(raw,dict):continue
  groups={}
  for status in ('scheduled','live','other'):
   v=raw.get(status)
   if not isinstance(v,dict):continue
   count=v.get('fixtures');targeted=v.get('withExactTarget');reasons=v.get('reasonCounts')
   if type(count) is not int or type(targeted) is not int or not 0<=targeted<=count or not isinstance(reasons,dict) or any(not isinstance(k,str) or type(n) is not int or n<0 for k,n in reasons.items()) or sum(reasons.values())!=count or targeted!=count-reasons.get('not_targeted',0):continue
   groups[status]={'fixtures':count,'withExactTarget':targeted,'reasonCounts':reasons}
  if groups:days[day]=groups
 q=bad.get('identityQuarantine')
 quarantine=None
 if isinstance(q,dict) and q.get('basis')=='local_identity_conflict_no_request' and all(type(q.get(k)) is int and q[k]>=0 for k in ('blockedSlugs','affectedFixtures')) and isinstance(q.get('details'),list):
  quarantine={k:q[k] for k in ('blockedSlugs','affectedFixtures','basis')}
  quarantine['details']=[]
  for item in q['details'][:50]:
   if not isinstance(item,dict) or not isinstance(item.get('slug'),str) or type(item.get('fixtureCount')) is not int or item['fixtureCount']<0:continue
   examples=[]
   for row in item.get('fixtures',[])[:10] if isinstance(item.get('fixtures'),list) else []:
    if isinstance(row,dict) and isinstance(row.get('id'),str) and isinstance(row.get('date'),str):examples.append({'id':row['id'],'date':row['date']})
   quarantine['details'].append({'slug':item['slug'],'fixtureCount':item['fixtureCount'],'fixtures':examples})
 return {'checkedAt':stamp.isoformat(),'stale':now-stamp>dt.timedelta(hours=1),'days':days,'quarantine':quarantine,'basis':'source_attempt_audit_not_current_price_coverage'}

SOURCE_NAMES=('Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import')
SOURCE_STATES=('ok','partial','failed','deferred','not_configured','retained')
def source_performance(index,generated_at,previous=None):
 # Measure reported source scopes, not HTTP requests. Repeated detail
 # rebuilds of the same source index must not count as another refresh.
 now=timestamp(generated_at)
 index=index if isinstance(index,dict) else {}
 stamp=timestamp(index.get('updatedAt'))
 sports=index.get('sports')
 bad=sports.get('badminton',{}) if isinstance(sports,dict) else {}
 reports=bad.get('sources') if isinstance(bad,dict) else None
 snapshots={}
 def accept(t,counts):
  if now is None or t is None or t>now or now-t>=dt.timedelta(days=7) or not isinstance(counts,dict):return
  clean={}
  for p,c in counts.items():
   if p not in SOURCE_NAMES or not isinstance(c,dict) or not all(type(c.get(k)) is int and 0<=c[k]<=10000 for k in SOURCE_STATES):return
   clean[p]={k:c[k] for k in SOURCE_STATES}
  if clean:snapshots[t]={'checkedAt':t.isoformat(),'providers':clean}
 if isinstance(previous,dict) and previous.get('schema')==1:
  old=previous.get('sourcePerformance')
  if isinstance(old,dict) and isinstance(old.get('history'),list):
   for item in old['history'][-168:]:
    if isinstance(item,dict):accept(timestamp(item.get('checkedAt')),item.get('providers'))
 current={}
 if now is not None and stamp is not None and stamp<=now and now-stamp<dt.timedelta(days=7) and isinstance(reports,list):
  for row in reports:
   if not isinstance(row,dict) or row.get('provider') not in SOURCE_NAMES or row.get('status') not in SOURCE_STATES[:-1]:continue
   c=current.setdefault(row['provider'],{k:0 for k in SOURCE_STATES})
   c['retained' if row.get('retainedObservation') is True else row['status']]+=1
  accept(stamp,current)
 # Only the latest actual source refresh per hour; don't inflate totals
 # on repeated manual runs within the same hour.
 buckets={}
 for t,item in sorted(snapshots.items()):
  buckets[t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)]=item
 history=list(buckets.values())[-168:]
 totals={}
 for item in history:
  for p,c in item['providers'].items():
   target=totals.setdefault(p,{k:0 for k in SOURCE_STATES})
   for k in SOURCE_STATES:target[k]+=c[k]
 return {'latestAt':stamp.isoformat() if current else None,'latest':current,'history':history,'totals':totals,'basis':'reported_scopes_not_http_requests'}

TREND_FIELDS=('records','confirmed','eligibleOdds','priced','eligibleGames','validGames','rankedBoth','unconfirmed')
def trend_stats(value):
 if not isinstance(value,dict) or not all(type(value.get(k)) is int and value[k]>=0 for k in TREND_FIELDS):return None
 if any(value[a]>value[b] for a,b in (('confirmed','records'),('eligibleOdds','records'),('eligibleGames','records'),('priced','eligibleOdds'),('validGames','eligibleGames'),('rankedBoth','confirmed'),('unconfirmed','records'))):return None
 return {k:value[k] for k in TREND_FIELDS}
def coverage_trend(report,previous=None):
 # Actual successive reports, not reconstruction by match date. Keep only
 # one observation per UTC hour and at most seven days (168 hour buckets).
 now=timestamp(report.get('generatedAt'));current=trend_stats(report.get('archive'))
 if now is None or current is None:return []
 history={}
 def add(stamp,counts):
  t=timestamp(stamp);s=trend_stats(counts)
  if t is None or s is None or t>now or now-t>=dt.timedelta(days=7):return
  hour=t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)
  if hour not in history or t>=history[hour][0]:history[hour]=(t,{'generatedAt':t.isoformat(),**s})
 if isinstance(previous,dict) and previous.get('schema')==1:
  saved=previous.get('coverageTrend')
  if isinstance(saved,list):
   for row in saved[-168:]:
    if isinstance(row,dict):add(row.get('generatedAt'),row)
  add(previous.get('generatedAt'),previous.get('archive'))
 add(report['generatedAt'],current)
 return [v[1] for _,v in sorted(history.items())][-168:]

def daily_rank_coverage(rows,rank_days,today):
 # Match the exact daily display binding, not the canonical history rank.
 # Exclude duplicate/conflicting fixture IDs rather than counting twice.
 # Supplemental-only odds rows are outside this daily projection input.
 fields=('provider','aId','bId','start','gender','discipline')
 groups=collections.defaultdict(list)
 for row in rows:
  if isinstance(row,dict) and isinstance(row.get('id'),str) and row['id']:
   groups[row['id']].append(row)
 days=collections.defaultdict(lambda:collections.Counter())
 for observations in groups.values():
  row=observations[0];day=row.get('date')
  try:
   if dt.date.fromisoformat(day).isoformat()!=day:continue
  except (ValueError,TypeError):continue
  binding={k:row.get(k) for k in fields}
  if any(other.get('date')!=day or any(other.get(k)!=binding[k] for k in fields) for other in observations):
   # The conflicting identity cannot be assigned to a unique date.
   for d in {x.get('date') for x in observations if isinstance(x.get('date'),str)}:
    try:
     if dt.date.fromisoformat(d).isoformat()==d:days[d]['conflictingIds']+=1
    except ValueError:pass
   continue
  if any(x.get('supplemental') for x in observations):continue
  counts=days[day];counts['eligible']+=1
  entry=rank_days.get(day,{}).get(row['id'])
  ranks=entry.get('ranks') if isinstance(entry,dict) and entry.get('binding')==binding and not any(x.get('sourceConflicts') for x in observations) else None
  valid=[]
  for q in ranks if isinstance(ranks,list) and len(ranks)==2 else [None,None]:
   try:
    age=(dt.date.fromisoformat(day)-dt.date.fromisoformat(q['publishedDate'])).days
    ok=1<=age<=14 and q['publishedDate']<=today and type(q['rank']) is int and 1<=q['rank']<=9007199254740991 and type(q['points']) is int and 0<=q['points']<=9007199254740991 and isinstance(q['source'],str) and q['source'].startswith('https://')
   except (KeyError,TypeError,ValueError):ok=False
   valid.append(ok)
  counts['rankA']+=int(valid[0]);counts['rankB']+=int(valid[1]);counts['both']+=int(all(valid))
 def summary(c):
  return {k:c[k] for k in ('eligible','rankA','rankB','both','conflictingIds')}|{'pointsA':c['rankA'],'pointsB':c['rankB']}
 return {'basis':'exact_daily_rank_projection','days':{d:summary(c) for d,c in sorted(days.items())},'today':summary(days.get(today,collections.Counter()))}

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
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),gameQuality=game_quality(matches,today),periodCoverage=period_coverage(matches,today),coverageGroups=coverage_groups(matches,today),columnGapsToday=column_gaps([r for r in daily if r.get('date')==today],generated_at),columnGapsUpcoming=column_gaps([r for r in daily if r.get('date','')>=today],generated_at),freshness=freshness(daily,generated_at,today,quotes),freshnessToday=freshness([r for r in daily if r.get('date')==today],generated_at,today,quotes),days=[dict(date=d,**stats(rs),columnGaps=column_gaps(rs,generated_at))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
,r' \1',title)
 title=re.sub(r'(?:[,.]\s*|\s+)(?:(?:men|women|mixed)[,.]?\s+)?(?:singles|doubles)
 title=re.sub(r'[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)$','',title)
 tokens=title.split()
 if not tokens:return '',None
 years={int(x) for x in (tokens[0],tokens[-1]) if re.fullmatch(r'(?:19|20)\d{2}',x)}
 if len(years)>1:return '',None
 year=next(iter(years),None)
 if year is not None:
  title=re.sub(r'^'+str(year)+r'\s+','',title)
  title=re.sub(r'\s+'+str(year)+r'$','',title)
 title=' '.join(title.split())
 if not title or title in ('unknown','n/a','-','tbd','tba','null','none','ไม่ระบุ','ไม่มีข้อมูล') or re.fullmatch(r'(?:19|20)\d{2}',title):return '',None
 return title,year

def calendar_proof(r,now):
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
 def confirmed_winner(r):
  return type(r.get('winner')) is int and r['winner'] in (1,2) and pair(r) and str(r['score'][r['winner']-1])=='2' and str(r['score'][2-r['winner']]) in ('0','1')
 def game_cell(r,index):
  if r.get('periodScoreConflict'):return False
  p=r.get('periodScores')
  if not isinstance(p,list) or len(p)!=2 or not all(isinstance(s,list) and index<len(s) for s in p):return False
  # Validate the prefix of both sides, not an isolated shifted game.
  wins=[0,0]
  for i in range(index+1):
   a,b=p[0][i],p[1][i]
   if 2 in wins or not all(re.fullmatch(r'[0-9]{1,2}',str(v)) for v in (a,b)):return False
   a,b=int(a),int(b);hi,lo=max(a,b),min(a,b)
   if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):return False
   wins[int(b>a)]+=1
  if confirmed_winner(r) and any(wins[i]>int(r['score'][i]) for i in (0,1)):return False
  return True
 def date_present(r):
  try:return dt.date.fromisoformat(r.get('date')).isoformat()==r['date']
  except (ValueError,TypeError):return False
 def kickoff_present(r):
  start=timestamp(r.get('start'))
  if not start or r.get('kickoffConfirmed') is False:return False
  local=start.astimezone(dt.timezone(dt.timedelta(hours=7)))
  return r.get('date')==local.date().isoformat() and r.get('time')==local.strftime('%H:%M')
 def observation_present(r):
  stamp=timestamp(r.get('checkedAt'))
  return bool(now and stamp and stamp<=now)
 three_games=[r for r in finished if confirmed_winner(r) and sorted(map(str,r['score']))==['1','2']]
 def rank(r,i):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and isinstance(p[i],dict) and type(p[i].get('rank')) is int and p[i]['rank']>0
 def points(r,i):
  return rank(r,i) and type(r['bwfRanks'][i].get('points')) is int and r['bwfRanks'][i]['points']>=0
 def price(r,i):
  v=r.get('prices')
  return isinstance(v,list) and len(v)==2 and valid_price(v[i]) and bool(r.get('priceInfo'))
 specs=[('date',rows,date_present,['Scores24','SportsAPI','BWF']),
 ('time',rows,lambda r:text(r.get('time')),['Scores24','SportsAPI','BWF']),
 ('verifiedKickoff',rows,kickoff_present,['Scores24','SportsAPI','BWF']),
 ('sourceEvidence',rows,lambda r:text(r.get('provider')) and text(r.get('source')),['Rallybook source archive']),
 ('observedAt',rows,observation_present,['Rallybook source archive']),
 ('competition',rows,lambda r:text(r.get('competition')),['Scores24','SportsAPI','BWF']),
 ('country',rows,lambda r:text(r.get('country')),['SportsAPI','BWF']),
 ('round',rows,lambda r:text(r.get('round')),['SportsAPI','BWF']),
 ('tournamentCalendarId',rows,lambda r:calendar_text(r,'id'),['Badminton API calendar']),
 ('hostCountryCode',rows,lambda r:calendar_text(r,'hostCountryCode'),['Badminton API calendar']),
 ('hostCity',rows,lambda r:calendar_text(r,'city'),['Badminton API calendar']),
 ('tournamentLevel',rows,lambda r:calendar_text(r,'level') or bool(TITLE_LEVEL['retained_level'](r,now)),['Badminton API calendar','Scores24 native title']),
 ('tournamentSeries',rows,lambda r:calendar_text(r,'series'),['Badminton API calendar']),
 ('venue',rows,lambda r:calendar_text(r,'venue'),['Badminton API calendar']),
 ('prizeMoneyAmount',rows,lambda r:prize(r),['Badminton API calendar']),
 ('prizeMoneyWithCurrency',rows,lambda r:prize(r,True),['Badminton API calendar']),
 ('category',rows,lambda r:text(r.get('gender')) and text(r.get('discipline')),['SportsAPI','BWF']),
 ('participantA',rows,lambda r:text(r.get('a')),['Scores24','SportsAPI','BWF']),
 ('participantB',rows,lambda r:text(r.get('b')),['Scores24','SportsAPI','BWF']),
 ('status',rows,lambda r:r.get('status') in ('scheduled','live','completed','postponed','cancelled'),['Scores24','SportsAPI','Betapilive']),
 ('score',played,pair,['Scores24','SportsAPI','Badminton API']),
 ('winner',finished,confirmed_winner,['Scores24','SportsAPI','Badminton API']),
 ('gameScores',finished,valid_games,['Scores24','SportsAPI','Badminton API']),
 ('game1',finished,lambda r:game_cell(r,0),['Scores24','SportsAPI','Badminton API']),
 ('game2',finished,lambda r:game_cell(r,1),['Scores24','SportsAPI','Badminton API']),
 ('game3',three_games,lambda r:game_cell(r,2),['Scores24','SportsAPI','Badminton API']),
 ('rankA',rows,lambda r:rank(r,0),['BWF approved ranking export']),
 ('rankB',rows,lambda r:rank(r,1),['BWF approved ranking export']),
 ('rankPointsA',rows,lambda r:points(r,0),['BWF approved ranking export']),
 ('rankPointsB',rows,lambda r:points(r,1),['BWF approved ranking export']),
 ('priceA',active,lambda r:price(r,0),['Scores24','MoviOdds']),
 ('priceB',active,lambda r:price(r,1),['Scores24','MoviOdds']),
 ('freshVerifiedWinner',active,lambda r:selected_quote_state(r,now)=='fresh',['Scores24','MoviOdds'])]
 return [{'column':k,'eligible':len(rs),'missing':sum(not ok(r) for r in rs),'sources':src} for k,rs,ok,src in specs]
def period_coverage(matches,today):
 # Match-date cohorts from the canonical archive, not saved historical
 # measurements of provider uptime. Sum numerators/denominators, never
 # average percentages. Exclude future dates and invalid calendar dates.
 as_of=dt.date.fromisoformat(today)
 groups={k:collections.defaultdict(list) for k in ('daily','weekly','monthly','yearly')}
 for row in matches:
  value=row.get('date')
  if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):continue
  try:day=dt.date.fromisoformat(value)
  except ValueError:continue
  if day>as_of:continue
  monday=day-dt.timedelta(days=day.weekday())
  groups['daily'][day].append(row)
  groups['weekly'][monday].append(row)
  groups['monthly'][day.replace(day=1)].append(row)
  groups['yearly'][day.replace(month=1,day=1)].append(row)
 def end_date(start,kind):
  if kind=='daily':return start
  if kind=='weekly':return start+dt.timedelta(days=6)
  if kind=='monthly':return (start.replace(day=28)+dt.timedelta(days=4)).replace(day=1)-dt.timedelta(days=1)
  return start.replace(month=12,day=31)
 result={}
 for kind,buckets in groups.items():
  result[kind]=[]
  for start,rows in sorted(buckets.items(),reverse=True):
   end=end_date(start,kind)
   result[kind].append(dict(start=start.isoformat(),end=end.isoformat(),partial=end>=as_of,
    observedDays=len({r['date'] for r in rows}),**stats(rows)))
 return result

def coverage_groups(matches,today):
 # Three disjoint partitions per scope, not counts of independent provider
 # requests or verified tournament editions. Keep exact observed labels.
 as_of=dt.date.fromisoformat(today)
 scopes={k:[] for k in ('archive','today','upcoming','last7','last30')}
 for r in matches:
  try:day=dt.date.fromisoformat(r['date'])
  except (KeyError,TypeError,ValueError):continue
  if day<=as_of:
   scopes['archive'].append(r)
   if day>=as_of-dt.timedelta(days=6):scopes['last7'].append(r)
   if day>=as_of-dt.timedelta(days=29):scopes['last30'].append(r)
  if day==as_of:scopes['today'].append(r)
  if day>=as_of and r.get('status') in ('scheduled','live'):scopes['upcoming'].append(r)
 def label(value):
  if not isinstance(value,str) or not value.strip() or value.strip().casefold() in ('unknown','n/a','na','-','none','null','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล'):return ''
  return value.strip()
 result={}
 for scope,rows in scopes.items():
  groups={k:collections.defaultdict(list) for k in ('provider','category','tournament')}
  for r in rows:
   groups['provider'][(label(r.get('provider')) or 'unknown','')].append(r)
   groups['category'][(game_category(r),'')].append(r)
   groups['tournament'][(label(r.get('competition')) or 'unknown',label(r.get('country')))].append(r)
  result[scope]={'total':stats(rows)}
  for kind,buckets in groups.items():
   result[scope][kind]=[dict(label=k[0],country=k[1],**stats(rs)) for k,rs in sorted(buckets.items(),key=lambda kv:(-len(kv[1]),kv[0]))]
 return result

def market_review(report,generated_at,today):
 # This is a source-attempt audit, not a count of currently missing prices.
 now=timestamp(generated_at)
 if not isinstance(report,dict):return None
 stamp=timestamp(report.get('checkedAt'))
 if now is None or stamp is None or stamp>now:return None
 health=report.get('exactMarketBatchHealth')
 bad=health.get('badminton') if isinstance(health,dict) else None
 if not isinstance(bad,dict):return None
 scope=bad.get('fixtureScope')
 dates=scope.get('dates') if isinstance(scope,dict) and scope.get('policy')=='unique_archive_rows_per_day_not_complete_price_coverage' else None
 if not isinstance(dates,dict):return None
 days={}
 for day,entry in sorted(dates.items()):
  try:date=dt.date.fromisoformat(day)
  except (TypeError,ValueError):continue
  if not 0<=(date-dt.date.fromisoformat(today)).days<=7 or not isinstance(entry,dict):continue
  raw=entry.get('byStatus')
  if not isinstance(raw,dict):continue
  groups={}
  for status in ('scheduled','live','other'):
   v=raw.get(status)
   if not isinstance(v,dict):continue
   count=v.get('fixtures');targeted=v.get('withExactTarget');reasons=v.get('reasonCounts')
   if type(count) is not int or type(targeted) is not int or not 0<=targeted<=count or not isinstance(reasons,dict) or any(not isinstance(k,str) or type(n) is not int or n<0 for k,n in reasons.items()) or sum(reasons.values())!=count or targeted!=count-reasons.get('not_targeted',0):continue
   groups[status]={'fixtures':count,'withExactTarget':targeted,'reasonCounts':reasons}
  if groups:days[day]=groups
 q=bad.get('identityQuarantine')
 quarantine=None
 if isinstance(q,dict) and q.get('basis')=='local_identity_conflict_no_request' and all(type(q.get(k)) is int and q[k]>=0 for k in ('blockedSlugs','affectedFixtures')) and isinstance(q.get('details'),list):
  quarantine={k:q[k] for k in ('blockedSlugs','affectedFixtures','basis')}
  quarantine['details']=[]
  for item in q['details'][:50]:
   if not isinstance(item,dict) or not isinstance(item.get('slug'),str) or type(item.get('fixtureCount')) is not int or item['fixtureCount']<0:continue
   examples=[]
   for row in item.get('fixtures',[])[:10] if isinstance(item.get('fixtures'),list) else []:
    if isinstance(row,dict) and isinstance(row.get('id'),str) and isinstance(row.get('date'),str):examples.append({'id':row['id'],'date':row['date']})
   quarantine['details'].append({'slug':item['slug'],'fixtureCount':item['fixtureCount'],'fixtures':examples})
 return {'checkedAt':stamp.isoformat(),'stale':now-stamp>dt.timedelta(hours=1),'days':days,'quarantine':quarantine,'basis':'source_attempt_audit_not_current_price_coverage'}

SOURCE_NAMES=('Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import')
SOURCE_STATES=('ok','partial','failed','deferred','not_configured','retained')
def source_performance(index,generated_at,previous=None):
 # Measure reported source scopes, not HTTP requests. Repeated detail
 # rebuilds of the same source index must not count as another refresh.
 now=timestamp(generated_at)
 index=index if isinstance(index,dict) else {}
 stamp=timestamp(index.get('updatedAt'))
 sports=index.get('sports')
 bad=sports.get('badminton',{}) if isinstance(sports,dict) else {}
 reports=bad.get('sources') if isinstance(bad,dict) else None
 snapshots={}
 def accept(t,counts):
  if now is None or t is None or t>now or now-t>=dt.timedelta(days=7) or not isinstance(counts,dict):return
  clean={}
  for p,c in counts.items():
   if p not in SOURCE_NAMES or not isinstance(c,dict) or not all(type(c.get(k)) is int and 0<=c[k]<=10000 for k in SOURCE_STATES):return
   clean[p]={k:c[k] for k in SOURCE_STATES}
  if clean:snapshots[t]={'checkedAt':t.isoformat(),'providers':clean}
 if isinstance(previous,dict) and previous.get('schema')==1:
  old=previous.get('sourcePerformance')
  if isinstance(old,dict) and isinstance(old.get('history'),list):
   for item in old['history'][-168:]:
    if isinstance(item,dict):accept(timestamp(item.get('checkedAt')),item.get('providers'))
 current={}
 if now is not None and stamp is not None and stamp<=now and now-stamp<dt.timedelta(days=7) and isinstance(reports,list):
  for row in reports:
   if not isinstance(row,dict) or row.get('provider') not in SOURCE_NAMES or row.get('status') not in SOURCE_STATES[:-1]:continue
   c=current.setdefault(row['provider'],{k:0 for k in SOURCE_STATES})
   c['retained' if row.get('retainedObservation') is True else row['status']]+=1
  accept(stamp,current)
 # Only the latest actual source refresh per hour; don't inflate totals
 # on repeated manual runs within the same hour.
 buckets={}
 for t,item in sorted(snapshots.items()):
  buckets[t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)]=item
 history=list(buckets.values())[-168:]
 totals={}
 for item in history:
  for p,c in item['providers'].items():
   target=totals.setdefault(p,{k:0 for k in SOURCE_STATES})
   for k in SOURCE_STATES:target[k]+=c[k]
 return {'latestAt':stamp.isoformat() if current else None,'latest':current,'history':history,'totals':totals,'basis':'reported_scopes_not_http_requests'}

TREND_FIELDS=('records','confirmed','eligibleOdds','priced','eligibleGames','validGames','rankedBoth','unconfirmed')
def trend_stats(value):
 if not isinstance(value,dict) or not all(type(value.get(k)) is int and value[k]>=0 for k in TREND_FIELDS):return None
 if any(value[a]>value[b] for a,b in (('confirmed','records'),('eligibleOdds','records'),('eligibleGames','records'),('priced','eligibleOdds'),('validGames','eligibleGames'),('rankedBoth','confirmed'),('unconfirmed','records'))):return None
 return {k:value[k] for k in TREND_FIELDS}
def coverage_trend(report,previous=None):
 # Actual successive reports, not reconstruction by match date. Keep only
 # one observation per UTC hour and at most seven days (168 hour buckets).
 now=timestamp(report.get('generatedAt'));current=trend_stats(report.get('archive'))
 if now is None or current is None:return []
 history={}
 def add(stamp,counts):
  t=timestamp(stamp);s=trend_stats(counts)
  if t is None or s is None or t>now or now-t>=dt.timedelta(days=7):return
  hour=t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)
  if hour not in history or t>=history[hour][0]:history[hour]=(t,{'generatedAt':t.isoformat(),**s})
 if isinstance(previous,dict) and previous.get('schema')==1:
  saved=previous.get('coverageTrend')
  if isinstance(saved,list):
   for row in saved[-168:]:
    if isinstance(row,dict):add(row.get('generatedAt'),row)
  add(previous.get('generatedAt'),previous.get('archive'))
 add(report['generatedAt'],current)
 return [v[1] for _,v in sorted(history.items())][-168:]

def daily_rank_coverage(rows,rank_days,today):
 # Match the exact daily display binding, not the canonical history rank.
 # Exclude duplicate/conflicting fixture IDs rather than counting twice.
 # Supplemental-only odds rows are outside this daily projection input.
 fields=('provider','aId','bId','start','gender','discipline')
 groups=collections.defaultdict(list)
 for row in rows:
  if isinstance(row,dict) and isinstance(row.get('id'),str) and row['id']:
   groups[row['id']].append(row)
 days=collections.defaultdict(lambda:collections.Counter())
 for observations in groups.values():
  row=observations[0];day=row.get('date')
  try:
   if dt.date.fromisoformat(day).isoformat()!=day:continue
  except (ValueError,TypeError):continue
  binding={k:row.get(k) for k in fields}
  if any(other.get('date')!=day or any(other.get(k)!=binding[k] for k in fields) for other in observations):
   # The conflicting identity cannot be assigned to a unique date.
   for d in {x.get('date') for x in observations if isinstance(x.get('date'),str)}:
    try:
     if dt.date.fromisoformat(d).isoformat()==d:days[d]['conflictingIds']+=1
    except ValueError:pass
   continue
  if any(x.get('supplemental') for x in observations):continue
  counts=days[day];counts['eligible']+=1
  entry=rank_days.get(day,{}).get(row['id'])
  ranks=entry.get('ranks') if isinstance(entry,dict) and entry.get('binding')==binding and not any(x.get('sourceConflicts') for x in observations) else None
  valid=[]
  for q in ranks if isinstance(ranks,list) and len(ranks)==2 else [None,None]:
   try:
    age=(dt.date.fromisoformat(day)-dt.date.fromisoformat(q['publishedDate'])).days
    ok=1<=age<=14 and q['publishedDate']<=today and type(q['rank']) is int and 1<=q['rank']<=9007199254740991 and type(q['points']) is int and 0<=q['points']<=9007199254740991 and isinstance(q['source'],str) and q['source'].startswith('https://')
   except (KeyError,TypeError,ValueError):ok=False
   valid.append(ok)
  counts['rankA']+=int(valid[0]);counts['rankB']+=int(valid[1]);counts['both']+=int(all(valid))
 def summary(c):
  return {k:c[k] for k in ('eligible','rankA','rankB','both','conflictingIds')}|{'pointsA':c['rankA'],'pointsB':c['rankB']}
 return {'basis':'exact_daily_rank_projection','days':{d:summary(c) for d,c in sorted(days.items())},'today':summary(days.get(today,collections.Counter()))}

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
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),gameQuality=game_quality(matches,today),periodCoverage=period_coverage(matches,today),coverageGroups=coverage_groups(matches,today),columnGapsToday=column_gaps([r for r in daily if r.get('date')==today],generated_at),columnGapsUpcoming=column_gaps([r for r in daily if r.get('date','')>=today],generated_at),freshness=freshness(daily,generated_at,today,quotes),freshnessToday=freshness([r for r in daily if r.get('date')==today],generated_at,today,quotes),days=[dict(date=d,**stats(rs),columnGaps=column_gaps(rs,generated_at))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
,'',title)
 title=re.sub(r'[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)$','',title)
 tokens=title.split()
 if not tokens:return '',None
 years={int(x) for x in (tokens[0],tokens[-1]) if re.fullmatch(r'(?:19|20)\d{2}',x)}
 if len(years)>1:return '',None
 year=next(iter(years),None)
 if year is not None:
  title=re.sub(r'^'+str(year)+r'\s+','',title)
  title=re.sub(r'\s+'+str(year)+r'$','',title)
 title=' '.join(title.split())
 if not title or title in ('unknown','n/a','-','tbd','tba','null','none','ไม่ระบุ','ไม่มีข้อมูล') or re.fullmatch(r'(?:19|20)\d{2}',title):return '',None
 return title,year

def calendar_proof(r,now):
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
 def confirmed_winner(r):
  return type(r.get('winner')) is int and r['winner'] in (1,2) and pair(r) and str(r['score'][r['winner']-1])=='2' and str(r['score'][2-r['winner']]) in ('0','1')
 def game_cell(r,index):
  if r.get('periodScoreConflict'):return False
  p=r.get('periodScores')
  if not isinstance(p,list) or len(p)!=2 or not all(isinstance(s,list) and index<len(s) for s in p):return False
  # Validate the prefix of both sides, not an isolated shifted game.
  wins=[0,0]
  for i in range(index+1):
   a,b=p[0][i],p[1][i]
   if 2 in wins or not all(re.fullmatch(r'[0-9]{1,2}',str(v)) for v in (a,b)):return False
   a,b=int(a),int(b);hi,lo=max(a,b),min(a,b)
   if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):return False
   wins[int(b>a)]+=1
  if confirmed_winner(r) and any(wins[i]>int(r['score'][i]) for i in (0,1)):return False
  return True
 def date_present(r):
  try:return dt.date.fromisoformat(r.get('date')).isoformat()==r['date']
  except (ValueError,TypeError):return False
 def kickoff_present(r):
  start=timestamp(r.get('start'))
  if not start or r.get('kickoffConfirmed') is False:return False
  local=start.astimezone(dt.timezone(dt.timedelta(hours=7)))
  return r.get('date')==local.date().isoformat() and r.get('time')==local.strftime('%H:%M')
 def observation_present(r):
  stamp=timestamp(r.get('checkedAt'))
  return bool(now and stamp and stamp<=now)
 three_games=[r for r in finished if confirmed_winner(r) and sorted(map(str,r['score']))==['1','2']]
 def rank(r,i):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and isinstance(p[i],dict) and type(p[i].get('rank')) is int and p[i]['rank']>0
 def points(r,i):
  return rank(r,i) and type(r['bwfRanks'][i].get('points')) is int and r['bwfRanks'][i]['points']>=0
 def price(r,i):
  v=r.get('prices')
  return isinstance(v,list) and len(v)==2 and valid_price(v[i]) and bool(r.get('priceInfo'))
 specs=[('date',rows,date_present,['Scores24','SportsAPI','BWF']),
 ('time',rows,lambda r:text(r.get('time')),['Scores24','SportsAPI','BWF']),
 ('verifiedKickoff',rows,kickoff_present,['Scores24','SportsAPI','BWF']),
 ('sourceEvidence',rows,lambda r:text(r.get('provider')) and text(r.get('source')),['Rallybook source archive']),
 ('observedAt',rows,observation_present,['Rallybook source archive']),
 ('competition',rows,lambda r:text(r.get('competition')),['Scores24','SportsAPI','BWF']),
 ('country',rows,lambda r:text(r.get('country')),['SportsAPI','BWF']),
 ('round',rows,lambda r:text(r.get('round')),['SportsAPI','BWF']),
 ('tournamentCalendarId',rows,lambda r:calendar_text(r,'id'),['Badminton API calendar']),
 ('hostCountryCode',rows,lambda r:calendar_text(r,'hostCountryCode'),['Badminton API calendar']),
 ('hostCity',rows,lambda r:calendar_text(r,'city'),['Badminton API calendar']),
 ('tournamentLevel',rows,lambda r:calendar_text(r,'level') or bool(TITLE_LEVEL['retained_level'](r,now)),['Badminton API calendar','Scores24 native title']),
 ('tournamentSeries',rows,lambda r:calendar_text(r,'series'),['Badminton API calendar']),
 ('venue',rows,lambda r:calendar_text(r,'venue'),['Badminton API calendar']),
 ('prizeMoneyAmount',rows,lambda r:prize(r),['Badminton API calendar']),
 ('prizeMoneyWithCurrency',rows,lambda r:prize(r,True),['Badminton API calendar']),
 ('category',rows,lambda r:text(r.get('gender')) and text(r.get('discipline')),['SportsAPI','BWF']),
 ('participantA',rows,lambda r:text(r.get('a')),['Scores24','SportsAPI','BWF']),
 ('participantB',rows,lambda r:text(r.get('b')),['Scores24','SportsAPI','BWF']),
 ('status',rows,lambda r:r.get('status') in ('scheduled','live','completed','postponed','cancelled'),['Scores24','SportsAPI','Betapilive']),
 ('score',played,pair,['Scores24','SportsAPI','Badminton API']),
 ('winner',finished,confirmed_winner,['Scores24','SportsAPI','Badminton API']),
 ('gameScores',finished,valid_games,['Scores24','SportsAPI','Badminton API']),
 ('game1',finished,lambda r:game_cell(r,0),['Scores24','SportsAPI','Badminton API']),
 ('game2',finished,lambda r:game_cell(r,1),['Scores24','SportsAPI','Badminton API']),
 ('game3',three_games,lambda r:game_cell(r,2),['Scores24','SportsAPI','Badminton API']),
 ('rankA',rows,lambda r:rank(r,0),['BWF approved ranking export']),
 ('rankB',rows,lambda r:rank(r,1),['BWF approved ranking export']),
 ('rankPointsA',rows,lambda r:points(r,0),['BWF approved ranking export']),
 ('rankPointsB',rows,lambda r:points(r,1),['BWF approved ranking export']),
 ('priceA',active,lambda r:price(r,0),['Scores24','MoviOdds']),
 ('priceB',active,lambda r:price(r,1),['Scores24','MoviOdds']),
 ('freshVerifiedWinner',active,lambda r:selected_quote_state(r,now)=='fresh',['Scores24','MoviOdds'])]
 return [{'column':k,'eligible':len(rs),'missing':sum(not ok(r) for r in rs),'sources':src} for k,rs,ok,src in specs]
def period_coverage(matches,today):
 # Match-date cohorts from the canonical archive, not saved historical
 # measurements of provider uptime. Sum numerators/denominators, never
 # average percentages. Exclude future dates and invalid calendar dates.
 as_of=dt.date.fromisoformat(today)
 groups={k:collections.defaultdict(list) for k in ('daily','weekly','monthly','yearly')}
 for row in matches:
  value=row.get('date')
  if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):continue
  try:day=dt.date.fromisoformat(value)
  except ValueError:continue
  if day>as_of:continue
  monday=day-dt.timedelta(days=day.weekday())
  groups['daily'][day].append(row)
  groups['weekly'][monday].append(row)
  groups['monthly'][day.replace(day=1)].append(row)
  groups['yearly'][day.replace(month=1,day=1)].append(row)
 def end_date(start,kind):
  if kind=='daily':return start
  if kind=='weekly':return start+dt.timedelta(days=6)
  if kind=='monthly':return (start.replace(day=28)+dt.timedelta(days=4)).replace(day=1)-dt.timedelta(days=1)
  return start.replace(month=12,day=31)
 result={}
 for kind,buckets in groups.items():
  result[kind]=[]
  for start,rows in sorted(buckets.items(),reverse=True):
   end=end_date(start,kind)
   result[kind].append(dict(start=start.isoformat(),end=end.isoformat(),partial=end>=as_of,
    observedDays=len({r['date'] for r in rows}),**stats(rows)))
 return result

def coverage_groups(matches,today):
 # Three disjoint partitions per scope, not counts of independent provider
 # requests or verified tournament editions. Keep exact observed labels.
 as_of=dt.date.fromisoformat(today)
 scopes={k:[] for k in ('archive','today','upcoming','last7','last30')}
 for r in matches:
  try:day=dt.date.fromisoformat(r['date'])
  except (KeyError,TypeError,ValueError):continue
  if day<=as_of:
   scopes['archive'].append(r)
   if day>=as_of-dt.timedelta(days=6):scopes['last7'].append(r)
   if day>=as_of-dt.timedelta(days=29):scopes['last30'].append(r)
  if day==as_of:scopes['today'].append(r)
  if day>=as_of and r.get('status') in ('scheduled','live'):scopes['upcoming'].append(r)
 def label(value):
  if not isinstance(value,str) or not value.strip() or value.strip().casefold() in ('unknown','n/a','na','-','none','null','tbd','tba','ไม่ระบุ','ไม่มีข้อมูล'):return ''
  return value.strip()
 result={}
 for scope,rows in scopes.items():
  groups={k:collections.defaultdict(list) for k in ('provider','category','tournament')}
  for r in rows:
   groups['provider'][(label(r.get('provider')) or 'unknown','')].append(r)
   groups['category'][(game_category(r),'')].append(r)
   groups['tournament'][(label(r.get('competition')) or 'unknown',label(r.get('country')))].append(r)
  result[scope]={'total':stats(rows)}
  for kind,buckets in groups.items():
   result[scope][kind]=[dict(label=k[0],country=k[1],**stats(rs)) for k,rs in sorted(buckets.items(),key=lambda kv:(-len(kv[1]),kv[0]))]
 return result

def market_review(report,generated_at,today):
 # This is a source-attempt audit, not a count of currently missing prices.
 now=timestamp(generated_at)
 if not isinstance(report,dict):return None
 stamp=timestamp(report.get('checkedAt'))
 if now is None or stamp is None or stamp>now:return None
 health=report.get('exactMarketBatchHealth')
 bad=health.get('badminton') if isinstance(health,dict) else None
 if not isinstance(bad,dict):return None
 scope=bad.get('fixtureScope')
 dates=scope.get('dates') if isinstance(scope,dict) and scope.get('policy')=='unique_archive_rows_per_day_not_complete_price_coverage' else None
 if not isinstance(dates,dict):return None
 days={}
 for day,entry in sorted(dates.items()):
  try:date=dt.date.fromisoformat(day)
  except (TypeError,ValueError):continue
  if not 0<=(date-dt.date.fromisoformat(today)).days<=7 or not isinstance(entry,dict):continue
  raw=entry.get('byStatus')
  if not isinstance(raw,dict):continue
  groups={}
  for status in ('scheduled','live','other'):
   v=raw.get(status)
   if not isinstance(v,dict):continue
   count=v.get('fixtures');targeted=v.get('withExactTarget');reasons=v.get('reasonCounts')
   if type(count) is not int or type(targeted) is not int or not 0<=targeted<=count or not isinstance(reasons,dict) or any(not isinstance(k,str) or type(n) is not int or n<0 for k,n in reasons.items()) or sum(reasons.values())!=count or targeted!=count-reasons.get('not_targeted',0):continue
   groups[status]={'fixtures':count,'withExactTarget':targeted,'reasonCounts':reasons}
  if groups:days[day]=groups
 q=bad.get('identityQuarantine')
 quarantine=None
 if isinstance(q,dict) and q.get('basis')=='local_identity_conflict_no_request' and all(type(q.get(k)) is int and q[k]>=0 for k in ('blockedSlugs','affectedFixtures')) and isinstance(q.get('details'),list):
  quarantine={k:q[k] for k in ('blockedSlugs','affectedFixtures','basis')}
  quarantine['details']=[]
  for item in q['details'][:50]:
   if not isinstance(item,dict) or not isinstance(item.get('slug'),str) or type(item.get('fixtureCount')) is not int or item['fixtureCount']<0:continue
   examples=[]
   for row in item.get('fixtures',[])[:10] if isinstance(item.get('fixtures'),list) else []:
    if isinstance(row,dict) and isinstance(row.get('id'),str) and isinstance(row.get('date'),str):examples.append({'id':row['id'],'date':row['date']})
   quarantine['details'].append({'slug':item['slug'],'fixtureCount':item['fixtureCount'],'fixtures':examples})
 return {'checkedAt':stamp.isoformat(),'stale':now-stamp>dt.timedelta(hours=1),'days':days,'quarantine':quarantine,'basis':'source_attempt_audit_not_current_price_coverage'}

SOURCE_NAMES=('Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import')
SOURCE_STATES=('ok','partial','failed','deferred','not_configured','retained')
def source_performance(index,generated_at,previous=None):
 # Measure reported source scopes, not HTTP requests. Repeated detail
 # rebuilds of the same source index must not count as another refresh.
 now=timestamp(generated_at)
 index=index if isinstance(index,dict) else {}
 stamp=timestamp(index.get('updatedAt'))
 sports=index.get('sports')
 bad=sports.get('badminton',{}) if isinstance(sports,dict) else {}
 reports=bad.get('sources') if isinstance(bad,dict) else None
 snapshots={}
 def accept(t,counts):
  if now is None or t is None or t>now or now-t>=dt.timedelta(days=7) or not isinstance(counts,dict):return
  clean={}
  for p,c in counts.items():
   if p not in SOURCE_NAMES or not isinstance(c,dict) or not all(type(c.get(k)) is int and 0<=c[k]<=10000 for k in SOURCE_STATES):return
   clean[p]={k:c[k] for k in SOURCE_STATES}
  if clean:snapshots[t]={'checkedAt':t.isoformat(),'providers':clean}
 if isinstance(previous,dict) and previous.get('schema')==1:
  old=previous.get('sourcePerformance')
  if isinstance(old,dict) and isinstance(old.get('history'),list):
   for item in old['history'][-168:]:
    if isinstance(item,dict):accept(timestamp(item.get('checkedAt')),item.get('providers'))
 current={}
 if now is not None and stamp is not None and stamp<=now and now-stamp<dt.timedelta(days=7) and isinstance(reports,list):
  for row in reports:
   if not isinstance(row,dict) or row.get('provider') not in SOURCE_NAMES or row.get('status') not in SOURCE_STATES[:-1]:continue
   c=current.setdefault(row['provider'],{k:0 for k in SOURCE_STATES})
   c['retained' if row.get('retainedObservation') is True else row['status']]+=1
  accept(stamp,current)
 # Only the latest actual source refresh per hour; don't inflate totals
 # on repeated manual runs within the same hour.
 buckets={}
 for t,item in sorted(snapshots.items()):
  buckets[t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)]=item
 history=list(buckets.values())[-168:]
 totals={}
 for item in history:
  for p,c in item['providers'].items():
   target=totals.setdefault(p,{k:0 for k in SOURCE_STATES})
   for k in SOURCE_STATES:target[k]+=c[k]
 return {'latestAt':stamp.isoformat() if current else None,'latest':current,'history':history,'totals':totals,'basis':'reported_scopes_not_http_requests'}

TREND_FIELDS=('records','confirmed','eligibleOdds','priced','eligibleGames','validGames','rankedBoth','unconfirmed')
def trend_stats(value):
 if not isinstance(value,dict) or not all(type(value.get(k)) is int and value[k]>=0 for k in TREND_FIELDS):return None
 if any(value[a]>value[b] for a,b in (('confirmed','records'),('eligibleOdds','records'),('eligibleGames','records'),('priced','eligibleOdds'),('validGames','eligibleGames'),('rankedBoth','confirmed'),('unconfirmed','records'))):return None
 return {k:value[k] for k in TREND_FIELDS}
def coverage_trend(report,previous=None):
 # Actual successive reports, not reconstruction by match date. Keep only
 # one observation per UTC hour and at most seven days (168 hour buckets).
 now=timestamp(report.get('generatedAt'));current=trend_stats(report.get('archive'))
 if now is None or current is None:return []
 history={}
 def add(stamp,counts):
  t=timestamp(stamp);s=trend_stats(counts)
  if t is None or s is None or t>now or now-t>=dt.timedelta(days=7):return
  hour=t.astimezone(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)
  if hour not in history or t>=history[hour][0]:history[hour]=(t,{'generatedAt':t.isoformat(),**s})
 if isinstance(previous,dict) and previous.get('schema')==1:
  saved=previous.get('coverageTrend')
  if isinstance(saved,list):
   for row in saved[-168:]:
    if isinstance(row,dict):add(row.get('generatedAt'),row)
  add(previous.get('generatedAt'),previous.get('archive'))
 add(report['generatedAt'],current)
 return [v[1] for _,v in sorted(history.items())][-168:]

def daily_rank_coverage(rows,rank_days,today):
 # Match the exact daily display binding, not the canonical history rank.
 # Exclude duplicate/conflicting fixture IDs rather than counting twice.
 # Supplemental-only odds rows are outside this daily projection input.
 fields=('provider','aId','bId','start','gender','discipline')
 groups=collections.defaultdict(list)
 for row in rows:
  if isinstance(row,dict) and isinstance(row.get('id'),str) and row['id']:
   groups[row['id']].append(row)
 days=collections.defaultdict(lambda:collections.Counter())
 for observations in groups.values():
  row=observations[0];day=row.get('date')
  try:
   if dt.date.fromisoformat(day).isoformat()!=day:continue
  except (ValueError,TypeError):continue
  binding={k:row.get(k) for k in fields}
  if any(other.get('date')!=day or any(other.get(k)!=binding[k] for k in fields) for other in observations):
   # The conflicting identity cannot be assigned to a unique date.
   for d in {x.get('date') for x in observations if isinstance(x.get('date'),str)}:
    try:
     if dt.date.fromisoformat(d).isoformat()==d:days[d]['conflictingIds']+=1
    except ValueError:pass
   continue
  if any(x.get('supplemental') for x in observations):continue
  counts=days[day];counts['eligible']+=1
  entry=rank_days.get(day,{}).get(row['id'])
  ranks=entry.get('ranks') if isinstance(entry,dict) and entry.get('binding')==binding and not any(x.get('sourceConflicts') for x in observations) else None
  valid=[]
  for q in ranks if isinstance(ranks,list) and len(ranks)==2 else [None,None]:
   try:
    age=(dt.date.fromisoformat(day)-dt.date.fromisoformat(q['publishedDate'])).days
    ok=1<=age<=14 and q['publishedDate']<=today and type(q['rank']) is int and 1<=q['rank']<=9007199254740991 and type(q['points']) is int and 0<=q['points']<=9007199254740991 and isinstance(q['source'],str) and q['source'].startswith('https://')
   except (KeyError,TypeError,ValueError):ok=False
   valid.append(ok)
  counts['rankA']+=int(valid[0]);counts['rankB']+=int(valid[1]);counts['both']+=int(all(valid))
 def summary(c):
  return {k:c[k] for k in ('eligible','rankA','rankB','both','conflictingIds')}|{'pointsA':c['rankA'],'pointsB':c['rankB']}
 return {'basis':'exact_daily_rank_projection','days':{d:summary(c) for d,c in sorted(days.items())},'today':summary(days.get(today,collections.Counter()))}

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
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),gameQuality=game_quality(matches,today),periodCoverage=period_coverage(matches,today),coverageGroups=coverage_groups(matches,today),columnGapsToday=column_gaps([r for r in daily if r.get('date')==today],generated_at),columnGapsUpcoming=column_gaps([r for r in daily if r.get('date','')>=today],generated_at),freshness=freshness(daily,generated_at,today,quotes),freshnessToday=freshness([r for r in daily if r.get('date')==today],generated_at,today,quotes),days=[dict(date=d,**stats(rs),columnGaps=column_gaps(rs,generated_at))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
