"""Optional documented SportsAPI badminton fallback, approved free access only.
Bounded fixture pages; no odds inference, no bypassing source limits.
"""
import datetime as dt,hashlib,json,os,pathlib,re,time,urllib.request,urllib.parse,urllib.error
import runpy
from email.utils import parsedate_to_datetime
LIFECYCLE=runpy.run_path(str(pathlib.Path(__file__).with_name('api-lifecycle.py')))
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
BASE='https://api.sportsapi.app/v2/fixtures'
PROVIDER='SportsAPI'
QUOTA_FILE=pathlib.Path(__file__).resolve().parents[1]/'data'/'badminton-sportsapi-quota.json'
DAILY_CAP=90
HOURLY_CAP=4
class QuotaDeferred(Exception):pass

def quota_state(path,now):
 day=now.astimezone(dt.timezone.utc).date().isoformat()
 state=json.loads(path.read_text()) if path.exists() else {'date':day,'attempts':0}
 if not isinstance(state,dict) or type(state.get('attempts')) is not int or state['attempts']<0 or not isinstance(state.get('date'),str) or state['date']>day:raise ValueError('Invalid quota ledger')
 dt.date.fromisoformat(state['date'])
 if 'cooldownUntil' in state:
  until=dt.datetime.fromisoformat(state['cooldownUntil'])
  if until.tzinfo is None:raise ValueError('Invalid cooldown timezone')
 else:until=None
 return day,state,until
def save_quota(path,state):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(state)+'\n');tmp.replace(path)
def reserve_request(path,now,paced=False):
 # Charge each attempt before sending. Preserve provider backoff across runs,
 # including a Retry-After crossing the local ledger's UTC-day reset.
 day,state,until=quota_state(path,now)
 if until is not None and until>now:raise QuotaDeferred(('Provider payment required cooldown until ' if state.get('cooldownReason')=='payment_required' else 'Provider rate limit cooldown until ')+until.isoformat())
 # Production (paced) collection needs renewed free entitlement after 402.
 # Keep the ledger blocked until an operator reviews and clears the denial.
 if paced and state.get('cooldownReason')=='payment_required':
  raise QuotaDeferred('Provider payment required cooldown pending free access review')
 count=state['attempts'] if state['date']==day else 0
 if count>=DAILY_CAP:raise QuotaDeferred('Local daily request limit reached')
 # Persist the UTC-hour usage as well as the daily total. Frequent manual
 # or shared refreshes cannot exhaust tomorrow's remaining hourly allocation.
 hour=now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H')
 hourly=state.get('hourAttempts',0) if state.get('hour')==hour else 0
 if type(hourly) is not int or hourly<0:raise ValueError('Invalid hourly quota ledger')
 if paced:
  ceiling=DAILY_CAP*(now.astimezone(dt.timezone.utc).hour+1)//24
  if count>=ceiling:raise QuotaDeferred('Local paced daily quota reserved for later hours')
  if hourly>=HOURLY_CAP:raise QuotaDeferred('Local hourly request limit reached')
 save_quota(path,{'date':day,'attempts':count+1,'hour':hour,'hourAttempts':hourly+1})
 return count+1
def record_rate_limit(path,now,retry_after=None):
 day,state,previous=quota_state(path,now)
 # Unknown provider reset: conservatively wait two hours. Honor a longer
 # Retry-After (seconds or HTTP-date), without treating it as extra quota.
 until=now+dt.timedelta(hours=2)
 if isinstance(retry_after,str):
  try:
   hinted=now+dt.timedelta(seconds=int(retry_after)) if retry_after.isdecimal() else parsedate_to_datetime(retry_after)
   if hinted.tzinfo is not None:until=max(until,hinted)
  except (ValueError,TypeError,OverflowError):pass
 if previous is not None:until=max(until,previous)
 record={'date':day,'attempts':state['attempts'] if state['date']==day else 0,'cooldownUntil':until.astimezone(dt.timezone.utc).isoformat()}
 if state['date']==day and 'hour' in state:record.update(hour=state['hour'],hourAttempts=state.get('hourAttempts',0))
 save_quota(path,record)
 return until
