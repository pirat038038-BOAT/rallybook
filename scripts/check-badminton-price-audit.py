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
import re
import runpy
import urllib.request
from unittest.mock import patch

root=pathlib.Path(__file__).resolve().parent
scope={'math':math,'json':json,'dt':dt,'urllib':urllib,'re':re,
       'BADMINTON_QUALITY':runpy.run_path(str(root/'badminton-data-quality.py')),
       'BASE':'https://example.invalid','SLUG':{'badminton':'badminton'}}
for filename,names in (
    ('scores24-sports.py',{'badminton_board_quotes','fetch','parse_daily_board'}),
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

# Real exact-event resolver, synthetic response data. Diagnosis must not
# change the original quote, status or number of resolved bindings.
P=runpy.run_path(str(root/'scores24-markets.py'))
ctx={'source':'https://scores24.live/en/badminton/m-example','providerMatchId':'42','sourceTeamIds':['a','b'],'teamIds':['a','b']}
target={'example':[(row,ctx)]}
event={'id':42,'slug':'example','sport_slug':'badminton'}
cases=[
 (dict(event,markets=[]),'no_markets','no_price'),
 (dict(event,markets=17),'invalid_market_container','invalid_identity_or_market'),
 (dict(event,markets=[{'name':'other'}]),'no_winner_market','no_price'),
 (dict(event,markets=[markets[0]]),'missing_winner_side','no_price'),
 (dict(event,markets=[dict(markets[0],value=True),markets[1]]),'invalid_winner_price','no_price'),
 (dict(event,markets=markets+[dict(markets[0],value=1.9)]),'conflicting_winner_selections','invalid_identity_or_market'),
 (dict(event,markets=[dict(markets[0],bookmaker=None),markets[1]]),'bookmaker_not_disclosed','ok'),
 (dict(event,markets=[dict(markets[0],bookmaker={'name':'none'}),markets[1]]),'bookmaker_not_disclosed','ok'),
 (dict(event,markets=[dict(markets[0],bookmaker={'name':'Book B'}),markets[1]]),'different_bookmakers','ok'),
 (dict(event,markets=markets),'named_same_bookmaker_pair','ok'),
 (dict(event,id=43,markets=[]),'invalid_identity_or_market','invalid_identity_or_market')]
for payload,reason,status in cases:
    resolved=P['resolve_batch']([payload],'badminton',['example'],target,'t')
    assert len(resolved)==1
    _,_,q,check=resolved[0]
    assert check['priceGapReason']==reason and check['status']==status,(reason,check)
    assert bool(q)==(status=='ok')
    if q:assert q==P['quote'](payload,'badminton',ctx,'t')
for data,conflicts,reason in (([],None,'missing_response'),([dict(event,markets=markets)],{'example'},'ambiguous_identity'),([dict(event,markets=markets),dict(event,markets=[])],None,'conflicting_response')):
    _,_,q,check=P['resolve_batch'](data,'badminton',['example'],target,'t',conflicts)[0]
    assert not q and check['priceGapReason']==reason
# Volleyball now opts into the same diagnostic schema, without changing quotes.
other=dict(event,sport_slug='volleyball',markets=markets)
vctx=dict(ctx,source='https://scores24.live/en/volleyball/m-example')
_,_,q,check=P['resolve_batch']([other],'volleyball',['example'],{'example':[(row,vctx)]},'t')[0]
assert q==P['quote'](other,'volleyball',vctx,'t') and check['priceGapReason']=='named_same_bookmaker_pair'
# Basketball now opts in; use an actual pre-match observation timestamp.
# Football remains outside this diagnostic scope.
other=dict(event,sport_slug='basketball',markets=markets)
bctx=dict(ctx,source='https://scores24.live/en/basketball/m-example')
brow=dict(row,id='scores24-basketball-42')
stamp='2026-12-02T11:00:00Z'
_,_,q,check=P['resolve_batch']([other],'basketball',['example'],{'example':[(brow,bctx)]},stamp)[0]
assert q==P['quote'](other,'basketball',bctx,stamp) and check['priceGapReason']=='named_same_bookmaker_pair'
_,_,q,check=P['resolve_batch']([other],'basketball',['example'],{'example':[(brow,bctx)]},row['start'])[0]
assert q is None and check['priceGapReason']=='stage_mismatch'
other=dict(event,sport_slug='soccer',markets=markets)
fctx=dict(ctx,source='https://scores24.live/en/soccer/m-example')
_,_,q,check=P['resolve_batch']([other],'football',['example'],{'example':[(row,fctx)]},'t')[0]
assert q and 'priceGapReason' not in check
print('PASS: exact-event badminton diagnostics; volleyball and basketball opt-in, football unchanged')

# Exercise the actual fetch boundary without network, credentials or repo
# data. A denied host cannot cause repeated requests in the same cooldown.
import email.utils
import gzip
import hashlib
import tempfile
import threading
import time
import urllib.error
from zoneinfo import ZoneInfo
names={'retry_after_deadline','extend_host_backoff','source_access_pause','market_failure_reason','fetch'}
tree=ast.parse((root/'refresh-sports-context.py').read_text())
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
assert {n.name for n in nodes}==names
access={'dt':dt,'math':math,'email':email,'json':json,'gzip':gzip,'hashlib':hashlib,
        'time':time,'urllib':urllib,'FETCH_LOCK':threading.Lock(),'TZ':ZoneInfo('Asia/Bangkok')}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'access-offline','exec'),access)
