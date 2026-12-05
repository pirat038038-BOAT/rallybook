"""Offline API-Football tests: no network and no real keys."""
import datetime as dt,pathlib,runpy,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/api-football-supplement.py'))
t=dt.datetime(2026,12,1,0,tzinfo=dt.timezone.utc)
ledger={}
assert M['plan_slots'](ledger,t,False)==1
assert M['plan_slots'](ledger,t,False)==0
assert M['plan_slots'](ledger,t+dt.timedelta(hours=1),False)==0
assert M['plan_slots'](ledger,t+dt.timedelta(days=1),False)==1
ledger={}
for h in range(24):
 stamp=t+dt.timedelta(hours=h)
 assert M['plan_slots'](ledger,stamp,True)==3
 assert M['plan_slots'](ledger,stamp,True)==0
assert sum(ledger['slots'].values())==72
assert M['plan_slots']({'slots':{'2026-12-01-other':89}},t,True)==1
assert M['plan_slots']({'slots':{'2026-12-01-other':90}},t,True)==0
source={'id':'123','home':'Team A','away':'Team B','league':'League','leagueId':'1','kickoff_utc':'2026-12-01T12:00:00+00:00'}
row={'id':'canonical','a':'Team B','b':'Team A','competition':'League','start':source['kickoff_utc'],'date':'2026-12-01'}
fixture={'fixture':{'id':123,'date':source['kickoff_utc']},'teams':{'home':{'name':'Team A'},'away':{'name':'Team B'}},'league':{'id':1,'name':'League'}}
assert M['source_fixture'](fixture)==source
bets=[{'id':1,'name':'Match Winner','values':[{'value':v,'odd':'2.0'} for v in ('Home','Draw','Away')]},{'id':2,'name':'Asian Handicap','values':[{'value':'Home -1.5','odd':'1.9'},{'value':'Away +1.5','odd':'1.9'}]},{'id':3,'name':'Goals Over/Under','values':[{'value':'Over 2.5','odd':'1.9'},{'value':'Under 2.5','odd':'1.9'}]},{'id':4,'name':'Double Chance','values':[{'value':'Home/Draw','odd':'1.3'}]}]
item={'fixture':fixture['fixture'],'league':fixture['league'],'update':t.isoformat(),'bookmakers':[{'name':'Example Book','bets':bets}]}
payload={'response':[item]}
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);p=d/'sports-daily/football/2026-12-01.json.gz';M['save'](p,{'matches':[row]});before=p.read_bytes()
 res=M['import_page'](payload,[source],[row],t+dt.timedelta(minutes=2),d)
 assert res['matched']==1 and res['newRecords']==8,res
 archive=d/'odds-history/football/2026-12-01.json.gz';data=M['read'](archive,{})['records']
 assert all(r['provider']=='API-Football' and r['bookmaker']=='Example Book' and r['quotedAt'] is None and r['checkedAt']==t.isoformat() for r in data)
 assert {r['line'] for r in data if r['market']=='handicap'}=={1.5}
 assert any(r['market']=='doubleChance' and r['selection']=='X2' for r in data)
 old=archive.read_bytes()
 assert M['import_page'](payload,[source],[row],t+dt.timedelta(minutes=3),d).get('newRecords',0)==0
 assert archive.read_bytes()==old and p.read_bytes()==before
 assert M['import_page'](payload,[source,{**source,'id':'456'}],[row],t,d).get('matched',0)==0
 assert M['import_page'](payload,[source],[{**row,'competition':'Wrong League'}],t,d).get('matched',0)==0
 assert archive.read_bytes()==old and p.read_bytes()==before
print('PASS: private probe quota, 72/day schedule, hard 90 cap, exact identity, orientation, bookmaker, provider timestamps and byte-preserved primary data')

# Quote recognition is exercised through the actual API normalizer and the
# public-archive reader. Private probe mode never invokes import_page.
bridge=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))['football_market_quotes']
outrow=dict(row)
bridge([outrow],data,t+dt.timedelta(minutes=2))
assert outrow['asianHandicapQuote']['line']==1.5 and outrow['asianHandicapQuote']['provider']=='API-Football'
assert outrow['goalsTotalQuote']['prices']=={'Over':1.9,'Under':1.9}
ah=[q for q in data if q['market']=='handicap']
for change in ({'provider':'MoviOdds'},{'source':'https://example.com/'},{'observationBasis':'market_polled_at'},{'stage':'inplay'},{'sourceMatchId':'456'}):
 sample=dict(row);bridge([sample],[ah[0],dict(ah[1],**change)],t)
 assert 'asianHandicapQuote' not in sample
with tempfile.TemporaryDirectory() as tmp:
 for primary in [[row,dict(row,a='Another',start='2026-12-02T10:00:00Z')],[dict(row,sourceConflicts=True)]]:
  out=M['import_page'](payload,[source],primary,t,pathlib.Path(tmp))
  assert not out.get('matched') and not out.get('newRecords')
print('PASS approved archive separate provider/book/time identity, reversed Asian lines and conflicting target IDs')

monitor=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))['football_asian_monitor']
assert monitor([row],ah,t)=={'recordedFullMatchCount':1,'freshFullMatchCount':1}
assert monitor([row],ah,t+dt.timedelta(hours=2))=={'recordedFullMatchCount':1,'freshFullMatchCount':0}
for bad in ([{**q,'sourceMarketName':'handicap'} for q in ah],ah[:1],[ah[0],{**ah[1],'bookmaker':'Different'}]):
 assert monitor([row],bad,t)=={'recordedFullMatchCount':0,'freshFullMatchCount':0}
assert monitor([row,dict(row)],ah,t)['recordedFullMatchCount']==0
assert monitor([row],ah,None) is None
print('PASS explicit Asian market coverage requires both verified sides and distinguishes archived from recent')
assert monitor([{**row,'provider':'ESPN','time':None}],ah,t)['recordedFullMatchCount']==0
