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
def build_report(rows,board,now):
 # Only known provider names and enumerated statuses from public snapshots.
 # Never expose env values, keys, arbitrary API errors, or raw responses.
 out={}
 for sport,chain in FALLBACK.items():
  meta=board.get('sports',{}).get(sport,{})
  reports=meta.get('sources',[])
  today=now.astimezone(TZ).date().isoformat()
  observed=[]
  for name in ('ESPN','Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import','VolleyballAPI','API-Football','API-Basketball'):
   group=[r for r in reports if isinstance(r,dict) and r.get('provider')==name and r.get('date')==today]
   if not group:continue
   states=sorted({r.get('status') for r in group if r.get('status') in ('ok','partial','failed','deferred','not_configured')})
   observed.append({'name':name,'states':states})
  out[sport]={'fallbackCandidates':chain,'todaySourceReports':observed,
      'sourceSnapshotAt':meta.get('lastAttemptAt') if isinstance(meta.get('lastAttemptAt'),str) else None}
 return {'schema':1,'generatedAt':now.isoformat(),'accounts':rows,'sports':out,
         'policy':'Existing independent collectors continue under their own permissions and quota limits; no automatic paid upgrade. Dates must be confirmed by administrator.'}
def write_report(rows,now,root=ROOT):
 try:board=json.loads((root/'dist/sports-daily/index.json').read_text())
 except (OSError,ValueError):board={}
 report=build_report(rows,board,now)
 # These are local UTC-day safety caps, not provider billing balances.
 for row in report['accounts']:
  spec={'sportsapi_badminton':('badminton-sportsapi-quota.json',90),
        'badmintonapi':('badmintonapi-free-quota.json',45)}.get(row['id'])
  if spec:
   row['localQuota']={'scope':'UTC day','limit':spec[1],'used':None,'remaining':None}
   try:
    ledger=json.loads((root/'data'/spec[0]).read_text())
    n=ledger.get('attempts')
    if ledger.get('date')==now.astimezone(dt.timezone.utc).date().isoformat() and type(n) is int and 0<=n<=spec[1]:
     row['localQuota'].update(used=n,remaining=spec[1]-n)
   except (OSError,ValueError,TypeError,AttributeError):pass
 dest=root/'dist/api-management.json';dest.parent.mkdir(parents=True,exist_ok=True)
 tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');tmp.replace(dest)
 return report
