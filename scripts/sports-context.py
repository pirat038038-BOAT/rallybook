"""Verified per-side league tables and winner prices, with source/date/scope evidence."""
import datetime as dt,gzip,json,math,pathlib,re,unicodedata,runpy,copy
ROOT=pathlib.Path(__file__).resolve().parents[1];STATE=ROOT/'data/sports-context.json.gz';STATS=runpy.run_path(str(ROOT/'scripts/sports-statistics.py'))
FOOTBALL=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
BADMINTON_QUALITY=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
BADMINTON_BINDING=BADMINTON_QUALITY['row_binding_matches']
def identity(s):return ''.join(c for c in unicodedata.normalize('NFKD',str(s or '')).casefold() if c.isalnum() and not unicodedata.combining(c))
def league(s):
 k=identity(s)
 if k=='wncaa':return 'ncaaw'
 if 'ncaa' in k or 'nationalcollegiateathleticassociation' in k:return 'ncaaw' if 'women' in k or 'ncaaw' in k else 'ncaam'
 return {'nationalbasketballassociation':'nba','womensnationalbasketballassociation':'wnba','plusliga':'ligasiatkowki'}.get(k,k)
def number(v):
 try:n=float(v);return n if math.isfinite(n) else None
 except (TypeError,ValueError):return None
def american(v):
 if isinstance(v,str) and not re.fullmatch(r'[+-]?\d{2,6}',v.strip()):return None
 n=number(v)
 if n is None or n==0:return None
 return round(1+n/100 if n>0 else 1+100/abs(n),6)
def nested(obj,*keys):
 for key in keys:
  if not isinstance(obj,dict):return None
  obj=obj.get(key)
 return obj
def reverse_quote(q):
 # A/B orientation is independent from Over/Under. The signed handicap
 # always denotes the canonical A side, not the bookmaker's favourite.
 if q.get('market')!='totals':
  q['sides']=q['sides'][::-1]
  if q.get('market') in ('handicap','setHandicap','gameHandicap') and number(q.get('line')) is not None:q['line']=-number(q['line'])
 if q.get('teamIds'):q['teamIds']=q['teamIds'][::-1]
 return q

def espn_extra_quotes(book,name,source,checked,sport):
 # Only import explicit paired odds and a verified line. Do not turn a
 # bare spread, a prediction, or the favourite's line into a quote.
 if sport not in ('football','basketball'):return []
 unit='goals' if sport=='football' else 'points'
 result=[]
 def append(market,phase,line,raw):
  prices=[american(v) if isinstance(v,(int,float,str)) and number(v) is not None and abs(number(v))>=100 else None for v in raw]
  if line is None or not all(p and p>1 for p in prices):return
  if market=='totals' and line<0:return
  result.append({'market':market,'period':'match','unit':unit,'line':line,'sides':[{'price':p,'bookmaker':name} for p in prices],'sameBookmaker':True,'provider':'ESPN','source':source,'checkedAt':checked,'phase':phase})
 for phase in ('current','close','open'):
  # ESPN nested scoreboard fields carry the side-specific signed line.
  home=number(nested(book,'pointSpread','home',phase,'line'));away=number(nested(book,'pointSpread','away',phase,'line'))
  if home is not None and away is not None and abs(home+away)<1e-8:
   append('handicap',phase,home,[nested(book,'pointSpread',side,phase,'odds') for side in ('home','away')])
  over=number(nested(book,'total','over',phase,'line'));under=number(nested(book,'total','under',phase,'line'))
  if over is not None and under is not None and abs(over-under)<1e-8:
   append('totals',phase,over,[nested(book,'total',side,phase,'odds') for side in ('over','under')])
 # Legacy headline fields: only explicit prices and exactly one favourite
 # can prove which side owns the negative headline spread.
 h=nested(book,'homeTeamOdds','favorite');a=nested(book,'awayTeamOdds','favorite');line=number(book.get('spread'))
 if not any(q['market']=='handicap' and q['phase']=='current' for q in result) and line is not None and (line==0 or (line<0 and isinstance(h,bool) and isinstance(a,bool) and h!=a)):
  append('handicap','source_display',line if line==0 or h else -line,[nested(book,side,'spreadOdds') for side in ('homeTeamOdds','awayTeamOdds')])
 if not any(q['market']=='totals' and q['phase']=='current' for q in result):
  append('totals','source_display',number(book.get('overUnder')),[book.get('overOdds'),book.get('underOdds')])
 return result

def espn_quotes(comp,source,checked,sport=None):
 result=[]
 for book in comp.get('odds') or []:
  if not isinstance(book,dict):continue
  name=nested(book,'provider','displayName') or nested(book,'provider','name')
  if not name:continue
  result.extend(espn_extra_quotes(book,name,source,checked,sport))
  market=book.get('moneyline') or {}
  for phase in ['current','close','open']:
   raw=[nested(market,s,phase,'odds') for s in ['home','away']];prices=[american(v) for v in raw]
   if all(v and v>1 for v in prices):
    result.append({'sides':[{'price':p,'bookmaker':name,'american':str(r)}for p,r in zip(prices,raw)],'draw':american(nested(market,'draw',phase,'odds')),'drawBookmaker':name,'market':'match_winner','phase':phase,'sameBookmaker':True,'provider':'ESPN','source':source,'checkedAt':checked});break
  else:
   prices=[american(nested(book,s,'moneyLine')) for s in ['homeTeamOdds','awayTeamOdds']]
   if all(v and v>1 for v in prices):result.append({'sides':[{'price':p,'bookmaker':name}for p in prices],'market':'match_winner','phase':'source_display','sameBookmaker':True,'provider':'ESPN','source':source,'checkedAt':checked})
 return result

def bind_espn_football_current(row,event,competition):
 # Upgrade evidence only while parsing the same native scoreboard response.
 # A historical close/open or generic headline is never current evidence.
 def positive(v):return isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v) is not None
 sid=event.get('id')
 if not positive(sid) or row.get('id')!='espn-football-'+sid or row.get('provider')!='ESPN' or row.get('status')!='scheduled' or row.get('kickoffConfirmed') is False:return 0
 if row.get('sourceConflicts') or row.get('supplemental') or event.get('competitions')!=[competition] or competition.get('id')!=sid:return 0
 source=row.get('source')
 if not isinstance(source,str) or not re.fullmatch(r'https://www\.espn\.com/[^\s#]*(?:gameId/|gameId=)'+sid+r'(?:[/&?][^\s#]*)?',source):return 0
 status=nested(competition,'status','type')
 if not isinstance(status,dict) or status.get('state')!='pre' or status.get('completed') is not False or any(x in str(status.get('name','')).upper() for x in ('CANCEL','POSTPON','SUSPEND')):return 0
 if competition.get('timeValid') is not True:return 0
 def instant(v):
  try:
   t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
   return t if t.tzinfo is not None else None
  except (ValueError,TypeError,AttributeError):return None
 kick=instant(row.get('start'));checked=instant(row.get('checkedAt'))
 if not kick or not checked or checked>=kick or instant(event.get('date'))!=kick or instant(competition.get('date'))!=kick:return 0
 people=competition.get('competitors')
 if not isinstance(people,list) or len(people)!=2 or not all(isinstance(p,dict) for p in people) or {p.get('homeAway') for p in people}!={'home','away'}:return 0
 ordered=sorted(people,key=lambda p:p['homeAway']=='away')
 ids=[p.get('id') for p in ordered]
 if not all(positive(v) for v in ids) or ids[0]==ids[1] or ids!=[row.get('aId'),row.get('bId')] or any(nested(p,'team','id')!=p['id'] for p in ordered):return 0
 if [nested(p,'team','displayName') for p in ordered]!=[row.get('a'),row.get('b')]:return 0
 def named(v):
  return BADMINTON_QUALITY['bookmaker_key'](v) if isinstance(v,str) else None
 def american_leg(v):
  return type(v) in (int,float,str) and number(v) is not None and abs(number(v))>=100 and american(v) is not None
 groups={}
 for b in competition.get('odds') or []:
  if not isinstance(b,dict):continue
  name=nested(b,'provider','displayName') or nested(b,'provider','name');key=named(name)
  if not key or key in ('undefined','none','null','tbd'):continue
  legs=[nested(b,'moneyline',k,'current') for k in ('home','draw','away')]
  if not all(isinstance(v,dict) and american_leg(v.get('odds')) for v in legs):
   groups.setdefault(key,[]).append(None);continue
  if any(v.get('inPlay') is True or v.get('phase') not in (None,'','current','prematch') or v.get('stage') not in (None,'','prematch') or v.get('observationBasis') in ('last_price_change','historical') for v in [b,*legs]):
   groups.setdefault(key,[]).append(None);continue
  groups.setdefault(key,[]).append(tuple(american(v['odds']) for v in legs))
 count=0
 for q in row.get('priceQuotes',[]):
  if not isinstance(q,dict) or q.get('provider')!='ESPN' or q.get('source')!=source or q.get('checkedAt')!=row.get('checkedAt') or q.get('market')!='match_winner' or q.get('phase')!='current' or q.get('sameBookmaker') is not True:continue
  sides=q.get('sides')
  if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(v,dict) for v in sides):continue
  books=[named(sides[0].get('bookmaker')),named(q.get('drawBookmaker')),named(sides[1].get('bookmaker'))]
  if not books[0] or len(set(books))!=1:continue
  prices=(sides[0].get('price'),q.get('draw'),sides[1].get('price'))
  candidates=groups.get(books[0],[])
  if not candidates or any(v!=prices for v in candidates):continue
  q.update(sourceMatchId=sid,identityVerified=True,stage='prematch',period='match',
   observationBasis='market_polled_at',rowBinding={k:row[k] for k in ('id','provider','aId','bId','start')})
  count+=1
 return count

