"""Offline Ultra Saver policy and atomic request reservation for a future
licensed Sportradar collector. Never sends a request or enables a plan.
The default free policy always denies paid reservations.
"""
import datetime as dt,json,pathlib,sqlite3,tempfile
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
POLICY=json.loads((ROOT/'dist/badminton-api-budget-policy.json').read_text())
TZ=ZoneInfo('UTC')

def count(v):
 if type(v) is not int or v<0:raise ValueError('Invalid nonnegative integer')
 return v

def contract_ok(c,now):
 # This is administrator-confirmed metadata, not independent proof of rights.
 if not isinstance(c,dict) or c.get('enabled') is not True or c.get('productionAuthorized') is not True or c.get('billingConfirmed') is not True or c.get('billingPeriod')!='utc_calendar_month':return False
 try:
  expiry=dt.datetime.fromisoformat(c['expiresAt'].replace('Z','+00:00'))
  start=dt.datetime.fromisoformat(c['startsAt'].replace('Z','+00:00'))
  if expiry.tzinfo is None or start.tzinfo is None or not start<=now<expiry:return False
  for k in ('fixedSatang','perRequestSatang','providerMonthlyRequests'):count(c[k])
  return True
 except (ValueError,KeyError,TypeError,AttributeError,OverflowError):return False

def reserve(db,contract,module,now,policy=POLICY,urgent=False):
 """Reserve before any future network attempt; unsuccessful requests
 remain charged to the local cap. One DB shared by all writers required.
 Never use a public repo path or ephemeral runner-local DB in production.
 """
 if policy.get('mode')!='ultra_saver':return 'free_mode'
 if now.tzinfo is None:return 'invalid_clock'
 if not contract_ok(contract,now):return 'contract_unconfirmed'
 if module not in policy['allocations']:return 'invalid_module'
 if module=='reserve' and urgent is not True:return 'reserve_restricted'
 today=now.astimezone(TZ).date().isoformat();month=today[:7]
 cap=min(policy['monthlyRequests'],contract['providerMonthlyRequests'])
 fixed=contract['fixedSatang'];per=contract['perRequestSatang']
 with sqlite3.connect(db,timeout=10,isolation_level=None) as conn:
  conn.execute('CREATE TABLE IF NOT EXISTS attempts (day TEXT NOT NULL,module TEXT NOT NULL,unit_satang INTEGER NOT NULL CHECK(unit_satang>=0))')
  conn.execute('BEGIN IMMEDIATE')
  try:
   n,spent=conn.execute('SELECT COUNT(*),COALESCE(SUM(unit_satang),0) FROM attempts WHERE substr(day,1,7)=?',(month,)).fetchone()
   daily=conn.execute('SELECT COUNT(*) FROM attempts WHERE day=?',(today,)).fetchone()[0]
   group=conn.execute('SELECT COUNT(*) FROM attempts WHERE substr(day,1,7)=? AND module=?',(month,module)).fetchone()[0]
   ranking_used=conn.execute("SELECT COUNT(*) FROM attempts WHERE substr(day,1,7)=? AND module='ranking'",(month,)).fetchone()[0]
   ranking_reserved=max(0,policy['allocations']['ranking']-ranking_used) if module!='ranking' else 0
   if n>=cap:result='monthly_limit'
   elif daily>=policy['dailyRequests']:result='daily_limit'
   elif group>=policy['allocations'][module]:result='module_limit'
   elif fixed+spent+per>policy['monthlyBudgetSatang']:result='budget_limit'
   # Priority must also be enforced at reservation time, not just when
   # sorting the queue. Preserve unused primary weekly ranking slots
   # even when callers arrive out of order or a cheap plan has fewer calls.
   elif n+1+ranking_reserved>cap:result='ranking_quota_protected'
   elif fixed+spent+per*(1+ranking_reserved)>policy['monthlyBudgetSatang']:result='ranking_budget_protected'
   else:
    conn.execute('INSERT INTO attempts(day,module,unit_satang) VALUES(?,?,?)',(today,module,per))
    result='reserved'
   conn.commit()
   return result
  except BaseException:
   conn.rollback()
   raise