def record_payment_required(path,now):
 # An explicit payment-required response is not an invitation to upgrade.
 # Retain the minimum pause across UTC
 # midnight. Preserve the existing local attempt ledger and longer backoff.
 day,state,previous=quota_state(path,now)
 until=now+dt.timedelta(hours=24)
 if previous is not None:until=max(until,previous)
 record={'date':day,'attempts':state['attempts'] if state['date']==day else 0,
         'cooldownUntil':until.astimezone(dt.timezone.utc).isoformat(),'cooldownReason':'payment_required'}
 if state['date']==day and 'hour' in state:record.update(hour=state['hour'],hourAttempts=state.get('hourAttempts',0))
 save_quota(path,record)
 return until
def integer(v):return type(v) is int and v>=0
def metadata_text(v):
 if not isinstance(v,str):return ''
 v=v.strip()
 return '' if v.casefold() in ('','unknown','n/a','-','tbd','tba','null','none','ไม่ระบุ','ไม่มีข้อมูล') else v
def complete_game_counts(sides):
 # Only a complete, contiguous regular best-of-three series. A third
 # period after the match is won or an incomplete pair is not evidence.
 maps=[v.get('periods') for v in sides]
 if not all(isinstance(v,dict) for v in maps):return None
 if any(k.startswith('period') and k not in ('period1','period2','period3') and v is not None for m in maps for k,v in m.items() if isinstance(k,str)):return None
 wins=[0,0];gap=False
 for i in range(1,4):
  a,b=[m.get('period'+str(i)) for m in maps]
  if a is None and b is None:gap=True;continue
  if gap or max(wins)==2 or not all(integer(v) and v<=30 for v in (a,b)):return None
  hi,lo=max(a,b),min(a,b)
  if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):return None
  wins[int(b>a)]+=1
 return wins if max(wins)==2 else None
def participant_category(raw,a,b,name):
 # Explicit member IDs are provider-local. Require distinct athletes within
 # each pair and across opponents; never infer two athletes from a label.
 kinds=[a.get('kind'),b.get('kind')]
 claims=set()
 if re.search(r'\bdoubles\b|\b[MWX]D\b',name,re.I):claims.add('doubles')
 if re.search(r'\bsingles\b|\b[MW]S\b',name,re.I):claims.add('singles')
 for kind in kinds:
  if kind=='pair':claims.add('doubles')
  elif kind=='individual':claims.add('singles')
 members=[raw.get('homeMembers'),raw.get('awayMembers')]
 known=[]
 for value in members:
  if value is None or value==[]:known.append(None);continue
  if not isinstance(value,list) or len(value) not in (1,2) or not all(isinstance(p,dict) and integer(p.get('id')) and p['id']>0 for p in value):
   # Partial or malformed optional arrays are not category evidence.
   known.append(None);continue
  ids=[p['id'] for p in value]
  if len(set(ids))!=len(ids):raise ValueError('Repeated pair member')
  known.append(ids)
 if all(v is not None for v in known):
  if set(known[0]) & set(known[1]):raise ValueError('Shared opposing member')
  # A complete two-by-two member roster supports doubles. A one-member
  # list can be a partial roster, so do not infer singles from it.
  if all(len(v)==2 for v in known):claims.add('doubles')
 if len(claims)>1:raise ValueError('Conflicting participant category')
 return next(iter(claims),'')
