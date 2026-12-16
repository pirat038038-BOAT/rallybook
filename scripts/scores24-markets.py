"""Public, unauthenticated match markets used by Scores24's own visible frontend.
No API keys, page tokens, affiliates or script execution. Unattributed prices stay unattributed.
"""
import re,urllib.parse,datetime as dt,pathlib,runpy
BADMINTON_QUALITY=runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('badminton-data-quality.py')))
from collections import defaultdict
BASE='https://scores24.live/rapi/localized/matches/markets';SLUG={'football':'soccer','basketball':'basketball','volleyball':'volleyball','badminton':'badminton'}
def request_url(sport,slugs):
 if sport not in SLUG or not slugs or len(slugs)>40 or any(not re.fullmatch(r'[a-zA-Z0-9-]+',s)for s in slugs):raise ValueError('Invalid public market batch')
 return BASE+'?'+urllib.parse.urlencode([('lang','en'),('audience','en'),*[(f'slugs[{SLUG[sport]}][{i}]',slug)for i,slug in enumerate(slugs)]])
def badminton_selection_issue(selections):
 # Source selection evidence belongs to the exact observation. Never
 # convert an opening, set or explicitly disputed price to match winner.
 live_flags=[]
 for m in selections:
  norm=lambda v:re.sub(r'[\s_-]+','_',str(v or '').strip().casefold())
  phases={norm(m.get(k)) for k in ('phase','stage')}
  live=bool(phases & {'live','inplay','in_play'}) or m.get('inPlay') is True
  pre=bool(phases & {'prematch','pre_match','pregame','pre_game'}) or m.get('inPlay') is False
  if m.get('identityVerified') is False or m.get('sameBookmaker') is False or m.get('sourceConflicts') or m.get('conflict'):return 'disputed_winner_selection',False
  if m.get('period') not in (None,'','match','match-inplay') or m.get('unit') not in (None,'','winner') or m.get('line') not in (None,''):return 'invalid_winner_scope',False
  if (live and pre or phases & {'open','opening','previous','close','closing','final','historical','history'} or norm(m.get('observationBasis')) in ('last_price_change','historical','history') or m.get('period')=='match-inplay' and not live):return 'non_current_winner_selection',False
  live_flags.append(live)
 if any(live_flags) and not all(live_flags):return 'mixed_winner_stage',False
 return None,all(live_flags)
def badminton_named_pair(markets):
 # Multiple bookmakers can be returned in one exact event response.
 # Recover only one unambiguous named pair, never assemble opposing
 # selections from different books or discard conflicting same-book rows.
 if not isinstance(markets,list):return None
 groups=defaultdict(lambda:defaultdict(list))
 for m in markets:
  if not isinstance(m,dict) or m.get('name') not in ('w1','w2'):continue
  book=m.get('bookmaker')
  if not isinstance(book,dict):continue
  key=BADMINTON_QUALITY['bookmaker_key'](book.get('name'))
  if not key or key=='undefined':continue
  group=groups[key][m['name']]
  if m not in group:group.append(m)
 pairs=[]
 for group in groups.values():
  if any(len(group.get(k,[]))!=1 for k in ('w1','w2')):continue
  selected={k:group[k][0] for k in ('w1','w2')}
  sides=list(selected.values())
  if any(m.get('bookmakerStatus')=='not_disclosed' or type(m.get('value')) not in (int,float) or not 1<m['value']<100000 for m in sides):continue
  issue,_=badminton_selection_issue(sides)
  if issue:continue
  ids={str(m['bookmaker']['id']).strip() for m in sides if type(m['bookmaker'].get('id')) in (str,int) and str(m['bookmaker']['id']).strip()}
  if len(ids)>1:continue
  pairs.append(selected)
 return pairs[0] if len(pairs)==1 else None
