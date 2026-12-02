"""Offline tests: budgets, unknown values, bounded hourly history, no raw probe publication."""
import datetime as dt
import pathlib
import runpy
import tempfile
import json
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/report-odds-monitoring.py'))
now=dt.datetime(2026,11,27,12,45,tzinfo=dt.timezone.utc)
ledger={'slots':{'2026-11-27T12':['football','tennis'],'2026-11-26T12':['football'],'2026-11-27T13':['tennis']}}
assert M['count_slots'](ledger,now,'movi')==(2,3)
assert M['count_slots']({'slots':{'2026-11-27T12':3}},now,'football')==(3,3)
assert M['count_slots'](None,now,'football')==(None,None)
assert M['count_slots']({'slots':{'2026-11-27T12':True}},now,'football')==(None,None)
assert M['quota_row']('MoviOdds',ledger,now,'movi',120,4000)['remainingInternalMonth']==3997
health={'date':'2026-11-27','generatedAt':now.isoformat(),'sports':{'football':{'matches':10,'markets':{'moneyline':{'matchesWithFreshPrices':5,'matchesWithRecordedPrices':8,'matchesWithFreshNamedBookmaker':4}}}}}
point=M['snapshot'](health,[],now)
assert point['sports']['football']['markets']['moneyline']['fresh']==5
assert point['sports']['tennis']['matches'] is None
assert M['snapshot']({**health,'generatedAt':(now-dt.timedelta(hours=2)).isoformat()},[],now) is None
assert len(M['retain']({'points':[point]},point,now))==1
assert M['retain']({'points':[{'observedAt':(now-dt.timedelta(days=32)).isoformat()}]},None,now)==[]
with tempfile.TemporaryDirectory() as temp:
 root=pathlib.Path(temp)
 M['save'](root/'data/free-odds-quota.json',ledger)
 M['save'](root/'data/api-football-last-attempt.json',{'secret':'DO_NOT_PUBLISH','results':999})
 M['save'](root/'dist/odds-history/update-health.json',health)
 for path in ['dist/sports-daily/football/2026-11-27.json.gz','dist/odds-history/football/2026-11-27.json.gz']:
  p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'test')
 result=M['build'](root,now)
 assert result['quotas'][0]['reservedUtcDay']==2
 assert result['quotas'][1]['reservedUtcDay'] is None
 assert result['points'][0]['sports']['football']['matches']==10
 assert 'DO_NOT_PUBLISH' not in json.dumps(result) and 'results' not in result
 assert len(M['build'](root,now)['points'])==1
print('PASS: offline quota accounting, UTC boundaries, unknown inputs, hourly retention and safe public aggregate output.')

movi={'enabled':True,'status':'attempted','attemptedAt':now.isoformat(),'sports':{
 'tennis':{'status':'ok','sourceMatches':12,'matched':10,'newRecords':48,'unmatched':2,'supplementalMatches':1,'secret':'HIDE'},
 'football':{'status':'failed','httpStatus':429,'detail':'HIDE','stage':'download'}}}
private={'mode':'private_probe','status':'ok','attemptedAt':now.isoformat(),'requests':1,'results':1234}
rows=M['efficiency_reports'](movi,private,now)
assert len(rows)==2
tennis=next(r for r in rows if r['sport']=='tennis')
assert tennis['matchedPerRequest']==10 and tennis['newRecordsPerRequest']==48
failed=next(r for r in rows if r['sport']=='football')
assert failed['requests']==1 and failed['matched'] is None and failed['httpStatus']==429
assert 'HIDE' not in json.dumps(rows) and '1234' not in json.dumps(rows)
approved={'mode':'approved_supplement','status':'ok','attemptedAt':now.isoformat(),'requests':3,'counts':{'sourceFixtures':15,'matched':9,'newRecords':60,'unmatched':6}}
r=M['efficiency_reports'](None,approved,now)[0]
assert r['matchedPerRequest']==3 and r['newRecordsPerRequest']==20
assert r['basis']=='page_match_occurrences'
r=M['efficiency_reports'](None,{**approved,'status':'stopped'},now)[0]
assert r['requests']==3 and r['matchedPerRequest'] is None
assert M['efficiency_reports']({**movi,'attemptedAt':(now+dt.timedelta(hours=1)).isoformat()},None,now)==[]
print('PASS: approved collector efficiency, failed/partial attempts unknown, private probe and raw fields excluded.')