def normalize(x,day,checked):
 if x.get('sport')!='badminton' or not integer(x.get('id')) or x['id']==0:raise ValueError('Wrong sport or event ID')
 a,b=x['home'],x['away'];league=x['league']
 if not all(isinstance(k,dict) and integer(k.get('id')) and k['id']>0 and isinstance(k.get('name'),str) and k['name'].strip() for k in (a,b,league)) or a['id']==b['id']:raise ValueError('Unknown participants or competition')
 if any(not metadata_text(k['name']) or k['name'].strip().casefold()=='bye' for k in (a,b,league)):raise ValueError('Placeholder')
 start=dt.datetime.fromisoformat(x['startTime'].replace('Z','+00:00'))
 if start.tzinfo is None:raise ValueError('Missing timezone')
 start=start.astimezone(TZ)
 if start.date().isoformat()!=day:raise ValueError('Wrong Bangkok date')
 name=league['name'];gender='mixed' if re.search(r'\bmixed\b|\bXD\b',name,re.I) else 'women' if re.search(r'\bwomen\b|\bfemale\b|\bW[SD]\b',name,re.I) else 'men' if re.search(r'\bmen\b|\bmale\b|\bM[SD]\b',name,re.I) else ''
 disc=participant_category(x,a,b,name)

 status=x['status'];raw=status.get('type');finish=status.get('finish');state={'notstarted':'scheduled','inprogress':'live','finished':'completed','postponed':'postponed','canceled':'cancelled'}.get(raw,'unconfirmed')
 if x.get('stale') is True or x.get('awarded') is True:state='unconfirmed'
 scores=[None,None];periods=[[],[]];winner=None;score_recovered=False;winner_gap=False;period_conflict=False;score_gap=None
 if state in ('live','completed'):
  sides=[x.get('homeScore') or {},x.get('awayScore') or {}]
  values=[v.get('current') for v in sides]
  if all(integer(v) and v<=2 for v in values):scores=values
  for i in range(1,4):
   key='period'+str(i);v=[(z.get('periods') or {}).get(key) for z in sides]
   if not all(integer(p) and p<=30 for p in v):break
   for side,p in zip(periods,v):side.append(str(p))
  if state=='completed':
   win={'home':1,'away':2}.get(x.get('winner'))
   counts=complete_game_counts(sides) if finish=='regular' else None
   # A complete regular series is independent evidence. Do not certify a
   # winner from explicit totals when the numbered games contradict them.
   if counts is not None:
    period_conflict=any(v is not None and (not integer(v) or v!=counts[i]) for i,v in enumerate(values)) or bool(win and counts[win-1]!=2)
   if period_conflict:
    state='unconfirmed';periods=[[],[]]
   else:
    if counts is not None and win and any(v is None for v in values):
     scores=counts;score_recovered=True
    if finish=='regular' and win and scores[win-1]==2 and scores[2-win] in (0,1):winner=win
    else:
     state='unconfirmed'
     # Only a genuinely absent winner with explicit regular final totals
     # warrants a detail query. A conflicting reported winner is not a gap.
     if finish=='regular' and x.get('winner') is None and sorted(str(v) for v in scores) in (['0','2'],['1','2']):
      winner_gap=counts is None or counts==scores
     # The source explicitly names a winner but omits one or both final
     # totals. Keep partial claims for an exact detail check, not a result.
     if finish=='regular' and win and counts is None and any(v is None for v in values) and all(v is None or (integer(v) and (v==2 if i==win-1 else v in (0,1))) for i,v in enumerate(values)):
      score_gap={'winner':win,'score':[str(v) if v is not None else None for v in values]}
     # A complete regular series can identify a detail target even if
     # both aggregate totals and the explicit winner are absent. Keep
     # the observed partial totals and game-derived claim separate from
     # the public result until the exact detail independently agrees.
     if finish=='regular' and x.get('winner') is None and counts is not None and any(v is None for v in values):
      score_gap={'winner':1 if counts[0]==2 else 2,'score':[str(v) if v is not None else None for v in values],'basis':'complete_regular_game_counts'}
 venue=x.get('venue') or {};country=venue.get('country') or {};basis='venue'
 if not isinstance(country,dict) or not metadata_text(country.get('name')):country=league.get('country') or {};basis='league'
 country=metadata_text(country.get('name')) if isinstance(country,dict) else ''
 rnd=x.get('round') or {};rnd=metadata_text(rnd.get('name')) if isinstance(rnd,dict) else ''
 row=dict(id='sportsapi-badminton-'+str(x['id']),provider=PROVIDER,source='https://api.sportsapi.app/v2/fixtures/'+str(x['id']),checkedAt=checked,date=day,time=start.strftime('%H:%M'),start=start.isoformat(),a=a['name'],b=b['name'],aId=str(a['id']),bId=str(b['id']),competition=name,country=country,countryBasis=basis,gender=gender,discipline=disc,round=rnd,status=state,statusDetail='awarded' if x.get('awarded') is True else str(finish or raw or ''),sourceLeagueId=str(league['id']),sourceResultOnly=x.get('finalResultOnly') is True,score=[str(v) if v is not None else None for v in scores],winner=winner,periodScores=periods,prices=[None,None],priceQuotes=[],sourceContexts=[])
 if period_conflict:row['periodScoreConflict']=True
 if winner_gap:row['sourceWinnerMissing']=True
 if score_gap is not None:row['sourceFinalScoreMissing']=score_gap
 if score_recovered:
  row['fieldEvidence']={'score':{'provider':PROVIDER,'source':row['source'],'checkedAt':checked,'sourceMatchId':row['id'],'basis':'complete_regular_game_counts'}}
 return row