def score24_quotes(raw,source,checked):
 sides={}
 for market in raw.get('markets',[]):
  key=market.get('name');p=number(market.get('value'));book=market.get('bookmaker',{}).get('name')
  if key in ['w1','w2','x'] and p and p>1 and book:sides[key]={'price':p,'bookmaker':book}
 if not all(k in sides for k in ['w1','w2']):return []
 return [{'sides':[sides['w1'],sides['w2']],'draw':sides.get('x',{}).get('price'),'drawBookmaker':sides.get('x',{}).get('bookmaker'),'market':'match_winner','phase':'source_display','sameBookmaker':sides['w1']['bookmaker']==sides['w2']['bookmaker'],'provider':'Scores24','source':source,'checkedAt':checked}]
def badminton_verified_pair(q):
 if not isinstance(q,dict) or q.get('identityVerified') is not True or q.get('sameBookmaker') is False:return False
 sides=q.get('sides')
 if not isinstance(sides,list) or len(sides)!=2:return False
 def book(s):
  name=s.get('bookmaker') if isinstance(s,dict) else None
  return BADMINTON_QUALITY['bookmaker_key'](name)
 return bool(book(sides[0]) and book(sides[0])==book(sides[1]))
VOLLEYBALL_FRESH_PAIR=runpy.run_path(str(ROOT/'scripts/volleyball-column-audit.py'))['fresh_pair']

def volleyball_named_current(row,q,now):
 # Preference only: use the same daily freshness audit and require
 # explicit fixture identity before preferring a named observation.
 if not isinstance(q,dict) or q.get('market')!='match_winner' or q.get('identityVerified') is not True:return False
 if q.get('bookmakerStatus')=='not_disclosed' or q.get('sameBookmaker') is not True:return False
 sides=q.get('sides')
 if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(v,dict) for v in sides):return False
 if not all(isinstance(v.get('bookmaker'),str) and v['bookmaker'].strip().casefold() not in ('','none','null','tbd','undefined','ไม่ระบุ','ไม่มีข้อมูล') for v in sides):return False
 if not isinstance(q.get('source'),str) or not q['source'].startswith('https://'):return False
 if 'rowBinding' in q:
  b=q['rowBinding']
  if not isinstance(b,dict) or set(b)!={'id','provider','aId','bId','start'} or any(not row.get(k) or row[k]!=v for k,v in b.items()):return False
 if q.get('provider')=='Scores24':
  sid=q.get('sourceMatchId');ids=q.get('teamIds');original=q.get('sourceTeamIds')
  if not isinstance(sid,str) or not sid or not isinstance(ids,list) or len(ids)!=2 or ids[0]==ids[1] or not isinstance(original,list) or original not in (ids,ids[::-1]):return False
  if not any(isinstance(c,dict) and c.get('provider')=='Scores24' and str(c.get('providerMatchId'))==sid and c.get('teamIds')==ids and c.get('sourceTeamIds')==original for c in row.get('sourceContexts',[]) or []):return False
 elif 'rowBinding' not in q:return False
 return VOLLEYBALL_FRESH_PAIR(dict(row,prices=[v.get('price') for v in sides],priceInfo=q),now)

def football_bound_prematch_triplet(row,q,now):
 # Only retain existing exact source evidence, never upgrade a legacy quote.
 if not isinstance(q,dict) or row.get('status')!='scheduled' or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return False
 if q.get('identityVerified') is not True or q.get('sameBookmaker') is not True or q.get('conflict') or q.get('sourceConflicts') or q.get('inPlay') is True:return False
 if q.get('market')!='match_winner' or q.get('stage')!='prematch' or q.get('period')!='match' or q.get('phase') not in ('current','source_display','prematch') or q.get('observationBasis')!='market_polled_at':return False
 kick=FOOTBALL['instant'](row.get('start'));t=FOOTBALL['instant'](q.get('checkedAt'))
 if not kick or not t or not t<=now<kick or now-t>dt.timedelta(hours=24):return False
 ids=[row.get('aId'),row.get('bId')]
 if not all(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v) for v in ids) or ids[0]==ids[1]:return False
 p=q.get('provider');sid=q.get('sourceMatchId');source=q.get('source')
 if p not in ('ESPN','Scores24') or p!=row.get('provider') or not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or row.get('id')!=('espn' if p=='ESPN' else 'scores24')+'-football-'+sid or source!=row.get('source'):return False
 binding=q.get('rowBinding');keys={'id','provider','aId','bId','start'}
 if not isinstance(binding,dict) or set(binding)!=keys or any(binding[k]!=row.get(k) for k in keys):return False
 if p=='ESPN':
  if not isinstance(source,str) or not re.fullmatch(r'https://www\.espn\.com/[^\s#]*(?:gameId/|gameId=)'+sid+r'(?:[/&?][^\s#]*)?',source) or q.get('phase')!='current':return False
  if not isinstance(binding,dict) or set(binding)!=keys or any(binding[k]!=row.get(k) for k in keys):return False
 else:
  if not isinstance(source,str) or not re.fullmatch(r'https://scores24\.live/en/soccer/m-[a-zA-Z0-9-]+',source) or q.get('phase')!='source_display':return False
  if binding is not None and (not isinstance(binding,dict) or set(binding)!=keys or any(binding[k]!=row.get(k) for k in keys)):return False
  if q.get('teamIds')!=ids or q.get('sourceTeamIds') not in (ids,ids[::-1]):return False
  contexts=[c for c in row.get('sourceContexts',[]) or [] if isinstance(c,dict) and c.get('provider')==p and str(c.get('providerMatchId'))==sid]
  if len(contexts)!=1 or any(contexts[0].get(k)!=q.get(k) for k in ('teamIds','sourceTeamIds','source')):return False
 sides=q.get('sides')
 if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(v,dict) for v in sides):return False
 values=[sides[0].get('price'),q.get('draw'),sides[1].get('price')]
 if not all(type(v) in (int,float) and math.isfinite(v) and 1<v<100000 for v in values):return False
 books=[BADMINTON_QUALITY['bookmaker_key'](v) for v in (sides[0].get('bookmaker'),q.get('drawBookmaker'),sides[1].get('bookmaker'))]
 return bool(books[0] and len(set(books))==1 and books[0] not in ('none','null','undefined','tbd'))

