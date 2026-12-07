"""Offline integration of profile gaps, cache and Ultra Saver quota planning.
No network, reservations on real ledger, production or public data output.
"""
import datetime as dt,pathlib,runpy,sqlite3
from contextlib import closing
HERE=pathlib.Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/'badminton-sportradar-storage.py'))
B=runpy.run_path(str(HERE/'badminton-api-budget.py'))
MODULES=('player_profile','pair_profile')

def preview(conn,year,week,now,*,top=100,cache=None,usage=None,contract=None,policy=None):
 """Read-only preview using supplied, administrator-confirmed usage snapshot.
 Actual collector must recheck atomic reservation and current rights.
 Unknown usage must never be interpreted as zero.
 """
 policy=B['POLICY'] if policy is None else policy
 if now.tzinfo is None:raise ValueError('Timezone required')
 gaps=S['profile_candidates'](conn,year,week,top)
 iso=now.astimezone(dt.timezone.utc).date().isocalendar()
 if (year,week)>(iso.year,iso.week):raise ValueError('Future week')
 cache={} if cache is None else cache
 jobs=[]
 for job in gaps['jobs']:
  entry=cache.get((job['module'],job['resource']))
  # A successful but incomplete profile response is also cached: avoid
  # repeatedly paying for optional fields the endpoint did not return.
  jobs.append(dict(job,lastSuccessAt=entry))
 ready=B['plan'](jobs,now,policy)
 result={'scope':'offline_preview_only','selectedIdentities':gaps['selectedIdentities'],
 'complete':gaps['complete'],'conflicts':len(gaps['conflicts']),
 'missingProfiles':len(jobs),'cacheDeferred':len(jobs)-len(ready),
 'eligibleAfterCache':len(ready),'planned':[],'deferred':[],
 'state':'free_mode','estimatedIncrementalSatang':None}
 def blocked(reason):
  result['state']=reason
  result['deferred']=[dict(j,reason=reason) for j in ready]
  return result
 if policy.get('mode')!='ultra_saver':return blocked('free_mode')
 if not B['contract_ok'](contract,now):return blocked('contract_unconfirmed')
 if not isinstance(usage,dict):return blocked('usage_unknown')
 try:
  utc=now.astimezone(dt.timezone.utc).date().isoformat()
  if usage['day']!=utc or usage['month']!=utc[:7]:raise ValueError()
  daily=B['count'](usage['daily']);monthly=B['count'](usage['monthly'])
  spent=B['count'](usage['variableSatang']);counts=usage['byModule']
  if not isinstance(counts,dict) or set(counts)!=set(policy['allocations']):raise ValueError()
  counts={k:B['count'](v) for k,v in counts.items()}
  if daily>monthly or sum(counts.values())!=monthly:raise ValueError()
 except (KeyError,ValueError,TypeError,AttributeError):return blocked('usage_unknown')
 cap=min(policy['monthlyRequests'],contract['providerMonthlyRequests'])
 fixed=contract['fixedSatang'];per=contract['perRequestSatang']
 protected=max(0,policy['allocations']['ranking']-counts['ranking'])
 result['state']='preview'
 result['estimatedIncrementalSatang']=0
 for job in ready:
  m=job['module']
  if monthly>=cap:reason='monthly_limit'
  elif daily>=policy['dailyRequests']:reason='daily_limit'
  elif counts[m]>=policy['allocations'][m]:reason='module_limit'
  elif fixed+spent+per>policy['monthlyBudgetSatang']:reason='budget_limit'
  elif monthly+1+protected>cap:reason='ranking_quota_protected'
  elif fixed+spent+per*(1+protected)>policy['monthlyBudgetSatang']:reason='ranking_budget_protected'
  else:
   result['planned'].append(job)
   monthly+=1;daily+=1;counts[m]+=1;spent+=per
   result['estimatedIncrementalSatang']+=per
   continue
  result['deferred'].append(dict(job,reason=reason))
 return result

def self_test():
 now=dt.datetime(2026,12,7,3,tzinfo=dt.timezone.utc)
 def group(n,rank):
  return {'rank':rank,'points':100,'competitor':{'id':f'sr:competitor:{n}','name':f'Synthetic {n}'}}
 doc={'rankings':[{'name':'bwf_men_singles_world_ranking','gender':'men','type_id':1,'year':2026,'week':48,'competitor_rankings':[group(1,1),group(2,2),group(3,3)]}]}
 cfg=dict(B['POLICY'],mode='ultra_saver')
 contract={'enabled':True,'productionAuthorized':True,'billingConfirmed':True,'billingPeriod':'utc_calendar_month','startsAt':'2026-12-01T00:00:00Z','expiresAt':'2027-02-01T00:00:00Z','fixedSatang':10000,'perRequestSatang':100,'providerMonthlyRequests':6}
 usage={'day':'2026-12-07','month':'2026-12','daily':0,'monthly':0,'variableSatang':0,'byModule':dict.fromkeys(cfg['allocations'],0)}
 with closing(sqlite3.connect(':memory:')) as conn:
  S['initialize'](conn);S['store'](conn,doc,now,synthetic=True)
  cache={('player_profile','sr:competitor:1'):'2026-12-06T00:00:00Z'}
  x=preview(conn,2026,48,now,cache=cache)
  assert x['state']=='free_mode' and x['cacheDeferred']==1 and not x['planned']
  assert preview(conn,2026,48,now,policy=cfg,contract=contract)['state']=='usage_unknown'
  x=preview(conn,2026,48,now,policy=cfg,contract=contract,usage=usage,cache=cache)
  assert [j['resource'] for j in x['planned']]==['sr:competitor:2']
  assert x['deferred'][0]['reason']=='ranking_quota_protected'
  assert x['estimatedIncrementalSatang']==100
  assert usage['monthly']==0 and usage['byModule']['player_profile']==0
  assert preview(conn,2026,48,now,policy=cfg,contract=contract,usage=dict(usage,day='2026-12-06'))['state']=='usage_unknown'
  assert preview(conn,2026,48,now,policy=cfg,contract=dict(contract,productionAuthorized=False),usage=usage)['state']=='contract_unconfirmed'
  y=preview(conn,2026,48,now,policy=cfg,contract=dict(contract,fixedSatang=49500),usage=usage)
  assert not y['planned'] and all(j['reason']=='ranking_budget_protected' for j in y['deferred'])
  assert S['coverage'](conn)[0]['rows']==3
 print('PASS: offline gap/cache/budget preview, unknown usage, ranking protection and no ledger mutation')
if __name__=='__main__':self_test()
