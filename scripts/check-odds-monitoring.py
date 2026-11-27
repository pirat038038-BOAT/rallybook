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
