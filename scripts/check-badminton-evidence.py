"""Regression tests for the archive evidence merger, without network calls."""
import ast,pathlib,re
root=pathlib.Path(__file__).resolve().parents[1]
tree=ast.parse((root/'scripts/build-sports-details.py').read_text())
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='badminton_game_evidence')
scope={'re':re}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(root),'exec'),scope)
merge=scope[node.name]
a={'aKey':'A','status':'completed','periodScores':[[21,22],[15,20]]}
b={'aKey':'B','status':'completed','periodScores':[['15','20'],['21','22']]}
assert merge([a,b],a)['periodScores']==a['periodScores']
assert merge([a,dict(b,periodScores=[[15],[21]])],a)['periodScores']==a['periodScores']
assert merge([a,dict(b,periodScores=[[16,20],[21,22]])],a)['periodScoreConflict']
assert merge([a,dict(b,statusDetail='Retired')],a)['statusDetail']=='Retired'
assert merge([a,dict(b,status='scheduled',periodScores=[[16,20],[21,22]])],a)['periodScores']==a['periodScores']
assert merge([dict(a,periodScores=[[True,22],[15,20]])],a)=={}
assert merge([a,dict(b,periodScoreConflict=True)],a)['periodScoreConflict']
print('PASS: badminton archive evidence reconciliation')

# Same-bookmaker inline data and exact fixture recovery from existing odds-board reads.
import runpy,datetime as dt,collections,json
S=runpy.run_path(str(root/'scripts/scores24-sports.py'))
raw={'id':42,'teams':[{'id':'a'},{'id':'b'}],'markets':[{'name':'w1','value':1.8,'bookmaker':{'name':'Book A'}},{'name':'w2','value':2.1,'bookmaker':{'name':'Book A'}}]}
row={'id':'scores24-badminton-42','aId':'a','bId':'b','status':'scheduled'}
quotes=S['badminton_board_quotes'](raw,row,'https://example.invalid','2026-11-30T10:00:00Z')
assert len(quotes)==1 and quotes[0]['identityVerified'] and [x['price']for x in quotes[0]['sides']]==[1.8,2.1]
assert not S['badminton_board_quotes'](raw,dict(row,aId='b',bId='a'),'s','t')
assert not S['badminton_board_quotes'](dict(raw,markets=raw['markets']+[dict(raw['markets'][0],value=1.9)]),row,'s','t')
assert not S['badminton_board_quotes'](dict(raw,markets=[raw['markets'][0],dict(raw['markets'][1],bookmaker={'name':'Other'})]),row,'s','t')
assert not S['badminton_board_quotes'](dict(raw,markets=[dict(raw['markets'][0],phase='opening'),raw['markets'][1]]),row,'s','t')
tree=ast.parse((root/'scripts/refresh-sports-context.py').read_text())
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='merge_badminton_board')
scope={'json':json,'signature':lambda r:(r['start'],*sorted([r['a'],r['b']])), 'C':{'identity':lambda x:x,'merge_offers':lambda *args:None}}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(root),'exec'),scope)
recover=scope[node.name]
m=dict(row,provider='Scores24',date='2026-11-30',start='2026-11-30T12:00:00Z',a='A',b='B',sourceContexts=[{'provider':'Scores24','providerMatchId':'42','teamIds':['a','b']}],priceQuotes=quotes)
doc={'sport':'badminton','matches':[]};docs={('badminton',m['date']):(None,doc)};idx={}
assert recover(m,docs,idx,{})=='fixture_recovered' and len(doc['matches'])==1
assert recover(m,docs,idx,{})=='quotes_recovered' and len(doc['matches'])==1
assert recover(dict(m,start='2026-11-30T13:00:00Z'),docs,idx,{})=='identity_conflict'
assert recover(dict(m,id='scores24-badminton-43',sourceContexts=[{'provider':'Scores24','providerMatchId':'43','teamIds':['a','b']}]),docs,idx,{})=='unbound_alias'
print('PASS: daily badminton same-bookmaker quotes and odds-board fixture recovery')

# Preserve usable rows if one badminton odds-board record is malformed.
tree=ast.parse((root/'scripts/refresh-sports-context.py').read_text())
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='odds_page')
def normalize_fixture(m,league,sport,checked):
 if m.get('bad'):raise ValueError('bad fixture')
 return {'id':m['id']}
