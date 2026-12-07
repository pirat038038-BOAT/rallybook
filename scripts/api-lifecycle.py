"""Central API lifecycle policy; never grants permissions or buys a plan."""
import datetime as dt,json,os,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
# Account scope: API-Sports is a shared credential, not three independent quotas.
ACCOUNTS={
 'sportradar_badminton':('Sportradar Badminton',('badminton',),'SPORTRADAR_BADMINTON_API_KEY','trial'),
 'sportsapi_badminton':('SportsAPI Badminton',('badminton',),'SPORTSAPI_BADMINTON_KEY','unknown'),
 'badmintonapi':('Badminton API',('badminton',),'BADMINTONAPI_FREE_KEY','unknown'),
 'api_sports':('API-Sports',('football','basketball','volleyball'),'API_SPORTS_FREE_KEY','unknown'),
 'football_data':('Football-Data.org',('football',),'FOOTBALLDATA','unknown'),
 'volleyballapi':('VolleyballAPI',('volleyball',),'VOLLEYBALLAPI_FREE_KEY','unknown'),
 'tennis_rapidapi':('Tennis RapidAPI',('tennis',),'TENNIS_API_FREE_KEY','unknown'),
 'moviodds':('MoviOdds',('football','tennis','basketball','volleyball','badminton'),'MOVIODDS_FREE_KEY','unknown'),
 'sportapi_ai':('SportAPI.ai',('football','tennis','basketball','volleyball','badminton'),'SPORTAPI_AI_FREE_KEY','unknown'),
}
FALLBACK={
 'tennis':['Existing tennis daily/history sources'],
 'football':['ESPN','Scores24','Betapilive','Existing authorized supplements'],
 'basketball':['ESPN','Scores24','Betapilive','Existing authorized supplements'],
 'volleyball':['ESPN','Scores24','Betapilive','Existing authorized supplements'],
 'badminton':['Scores24','Betapilive','SportsAPI Badminton (if authorized/eligible)','Badminton API (if authorized/eligible)','Authorized BWF export'],
}
def instant(v):
 if not isinstance(v,str) or 'T' not in v:raise ValueError('Expected offset-aware timestamp')
 t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
 if t.tzinfo is None:raise ValueError('Expected offset-aware timestamp')
 return t
def policy(raw):
 if not raw:return {},False
 try:
  p=json.loads(raw)
  if not isinstance(p,dict) or set(p)-set(ACCOUNTS):raise ValueError()
  return p,False
 except (ValueError,TypeError):return {},True
