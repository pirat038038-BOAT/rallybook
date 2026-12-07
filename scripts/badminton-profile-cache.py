"""Synthetic-only profile response cache/history and aggregate savings preview.

No network, production import, real records, or public output. The future
licensed collector needs separate authorization, retention and deployment.
"""
import datetime as dt,pathlib,runpy,sqlite3
from contextlib import closing
HERE=pathlib.Path(__file__).resolve().parent
R=runpy.run_path(str(HERE/'badminton-profile-recovery-plan.py'))
S=R['S'];B=R['B'];N=S['S']
MODULES=('player_profile','pair_profile')
DDL="""
CREATE TABLE IF NOT EXISTS profile_check (
 module TEXT NOT NULL CHECK(module IN ('player_profile','pair_profile')),
 provider_id TEXT NOT NULL,
 checked_at TEXT NOT NULL,
 outcome TEXT NOT NULL CHECK(outcome IN ('success','failed')),
 available_fields INTEGER,
 PRIMARY KEY(module,provider_id,checked_at),
 CHECK((outcome='success' AND available_fields BETWEEN 0 AND 4 AND available_fields IS NOT NULL)
 OR (outcome='failed' AND available_fields IS NULL)));
"""
def initialize(conn):
 conn.executescript(DDL)

def utc(value):
 if not isinstance(value,dt.datetime) or value.tzinfo is None or value.utcoffset() is None:raise ValueError('Timezone required')
 return value.astimezone(dt.timezone.utc)

def record(conn,module,provider_id,checked_at,*,payload=None,failed=False,synthetic=False):
 if synthetic is not True:raise PermissionError('Production cache persistence not implemented')
 if module not in MODULES:raise ValueError('Unknown module')
 N['identifier'](provider_id)
 stamp=utc(checked_at).isoformat(timespec='microseconds')
 if failed:
  if payload is not None:raise ValueError('Failure cannot contain a profile')
  outcome='failed';available=None
 else:
  p=N['normalize_profile'](payload,provider_id)['competitor']
  members=p['members'] or []
  if module=='player_profile' and len(members)>1:raise ValueError('Player response is a pair')
  if module=='player_profile' and members and members[0]['sportradarId']!=provider_id:raise ValueError('Player response identity mismatch')
  if module=='pair_profile' and len(members)==1:raise ValueError('Incomplete pair membership structure')
  available=sum(p[k] is not None for k in ('abbreviation','country','countryCode'))
  if module=='player_profile':available+=int(p['birthDate'] is not None)
  else:available+=int(len(members)==2)
  outcome='success'
 with conn:
  conn.execute('BEGIN IMMEDIATE')
  old=conn.execute('SELECT outcome,available_fields FROM profile_check WHERE module=? AND provider_id=? AND checked_at=?',(module,provider_id,stamp)).fetchone()
  if old is not None:
   if old!=(outcome,available):raise ValueError('Conflicting check metadata')
   return False
  conn.execute('INSERT INTO profile_check VALUES(?,?,?,?,?)',(module,provider_id,stamp,outcome,available))
 return True

def cache_snapshot(conn,now,policy=None):
 policy=B['POLICY'] if policy is None else policy
 now=utc(now)
 stamps={}
 for module,ident,stamp in conn.execute("SELECT module,provider_id,MAX(checked_at) FROM profile_check WHERE outcome='success' AND checked_at<=? GROUP BY module,provider_id",(now.isoformat(timespec='microseconds'),)):
  observed=dt.datetime.fromisoformat(stamp)
  if dt.timedelta(0)<=now-observed<dt.timedelta(days=policy['cacheDays'][module]):
   stamps[(module,ident)]=stamp
 return stamps

def prune(conn,now,*,retention_days,synthetic=False):
 if synthetic is not True:raise PermissionError('Production retention not implemented')
 N['integer'](retention_days,0,365)
 cutoff=utc(now)-dt.timedelta(days=retention_days)
 with conn:
  return conn.execute('DELETE FROM profile_check WHERE checked_at<?',(cutoff.isoformat(timespec='microseconds'),)).rowcount