def select_price(row,now=None):
 offers=row.get('priceQuotes',[])
 if '-football-' in str(row.get('id','')) and row.get('status')=='scheduled':
  clock=now or dt.datetime.now(dt.timezone.utc)
  offers=list(offers) if isinstance(offers,list) else []
  old=row.get('priceInfo')
  if football_bound_prematch_triplet(row,old,clock) and row.get('prices')==[v['price'] for v in old['sides']] and old not in offers:
   offers.append(old);row['priceQuotes']=offers
 if '-volleyball-' in str(row.get('id','')):
  clock=now or dt.datetime.now(dt.timezone.utc)
  offers=list(offers) if isinstance(offers,list) else []
  q=row.get('priceInfo')
  if row.get('status') in ('scheduled','live') and volleyball_named_current(row,q,clock) and row.get('prices')==[v.get('price') for v in q['sides']] and q not in offers:
   # Archive projection can set priceInfo independently of the offer list.
   # Preserve its original binding and timestamp before choosing a quote.
   offers.append(q)
   row['priceQuotes']=offers

 if '-badminton-' in str(row.get('id','')):
  clock=now or dt.datetime.now(dt.timezone.utc)
  offers=list(offers) if isinstance(offers,list) else []
  if row.get('status') in ('scheduled','live'):
   # Independently verified selected evidence remains a candidate even
   # when the offer list contains newer unnamed or unrelated observations.
   q=row.get('priceInfo')
   if (not row.get('sourceConflicts') and isinstance(q,dict)
       and not q.get('sourceConflicts') and not q.get('conflict')
       and BADMINTON_QUALITY['selected_quote_state'](row,clock) in ('fresh','stale')
       and q not in offers):
    offers.append(q);row['priceQuotes']=offers
  good=[o for o in offers if isinstance(o,dict) and o.get('market')=='match_winner' and isinstance(o.get('sides'),list) and len(o['sides'])==2 and all(isinstance(v,dict) and BADMINTON_QUALITY['valid_price'](v.get('price')) for v in o['sides'])]
  if not good and row.get('status') in ('scheduled','live'):
   row['prices']=[None,None];row.pop('priceInfo',None)
   return row
 else:
  if '-volleyball-' in str(row.get('id','')):
   good=[o for o in offers if isinstance(o,dict) and o.get('market')=='match_winner' and isinstance(o.get('sides'),list) and len(o['sides'])==2 and all(isinstance(v,dict) and type(v.get('price')) in (int,float) and 1<v['price']<100000 for v in o['sides'])]
  else:
   good=[o for o in offers if o.get('market')=='match_winner' and len(o.get('sides',[]))==2 and all(isinstance(s.get('price'),(int,float)) and s['price']>1 for s in o['sides'])]
 if good:
  def quote_time(o):
   try:return dt.datetime.fromisoformat(o.get('checkedAt','').replace('Z','+00:00')).timestamp()
   except (TypeError,ValueError):return -1
  if '-badminton-' in str(row.get('id','')):
   # Prefer an independently verified same-bookmaker pair; keep legacy
   # observations as historical evidence, not as a mixed verified pair.
   good=[q for q in good if BADMINTON_BINDING(row,q)]
   verified=[q for q in good if badminton_verified_pair(q)]
   current=[q for q in verified if not q.get('sourceConflicts') and not q.get('conflict') and BADMINTON_QUALITY['quote_state'](q,clock) in ('fresh','stale') and BADMINTON_QUALITY['phase_compatible'](row,q)]
   closed=[q for q in verified if q.get('phase') in ('close','closing')]
   if row.get('status') in ('scheduled','live'):
    # Only current, stage-compatible observations are selectable as active
    # prices. Retain unverified, historical and mismatched-stage offers
    # in priceQuotes for audit, without presenting them as active prices.
    pool=current if not row.get('sourceConflicts') else []
   else:pool=closed or verified or good
   if not pool:
    row['prices']=[None,None];row.pop('priceInfo',None)
    return row
   best=max(pool,key=quote_time)
  elif any('-'+sport+'-' in str(row.get('id','')) for sport in ('volleyball','basketball')) and row.get('status') in ('scheduled','live'):
   clock=now or dt.datetime.now(dt.timezone.utc)
   current=[q for q in good if volleyball_named_current(row,q,clock)]
   # Keep unnamed observations in the quote history. They must not
   # outrank a fresh, independently bound named pair.
   best=max(current or good,key=lambda o:(quote_time(o),o.get('sameBookmaker',False),o.get('phase')=='close'))
  elif '-football-' in str(row.get('id','')) and row.get('status')=='scheduled':
   # Preserve a complete native triplet when a newer legacy observation
   # lacks a complete same-bookmaker set. Never suppress a newer complete
   # legacy set solely because it has less binding evidence.
   verified=[q for q in good if football_bound_prematch_triplet(row,q,clock)]
   def complete_legacy(q):
    binding=q.get('rowBinding')
    if binding is not None and (not isinstance(binding,dict) or any(binding.get(k)!=row.get(k) for k in ('id','aId','bId','start')) or ('provider' in binding and binding['provider']!=row.get('provider'))):return False
    if q.get('period') not in (None,'','match'):return False
    t=FOOTBALL['instant'](q.get('checkedAt'));kick=FOOTBALL['instant'](row.get('start'))
    if not t or not kick or not t<=clock<kick or q.get('identityVerified') is False or q.get('sameBookmaker') is not True or q.get('conflict') or q.get('sourceConflicts') or q.get('phase') not in ('current','source_display','prematch') or q.get('stage') not in (None,'','prematch') or q.get('inPlay') is True or q.get('observationBasis')=='last_price_change':return False
    draw=q.get('draw')
    if type(draw) not in (int,float) or not math.isfinite(draw) or not 1<draw<100000:return False
    books=[BADMINTON_QUALITY['bookmaker_key'](v) for v in (q['sides'][0].get('bookmaker'),q.get('drawBookmaker'),q['sides'][1].get('bookmaker'))]
    return bool(books[0] and len(set(books))==1)
   if verified:
    pool=verified+[q for q in good if complete_legacy(q)]
    best=max(pool,key=lambda q:(quote_time(q),football_bound_prematch_triplet(row,q,clock)))
    if football_bound_prematch_triplet(row,best,clock) and clock-FOOTBALL['instant'](best['checkedAt'])>dt.timedelta(hours=1):
     best={**best,'retainedPrematch':True}
   else:best=max(good,key=lambda o:(quote_time(o),o.get('sameBookmaker',False),o.get('phase')=='close'))
  else:best=max(good,key=lambda o:(quote_time(o),o.get('sameBookmaker',False),o.get('phase')=='close'))
  row['prices']=[s['price'] for s in best['sides']];row['priceInfo']=best
 return row

