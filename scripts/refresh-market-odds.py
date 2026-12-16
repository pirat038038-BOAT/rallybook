"""Resumable all-match market inventory, bounded refresh and dated price evidence."""
import argparse,concurrent.futures,datetime as dt,gzip,json,pathlib,runpy,time,urllib.request,urllib.error,threading,email.utils
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'markets';STATE=ROOT/'data/market-refresh-state.json.gz';CACHE=pathlib.Path('/tmp/rally-market-cache');CACHE.mkdir(exist_ok=True);M=runpy.run_path(str(ROOT/'scripts/market-parser.py'));CORE=['moneyline','totals','handicap','correctScore'];TZ=ZoneInfo('Asia/Bangkok')
ROUND_LABEL=runpy.run_path(str(ROOT/'scripts/tennis-round-labels.py'))['explicit_round_label']
def read(path):
 b=path.read_bytes();return json.loads(gzip.decompress(b) if path.suffix=='.gz' else b)
def save(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True);b=json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode();tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(gzip.compress(b,mtime=0) if path.suffix=='.gz' else b);tmp.replace(path)
def read_verified_cache(path,ttl,players,mid,clock):
 # Only a parseable exact-participant response is reusable. Preserve its
 # observation time; a failed cached page must not block a fresh request.
 if ttl<=0:return None
 try:
  stamp=path.stat().st_mtime
  if not 0<=clock-stamp<ttl:return None
  if path.suffix=='.gz':
   with gzip.open(path,'rb') as stream:body=stream.read(10000001)
  else:
   with path.open('rb') as stream:body=stream.read(10000001)
  if len(body)>10000000:return None
  return M['parse'](body,players,mid,dt.datetime.fromtimestamp(stamp,TZ).isoformat())
 except Exception:return None

def elapsed_attempt(old,now):
 # Missing timestamps may be new work; malformed or future timestamps
 # cannot establish that the retry window has elapsed.
 stamp=(old or {}).get('lastAttemptAt') or (old or {}).get('checkedAt')
 if not stamp:return float('inf')
 try:
  previous=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
  if previous.tzinfo is None or now.tzinfo is None:return None
  age=(now-previous).total_seconds()
  return age if age>=0 else None
 except (ValueError,TypeError,AttributeError,OverflowError):return None

def eligible(old,row,day,today,now):
 if not old:return True
 age=elapsed_attempt(old,now)
 if age is None:return False
 if old.get('lastError'):return age>=3600
 terminal=row[5] in ['completed','retired','walkover','cancelled'];complete=all(old.get('markets',{}).get(k) for k in CORE)
 wait=30*86400 if terminal and complete else 7*86400 if day<today-dt.timedelta(days=14) else 86400 if terminal else 3600
 return age>=wait

def hourly_eligible(old,day,today,now):
 # Use elapsed time, not a wall-clock bucket: delayed consecutive hourly
 # workflows can start in the same Bangkok hour. Allow five minutes of
 # scheduling jitter for successful checks, but give failures a full hour.
 # The provider Retry-After gate remains independent and authoritative.
 if not today-dt.timedelta(days=1)<=day<=today+dt.timedelta(days=3):return False
 age=elapsed_attempt(old,now)
 return age is not None and age>=(3600 if (old or {}).get('lastError') else 3300)

def complete_winner(markets):
 # Both valid prices must belong to the same bookmaker and full match.
 for group in markets.get('moneyline',[]):
  if group.get('period')!='match':continue
  for book in group.get('bookmakers',[]):
   selections=book.get('selections',{})
   prices=[selections.get(side,{}).get('price') for side in ('A','B')]
   if isinstance(book.get('name'),str) and book['name'].strip().casefold() not in ('','unknown','not disclosed','not_disclosed','n/a','-','ไม่ระบุ bookmaker') and all(type(p) in (int,float) and 1<p<100000 for p in prices):return True
 return False

def winner_source_outcome(result,error=None):
 # Classify the current response BEFORE historical groups are retained.
 # A source count of zero is explicit evidence, not an inferred absence.
 if error:
  msg=str(error.get('error','')).lower()
  if 'participant identity mismatch' in msg:return 'identity_rejected'
  if 'retry-after' in msg or 'http error 429' in msg:return 'rate_limited'
  if 'http error 403' in msg:return 'access_denied'
  return 'request_or_parse_error'
 markets=result.get('markets',{})
 if complete_winner(markets):return 'complete_ab'
 if markets.get('moneyline'):return 'partial_or_nonmatch_ab'
 status=result.get('marketStatus',{}).get('moneyline',{})
 offers=status.get('reportedOffers')
 if type(offers) is int and offers==0:return 'source_reports_zero'
 if type(offers) is int and offers>0:return 'advertised_but_unparsed'
 return 'unconfirmed_no_quotes'

PAIR_MARKETS={'moneyline':('moneyline',None,('A','B')),
              'totals':('totals',None,('Over','Under')),
              'setHandicap':('handicap','sets',('A','B')),
              'gameHandicap':('handicap','games',('A','B')),
              'oddEven':('oddEven',None,('Odd','Even'))}

def market_source_outcomes(result,error=None):
 # Audit only the latest source response, BEFORE retention of old quotes.
 # This is source availability, not the published freshness numerator.
 if error:
  reason=winner_source_outcome(None,error)
  return {m:reason for m in (*PAIR_MARKETS,'correctScore')}
 markets=result.get('markets',{});statuses=result.get('marketStatus',{})
 def price(v):
  p=v.get('price') if isinstance(v,dict) else None
  return type(p) in (int,float) and 1<p<100000
 def named_book(b):
  n=b.get('name')
  return isinstance(n,str) and n.strip().casefold() not in ('','unknown','not disclosed','not_disclosed','n/a','-','ไม่ระบุ bookmaker')
 def no_groups(family):
  n=statuses.get(family,{}).get('reportedOffers')
  return 'source_reports_zero' if type(n) is int and n==0 else 'advertised_but_unparsed' if type(n) is int and n>0 else 'unconfirmed_no_quotes'
 out={}
 for market,(family,unit,required) in PAIR_MARKETS.items():
  all_groups=markets.get(family,[])
  groups=[g for g in all_groups if g.get('period')=='match' and (unit is None or g.get('unit')==unit)]
  if market in ('totals','setHandicap','gameHandicap'):
   groups=[g for g in groups if g.get('unit') in ('sets','games') and g.get('line') not in (None,'')]
  if not groups:
   out[market]='other_scope_or_unconfirmed_unit' if all_groups else no_groups(family)
   continue
  out[market]='complete_pair' if any(named_book(b) and all(price(b.get('selections',{}).get(s)) for s in required)
     for g in groups for b in g.get('bookmakers',[])) else 'partial_or_unnamed_pair'
 # Best-of-three and best-of-five correct score require different outcome
 # sets. Count availability only, never claim completeness without format.
 out['correctScore']='quoted_outcomes' if any(named_book(b) and any(price(v) for v in b.get('selections',{}).values())
     for g in markets.get('correctScore',[]) if g.get('period')=='match' for b in g.get('bookmakers',[])) else ('partial_or_other_scope' if markets.get('correctScore') else no_groups('correctScore'))
 return out

