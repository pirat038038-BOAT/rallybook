"""Offline tests: no network, no real keys or costs."""
import datetime as dt, pathlib,runpy,tempfile,os
from collections import defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
now=dt.datetime(2026,12,1,0,tzinfo=dt.timezone.utc);ledger={'slots':{}}
for i in range(31*24):
 t=now+dt.timedelta(hours=i)
 assert set(M['reserve_slots'](ledger,t))=={'football','basketball','volleyball','badminton'}
 assert M['reserve_slots'](ledger,t)==[]
assert sum(len(v) for v in ledger['slots'].values())==2976
assert 'tennis' not in M['SPORTS']
assert M['reserve_slots'](ledger,now+dt.timedelta(days=31))
# A budget exhausted by other reserved slots cannot be exceeded.
limit={'slots':{'2026-12-other':['x']*4000}}
assert M['reserve_slots'](limit,now)==[]
assert not M['reserve_slots']({'slots':{'2026-12-01-other':['x']*96}},now)
row={'id':'m1','a':'Team B','b':'Team A','start':'2026-12-01T12:00:00Z','competition':'Test League'}
match={'id':'source-id','home':'Team A','away':'Team B','kickoff_utc':'2026-12-01T12:00:00Z','league':'Test League'}
idx=defaultdict(list);idx[M['identity'](row['a'],row['b'],row['start'])]=[row]
assert M['bind'](match,idx)==row
assert M['bind']({**match,'league':'Different League'},idx) is None
assert M['bind']({**match,'kickoff_utc':'2026-12-01T12:01:00Z'},idx) is None
base={'fixture_id':'source-id','phase':'prematch','ts':'2026-12-01T00:00:00Z','odds_dec':1.9,'suspended':False}
stamp=now+dt.timedelta(minutes=2)
def q(name,**extra):return M['market_row']({**base,'group_name':name,**extra},match,row,'football',stamp)
h=q('Asian Handicap',side='H',handicap='-1.5');a=q('Asian Handicap',side='A',handicap='+1.5')
assert h['selection']=='B' and a['selection']=='A' and h['line']==a['line']==1.5
assert q('Goal Line',side='O',line='2.5')['selection']=='Over'
assert q('Full Time Result',label='Team A')['selection']=='B'
assert q('Full Time Result',n2='X')['selection']=='X'
assert q('Double Chance',label='1X')['selection']=='X2'
assert q('Correct Score',label='1-0')['selection']=='0:1'
assert q('Full Time Result',label='Team A',suspended=True) is None
assert q('Full Time Result',label='Team A',fixture_id='wrong') is None
assert q('Full Time Result',label='Team A',ts='12:00') is None
assert q('1st Half Asian Handicap',side='H',handicap='-0.5') is None
assert q('Asian Handicap',side='H',handicap=None,line='To Win') is None
assert M['complete_market_counts']([h],{'m1'})=={}
assert M['complete_market_counts']([h,a],{'m1'})=={'handicap':1}
assert M['complete_market_counts']([h,{**a,'checkedAt':'2026-12-01T00:03:00Z'}],{'m1'})=={}
assert M['complete_market_counts']([h,a,{**a,'price':2.4}],{'m1'})=={}
with tempfile.TemporaryDirectory() as t:
 dist=pathlib.Path(t)
 M['save'](dist/'sports-daily/football/2026-12-01.json.gz',{'matches':[row]})
 payload={'matches':[{**match,'quotes':[{**base,'group_name':'Full Time Result','label':'Team A'}]}]}
 result=M['import_board'](payload,'football',stamp,dist);assert result['matched']==1 and result['newRecords']==1
 assert M['import_board'](payload,'football',stamp,dist).get('newRecords',0)==0
 records=M['read'](dist/'odds-history/football/2026-12-01.json.gz',{})['records']
 assert len(records)==1 and records[0]['quotedAt']!=records[0]['checkedAt'] and records[0]['provider']=='MoviOdds'
 report={'date':'2026-12-01','sports':{'football':{'matches':1,'markets':{'1x2':{'matchesWithRecordedPrices':1,'matchesWithFreshPrices':1}}}}}
 c=M['coverage'](report,dist)['football']
 assert c['marketCoverage']['1x2']['coveragePct']==100 and c['marketCoverage']['1x2']['completeCoveragePct']==0 and c['targetMet'] is False
for name in ['free-odds-supplement.py','run-github-refresh.py','publish-github-data.py']:
 p=ROOT/'scripts'/name;compile(p.read_text(),str(p),'exec')
print('PASS: 31-day free quota, duplicate hour, caps, exact event binding, signed handicap, separate phases, archive idempotence and strict market coverage.')