def football_named_triplet(markets):
 # Only explicit pre-match, full-match 1X2 selections from one named
 # bookmaker. Preserve source stage; do not derive it from fixture status.
 if not isinstance(markets,list):return None
 groups=defaultdict(lambda:defaultdict(list))
 for m in markets:
  if not isinstance(m,dict) or m.get('name') not in ('w1','x','w2'):continue
  b=m.get('bookmaker')
  if not isinstance(b,dict):continue
  key=BADMINTON_QUALITY['bookmaker_key'](b.get('name'))
  if not key or key in ('undefined','none','null','tbd'):continue
  if m not in groups[key][m['name']]:groups[key][m['name']].append(m)
 complete=[]
 for key,group in groups.items():
  if set(group)!= {'w1','x','w2'} or any(len(v)!=1 for v in group.values()):continue
  selected={k:v[0] for k,v in group.items()}
  values=list(selected.values())
  issue,live=badminton_selection_issue(values)
  if issue or live:continue
  if any(m.get('bookmakerStatus')=='not_disclosed' or type(m.get('value')) not in (int,float) or not 1<m['value']<100000 or m.get('period')!='match' or m.get('unit')!='winner' or m.get('line') not in (None,'') for m in values):continue
  # Explicit source phase and observation semantics must agree on all legs.
  if any(m.get('stage')!='prematch' or m.get('phase') not in ('source_display','current','prematch') or m.get('observationBasis')!='market_polled_at' for m in values):continue
  ids=[m['bookmaker'].get('id') for m in values]
  if any(type(v) not in (str,int) or not str(v).strip() for v in ids) or len({str(v) for v in ids})!=1:continue
  complete.append(selected)
 # Prefer no candidate to selecting between multiple complete groups.
 return complete[0] if len(complete)==1 else None

def basketball_named_pair(markets):
 # Only recover a unique complete named pair when all competing selections
 # identify their bookmaker. Unknown competing rows remain ambiguous.
 if not isinstance(markets,list):return None
 for m in markets:
  if not isinstance(m,dict) or m.get('name') not in ('w1','w2'):continue
  book=m.get('bookmaker')
  if not isinstance(book,dict) or not BADMINTON_QUALITY['bookmaker_key'](book.get('name')) or m.get('bookmakerStatus')=='not_disclosed':return None
 return badminton_named_pair(markets)