def valid_games(row):
 p=row.get('periodScores')
 if row.get('status')!='completed' or type(row.get('winner')) is not int or row.get('winner') not in (1,2) or row.get('sourceConflicts') or row.get('periodScoreConflict') or re.search(r'retir|walkover|walk.over|withdraw|abandon|cancel|default|awarded',str(row.get('statusDetail') or ''),re.I) or not isinstance(p,list) or len(p)!=2 or not all(isinstance(s,list) for s in p) or len(p[0])!=len(p[1]) or len(p[0]) not in (2,3):return False
 wins=[0,0]
 for a,b in zip(*p):
  if not all(re.fullmatch(r'[0-9]+',str(v)) for v in (a,b)) or max(wins)==2:return False
  a,b=int(a),int(b);hi,lo=max(a,b),min(a,b)
  if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):return False
  wins[int(b>a)]+=1
 return list(map(str,wins))==row.get('score') and wins[row['winner']-1]==2

def game_gap(row):
 # Do not spend an exact-detail slot trying to clear a disputed or
 # non-regular result automatically. Other independently missing fields
 # remain eligible for recovery.
 return row.get('status')=='completed' and type(row.get('winner')) is int and row.get('winner') in (1,2) and not row.get('sourceConflicts') and not row.get('periodScoreConflict') and not re.search(r'retir|walkover|walk.over|withdraw|abandon|cancel|default|awarded',str(row.get('statusDetail') or ''),re.I) and not valid_games(row)
def winner_gap(row):
 score=row.get('score')
 return row.get('sourceWinnerMissing') is True and row.get('status')=='unconfirmed' and row.get('statusDetail')=='regular' and row.get('winner') is None and isinstance(score,list) and len(score)==2 and all(isinstance(v,str) for v in score) and sorted(score) in (['0','2'],['1','2']) and not row.get('sourceConflicts') and not row.get('periodScoreConflict')
def final_score_gap(row):
 proof=row.get('sourceFinalScoreMissing')
 if not isinstance(proof,dict) or row.get('status')!='unconfirmed' or row.get('statusDetail')!='regular' or row.get('winner') is not None or row.get('sourceConflicts') or row.get('periodScoreConflict'):return False
 win=proof.get('winner');score=proof.get('score')
 if not (type(win) is int and win in (1,2) and isinstance(score,list) and len(score)==2 and any(v is None for v in score) and all(v is None or (v=='2' if i==win-1 else v in ('0','1')) for i,v in enumerate(score))):return False
 if 'basis' not in proof:return True
 if proof['basis']!='complete_regular_game_counts':return False
 # Validate the full stored series again before a derived claim can
 # allocate a detail request. The explicit-winner path stays unchanged.
 games=row.get('periodScores')
 if not isinstance(games,list) or len(games)!=2 or not all(isinstance(v,list) for v in games) or len(games[0])!=len(games[1]) or len(games[0]) not in (2,3):return False
 if not all(isinstance(v,str) and re.fullmatch(r'[0-9]{1,2}',v) for side in games for v in side):return False
 counts=complete_game_counts([{'periods':{'period'+str(i+1):int(v) for i,v in enumerate(side)}} for side in games])
 return counts is not None and counts[win-1]==2 and all(v is None or v==str(counts[i]) for i,v in enumerate(score))
def result_gap_type(row):
 if winner_gap(row):return 'missing_winner'
 if final_score_gap(row):return 'missing_winner_and_totals' if row['sourceFinalScoreMissing'].get('basis')=='complete_regular_game_counts' else 'missing_final_totals'
 if game_gap(row):return 'missing_or_incomplete_games'
 return None
def detail_gaps(row):
 return sum(not metadata_text(row.get(k)) for k in ('country','round','gender','discipline'))+int(result_gap_type(row) is not None)