def evaluate(name,cfg,now,invalid=False):
 label,sports,key,default=ACCOUNTS[name]
 result={'id':name,'name':label,'sports':list(sports),'plan':default,
         'expiresAt':None,'startsAt':None,'daysRemaining':None,'warning':None,
         'state':'existing_policy','automaticRequestsAllowed':name!='sportradar_badminton'}
 if invalid or not isinstance(cfg,dict):
  result.update(state='invalid_policy',automaticRequestsAllowed=False);return result
 try:
  if set(cfg)-{'plan','enabled','startsAt','expiresAt'}:raise ValueError()
  plan=cfg.get('plan',default)
  if plan not in ('unknown','free','trial','paid'):raise ValueError()
  enabled=cfg.get('enabled',True)
  if type(enabled) is not bool:raise ValueError()
  start=instant(cfg['startsAt']) if cfg.get('startsAt') is not None else None
  end=instant(cfg['expiresAt']) if cfg.get('expiresAt') is not None else None
  if start and end and end<=start:raise ValueError()
  result.update(plan=plan,startsAt=start.isoformat() if start else None,expiresAt=end.isoformat() if end else None)
  if end:
   remaining=(end-now).total_seconds()
   result['daysRemaining']=max(0,int(-(-remaining//86400)))
   if remaining>0 and result['daysRemaining']<=7:
    result['warning']='expires_within_'+str(next(n for n in (1,3,7) if result['daysRemaining']<=n))+'_days'
  if not enabled:state='disabled'
  elif end and now>=end:state='expired'
  elif start and now<start:state='not_started'
  elif plan=='trial' and not end:state='expiry_unconfirmed'
  elif name=='sportradar_badminton':state='manual_trial_only'
  else:state='eligible_under_existing_gates'
  result.update(state=state,automaticRequestsAllowed=state=='eligible_under_existing_gates')
  return result
 except (ValueError,TypeError,OverflowError):
  result.update(state='invalid_policy',automaticRequestsAllowed=False);return result
def apply(env,now):
 # Existing collectors remain independent and retain their own quota and
 # publication gates. Removing a credential does not grant another source
 # any permission. Do not change existing authorization/retention flags.
 config,invalid=policy(env.get('RALLYBOOK_API_LIFECYCLE_JSON',''))
 safe=dict(env);rows=[]
 for name,(_,_,key,_) in ACCOUNTS.items():
  row=evaluate(name,config.get(name,{}),now,invalid)
  if not row['automaticRequestsAllowed']:safe.pop(key,None)
  rows.append(row)
 return safe,rows
def request_allowed(name,env,now):
 # A request boundary checks the policy AND the credential inherited
 # from the guarded process. It cannot restore a previously removed key.
 if name not in ACCOUNTS:return False
 config,invalid=policy(env.get('RALLYBOOK_API_LIFECYCLE_JSON',''))
 row=evaluate(name,config.get(name,{}),now,invalid)
 key=env.get(ACCOUNTS[name][2],'')
 return row['automaticRequestsAllowed'] and isinstance(key,str) and bool(key.strip())

def stage_environment(env,initial_rows,now):
 # Reevaluate before launching each child. Accounts blocked at job start
 # stay blocked for the entire job; never restore a credential mid-run.
 safe,rows=apply(env,now)
 initial={r['id']:r for r in initial_rows}
 for row in rows:
  prior=initial.get(row['id'])
  if not prior or not prior['automaticRequestsAllowed']:
   safe.pop(ACCOUNTS[row['id']][2],None)
   row['automaticRequestsAllowed']=False
   if row['state']=='eligible_under_existing_gates':
    row['state']='deferred_until_next_refresh'
 return safe,rows

def tennis_board(index,reconciliation,now):
 # The tennis listing audit uses the source's own date, not the Bangkok
 # fixture date. Bind it to the exact current archived refresh attempt.
 if not isinstance(index,dict) or not isinstance(reconciliation,dict):return {}
 try:
  started=instant(reconciliation['startedAt'])
  finished=instant(reconciliation['finishedAt'])
  if started!=instant(index['lastAttemptAt']) or not started<=finished<=now:return {}
  day=started.astimezone(TZ).date()
  if reconciliation.get('timezone')!='Asia/Bangkok' or reconciliation.get('today',{}).get('date')!=day.isoformat():return {}
  url=f'https://www.tennisexplorer.com/matches/?type=all&year={day.year}&month={day.month}&day={day.day}'
  pages=reconciliation['sourcePages'];failures=reconciliation['sourceFailures']
  if not isinstance(pages,list) or not isinstance(failures,list):return {}
  success=[p for p in pages if isinstance(p,dict) and p.get('url')==url]
  failed=[p for p in failures if isinstance(p,dict) and p.get('url')==url]
  states=[];counts=[]
  for p in success:
   try:
    raw=p['rawMatches'];n=p['matches'];checked=instant(p['checkedAt'])
    digest=p['sha256']
    if (p.get('sourceDate')!=day.isoformat() or not started<=checked<=finished
        or type(raw) is not int or type(n) is not int or not 0<=n<=raw or raw<=0
        or not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest)):
     raise ValueError()
    states.append('ok' if n==raw else 'partial');counts.append((n,raw))
   except (KeyError,ValueError,TypeError,OverflowError):states.append('failed')
  if failed:states.append('failed')
  if not states:return {}
  result={'lastAttemptAt':started.isoformat(),
          'sources':[{'provider':'TennisExplorer listing','date':day.isoformat(),'status':v} for v in sorted(set(states))]}
  if len(set(counts))==1 and len(set(states))==1 and states[0] in ('ok','partial'):
   result['listingCounts']={'accepted':counts[0][0],'rawMatches':counts[0][1]}
  return result
 except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return {}

# Counts represent the individual reported scope, not disjoint match sets.
# Never sum overlapping provider or ESPN feed counts.
FEEDS={'football':('soccer/all',),'basketball':('basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball'),'volleyball':('volleyball/womens-college-volleyball','volleyball/mens-college-volleyball')}
def count_value(v):
 return v if type(v) is int and v>=0 else None
def coverage_comparison(board,now):
 out=[]
 for sport in FALLBACK:
  meta=board.get('sports',{}).get(sport,{})
  try:
   at=instant(meta.get('lastAttemptAt'))
   if at>now:continue
   day=at.astimezone(TZ).date().isoformat()
  except (ValueError,TypeError,OverflowError):continue
  groups={}
  for src in meta.get('sources',[]):
   if not isinstance(src,dict) or src.get('date')!=day:continue
   provider=src.get('provider')
   if provider not in ('ESPN','Scores24','Betapilive','SportsAPI','TennisExplorer listing'):continue
   feed=src.get('feed') if provider=='ESPN' else 'source_date_listing' if provider=='TennisExplorer listing' else 'dated_board'
   if provider=='ESPN' and feed not in FEEDS.get(sport,()):continue
   state=src.get('status')
   if state not in SOURCE_STATES:continue
   accepted=raw=None
   if provider=='TennisExplorer listing' and isinstance(meta.get('listingCounts'),dict):src={**src,**meta['listingCounts']}
   if state in ('ok','partial'):
    accepted=count_value(src.get('accepted') if provider in ('ESPN','TennisExplorer listing') else src.get('matches'))
    # Only explicit observed raw counts; advertised totals are not
    # necessarily observed records or a complete competition denominator.
    raw=count_value(src.get('events') if provider=='ESPN' else src.get('rawMatches') if provider=='TennisExplorer listing' else None)
    if raw is not None and accepted is not None and accepted>raw:accepted=raw=None
   groups.setdefault((provider,feed),[]).append((state,accepted,raw))
  for (provider,feed),observations in sorted(groups.items()):
   distinct=set(observations)
   state,accepted,raw=observations[0] if len(distinct)==1 else ('conflicting_reports',None,None)
   out.append({'sport':sport,'provider':provider,'scope':feed,'date':day,'snapshotAt':at.isoformat(),
      'status':state,'acceptedRows':accepted,'observedRawRows':raw,
      'acceptedPercent':round(100*accepted/raw,2) if raw and accepted is not None else None})
 return out

def build_report(rows,board,now):
 # Only known provider names and enumerated statuses from public snapshots.
 # Never expose env values, keys, arbitrary API errors, or raw responses.
 out={}
 for sport,chain in FALLBACK.items():
  meta=board.get('sports',{}).get(sport,{})
  reports=meta.get('sources',[])
  try:today=instant(meta.get('lastAttemptAt')).astimezone(TZ).date().isoformat()
  except (TypeError,ValueError,OverflowError):today=None
  observed=[]
  for name in ('ESPN','Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import','VolleyballAPI','API-Football','API-Basketball','TennisExplorer listing'):
   group=[r for r in reports if today is not None and isinstance(r,dict) and r.get('provider')==name and r.get('date')==today]
   if not group:continue
   states=sorted({r.get('status') for r in group if r.get('status') in ('ok','partial','failed','deferred','not_configured')})
   observed.append({'name':name,'states':states})
  out[sport]={'fallbackCandidates':chain,'boardDate':today,'todaySourceReports':observed,
      'sourceSnapshotAt':meta.get('lastAttemptAt') if isinstance(meta.get('lastAttemptAt'),str) else None}
 return {'schema':1,'generatedAt':now.isoformat(),'accounts':rows,'sports':out,
         'policy':'Existing independent collectors continue under their own permissions and quota limits; no automatic paid upgrade. Dates must be confirmed by administrator.'}
def quota(scope,limit,used=None):
 return {'scope':scope,'limit':limit,'used':used,'remaining':max(0,limit-used) if used is not None else None}

def reservation_quotas(name,ledger,now):
 # Reservations are charged against local safety limits even if the
 # network request later fails. Do not equate them with successful calls.
 now=now.astimezone(dt.timezone.utc)
 specs={'moviodds':(120,4000,5),'sportapi_ai':(120,3600,4)}
 if name in specs:
  daily,monthly,hourly=specs[name]
  result=[quota('UTC day reservations',daily),quota('UTC month reservations',monthly),quota('UTC hour reservations',hourly)]
  try:
   slots=ledger['slots']
   if not isinstance(slots,dict):raise ValueError()
   current=now.strftime('%Y-%m-%dT%H');counts={}
   for key,value in slots.items():
    t=dt.datetime.strptime(key,'%Y-%m-%dT%H').replace(tzinfo=dt.timezone.utc)
    if t.strftime('%Y-%m-%dT%H')!=key or t>now:raise ValueError()
    if name=='moviodds':
     if not isinstance(value,list) or any(v not in FALLBACK for v in value) or len(set(value))!=len(value):raise ValueError()
     count=len(value)
    else:count=value
    if type(count) is not int or not 1<=count<=hourly:raise ValueError()
    counts[key]=count
   totals=[sum(n for k,n in counts.items() if k.startswith(current[:10])),sum(n for k,n in counts.items() if k.startswith(current[:7])),counts.get(current,0)]
   return [quota(q['scope'],q['limit'],n) for q,n in zip(result,totals)]
  except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return result
 if name=='tennis_rapidapi':
  result=[quota('rolling 24h reservations',48),quota('rolling 1h reservations',2)]
  try:
   if ledger.get('version')!=1 or not isinstance(ledger.get('reservations'),list):raise ValueError()
   counts=[0,0]
   for row in ledger['reservations']:
    t=instant(row['at']);n=row['count']
    if t>now or type(n) is not int or not 1<=n<=2:raise ValueError()
    if t>now-dt.timedelta(hours=24):counts[0]+=n
    if t>now-dt.timedelta(hours=1):counts[1]+=n
   return [quota(q['scope'],q['limit'],n) for q,n in zip(result,counts)]
  except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return result
 return []

# Keep only reviewed public snapshot metadata, not raw provider responses.
SOURCE_NAMES=('ESPN','Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import','VolleyballAPI','API-Football','API-Basketball','TennisExplorer listing')
SOURCE_STATES=('ok','partial','failed','deferred','not_configured')
def history_sample(sport,raw,now):
 if not isinstance(raw,dict):return None
 try:
  at=instant(raw.get('sourceSnapshotAt')).astimezone(dt.timezone.utc)
  if not now-dt.timedelta(days=7)<=at<=now:return None
  day=at.astimezone(TZ).date().isoformat()
  if raw.get('boardDate')!=day:return None
  grouped={}
  for entry in raw['todaySourceReports']:
   if not isinstance(entry,dict) or entry.get('name') not in SOURCE_NAMES:continue
   states=entry.get('states')
   if not isinstance(states,list):continue
   group=grouped.setdefault(entry['name'],set())
   group.update(x for x in states if isinstance(x,str) and x in SOURCE_STATES)
  sources=[{'name':k,'states':sorted(v)} for k,v in sorted(grouped.items()) if v]
  if not sources:return None
  return {'sport':sport,'sourceSnapshotAt':at.isoformat(),'boardDate':day,'todaySourceReports':sources}
 except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return None

def source_history(previous,report,now):
 # Snapshot samples, not requests or uptime measurements. Rebuilding the
 # same source timestamp cannot create a new observation.
 kept={}
 if isinstance(previous,dict):
  old=previous.get('sourceHistory',[])
  if isinstance(old,list):
   for raw in old:
    if not isinstance(raw,dict) or raw.get('sport') not in FALLBACK:continue
    sample=history_sample(raw['sport'],raw,now)
    if sample:kept.setdefault((sample['sport'],sample['sourceSnapshotAt']),sample)
 for sport,data in report['sports'].items():
  sample=history_sample(sport,data,now)
  if sample:kept.setdefault((sport,sample['sourceSnapshotAt']),sample)
 # Bound each sport separately, not a shared cap dominated by one sport.
 result=[]
 for sport in FALLBACK:
  result.extend(sorted((v for (k,_),v in kept.items() if k==sport),key=lambda v:v['sourceSnapshotAt'],reverse=True)[:168])
 return sorted(result,key=lambda v:(v['sourceSnapshotAt'],v['sport']),reverse=True)

def history_summary(samples):
 groups={}
 for sample in samples:
  for entry in sample['todaySourceReports']:
   row=groups.setdefault((sample['sport'],entry['name']),{'sport':sample['sport'],'provider':entry['name'],'snapshots':0,'okOnly':0,'partialOrMixed':0,'failedOnly':0,'deferredOrUnconfigured':0,'lastSnapshotAt':sample['sourceSnapshotAt'],'lastStates':entry['states']})
   states=set(entry['states']);row['snapshots']+=1
   if states=={'ok'}:row['okOnly']+=1
   elif states=={'failed'}:row['failedOnly']+=1
   elif states<= {'deferred','not_configured'}:row['deferredOrUnconfigured']+=1
   else:row['partialOrMixed']+=1
 return sorted(groups.values(),key=lambda v:(v['sport'],v['provider']))

def performance_by_day(samples,now):
 # Seven Bangkok calendar dates for comparison. Missing days are omitted,
 # never represented as a zero-success outage or a successful check.
 start=now.astimezone(TZ).date()-dt.timedelta(days=6)
 end=now.astimezone(TZ).date()
 groups={}
 for sample in samples:
  day=dt.date.fromisoformat(sample['boardDate'])
  if not start<=day<=end:continue
  for entry in sample['todaySourceReports']:
   key=(sample['sport'],entry['name'],day.isoformat())
   row=groups.setdefault(key,{'sport':key[0],'provider':key[1],'date':key[2],
       'snapshots':0,'okOnly':0,'partialOrMixed':0,'failedOnly':0,'deferredOrUnconfigured':0})
   states=set(entry['states']);row['snapshots']+=1
   if states=={'ok'}:row['okOnly']+=1
   elif states=={'failed'}:row['failedOnly']+=1
   elif states<= {'deferred','not_configured'}:row['deferredOrUnconfigured']+=1
   else:row['partialOrMixed']+=1
 return sorted(groups.values(),key=lambda r:(r['sport'],r['provider'],r['date']))

def recovery_summary(samples,now):
 # Report observed failure/recovery transitions, not continuous uptime.
 # Deferred, absent and mixed snapshots cannot establish a recovery.
 groups={}
 for sample in sorted(samples,key=lambda s:s['sourceSnapshotAt']):
  for entry in sample['todaySourceReports']:
   key=(sample['sport'],entry['name'])
   row=groups.setdefault(key,{'sport':key[0],'provider':key[1],
      'failureEpisodes':0,'observedRecoveries':0,'openFailure':False,
      'lastFailureAt':None,'lastRecoveryAt':None,'failureEpisodeStartedAt':None,
      'lastSuccessfulAt':None,'lastSnapshotAt':None,'lastStates':[]})
   at=sample['sourceSnapshotAt'];states=set(entry['states'])
   row.update(lastSnapshotAt=at,lastStates=entry['states'])
   if states=={'failed'}:
    row['lastFailureAt']=at
    if not row['openFailure']:
     row.update(openFailure=True,failureEpisodeStartedAt=at)
     row['failureEpisodes']+=1
   elif states=={'ok'}:
    row['lastSuccessfulAt']=at
    if row['openFailure']:
     row['observedRecoveries']+=1
     row.update(openFailure=False,lastRecoveryAt=at,failureEpisodeStartedAt=None)
 for row in groups.values():
  age=(now-instant(row['lastSnapshotAt'])).total_seconds()
  row['snapshotAgeMinutes']=max(0,int(age//60))
  row['stale']=age>7200
  if row['stale']:state='stale_observation'
  elif row['openFailure']:state='recovery_unconfirmed'
  elif row['lastStates']==['ok']:state='observed_ok'
  else:state='not_fully_verified'
  row['monitorStatus']=state
 return sorted(groups.values(),key=lambda r:(not r['openFailure'],not r['stale'],r['sport'],r['provider']))

def sportsapi_cooldown(ledger,now):
 # Only bounded enumerated status and validated timestamps leave the ledger.
 try:
  until=instant(ledger['cooldownUntil'])
  if until<=now:return None
  return {'reason':'payment_required' if ledger.get('cooldownReason')=='payment_required' else 'rate_limit',
          'until':until.astimezone(dt.timezone.utc).isoformat()}
 except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return None

def quota_pacing(accounts,now):
 # Monthly reservation pacing, not a provider invoice or prediction of
 # future calls. Never authorize extra requests from these calculations.
 utc=now.astimezone(dt.timezone.utc)
 start=utc.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
 end=(start+dt.timedelta(days=32)).replace(day=1)
 elapsed=(utc-start).total_seconds()/86400
 days=(end-start).days
 remaining_days=days-elapsed
 result=[]
 for account in accounts:
  if account.get('id') not in ('moviodds','sportapi_ai'):continue
  quotas=account.get('localQuotas') or []
  month=next((q for q in quotas if q.get('scope')=='UTC month reservations'),{})
  day=next((q for q in quotas if q.get('scope')=='UTC day reservations'),{})
  limit=count_value(month.get('limit'));used=count_value(month.get('used'))
  cap=count_value(day.get('limit'));today=count_value(day.get('used'))
  row={'id':account['id'],'month':start.strftime('%Y-%m'),'resetAt':end.isoformat(),
       'monthlyLimit':limit,'monthlyReserved':used,'dailyLimit':cap,
       'remainingDays':round(remaining_days,3),'monthlyRemaining':None,
       'remainingPerDay':None,'linearScenario':None,'maxCapScenario':None,
       'status':'unknown'}
  if limit and used is not None and cap and today is not None and today<=used:
   remaining=max(0,limit-used)
   # Maximum additional reservations under daily caps only; the existing
   # monthly ceiling still prevents this hypothetical total from being spent.
   max_additional=max(0,cap-today)+cap*(days-utc.day)
   linear=used*days/elapsed if elapsed>=1 else None
   row.update(monthlyRemaining=remaining,remainingPerDay=round(remaining/remaining_days,2),
      linearScenario=round(linear,1) if linear is not None else None,
      maxCapScenario=used+max_additional,
      status='at_limit' if remaining==0 else 'pace_above_limit' if linear is not None and linear>limit else 'daily_cap_scenario_above_limit' if used+max_additional>limit else 'within_scenario')
  result.append(row)
 return result

def actionable_alerts(report):
 # Read-only current alert set. Stable keys prevent counting the same
 # issue twice in one report. Do not treat hourly pacing as an incident.
 alerts={}
 def add(key,code,severity,**details):
  alerts[key]={'id':key,'code':code,'severity':severity,**details}
 for account in report['accounts']:
  ident=account['id'];sports=account['sports']
  state=account['state']
  if state in ('expired','invalid_policy'):
   add(ident+':policy',state,'critical',account=ident,sports=sports)
  elif state=='expiry_unconfirmed':
   add(ident+':policy',state,'warning',account=ident,sports=sports)
  elif account.get('warning') and state not in ('disabled','not_started'):
   add(ident+':expiry','expiry_approaching','critical' if account['daysRemaining']<=1 else 'warning',
       account=ident,sports=sports,daysRemaining=account['daysRemaining'],until=account['expiresAt'])
  cooldown=account.get('providerCooldown')
  if cooldown:
   add(ident+':cooldown',cooldown['reason'],'critical' if cooldown['reason']=='payment_required' else 'warning',
       account=ident,sports=sports,until=cooldown['until'])
  for q in account.get('localQuotas') or ([account['localQuota']] if account.get('localQuota') else []):
   scope=q.get('scope');limit=count_value(q.get('limit'));used=count_value(q.get('used'))
   if scope not in ('UTC day','UTC day reservations','UTC month reservations','rolling 24h reservations') or not limit or used is None:continue
   if used>=limit:
    add(ident+':quota:'+scope,'quota_at_limit','critical',account=ident,sports=sports,scope=scope,used=used,limit=limit)
   elif used*100>=limit*80:
    add(ident+':quota:'+scope,'quota_near_limit','warning',account=ident,sports=sports,scope=scope,used=used,limit=limit)
 for row in report.get('sourceRecoverySummary',[]):
  sport=row['sport'];provider=row['provider']
  if provider=='SportsAPI' and sport=='badminton' and 'sportsapi_badminton:cooldown' in alerts:
   continue # known account cooldown already explains the interruption
  if row['openFailure']:
   add(sport+':'+provider+':recovery','recovery_unconfirmed','warning',sports=[sport],provider=provider,
       lastSuccessfulAt=row['lastSuccessfulAt'],observedAt=row['lastSnapshotAt'])
  elif row['stale']:
   add(sport+':'+provider+':stale','stale_observation','warning',sports=[sport],provider=provider,
       lastSuccessfulAt=row['lastSuccessfulAt'],observedAt=row['lastSnapshotAt'])
 return sorted(alerts.values(),key=lambda a:(a['severity']!='critical',a['id']))

def source_health_scores(samples,recovery,accounts):
 # Descriptive historical evidence score, never an access/uptime claim
 # or authorization to select a provider. Exclude pure deferred snapshots.
 groups={}
 for sample in samples:
  for entry in sample['todaySourceReports']:
   key=(sample['sport'],entry['name'])
   row=groups.setdefault(key,{'sport':key[0],'provider':key[1],
       'observations':0,'evaluated':0,'allOk':0,'excluded':0,'days':set()})
   states=set(entry['states']);row['observations']+=1
   if states<= {'deferred','not_configured'}:
    row['excluded']+=1
    continue
   row['evaluated']+=1;row['days'].add(sample['boardDate'])
   if states=={'ok'}:row['allOk']+=1
 monitors={(r['sport'],r['provider']):r for r in recovery}
 account_map={a['id']:a for a in accounts}
 result=[]
 for key,row in groups.items():
  row['evaluatedDays']=len(row.pop('days'))
  enough=row['evaluated']>=5 and row['evaluatedDays']>=2
  row['score']=round(100*row['allOk']/row['evaluated'],2) if enough else None
  monitor=monitors.get(key,{})
  row['lastSnapshotAt']=monitor.get('lastSnapshotAt')
  row['lastStates']=monitor.get('lastStates',[])
  # Only a known, exact account binding may add policy/cooldown evidence.
  account=account_map.get('sportsapi_badminton',{}) if key==('badminton','SportsAPI') else {}
  if account.get('providerCooldown') or account and not account.get('automaticRequestsAllowed'):
   state='account_restricted'
  elif not monitor or monitor.get('stale'):
   state='stale_or_unknown'
  elif monitor.get('openFailure'):
   state='unresolved_failure'
  elif monitor.get('lastStates')!=['ok']:
   state='latest_not_all_ok'
  elif not enough:
   state='insufficient_history'
  else:
   state='observed_ok'
  row['evidenceStatus']=state
  result.append(row)
 return sorted(result,key=lambda r:(r['sport'],r['provider']))

def priority_review(report,now):
 # Review order only: never change the collector schedule, credentials,
 # publication rights or choose a paid plan. Require same-day evidence
 # of accepted rows rather than treating a successful empty page as usable.
 candidates={'tennis':('TennisExplorer listing',),
             'football':('ESPN','Scores24','Betapilive'),
             'basketball':('ESPN','Scores24','Betapilive'),
             'volleyball':('ESPN','Scores24','Betapilive'),
             'badminton':('Scores24','Betapilive','SportsAPI','Badminton API','BWF import')}
 health={(x['sport'],x['provider']):x for x in report.get('sourceHealthScores',[])}
 coverage={}
 for x in report.get('sourceCoverageComparison',[]):
  coverage.setdefault((x['sport'],x['provider']),[]).append(x)
 accounts={x['id']:x for x in report['accounts']}
 day=now.astimezone(TZ).date().isoformat()
 result=[]
 for sport,names in candidates.items():
  rows=[]
  for name in names:
   h=health.get((sport,name),{});scopes=coverage.get((sport,name),[])
   account_id={('badminton','SportsAPI'):'sportsapi_badminton',('badminton','Badminton API'):'badmintonapi'}.get((sport,name))
   account=accounts.get(account_id,{})
   positive=0;empty=0;unknown=0
   for x in scopes:
    try:
     age=(now-instant(x['snapshotAt'])).total_seconds()
     current=x['date']==day and 0<=age<=7200
    except (KeyError,ValueError,TypeError,OverflowError):current=False
    n=count_value(x.get('acceptedRows'))
    if not current or x.get('status') not in ('ok','partial') or n is None:unknown+=1
    elif n>0:positive+=1
    else:empty+=1
   quotas=account.get('localQuotas') or ([account['localQuota']] if account.get('localQuota') else [])
   at_limit=any(count_value(q.get('limit')) and count_value(q.get('used')) is not None and q['used']>=q['limit'] for q in quotas)
   if account and (not account.get('automaticRequestsAllowed') or account.get('providerCooldown') or at_limit):state='restricted'
   elif h.get('evidenceStatus') in ('account_restricted','unresolved_failure'):state='failure_unresolved'
   elif positive and h.get('lastStates')==['ok'] and h.get('evidenceStatus') in ('observed_ok','insufficient_history'):state='nonempty_observed'
   elif positive:state='partial_evidence'
   elif empty and not unknown:state='empty_observed'
   else:state='unverified'
   rows.append({'provider':name,'state':state,'positiveScopes':positive,'emptyScopes':empty,'unknownScopes':unknown,'healthScore':h.get('score'),'lastSnapshotAt':h.get('lastSnapshotAt')})
  # Stable order within each evidence class; do not compare row totals
  # across non-equivalent feed scopes or infer coverage from history.
  order={'nonempty_observed':0,'partial_evidence':1,'empty_observed':2,'unverified':3,'failure_unresolved':4,'restricted':5}
  rows.sort(key=lambda r:order[r['state']])
  result.append({'sport':sport,'date':day,'reviewCandidates':rows,
     'nonemptyObservedCount':sum(r['state']=='nonempty_observed' for r in rows)})
 return result

def write_report(rows,now,root=ROOT):
 try:board=json.loads((root/'dist/sports-daily/index.json').read_text())
 except (OSError,ValueError):board={}
 try:
  index=json.loads((root/'dist/daily/index.json').read_text())
  reconciliation=json.loads((root/'dist/daily/reconciliation-report.json').read_text())
  tennis=tennis_board(index,reconciliation,now)
  if tennis:board.setdefault('sports',{})['tennis']=tennis
 except (OSError,ValueError,TypeError,AttributeError):pass
 report=build_report(rows,board,now)
 # These are local UTC-day safety caps, not provider billing balances.
 for row in report['accounts']:
  spec={'sportsapi_badminton':('badminton-sportsapi-quota.json',90),
        'badmintonapi':('badmintonapi-free-quota.json',45)}.get(row['id'])
  if spec:
   row['localQuota']={'scope':'UTC day','limit':spec[1],'used':None,'remaining':None}
   try:
    ledger=json.loads((root/'data'/spec[0]).read_text())
    if row['id']=='sportsapi_badminton':
     cooldown=sportsapi_cooldown(ledger,now)
     if cooldown:row['providerCooldown']=cooldown
    n=ledger.get('attempts')
    if ledger.get('date')==now.astimezone(dt.timezone.utc).date().isoformat() and type(n) is int and 0<=n<=spec[1]:
     row['localQuota'].update(used=n,remaining=spec[1]-n)
   except (OSError,ValueError,TypeError,AttributeError):pass
  ledger_name={'moviodds':'free-odds-quota.json','sportapi_ai':'sportapi-ai-quota.json','tennis_rapidapi':'tennis-rapidapi-free-quota.json'}.get(row['id'])
  if ledger_name:
   try:ledger=json.loads((root/'data'/ledger_name).read_text())
   except (OSError,ValueError):ledger=None
   row['localQuotas']=reservation_quotas(row['id'],ledger,now)
 dest=root/'dist/api-management.json';dest.parent.mkdir(parents=True,exist_ok=True)
 try:previous=json.loads(dest.read_text())
 except (OSError,ValueError):previous={}
 report['sourceHistory']=source_history(previous,report,now)
 report['sourceHistorySummary']=history_summary(report['sourceHistory'])
 report['sourceRecoverySummary']=recovery_summary(report['sourceHistory'],now)
 report['sourcePerformanceDaily']=performance_by_day(report['sourceHistory'],now)
 report['sourceCoverageComparison']=coverage_comparison(board,now)
 report['quotaPacing']=quota_pacing(report['accounts'],now)
 report['actionableAlerts']=actionable_alerts(report)
 report['sourceHealthScores']=source_health_scores(report['sourceHistory'],report['sourceRecoverySummary'],report['accounts'])
 report['sourcePriorityReview']=priority_review(report,now)
 # The dated public-feed queue is generated by the normal sports writer.
 # Publish only validated scope/state/timestamps, not raw errors.
 if isinstance(board.get('recoveryQueue'),list):
  import runpy
  queue=runpy.run_path(str(ROOT/'scripts/sports-recovery-queue.py'))
  feeds={sport:[(feed,feed) for feed in FEEDS.get(sport,())] for sport in queue['HORIZON']}
  pending=queue['load'](board['recoveryQueue'],now.astimezone(TZ).date(),now,feeds)
  report['automaticRecoveryQueue']=sorted(pending.values(),key=lambda r:(r['date'],r['sport'],r['provider'],r['feed'] or ''))
 report['sourceHistoryBasis']='observed dated board snapshots, not individual requests or uptime; last 7 days, up to 168 samples per sport'
 tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');tmp.replace(dest)
 return report