def quote(raw,sport,ctx,checked):
 slug=ctx['source'].rstrip('/').split('/m-',1)[-1]
 if raw.get('sport_slug')!=SLUG[sport] or raw.get('slug')!=slug or str(raw.get('id'))!=ctx.get('providerMatchId'):raise ValueError('Public quote event/sport/slug identity mismatch')
 original=ctx.get('sourceTeamIds');ordered=ctx.get('teamIds')
 if len(original or [])!=2 or len(set(original))!=2 or sorted(original)!=sorted(ordered or []):raise ValueError('Unconfirmed price A/B orientation')
 markets={};sides=[]
 inputs=raw.get('markets',[])
 football_triplet=football_named_triplet(inputs) if sport=='football' else None
 if football_triplet:inputs=list(football_triplet.values())
 if sport in ('badminton','basketball') and isinstance(inputs,list):
  # Keep the ordinary single-pair path, including unattributed quotes.
  # Only resolve duplicates when exactly one named group is complete.
  by_side={k:[m for m in inputs if isinstance(m,dict) and m.get('name')==k] for k in ('w1','w2')}
  if any(v and any(m!=v[0] for m in v[1:]) for v in by_side.values()):
   pair=basketball_named_pair(inputs) if sport=='basketball' else badminton_named_pair(inputs)
   if pair is None:raise ValueError('Conflicting public market selections')
   inputs=list(pair.values())+[m for m in inputs if isinstance(m,dict) and m.get('name')=='x']
 for m in inputs:
  if not isinstance(m,dict) or m.get('name') not in ('w1','w2','x'):continue
  name=m['name']
  if name in markets and markets[name]!=m:raise ValueError('Conflicting public market selections')
  markets[name]=m
 for key in ['w1','w2']:
  m=markets.get(key,{});value=m.get('value')
  if not isinstance(value,(int,float))or not 1<value<100000:return None
  book=m.get('bookmaker')or {};name=book.get('name') if isinstance(book,dict) else None;sides.append({'price':value,'bookmaker':name.strip() if isinstance(name,str) and name.strip() else None})
 live=False
 if sport in ('badminton','basketball'):
  issue,live=badminton_selection_issue([markets['w1'],markets['w2']])
  if issue:return None
  for side,key in zip(sides,('w1','w2')):
   if markets[key].get('bookmakerStatus')=='not_disclosed' or str(side['bookmaker']).strip().casefold()=='undefined':side['bookmaker']=None
 if original!=ordered:sides=sides[::-1]
 known=all(s['bookmaker']for s in sides)
 same=sides[0]['bookmaker']==sides[1]['bookmaker'] if known else None
 if sport in ('badminton','basketball'):
  names=[BADMINTON_QUALITY['bookmaker_key'](side['bookmaker']) for side in sides]
  known=all(names)
  same=names[0]==names[1] if known else None
  # Explicit conflicting source bookmaker IDs override label equality.
  books=[markets[k].get('bookmaker') for k in ('w1','w2')]
  ids=[v.get('id') if isinstance(v,dict) else None for v in books]
  if all(type(v) in (str,int) and str(v).strip() for v in ids) and str(ids[0]).strip()!=str(ids[1]).strip():same=False
 draw=markets.get('x',{}).get('value');draw=draw if isinstance(draw,(int,float))and 1<draw<100000 else None
 drawbook=markets.get('x',{}).get('bookmaker');drawname=drawbook.get('name') if isinstance(drawbook,dict) else None
 out={'sides':sides,'draw':draw,'drawBookmaker':drawname.strip() if draw and isinstance(drawname,str) and drawname.strip() else None,'market':'match_winner','phase':'source_display','sameBookmaker':same,'bookmakerStatus':'confirmed'if known else 'not_disclosed','provider':'Scores24','source':ctx['source'],'checkedAt':checked,'identityVerified':True,'sourceMatchId':str(raw['id']),'teamIds':list(ordered),'sourceTeamIds':list(original)}
 if sport in ('badminton','basketball') and live:out.update(phase='live',stage='live',inPlay=True)
 if football_triplet:
  out.update(stage='prematch',period='match',observationBasis='market_polled_at',sameBookmaker=True,bookmakerStatus='confirmed',verifiedFootballTriplet=True)

 return out

def market_priority(entries,today,state):
 # Today's unpriced nonterminal fixtures first, then oldest checked current
 # fixtures, then nearby dates. Keep every slug in the queue.
 terminal={'completed','finished','final','retired','walkover','cancelled','canceled','abandoned','postponed','withdrawn','awarded','forfeit'}
 def key(entry):
  row,_=entry;day=dt.date.fromisoformat(row['date'])
  is_terminal=str(row.get('status') or '').casefold() in terminal
  check=state.get('marketChecks',{}).get(row['id'],{})
  has_prices=bool(row.get('priceInfo')) or any(len(q.get('sides',[]))==2 and all(isinstance(v.get('price'),(int,float)) and v['price']>1 for v in q['sides']) for q in row.get('priceQuotes',[]) if q.get('market')=='match_winner')
  lane=0 if day==today and not is_terminal and not has_prices else 1 if day==today and not is_terminal else 2 if day==today else 3
  return (lane,abs((day-today).days),check.get('attemptedAt') or check.get('checkedAt') or '')
 return min(map(key,entries))

def ordered_slugs(targets,today,state):
 # Interleave current-day recovery with normal refresh so a large missing
 # market backlog cannot starve matches that already have prices.
 ranked=sorted(targets,key=lambda slug:(market_priority(targets[slug],today,state),slug))
 recovery=[slug for slug in ranked if market_priority(targets[slug],today,state)[0]==0]
 regular=[slug for slug in ranked if market_priority(targets[slug],today,state)[0]==1]
 other=[slug for slug in ranked if market_priority(targets[slug],today,state)[0]>=2]
 out=[]
 for i in range(max(len(recovery),len(regular))):
  if i<len(recovery):out.append(recovery[i])
  if i<len(regular):out.append(regular[i])
 return out+other