def espn_standings(doc,sport,source,checked):
 rows=[];season=doc.get('season',{});year=season.get('year');league_name=doc.get('name','')
 def walk(node):
  table=node.get('standings',{});scope=node.get('name') or table.get('displayName') or league_name
  for entry in table.get('entries',[]):
   stats={}
   for stat in entry.get('stats',[]):
    key=stat.get('type','').lower()
    if key and '_' not in key:stats.setdefault(key,stat)
   rank=number(stats.get('rank',stats.get('playoffseed',{})).get('value'));rank=int(rank) if rank and rank>0 and rank.is_integer() else None
   pts=number(stats.get('points',{}).get('value')) if sport in ['football','volleyball'] else None
   team=entry['team'];rows.append({'teamId':str(team['id']),'name':team['displayName'],'aliases':list({team.get(k) for k in ['displayName','shortDisplayName','location'] if team.get(k)}),'rank':rank,'points':pts,'wins':number(stats.get('wins',{}).get('value')),'losses':number(stats.get('losses',{}).get('value')),'record':stats.get('total',stats.get('overall',{})).get('displayValue'),'scope':scope,'league':league_name,'season':season.get('displayName') or str(year or ''),'seasonYear':year,'unit':'points' if pts is not None else 'season_record','provider':'ESPN','source':source,'checkedAt':checked,'gender':'women' if '/womens-' in source or '/wnba/' in source else 'men' if '/mens-' in source or '/nba/' in source else None,'basis':'latest_verified_table','views':STATS['espn'](entry,sport)})
   if sport=='basketball':
    # Mirror the validated overall record, so legacy top-level W/L values
    # cannot resurrect a rejected or contradictory view.
    record=rows[-1];overall=record['views']['overall']
    for k in ('wins','losses','draws','played'):record[k]=overall[k]
   if sport=='football':
    # All legacy daily columns use the same validated overall observation.
    record=rows[-1];overall=record['views']['overall']
    for k in ('rank','points','wins','draws','losses','played','record'):record[k]=overall[k]
    for k,source_key in (('goalsFor','for'),('goalsAgainst','against'),('goalDifference','difference')):record[k]=overall[source_key]
    record['unit']='points' if record['points'] is not None else 'season_record'
  for child in node.get('children',[]):walk(child)
 walk(doc);return rows

def volleyball_table_count(value,positive=False):
 # Preserve explicit zero counts; never turn a boolean or fractional rank
 # into a league position. Only nonnegative integral source values qualify.
 if isinstance(value,bool):return None
 n=number(value)
 return int(n) if n is not None and 0<=n<1e9 and n.is_integer() and (not positive or n>0) else None

def score24_standings(payload,sport,slug,source,checked):
 if payload.get('uniqueTournament')!=slug:raise ValueError('Standing league identity mismatch')
 rows=[]
 for table in payload.get('tables',[]):
  for entry in table.get('items',[]):
   if entry.get('leagueSlug')!=slug or entry.get('sportSlug')!=sport:continue
   team=entry.get('team',{});rank=number(entry.get('positionTotal') if entry.get('positionTotal') is not None else entry.get('position'));points=number(entry.get('pointsTotal'))
   if sport=='volleyball':
    tid=team.get('id');name=team.get('name');scope=table.get('leagueTableName') or entry.get('leagueTableName');season=entry.get('seasonName') or str(payload.get('season') or '')
    if type(tid) not in (str,int) or str(tid).strip().casefold() in ('','0','-1','-2','none','null','unknown','undefined') or not isinstance(name,str) or not name.strip():continue
    rank=volleyball_table_count(entry.get('positionTotal') if entry.get('positionTotal') is not None else entry.get('position'),True)
    points=volleyball_table_count(entry.get('pointsTotal'));wins=volleyball_table_count(entry.get('winTotal'));losses=volleyball_table_count(entry.get('lossTotal'))
    if rank is None and (not isinstance(scope,str) or not scope.strip() or not season.strip() or all(v is None for v in (points,wins,losses))):continue
    views=STATS['scores24'](entry,sport)
    for view in views.values():
     for k in ('rank','points','wins','losses','played','draws'):
      view[k]=volleyball_table_count(view.get(k),k=='rank')
    # Direct raw fields remain authoritative (the general view parser
    # converts booleans to numbers, so explicitly restore validated values).
    views['overall'].update(rank=rank,points=points,wins=wins,losses=losses)
    if wins is None or losses is None:views['overall']['played']=volleyball_table_count(entry.get('matchesTotal'))
    rows.append({'teamId':str(tid),'name':name,'rank':rank,'points':points,'wins':wins,'losses':losses,'scope':scope,'league':entry.get('leagueTableName'),'season':season,'unit':'points' if points is not None else 'season_record','provider':'Scores24','source':source,'checkedAt':checked,'gender':{'male':'men','female':'women','M':'men','F':'women'}.get(team.get('gender')),'basis':'latest_verified_table','slug':team.get('slug'),'views':views,'recentMatches':STATS['recent'](entry.get('matches',[])),'volleyballStanding':True})
    continue
   if sport=='basketball':
    # The source can expose a coherent season record before ranking a team.
    # Preserve missing rank as None; never convert invalid raw counts to zero.
    tid=team.get('id');name=team.get('name');scope=table.get('leagueTableName') or entry.get('leagueTableName');season=entry.get('seasonName') or str(payload.get('season') or '')
    if type(tid) not in (str,int) or str(tid).strip().casefold() in ('','0','-1','-2','none','null','unknown','undefined') or not isinstance(name,str) or not name.strip():continue
    raw_rank=entry.get('positionTotal') if entry.get('positionTotal') is not None else entry.get('position')
    rank=volleyball_table_count(raw_rank,True)
    if raw_rank is not None and rank is None and not (type(raw_rank) in (int,float,str) and number(raw_rank)==0):continue
    views=STATS['scores24'](entry,sport)
    for view,suffix in [('overall','Total'),('home','Home'),('away','Away')]:
     normalized=views[view]
     for key,raw_key in [('wins','win'),('losses','loss'),('draws','draw'),('played','matches')]:
      normalized[key]=volleyball_table_count(entry.get(raw_key+suffix))
     w,l,d,p=(normalized[k] for k in ('wins','losses','draws','played'))
     invalid=any(entry.get(raw+suffix) is not None and normalized[k] is None for k,raw in [('wins','win'),('losses','loss'),('draws','draw'),('played','matches')])
     # Recover a missing W/L count only from an explicit zero-draw
     # record and the same source's played count in this very table scope.
     # No deduction from percentages, rankings or other observations.
     if not invalid and d==0 and p is not None and 0<p<=1000000 and (w is None)!=(l is None):
      known=w if w is not None else l
      if 0<=known<=p:
       w=p-l if w is None else w
       l=p-w if l is None else l
       normalized.update(wins=w,losses=l,recordRecoveryBasis='explicit_played_and_zero_draws')
      else:invalid=True
     if invalid or (d is not None and d!=0) or (w is not None and l is not None and (w+l>1000000 or p is not None and p!=w+l)):
      normalized.update(wins=None,losses=None,draws=None,played=None)
     elif w is not None and l is not None:
      normalized.update(draws=0,played=w+l if p is None else p)
    overall=views['overall'];overall['rank']=rank
    record={'teamId':str(tid),'name':name,'rank':rank,'points':None,'wins':overall['wins'],'losses':overall['losses'],'scope':scope,'league':entry.get('leagueTableName'),'season':season,'unit':'season_record','provider':'Scores24','source':source,'checkedAt':checked,'gender':{'male':'men','female':'women','M':'men','F':'women'}.get(team.get('gender')),'basis':'latest_verified_table','slug':team.get('slug'),'views':views,'recentMatches':STATS['recent'](entry.get('matches',[])),'basketballStanding':True}
    if rank is None and (not isinstance(scope,str) or not scope.strip() or not isinstance(season,str) or not season.strip() or not STATS['basketball_verified_record'](record)):continue
    rows.append(record);continue
   if not team.get('id') or not rank or rank<=0:continue
   rows.append({'teamId':str(team['id']),'name':team.get('name'),'rank':int(rank),'points':points,'wins':number(entry.get('winTotal')),'losses':number(entry.get('lossTotal')),'scope':table.get('leagueTableName') or entry.get('leagueTableName'),'league':entry.get('leagueTableName'),'season':entry.get('seasonName') or str(payload.get('season','')),'unit':'points' if points is not None else 'season_record','provider':'Scores24','source':source,'checkedAt':checked,'gender':{'male':'men','female':'women','M':'men','F':'women'}.get(team.get('gender')),'basis':'latest_verified_table','slug':team.get('slug'),'views':STATS['scores24'](entry,'football'if sport=='soccer'else sport),'recentMatches':STATS['recent'](entry.get('matches',[]))})
 return rows