def tally_market_outcomes(audit,category,status,outcomes):
 for market,outcome in outcomes.items():
  for counters in (audit.setdefault('marketSourceOutcomes',{}),
    audit.setdefault('marketByCategory',{}).setdefault(category,{}),
    audit.setdefault('marketByFixtureStatus',{}).setdefault(str(status or 'unknown'),{})):
   counts=counters.setdefault(market,{})
   counts[outcome]=counts.get(outcome,0)+1

def tally_source_outcome(audit,category,status,outcome):
 # All attempted rows contribute exactly one outcome; no prices are invented.
 for counts in (audit.setdefault('winnerSourceOutcomes',{}),
                audit.setdefault('winnerByCategory',{}).setdefault(category,{}),
                audit.setdefault('winnerByFixtureStatus',{}).setdefault(str(status or 'unknown'),{})):
  counts[outcome]=counts.get(outcome,0)+1

def record_winner_gap_fixture(audit,mid,category,status,outcome,checked_at,error=None):
 # Keep exact source outcomes for individual attempted fixtures so the
 # next diagnostic can distinguish missing offers from rejected identity.
 # This is the most recent batch only, never a permanent absence claim.
 if not isinstance(mid,str) or not __import__('re').fullmatch(r'te-\d+',mid):return
 try:
  stamp=dt.datetime.fromisoformat(checked_at)
  if stamp.tzinfo is None:return
 except (ValueError,TypeError):return
 rows=audit.setdefault('winnerFixtureOutcomes',{})
 old=rows.get(mid)
 entry={'outcome':outcome,'category':category,'status':status or 'unknown','checkedAt':stamp.isoformat()}
 proof=(error or {}).get('identityEvidence')
 if outcome=='identity_rejected' and isinstance(proof,dict) and isinstance(proof.get('reason'),str):
  entry['identityReason']=proof['reason']
  if proof['reason']=='scoreboard_missing' and proof.get('pageStructure') in ('winner_cells_without_scoreboard','detail_table_without_scoreboard','winner_menu_without_scoreboard','no_recognized_match_structure'):
   entry['identityPageStructure']=proof['pageStructure']
 if old and dt.datetime.fromisoformat(old['checkedAt'])>stamp:return
 if old and dt.datetime.fromisoformat(old['checkedAt'])==stamp and old!=entry:
  entry={'outcome':'conflicting_attempt','category':'unknown','status':'unknown','checkedAt':stamp.isoformat()}
 rows[mid]=entry

def prior_market_matches_fixture(previous,mid,day,discipline,players):
 # Retain a historical quote after a failed fetch only when its original
 # ordered player proof, date and format still match today's fixture.
 if not isinstance(previous,dict) or previous.get('id')!=mid or previous.get('day')!=day or previous.get('discipline')!=discipline:return False
 proof=previous.get('participantProof')
 if not isinstance(proof,list) or len(proof)!=2:return False
 try:expected=[M['expected_members'](p) for p in players]
 except (KeyError,TypeError,ValueError,AttributeError):return False
 if len(expected)!=2 or not all(expected) or expected[0]&expected[1]:return False
 for side,members in zip(proof,expected):
  if not isinstance(side,list) or any(not isinstance(u,str) or not u.startswith('https://www.tennisexplorer.com/player/') for u in side) or len(set(side))!=len(side) or set(side)!=members:return False
 return True

def retain_previous_markets(result,previous):
 # A previous A/B observation is meaningful only for the identical ordered
 # teams and fixture date. In particular a reversed listing must not silently
 # assign the old A price to the new A participant. Historical odds history
 # remains intact; never combine the old and new selections.
 if not previous:return 0
 def identity(m):
  proof=m.get('participantProof')
  if not isinstance(proof,list) or len(proof)!=2:return None
  if any(not isinstance(side,list) or not side or any(not isinstance(u,str) or not u.startswith('https://www.tennisexplorer.com/player/') for u in side) or len(set(side))!=len(side) for side in proof):return None
  if set(proof[0])&set(proof[1]):return None
  if not all(m.get(k) for k in ('id','day','discipline')):return None
  return (m['id'],m['day'],m['discipline'],tuple(tuple(sorted(side)) for side in proof))
 current=identity(result)
 if current is None or current!=identity(previous):return 0
 count=0
 for k,groups in previous.get('markets',{}).items():
  if k not in result['markets'] or not groups or result['markets'][k]:continue
  # An explicitly contradictory source response is not simple absence.
  # Never revive an entire old family after its current quotes were rejected.
  if result.get('conflictingSelectionsRejected',{}).get(k):continue
  prior=previous.get('retainedMarkets',{}).get(k,{})
  checked=prior.get('checkedAt') or previous.get('checkedAt')
  try:
   t=dt.datetime.fromisoformat(checked)
   now=dt.datetime.fromisoformat(result['checkedAt'])
   if t.tzinfo is None or now.tzinfo is None or t>now:continue
  except (KeyError,TypeError,ValueError):continue
  result['markets'][k]=groups
  result.setdefault('retainedMarkets',{})[k]={'checkedAt':checked,'sourceHash':prior.get('sourceHash') or previous.get('sourceHash'),'reason':'Latest source check did not return this previously verified market; ordered participant identity unchanged'}
  count+=1
 return count

def secondary_market_priority(old,now):
 # Prefer recent, explicit evidence of incomplete advertised markets.
 # Do not count retained groups as current evidence or assume absent markets
 # exist. Bounded bonus cannot outrank the existing known-start winner lane.
 evidence=old.get('lastSourceMarketOutcomes')
 if not isinstance(evidence,dict):return 0
 try:
  checked=dt.datetime.fromisoformat(evidence['checkedAt'].replace('Z','+00:00'))
  age=(now-checked).total_seconds()
  if not 0<=age<=86400:return 0
 except (KeyError,ValueError,TypeError,AttributeError):return 0
 outcomes=evidence.get('outcomes')
 if not isinstance(outcomes,dict):return 0
 # A known partial pair merits another check. A confirmed zero, access
 # failure or unknown scope is not affirmative evidence of an offered pair.
 weights={'advertised_but_unparsed':3,'partial_or_unnamed_pair':2}
 return sum(weights.get(outcomes.get(k),0) if isinstance(outcomes.get(k),str) else 0
            for k in ('totals','setHandicap','gameHandicap'))