# New monitoring fields are additive; legacy points must remain unknown, not zero.
assert M['inplay_snapshot'](None) is None
assert M['inplay_snapshot']({'archivePresent':False,'freshLiveFixtureMatches':5,'freshLiveFixturesWithInplayOdds':4})['freshLiveFixturesWithInplayOdds'] is None
assert M['inplay_snapshot']({'archivePresent':True,'freshLiveFixtureMatches':5,'freshLiveFixturesWithInplayOdds':6})['freshLiveFixturesWithInplayOdds'] is None
assert M['inplay_snapshot']({'archivePresent':True,'freshLiveFixtureMatches':5,'freshLiveFixturesWithInplayOdds':4})['freshLiveFixturesWithInplayOdds']==4
v={'comparableMatches':10,'missingBefore':4,'staleBefore':3,'missingAfter':2,'staleAfter':1,'missingToFresh':2,'staleToFresh':2,'freshToGap':0,'secret':'HIDE'}
fallback={'recoveryMeasuredAt':now.isoformat(),'activeWinnerRecovery':{'football':v,'tennis':{**v,'missingToFresh':5},'basketball':{**v,'missingBefore':True}},'errors':['HIDE']}
r=M['recovery_snapshot'](fallback,now)
assert list(r['sports'])==['football'] and r['sports']['football']['missingToFresh']==2
assert 'HIDE' not in json.dumps(r)
assert M['recovery_snapshot'](fallback,now+dt.timedelta(minutes=61)) is None
assert M['recovery_snapshot'](fallback,now-dt.timedelta(seconds=1)) is None
with tempfile.TemporaryDirectory() as temp:
 root=pathlib.Path(temp)
 h={**health,'sports':{'football':{**health['sports']['football'],'inplay':{'archivePresent':True,'freshLiveFixtureMatches':5,'freshLiveFixturesWithInplayOdds':4}}}}
 M['save'](root/'dist/odds-history/update-health.json',h)
 M['save'](root/'dist/sports-daily/fallback-odds-health.json',fallback)
 for path in ['dist/sports-daily/football/2026-11-27.json.gz','dist/odds-history/football/2026-11-27.json.gz']:
  p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'test')
 r=M['build'](root,now)['points'][0]
 assert r['sports']['football']['inplay']['freshLiveFixturesWithInplayOdds']==4
 assert r['fallbackRecovery']['sports']['football']['staleToFresh']==2
 assert 'HIDE' not in json.dumps(r)
print('PASS: hourly In-Play and fallback recovery aggregates, bounded timestamps, legacy compatibility and safe publication.')

# Complete quote coverage survives hourly snapshots without inventing legacy values.
def complete_snapshot(n, market='moneyline', total=10, fresh=8, named=8):
    h={**health,'sports':{'football':{'matches':total,'markets':{market:{
       'matchesWithFreshPrices':fresh,'matchesWithRecordedPrices':total,
       'matchesWithFreshNamedBookmaker':named,'matchesWithCompleteFreshPrices':n}}}}}
    return M['snapshot'](h,[],now)['sports']['football']['markets'][market]
assert point['sports']['football']['markets']['moneyline']['completeFresh'] is None
assert complete_snapshot(8)['completeFreshCoveragePct']==80.0
assert complete_snapshot(8)['completeFreshCoverageStatus']=='meets_target'
assert complete_snapshot(7)['completeFreshCoverageStatus']=='below_target'
assert complete_snapshot(0)['completeFreshCoveragePct']==0.0
for invalid in (None,True,-1,9,1.5):
    assert complete_snapshot(invalid)['completeFreshCoveragePct'] is None
assert complete_snapshot(8,named=7)['completeFresh'] is None
assert complete_snapshot(8,fresh=7)['completeFresh'] is None
assert complete_snapshot(0,total=0,fresh=0,named=0)['completeFreshCoveragePct'] is None
assert complete_snapshot(8,market='correctScore')['completeFresh'] is None
assert complete_snapshot(8,named=None)['completeFresh'] is None
print('PASS: complete quote coverage retention, invalid evidence and legacy unknown values.')

# Status history reconciles with the primary-market headline.
def group(n,c):return {'matches':n,'completeFreshMatches':c,'secret':'HIDE'}
status={'market':'1x2','allFixtures':group(10,5),'activeFixtures':group(6,2),'byStatus':{'scheduled':group(4,2),'live':group(2,0),'completed':group(4,3)}}
p=M['primary_status_snapshot'](status,'1x2',10,5)
assert p['activeFixtures']['coveragePct']==33.33 and p['allFixtures']['coveragePct']==50
assert 'HIDE' not in json.dumps(p)
assert M['primary_status_snapshot'](None,'1x2',10,5) is None
for bad in ({**status,'market':'moneyline'},{**status,'activeFixtures':group(7,2)},{**status,'byStatus':{'scheduled':group(10,5)}},{**status,'byStatus':{**status['byStatus'],'fake':group(0,0)}},{**status,'allFixtures':group(10,True)}):
 assert M['primary_status_snapshot'](bad,'1x2',10,5) is None