def winner_coverage_gap(row,sport,now,fresh_seconds=3600):
 # Recovery priority only: no price is created, counted or timestamped here.
 # A full winner market needs all outcomes from one identified bookmaker.
 def price(v):return type(v) in (int,float) and 1<v<100000
 def book(v):return v.strip().casefold() if isinstance(v,str) and v.strip() and v.strip().casefold() not in ('ไม่ระบุ bookmaker','unknown','not disclosed','not_disclosed','n/a','-') else None
 if sport=='badminton':
  if row.get('sourceConflicts') or row.get('status') not in ('scheduled','live'):return 2
  kickoff=BADMINTON_QUALITY['timestamp'](row.get('start'))
  if not kickoff or row['status']=='scheduled' and now>=kickoff:return 2
  offers=list(row.get('priceQuotes') or [])
  # A selected-only quote must agree with the displayed pair.
  selected=BADMINTON_QUALITY['selected_quote_state'](row,now)
  if selected in ('fresh','stale'):offers.append(row['priceInfo'])
  stale=False
  for q in offers:
   if not isinstance(q,dict) or q.get('sourceConflicts') or q.get('conflict') or not BADMINTON_QUALITY['row_binding_matches'](row,q) or not BADMINTON_QUALITY['phase_compatible'](row,q):continue
   stamp=BADMINTON_QUALITY['timestamp'](q.get('checkedAt'))
   if not stamp or row['status']=='live' and stamp<kickoff:continue
   status=BADMINTON_QUALITY['quote_state'](q,now)
   if status=='fresh' and (now-stamp).total_seconds()<=fresh_seconds:return 0
   if status in ('fresh','stale'):stale=True
  return 1 if stale else 2
 if sport in ('volleyball','basketball') and row.get('sourceConflicts'):return 2
 if sport=='basketball' and row.get('kickoffConfirmed') is False:return 2
 raw_offers=row.get('priceQuotes')
 offers=list(raw_offers or []) if sport not in ('volleyball','basketball') or isinstance(raw_offers,list) else []
 if isinstance(row.get('priceInfo'),dict):offers.append(row['priceInfo'])
 stale=False
 for q in offers:
  if not isinstance(q,dict) or q.get('market')!='match_winner' or q.get('identityVerified') is False or q.get('sameBookmaker') is False:continue
  if sport in ('volleyball','basketball'):
   if q.get('sourceConflicts') or q.get('conflict') or q.get('bookmakerStatus')=='not_disclosed':continue
   if q.get('period') not in (None,'match','match-inplay'):continue
   if 'rowBinding' in q:
    binding=q['rowBinding'];keys={'id','aId','bId','start'}
    if not isinstance(binding,dict) or set(binding) not in (keys,keys|{'provider'}) or any(not isinstance(row.get(k),str) or not row[k].strip() or row[k]!=v for k,v in binding.items()):continue
   norm=lambda v:str(v or '').strip().casefold().replace('-','_').replace(' ','_')
   phase,stage=norm(q.get('phase')),norm(q.get('stage'))
   if {phase,stage}&{'opening','open','previous','closing','close','final','historical','history'} or norm(q.get('observationBasis'))=='last_price_change':continue
   live=bool({phase,stage}&{'live','inplay','in_play'}) or q.get('inPlay') is True
   pre=bool({phase,stage}&{'prematch','pre_match','pregame','pre_game'}) or q.get('inPlay') is False
   if live and pre or q.get('period')=='match-inplay' and not live or row.get('status')=='live' and not live or row.get('status')=='scheduled' and live:continue
   if row.get('status') not in ('scheduled','live'):continue
   try:kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
   except (KeyError,TypeError,ValueError,AttributeError):continue
   if kickoff.tzinfo is None or row.get('status')=='scheduled' and now>=kickoff:continue
  if any(str(q.get(k) or '').strip().casefold() in ('opening','open','previous','closing','close','final') for k in ('phase','stage')):continue
  if str(q.get('observationBasis') or '').strip().casefold()=='last_price_change':continue
  sides=q.get('sides') or []
  if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(s,dict) and price(s.get('price')) for s in sides):continue
  name=book(sides[0].get('bookmaker'))
  if not name or book(sides[1].get('bookmaker'))!=name:continue
  if sport in ('volleyball','basketball') and norm(' '.join(name.split())) in ('','_','—','unknown','n/a','not_disclosed','none','null','tbd','undefined','ไม่ระบุ_bookmaker','ไม่ระบุ','ไม่มีข้อมูล'):continue
  if sport=='football' and (not price(q.get('draw')) or book(q.get('drawBookmaker'))!=name):continue
  try:t=dt.datetime.fromisoformat(q['checkedAt'].replace('Z','+00:00'))
  except (KeyError,TypeError,ValueError,AttributeError):continue
  if t.tzinfo is None or t>now:continue
  if sport in ('volleyball','basketball') and row.get('status')=='live' and t<kickoff:continue
  if sport=='basketball' and row.get('status')=='scheduled' and t>=kickoff:continue
  if (now-t).total_seconds()<=fresh_seconds:return 0
  stale=True
 return 1 if stale else 2