scope={'S':{'SLUG':{'badminton':'badminton'},'normalize':normalize_fixture,'badminton_board_quotes':lambda *a:[]},'queries':lambda b:[{'queryKey':[{'_id':'sportLeagues','path':{'sportSlug':'badminton'},'query':{'date_between[]':['2026-12-01 00:00','2026-12-01 23:59']}}],'state':{'data':{'data':[{'league':{},'matches':[{'id':'a'},{'id':'b','bad':True},{'id':'c'}]}]}}}]}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(root),'exec'),scope)
rejected=[]
assert [x['id'] for x in scope['odds_page'](b'', 'badminton','2026-12-01','source','stamp',rejected)]==['a','c'] and len(rejected)==1
# Prefer a verified named pair over a newer unverified or mixed quote.
tree=ast.parse((root/'scripts/sports-context.py').read_text())
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('badminton_verified_pair','select_price')]
scope={'dt':dt};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(root),'exec'),scope)
old=dict(quotes[0],checkedAt='2026-11-30T10:00:00Z')
mixed=dict(old,checkedAt='2026-11-30T11:00:00Z',sameBookmaker=False,sides=[{'price':1.9,'bookmaker':'A'},{'price':2.2,'bookmaker':'B'}])
row=dict(id='scores24-badminton-42',status='scheduled',priceQuotes=[old,mixed])
assert scope['select_price'](row)['priceInfo']==old
closed=dict(old,phase='close',checkedAt='2026-11-30T12:00:00Z')
row=dict(id='scores24-badminton-42',status='scheduled',priceQuotes=[old,closed])
assert scope['select_price'](row)['priceInfo']==old
row['status']='completed';assert scope['select_price'](row)['priceInfo']==closed
print('PASS: malformed row isolation and verified badminton display prices')

# Authorized order-of-play import, not calendar-derived synthetic fixtures.
import tempfile
I=runpy.run_path(str(root/'scripts/badminton-order-of-play.py'))
now=dt.datetime.fromisoformat('2026-11-30T22:00:00+07:00')
x={'source':'https://bwf.tournamentsoftware.com/tournament/example','checkedAt':'2026-11-30T20:00:00+07:00','start':'2026-12-01T00:00:00+09:00','eventId':'event','matchId':'m1','category':'MD','a':{'playerIds':['p2','p1'],'names':['Test A2','Test A1']},'b':{'playerIds':['p3','p4'],'names':['Test B1','Test B2']},'competition':'Synthetic regression fixture','country':'Test','status':'scheduled'}
with tempfile.TemporaryDirectory() as temp:
 p=pathlib.Path(temp)/'feed.json'
 assert I['load'](p,now)[1]['status']=='not_configured'
 p.write_text(json.dumps({'schema':1,'authorized':True,'matches':[x,dict(x,matchId='m2',start='2026-12-01T09:00:00'),dict(x,matchId='m3',source='https://example.invalid/tournament/x')]}))
 rows,report=I['load'](p,now)
 assert report['status']=='partial' and len(rows)==1 and len(report['rejected'])==2
 assert rows[0]['date']=='2026-11-30' and rows[0]['time']=='22:00' and rows[0]['aId']=='p1+p2' and rows[0]['prices']==[None,None]
 p.write_text(json.dumps({'schema':1,'authorized':True,'matches':[x,dict(x,status='cancelled')]}))
 assert I['load'](p,now)[0]==[]
 p.write_text(json.dumps({'schema':1,'authorized':False,'matches':[x]}))
 assert I['load'](p,now)[1]['status']=='failed'
print('PASS: authorized schedule input, Bangkok date, duplicates, invalid URLs and unknown prices')