pause=access['source_access_pause']
assert pause('scores24.live',403,None,100)==3700
assert pause('scores24.live',403,'60',100)==3700
assert pause('scores24.live',403,'7200',100)==7300
assert pause('scores24.live',429,'60',100)==160
assert pause('another.example',403,None,100) is None
assert access['extend_host_backoff']({'scores24.live':{'retryAfter':9000}},'scores24.live',3700)==9000
for message,expected in [('HTTP Error 403: Forbidden','access_forbidden'),('HTTP Error 429: Too Many Requests','rate_limited'),('Source Retry-After is active; retaining previous evidence','source_backoff'),('Public markets deferred by time budget','time_budget'),('network failure','request_failed')]:
    assert access['market_failure_reason'](message)==expected
with tempfile.TemporaryDirectory() as td:
    access.update(CACHE=pathlib.Path(td),SOURCE_BACKOFF=pathlib.Path(td)/'backoff.json')
    with patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError('https://scores24.live/en/badminton/odds',403,'Forbidden',{},None)) as net:
        try:access['fetch']('https://scores24.live/en/badminton/odds',0)
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Expected denial')
        for url in ('https://scores24.live/en/badminton/odds?date=2026-12-02','https://scores24.live/rapi/localized/matches/markets?lang=en'):
            try:access['fetch'](url,0)
            except TimeoutError as exc:assert access['market_failure_reason'](str(exc))=='source_backoff'
            else:raise AssertionError('Denied source called again')
        assert net.call_count==1
        assert json.loads(access['SOURCE_BACKOFF'].read_text())['scores24.live']['retryAfter']>time.time()
print('PASS: HTTP 403 access cooldown, 429 behavior, longer pause retention and distinct market failure reasons')