def recover_detail(row,raw,checked):
 # Same SportsAPI ID, ordered participants, competition ID and kickoff.
 # No name matching, no rank or bookmaker inference.
 detail=normalize(raw,row['date'],checked)
 if any(detail.get(k)!=row.get(k) for k in ('id','aId','bId','sourceLeagueId','start')):raise ValueError('Detail identity mismatch')
 if any(metadata_text(row.get(k)) and metadata_text(detail.get(k)) and row[k]!=detail[k] for k in ('gender','discipline')):raise ValueError('Detail category mismatch')
 if raw.get('stale') is True or raw.get('awarded') is True:return 0
 proof={k:detail[k] for k in ('provider','source','checkedAt')}
 proof['sourceMatchId']=detail['id'];filled=0
 for k in ('country','round','gender','discipline'):
  if not metadata_text(row.get(k)) and metadata_text(detail.get(k)):
   row[k]=detail[k];row.setdefault('fieldEvidence',{})[k]=dict(proof);filled+=1
   if k=='country':row['countryBasis']=detail['countryBasis']
 if final_score_gap(row) and valid_games(detail):
  claim=row['sourceFinalScoreMissing'];old=row.get('periodScores');new=detail['periodScores']
  if claim['winner']==detail['winner'] and all(v is None or v==detail['score'][i] for i,v in enumerate(claim['score'])) and isinstance(old,list) and len(old)==2 and all(isinstance(x,list) and [str(v) for v in x]==[str(v) for v in y[:len(x)]] for x,y in zip(old,new)):
   row.update(status='completed',winner=detail['winner'],score=detail['score'],periodScores=new,statusDetail=detail['statusDetail'])
   row.pop('sourceFinalScoreMissing',None)
   for field in ('score','winner','status','periodScores'):
    row.setdefault('fieldEvidence',{})[field]=dict(proof,basis='exact_regular_result_detail')
   filled+=1
 if winner_gap(row) and row.get('score')==detail.get('score') and valid_games(detail):
  old=row.get('periodScores') or [[],[]];new=detail['periodScores']
  if isinstance(old,list) and len(old)==2 and all(isinstance(x,list) and [str(v) for v in x]==[str(v) for v in y[:len(x)]] for x,y in zip(old,new)):
   row.update(status='completed',winner=detail['winner'],periodScores=new,statusDetail=detail['statusDetail'])
   row.pop('sourceWinnerMissing',None)
   for field in ('winner','status','periodScores'):
    row.setdefault('fieldEvidence',{})[field]=dict(proof,basis='exact_regular_result_detail')
   filled+=1
 if game_gap(row) and row.get('winner')==detail.get('winner') and row.get('score')==detail.get('score') and valid_games(detail):
  old=row.get('periodScores') or [[],[]];new=detail['periodScores']
  if len(old)==2 and all(isinstance(x,list) and [str(v) for v in x]==[str(v) for v in y[:len(x)]] for x,y in zip(old,new)):
   row['periodScores']=new;row.setdefault('fieldEvidence',{})['periodScores']=dict(proof);filled+=1
 return filled

