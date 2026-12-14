"""Opt-in private capability probes for additional API-Sports sports.
Private probes are default-off. Separate explicit free-tier/publication approval
allows strict, timestamped pre-match imports; never publish raw probe output.
"""
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import runpy
import time
import urllib.request
import urllib.parse
import urllib.error
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
SPORTS=('basketball','volleyball')
LEDGER=ROOT/'data/api-sports-extra-probe-quota.json'
REPORT=ROOT/'data/api-sports-extra-probe-report.json'
BASKETBALL_RESERVATION_STATUS=ROOT/'data/api-basketball-reservation-status.json'
CAP=2
PUBLIC_DAY_CAP=48
CURSOR=ROOT/'data/api-sports-extra-import-cursor.json'
D=ROOT/'dist'
def now():return dt.datetime.now(dt.timezone.utc)
def utc_day(t):return t.astimezone(dt.timezone.utc).date().isoformat()
def read(path,default):
 if not path.exists():return default
 return json.loads(path.read_text())
def save(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp')
 tmp.write_text(json.dumps(value,indent=2)+'\n')
 tmp.replace(path)
def plan(ledger,stamp,approved):
 slots=ledger.setdefault('days',{})
 day=slots.setdefault(utc_day(stamp),{})
 selected=[]
 for sport in SPORTS:
  used=sum(v.get(sport,0) for k,v in ledger.get('importSlots',{}).items() if k.startswith(utc_day(stamp)))
  if sport in approved and sport not in day and used+CAP<=PUBLIC_DAY_CAP:
   day[sport]=CAP;selected.append(sport)
 return selected
def public_sports():
 if not os.environ.get('API_SPORTS_FREE_KEY'):return []
 return [sport for sport in SPORTS if os.environ.get('API_'+sport.upper()+'_FREE_AND_PUBLICATION_APPROVED')=='yes']
def reserve_import_slots(ledger,stamp,approved):
 day=utc_day(stamp);hour=stamp.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H')
 slots=ledger.setdefault('importSlots',{})
 if hour in slots:return []
 prior=ledger.get('days',{}).get(day,{})
 selected=[]
 for sport in SPORTS:
  used=prior.get(sport,0)+sum(v.get(sport,0) for k,v in slots.items() if k.startswith(day))
  if sport in approved and used+CAP<=PUBLIC_DAY_CAP:selected.append(sport)
 if selected:slots[hour]={sport:CAP for sport in selected}
 return selected
def active():
 if not os.environ.get('API_SPORTS_FREE_KEY'):return []
 return [sport for sport in SPORTS if os.environ.get('API_'+sport.upper()+'_FREE_PROBE_APPROVED')=='yes']
class Stop(Exception):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def check_quota(headers,report,path):
 # Keep sanitized diagnostics for the actual endpoint; never expose header values
 # or turn an absent/incorrect free plan header into permission to continue.
 limit=headers.get('x-ratelimit-requests-limit')
 remaining=headers.get('x-ratelimit-requests-remaining')
 check={'endpoint':path,'limit':'missing' if limit is None else 'free_100' if limit=='100' else 'not_free_100',
        'remaining':'missing' if remaining is None else 'present'}
 report.setdefault('quotaChecks',[]).append(check)
 if limit!='100' or remaining is None:raise Stop('free_plan_headers_unconfirmed')
 try:n=int(remaining)
 except (ValueError,TypeError):check['remaining']='invalid';raise Stop('invalid_quota_header')
 if not 0<=n<=100:check['remaining']='invalid';raise Stop('invalid_quota_header')
 report['remaining']=n
 check['remaining']='valid'
def basketball_games_response_issue(payload):
 # Fixed vocabulary only: provider error strings, arbitrary keys, request
 # parameters, URLs and raw bodies may contain account or licensed data.
 if not isinstance(payload,dict):return 'envelope_not_object'
 errors=payload.get('errors')
 if errors:
  if isinstance(errors,dict):
   known=('plan','token','key','requests','rateLimit','date','timezone','league','season','parameters','api','server')
   present=[k for k in known if errors.get(k)]
   return 'provider_error_'+present[0] if len(present)==1 and len(errors)==1 else 'provider_error_multiple_or_unknown'
  if isinstance(errors,list):return 'provider_error_list'
  return 'provider_error_other'
 if not isinstance(payload.get('response'),list):return 'response_not_list'
 return None
def fetch(sport,path,params,report,day):
 extra_ok=False
 if sport=='basketball' and report.get('mode')=='approved_supplement':
  if path=='/leagues' and not params:extra_ok=True
  elif path=='/games/statistics/players' and os.environ.get('API_BASKETBALL_PLAYER_STATS_APPROVED')=='yes' and isinstance(params,dict) and set(params)=={'id'}:
   extra_ok=isinstance(params['id'],str) and params['id'].isascii() and params['id'].isdigit() and 1<=len(params['id'])<=12 and params['id'][0]!='0'
  elif path in ('/teams','/standings') and isinstance(params,dict) and set(params)=={'league','season'}:
   T=runpy.run_path(str(ROOT/'scripts/api-basketball-team-directory.py'))
   extra_ok=T['valid_scope'](params['league'],params['season'])
 if sport not in SPORTS or (path not in ('/games','/odds') and not extra_ok):raise Stop('invalid_endpoint')
 if utc_day(now())!=day:raise Stop('reservation_expired')
 if report['requests']>=CAP:raise Stop('reserved_limit')
 if report.get('mode')=='approved_supplement' and now().strftime('%Y-%m-%dT%H')!=report['reservedHour']:raise Stop('reservation_expired')
 if report['requests']:
  time.sleep(max(0,7-(time.monotonic()-report.get('_last',0))))
  if utc_day(now())!=day:raise Stop('reservation_expired')
  if report.get('mode')=='approved_supplement' and now().strftime('%Y-%m-%dT%H')!=report['reservedHour']:raise Stop('reservation_expired')
 if report.get('remaining') is not None and report['remaining']<=10:raise Stop('provider_reserve_reached')
 report['requests']+=1;report['_last']=time.monotonic()
 url='https://v1.'+sport+'.api-sports.io'+path+'?'+urllib.parse.urlencode(params)
 req=urllib.request.Request(url,headers={'x-apisports-key':os.environ['API_SPORTS_FREE_KEY'],'Accept':'application/json'})
 try:
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as r:
   raw=r.read(8000001)
   if len(raw)>8000000:raise Stop('response_limit')
   # Explicit free-plan gate: don't spend a second request if quota is unknown.
   quota_error=None
   try:check_quota(r.headers,report,path)
   except Stop as e:quota_error=e
 except urllib.error.HTTPError as e:raise Stop('http_'+str(e.code))
 except (OSError,TimeoutError):raise Stop('connection_error')
 try:p=json.loads(raw)
 except (TypeError,ValueError):raise Stop('invalid_json')
 if isinstance(p,dict) and isinstance(p.get('errors'),dict) and p['errors'].get('plan'):
  if sport=='basketball' and path=='/games':report['gamesResponseIssue']='provider_error_plan'
  raise Stop('provider_plan_restricted')
 if quota_error is not None:raise quota_error
 if not isinstance(p,dict) or p.get('errors') or not isinstance(p.get('response'),list):
  if sport=='basketball' and path=='/games':
   report['gamesResponseIssue']=basketball_games_response_issue(p)
  raise Stop('provider_error_or_invalid_schema')
 return p['response']
def upcoming_game(rows):
 # Select only an explicitly not-started game; never infer a live status.
 for row in rows:
  if not isinstance(row,dict):continue
  status=row.get('status');gid=row.get('id')
  if isinstance(status,dict) and status.get('short')=='NS' and type(gid) is int and gid>0:return gid
 return None
def odds_shape(rows):
 # Counters only: no identifiers, names, bookmaker labels, prices, or raw payload.
 return {'oddsEntries':len(rows),'entriesWithBookmakers':sum(isinstance(r,dict) and isinstance(r.get('bookmakers'),list) and bool(r['bookmakers']) for r in rows),
 'entriesWithSourceUpdateField':sum(isinstance(r,dict) and bool(r.get('update') or r.get('updatedAt')) for r in rows)}
def collect_one(sport,stamp):
 report={'attemptedAt':stamp.isoformat(),'requests':0,'reserved':CAP,'mode':'private_probe','status':'started'}
 day=utc_day(stamp)
 try:
  games=fetch(sport,'/games',{'date':stamp.astimezone(TZ).date().isoformat(),'timezone':'Asia/Bangkok'},report,day)
  report['gameCount']=len(games)
  gid=upcoming_game(games)
  if gid is None:report['status']='no_upcoming_game';report.pop('_last',None);return report
  odds=fetch(sport,'/odds',{'game':gid},report,day)
  report.update(odds_shape(odds),status='ok')
 except Stop as e:report.update(status='stopped',reason=str(e))
 except Exception as e:report.update(status='failed',errorType=type(e).__name__)
 report.pop('_last',None)
 return report
def choose_target(links,sport,cursor,day,covered_ids=(),gap_weights=None):
 # Basketball's documented league+season query reduces requests. Volleyball
 # remains game-scoped until its league response has been confirmed.
 groups={}
 for sid,(source,row) in links.items():
  key=(source['leagueId'],source['season']) if sport=='basketball' and source['season'] else (sid,)
  groups.setdefault(key,[]).append(sid)
 seen=cursor.get('keys',[]) if cursor.get('date')==day else []
 choices=[k for k in groups if '|'.join(k) not in seen]
 if not choices:return None,None,seen
 covered=set(covered_ids)
 if gap_weights is None:
  key=min(choices,key=lambda k:(-sum(links[sid][1].get('id') not in covered for sid in groups[k]),-len(groups[k]),k))
 else:
  def priority_key(k):
   weighted=sum(gap_weights.get(links[sid][1].get('id'),0) for sid in groups[k])
   # Equal weighted scopes: favor the earliest remaining fixture rather
   # than the alphabetic league ID. Only valid aware kickoff times count.
   if sport=='basketball':
    times=[]
    for sid in groups[k]:
     row=links[sid][1]
     if gap_weights.get(row.get('id'),0)<=0:continue
     try:
      start=dt.datetime.fromisoformat(row.get('start','').replace('Z','+00:00'))
      if start.tzinfo is not None:times.append(start.timestamp())
     except (AttributeError,TypeError,ValueError,OverflowError,OSError):pass
    return (-weighted,min(times,default=float('inf')),-len(groups[k]),k)
   return (-weighted,-len(groups[k]),k)
  key=min(choices,key=priority_key)
 params={'league':key[0],'season':key[1]} if len(key)==2 else {'game':key[0]}
 return key,params,seen

def basketball_retry_target(links,cursor,day,gap_weights,priority,stamp):
 # Only called after the normal first pass, reserved calendar and metadata.
 # Keep all previously attempted keys in the persisted cursor; the temporary
 # selection view reopens only scopes whose actual attempt is at least 4h old.
 eligible=priority['retry_keys'](cursor,stamp)
 seen=cursor.get('keys',[]) if cursor.get('date')==day else []
 if not eligible:return None,None,seen
 candidates={sid:pair for sid,pair in links.items() if gap_weights.get(pair[1].get('id'),0)>0 and (cooldown_key(pair[0]) or sid) in eligible}
 key,params,_=choose_target(candidates,'basketball',{},day,gap_weights=gap_weights)
 return key,params,seen

def volleyball_archive_refresh_scope(pairs,stamp):
 # Only independently verified complete archive pairs enter here. A pair
 # nearing expiry remains valid for display but no longer blocks a retry.
 covered=set();expiring=set()
 for mid,q in pairs.items():
  try:t=dt.datetime.fromisoformat(q['checkedAt'].replace('Z','+00:00'))
  except (KeyError,TypeError,ValueError,AttributeError):continue
  if t.tzinfo is None:continue
  age=(stamp-t).total_seconds()
  if 0<=age<=2700:covered.add(mid)
  elif 2700<age<=3600:expiring.add(mid)
 return covered,expiring

def volleyball_native_refresh_scope(links,stamp,verified_pair):
 # Avoid spending the limited odds request on an already fresh selected
 # native pair. Require the same strict source identity as price selection,
 # never count a legacy unbound quote or a mismatched displayed pair.
 pairs={}
 for source,row in links.values():
  q=row.get('priceInfo')
  if not isinstance(q,dict):continue
  try:
   if not verified_pair(row,q,stamp):continue
   if row.get('prices')!=[v.get('price') for v in q['sides']]:continue
  except (KeyError,TypeError,ValueError,AttributeError,OverflowError):continue
  pairs[row['id']]=q
 return volleyball_archive_refresh_scope(pairs,stamp)

def volleyball_current_odds_links(links,day,stamp,valid_team_id):
 # Recheck canonical identity and actual clock before spending the single
 # reserved odds request. Retained scheduled rows may already have started.
 out={};reasons={}
 def reject(reason):reasons[reason]=reasons.get(reason,0)+1
 for sid,pair in links.items():
  source,row=pair
  if row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('timeValid') is False:
   reject('unconfirmedFixture');continue
  if not all(valid_team_id(row.get(k)) for k in ('aId','bId')) or str(row['aId'])==str(row['bId']):
   reject('invalidTeamIdentity');continue
  try:
   start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
   upstream=dt.datetime.fromisoformat(source['kickoff_utc'].replace('Z','+00:00'))
   if start.utcoffset() is None or upstream.utcoffset() is None:raise ValueError('naive')
  except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
   reject('invalidKickoff');continue
  if row.get('date')!=day or start.astimezone(TZ).date().isoformat()!=day or upstream.astimezone(TZ).date().isoformat()!=day:
   reject('dateMismatch');continue
  if start.replace(second=0,microsecond=0)!=upstream.replace(second=0,microsecond=0):
   reject('kickoffMismatch');continue
  if min(start,upstream)<=stamp:
   reject('pastKickoff');continue
  if row.get('status')!='scheduled' or source.get('status')!='NS':
   reject('notPrematch');continue
  out[sid]=pair
 return out,reasons

def volleyball_retry_target(links,cursor,day,covered_ids):
 # Keep the existing free quota and rotation; prioritize verified kickoff.
 covered=set(covered_ids)
 uncovered={sid:pair for sid,pair in links.items() if pair[1].get('id') not in covered}
 def kickoff(sid):
  try:
   value=dt.datetime.fromisoformat(uncovered[sid][1].get('start','').replace('Z','+00:00'))
   return value.timestamp() if value.tzinfo is not None else float('inf')
  except (ValueError,TypeError,AttributeError,OverflowError,OSError):return float('inf')
 # Rank source IDs directly, so repeated canonical IDs cannot overwrite weights.
 ordered=sorted(uncovered,key=lambda sid:(kickoff(sid),sid))
 seen=cursor.get('keys',[]) if cursor.get('date')==day else []
 choices=[sid for sid in ordered if sid not in seen]
 if choices:
  sid=choices[0];return (sid,),{'game':sid},seen,False
 if not ordered:return None,None,seen,False
 retained=sorted(sid for sid in links if sid not in uncovered)
 sid=ordered[0]
 return (sid,),{'game':sid},retained,True

# Persist only sanitized scope/status/timestamps in private data. A provider
# denial is never retried immediately or treated as successful market coverage.
BASKETBALL_ODDS_COOLDOWN=ROOT/'data/api-basketball-odds-cooldown.json'
VOLLEYBALL_ODDS_COOLDOWN=ROOT/'data/api-volleyball-odds-cooldown.json'
BASKETBALL_CALENDAR_ATTEMPTS=ROOT/'data/api-basketball-calendar-attempts.json'
BASKETBALL_CALENDAR_DENIALS=ROOT/'data/api-basketball-calendar-denials.json'
BASKETBALL_GAMES_DATE_COOLDOWN=ROOT/'data/api-basketball-games-date-cooldown.json'
GAMES_DATE_ERROR='provider_error_or_invalid_schema'
def games_date_backoff(state,stamp):
 # A valid-quota but invalid games response is not evidence of a plan denial.
 # Keep a short, date-specific pause; expire it at Thai midnight so a date
 # previously requested as tomorrow can be queried normally when it arrives.
 active={}
 if not isinstance(state,dict):return active
 local=stamp.astimezone(TZ).date()
 for date,entry in state.items():
  if not isinstance(entry,dict) or entry.get('reason')!=GAMES_DATE_ERROR:continue
  try:
   d=dt.date.fromisoformat(date);t=dt.datetime.fromisoformat(entry['checkedAt'])
  except (ValueError,TypeError,KeyError):continue
  if t.tzinfo is None or t.astimezone(TZ).date()!=local or not -30<=(d-local).days<=30:continue
  if 0<=(stamp-t).total_seconds()<3*3600:active[date]=entry
 return active
def read_games_date_backoff(stamp):
 try:return games_date_backoff(read(BASKETBALL_GAMES_DATE_COOLDOWN,{}),stamp)
 except (OSError,ValueError):return {}
def choose_games_date(priority,boards,gaps,stamp,blocked):
 available={d:rows for d,rows in boards.items() if d not in blocked}
 selected=priority['choose_date'](available,stamp,gaps)
 if selected:return selected
 today=stamp.date().isoformat();tomorrow=(stamp.date()+dt.timedelta(days=1)).isoformat()
 return next((d for d in (today,tomorrow) if d not in blocked),None)
def fetch_basketball_games(date,report,day):
 stamp=now();state=read_games_date_backoff(stamp)
 if date in state:raise Stop('games_date_cooldown')
 before=report['requests'];checks=len(report.get('quotaChecks',[]))
 try:
  rows=fetch('basketball','/games',{'date':date,'timezone':'Asia/Bangkok'},report,day)
 except Stop as e:
  latest=report.get('quotaChecks',[])[checks:]
  if str(e)==GAMES_DATE_ERROR and report['requests']==before+1 and len(latest)==1 and latest[0]=={'endpoint':'/games','limit':'free_100','remaining':'valid'}:
   state[date]={'reason':GAMES_DATE_ERROR,'checkedAt':stamp.isoformat()}
   issue=report.get('gamesResponseIssue')
   if issue in ('provider_error_date','provider_error_timezone','provider_error_parameters','response_not_list','envelope_not_object','provider_error_multiple_or_unknown','provider_error_list','provider_error_other','provider_error_api','provider_error_server','provider_error_token','provider_error_key','provider_error_requests','provider_error_rateLimit','provider_error_league','provider_error_season'):state[date]['issue']=issue
   save(BASKETBALL_GAMES_DATE_COOLDOWN,state)
   midnight=dt.datetime.combine(stamp.astimezone(TZ).date()+dt.timedelta(days=1),dt.time.min,TZ)
   report['gamesDateFailure']={'date':date,'reason':GAMES_DATE_ERROR,'until':min(stamp+dt.timedelta(hours=3),midnight).isoformat()}
  raise
 return rows

def extended_future_date(day,stamp):
 try:
  delta=(dt.date.fromisoformat(day)-stamp.astimezone(TZ).date()).days
  return 2<=delta<=30
 except (ValueError,TypeError,OverflowError):return False
def recent_calendar_denials(state,stamp):
 # Only explicit, distinct dates denied by /games during the last 24h.
 # Classify the date relative to the time of its actual request.
 if not isinstance(state,dict):return {}
 out={}
 for day,value in state.items():
  try:t=dt.datetime.fromisoformat(value)
  except (ValueError,TypeError):continue
  if t.tzinfo is None or not 0<=(stamp-t).total_seconds()<86400 or not extended_future_date(day,t):continue
  out[day]=t.isoformat()
 return out
def calendar_denial_pause(state,stamp):
 observed=recent_calendar_denials(state,stamp)
 if len(observed)<2:return None
 # Pause until fewer than two distinct recent observations remain.
 return sorted((dt.datetime.fromisoformat(t) for t in observed.values()),reverse=True)[1]+dt.timedelta(hours=24)
def calendar_denial_result(state,day,stamp,reason):
 out=recent_calendar_denials(state,stamp)
 if extended_future_date(day,stamp):
  if reason=='provider_plan_restricted':out[day]=stamp.isoformat()
  elif reason=='ok':out.pop(day,None)
 return out
def secondary_basketball_games(sport,date,report,day,B,attempts,denials):
 before=report['requests'];reason=None
 # Freeze the selected calendar day and record only actual HTTP attempts.
 requested=now()
 try:
  rows=fetch_basketball_games(date,report,day)
  reason='ok'
  return rows
 except Stop as e:
  reason=str(e)
  raise
 finally:
  if report['requests']>before:
   save(BASKETBALL_CALENDAR_ATTEMPTS,B['record_calendar_attempt'](attempts,date,now()))
   if extended_future_date(date,requested) and reason in ('ok','provider_plan_restricted'):
    save(BASKETBALL_CALENDAR_DENIALS,calendar_denial_result(denials,date,requested,reason))

ODDS_COOLDOWN_HOURS={'provider_plan_restricted':168,'free_plan_headers_unconfirmed':6,'invalid_quota_header':6,'http_429':1}
def cooldown_key(source):
 league=source.get('leagueId');season=source.get('season')
 return str(league)+'|'+str(season) if league and season else None
def cooldown_active(entry,stamp):
 if not isinstance(entry,dict) or entry.get('reason') not in ODDS_COOLDOWN_HOURS:return False
 try:
  checked=dt.datetime.fromisoformat(entry['checkedAt'])
  return checked.tzinfo is not None and 0<=(stamp-checked).total_seconds()<ODDS_COOLDOWN_HOURS[entry['reason']]*3600
 except (KeyError,TypeError,ValueError):return False
def repeated_plan_denial_pause(state,stamp):
 # Three distinct league/season denials in 24 hours indicate that further
 # odds probes are unlikely to help. Pause only the odds endpoint until
 # 24 hours after the newest denial, never claim all leagues are restricted.
 entries=state.get('scopes',{}) if isinstance(state,dict) else {}
 if not isinstance(entries,dict):return None
 times=[]
 for key,entry in entries.items():
  if not isinstance(key,str) or len(key.split('|'))!=2 or not all(key.split('|')):continue
  if not isinstance(entry,dict) or entry.get('reason')!='provider_plan_restricted':continue
  try:t=dt.datetime.fromisoformat(entry['checkedAt'])
  except (KeyError,TypeError,ValueError):continue
  if t.tzinfo is not None and 0<=(stamp-t).total_seconds()<48*3600:times.append(t)
 if not times:return None
 latest=max(times);until=latest+dt.timedelta(hours=24)
 if stamp>=until or sum(0<=(latest-t).total_seconds()<86400 for t in times)<3:return None
 return until

def available_odds_links(links,state,stamp):
 if not isinstance(state,dict):state={}
 entries=state.get('scopes',{})
 if not isinstance(entries,dict):entries={}
 if cooldown_active(state.get('endpoint'),stamp) or repeated_plan_denial_pause(state,stamp):return {}
 return {sid:pair for sid,pair in links.items() if not cooldown_active(entries.get(cooldown_key(pair[0])),stamp)}
def record_odds_stop(state,key,reason,stamp):
 if not isinstance(state,dict):state={}
 entries=state.get('scopes',{})
 if not isinstance(entries,dict):entries={}
 entries={k:v for k,v in entries.items() if cooldown_active(v,stamp)}
 result={'scopes':entries}
 if cooldown_active(state.get('endpoint'),stamp):result['endpoint']=state['endpoint']
 if reason not in ODDS_COOLDOWN_HOURS:return result
 entry={'reason':reason,'checkedAt':stamp.isoformat()}
 if reason=='provider_plan_restricted' and len(key)==2:
  entries['|'.join(key)]=entry
 elif reason!='provider_plan_restricted':result['endpoint']=entry
 return result

def available_volleyball_odds_links(links,state,stamp):
 if not isinstance(state,dict):state={}
 games=state.get('games',{})
 if not isinstance(games,dict):games={}
 if cooldown_active(state.get('endpoint'),stamp):return {}
 return {sid:pair for sid,pair in links.items() if not cooldown_active(games.get(sid),stamp)}

def record_volleyball_odds_stop(state,key,reason,stamp):
 if not isinstance(state,dict):state={}
 games=state.get('games',{})
 if not isinstance(games,dict):games={}
 result={'games':{k:v for k,v in games.items() if cooldown_active(v,stamp)}}
 if cooldown_active(state.get('endpoint'),stamp):result['endpoint']=state['endpoint']
 if reason not in ODDS_COOLDOWN_HOURS:return result
 entry={'reason':reason,'checkedAt':stamp.isoformat()}
 if reason=='provider_plan_restricted':
  if len(key)==1:result['games'][key[0]]=entry
 else:result['endpoint']=entry
 return result

def basketball_metadata_order(hour,has_odds):
 # Keep odds first in at least 18 hourly slots/day, but do not starve
 # the metadata collectors forever whenever a mapped odds target exists.
 # If the reserved metadata class has no eligible scope, fall back to odds.
 if has_odds:
  if hour%8==0:return ('leagues','teams')
  if hour%8==4:return ('leagues','standings')
  return ()
 if hour%4==2:return ('leagues','standings','teams')
 if hour%2==0:return ('leagues','teams')
 return ('leagues',)

def basketball_cooldown_catalogue(blocked,report,day,L):
 # Only endpoint-parameter-specific failures justify using the already
 # reserved budget for an independent catalogue call. Unknown/account/quota
 # failures must not be retried through another endpoint.
 if not blocked or any(e.get('issue') not in ('provider_error_date','provider_error_timezone','provider_error_parameters') for e in blocked.values()):return False
 if not L['due'](D,now()):return False
 rows=fetch('basketball','/leagues',{},report,day)
 report['leagueCatalogue']=L['publish'](D,rows,now())
 report['status']='league_catalogue_during_games_cooldown'
 return True

def basketball_failed_games_catalogue(report,day,L,reason):
 # Use the unused second slot only after an explicitly date/parameter
 # scoped first request failure with confirmed free-plan quota. Account,
 # plan, server, schema and unknown failures remain hard stops.
 if reason!=GAMES_DATE_ERROR or report.get('mode')!='approved_supplement' or report.get('requests')!=1:return False
 if report.get('quotaChecks')!=[{'endpoint':'/games','limit':'free_100','remaining':'valid'}]:return False
 if type(report.get('remaining')) is not int or report['remaining']<=10:return False
 failure=report.get('gamesDateFailure')
 if not isinstance(failure,dict) or failure.get('reason')!=GAMES_DATE_ERROR or failure.get('date')!=report.get('targetDate'):return False
 issue=report.get('gamesResponseIssue')
 if issue not in ('provider_error_date','provider_error_timezone','provider_error_parameters'):return False
 blocked=read_games_date_backoff(now())
 if failure['date'] not in blocked or blocked[failure['date']].get('issue')!=issue:return False
 if not basketball_cooldown_catalogue(blocked,report,day,L):return False
 report['status']='league_catalogue_after_games_date_error'
 return True

def basketball_metadata(games,report,day,has_odds,L):
 order=basketball_metadata_order(now().astimezone(TZ).hour,has_odds)
 # At most one existing metadata slot per day, never a new reservation.
 if now().astimezone(TZ).hour==20 and os.environ.get('API_BASKETBALL_PLAYER_STATS_APPROVED')=='yes' and order:
  P=runpy.run_path(str(ROOT/'scripts/api-basketball-player-statistics.py'))
  if not P['endpoint_pause'](D,now()):
   job=P['choose'](D,now())
   if job:
    try:rows=fetch('basketball',P['ENDPOINT'],{'id':job['sourceMatchId']},report,day)
    except Stop as e:
     if str(e)=='provider_plan_restricted':report['playerStatistics']=P['store'](D,job,[],now(),denied=True)
     raise
    report['playerStatistics']=P['store'](D,job,rows,now())
    report['status']='games_and_player_statistics';return True
 for kind in order:
  if kind=='leagues':
   if not L['due'](D,now()):continue
   rows=fetch('basketball','/leagues',{},report,day)
   report['leagueCatalogue']=L['publish'](D,rows,now())
   report['status']='games_and_league_catalogue';return True
  script,label,status={'teams':('api-basketball-team-directory.py','teamDirectory','games_and_team_directory'),'standings':('api-basketball-standings.py','standings','games_and_standings')}[kind]
  module=runpy.run_path(str(ROOT/'scripts'/script))
  pause=module['endpoint_pause'](D,now())
  if pause:
   report.setdefault('metadataBackoff',{})[kind]={'reason':'repeated_distinct_league_plan_denials','until':pause.isoformat()}
   continue
  params=module['choose'](D,games,now())
  if not params:continue
  try:rows=fetch('basketball','/'+kind,params,report,day)
  except Stop as e:
   if str(e)=='provider_plan_restricted':report[label]=module['store'](D,params,[],now(),denied=True)
   raise
  report[label]=module['store'](D,params,rows,now())
  report['status']=status;return True
 return False

def collect_import(sport,stamp):
 M=runpy.run_path(str(ROOT/'scripts/api-sports-extra-import.py'))
 day=utc_day(stamp);local=stamp.astimezone(TZ).date().isoformat()
 report={'attemptedAt':stamp.isoformat(),'reservedHour':stamp.strftime('%Y-%m-%dT%H'),'requests':0,'reserved':CAP,'mode':'approved_supplement','status':'started'}
 try:
  target_date=local;priority=None;gap_weights=None
  cursor=read(CURSOR,{})
  if sport=='basketball':
   priority=runpy.run_path(str(ROOT/'scripts/basketball-api-gap-priority.py'))
   local_now=now().astimezone(TZ)
   boards={};input_health={}
   for delta in (0,1):
    date=(local_now.date()+dt.timedelta(days=delta)).isoformat()
    board,status=priority['read_input'](M['read'],D/'sports-daily'/sport/(date+'.json.gz'),date,'matches')
    input_health[date]={'canonical':status}
    if status=='ok':boards[date]=board['matches']
   gaps={};market_gaps={}
   for date,rows in boards.items():
    archive,status=priority['read_input'](M['read'],D/'odds-history'/sport/(date+'.json.gz'),date,'records')
    input_health[date]['oddsArchive']=status
    # Missing archive is a normal first import. Corrupt or wrong-scope archives
    # cannot establish gaps and must not be selected for odds writes.
    if status not in ('ok','missing'):continue
    records=archive.get('records',[])
    grades=priority['grades'](rows,records,date,local_now)
    gaps[date]=priority['deadline_weights'](grades,rows,date,local_now)
    market_gaps[date]=priority['summarize'](grades)
   report['marketGaps']=market_gaps
   report['marketPriorityPolicy']='winner_pair_weight_4_secondary_weight_1_deadline_bonus_1h_4_3h_2_earliest_scope_tiebreak'
   report['basketballInputHealth']=input_health
   blocked=read_games_date_backoff(local_now)
   if blocked:report['gamesDateBackoff']={d:{k:e[k] for k in ('reason','checkedAt','issue') if k in e} for d,e in blocked.items()}
   target_date=choose_games_date(priority,boards,gaps,local_now,blocked)
   if target_date is None:
    L=runpy.run_path(str(ROOT/'scripts/api-basketball-league-capabilities.py'))
    if basketball_cooldown_catalogue(blocked,report,day,L):return report
    report.update(status='stopped',reason='games_dates_in_cooldown')
    return report
   # Keep the full canonical board in the matching index: even a completed or
   # fully covered nearby fixture must still be able to veto an ambiguous link.
   primary=boards.get(target_date,[])
   gap_weights=gaps.get(target_date,{})
   report.update(targetDate=target_date,upcomingCanonical=len(gap_weights),missingOrStaleMarketWeight=sum(gap_weights.values()))
  else:
   primary=M['read'](D/'sports-daily'/sport/(local+'.json.gz'),{'matches':[]})['matches']
  if sport=='basketball':
   try:games=fetch_basketball_games(target_date,report,day)
   except Stop as e:
    L=runpy.run_path(str(ROOT/'scripts/api-basketball-league-capabilities.py'))
    if basketball_failed_games_catalogue(report,day,L,str(e)):return report
    raise
  else:games=fetch(sport,'/games',{'date':target_date,'timezone':'Asia/Bangkok'},report,day)
  if sport=='basketball':
   B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
   L=runpy.run_path(str(ROOT/'scripts/api-basketball-league-capabilities.py'))
   saved=B['publish'](D,games,target_date,now())
   report['sourceBoard']=saved
   report['gameRecovery']=saved['gameRecovery']
  links=M['eligible_links'](games,primary,sport,target_date) if sport=='basketball' else M['eligible_links'](games,primary,sport)
  if gap_weights is not None:
   links={sid:pair for sid,pair in links.items() if gap_weights.get(pair[1].get('id'),0)>0}
  report.update(gameCount=len(games),matchedUpcoming=len(links))
  covered=set()
  if sport=='volleyball':
   sync=runpy.run_path(str(ROOT/'scripts/sync-volleyball-daily-odds.py'))
   audit=runpy.run_path(str(ROOT/'scripts/volleyball-column-audit.py'))
   archive,archive_status=sync['load_snapshot'](D/'odds-history'/sport/(local+'.json.gz'),'archive',local)
   report['volleyballArchiveStatus']=archive_status
   if archive_status not in ('ok','missing'):
    report.update(status='stopped',reason='volleyball_archive_unavailable')
    return report
   measured=now()
   links,excluded=volleyball_current_odds_links(links,local,measured,audit['valid_team_id'])
   report['excludedVolleyballOddsTargets']=excluded
   covered,expiring=volleyball_archive_refresh_scope(sync['pairs'](primary,(archive or {}).get('records',[]),measured),measured)
   native_validator=runpy.run_path(str(ROOT/'scripts/sports-context.py'))['volleyball_named_current']
   native_covered,native_expiring=volleyball_native_refresh_scope(links,measured,native_validator)
   report['nativeFreshMappedUpcoming']=sum(pair[1].get('id') in native_covered for pair in links.values())
   report['nativeFreshWithoutArchive']=len(native_covered-covered)
   covered|=native_covered
   expiring=(expiring|native_expiring)-covered
   report['nearExpiryMappedUpcoming']=sum(pair[1].get('id') in expiring for pair in links.values())
   report['archiveRefreshPriorityMinutes']=45
   odds_state=read(VOLLEYBALL_ODDS_COOLDOWN,{})
   before=len(links)
   links=available_volleyball_odds_links(links,odds_state,now())
   report['excludedOddsCooldown']=before-len(links)
   if isinstance(odds_state,dict) and cooldown_active(odds_state.get('endpoint'),now()):
    report['oddsBackoff']={'reason':odds_state['endpoint']['reason'],'scope':'volleyball_odds_endpoint'}
  if sport=='basketball':
   # Catalogue flags are data coverage only, not proof of plan entitlement.
   before=len(links)
   links={sid:pair for sid,pair in links.items() if L['coverage'](D,pair[0]['leagueId'],pair[0]['season'],now()).get('odds') is not False}
   report['excludedNoAdvertisedOdds']=before-len(links)
   odds_state=read(BASKETBALL_ODDS_COOLDOWN,{})
   pause=repeated_plan_denial_pause(odds_state,now())
   if pause:
    report['oddsBackoff']={'reason':'repeated_distinct_scope_plan_denials','until':pause.isoformat()}
   before=len(links)
   links=available_odds_links(links,odds_state,now())
   report['excludedOddsCooldown']=before-len(links)
  stored=cursor.get(sport,{})
  selected_cursor=priority['cursor_for'](stored,target_date,local) if priority else stored
  if sport=='volleyball':
   key,params,seen,restarted=volleyball_retry_target(links,selected_cursor,target_date,covered)
   report['rotationRestartedForMissingPrices']=restarted
   report['uncoveredMappedUpcoming']=sum(pair[1].get('id') not in covered for pair in links.values())
  else:key,params,seen=choose_target(links,sport,selected_cursor,target_date,covered,gap_weights)
  if sport=='basketball':
   try:calendar_attempts=read(BASKETBALL_CALENDAR_ATTEMPTS,{})
   except (OSError,ValueError):calendar_attempts={}
   try:calendar_denials=read(BASKETBALL_CALENDAR_DENIALS,{})
   except (OSError,ValueError):calendar_denials={}
   local_now=now().astimezone(TZ)
   calendar_pause=calendar_denial_pause(calendar_denials,local_now)
   if calendar_pause:report['calendarBackoff']={'reason':'repeated_extended_future_plan_denials','until':calendar_pause.isoformat()}
   calendar_blocked=read_games_date_backoff(local_now)
   calendar_date=B['reserved_calendar_date'](D,target_date,local_now,calendar_attempts,calendar_blocked)
   if calendar_pause and extended_future_date(calendar_date,local_now):calendar_date=None
   if calendar_date and calendar_date not in read_games_date_backoff(now()):
    # Replace, never add to, the existing second request. The ordinary quota,
    # reservation expiry and free-plan gates in fetch still apply.
    report['reservedCalendarDate']=calendar_date
    second_games=secondary_basketball_games(sport,calendar_date,report,day,B,calendar_attempts,calendar_denials)
    report['secondarySourceBoard']={'date':calendar_date,**B['publish'](D,second_games,calendar_date,now())}
    report['status']='games_and_reserved_calendar'
    return report
   if basketball_metadata(games,report,day,bool(key),L):return report
   # Keep the three historical recovery slots intact, even if odds are stale.
   if not key and local_now.hour not in (5,13,21):
    key,params,seen=basketball_retry_target(links,selected_cursor,target_date,gap_weights,priority,now())
    if key:report['reopenedOddsScopeAfterFourHours']=True
  if not key:
   if sport=='basketball':
    local_now=now().astimezone(TZ)
    blocked=read_games_date_backoff(local_now)
    history=B['spare_history_date'](D,target_date,local_now,calendar_attempts,blocked)
    retry=None if history else B['recent_result_retry_date'](D,target_date,local_now,calendar_attempts,blocked)
    second=history or retry or B['secondary_date'](target_date,local_now)
    if calendar_pause and extended_future_date(second,local_now):
     second=(local_now.date()+dt.timedelta(days=1)).isoformat()
    if second in blocked or second==target_date:
     alternatives=[(local_now.date()+dt.timedelta(days=i)).isoformat() for i in (0,1)]
     second=next((d for d in alternatives if d!=target_date and d not in blocked),None)
     if second is None:
      report['status']='games_only_secondary_date_unavailable'
      return report
     history=None
     retry=None
    if history:report['spareHistoricalDate']=history
    if retry:report['automaticResultRetryDate']=retry
    second_games=secondary_basketball_games(sport,second,report,day,B,calendar_attempts,calendar_denials)
    report['secondarySourceBoard']={'date':second,**B['publish'](D,second_games,second,now())}
    report['status']='games_and_spare_history' if history else 'games_and_automatic_result_retry' if retry else 'games_only_no_mapped_odds_target'
   else:report['status']='no_unchecked_mapped_target'
   return report
  try:odds=fetch(sport,'/odds',params,report,day)
  except Stop as e:
   if sport=='volleyball' and str(e) in ODDS_COOLDOWN_HOURS:
    odds_state=record_volleyball_odds_stop(odds_state,key,str(e),now())
    save(VOLLEYBALL_ODDS_COOLDOWN,odds_state)
   if sport=='basketball' and str(e) in ODDS_COOLDOWN_HOURS:
    odds_state=record_odds_stop(odds_state,key,str(e),now())
    save(BASKETBALL_ODDS_COOLDOWN,odds_state)
    pause=repeated_plan_denial_pause(odds_state,now())
    if pause:report['oddsBackoff']={'reason':'repeated_distinct_scope_plan_denials','until':pause.isoformat()}
    if str(e)=='provider_plan_restricted':
     cursor[sport]=priority['update_cursor'](stored,target_date,seen,'|'.join(key),local,now())
     save(CURSOR,cursor)
   raise
  allowed={sid:pair for sid,pair in links.items() if (pair[0]['leagueId'],pair[0]['season'])==key} if len(key)==2 else {key[0]:links[key[0]]}
  counts=M['import_rows'](odds,allowed,sport,now(),D)
  cursor[sport]=priority['update_cursor'](stored,target_date,seen,'|'.join(key),local,now()) if priority else {'date':local,'keys':seen+['|'.join(key)]}
  save(CURSOR,cursor)
  report.update(counts=counts,status='ok')
 except Stop as e:report.update(status='stopped',reason=str(e))
 except Exception as e:report.update(status='failed',errorType=type(e).__name__)
 finally:report.pop('_last',None)
 return report
def basketball_reservation_status(stamp,checked,status,result=None):
 # A committed reservation is not evidence that an HTTP request was sent.
 # Keep the last completed collector report independent from this marker.
 doc={'sport':'basketball','reservedAt':stamp.isoformat(),'reservedHour':stamp.strftime('%Y-%m-%dT%H'),'reserved':CAP,'status':status,'recordedAt':checked.isoformat()}
 if status in ('expired_before_collection','reservation_git_failed'):doc['requests']=0
 if isinstance(result,dict):
  doc['collectorStatus']=result.get('status')
  doc['requests']=result.get('requests')
  if isinstance(result.get('reason'),str):doc['reason']=result['reason']
  if isinstance(result.get('errorType'),str):doc['errorType']=result['errorType']
 return doc

def reservation_preflight(root=ROOT):
 # Refresh only via a proven fast-forward BEFORE reading quota. The hourly
 # runner may have uncommitted verified data; never stash, reset, rebase,
 # merge divergent commits or overwrite an overlapping dirty file.
 def git(stage,*args):
  try:
   return subprocess.run(['git',*args],cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=30).stdout.strip()
  except (subprocess.CalledProcessError,OSError,subprocess.TimeoutExpired) as exc:
   # Retain a fixed stage, never command output or credentials.
   exc.preflightStage=stage
   raise
 def invalid(stage):
  exc=RuntimeError('reservation preflight validation failed')
  exc.preflightStage=stage
  raise exc
 git('index_clean','diff','--cached','--quiet')
 ledger=str(LEDGER.relative_to(ROOT));marker=str(BASKETBALL_RESERVATION_STATUS.relative_to(ROOT))
 git('tracked_quota_files','ls-files','--error-unmatch',ledger,marker)
 git('quota_files_clean','diff','--quiet','HEAD','--',ledger,marker)
 local=git('local_head','rev-parse','HEAD')
 remote=git('remote_head','ls-remote','--exit-code','origin','refs/heads/main').split()
 if len(remote)!=2 or remote[1]!='refs/heads/main' or not re.fullmatch(r'[0-9a-f]{40}',remote[0]):invalid('remote_ref_validation')
 if local==remote[0]:return 'current'
 git('fetch_main','fetch','--no-tags','origin','refs/heads/main')
 target=git('fetched_head','rev-parse','FETCH_HEAD')
 if not re.fullmatch(r'[0-9a-f]{40}',target):invalid('fetched_ref_validation')
 try:
  git('ancestor_check','merge-base','--is-ancestor',local,target)
 except subprocess.CalledProcessError as exc:
  # Shallow Actions checkouts can lack the history needed to establish
  # ancestry. Fetch a bounded amount of Git history once, then require the
  # same proof. Never deepen a full clone or accept a divergent commit.
  if exc.returncode!=1 or git('shallow_check','rev-parse','--is-shallow-repository')!='true':raise
  git('deepen_main','fetch','--no-tags','--deepen=64','origin','refs/heads/main')
  refreshed=git('deepened_head','rev-parse','FETCH_HEAD')
  if refreshed!=target:invalid('main_changed_during_deepen')
  git('ancestor_check','merge-base','--is-ancestor',local,target)
 # The running collector must not be replaced underneath its own code.
 git('collector_unchanged','diff','--quiet',local,target,'--','scripts/api-sports-extra-probe.py')
 git('fast_forward','merge','--ff-only','--no-autostash',target)
 if git('head_after_merge','rev-parse','HEAD')!=target:invalid('fast_forward_validation')
 git('index_after_merge','diff','--cached','--quiet')
 git('quota_files_after_merge','diff','--quiet','HEAD','--',ledger,marker)
 print('API-Sports quota preflight: fast-forwarded to current main',flush=True)
 return 'fast_forwarded'


def persist_reservation(git,stamp,basketball_reserved):
 # Never send a provider request until the existing ledger push succeeds.
 # Record only the failed stage, never command output or authentication data.
 steps=[('config_name',('config','user.name','rallybook-hourly-bot')),
        ('config_email',('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')),
        ('stage_ledger',('add',str(LEDGER.relative_to(ROOT))))]
 if basketball_reserved:steps.append(('stage_marker',('add',str(BASKETBALL_RESERVATION_STATUS.relative_to(ROOT)))))
 steps.extend([('commit',('commit','-m','Reserve API-Sports extra free quota')),('push',('push','origin','HEAD:main'))])
 for stage,args in steps:
  try:git(*args)
  except (subprocess.CalledProcessError,OSError,subprocess.TimeoutExpired):
   if basketball_reserved:
    doc=basketball_reservation_status(stamp,now(),'reservation_git_failed')
    doc['failedStage']=stage
    save(BASKETBALL_RESERVATION_STATUS,doc)
    print('Basketball reservation failed before collection:',stage,flush=True)
   raise

def main():
 if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main' or os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook':return
 public=public_sports();approved=[s for s in active() if s not in public]
 if not approved and not public:return
 # The shared API-Sports ledger must be read from the updated checkout.
 # Keep the final non-force push as the authoritative gate; never retry it.
 if 'basketball' in public:
  try:reservation_preflight()
  except (subprocess.CalledProcessError,OSError,subprocess.TimeoutExpired,RuntimeError) as exc:
   checked=now()
   doc=basketball_reservation_status(checked,checked,'reservation_git_failed')
   doc.update(failedStage='preflight',reserved=0,planned=CAP)
   stage=getattr(exc,'preflightStage','unknown')
   doc['preflightStage']=stage
   # Do not replace a remote reservation marker when the local ledger or
   # marker is already dirty; report this attempt only in the private log.
   print('Basketball reservation failed before collection: preflight;',stage,'; requests=0',flush=True)
   try:
    clean=subprocess.run(['git','diff','--quiet','HEAD','--',str(LEDGER.relative_to(ROOT)),str(BASKETBALL_RESERVATION_STATUS.relative_to(ROOT))],cwd=ROOT,timeout=10,check=False)
    if clean.returncode==0:save(BASKETBALL_RESERVATION_STATUS,doc)
   except (OSError,subprocess.TimeoutExpired):pass
   raise
 stamp=now();ledger=read(LEDGER,{'days':{}})
 selected=plan(ledger,stamp,approved);imports=reserve_import_slots(ledger,stamp,public)
 if not selected and not imports:return
 save(LEDGER,ledger)
 basketball_reserved='basketball' in imports
 if basketball_reserved:
  save(BASKETBALL_RESERVATION_STATUS,basketball_reservation_status(stamp,now(),'reserved_not_confirmed'))
 # Commit and push before any request. Conflict means fail closed.
 def git(*args):subprocess.run(['git',*args],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
 persist_reservation(git,stamp,basketball_reserved)
 report=read(REPORT,{'sports':{}})
 for sport in selected+imports:
  checked=now()
  if utc_day(checked)!=utc_day(stamp) or (sport in imports and checked.strftime('%Y-%m-%dT%H')!=stamp.strftime('%Y-%m-%dT%H')):
   if basketball_reserved:
    # Only mark expiry if basketball has not already returned a result.
    marker=read(BASKETBALL_RESERVATION_STATUS,{})
    if marker.get('status')=='reserved_not_confirmed':
     save(BASKETBALL_RESERVATION_STATUS,basketball_reservation_status(stamp,checked,'expired_before_collection'))
   break
  result=collect_import(sport,stamp) if sport in imports else collect_one(sport,stamp)
  result.pop('_last',None);report['sports'][sport]=result
  save(REPORT,report)
  if sport=='basketball' and basketball_reserved:
   save(BASKETBALL_RESERVATION_STATUS,basketball_reservation_status(stamp,now(),'collector_returned',result))
 print('API-Sports extra approved collectors finished; private probes remain private')
if __name__=='__main__':main()