def advertised_winner_priority(old,now):
 # Prioritize explicit recent source evidence of missing/partial A/B, not
 # retained odds or source-zero outcomes. The hourly retry gate still applies.
 if old.get('winnerComplete') or old.get('lastError'):return 0
 evidence=old.get('lastSourceMarketOutcomes')
 if not isinstance(evidence,dict):return 0
 try:
  stamp=dt.datetime.fromisoformat(evidence['checkedAt'].replace('Z','+00:00'))
  if not 0<=(now-stamp).total_seconds()<=86400:return 0
 except (KeyError,ValueError,TypeError,AttributeError):return 0
 outcomes=evidence.get('outcomes')
 if not isinstance(outcomes,dict):return 0
 state=outcomes.get('moneyline')
 return 18 if state=='advertised_but_unparsed' else 12 if state=='partial_or_unnamed_pair' else 0

def recent_zero_winner(old,now):
 # Recent explicit zero offers are a lower-yield recovery hint, not proof
 # of permanent absence. Never use malformed, future or failed evidence.
 if not old or old.get('winnerComplete') or old.get('lastError'):return False
 proof=old.get('lastSourceMarketOutcomes')
 if not isinstance(proof,dict):return False
 outcomes=proof.get('outcomes')
 if not isinstance(outcomes,dict) or outcomes.get('moneyline')!='source_reports_zero':return False
 try:
  stamp=dt.datetime.fromisoformat(proof['checkedAt'].replace('Z','+00:00'))
  return 0<=(now-stamp).total_seconds()<=10800
 except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return False