def historical_game_priority(days,retained,hour,today):
 # One existing rotating board slot every third hour; no extra requests.
 # Only native exact SportsAPI fixture evidence can create historical demand.
 # Include independent metadata and missing final-result evidence, not just games.
 if hour%3 or not days:return None
 candidates=[]
 for day in sorted(set(days)):
  if day>=today:continue
  rows=retained.get(day,[])
  if not isinstance(rows,list):continue
  if any(isinstance(r,dict) and r.get('date')==day and r.get('provider')==PROVIDER and isinstance(r.get('id'),str) and re.fullmatch(r'sportsapi-badminton-[1-9][0-9]*',r['id']) and r.get('source')==BASE+'/'+r['id'].rsplit('-',1)[1] and detail_gaps(r) for r in rows):
   candidates.append(day)
 return candidates[(hour//3)%len(candidates)] if candidates else None

def detail_targets(rows,days,hour,priority_date=None):
 # Rotate the stable sorted candidates by hour. Prioritize today's gaps
 # without permanently querying the same first two fixtures.
 if not days:return []
 primary=[r for r in rows if r['date']==days[0] and detail_gaps(r)]
 other=[r for r in rows if r['date']!=days[0] and detail_gaps(r)]
 def rotate(rs):
  ordered=sorted(rs,key=lambda r:(-detail_gaps(r),r['date'],r['id']))
  n=len(ordered)
  if not n:return []
  offset=hour%n
  return ordered[offset:]+ordered[:offset]
 # On alternating hours, prioritize completed results missing validated games.
 # Retain rotation through all other metadata gaps on the remaining hours.
 if hour%2==0:
  final=[r for r in primary if game_gap(r) or winner_gap(r) or final_score_gap(r)]
  p=rotate(final)+[r for r in rotate(primary) if r not in final]
 else:p=rotate(primary)
 o=rotate(other)
 ordered=p[:1]+o[:1]+p[1:]+o[1:]
 # On the dedicated historical turn, use the available detail slot for
 # a newly observed result gap or independent metadata gap, not a retained row.
 if priority_date and priority_date in days and priority_date!=days[0]:
  preferred=rotate([r for r in other if r['date']==priority_date and result_gap_type(r)])
  if not preferred:preferred=rotate([r for r in other if r['date']==priority_date and detail_gaps(r)])
  if preferred:ordered=preferred[:1]+[r for r in ordered if r is not preferred[0]]
 return ordered[:2]

def board_meta(meta,day):
 # The API returns local-day metadata only when tz is actually applied.
 # Never count an empty UTC-day response as an empty Bangkok-day board.
 if not isinstance(meta,dict) or meta.get('date')!=day or meta.get('sport')!='badminton' or meta.get('tz')!='Asia/Bangkok':
  raise ValueError('Response sport/date/timezone mismatch')
 cursor=meta.get('nextCursor')
 if cursor is not None and (not isinstance(cursor,str) or not cursor):
  raise ValueError('Invalid cursor')
 if meta.get('complete') is not True:
  return cursor,False
 if cursor:
  if meta.get('hasNextPage') is False:raise ValueError('Conflicting pagination')
  return cursor,False
 if meta.get('hasNextPage') is True:raise ValueError('Missing next page cursor')
 return None,'nextCursor' in meta or meta.get('hasNextPage') is False

def detail_signature(row):
 # A changed identity, kickoff, status, score or set evidence invalidates
 # the old no-improvement cooldown. Never bind cached data across fixtures.
 values=[row.get(k) for k in ('id','aId','bId','sourceLeagueId','start','status','statusDetail','winner','score','periodScores','sourceWinnerMissing','sourceFinalScoreMissing','periodScoreConflict','sourceConflicts','country','round','gender','discipline')]
 return hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def detail_eligible(row,history,now):
 if not detail_gaps(row):return False
 old=history.get(row['id'],{})
 if not isinstance(old,dict) or old.get('signature')!=detail_signature(row):return True
 try:stamp=dt.datetime.fromisoformat(old['checkedAt'])
 except (KeyError,TypeError,ValueError):return True
 if stamp.tzinfo is None or stamp>now:return True
 # Unchanged no-gain attempts wait six hours; positive results wait three.
 return now-stamp>=dt.timedelta(hours=3 if old.get('filled',0)>0 else 6)
def fixture_content(row):
 # Observation times can differ across pages without changing the fixture.
 # Keep all other evidence, including its basis and source identity.
 out={k:v for k,v in row.items() if k!='checkedAt'}
 if isinstance(out.get('fieldEvidence'),dict):
  out['fieldEvidence']={k:({a:b for a,b in v.items() if a!='checkedAt'} if isinstance(v,dict) else v) for k,v in out['fieldEvidence'].items()}
 return out
def detail_history(path,now):
 try:
  data=json.loads(path.read_text())
  if not isinstance(data,dict):return {}
  out={}
  for k,v in data.items():
   if not isinstance(k,str) or not k.startswith('sportsapi-badminton-') or not isinstance(v,dict):continue
   try:stamp=dt.datetime.fromisoformat(v['checkedAt'])
   except (ValueError,TypeError,KeyError):continue
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<dt.timedelta(days=8):continue
   if not isinstance(v.get('signature'),str) or not re.fullmatch(r'[a-f0-9]{64}',v['signature']) or type(v.get('filled')) is not int or not 0<=v['filled']<=5:continue
   out[k]=v
  return out
 except (OSError,ValueError,TypeError,KeyError,AttributeError):return {}
def save_detail_history(path,history):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp')
 tmp.write_text(json.dumps(dict(sorted(history.items(),key=lambda x:x[1]['checkedAt'],reverse=True)[:5000]),separators=(',',':'))+'\n')
 tmp.replace(path)
def collect(days,fetch=None,enabled=None,deadline=None,quota_path=QUOTA_FILE,detail_cache_path=None,priority_date=None):
 key=os.environ.get('SPORTSAPI_BADMINTON_KEY','')
 approved=os.environ.get('SPORTSAPI_BADMINTON_PUBLICATION_APPROVED')=='true'
 if enabled is None:enabled=bool(key.strip()) and approved
 if not enabled:return [],[{'provider':PROVIDER,'status':'not_configured','date':None,'matches':0,'configuration':{'credentialPresent':bool(key.strip()),'publicationApproved':approved}}]
 remaining=None
 def network(url):
  nonlocal remaining
  if remaining is not None and remaining<=0:raise QuotaDeferred('Provider remaining quota exhausted')
  if not LIFECYCLE['request_allowed']('sportsapi_badminton',os.environ,dt.datetime.now(dt.timezone.utc)):
   raise QuotaDeferred('Lifecycle policy deferred request')
  reserve_request(quota_path,dt.datetime.now(dt.timezone.utc),paced=True)
  req=urllib.request.Request(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=8) as res:
    value=res.headers.get('RateLimit-Remaining')
    if isinstance(value,str) and value.isdecimal():remaining=int(value)
    body=res.read(5000001)
  except urllib.error.HTTPError as e:
   if e.code==402:
    try:record_payment_required(quota_path,dt.datetime.now(dt.timezone.utc))
    except (OSError,ValueError,TypeError):raise QuotaDeferred('Provider payment required; unable to persist cooldown') from None
   if e.code==429:
    try:record_rate_limit(quota_path,dt.datetime.now(dt.timezone.utc),e.headers.get('Retry-After') if e.headers else None)
    except (OSError,ValueError,TypeError):raise QuotaDeferred('Provider rate limit; unable to persist cooldown') from None
   raise
  if len(body)>5000000:raise ValueError('Response too large')
  return json.loads(body)
 # The caller already rotates its remaining date scopes. Preserve that
 # priority, especially today's and tomorrow's boards, here.
 history_path=detail_cache_path if detail_cache_path is not None else (quota_path.with_name('badminton-sportsapi-detail-attempts.json') if fetch is None else None)
 now=dt.datetime.now(dt.timezone.utc)
 history=detail_history(history_path,now) if history_path is not None else {}
 eligible=lambda r:detail_eligible(r,history,now)
 fetch=fetch or network;rows=[];reports=[];budget=HOURLY_CAP;blocked=False
 day_order=list(dict.fromkeys(days))
 for day in day_order:
  if budget<=0:
   reports.append(dict(provider=PROVIDER,date=day,status='deferred',matches=0,error='Source blocked or request budget exhausted',source=BASE));continue
  board_checked=None
  cursor=None;seen=set();accepted={};conflicts=set();invalid_ids=set();occurrences={};rejected=0;received=0;duplicates=0;complete=False;reason=''
  # Reserve one request for exact detail when today's board has gaps.
  while budget>0:
   # Keep a detail call for an actual gap, including on a multi-page today board.
   if budget==1 and any(eligible(r) for r in rows+list(accepted.values())):
    reason='Page budget reserved for missing-field detail';break
   if deadline is not None and time.monotonic()+8>deadline:reason='Time budget reached';break
   query={'date':day,'sport':'badminton','tz':'Asia/Bangkok'}
   if cursor:query['cursor']=cursor
   url=BASE+'?'+urllib.parse.urlencode(query);budget-=1
   try:
    payload=fetch(url);meta=payload['meta'];data=payload['data']
    next_cursor,page_complete=board_meta(meta,day)
    if not isinstance(data,list):raise ValueError('Invalid fixture list')
    if 'count' in meta and (type(meta['count']) is not int or meta['count']!=len(data)):raise ValueError('Page count mismatch')
    received+=len(data)
    checked=dt.datetime.now(TZ).isoformat()
    board_checked=board_checked or checked
    for x in data:
     # Count an explicit same-sport positive ID before normalization.
     # A malformed or stale copy must not leave a valid copy of that ID
     # eligible for publication or a follow-up detail request.
     ident='sportsapi-badminton-'+str(x['id']) if isinstance(x,dict) and x.get('sport')=='badminton' and integer(x.get('id')) and x['id']>0 else None
     if ident is not None:
      occurrences[ident]=occurrences.get(ident,0)+1
      if ident in conflicts:rejected+=1;continue
     try:
      row=normalize(x,day,checked)
      if x.get('stale') is True:raise ValueError('Stale upstream fixture; retain previous evidence')
      if ident in accepted:
       if fixture_content(accepted[ident])!=fixture_content(row):raise ValueError('Conflicting duplicate fixture')
       duplicates+=1
      accepted[ident]=row
     except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
      if ident is not None and ident in accepted:
       accepted.pop(ident)
       duplicates-=occurrences[ident]-2
       rejected+=occurrences[ident]
       conflicts.add(ident)
      else:
       rejected+=1
       if ident is not None:
        # Remember even a single malformed observation so a later copy
        # cannot resurrect it. Only repeated IDs count as conflicts.
        invalid_ids.add(ident)
     if ident is not None and ident in invalid_ids and occurrences[ident]>1:
      if ident in accepted:
       accepted.pop(ident);rejected+=1
      conflicts.add(ident)
    cursor=next_cursor
    if meta.get('complete') is not True:reason='Partial upstream response';break
    if not cursor:
     complete=page_complete
     if not complete:reason='Pagination completion not confirmed'
     break
    if not isinstance(cursor,str) or cursor in seen:reason='Invalid pagination';break
    seen.add(cursor)
   except QuotaDeferred as e:
    reason=str(e);budget=0;blocked=True;break
   except urllib.error.HTTPError as e:
    reason='HTTP '+str(e.code)
    if e.code in (401,402,403,429):budget=0;blocked=True
    break
   except (ValueError,KeyError,TypeError,AttributeError,OSError) as e:reason=type(e).__name__;break
  rows.extend(accepted.values())
  reports.append(dict(provider=PROVIDER,date=day,scope='board',checkedAt=board_checked,publicationApproved=approved,status='ok' if complete and not rejected else 'partial' if accepted else 'failed' if rejected else 'deferred' if not reason or 'limit' in reason or 'quota' in reason or 'budget' in reason or 'cooldown' in reason or reason=='Lifecycle policy deferred request' else 'failed',matches=len(accepted),received=received,rejected=rejected,identicalDuplicates=duplicates,conflictingIds=len(conflicts),error=reason or ('Page budget reached' if not complete else None),source=BASE))
 # Use at most two extra detail calls, only for actual missing fields.
 # The dated board is always attempted first; never retry a rate-limited source.
 candidates=[r for r in rows if detail_gaps(r)]
 available=[r for r in candidates if eligible(r)]
 targets=detail_targets(available,days,int(dt.datetime.now(TZ).timestamp()//3600),priority_date=priority_date)
 summary={'provider':PROVIDER,'scope':'exact_fixture_detail','date':None,'status':'deferred','matches':0,'requested':0,'filledFields':0,'failedDetails':0,'candidateMatches':len(candidates),'eligibleMatches':len(available),'cooldownMatches':len(candidates)-len(available),'source':BASE}
 # Measure result recovery independently of metadata fills and calls.
 # A failed or deferred request cannot count as a recovered final.
 result_audit={kind:{'candidates':0,'eligible':0,'requested':0,'recovered':0} for kind in ('missing_winner','missing_final_totals','missing_winner_and_totals','missing_or_incomplete_games')}
 for row in candidates:
  kind=result_gap_type(row)
  if kind:result_audit[kind]['candidates']+=1
 for row in available:
  kind=result_gap_type(row)
  if kind:result_audit[kind]['eligible']+=1
 summary['resultRecovery']=result_audit
 if priority_date in days:
  summary['historicalGamePriorityDate']=priority_date # compatibility with existing reports
  summary['historicalFieldPriorityDate']=priority_date
 if not blocked:
  for row in targets[:budget]:
   if deadline is not None and time.monotonic()+8>deadline:break
   summary['requested']+=1
   kind=result_gap_type(row)
   if kind:result_audit[kind]['requested']+=1
   try:
    signature=detail_signature(row)
    raw=fetch(row['source'])['data'];count=recover_detail(row,raw,dt.datetime.now(TZ).isoformat())
    history[row['id']]={'signature':signature,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'filled':count}
    summary['matches']+=int(count>0);summary['filledFields']+=count
    if kind and count>0 and valid_games(row) and result_gap_type(row) is None:result_audit[kind]['recovered']+=1
   except QuotaDeferred as e:
    summary['error']=str(e);break
   except urllib.error.HTTPError as e:
    summary['error']='HTTP '+str(e.code);summary['failedDetails']+=1
    if e.code in (401,402,403,429):break
    history[row['id']]={'signature':signature,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'filled':0}
   except (ValueError,TypeError,KeyError,AttributeError,OSError) as e:
    summary['error']=type(e).__name__;summary['failedDetails']+=1
    history[row['id']]={'signature':signature,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'filled':0}
 if summary['requested']:summary['status']='partial' if summary.get('error') else 'ok'
 if candidates:reports.append(summary)
 if history_path is not None and history:
  try:save_detail_history(history_path,history)
  except OSError:summary['cacheStatus']='write_failed'
 return rows,reports
