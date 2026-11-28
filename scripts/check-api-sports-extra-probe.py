"""Offline checks for private capability probes. No real API calls or credentials."""
import datetime as dt,os,pathlib,runpy
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/api-sports-extra-probe.py'))
stamp=dt.datetime(2026,11,28,1,tzinfo=dt.timezone.utc)
ledger={'days':{}}
assert M['plan'](ledger,stamp,[])==[]
assert M['plan'](ledger,stamp,['basketball'])==['basketball']
assert M['plan'](ledger,stamp,['basketball','volleyball'])==['volleyball']
assert M['plan'](ledger,stamp,['basketball','volleyball'])==[]
assert ledger['days']['2026-11-28']=={'basketball':2,'volleyball':2}
assert M['plan'](ledger,stamp+dt.timedelta(days=1),['volleyball'])==['volleyball']
with patch.dict(os.environ,{},clear=True):
 assert M['active']()==[]
with patch.dict(os.environ,{'API_SPORTS_FREE_KEY':'offline-test','API_BASKETBALL_FREE_PROBE_APPROVED':'yes'},clear=True):
 assert M['active']()==['basketball']
assert M['upcoming_game']([{'id':1,'status':{'short':'FT'}},{'id':2,'status':{'short':'NS'}}])==2
assert M['upcoming_game']([{'id':True,'status':{'short':'NS'}},{'id':3,'status':None}]) is None
shape=M['odds_shape']([{'bookmakers':[{'name':'private','bets':[{'values':[{'odd':'2.0'}]}]}],'update':'2026-11-28'},{}])
assert shape=={'oddsEntries':2,'entriesWithBookmakers':1,'entriesWithSourceUpdateField':1}
g=M['collect_one'].__globals__
with patch.dict(g,{'fetch':lambda *a: []}):
 assert M['collect_one']('volleyball',stamp)['status']=='no_upcoming_game'
def fake_fetch(sport,path,params,report,day):
 report['requests']+=1
 return [{'id':2,'status':{'short':'NS'}}] if path=='/games' else [{'bookmakers':[{}]}]
with patch.dict(g,{'fetch':fake_fetch}):
 r=M['collect_one']('basketball',stamp)
 assert r['status']=='ok' and r['requests']==2 and r['entriesWithSourceUpdateField']==0
 assert 'bookmakers' not in r and 'gameId' not in r
for name in ('api-sports-extra-probe.py','run-github-refresh.py'):
 p=ROOT/'scripts'/name;compile(p.read_text(),str(p),'exec')
print('PASS: daily quota, explicit opt-in, upcoming-game selection, sanitized private metadata, no real network calls.')