# Documented optional source, strict fixture identity and no fabricated odds.
SA=runpy.run_path(str(root/'scripts/badminton-sportsapi.py'))
fixture={'sport':'badminton','id':99,'home':{'id':1,'name':'Test A','kind':'individual'},'away':{'id':2,'name':'Test B','kind':'individual'},'league':{'id':5,'name':'Test Men Singles'},'startTime':'2026-12-01T02:00:00Z','status':{'type':'finished','finish':'regular'},'winner':'home','homeScore':{'current':2,'periods':{'period1':21,'period2':21}},'awayScore':{'current':0,'periods':{'period1':15,'period2':17}}}
row=SA['normalize'](fixture,'2026-12-01','2026-12-01T10:00:00+07:00')
assert row['time']=='09:00' and row['winner']==1 and row['prices']==[None,None] and row['periodScores']==[['21','21'],['15','17']]
assert SA['normalize'](dict(fixture,stale=True),'2026-12-01','t')['status']=='unconfirmed'
assert SA['collect'](['2026-12-01'],enabled=False)[1][0]['status']=='not_configured'
rows,reports=SA['collect'](['2026-12-01'],fetch=lambda url:{'data':[fixture,dict(fixture,sport='football')],'meta':{'date':'2026-12-01','sport':'badminton','tz':'Asia/Bangkok','nextCursor':None,'complete':True}},enabled=True)
assert len(rows)==1 and reports[0]['status']=='partial'
print('PASS: optional SportsAPI normalized fixture and partial response')

assert SA['collect'](['2026-12-01'],fetch=lambda url: (_ for _ in ()).throw(AssertionError('No request when deadline elapsed')),enabled=True,deadline=0)[0]==[]

# Column-level recovery from strictly associated source rows.
import copy
import unicodedata
D={'dt':dt,'copy':copy,'re':re,'unicodedata':unicodedata}
tree=ast.parse((root/'scripts/refresh-sports-daily.py').read_text())
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('identity','badminton_exact_association','badminton_field_fill')]
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(root),'exec'),D)
a={'id':'scores24-badminton-1','a':'Test A','b':'Test B','start':'2026-12-01T09:00:00+07:00','date':'2026-12-01','competition':'Test Men Singles','gender':'men','discipline':'','country':'','round':'','status':'completed','winner':1,'score':['2','0'],'periodScores':[[],[]]}
b=dict(a,id='sportsapi-badminton-2',provider='SportsAPI',source='https://example.invalid/2',checkedAt='2026-12-01T12:00:00+07:00',discipline='singles',country='Testland',round='Final',periodScores=[['21','21'],['15','17']])
assert D['badminton_exact_association'](a,b)
assert not D['badminton_exact_association'](a,dict(b,competition='Another competition'))
assert not D['badminton_exact_association'](a,dict(b,gender='women'))
D['badminton_field_fill'](a,b)
assert a['country']=='Testland' and a['round']=='Final' and a['discipline']=='singles' and a['periodScores']==b['periodScores'] and a['fieldEvidence']['round']['provider']=='SportsAPI'
original=dict(a,periodScores=[['20'],['15']]);D['badminton_field_fill'](original,b);assert original['periodScores']==[['20'],['15']]
print('PASS: exact fixture association and safe missing-column recovery')

# Yesterday-only provider: no date-only starts, no odds, no invented scores.
Y=runpy.run_path(str(root/'scripts/badminton-yesterday-results.py'))
now=dt.datetime.fromisoformat('2026-11-30T15:00:00+00:00')
raw={'id':'ev_test','status':'finished','team_event':False,'discipline':'MS','start':'2026-11-29T20:00:00Z','tournament':{'id':'tr_test','name':'Synthetic test event'},'side1':{'players':[{'id':'pl_a','name':'Test A'}]},'side2':{'players':[{'id':'pl_b','name':'Test B'}]},'sets':[2,0],'games':[[21,15],[21,17]],'winner':1}
q=Y['normalize'](raw,now)
assert q['date']=='2026-11-30' and q['time']=='03:00' and q['periodScores']==[['21','21'],['15','17']] and q['prices']==[None,None]
for bad in (dict(raw,start='2026-11-29'),dict(raw,games=[[21,20],[21,17]]),dict(raw,winner=2)):
 try:Y['normalize'](bad,now)
 except ValueError:pass
 else:raise AssertionError('Invalid result accepted')
assert Y['collect'](now,{'2026-11-30'},enabled=False)[1]['status']=='not_configured'
rows,report=Y['collect'](now,{'2026-11-30'},fetch=lambda:{'data':[raw],'meta':{'as_of':'2026-11-30T14:50:00Z'}},enabled=True)
assert len(rows)==1 and report['status']=='ok'
assert Y['collect'](now,{'2026-11-30'},fetch=lambda:{'data':[raw],'meta':{'as_of':'2026-11-29T14:50:00Z'}},enabled=True)[1]['status']=='failed'
print('PASS: yesterday result fallback and actual UTC to Bangkok conversion')