def basketball_unique_standing(records):
 # A repeated alias/team ID is usable only when its complete standing
 # evidence agrees. Never choose one of conflicting group/season records.
 if not records or any(not isinstance(r,dict) for r in records):return None
 fields=('teamId','rank','scope','season','seasonId','seasonYear','gender','provider','source','basis','points','wins','losses','draws','played','views')
 signatures={json.dumps([r.get(k) for k in fields],sort_keys=True) for r in records}
 if len(signatures)!=1:return None
 # Identical standing values may have different observation times.
 # Retain the newest actual observation, rather than inventing freshness.
 def observed(r):
  try:
   t=dt.datetime.fromisoformat(r['checkedAt'].replace('Z','+00:00'))
   return t if t.tzinfo is not None and t<=dt.datetime.now(dt.timezone.utc) else None
  except (KeyError,TypeError,ValueError,AttributeError):return None
 checked=[(observed(r),r) for r in records]
 if any(t is None for t,r in checked):return None
 return max(checked,key=lambda x:x[0])[1]

def volleyball_unique_standing(records):
 # Accept equivalent duplicates only. Equal rank alone cannot establish
 # that points, wins/losses, group, season or observation evidence agree.
 if not records or any(not isinstance(r,dict) for r in records):return None
 def evidence(r):
  return {k:v for k,v in r.items() if k not in ('aliases','name')}
 first=evidence(records[0])
 if any(evidence(r)!=first for r in records[1:]):return None
 r=records[0]
 # A retained record is not evidence if its observation is malformed or
 # from the future. Do not manufacture a new observation timestamp.
 try:
  observed=dt.datetime.fromisoformat(r['checkedAt'].replace('Z','+00:00'))
  if observed.utcoffset() is None or observed>dt.datetime.now(dt.timezone.utc):return None
 except (KeyError,TypeError,ValueError,AttributeError):return None
 if not isinstance(r.get('teamId'),str) or not r['teamId'].strip() or r['teamId'].strip().casefold() in ('0','-1','-2','none','null','unknown','undefined'):return None
 return r

def volleyball_pair_scope(pair,row):
 # Alias lookup must not mix groups, seasons or gender just because the
 # competition display name is shared. Require comparable table evidence.
 a,b=pair
 keys=('provider','source','scope','season','seasonYear','seasonId','gender','basis','checkedAt')
 if any(a.get(k)!=b.get(k) for k in keys):return False
 if not all(a.get(k) for k in ('provider','source','scope','checkedAt')) or not any(a.get(k) for k in ('season','seasonYear','seasonId')) or a.get('basis')!='latest_verified_table':return False
 if a.get('gender') not in ('men','women') or row.get('gender')!=a['gender']:return False
 return True

def volleyball_native_context_valid(row,ctx,table):
 # Native IDs are authoritative only in the matching provider/league scope.
 # Cross-provider contexts must have two verified, distinct source IDs and
 # explicitly name the same league. Never infer a context from a stale row ID.
 if row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('timeValid') is False:return False
 def valid_id(v):
  return (type(v) is int and v>0) or (isinstance(v,str) and v.strip()==v and v.casefold() not in ('','0','-1','-2','unknown','none','null','undefined','n/a','tbd','-','—') and not re.fullmatch(r'-[0-9]+',v))
 ids=ctx.get('teamIds')
 if not isinstance(ids,list) or len(ids)!=2 or not all(valid_id(v) for v in ids) or str(ids[0])==str(ids[1]):return False
 if not all(valid_id(row.get(k)) for k in ('aId','bId')) or str(row['aId'])==str(row['bId']):return False
 provider=ctx.get('provider')
 if not provider or provider!=table.get('provider') or table.get('sport')!='volleyball':return False
 name=league(row.get('competition'))
 if not name or league(ctx.get('leagueName'))!=name or league(table.get('leagueName'))!=name:return False
 if provider==row.get('provider') and [str(v) for v in ids]!=[str(row['aId']),str(row['bId'])]:return False
 if row.get('gender') and table.get('gender') and row['gender']!=table['gender']:return False
 return True

def volleyball_native_standing_valid(record,row,table):
 # A matching native team ID does not authorize a cached record whose
 # provenance belongs to another provider, table or gender.
 if not isinstance(record,dict) or record.get('provider')!=table.get('provider') or record.get('source')!=table.get('source'):return False
 if not isinstance(record.get('source'),str) or not record['source'].startswith('https://') or record.get('basis')!='latest_verified_table':return False
 if not record.get('scope') or not any(record.get(k) for k in ('season','seasonYear','seasonId')):return False
 if record.get('gender') not in ('men','women',None):return False
 if any(g and record.get('gender') and g!=record['gender'] for g in (row.get('gender'),table.get('gender'))):return False
 return True

def unique_record(rows,team_id,sport=None):
 records=[r for r in rows if isinstance(r,dict) and r.get('teamId')==str(team_id)]
 if not records:return None
 if sport=='volleyball' or any(r.get('volleyballStanding') is True for r in records):
  return volleyball_unique_standing(records)
 unique={(r['rank'],r.get('points'),r.get('scope'),r.get('season'))for r in records}
 if sport=='basketball' or any(r.get('basketballStanding') is True for r in records):
  return basketball_unique_standing(records)
 return records[0] if len(unique)==1 else None

def record_gender(r):
 if r.get('gender'):return r['gender']
 source=r.get('source','')
 return 'women' if '/womens-' in source or '/wnba/' in source else 'men' if '/mens-' in source or '/nba/' in source else None

def read_state():return json.loads(gzip.decompress(STATE.read_bytes())) if STATE.exists() else {'tables':{},'offers':{},'contexts':{}}
def merge_offers(state,row_id,quotes):
 # Replace a provider's latest snapshot only; retain other providers when one returns no prices.
 if not quotes:return
 providers={q.get('provider')for q in quotes}
 state.setdefault('offers',{})[row_id]=[q for q in state['offers'].get(row_id,[])if q.get('provider')not in providers]+quotes

def apply_event_metadata(row,state):
 meta=state.get('eventMetadata',{}).get(row['id'],{});binding=meta.get('rowBinding')
 if binding and all(binding.get(k)==row.get(k)for k in ['id','provider','aId','bId','start']):
  if row.get('competition')!=meta['competition']:row.setdefault('competitionOriginal',row.get('competition'));row['competition']=meta['competition']
  row['competitionEvidence']={k:meta[k]for k in ['source','checkedAt']}
 if row.get('competitionEvidence'):
  for ctx in row.get('sourceContexts',[]):
   if league(ctx.get('leagueName'))!=league(row['competition']):ctx['tableEligible']=False
 return row