def confirmed_bangkok_start(row):
 # A clock string alone does not establish a confirmed local start.
 return len(row)>11 and row[11]=='Thailand' and isinstance(row[1],str) and bool(__import__('re').fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',row[1]))

def scheduled_price_gap_priority(old,row,now,fixture_day):
 # Only rank known-start, upcoming Bangkok fixtures with missing daily A/B
 # and missing verified winner evidence. Never increase request limits.
 if row[5]!='scheduled' or (old or {}).get('winnerComplete') or (old or {}).get('lastError') or recent_zero_winner(old,now):
  return 0
 prices=row[8]
 if isinstance(prices,list) and len(prices)==2 and all(type(p) in (int,float) and 1<p<float('inf') for p in prices):
  return 0
 if not isinstance(fixture_day,dt.date) or fixture_day!=now.astimezone(TZ).date():
  return 0
 # Daily fixture times are Bangkok-local; unknown time remains in normal rotation.
 if not confirmed_bangkok_start(row):
  return 0
 kickoff=dt.datetime.combine(fixture_day,dt.time.fromisoformat(row[1]),TZ)
 minutes=(kickoff-now).total_seconds()/60
 if not 0<=minutes<=360:return 0
 return 10 if minutes<=120 else 5

def winner_priority(old,row,now):
 # A listing with current start time and both prices is a recovery hint,
 # not market evidence. A recent listing pair on an untimed row can also
 # justify a smaller recovery bonus, without inferring its start time.
 if row[5] in ('completed','retired','walkover','cancelled','postponed'):return 0
 old=old or {}
 missing=sum(not old.get('markets',{}).get(k) for k in CORE+['oddEven'])
 winner_missing=not old.get('winnerComplete',False)
 stamp=old.get('winnerCheckedAt')
 try:
  t=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
  stale=not 0<=(now-t).total_seconds()<3600
 except (ValueError,TypeError,AttributeError):stale=True
 proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
 prices=proof.get('freshPrices')
 try:
  observed=dt.datetime.fromisoformat(proof.get('checkedAt','').replace('Z','+00:00'))
  listing_recent=0<=(now-observed).total_seconds()<=3600
 except (ValueError,TypeError,AttributeError):listing_recent=False
 timed=confirmed_bangkok_start(row)
 listing_ab=listing_recent and isinstance(prices,list) and len(prices)==2 and all(type(p) in (int,float) and 1<p<100000 for p in prices)
 # If a recent source explicitly reports no winner offers and the listing
 # does not suggest otherwise, favor potentially recoverable pairs in the
 # urgent lane. Keep normal rotation, secondary bonuses and retry gates.
 winner_bonus=14 if winner_missing else 7 if stale else 0
 if winner_missing and not listing_ab and recent_zero_winner(old,now):winner_bonus=0
 listing_bonus=(28 if timed else 12) if listing_ab and (winner_missing or stale) and not old.get('lastError') else 0
 return missing+winner_bonus+listing_bonus+secondary_market_priority(old,now)+advertised_winner_priority(old,now)

def overdue_winner_gap_priority(old,row,day,today,now):
 # Give untested or overdue active fixtures a bounded recovery bonus.
 # Keep ordinary rotation, hourly eligibility, time limits and backoff intact.
 # This is queue priority only; never promote a listing into verified odds.
 old=old or {}
 if day!=today or row[5]!='scheduled' or old.get('winnerComplete') or old.get('lastError') or recent_zero_winner(old,now):
  return 0
 age=elapsed_attempt(old,now)
 if age is None:return 0
 if age==float('inf'):return 12
 return 8 if age>=10800 else 4 if age>=7200 else 0

def active_recovery_hints(report,today,now):
 # Use only recent, same-day audit evidence. The report is advisory:
 # no alternate-source link or archive repair is a reason to fetch here.
 if not isinstance(report,dict) or report.get('date')!=today.isoformat():return {}
 try:
  stamp=dt.datetime.fromisoformat(report['generatedAt'].replace('Z','+00:00'))
  if not 0<=(now-stamp).total_seconds()<=3600:return {}
  tennis=report['sports']['tennis']
  missing=set(tennis['winnerAudit']['recoveryMatchIds'])
  scope=tennis['recoveryStatusScope']
  active=set(scope['byScope']['active']['matchIds'])
  lanes=scope['byLane']
  memberships={}
  for lane,groups in lanes.items():
   for name,entry in groups.items():
    for mid in entry['matchIds']:
     if isinstance(mid,str):memberships.setdefault(mid,set()).add((lane,name))
  weights={'review_source_parser':6,'normal_source_retry':4}
  return {mid:weights[lane] for mid in missing&active if isinstance(mid,str)
          and len(memberships.get(mid,set()))==1
          for lane,name in memberships[mid] if name=='active' and lane in weights}
 except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return {}

def active_recovery_priority(hints,old,row,day,today,now):
 # Apply a small bonus only within existing hourly eligibility and urgent
 # quota. A stale report must not override the current fixture or state.
 old=old or {}
 if day!=today or row[5] not in ('scheduled','live') or old.get('lastError') or old.get('winnerComplete') or recent_zero_winner(old,now):return 0
 if not hourly_eligible(old,day,today,now):return 0
 return hints.get(row[0],0)

def detail_field_gap_priority(old,row,event,day,today,now):
 # Existing match-detail requests can also recover round, surface and venue.
 # Use the same retry/time/backoff limits; never infer a field from a price.
 if not today<=day<=today+dt.timedelta(days=3) or row[5] not in ('scheduled','live','completed','retired') or (old or {}).get('lastError'):return 0
 if not hourly_eligible(old,day,today,now):return 0
 proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
 detail=proof.get('matchFields')
 if not isinstance(detail,dict) or detail.get('matchId')!=row[0] or detail.get('participants')!=row[3:5] or detail.get('discipline')!=row[10] or detail.get('sourceDate')!=row[12] or detail.get('source')!='https://www.tennisexplorer.com/match-detail/?id='+row[0].removeprefix('te-'):detail={}
 def present(value):
  return isinstance(value,str) and value.strip().lower() not in ('','-','—','unknown','n/a','none')
 surface=detail.get('surface') in ('HARD','CLAY','GRASS','CARPET') or event.get('surface') in ('HARD','CLAY','GRASS','CARPET') and not (event.get('surface')=='HARD' and event.get('venue')=='I' and not event.get('surfaceSource'))
 round_known=bool(ROUND_LABEL(row[9]) or ROUND_LABEL(detail.get('round')))
 venue=detail.get('venue') in ('I','O') or event.get('venue') in ('I','O')
 # A missing confirmed Bangkok kickoff and an explicitly unlinked edition
 # are additional recovery hints, not permission to invent time or identity.
 # This uses the same match-detail page and existing hourly budget.
 time_gap=not confirmed_bangkok_start(row)
 edition_gap=event.get('eventIdentity')=='unlinked_source_group'
 # Keep the bonus bounded; exact metadata extraction and cooldown are unchanged.
 return 3*int(not round_known)+2*int(not surface)+int(not venue)+3*int(time_gap)+2*int(edition_gap)

def daily_column_gap_priority(old,row,event,day,today,now):
 # This bonus only changes ordering, never availability or provider eligibility.
 # Prefer active and near-future boards where one detail request can recover
 # several missing daily fields. Do not chase a previously verified empty
 # winner market or assign quotes from unrelated events.
 old=old or {}
 if not today<=day<=today+dt.timedelta(days=3) or row[5] not in ('scheduled','live'):return 0
 if old.get('lastError') or not hourly_eligible(old,day,today,now):return 0
 prices=row[8]
 pair=isinstance(prices,list) and len(prices)==2 and all(type(p) in (int,float) and 1<p<100000 for p in prices)
 missing_pair=not pair and not old.get('winnerComplete') and not recent_zero_winner(old,now)
 details=detail_field_gap_priority(old,row,event,day,today,now)
 # Limit the combined bonus to avoid starving rotation and existing fresh
 # winner evidence priorities. Unknown times are never invented.
 return min(12,(8 if missing_pair else 0)+(4 if details>=5 and missing_pair else 0))

def column_audit_hints(report,today,now):
 # Previous hourly audit is advisory only. Allow delayed hourly runs and
 # Bangkok midnight rollover, but never use a report older than two hours.
 if not isinstance(report,dict) or report.get('auditState')!='checked':return {}
 try:
  stamp=dt.datetime.fromisoformat(report['generatedAt'].replace('Z','+00:00'))
  if not 0<=(now-stamp).total_seconds()<=7200:return {}
  if report.get('date')!=stamp.astimezone(TZ).date().isoformat():return {}
  hints={}
  allowed={'round','surface','specificSurface','venue','startTime','priceAB'}
  for d in report.get('days',[]):
   if d.get('state')!='checked':continue
   day=dt.date.fromisoformat(d['date'])
   if not today<=day<=today+dt.timedelta(days=3):continue
   for field,col in d.get('columns',{}).items():
    if field not in allowed or col.get('state')!='below_target':continue
    eligible=col.get('eligibleMatchIds',[])
    missing=col.get('missingMatchIds',[])
    if not isinstance(eligible,list) or not isinstance(missing,list):continue
    for mid in set(eligible)&set(missing):
     if isinstance(mid,str) and mid.startswith('te-') and mid[3:].isdigit():
      hints.setdefault((day,mid),set()).add(field)
  return hints
 except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return {}

def column_audit_priority(hints,old,row,event,day,today,now):
 # Use only the existing eligible detail requests; no extra quota or retry.
 if not detail_field_gap_priority(old,row,event,day,today,now):return 0
 fields=hints.get((day,row[0]),set())
 return min(6,3*int('round' in fields)+2*int(bool(fields&{'surface','specificSurface'}))+int('venue' in fields)+2*int('startTime' in fields))

def audited_price_gap_priority(hints,old,row,day,today,now):
 # The prior report only prioritizes a currently missing A/B pair.
 # Never re-request an already verified winner market just to fill a listing.
 old=old or {}
 if not today<=day<=today+dt.timedelta(days=3) or row[5] not in ('scheduled','live'):return 0
 if old.get('lastError') or old.get('winnerComplete') or recent_zero_winner(old,now):return 0
 if not hourly_eligible(old,day,today,now):return 0
 if 'priceAB' not in hints.get((day,row[0]),set()):return 0
 prices=row[8]
 if isinstance(prices,list) and len(prices)==2 and all(type(p) in (int,float) and 1<p<100000 for p in prices):return 0
 # Single bounded bonus for the pair, not three bonuses for A, B and A/B.
 return 6

def untimed_price_recovery_eligible(old,row,day,today,now):
 # Untimed matches can have valid source odds without a known kickoff.
 # Reserve only an eligible, active current-day fixture with a missing pair.
 # A recent explicitly empty winner market is not a recovery opportunity.
 old=old or {}
 if day!=today or row[5] not in ('scheduled','live') or confirmed_bangkok_start(row):return False
 if old.get('lastError') or old.get('winnerComplete') or recent_zero_winner(old,now):return False
 if not hourly_eligible(old,day,today,now):return False
 prices=row[8]
 return not (isinstance(prices,list) and len(prices)==2 and all(type(p) in (int,float) and 1<p<100000 for p in prices))

def round_gap_recovery_eligible(old,row,day,today,now):
 # A current-day match with no retained round is an opportunity to reuse
 # an existing detail request. Do not prioritize conflicting/invalid labels,
 # retry failures, or claim a round exists when the provider has not shown it.
 if day!=today or row[5] not in ('scheduled','live','completed','retired'):return False
 if (old or {}).get('lastError') or not hourly_eligible(old,day,today,now):return False
 if len(row)<17 or not isinstance(row[16],dict):return False
 proof=row[16];detail=proof.get('matchFields')
 if proof.get('catalogueTournamentConflict'):return False
 if detail and (not isinstance(detail,dict) or detail.get('matchId')!=row[0] or detail.get('participants')!=row[3:5] or detail.get('sourceDate')!=row[12] or detail.get('discipline')!=row[10] or detail.get('source')!='https://www.tennisexplorer.com/match-detail/?id='+row[0].removeprefix('te-')):return False
 def missing(value):
  return value is None or isinstance(value,str) and value.strip().lower() in ('','-','—','unknown','unconfirmed','n/a','none')
 return missing(row[9]) and missing((detail or {}).get('round'))

def surface_gap_recovery_eligible(old,row,event,day,today,now):
 # Only current-day missing specific courts, using the existing exact-match
 # detail request. A mixed edition or indoor-only label is not a court.
 if day!=today or row[5] not in ('scheduled','live','completed','retired'):return False
 if (old or {}).get('lastError') or not hourly_eligible(old,day,today,now):return False
 if len(row)<17 or not isinstance(row[16],dict):return False
 proof=row[16];detail=proof.get('matchFields')
 if proof.get('catalogueTournamentConflict'):return False
 if detail and (not isinstance(detail,dict) or detail.get('matchId')!=row[0] or detail.get('participants')!=row[3:5] or detail.get('sourceDate')!=row[12] or detail.get('discipline')!=row[10] or detail.get('source')!='https://www.tennisexplorer.com/match-detail/?id='+row[0].removeprefix('te-')):return False
 courts=('HARD','CLAY','GRASS','CARPET')
 if (detail or {}).get('surface') in courts:return False
 if event.get('surface') in courts and not (event.get('surface')=='HARD' and event.get('venue')=='I' and not event.get('surfaceSource')):return False
 # A retained reviewed catalogue court may already satisfy the gap. The
 # audit revalidates its identity separately; avoid needless requests here.
 meta=proof.get('catalogueMetadata')
 if isinstance(meta,dict) and meta.get('surface') in courts and meta.get('matchId')==row[0] and meta.get('participants')==row[3:5] and meta.get('localDate')==day.isoformat() and meta.get('discipline')==row[10]:return False
 return True

def hourly_order(candidates,today,limit,untimed_ids=None,round_gap_ids=None,surface_gap_ids=None):
 # Reserve at most half today's slots for matches with missing market evidence.
 # Retain oldest-attempt rotation and nearby-date ordering for the other half.
 # A repeated source ID must never consume two slots. Conflicting records
 # are excluded until the fixture identity is reconciled.
 unique={};conflicts=set()
 for item in candidates:
  mid=item[2]
  if mid in unique and unique[mid]!=item:conflicts.add(mid)
  else:unique[mid]=item
 ordered=sorted((item for mid,item in unique.items() if mid not in conflicts),key=lambda x:x[:3])
 current=[x for x in ordered if x[3]==today.isoformat()]
 # Protect one of each ten planned slots for current-day missing pairs
 # without confirmed kickoff. This is part of the existing urgent half,
 # not extra requests, and unused slots return to normal rotation.
 untimed_ids=untimed_ids or set()
 untimed=sorted((x for x in current if x[2] in untimed_ids),key=lambda x:(x[1],-x[-1],x[2]))[:limit//10]
 untimed_picked={x[2] for x in untimed}
 # A round-gap lane consumes at most 10% of the same urgent half.
 # Oldest attempt first; never displace the existing untimed reservation.
 round_gap_ids=round_gap_ids or set()
 round_jobs=sorted((x for x in current if x[2] in round_gap_ids and x[2] not in untimed_picked),key=lambda x:(x[1],-x[-1],x[2]))[:limit//10]
 round_picked={x[2] for x in round_jobs}
 # Specific-court requests occupy at most another tenth of the same
 # urgent half. A match already reserved for round or odds is not duplicated.
 surface_gap_ids=surface_gap_ids or set()
 surface_jobs=sorted((x for x in current if x[2] in surface_gap_ids and x[2] not in untimed_picked|round_picked),key=lambda x:(x[1],-x[-1],x[2]))[:limit//10]
 surface_picked={x[2] for x in surface_jobs}
 urgent=sorted([x for x in current if x[-1]>0 and x[2] not in untimed_picked|round_picked|surface_picked],key=lambda x:(-x[-1],x[1],x[2]))[:max(0,limit//2-len(untimed)-len(round_jobs)-len(surface_jobs))]
 picked={x[2] for x in urgent}|untimed_picked|round_picked|surface_picked
 # Today's large boards can consume the entire time budget before tomorrow's
 # fixtures are reached. Reserve up to two of ten slots for future days,
 # alternating across dates and preserving oldest-attempt order within each.
 # The first future slot is early enough to survive a short time budget.
 future_days={}
 for x in ordered:
  if today.isoformat()<x[3]<=(today+dt.timedelta(days=3)).isoformat():
   future_days.setdefault(x[3],[]).append(x)
 # Within each future day, interleave missing-field priority and oldest-attempt rotation.
 # Use a 20% future allocation within the same request cap and eligibility gates.
 for day,items in future_days.items():
  items=list({x[2]:x for x in items}.values())
  ranked=sorted(items,key=lambda x:(-x[-1],x[1],x[2]))
  chosen=set();mixed=[];i=j=0
  while len(mixed)<len(items):
   if len(mixed)%2==0:
    while ranked[i][2] in chosen:i+=1
    item=ranked[i];i+=1
   else:
    while items[j][2] in chosen:j+=1
    item=items[j];j+=1
   mixed.append(item);chosen.add(item[2])
  future_days[day]=mixed
 future=[]
 while future_days and len(future)<limit//5:
  for day in sorted(future_days):
   if len(future)>=limit//5:break
   future.append(future_days[day].pop(0))
   if not future_days[day]:del future_days[day]
 picked.update(x[2] for x in future)
 rotation=[x for x in ordered if x[2] not in picked]
 # Interleave rather than draining the urgent lane before the time budget expires.
 out=[]
 for i in range(limit):
  if i%10==0 and untimed:out.append(untimed.pop(0))
  elif i%10==4 and round_jobs:out.append(round_jobs.pop(0))
  elif i%10==6 and surface_jobs:out.append(surface_jobs.pop(0))
  elif i%10 in (3,9) and future:out.append(future.pop(0))
  elif i%2==0 and urgent:out.append(urgent.pop(0))
  elif rotation:out.append(rotation.pop(0))
  elif urgent:out.append(urgent.pop(0))
  elif future:out.append(future.pop(0))
  elif untimed:out.append(untimed.pop(0))
  elif round_jobs:out.append(round_jobs.pop(0))
  elif surface_jobs:out.append(surface_jobs.pop(0))
  else:break
 return [x[2:-1] for x in out]

def source_pause_until(code,retry_after,now):
 # Respect denied access and rate limits; never shorten the default pause.
 if code not in (403,429):return None
 until=now+(86400 if code==403 else 3600)
 if retry_after:
  try:requested=now+float(retry_after)
  except (TypeError,ValueError):
   try:requested=email.utils.parsedate_to_datetime(retry_after).timestamp()
   except (TypeError,ValueError,OverflowError,AttributeError):requested=until
  if requested>until and requested<float('inf'):until=requested
 return until

def latest_nonempty_hourly_attempt(previous,current):
 # Keep source diagnostics from the most recent actual hourly requests.
 # A zero-attempt run or archive run must not overwrite that evidence.
 # Legacy indexes without this field can seed it only from real hourly attempts.
 def snapshot(row):
  if not isinstance(row,dict) or row.get('refreshMode')!='hourly':return None
  n=row.get('attemptedThisRun')
  if type(n) is not int or n<=0 or not isinstance(row.get('attemptedByDate'),dict):return None
  if not row.get('finishedAt') or not row.get('lastAttemptAt'):return None
  return {k:row.get(k) for k in ('lastAttemptAt','finishedAt','refreshMode','eligibleThisRun','attemptedThisRun','failedThisRun','attemptedByDate','plannedThisRun','deferredThisRun')}
 return snapshot(current) or snapshot(previous.get('lastNonemptyHourlyAttempt')) or snapshot(previous)

def latest_hourly_attempts_by_date(previous,current,today):
 # Retain only the last actual hourly batch touching each nearby fixture date.
 # These are batch diagnostics, NOT a cumulative daily tally or current odds.
 lower=(today-dt.timedelta(days=1)).isoformat();upper=(today+dt.timedelta(days=3)).isoformat()
 result={}
 def add(day,row):
  if not isinstance(day,str) or not lower<=day<=upper:return
  try:
   if dt.date.fromisoformat(day).isoformat()!=day:return
   start=dt.datetime.fromisoformat(row['lastAttemptAt']);end=dt.datetime.fromisoformat(row['finishedAt'])
   if start.tzinfo is None or end.tzinfo is None or end<start:return
   audit=row['audit'];n=audit.get('attempted')
   if type(n) is not int or n<=0:return
   if day in result and dt.datetime.fromisoformat(result[day]['finishedAt'])>end:return
  except (AttributeError,KeyError,TypeError,ValueError):return
  result[day]={'lastAttemptAt':row['lastAttemptAt'],'finishedAt':row['finishedAt'],'audit':audit}
 saved=previous.get('lastHourlyAttemptByFixtureDate')
 if isinstance(saved,dict):
  for day,row in saved.items():add(day,row)
 # Legacy indexes may seed only from the most recent real hourly batch.
 for run in (latest_nonempty_hourly_attempt(previous,{}),latest_nonempty_hourly_attempt({},current)):
  if not run:continue
  for day,audit in run['attemptedByDate'].items():
   add(day,{'lastAttemptAt':run['lastAttemptAt'],'finishedAt':run['finishedAt'],'audit':audit})
 return dict(sorted(result.items()))

def recent_winner_fixture_outcomes(previous,current,today):
 # Separate rolling evidence from latest-batch counters. A later small
 # batch must not erase still-recent observations from earlier batches.
 # Store each exact fixture/date once and prune on every flush.
 result={}
 try:
  end=dt.datetime.fromisoformat(current['finishedAt'])
  if end.tzinfo is None:return result
 except (KeyError,TypeError,ValueError):return result
 lower=(today-dt.timedelta(days=1)).isoformat()
 upper=(today+dt.timedelta(days=3)).isoformat()
 def add(day,mid,row,start,finish):
  if not isinstance(day,str) or not lower<=day<=upper or not isinstance(mid,str) or not __import__('re').fullmatch(r'te-\d+',mid) or not isinstance(row,dict):return
  try:
   if dt.date.fromisoformat(day).isoformat()!=day:return
   stamp=dt.datetime.fromisoformat(row['checkedAt'])
   if not start<=stamp<=finish<=end or not dt.timedelta(0)<=end-stamp<=dt.timedelta(hours=1):return
   if not all(isinstance(row.get(k),str) for k in ('outcome','category','status')):return
  except (KeyError,TypeError,ValueError):return
  rows=result.setdefault(day,{})
  old=rows.get(mid)
  if old and dt.datetime.fromisoformat(old['checkedAt'])>stamp:return
  entry={k:row[k] for k in ('outcome','category','status','checkedAt','identityReason','identityPageStructure') if isinstance(row.get(k),str)}
  if old and dt.datetime.fromisoformat(old['checkedAt'])==stamp and old!=entry:
   entry={'outcome':'conflicting_attempt','category':'unknown','status':'unknown','checkedAt':stamp.isoformat()}
  rows[mid]=entry
 saved=previous.get('recentWinnerFixtureOutcomes')
 if isinstance(saved,dict):
  for day,rows in saved.items():
   if isinstance(rows,dict):
    for mid,row in rows.items():add(day,mid,row,end-dt.timedelta(hours=1),end)
 for day,batch in latest_hourly_attempts_by_date(previous,current,today).items():
  try:
   start=dt.datetime.fromisoformat(batch['lastAttemptAt']);finish=dt.datetime.fromisoformat(batch['finishedAt'])
   rows=batch['audit'].get('winnerFixtureOutcomes')
   if isinstance(rows,dict):
    for mid,row in rows.items():add(day,mid,row,start,finish)
  except (KeyError,TypeError,ValueError):continue
 return result

def current_date_inventory(old,day):
 # Stored market inventory belongs to the original fixture date. Do not
 # count stale quotes under a moved date even before its next request.
 # Keep the prior attempt clock to respect retry throttling; old dated
 # bundles and append-only history remain untouched.
 if not isinstance(old,dict) or not old.get('day') or old['day']==day:return old,False
 return {k:v for k,v in old.items() if k in ('lastAttemptAt','lastError')},True

def refresh(limit=600,seconds=105,since=None,force=False,hourly=False):
 previous_index=read(OUT/'index.json') if (OUT/'index.json').exists() else {}
 now=dt.datetime.now(TZ);today=now.date();start=time.monotonic();state=read(STATE) if STATE.exists() else read(OUT/'index.json');prior=state.get('matches',{});catalog=set();totals={};days={};buckets={};errors=[];bundles={};dirty=set();attempted=0;moved_inventory=0;hourly_candidates=[];untimed_ids=set();round_gap_ids=set();round_gap_attempts=0;surface_gap_ids=set();surface_gap_attempts=0;attempted_days={};backoff=float(state.get('sourceBackoffUntil',0));backoff_lock=threading.Lock()
 recovery_hints={};column_hints={}
 if hourly:
  try:recovery_hints=active_recovery_hints(read(D/'odds-history/update-health.json'),today,now)
  except (OSError,ValueError,TypeError):pass
  try:column_hints=column_audit_hints(read(D/'daily/auto-column-coverage.json'),today,now)
  except (OSError,ValueError,TypeError):pass
 def bundle(day):
  if day not in bundles:
   path=OUT/'dates'/(day+'.json.gz');bundles[day]=read(path) if path.exists() else {'date':day,'matches':{}}
  return bundles[day]
 # Migrate existing per-match records losslessly before removing redundant public files.
 legacy=OUT/'matches'
 if legacy.exists():
  for f in legacy.glob('*.json.gz'):
   d=read(f);bundle(d['day'])['matches'][d['id']]=d;dirty.add(d['day'])
 for f in sorted((D/'daily/dates').glob('*.gz'),reverse=True):
  doc=read(f);day=dt.date.fromisoformat(doc['date']);day_counts=days.setdefault(doc['date'],{'total':0,'checked':0,'available':0})
  for row in doc['matches']:
   mid=row[0];catalog.add(mid);gender=(row[15] if len(row)>15 and row[15] else doc['events'][row[2]].get('gender')) or 'unconfirmed';category=gender+'-'+row[10];counts=totals.setdefault(category,{'total':0,'checked':0,'withPrices':0,**{k:0 for k in CORE+['oddEven']}});counts['total']+=1;day_counts['total']+=1
   old,moved=current_date_inventory(prior.get(mid),doc['date'])
   if moved:
    prior[mid]={**old,'day':doc['date'],'category':category};moved_inventory+=1
    old=prior[mid]
   if old and old.get('checkedAt'):
    counts['checked']+=1;day_counts['checked']+=1
    if old.get('quotes',0):counts['withPrices']+=1;day_counts['available']+=1
    for k,n in old.get('markets',{}).items():
     if k in counts:counts[k]+=bool(n)
   if since and doc['date']<since:continue
   if hourly:
    if hourly_eligible(old,day,today,now):
     # Today always precedes nearby dates; oldest attempt first within each day.
     # New matches do not starve already checked matches indefinitely.
     gap=winner_priority(old,row,now)+scheduled_price_gap_priority(old,row,now,day)+overdue_winner_gap_priority(old,row,day,today,now)+active_recovery_priority(recovery_hints,old,row,day,today,now)+detail_field_gap_priority(old,row,doc['events'].get(row[2],{}),day,today,now)+daily_column_gap_priority(old,row,doc['events'].get(row[2],{}),day,today,now)+column_audit_priority(column_hints,old,row,doc['events'].get(row[2],{}),day,today,now)+audited_price_gap_priority(column_hints,old,row,day,today,now)
     if untimed_price_recovery_eligible(old,row,day,today,now):untimed_ids.add(mid)
     if round_gap_recovery_eligible(old,row,day,today,now):round_gap_ids.add(mid)
     if surface_gap_recovery_eligible(old,row,doc['events'].get(row[2],{}),day,today,now):surface_gap_ids.add(mid)
     hourly_candidates.append((0 if day==today else abs((day-today).days), (old or {}).get('lastAttemptAt') or (old or {}).get('checkedAt') or '',mid,doc['date'],row,doc['players'][row[3]],doc['players'][row[4]],category,gap))
    continue
   if not force and not eligible(old,row,day,today,now):continue
   lane=0 if today<=day<=today+dt.timedelta(days=3) else 1 if today-dt.timedelta(days=14)<=day<=today else 2
   # Missing historical matches advance in every run; old snapshots cannot monopolize the queue.
   kind=0 if not old else 1;key=(lane,kind,category)
   buckets.setdefault(key,[]).append((mid,doc['date'],row,doc['players'][row[3]],doc['players'][row[4]],category))
 candidates=[]
 for lane in range(3):
  for kind in [0,1]:
   lists=[iter(v) for k,v in sorted(buckets.items()) if k[:2]==(lane,kind)]
   while lists and len(candidates)<limit:
    next_lists=[]
    for it in lists:
     try:candidates.append(next(it));next_lists.append(it)
     except StopIteration:pass
     if len(candidates)>=limit:break
    lists=next_lists
 if hourly:candidates=hourly_order(hourly_candidates,today,limit,untimed_ids,round_gap_ids,surface_gap_ids)
 def fetch(item):
  nonlocal backoff
  mid,day,row,a,b,category=item;url='https://www.tennisexplorer.com/match-detail/?id='+mid.removeprefix('te-');cache=CACHE/(mid+'.html.gz');oldcache=CACHE/(mid+'.html')
  try:
   sourcefile=cache if cache.exists() else oldcache
   ttl=0 if hourly else 1800 if day>=today.isoformat() else 86400
   result=read_verified_cache(sourcefile,ttl,[a,b],mid,time.time())
   if result is None:
    with backoff_lock:
     if backoff>time.time():return item,None,{'deferred':True}
    try:
     with urllib.request.urlopen(urllib.request.Request(url,headers={'Cache-Control':'no-cache'}),timeout=12) as response:body=response.read(10000001)
    except urllib.error.HTTPError as error:
     until=source_pause_until(error.code,error.headers.get('Retry-After'),time.time())
     if until is not None:
      with backoff_lock:backoff=max(backoff,until)
     raise
    if len(body)>10000000:raise ValueError('Source response too large')
    checked=dt.datetime.now(TZ).isoformat()
    result=M['parse'](body,[a,b],mid,checked)
    # Do not cache denied, malformed or identity-rejected responses.
    # Cache I/O failure must not discard valid source evidence.
    try:cache.write_bytes(gzip.compress(body,compresslevel=1,mtime=0))
    except OSError:pass
   result.update(day=day,discipline=row[10],category=category,status=row[5],lastAttemptAt=dt.datetime.now(TZ).isoformat());return item,result,None
  except Exception as e:
   error={'id':mid,'source':url,'error':str(e),'checkedAt':dt.datetime.now(TZ).isoformat()}
   if isinstance(e,M['ParticipantIdentityError']):error['identityEvidence']=e.identity_evidence
   return item,None,error
 def flush():
  for day in dirty:save(OUT/'dates'/(day+'.json.gz'),bundle(day))
  dirty.clear();save(STATE,{'lastAttemptAt':now.isoformat(),'matches':prior,'errors':errors[-50:],'sourceBackoffUntil':backoff})
  # Persist after each batch so external job limits never discard backfill progress.
  for f in legacy.glob('*.json.gz') if legacy.exists() else []:f.unlink()
  if legacy.exists() and not any(legacy.iterdir()):legacy.rmdir()
  summary={'format':2,'storage':'dates/{day}.json.gz','lastAttemptAt':now.isoformat(),'finishedAt':dt.datetime.now(TZ).isoformat(),'checkedMatches':sum(bool(v.get('checkedAt')) for mid,v in prior.items() if mid in catalog),'matchesWithPrices':sum(bool(v.get('quotes')) for mid,v in prior.items() if mid in catalog),'attemptedThisRun':attempted,'failedThisRun':len(errors),'plannedThisRun':len(candidates),'deferredThisRun':max(0,len(candidates)-attempted),'sourceBackoffUntil':dt.datetime.fromtimestamp(backoff,TZ).isoformat() if backoff>time.time() else None,'archiveMatches':sum(v['total'] for v in totals.values()),'movedDateInventoryExcluded':moved_inventory,'categories':totals,'days':days,'errors':errors[-50:],'sourceNotOffered':{k:sum(v.get('marketStatus',{}).get(k,{}).get('state')=='not_offered' for v in prior.values()) for k in CORE+['oddEven']},'oddEvenStatus':'Only verified source odds; never synthesize prices','refreshMode':'hourly' if hourly else 'archive','eligibleThisRun':len(hourly_candidates) if hourly else len(candidates),'attemptedByDate':attempted_days,'hourlyEligibilityPolicy':'elapsed_55m_success_60m_failure' if hourly else None,'sourceBackoffActive':backoff>time.time()}
  summary['roundGapRecovery']={'eligibleIds':len(round_gap_ids),'plannedMatches':sum(x[0] in round_gap_ids and x[1]==today.isoformat() for x in candidates),'attemptedMatches':round_gap_attempts,'reservedSlotCap':limit//10 if hourly else 0,'basis':'Existing request plan; attempts are not verified recovered rounds.'}
  summary['specificSurfaceRecovery']={'eligibleIds':len(surface_gap_ids),'plannedMatches':sum(x[0] in surface_gap_ids and x[1]==today.isoformat() for x in candidates),'attemptedMatches':surface_gap_attempts,'reservedSlotCap':limit//10 if hourly else 0,'basis':'Existing requests only; actual recovered court is measured in final column audit.'}
  summary['lastNonemptyHourlyAttempt']=latest_nonempty_hourly_attempt(previous_index,summary)
  summary['lastHourlyAttemptByFixtureDate']=latest_hourly_attempts_by_date(previous_index,summary,today)
  summary['recentWinnerFixtureOutcomes']=recent_winner_fixture_outcomes(previous_index,summary,today)
  save(OUT/'index.json',summary)
 flush()
 for offset in range(0,len(candidates),36):
  if time.monotonic()-start>=seconds or backoff>time.time():break
  with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
   for item,result,error in pool.map(fetch,candidates[offset:offset+36]):
    if error and error.get('deferred'):continue
    mid,day,row,a,b,category=item;attempted+=1;old=prior.get(mid,{});counts=totals[category];day_counts=days[day];audit=attempted_days.setdefault(day,{'attempted':0,'failed':0,'withPrices':0});audit['attempted']+=1
    if hourly and mid in round_gap_ids and day==today.isoformat():round_gap_attempts+=1
    if hourly and mid in surface_gap_ids and day==today.isoformat():surface_gap_attempts+=1
    winner_outcome=winner_source_outcome(result,error)
    tally_source_outcome(audit,category,row[5],winner_outcome)
    if hourly:record_winner_gap_fixture(audit,mid,category,row[5],winner_outcome,(error or result).get('checkedAt'),error)
    source_outcomes=market_source_outcomes(result,error)
    tally_market_outcomes(audit,category,row[5],source_outcomes)
    if result:
     for family,n in result.get('conflictingSelectionsRejected',{}).items():
      if type(n) is int and n>0:
       for counters in (audit.setdefault('conflictingSelectionsRejected',{}),audit.setdefault('conflictsByCategory',{}).setdefault(category,{})):
        counters[family]=counters.get(family,0)+n
    if error:
     audit['failed']+=1
     prior[mid]={**old,'day':day,'category':category,'lastAttemptAt':error['checkedAt'],'lastError':error['error']};errors.append(error)
     # Keep the current failed observation separate from any verified historical price.
     prior[mid].pop('identityEvidence',None)
     if error.get('identityEvidence'):
      prior[mid]['identityEvidence']=error['identityEvidence']
      reasons=audit.setdefault('identityRejectReasons',{})
      reason=error['identityEvidence']['reason'];reasons[reason]=reasons.get(reason,0)+1
     olddata=bundle(day)['matches'].get(mid)
     if not prior_market_matches_fixture(olddata,mid,day,row[10],[a,b]):
      # The previous evidence may belong to a moved or reordered fixture.
      # Do not expose it as this fixture's quote; append-only history stays intact.
      if old.get('checkedAt'):
       counts['checked']-=1;day_counts['checked']-=1
       if old.get('quotes'):
        counts['withPrices']-=1;day_counts['available']-=1
       for k,n in old.get('markets',{}).items():
        if k in counts:counts[k]-=int(bool(n))
      if old.get('checkedAt') or (olddata or {}).get('checkedAt'):
       audit['priorFixtureProofRejected']=audit.get('priorFixtureProofRejected',0)+1
      prior[mid]={k:v for k,v in prior[mid].items() if k in ('day','category','lastAttemptAt','lastError','identityEvidence')}
      olddata={'id':mid,'day':day,'discipline':row[10],'category':category,'source':error['source'],'checkedAt':None,'markets':{k:[] for k in CORE+['oddEven']}}
     failed={**olddata,'lastAttemptAt':error['checkedAt'],'lastError':error['error']}
     failed.pop('identityEvidence',None)
     if error.get('identityEvidence'):failed['identityEvidence']=error['identityEvidence']
     bundle(day)['matches'][mid]=failed;dirty.add(day);continue
    olddata=bundle(day)['matches'].get(mid)
    # Only retain old markets with verified unchanged A/B orientation.
    retain_previous_markets(result,olddata)
    bookrows=sum(len(g['bookmakers']) for gs in result['markets'].values() for g in gs);metadata={'day':day,'category':category,'status':row[5],'checkedAt':result['checkedAt'],'lastAttemptAt':result['lastAttemptAt'],'quotes':bookrows,'markets':{k:len(v) for k,v in result['markets'].items()},'marketStatus':result.get('marketStatus',{})}
    metadata['lastSourceMarketOutcomes']={'checkedAt':result['checkedAt'],'outcomes':source_outcomes}
    metadata['winnerComplete']=complete_winner(result['markets'])
    metadata['winnerCheckedAt']=result['checkedAt'] if metadata['winnerComplete'] and 'moneyline' not in result.get('retainedMarkets',{}) else ((result.get('retainedMarkets',{}).get('moneyline') or {}).get('checkedAt') if metadata['winnerComplete'] else None)
    if not old.get('checkedAt'):counts['checked']+=1;day_counts['checked']+=1
    if any(groups and k not in result.get('retainedMarkets',{}) for k,groups in result['markets'].items()):audit['withPrices']+=1
    delta=int(bool(bookrows))-int(bool(old.get('quotes')))
    counts['withPrices']+=delta;day_counts['available']+=delta
    for k,n in metadata['markets'].items():counts[k]+=int(bool(n))-int(bool(old.get('markets',{}).get(k)))
    prior[mid]=metadata;bundle(day)['matches'][mid]=result;dirty.add(day)
  flush();print(json.dumps({'attempted':attempted,'known':len(prior),'withPrices':sum(bool(v.get('quotes')) for v in prior.values()),'errors':len(errors),'seconds':round(time.monotonic()-start)}),flush=True)
 flush();return read(OUT/'index.json')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=600);p.add_argument('--seconds',type=int,default=105);p.add_argument('--since');p.add_argument('--force',action='store_true');p.add_argument('--all',action='store_true');p.add_argument('--hourly',action='store_true');args=p.parse_args();refresh(args.limit if not args.all else 300000,args.seconds,args.since,args.force,args.hourly)