# MoviOdds canonical daily projection: independently bound, market-confirmed pairs only.
M=runpy.run_path(str(root/'scripts/sync-badminton-daily-odds.py'))
now=dt.datetime.fromisoformat('2026-11-30T15:00:00+00:00')
row={'id':'scores24-badminton-42','a':'Test A','b':'Test B','aId':'a','bId':'b','start':'2026-11-30T16:00:00Z','status':'scheduled','prices':[None,None]}
q={'matchId':row['id'],'dailyBinding':M['binding'](row),'a':row['a'],'b':row['b'],'provider':'MoviOdds','market':'moneyline','period':'match','unit':'winner','line':'','phase':'source_display','source':'https://moviodds.com/odds?sport=badminton','bookmaker':'bet365','sourceMatchId':'source-42','sourceMarketGroupId':'83','observationBasis':'market_polled_at','checkedAt':'2026-11-30T14:50:00Z','downloadedAt':'2026-11-30T14:51:00Z','quotedAt':'2026-11-30T14:40:00Z'}
a=dict(q,selection='A',price=1.8,sourceSelectionId='a');b=dict(q,selection='B',price=2.1,sourceSelectionId='b')
assert M['pairs']([row],[a,b],now)[row['id']]['identityVerified'] is True
for change in ({'dailyBinding':dict(q['dailyBinding'],aId='wrong')},{'observationBasis':'last_price_change'},{'downloadedAt':'2026-11-30T14:52:00Z'},{'sourceMatchId':'wrong'},{'sourceMarketGroupId':'other'},{'sourceSelectionId':'a'},{'phase':'live'},{'bookmaker':'Other'}):
 assert M['pairs']([row],[a,dict(b,**change)],now)=={}
assert M['pairs']([row],[a,b,dict(a,price=1.9)],now)=={}
daily={'sport':'badminton','date':'2026-11-30','matches':[row]};archive={'sport':'badminton','date':daily['date'],'records':[a,b]}
assert M['apply'](daily,archive,now)['changes']>0 and row['prices']==[1.8,2.1]
assert M['apply'](daily,archive,now)['changes']==0
assert M['pairs']([dict(row,status='completed')],[a,b],now)=={}
print('PASS: daily badminton archive price projection, identity, timing and no mixed observations')

# Refuse duplicate canonical IDs and conflicting simultaneous market groups.
assert M['pairs']([row,row],[a,b],now)=={}
assert M['pairs']([row],[a,b,dict(a,sourceMarketGroupId='84',price=1.9),dict(b,sourceMarketGroupId='84')],now)=={}
assert M['pairs']([row],[dict(a,sourceSelectionId='None'),b],now)=={}
assert M['pairs']([dict(row,supplemental=True)],[a,b],now)=={}
print('PASS: duplicate fixture IDs, conflicting groups and invalid source IDs are rejected')

# Newer unknown-book or mismatched binding cannot block a verified projection.
fresh_row=dict(row,prices=[2.0,2.0],priceInfo=dict(row['priceInfo'],checkedAt='2026-11-30T14:55:00Z',sides=[{'bookmaker':'unknown','price':2.0},{'bookmaker':'unknown','price':2.0}]),priceQuotes=[])
assert M['apply'](dict(daily,matches=[fresh_row]),archive,now)['changes']>0 and fresh_row['prices']==[1.8,2.1]
assert M['pairs']([row],[a,dict(b,checkedAt='2026-11-30T13:00:00Z')],now)=={}
print('PASS: unknown bookmaker retention guard and stale observations')

# Newer verified prices from another provider remain selected; an older
# archive pair is retained only as separate evidence, not a mixed A/B quote.
other=dict(row,prices=[1.95,1.95],priceInfo=dict(row['priceInfo'],provider='Scores24',source='https://scores24.live/',checkedAt='2026-11-30T14:55:00Z',sides=[{'bookmaker':'bet365','price':1.95},{'bookmaker':'bet365','price':1.95}]),priceQuotes=[])
assert M['apply'](dict(daily,matches=[other]),archive,now)['newerRetained']==1
assert other['prices']==[1.95,1.95] and other['priceInfo']['provider']=='Scores24'
assert len(other['priceQuotes'])==1 and other['priceQuotes'][0]['provider']=='MoviOdds'
print('PASS: independently observed newer winner pair remains selected')