def deferred_market_check(prior,source,at,reason):
 # Deferral is not a source observation or an actual request attempt.
 # Preserve the exact same target's previous attempt for fair recovery.
 check={'status':'deferred','source':source,'deferredAt':at,'priceGapReason':reason}
 if isinstance(prior,dict) and prior.get('source')==source:
  for field in ('attemptedAt','checkedAt'):
   value=prior.get(field)
   if isinstance(value,str) and value:check[field]=value
 return check

def ordered_recovery_slugs(targets,today,state,sport,now):
 # Two recovery opportunities for each regular freshness check. Rotate
 # missing and stale lanes by previous attempt to avoid permanent starvation.
 def priority(entries):
  keys=[]
  for row,_ in entries:
   day=dt.date.fromisoformat(row['date'])
   check=state.get('marketChecks',{}).get(row['id'],{})
   attempted=check.get('attemptedAt') or check.get('checkedAt') or ''
   # Older volleyball deferrals recorded the skip time as a request attempt.
   # Only new, explicitly separated deferrals carry valid preserved timestamps.
   if sport in ('badminton','volleyball','basketball') and check.get('status')=='deferred' and not check.get('deferredAt'):attempted=''
   active=str(row.get('status') or '').strip().casefold() in ('scheduled','live','upcoming','not_started')
   gap=winner_coverage_gap(row,sport,now)
   # A price about to expire should enter the current-day recovery lane
   # before the next hourly run. Keep the published 60-minute rule intact.
   if sport in ('badminton','volleyball','basketball') and day==today and active and gap==0 and winner_coverage_gap(row,sport,now,fresh_seconds=2700)==1:
    gap=1
   # For badminton, tomorrow's scheduled price gaps are more useful than
   # terminal matches. Keep current-day recovery first and a regular refresh lane.
   if sport in ('badminton','volleyball','basketball'):
    lane=0 if day==today and active and gap else 1 if day==today and active else 2 if today<day<=today+dt.timedelta(days=2) and active and gap else 3 if today<day<=today+dt.timedelta(days=2) and active else 4 if day==today else 5
   else:lane=0 if day==today and active and gap else 1 if day==today and active else 2 if day==today else 3
   keys.append((lane,abs((day-today).days),attempted,-gap))
  return min(keys)
 ranked=sorted(targets,key=lambda slug:(priority(targets[slug]),slug))
 recovery=[];regular=[];other=[]
 for slug in ranked:
  lane=priority(targets[slug])[0]
  (recovery if lane==0 else regular if lane==1 else other).append(slug)
 out=[]
 for i in range(max((len(recovery)+1)//2,len(regular))):
  out.extend(recovery[2*i:2*i+2])
  if i<len(regular):out.append(regular[i])
 if sport in ('badminton','volleyball','basketball'):
  # Reserve one of nine ordering positions for near-future active gaps
  # when today's queue is large. No extra requests or time-budget change.
  # Recompute against Bangkok today on every run, including date rollover.
  future=[slug for slug in other if priority(targets[slug])[0]==2]
  if future and len(out)>=8:
   # Interleave future lanes by last genuine attempt across both days;
   # do not permanently starve day+2 behind day+1.
   future.sort(key=lambda slug:(priority(targets[slug])[2],priority(targets[slug])[1],slug))
   future_set=set(future)
   remaining=[slug for slug in other if slug not in future_set]
   mixed=[];pos=0
   for i in range(0,len(out),8):
    mixed.extend(out[i:i+8])
    if pos<len(future):mixed.append(future[pos]);pos+=1
   return mixed+future[pos:]+remaining
 return out+other

def target_conflicts(targets):
 # A source event may have repeated identical contexts, but never attach
 # to two canonical rows or conflicting orientations in the same sport.
 ids=defaultdict(set);slugs=defaultdict(set);canonical=defaultdict(set)
 for slug,entries in targets.items():
  for row,ctx in entries:
   sid=ctx.get('providerMatchId')
   if sid:
    identity=(row['id'],row.get('start'),tuple(ctx.get('teamIds') or []),tuple(ctx.get('sourceTeamIds') or []))
    ids[sid].add((slug,identity));slugs[slug].add((sid,identity));canonical[row['id']].add((sid,slug))
 return {slug for slug,values in slugs.items() if len(values)!=1 or any(len(ids[sid])!=1 or len(canonical[identity[0]])!=1 for sid,identity in values)}

def badminton_market_quarantine(targets,slugs,conflicts):
 # Recomputed from the current exact contexts each run. A disputed target
 # cannot produce an accepted quote even if the endpoint returns a price.
 blocked=set(conflicts);safe=[];affected=set();details=[];count=0
 for slug in slugs:
  if slug not in blocked:
   safe.append(slug);continue
  count+=1
  rows={(r['date'],r['id']) for r,c in targets[slug]}
  affected.update(rows)
  if len(details)<50:
   details.append({'slug':slug,'fixtureCount':len(rows),'fixtures':[{'date':d,'id':i} for d,i in sorted(rows)[:10]],'providerMatchIds':sorted({str(c.get('providerMatchId')) for r,c in targets[slug]})[:10]})
 return safe,affected,{'blockedSlugs':count,'affectedFixtures':len(affected),'details':details,'basis':'local_identity_conflict_no_request'}

def badminton_market_gap(raw,q,ctx,sport='badminton'):
 # Diagnostic only; preserve the existing quote and eligibility policies.
 # Identity must be verified before attributing any market-shape reason.
 try:
  slug=ctx['source'].rstrip('/').split('/m-',1)[-1]
  original=ctx.get('sourceTeamIds');ordered=ctx.get('teamIds')
  if raw.get('sport_slug')!=SLUG[sport] or raw.get('slug')!=slug or str(raw.get('id'))!=ctx.get('providerMatchId') or len(original or [])!=2 or len(set(original))!=2 or sorted(original)!=sorted(ordered or []):return 'invalid_identity_or_market'
 except (KeyError,TypeError,AttributeError):return 'invalid_identity_or_market'
 markets=raw.get('markets')
 if markets is None or markets==[]:return 'no_markets'
 if not isinstance(markets,list):return 'invalid_market_container'
 selections={k:[m for m in markets if isinstance(m,dict) and m.get('name')==k] for k in ('w1','w2')}
 if not any(selections.values()):return 'no_winner_market'
 if any(len(v)>1 and any(m!=v[0] for m in v[1:]) for v in selections.values()):
  pair=basketball_named_pair(markets) if sport=='basketball' else badminton_named_pair(markets) if sport=='badminton' else None
  if pair is None:return 'conflicting_winner_selections'
  selections={k:[v] for k,v in pair.items()}
 if not all(selections.values()):return 'missing_winner_side'
 if not all(type(v[0].get('value')) in (int,float) and 1<v[0]['value']<100000 for v in selections.values()):return 'invalid_winner_price'
 if sport in ('badminton','basketball'):
  issue,_=badminton_selection_issue([selections[k][0] for k in ('w1','w2')])
  if issue:return issue
 if q is None:return 'invalid_identity_or_market'
 if sport in ('badminton','basketball'):
  if any(not BADMINTON_QUALITY['bookmaker_key'](side.get('bookmaker')) for side in q['sides']):return 'bookmaker_not_disclosed'
 elif any(not isinstance(side.get('bookmaker'),str) or side['bookmaker'].strip().casefold() in ('','unknown','n/a','-','not disclosed','not_disclosed','none','null','tbd','ไม่ระบุ bookmaker') for side in q['sides']):return 'bookmaker_not_disclosed'
 if q.get('sameBookmaker') is not True:return 'different_bookmakers'
 return 'named_same_bookmaker_pair'

def football_triplet_binding(row,q):
 if q.get('verifiedFootballTriplet') is not True or row.get('provider')!='Scores24' or row.get('id')!='scores24-football-'+str(q.get('sourceMatchId')):return False
 if row.get('status')!='scheduled' or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return False
 ids=[row.get('aId'),row.get('bId')]
 if not all(isinstance(v,str) and v.isdecimal() and int(v)>0 for v in ids) or ids[0]==ids[1] or q.get('teamIds')!=ids:return False
 if q.get('sourceTeamIds') not in (ids,ids[::-1]) or q.get('source')!=row.get('source'):return False
 ctx=[c for c in row.get('sourceContexts',[]) or [] if isinstance(c,dict) and c.get('provider')=='Scores24' and str(c.get('providerMatchId'))==str(q.get('sourceMatchId'))]
 if len(ctx)!=1 or any(ctx[0].get(k)!=q.get(k) for k in ('teamIds','sourceTeamIds','source')):return False
 t=BADMINTON_QUALITY['timestamp'](q.get('checkedAt'));kick=BADMINTON_QUALITY['timestamp'](row.get('start'))
 return bool(t and kick and t<kick)

def resolve_batch(data,sport,slugs,targets,checked,conflicts=None):
 # Report an attempted response separately from a verified quote. Missing
 # rows are not successes, and conflicting duplicate payloads fail closed.
 requested=set(slugs);returned=defaultdict(list);conflicts=set(conflicts or ())
 for raw in data:
  if isinstance(raw,dict) and isinstance(raw.get('slug'),str) and raw['slug'] in requested:
   returned[raw['slug']].append(raw)
 results=[]
 for slug in slugs:
  seen=set()
  for row,ctx in targets[slug]:
   token=(row['id'],ctx.get('providerMatchId'),tuple(ctx.get('teamIds') or []),tuple(ctx.get('sourceTeamIds') or []))
   if token in seen:continue
   seen.add(token);q=None
   check={'status':'missing_response','source':ctx['source'],'attemptedAt':checked,'checkedAt':checked}
   if slug in conflicts:check['status']='ambiguous_identity'
   elif len(returned[slug])>1 and any(raw!=returned[slug][0] for raw in returned[slug][1:]):check['status']='conflicting_response'
   elif returned[slug]:
    try:
     q=quote(returned[slug][0],sport,ctx,checked)
     if sport=='football' and q and q.get('verifiedFootballTriplet') is True:
      if not football_triplet_binding(row,q):
       q=None
      else:q['rowBinding']={k:row[k] for k in ('id','provider','aId','bId','start')}
     check['status']='ok' if q else 'no_price'
     if sport=='basketball' and q and row.get('status') in ('scheduled','live'):
      at=BADMINTON_QUALITY['timestamp'](checked);kick=BADMINTON_QUALITY['timestamp'](row.get('start'))
      live=q.get('inPlay') is True
      if not at or not kick or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or (row['status']=='live' and (not live or at<kick)) or (row['status']=='scheduled' and (live or at>=kick)):
       q=None;check['status']='stage_mismatch'
     if sport=='badminton' and q and row.get('status') in ('scheduled','live') and not BADMINTON_QUALITY['phase_compatible'](row,q):
      q=None;check['status']='stage_mismatch'
    except (KeyError,TypeError,ValueError,AttributeError):
     check['status']='invalid_identity_or_market'
   if sport in ('badminton','volleyball','basketball'):
    status=check['status']
    # Identity conflicts take precedence over market-shape diagnostics.
    if status in ('missing_response','ambiguous_identity','conflicting_response','stage_mismatch'):reason=status
    else:reason=badminton_market_gap(returned[slug][0],q,ctx,sport)
    check['priceGapReason']=reason
   results.append((row,ctx,q,check))
 return results