# Per-day, per-status canonical fixture counts must not treat repeated
# provider contexts, terminal events or future rows as today's price gaps.
scope_node=next(n for n in ast.parse((root/'refresh-sports-context.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_exact_market_scope')
scope_test={}
exec(compile(ast.Module(body=[scope_node],type_ignores=[]),'scope-test','exec'),scope_test)
day=dt.date(2026,12,2)
def fixture(id,status):return {'id':id,'status':status}
docs={
 ('badminton','2026-12-02'):(None,{'matches':[fixture('a','scheduled'),fixture('b','live'),fixture('c','completed'),fixture('d','scheduled'),fixture('e','live')]}),
 ('badminton','2026-12-03'):(None,{'matches':[fixture('a','scheduled')]}),
 ('badminton','2026-12-01'):(None,{'matches':[fixture('past','completed')]}),
 ('volleyball','2026-12-02'):(None,{'matches':[fixture('other','scheduled')]})}
observations={
 ('2026-12-02','a'):{'no_markets'},
 ('2026-12-02','b'):{'bookmaker_not_disclosed','source_backoff'},
 ('2026-12-02','c'):{'no_markets'},
 ('2026-12-02','e'):{'named_same_bookmaker_pair'},
 ('2026-12-03','a'):{'missing_winner_side'}}
report=scope_test['badminton_exact_market_scope'](docs,day,observations)
dates=report['dates'];today=dates[day.isoformat()]['byStatus']
assert today['scheduled']=={'fixtures':2,'withExactTarget':1,'reasonCounts':{'no_markets':1,'not_targeted':1}}
assert today['live']=={'fixtures':2,'withExactTarget':2,'reasonCounts':{'multiple_binding_outcomes':1,'named_same_bookmaker_pair':1}}
assert today['other']=={'fixtures':1,'withExactTarget':1,'reasonCounts':{'no_markets':1}}
assert dates['2026-12-03']['scope']=='future' and dates['2026-12-03']['byStatus']['scheduled']['reasonCounts']=={'missing_winner_side':1}
assert dates['2026-12-01']['scope']=='historical'
assert len(dates)==3
for d in dates.values():
 for c in d['byStatus'].values():
  assert sum(c['reasonCounts'].values())==c['fixtures']
  assert c['withExactTarget']==c['fixtures']-c['reasonCounts'].get('not_targeted',0)
assert report['policy']=='unique_archive_rows_per_day_not_complete_price_coverage'
print('PASS: exact badminton fixture scope, daily active and terminal partitions, duplicate binding outcomes and unchanged price eligibility')

# Exact-event selection scope is independently validated; explicit live
# evidence must agree on both sides and with the bound fixture lifecycle.
stage_event={'id':42,'slug':'example','sport_slug':'badminton'}
stage_row={'id':'scores24-badminton-42','status':'scheduled'}
stage_ctx={'source':'https://scores24.live/en/badminton/m-example','providerMatchId':'42','sourceTeamIds':['a','b'],'teamIds':['a','b']}
stage_markets=[{'name':'w1','value':1.8,'bookmaker':{'name':'Book A'}},{'name':'w2','value':2.1,'bookmaker':{'name':'Book A'}}]
def exact_stage(selections,status='scheduled'):
 payload=dict(stage_event,markets=selections)
 return P['resolve_batch']([payload],'badminton',['example'],{'example':[(dict(stage_row,status=status),stage_ctx)]},'2026-12-05T07:00:00Z')[0][2:]
for flags,reason in (({'period':'set1'},'invalid_winner_scope'),({'line':0.5},'invalid_winner_scope'),({'stage':'opening'},'non_current_winner_selection'),({'observationBasis':'Last  Price--Change'},'non_current_winner_selection'),({'identityVerified':False},'disputed_winner_selection'),({'sourceConflicts':[{}]},'disputed_winner_selection'),({'stage':'live'},'mixed_winner_stage')):
 q,check=exact_stage([stage_markets[0],dict(stage_markets[1],**flags)])
 assert q is None and check['priceGapReason']==reason,(flags,check)
live_markets=[dict(m,stage='in-play',inPlay=True,period='match-inplay') for m in stage_markets]
q,check=exact_stage(live_markets,'live')
assert q and q['phase']=='live' and q['inPlay'] is True
assert check['priceGapReason']=='named_same_bookmaker_pair'
for selections,status in ((live_markets,'scheduled'),(stage_markets,'live')):
 q,check=exact_stage(selections,status)
 assert q is None and check['priceGapReason']=='stage_mismatch'
q,check=exact_stage([stage_markets[0],dict(stage_markets[1],bookmakerStatus='not_disclosed')])
assert q and q['sides'][1]['bookmaker'] is None and check['priceGapReason']=='bookmaker_not_disclosed'
assert P['quote'](dict(stage_event,sport_slug='volleyball',markets=[stage_markets[0],dict(stage_markets[1],period='set1')]),'volleyball',dict(stage_ctx,source='https://scores24.live/en/volleyball/m-example'),'t')
print('PASS: badminton exact selection scope, explicit live stage and lifecycle guards')

# A complete independent named bookmaker can survive unrelated partial
# or unattributed offers. Same-book contradictions and multiple complete
# groups remain ambiguous; the other sports keep their existing policy.
extra_book=dict(stage_markets[0],bookmaker={'name':'Other'},value=1.7)
unnamed_book=dict(stage_markets[0],bookmaker=None,value=1.6)
for values in (stage_markets+[extra_book],stage_markets+[unnamed_book],[extra_book]+stage_markets):
 q,check=exact_stage(values)
 assert q and q['sameBookmaker'] is True and [x['price'] for x in q['sides']]==[1.8,2.1]
 assert check['priceGapReason']=='named_same_bookmaker_pair'
second_pair=[extra_book,dict(stage_markets[1],bookmaker={'name':'Other'},value=2.3)]
for values in (stage_markets+second_pair,stage_markets+[dict(stage_markets[0],value=1.6)],stage_markets+[dict(stage_markets[0],identityVerified=False)]):
 q,check=exact_stage(values)
 assert q is None and check['priceGapReason']=='conflicting_winner_selections'
q,check=exact_stage([dict(stage_markets[0],bookmaker={'name':'Book A','id':1}),dict(stage_markets[1],bookmaker={'name':'Book A','id':2}),extra_book])
assert q is None
q,check=exact_stage(live_markets+[extra_book],'live')
assert q and q['phase']=='live'
try:
 P['quote'](dict(stage_event,sport_slug='volleyball',markets=stage_markets+[extra_book]),'volleyball',dict(stage_ctx,source='https://scores24.live/en/volleyball/m-example'),'t')
except ValueError:pass
else:raise AssertionError('Volleyball duplicate policy changed')
print('PASS: badminton exact response isolates a unique independent named bookmaker pair')