assert M['primary_status_snapshot'](status,'1x2',10,None) is None
empty={'market':'moneyline','allFixtures':group(0,0),'activeFixtures':group(0,0),'byStatus':{}}
assert M['primary_status_snapshot'](empty,'moneyline',0,0)['allFixtures']['coveragePct'] is None
h={**health,'sports':{'football':{'matches':10,'markets':{'1x2':{'matchesWithFreshPrices':6,'matchesWithRecordedPrices':9,'matchesWithFreshNamedBookmaker':5,'matchesWithCompleteFreshPrices':5}},'primaryCoverageAudit':status}}}
assert M['snapshot'](h,[],now)['sports']['football']['primaryCoverageAudit']==p
assert 'primaryCoverageAudit' not in M['snapshot'](health,[],now)['sports']['football']
assert M['collector_freshness']([{'observedAt':(now-dt.timedelta(minutes=60)).isoformat()}],now)[0]['attemptFreshness']=='recent'
assert M['collector_freshness']([{'observedAt':(now-dt.timedelta(minutes=61)).isoformat()}],now)[0]['attemptFreshness']=='stale'
assert M['collector_freshness']([{'observedAt':(now+dt.timedelta(seconds=1)).isoformat()}],now)==[]
print('PASS: status history reconciliation, zero/legacy unknowns, safe aggregate retention and collector attempt ages.')

# New goal history is additive; historical points remain unmodified.
assert 'primaryCoverageGoal' not in M['snapshot'](h,[],now)['sports']['football']
goal={'targetPct':80,'market':'1x2','fixturePresent':True,'archivePresent':True}
hf={**h,'sports':{'football':{**h['sports']['football'],'primaryCoverageGoal':goal}}}
g=M['snapshot'](hf,[],now)['sports']['football']['primaryCoverageGoal']
assert g['allFixtures']['requiredFreshMatches']==8 and g['allFixtures']['shortfallMatches']==3
assert g['activeFixtures']['requiredFreshMatches']==5 and g['activeFixtures']['shortfallMatches']==3
for invalid in ({**goal,'targetPct':90},{**goal,'archivePresent':False},{**goal,'fixturePresent':False}):
 hx={**h,'sports':{'football':{**h['sports']['football'],'primaryCoverageGoal':invalid}}}
 assert 'primaryCoverageGoal' not in M['snapshot'](hx,[],now)['sports']['football']
print('PASS: project goal monitoring history, validated partitions and legacy compatibility.')

# Isolated quota reservations appear in monitoring before the final rebase.
import os
from unittest.mock import patch
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);data=root/'data';runtime=root/'runner'
 local={'slots':{'2026-11-27T11':['football']}}
 remote={'slots':{**local['slots'],'2026-11-27T12':['football','tennis']}}
 M['save'](data/'free-odds-quota.json',local)
 path=runtime/'rallybook-free-odds-ticket-ledger.json'
 snap={'run':'123','attempt':'2','ledger':remote}
 with patch.dict(os.environ,{'GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'2','RUNNER_TEMP':str(runtime)}):
  assert M['movi_monitor_ledger'](data,now)==local
  M['save'](path,snap)
  assert M['build'](root,now)['quotas'][0]['reservedUtcDay']==3
  assert M['load'](data/'free-odds-quota.json')==local
  M['save'](path,{**snap,'attempt':'1'})
  assert M['movi_monitor_ledger'](data,now)==local
  M['save'](path,{**snap,'ledger':{'slots':{'2026-11-27T12':['tennis']}}})
  assert M['movi_monitor_ledger'](data,now) is None
  M['save'](path,{**snap,'ledger':{'slots':{'2026-11-27T12':['football','football']}}})
  assert M['movi_monitor_ledger'](data,now) is None
  path.write_text('bad json')
  assert M['movi_monitor_ledger'](data,now) is None
print('PASS: same-run isolated quota snapshot, unchanged local ledger, invalid and stale snapshot guards.')

# New failure metadata must not masquerade as a fresh successful collection.
prior={**movi,'attemptedAt':(now-dt.timedelta(hours=4)).isoformat(),
       'latestSkippedAt':(now-dt.timedelta(minutes=3)).isoformat(),
       'latestSkipReason':'collector_CalledProcessError','latestFailureStage':'reserve',
       'latestFailureExitCode':75,'rawError':'DO_NOT_PUBLISH'}
failure=M['movi_latest_failure'](prior,now)
assert failure['category']=='stale_main_or_policy_changed' and failure['ageMinutes']==3
assert M['movi_latest_failure']({**prior,'latestFailureExitCode':76},now)['category']=='reservation_push_unconfirmed'
assert M['movi_latest_failure']({**prior,'latestSkippedAt':prior['attemptedAt']},now) is None
assert M['movi_latest_failure']({**prior,'latestSkippedAt':(now+dt.timedelta(seconds=1)).isoformat()},now) is None
assert M['movi_latest_failure']({**prior,'latestSkipReason':'no_reserved_slot'},now) is None
assert 'DO_NOT_PUBLISH' not in json.dumps(failure)
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)
 M['save'](root/'data/free-odds-last-attempt.json',prior)
 result=M['build'](root,now)
 assert result['latestCollectorFailure']==failure
 assert all(x['attemptFreshness']=='stale' for x in result['efficiency'])
 assert 'DO_NOT_PUBLISH' not in json.dumps(result)
print('PASS: separate newer collector failure, historical success timestamps and safe aggregate output.')