def plan(jobs,now,policy=POLICY):
 """Read-only queue ordered by module; skip successful cached observations.
 lastSuccessAt must be tied to the exact resource by the future collector.
 """
 if now.tzinfo is None:raise ValueError('Timezone required')
 ready=[];seen=set()
 for j in jobs:
  module=j.get('module');resource=j.get('resource')
  if module not in policy['priority'] or not isinstance(resource,str) or not resource or (module=='reserve' and j.get('urgent') is not True):continue
  ident=(module,resource)
  # Only a valid, nonfuture last-success observation proves cache freshness.
  ttl=policy['cacheDays'].get(module,0);last=j.get('lastSuccessAt')
  try:
   stamp=dt.datetime.fromisoformat(last.replace('Z','+00:00'))
   if stamp.tzinfo and dt.timedelta(0)<=now-stamp<dt.timedelta(days=ttl):continue
  except (ValueError,TypeError,AttributeError,OverflowError):pass
  if ident in seen:continue
  seen.add(ident);ready.append(j)
 return sorted(ready,key=lambda j:policy['priority'].index(j['module']))

def self_test():
 assert sum(POLICY['allocations'].values())==100
 assert POLICY['mode']=='free'
 cfg=dict(POLICY,mode='ultra_saver')
 now=dt.datetime(2026,12,7,10,tzinfo=TZ)
 c={'enabled':True,'productionAuthorized':True,'billingConfirmed':True,'billingPeriod':'utc_calendar_month','startsAt':'2026-12-01T00:00:00Z','expiresAt':'2027-02-01T00:00:00Z','fixedSatang':10000,'perRequestSatang':100,'providerMonthlyRequests':100}
 with tempfile.TemporaryDirectory() as tmp:
  db=pathlib.Path(tmp)/'ledger.sqlite'
  assert reserve(db,c,'ranking',now)=='free_mode' and not db.exists()
  assert reserve(db,dict(c,productionAuthorized=False),'ranking',now,cfg)=='contract_unconfirmed'
  assert reserve(db,dict(c,fixedSatang=50000),'ranking',now,cfg)=='budget_limit'
  assert reserve(db,c,'reserve',now,cfg)=='reserve_restricted'
  for _ in range(5):assert reserve(db,c,'ranking',now,cfg)=='reserved'
  assert reserve(db,c,'ranking_retry',now,cfg)=='daily_limit'
  later=now+dt.timedelta(days=1)
  assert reserve(db,c,'ranking',later,cfg)=='module_limit'
  assert reserve(db,dict(c,providerMonthlyRequests=5),'ranking_retry',later,cfg)=='monthly_limit'
  assert reserve(db,c,'ranking_retry',later,cfg)=='reserved'
  assert reserve(db,c,'ranking',dt.datetime(2027,1,1,tzinfo=TZ),cfg)=='reserved'
  assert reserve(db,c,'ranking',dt.datetime(2027,2,1,tzinfo=TZ),cfg)=='contract_unconfirmed'
 with tempfile.TemporaryDirectory() as tmp:
  db=pathlib.Path(tmp)/'priority.sqlite'
  low=dict(c,providerMonthlyRequests=5)
  assert reserve(db,low,'player_profile',now,cfg)=='ranking_quota_protected'
  assert reserve(db,low,'ranking_retry',now,cfg)=='ranking_quota_protected'
  assert reserve(db,low,'reserve',now,cfg,urgent=True)=='ranking_quota_protected'
  assert reserve(db,low,'ranking',now,cfg)=='reserved'
  assert reserve(db,low,'player_profile',now,cfg)=='ranking_quota_protected'
  affordable=dict(c,fixedSatang=49500,perRequestSatang=100)
  db=pathlib.Path(tmp)/'money.sqlite'
  assert reserve(db,affordable,'player_profile',now,cfg)=='ranking_budget_protected'
  assert reserve(db,affordable,'ranking',now,cfg)=='reserved'
  assert reserve(db,affordable,'pair_profile',now,cfg)=='ranking_budget_protected'
  # A 6-call quote leaves one optional slot beyond five primary ranking slots.
  small=dict(c,providerMonthlyRequests=6)
  db=pathlib.Path(tmp)/'small.sqlite'
  assert reserve(db,small,'player_profile',now,cfg)=='reserved'
  assert reserve(db,small,'player_profile',now,cfg)=='ranking_quota_protected'
 jobs=[{'module':'history','resource':'h'},{'module':'ranking','resource':'r'},{'module':'ranking','resource':'r'},{'module':'player_profile','resource':'p','lastSuccessAt':'2026-12-06T00:00:00Z'},{'module':'pair_profile','resource':'q','lastSuccessAt':'2026-12-08T00:00:00Z'},{'module':'reserve','resource':'x'}]
 assert [j['resource'] for j in plan(jobs,now)]==['r','q','h']
 print('PASS: free default, licensed contract gate, budget, quota, cache priority and atomic reservation tests')

if __name__=='__main__':self_test()