def report(conn,year,week,now,**kwargs):
 """Counts only; cache avoidance is hypothetical relative to one request
 per selected identity. Conflicts and budget deferrals are separate,
 never labeled as successful enrichment or cash savings.
 """
 if 'cache' in kwargs:raise ValueError('Use cache history')
 p=R['preview'](conn,year,week,now,cache=cache_snapshot(conn,now,kwargs.get('policy')),**kwargs)
 total=p['selectedIdentities'];avoided=p['complete']+p['cacheDeferred']
 reasons={}
 for j in p['deferred']:reasons[j['reason']]=reasons.get(j['reason'],0)+1
 return {'scope':'offline_estimate_not_actual_savings','year':year,'week':week,'state':p['state'],
  'selected':total,'completeFromRanking':p['complete'],'cacheDeferred':p['cacheDeferred'],
  'conflicts':p['conflicts'],'eligibleAfterCache':p['eligibleAfterCache'],
  'plannedRequests':len(p['planned']),'blockedOrDeferred':len(p['deferred']),
  'deferredReasons':reasons,'potentialAvoidedRequests':avoided,
  'potentialAvoidedPct':round(100*avoided/total,2) if total else None,
  'estimatedIncrementalSatang':p['estimatedIncrementalSatang']}

def self_test():
 now=dt.datetime(2026,12,7,3,tzinfo=dt.timezone.utc)
 def person(n):return {'id':f'sr:competitor:{n}','name':f'Synthetic {n}'}
 def row(n):
  p=person(n)
  if n==3:p.update(abbreviation='SYN',country='Test',country_code='TST',date_of_birth='2000-01-01')
  return {'rank':n,'points':100,'competitor':p}
 doc={'rankings':[{'name':'bwf_men_singles_world_ranking','gender':'men','type_id':1,'year':2026,'week':48,'competitor_rankings':[row(1),row(2),row(3)]}]}
 with closing(sqlite3.connect(':memory:')) as conn:
  S['initialize'](conn);initialize(conn);S['store'](conn,doc,now,synthetic=True)
  key='sr:competitor:1';past=now-dt.timedelta(days=1)
  try:record(conn,'player_profile',key,past,payload={'competitor':person(1)})
  except PermissionError:pass
  else:raise AssertionError('Production write accepted')
  assert record(conn,'player_profile',key,past,payload={'competitor':person(1)},synthetic=True)
  assert not record(conn,'player_profile',key,past,payload={'competitor':person(1)},synthetic=True)
  assert record(conn,'player_profile',key,now,failed=True,synthetic=True)
  assert record(conn,'player_profile','sr:competitor:2',now-dt.timedelta(days=90),payload={'competitor':person(2)},synthetic=True)
  assert record(conn,'player_profile','sr:competitor:2',now+dt.timedelta(seconds=1),payload={'competitor':person(2)},synthetic=True)
  assert set(cache_snapshot(conn,now))=={('player_profile',key)}
  a=report(conn,2026,48,now)
  assert a['selected']==3 and a['completeFromRanking']==1 and a['cacheDeferred']==1
  assert a['potentialAvoidedRequests']==2 and a['potentialAvoidedPct']==66.67
  assert a['plannedRequests']==0 and a['blockedOrDeferred']==1 and a['deferredReasons']=={'free_mode':1}
  assert a['estimatedIncrementalSatang'] is None
  assert report(conn,2026,47,now)['potentialAvoidedPct'] is None
  assert prune(conn,now,retention_days=30,synthetic=True)==1
  assert conn.execute('SELECT COUNT(*) FROM profile_check').fetchone()==(3,)
  try:record(conn,'player_profile',key,past,payload={'competitor':person(2)},synthetic=True)
  except ValueError:pass
  else:raise AssertionError('Wrong profile accepted')
 print('PASS: synthetic cache history, successful incomplete response TTL, failure/future exclusion, retention and aggregate savings preview')
if __name__=='__main__':self_test()