def merge_badminton_exact_offer(state,row,quote):
 # An unnamed exact-event response must not replace independently
 # verified named board evidence for the same event and side orientation.
 retained=[]
 stamp=BADMINTON_QUALITY['timestamp'](quote.get('checkedAt'))
 kickoff=BADMINTON_QUALITY['timestamp'](row.get('start'))
 sid=quote.get('sourceMatchId');ids=quote.get('teamIds');original=quote.get('sourceTeamIds')
 binding={k:row.get(k) for k in ('id','provider','aId','bId','start')}
 if (row.get('status')=='scheduled' and not row.get('sourceConflicts')
     and all(isinstance(v,str) and v.strip() for v in binding.values())
     and stamp and kickoff and stamp<kickoff
     and quote.get('provider')=='Scores24' and quote.get('market')=='match_winner'
     and quote.get('identityVerified') is True and quote.get('bookmakerStatus')=='not_disclosed'
     and quote.get('sameBookmaker') is not False
     and re.fullmatch(r'https://scores24\.live/en/badminton/m-[A-Za-z0-9-]+',str(quote.get('source','')))
     and isinstance(sid,str) and sid and isinstance(ids,list) and len(ids)==2 and ids[0]!=ids[1]
     and isinstance(original,list) and len(original)==2 and set(original)==set(ids)
     and quote.get('phase')=='source_display' and BADMINTON_QUALITY['phase_compatible'](row,quote)
     and not quote.get('sourceConflicts') and not quote.get('conflict')):
  for old in state.get('offers',{}).get(row['id'],[]):
   if not isinstance(old,dict) or old.get('provider')!='Scores24' or old.get('rowBinding')!=binding or old.get('sourceMatchId')!=sid or old.get('teamIds')!=ids or old.get('sourceTeamIds')!=original:continue
   if old.get('sourceConflicts') or old.get('conflict') or old.get('sameBookmaker') is not True:continue
   # A previously named response from the identical exact endpoint is
   # independent evidence too. Retain it, never copy its name to the new quote.
   if old.get('source')!=quote.get('source') and not re.fullmatch(r'https://scores24\.live/en/badminton/odds(?:\?date=\d{4}-\d{2}-\d{2})?',str(old.get('source',''))):continue
   if BADMINTON_QUALITY['quote_state'](old,stamp)!='fresh' or not BADMINTON_QUALITY['phase_compatible'](row,old):continue
   retained.append(old)
 merge_offers(state,row['id'],[quote]+retained)
 return len(retained)

def merge_volleyball_exact_offer(state,row,quote):
 # Exact event responses frequently omit the bookmaker. They must not
 # erase a still-current, separately verified named board observation.
 # Keep both original observations; never copy a bookmaker into a quote.
 retained=[]
 def instant(v):
  try:
   t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
   return t if t.tzinfo is not None else None
  except (TypeError,ValueError,AttributeError):return None
 stamp=instant(quote.get('checkedAt'));kickoff=instant(row.get('start'))
 sid=quote.get('sourceMatchId');ids=quote.get('teamIds')
 binding={k:row.get(k) for k in ('id','provider','aId','bId','start')}
 if (row.get('status')=='scheduled' and not row.get('sourceConflicts')
     and all(binding.values()) and stamp and kickoff and stamp<kickoff
     and quote.get('provider')=='Scores24' and quote.get('market')=='match_winner'
     and quote.get('identityVerified') is True and quote.get('bookmakerStatus')=='not_disclosed'
     and isinstance(sid,str) and sid and isinstance(ids,list) and len(ids)==2 and ids[0]!=ids[1]
     and quote.get('phase')=='source_display' and not quote.get('inPlay')
     and not quote.get('sourceConflicts') and not quote.get('conflict')):
  for old in state.get('offers',{}).get(row['id'],[]):
   if not isinstance(old,dict):continue
   if (old.get('provider')!='Scores24' or old.get('market')!='match_winner'
       or old.get('identityVerified') is not True or old.get('sameBookmaker') is not True
       or old.get('rowBinding')!=binding or old.get('sourceMatchId')!=sid
       or old.get('teamIds')!=ids or old.get('sourceTeamIds')!=quote.get('sourceTeamIds')
       or old.get('phase')!='source_display' or old.get('inPlay') or old.get('sourceConflicts') or old.get('conflict')):continue
   if not re.fullmatch(r'https://scores24\.live/en/volleyball/odds(?:\?date=\d{4}-\d{2}-\d{2})?',str(old.get('source',''))):continue
   if old.get('stage') not in (None,'','prematch','pre_match','source_display') or old.get('observationBasis') not in (None,'','source_display','observation'):continue
   observed=instant(old.get('checkedAt'))
   if not observed or not 0<=(stamp-observed).total_seconds()<=3600:continue
   sides=old.get('sides')
   if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(x,dict) and type(x.get('price')) in (int,float) and math.isfinite(x['price']) and x['price']>1 for x in sides):continue
   books=[str(x.get('bookmaker') or '').strip().casefold() for x in sides]
   if books[0]!=books[1] or books[0] in ('','unknown','n/a','-','not disclosed','not_disclosed','none','null','tbd','ไม่ระบุ bookmaker'):continue
   retained.append(old)
 merge_offers(state,row['id'],[quote]+retained)
 return len(retained)

basketball_verified_record=STATS['basketball_verified_record']

def basketball_preserve_complete_standing(old,new):
 """Do not regress verified fields on a refresh of the same scoped table.
 Distinct identities, seasons or table scopes retain existing selection rules.
 """
 if not isinstance(old,dict) or not isinstance(new,dict):return False
 keys=('teamId','provider','source','season','seasonYear','seasonId','gender','scope','basis')
 if any(old.get(k)!=new.get(k) for k in keys):return False
 if any(not old.get(k) for k in ('teamId','provider','source','scope','basis')) or not any(old.get(k) for k in ('season','seasonYear','seasonId')):return False
 def ranked(r):
  v=r.get('rank')
  return type(v) in (int,float) and 0<v<1e9 and int(v)==v
 return (ranked(old) and not ranked(new)) or (basketball_verified_record(old) and not basketball_verified_record(new))

def volleyball_preserve_complete_standing(old,new):
 """Retain a more complete verified observation of the identical table scope.
 Never combine numbers from different observation times or seasons.
 """
 if not isinstance(old,dict) or not isinstance(new,dict):return False
 keys=('teamId','provider','source','season','seasonYear','seasonId','gender','scope','basis')
 if any(old.get(k)!=new.get(k) for k in keys):return False
 if any(not old.get(k) for k in ('teamId','provider','source','scope')) or old.get('basis')!='latest_verified_table' or not any(old.get(k) for k in ('season','seasonYear','seasonId')):return False
 def fields(record):
  overall=record.get('views',{}).get('overall',{}) if isinstance(record.get('views'),dict) else {}
  overall=overall if isinstance(overall,dict) else {}
  values={}
  for k in ('rank','points','wins','losses'):
   v=overall.get(k) if k in ('wins','losses') and overall.get(k) is not None else record.get(k)
   if type(v) in (int,float) and 0<=v<1e9 and int(v)==v and (k!='rank' or v>0):values[k]=v
  return values
 a,b=fields(old),fields(new)
 # Keep the entire earlier snapshot, not a hybrid table with mixed timestamps.
 return bool(a.keys()-b.keys()) and b.keys()<=a.keys()

