"""Independent standard-library regression for the badminton price audit.
No network, credentials, generated sports archives or third-party packages.
Production function bodies are loaded from source; only dependencies are mocked.
"""
import ast
import copy
import datetime as dt
import json
import math
import pathlib
import urllib.request
from unittest.mock import patch

root=pathlib.Path(__file__).resolve().parent
scope={'math':math,'json':json,'dt':dt,'urllib':urllib,
       'BASE':'https://example.invalid','SLUG':{'badminton':'badminton'}}
for filename,names in (
    ('scores24-sports.py',{'badminton_board_quotes','fetch'}),
    ('refresh-sports-context.py',{'odds_page','merge_badminton_board'})):
    tree=ast.parse((root/filename).read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes}==names
    exec(compile(ast.Module(body=nodes,type_ignores=[]),filename,'exec'),scope)
quotes=scope['badminton_board_quotes']
raw={'id':42,'teams':[{'id':'a'},{'id':'b'}]}
row={'id':'scores24-badminton-42','status':'scheduled','aId':'a','bId':'b',
     'provider':'Scores24','date':'2026-12-02','start':'2026-12-02T12:00:00Z',
     'a':'A','b':'B','sourceContexts':[{'provider':'Scores24','providerMatchId':'42',
     'teamIds':['a','b'],'leagueSlug':'open-a'}]}
markets=[{'name':'w1','value':1.8,'bookmaker':{'name':'Book A'}},
         {'name':'w2','value':2.1,'bookmaker':{'name':'Book A'}}]
cases=[(markets,'fixturesWithVerifiedPairs'),(None,'noMarkets'),
       (17,'invalidMarketContainer'),([{'name':'other'}],'noWinnerMarket'),
       ([{'name':'w1','value':1.8}],'missingBookmakerRecords'),
       ([dict(markets[0],phase='opening')],'nonCurrentRecords'),
       ([dict(markets[0],value=True)],'invalidPriceRecords'),
       ([markets[0]],'incompleteBookmakerGroups'),
       (markets+[dict(markets[0],value=1.9)],'conflictingBookmakerGroups')]
for inputs,key in cases:
    audit={}
    result=quotes(dict(raw,markets=inputs),row,'https://example.invalid','t',audit)
    assert audit[key]==1 and bool(result)==(key=='fixturesWithVerifiedPairs'),key
print('PASS: nine price gap diagnostic cases')

def normalize(m,league,sport,checked):
    return dict(row,id='scores24-badminton-'+str(m['id']),start=m.get('start',row['start']))
records=[dict(raw,markets=markets),dict(raw,markets=markets),dict(raw,id=43,markets=None),
         dict(raw,id=44,markets=markets),
         dict(raw,id=44,markets=markets,start='2026-12-02T13:00:00Z')]
groups=[{'league':{},'matches':records}]
scope.update(normalize=normalize,extract=lambda *args:groups)
with patch('urllib.request.urlopen') as net:
    net.return_value.__enter__.return_value.read.return_value=b'fixture'
    rows,report=scope['fetch']('badminton','2026-12-02','t')
    assert net.call_count==1 and len(rows)==2
    audit=report['priceGapAudit']
    assert audit['openFixtures']==2 and audit['fixturesWithVerifiedPairs']==1
    assert audit['noMarkets']==1 and audit['winnerMarketRecords']==2
print('PASS: accepted unique daily board rows only')
query={'queryKey':[{'_id':'sportLeagues','path':{'sportSlug':'badminton'},
    'query':{'date_between[]':['2026-12-02 00:00','2026-12-02 23:59']}}],
    'state':{'data':{'data':groups}}}
scope.update(S={'SLUG':{'badminton':'badminton'},'normalize':normalize,
                'badminton_board_quotes':quotes},
             queries=lambda body:[query],
             C={'identity':lambda x:x,'merge_offers':lambda *args:None},
             signature=lambda r:(r['start'],*sorted([r['a'],r['b']])))
rejected=[];odds_audit={}
assert len(scope['odds_page'](b'','badminton','2026-12-02','s','t',rejected,odds_audit))==2
assert len(rejected)==1
assert odds_audit['acceptedFixtures']==2 and odds_audit['conflictingFixtureIds']==1
assert odds_audit['openFixtures']==2 and odds_audit['fixturesWithVerifiedPairs']==1
assert odds_audit['noMarkets']==1 and odds_audit['winnerMarketRecords']==2
assert odds_audit['policy']=='accepted_odds_board_rows_only_no_inferred_prices'
print('PASS: conflicting odds-board fixtures quarantined and price gap diagnostics verified')
incoming=dict(row,priceQuotes=quotes(dict(raw,markets=markets),row,'s','t'))
for changes,expect in (
    ({},'quotes_recovered'),
    ({'start':'2026-12-02T12:00:00.500Z'},'identity_conflict'),
    ({'date':'2026-12-03'},'identity_conflict'),
    ({'sourceContexts':[dict(row['sourceContexts'][0],leagueSlug='open-b')]},'identity_conflict'),
    ({'alsoReportedBy':[{'provider':'Scores24','mappingConflict':True}]},'identity_conflict'),
    ({'sourceConflicts':[{}]},'identity_conflict')):
    prior=dict(copy.deepcopy(row),**changes,priceQuotes=[])
    m=copy.deepcopy(incoming)
    docs={('badminton',m['date']):(None,{'sport':'badminton','matches':[prior]})}
    idx={scope['signature'](m):[prior]}
    assert scope['merge_badminton_board'](m,docs,idx,{})==expect,changes
print('PASS: six exact fixture binding cases')