def basketball_single_team_standing(row,state,ranks):
 """Fill an absent or incomplete side from an exact official season table.
 Never use a location alias alone, combine table scopes or lose verified fields.
 """
 if row.get('sourceConflicts') or row.get('provider') not in ('Scores24','Betapilive','AiScore','ESPN') or row.get('gender') not in ('men','women'):return ranks
 labels={'nba':('nba','men'),'nationalbasketballassociation':('nba','men'),
         'wnba':('wnba','women'),'womensnationalbasketballassociation':('wnba','women'),
         'ncaam':('mens-college-basketball','men'),'ncaamensbasketball':('mens-college-basketball','men'),'mensncaabasketball':('mens-college-basketball','men'),
         'wncaa':('womens-college-basketball','women'),'ncaaw':('womens-college-basketball','women'),'ncaawomensbasketball':('womens-college-basketball','women'),'womensncaabasketball':('womens-college-basketball','women'),
         'nationalcollegiateathleticassociationwomen':('womens-college-basketball','women')}
 scope=labels.get(identity(row.get('competition')))
 if not scope or scope[1]!=row['gender']:return ranks
 ids=[row.get('aId'),row.get('bId')]
 if any(not isinstance(v,(str,int)) or isinstance(v,bool) or str(v).strip().lower() in ('','0','-1','-2','none','null','undefined') for v in ids) or str(ids[0])==str(ids[1]):return ranks
 try:day=dt.date.fromisoformat(row['date'])
 except (KeyError,TypeError,ValueError):return ranks
 year=day.year+(scope[0]!='wnba' and day.month>=7)
 feed='basketball/'+scope[0];key=f'ESPN|{feed}|{year}'
 url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'
 table=state.get('tables',{}).get(key)
 if not isinstance(table,dict) or table.get('sport')!='basketball' or table.get('provider')!='ESPN' or table.get('gender')!=scope[1] or table.get('source')!=url:return ranks
 def full_name(v):
  if not isinstance(v,str):return ''
  if scope[1]=='women':v=re.sub(r'\s+(?:women|womens|female|\(w\))\s*\Z','',v,flags=re.I)
  return identity(v)
 names=[full_name(row.get('a')),full_name(row.get('b'))]
 if not all(names) or names[0]==names[1]:return ranks
 proposed=list(ranks);source_rows=table.get('rows',[])
 for i,name in enumerate(names):
  old=proposed[i]
  matches=[s for s in source_rows if isinstance(s,dict) and full_name(s.get('name'))==name]
  if not matches and row.get('provider')=='ESPN':
   # A short display name can be recovered from the same native ESPN team
   # ID only when the event's ordered context proves the exact season/feed.
   # Never use this path for a cross-provider name-only join.
   contexts=[c for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='ESPN' and c.get('tableKey')==key and c.get('feed')==feed and c.get('leagueSlug')==scope[0] and c.get('seasonYear')==year and c.get('teamIds')==[str(v) for v in ids] and c.get('tableEligible') is not False and league(c.get('leagueName'))==league(row.get('competition'))]
   if len(contexts)==1 and str(row.get('id','')).startswith('espn-basketball-') and all(re.fullmatch(r'[1-9][0-9]*',str(v)) for v in ids):
    native=[v for v in source_rows if isinstance(v,dict) and v.get('teamId')==str(ids[i])]
    owners={v.get('teamId') for v in source_rows if isinstance(v,dict) and (full_name(v.get('name'))==name or any(full_name(n)==name for n in (v.get('aliases') if isinstance(v.get('aliases'),list) else [])))}
    if owners=={str(ids[i])} and native and all(any(full_name(n)==name for n in (v.get('aliases') if isinstance(v.get('aliases'),list) else [])) for v in native):
     verified=basketball_unique_standing(native)
     if verified:matches=[verified]
  # Equivalent repeated full-name records are one observation of the
  # same standing identity, not ambiguous teams. Apply the same complete
  # evidence check used for native aliases; reject contradictory duplicates.
  if len(matches)>1:
   verified=basketball_unique_standing(matches)
   if verified:matches=[verified]
  if len(matches)!=1:continue
  s=matches[0];tid=s.get('teamId');rank=s.get('rank')
  if not isinstance(tid,str) or not tid.isdigit() or int(tid)<=0:continue
  if rank is not None and (type(rank) is not int or rank<=0):continue
  if rank is None and not basketball_verified_record(s):continue
  if s.get('provider')!='ESPN' or s.get('source')!=url or s.get('seasonYear')!=year or s.get('gender')!=scope[1] or s.get('basis')!='latest_verified_table' or not s.get('scope'):continue
  if row.get('provider')=='ESPN' and str(ids[i])!=tid:continue
  try:
   at=dt.datetime.fromisoformat(s['checkedAt'].replace('Z','+00:00'))
   if at.tzinfo is None or at>dt.datetime.now(dt.timezone.utc):continue
  except (KeyError,TypeError,ValueError,AttributeError):continue
  if any(str(v.get('teamId'))==tid and v.get('provider')=='ESPN' for j,v in enumerate(proposed) if j!=i and isinstance(v,dict)):continue
  if old:
   if not isinstance(old,dict):continue
   # Replace an incomplete record only with a strictly more complete snapshot
   # of the same official team, season and table scope; never mix snapshots.
   keys=('teamId','provider','source','seasonYear','gender','scope','basis')
   if any(old.get(k)!=s.get(k) for k in keys):continue
   try:
    old_at=dt.datetime.fromisoformat(old['checkedAt'].replace('Z','+00:00'))
    if old_at.tzinfo is None or at<old_at:continue
   except (KeyError,TypeError,ValueError,AttributeError):continue
   old_rank=type(old.get('rank')) is int and old['rank']>0
   old_record=basketball_verified_record(old)
   new_rank=rank is not None
   new_record=basketball_verified_record(s)
   if (old_rank and not new_rank) or (old_record and not new_record):continue
   if not ((new_rank and not old_rank) or (new_record and not old_record)):continue
  proposed[i]=copy.deepcopy(s)
 return proposed

def apply(row,state,sport=None):
 apply_event_metadata(row,state)
 saved=state.get('contexts',{}).get(row['id'],{})
 if saved.get('aId')==row.get('aId') and saved.get('bId')==row.get('bId') and saved.get('start')==row.get('start'):row['sourceContexts']=saved.get('sourceContexts',[])+row.get('sourceContexts',[])
 contexts=list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in row.get('sourceContexts',[])}.values());row['sourceContexts']=contexts
 if row.get('competitionEvidence'):
  for ctx in contexts:
   if league(ctx.get('leagueName'))!=league(row['competition']):ctx['tableEligible']=False
 ranks=[r if not r or not row.get('gender') or not record_gender(r) or record_gender(r)==row['gender'] else None for r in (row.get('standings') or [None,None])];newquotes=list(row.get('priceQuotes',[]))
 if row.get('competitionEvidence'):ranks=[r if r and league(r.get('league'))==league(row['competition']) else None for r in ranks]
 for ctx in contexts:
  if ctx.get('tableEligible')is False:continue
  key=ctx.get('tableKey');table=state.get('tables',{}).get(key,{})
  if sport=='volleyball' and not volleyball_native_context_valid(row,ctx,table):continue
  if table.get('notApplicable'):row['standingsNote']='รายการนี้ไม่มีตารางอันดับลีกจากต้นทาง'
  if ctx.get('provider')!=row.get('provider') and league(ctx.get('leagueName'))!=league(row.get('competition')):continue
  for i,team_id in enumerate(ctx.get('teamIds',[])):
   r=unique_record(table.get('rows',[]),team_id,sport)
   if sport=='volleyball' and r and not volleyball_native_standing_valid(r,row,table):r=None
   if r and row.get('gender') and record_gender(r) and row['gender']!=record_gender(r):r=None
   if r and (not ranks[i] or r['checkedAt']>=ranks[i].get('checkedAt','')):
    if not (sport=='basketball' and basketball_preserve_complete_standing(ranks[i],r) or sport=='volleyball' and volleyball_preserve_complete_standing(ranks[i],r)):ranks[i]=r
 # Use only unique official aliases in the same sport and named league.
 candidates=[];indices=state.setdefault('_aliasIndexes',{})
 for table_key,table in state.get('tables',{}).items():
  if not sport or table.get('sport')!=sport or league(table.get('leagueName'))!=league(row.get('competition')):continue
  if row.get('gender') and table.get('gender') and row['gender']!=table['gender']:continue
  def alias(name):
   if row.get('gender')=='women':name=re.sub(r'\b(?:women|womens|female)\b|\(w\)|\bw$', '',name,flags=re.I)
   elif row.get('gender')=='men':name=re.sub(r'\b(?:men|mens|male)\b|\(m\)', '',name,flags=re.I)
   return identity(name)
  index_key=(table_key,row.get('gender'))
  if index_key not in indices:
   index={}
   for r in table.get('rows',[]):
    if sport in ('volleyball','basketball'):
     if not isinstance(r,dict):continue
     # A malformed or incomplete alias list must not suppress the official display name.
     names=[r.get('name')]
     if isinstance(r.get('aliases'),list):names+=r['aliases']
     for n in {alias(v) for v in names if isinstance(v,str) and v.strip()}-{''}:index.setdefault(n,[]).append(r)
    else:
     for n in {alias(v) for v in r.get('aliases',[r['name']]) if isinstance(v,str)}:index.setdefault(n,[]).append(r)
   indices[index_key]=index
  pair=[]
  for name in [row['a'],row['b']]:
   choices=indices[index_key].get(alias(name),[])
   if sport=='basketball':
    pair.append(basketball_unique_standing(choices))
   elif sport=='volleyball':
    pair.append(volleyball_unique_standing(choices))
   else:
    unique={(r['teamId'],r['rank'],r.get('scope'),r.get('season'))for r in choices};pair.append(choices[0] if len(unique)==1 else None)
  if all(pair) and pair[0]['teamId']!=pair[1]['teamId']:
   if sport=='basketball':
    # The full-name index is not permission to mix seasons, providers or
    # table snapshots. Different conference groups may legitimately occur.
    a,b=pair
    if row.get('sourceConflicts') or any(a.get(k)!=b.get(k) for k in ('provider','source','season','seasonYear','seasonId','gender','basis')):continue
    if a.get('provider')!=table.get('provider') or a.get('source')!=table.get('source') or a.get('basis')!='latest_verified_table' or not any(a.get(k) for k in ('season','seasonYear','seasonId')):continue
    if a.get('gender') not in ('men','women') or row.get('gender')!=a['gender']:continue
    if row.get('provider')==a.get('provider') and [str(row.get('aId')),str(row.get('bId'))]!=[a['teamId'],b['teamId']]:continue
    if a.get('seasonYear') is not None and a.get('provider')=='ESPN':
     try:day=dt.date.fromisoformat(row['date'])
     except (KeyError,TypeError,ValueError):continue
     year=day.year+('/wnba/' not in a['source'] and day.month>=7)
     if type(a['seasonYear']) is not int or a['seasonYear']!=year:continue
   if sport=='volleyball':
    if row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('timeValid') is False or not volleyball_pair_scope(pair,row):continue
    if any(r.get('provider')!=table.get('provider') or r.get('source')!=table.get('source') for r in pair):continue
    if row.get('provider')==pair[0]['provider'] and [str(row.get('aId')),str(row.get('bId'))]!=[r['teamId'] for r in pair]:continue
   candidates.append((table.get('provider')!=row.get('provider'),table.get('provider')!='ESPN',pair))
 if candidates:
  pair=sorted(candidates,key=lambda c:c[:2])[0][2]
  for i,r in enumerate(pair):
   old=ranks[i]
   if not old or (old.get('source')==r.get('source') and r['checkedAt']>old.get('checkedAt','')):
    if not (sport=='basketball' and basketball_preserve_complete_standing(old,r) or sport=='volleyball' and volleyball_preserve_complete_standing(old,r)):ranks[i]=r
 if sport=='basketball':ranks=basketball_single_team_standing(row,state,ranks)
 for extra in state.get('offers',{}).get(row['id'],[]):
  # A recycled event id or replaced opponent must not inherit another pairing's quote.
  binding=extra.get('rowBinding')
  if sport=='badminton' and 'rowBinding' in extra:
   if BADMINTON_BINDING(row,extra):newquotes.append(copy.deepcopy(extra))
   continue
  if binding:
   if all(binding.get(k)==row.get(k)for k in ['id','provider','aId','bId','start']):newquotes.append(copy.deepcopy(extra))
   continue
  ids=extra.get('teamIds')
  if not ids:continue
  ctx=next((c for c in contexts if c.get('provider')==extra.get('provider')and sorted(c.get('teamIds',[]))==sorted(ids)),None)
  if not ctx:continue
  extra=copy.deepcopy(extra)
  if ids!=ctx['teamIds']:reverse_quote(extra);extra['teamIds']=ctx['teamIds']
  newquotes.append(extra)
 def rank_check(i):
  fallback=None
  for ctx in contexts:
   if ctx.get('tableEligible')is False:continue
   if ctx.get('provider')!=row.get('provider') and league(ctx.get('leagueName'))!=league(row.get('competition')):continue
   table=state.get('tables',{}).get(ctx.get('tableKey'),{});check=state.get('tableChecks',{}).get(ctx.get('tableKey'));team_ids=ctx.get('teamIds',[])
   if len(team_ids)!=2:continue
   if sport=='volleyball' and not volleyball_native_context_valid(row,ctx,table):continue
   if table.get('rows'):
    matches=[r for r in table['rows']if isinstance(r,dict) and r.get('teamId')==str(team_ids[i])]
    # A malformed cached table is not evidence of a completed rank check.
    if not table.get('source') or not table.get('checkedAt'):
     if check:fallback=check
     continue
    return {'status':'ambiguous_scope'if matches else 'team_not_in_table','source':table['source'],'checkedAt':table['checkedAt']}
   if check:fallback=check
  return fallback
 if sport=='football':
  scoped=FOOTBALL['domestic_standings'](row,state.get('tables',{}))
  if scoped:
   pair,ctx=scoped
   if all(not old or (old.get('teamId')==new.get('teamId') and old.get('source')==new.get('source')) for old,new in zip(ranks,pair)):
    ranks=[new if not old or new['checkedAt']>=old.get('checkedAt','') else old for old,new in zip(ranks,pair)]
    row['footballStandingContext']=ctx
 row['rankChecks']=[rank_check(i)for i in range(2)]
 source_day=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00')).astimezone(dt.timezone.utc).date().isoformat() if row.get('start') else row.get('date')
 row['priceCheck']=state.get('marketChecks',{}).get(row['id']) or state.get('oddsChecks',{}).get(str(sport)+'|'+str(source_day or ''))
 row['standings']=ranks;proofs={(p['provider'],p['source']):p for p in row.get('alsoReportedBy',[])}
 if sport=='badminton':
  newquotes=[q for q in newquotes if isinstance(q,dict) and BADMINTON_BINDING(row,q)]
 for q in newquotes:
  if q.get('provider') and q['provider']!=row.get('provider'):proofs[(q['provider'],q['source'])]={'provider':q['provider'],'source':q['source'],'checkedAt':q['checkedAt']}
 row['alsoReportedBy']=list(proofs.values());unique={}
 for q in newquotes:
  key=(q['source'],q.get('market'),q.get('period'),q.get('unit'),q.get('line'),q.get('phase'),q.get('draw'),q.get('drawBookmaker'),tuple((s.get('price'),s.get('bookmaker'))for s in q['sides']));old=unique.get(key)
  if sport in ('badminton','basketball','volleyball','football'):
   # Identical displayed odds may carry different source identity, stage
   # or observation-time evidence. Never discard a verified observation
   # merely because a newer unverified quote has the same displayed prices.
   key+=(json.dumps({k:q.get(k) for k in ('provider','sourceMatchId','sourceMarketGroupId','identityVerified','sameBookmaker','rowBinding','teamIds','stage','inPlay','observationBasis')},sort_keys=True,ensure_ascii=False),)
   if sport in ('basketball','volleyball','football'):key+=(json.dumps({k:q.get(k) for k in ('sourceTeamIds','bookmakerStatus','conflict','sourceConflicts')},sort_keys=True,ensure_ascii=False),)
   old=unique.get(key)
  if old is None or dt.datetime.fromisoformat(q['checkedAt'].replace('Z','+00:00'))>=dt.datetime.fromisoformat(old['checkedAt'].replace('Z','+00:00')):unique[key]=q
 row['priceQuotes']=list(unique.values());return select_price(row)
