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
# Preserve live stage only when both individual sides explicitly prove it.
live_board=dict(row,status='live')
live_raw=dict(raw,markets=[dict(v,stage='in-play',inPlay=True) for v in raw['markets']])
live_pairs=S['badminton_board_quotes'](live_raw,live_board,'s','2026-11-30T10:00:00Z')
assert len(live_pairs)==1 and live_pairs[0]['phase']=='live' and live_pairs[0]['inPlay'] is True
assert not S['badminton_board_quotes'](live_raw,row,'s','t')
assert not S['badminton_board_quotes'](raw,live_board,'s','t')
assert not S['badminton_board_quotes'](dict(raw,markets=[live_raw['markets'][0],raw['markets'][1]]),live_board,'s','t')
for flag in (dict(phase='prematch',stage='live'),dict(inPlay=True,stage='pre-match'),dict(stage='history'),dict(observationBasis='Last Price Change')):
 audit={}
 assert not S['badminton_board_quotes'](dict(raw,markets=[dict(raw['markets'][0],**flag),raw['markets'][1]]),row,'s','t',audit)
 assert audit['nonCurrentRecords']==1
print('PASS: badminton board winner pair requires compatible explicit live evidence on both sides')

tree=ast.parse((root/'scripts/refresh-sports-context.py').read_text())
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='merge_badminton_board')
scope={'json':json,'dt':dt,'signature':lambda r:(r['start'],*sorted([r['a'],r['b']])), 'C':{'identity':lambda x:x,'merge_offers':lambda *args:None}}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(root),'exec'),scope)
recover=scope[node.name]
m=dict(row,provider='Scores24',date='2026-11-30',start='2026-11-30T12:00:00Z',a='A',b='B',sourceContexts=[{'provider':'Scores24','providerMatchId':'42','teamIds':['a','b']}],priceQuotes=quotes)
doc={'sport':'badminton','matches':[]};docs={('badminton',m['date']):(None,doc)};idx={}
cache_state={'offers':{}}
production_merge=runpy.run_path(str(root/'scripts/sports-context.py'))['merge_offers']
def checked_merge(state,row_id,quotes):
 state.setdefault('offers',{})
 production_merge(state,row_id,quotes)
scope['C']['merge_offers']=checked_merge
assert recover(m,docs,idx,cache_state)=='fixture_recovered' and len(doc['matches'])==1
direct_binding={k:m[k] for k in ('id','provider','aId','bId','start')}
assert doc['matches'][0]['priceQuotes']==[dict(quotes[0],rowBinding=direct_binding)]
assert cache_state['offers'][m['id']]==doc['matches'][0]['priceQuotes']
assert 'rowBinding' not in quotes[0]
for invalid in (dict(quotes[0],identityVerified=False),dict(quotes[0],sourceMatchId='other'),dict(quotes[0],teamIds=['b','a']),dict(quotes[0],rowBinding=dict(direct_binding,aId='wrong'))):
 incoming=dict(m,priceQuotes=[invalid])
 isolated={'sport':'badminton','matches':[]};saved={'offers':{}}
 assert recover(incoming,{('badminton',m['date']):(None,isolated)},{},saved)=='fixture_recovered'
 assert not isolated['matches'][0]['priceQuotes'] and not saved['offers']
assert recover(m,docs,idx,{})=='quotes_recovered' and len(doc['matches'])==1
assert recover(dict(m,start='2026-11-30T13:00:00Z'),docs,idx,{})=='identity_conflict'
assert recover(dict(m,id='scores24-badminton-43',sourceContexts=[{'provider':'Scores24','providerMatchId':'43','teamIds':['a','b']}]),docs,idx,{})=='unbound_alias'
# Explicit archive binding must still agree on exact timestamp, local
# date and known provider competition even with the same index signature.
ctx={'provider':'Scores24','providerMatchId':'42','teamIds':['a','b'],'leagueSlug':'open-a'}
archived=dict(m,sourceContexts=[ctx],priceQuotes=[])
new=dict(archived,priceQuotes=quotes)
def try_binding(prior,incoming):
 local_docs={('badminton',incoming['date']):(None,{'sport':'badminton','matches':[prior]})}
 index={scope['signature'](incoming):[prior]}
 result=recover(incoming,local_docs,index,{})
 return result
assert try_binding(archived,new)=='quotes_recovered'
assert try_binding(archived,dict(new,status='live'))=='stage_mismatch'
assert try_binding(dict(archived,start='2026-11-30T12:00:00.500Z'),new)=='identity_conflict'
assert try_binding(dict(archived,date='2026-12-01'),new)=='identity_conflict'
assert try_binding(dict(archived,sourceContexts=[dict(ctx,leagueSlug='open-b')]),new)=='identity_conflict'
assert try_binding(dict(archived,alsoReportedBy=[{'provider':'Scores24','mappingConflict':True}]),new)=='identity_conflict'
assert try_binding(archived,dict(new,sourceConflicts=[{}]))=='identity_conflict'
print('PASS: exact odds-board binding rejects timestamp, local-date and source competition conflicts')
# Recover a previously scheduled match from the same already-fetched board.
prior=dict(archived,status='scheduled',checkedAt='2026-11-30T10:00:00Z',score=[None,None],winner=None,periodScores=[[],[]],round='',fieldEvidence={})
final=dict(new,status='completed',statusDetail='ended',checkedAt='2026-11-30T14:00:00Z',source='https://scores24.live/en/badminton/m-test',winner=1,score=['2','0'],periodScores=[['21','21'],['18','15']],round='Final',priceQuotes=[])
import copy
target=copy.deepcopy(prior)
assert try_binding(target,final)=='fields_recovered'
assert target['status']=='completed' and target['winner']==1 and target['score']==['2','0']
assert target['periodScores']==final['periodScores'] and target['round']=='Final'
assert target['fieldEvidence']['score']['checkedAt']==final['checkedAt']
assert target['checkedAt']==prior['checkedAt']
for patch in ({'checkedAt':'2026-11-30T09:00:00Z'},{'checkedAt':'2026-11-30T11:00:00Z'},{'statusDetail':'retired'},{'winner':2},{'sourceConflicts':[{}]}):
 target=copy.deepcopy(prior)
 try_binding(target,dict(final,**patch))
 assert target['status']=='scheduled' and target['score']==[None,None]
target=copy.deepcopy(prior)
try_binding(target,dict(final,periodScores=[['21','21'],['20','15']]))
assert target['status']=='completed' and target['periodScores']==[[],[]]
target=dict(copy.deepcopy(prior),status='completed',score=['0','2'],winner=2)
try_binding(target,final)
assert target['score']==['0','2'] and target['winner']==2
# Independently complete score evidence can recover only absent columns,
# preserving conflicting totals, existing proofs and irregular results.
target=dict(copy.deepcopy(prior),status='completed',score=['2',None],winner=None,periodScores=[['21'],['18']],gender='unknown',discipline='n/a')
incoming=dict(final,gender='men',discipline='singles')
assert try_binding(target,incoming)=='fields_recovered'
assert target['score']==['2','0'] and target['winner']==1 and target['periodScores']==final['periodScores']
assert target['gender']=='men' and target['discipline']=='singles'
assert all(target['fieldEvidence'][k]['checkedAt']==final['checkedAt'] for k in ('winner','score','periodScores','gender','discipline'))
for patch in ({'score':['1',None]},{'periodScores':[['21'],['17']]},{'winner':2},{'statusDetail':'walk over'},{'periodScoreConflict':True}):
 target=dict(copy.deepcopy(prior),status='completed',score=['2',None],winner=None,**{k:v for k,v in patch.items() if k not in ('score','winner')})
 target.update(patch)
 before=copy.deepcopy(target)
 try_binding(target,final)
 assert target['score']==before['score'] and target['winner']==before['winner'] and target['periodScores']==before['periodScores']
target=dict(copy.deepcopy(prior),status='completed',score=['2','0'],winner=1,periodScores=[['21'],['18']],fieldEvidence={'periodScores':{'checkedAt':prior['checkedAt']}})
try_binding(target,final)
assert target['periodScores']==[['21'],['18']]
target=dict(copy.deepcopy(prior),gender='women')
assert try_binding(target,incoming)=='identity_conflict'
print('PASS: exact native board fills absent result columns and compatible game prefixes; protects disputes and existing proofs')

print('PASS: reuse exact native board evidence for missing metadata, regular final score and validated games without additional requests')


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
# A duplicated ID with different fixture/price evidence is not safe to
# bind even when the first observation was individually valid.
board_query=scope['queries'](b'')[0]
board_query['state']['data']['data'][0]['matches']=[{'id':'a'},{'id':'a'},{'id':'b'},{'id':'b','score':'changed'},{'id':'b'},{'id':'c'}]
scope['queries']=lambda body:[board_query]
scope['S']['normalize']=lambda m,league,sport,checked:dict(m)
rejected=[]
assert [x['id'] for x in scope['odds_page'](b'', 'badminton','2026-12-01','source','stamp',rejected)]==['a','c']
assert len(rejected)==2 and all(x['id']=='b' for x in rejected)
print('PASS: badminton odds-board identical duplicates removed and conflicting IDs quarantined before price binding')

# Prefer a verified named pair over a newer unverified or mixed quote.
tree=ast.parse((root/'scripts/sports-context.py').read_text())
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('badminton_verified_pair','select_price')]
quality=runpy.run_path(str(root/'scripts/badminton-data-quality.py'))
scope={'dt':dt,'BADMINTON_QUALITY':quality,'BADMINTON_BINDING':quality['row_binding_matches']};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(root),'exec'),scope)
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
# Authorized regular final import: explicit ordered scores and outcome.
final=dict(x,status='completed',start='2026-11-30T16:00:00+07:00',
           checkedAt='2026-11-30T20:00:00+07:00',resultType='regular',
           winner=1,score=[2,1],periodScores=[[21,18,30],[19,21,29]],round='Final')
r=I['normalize'](final,now)
assert r['status']=='completed' and r['winner']==1 and r['score']==['2','1']
assert r['periodScores']==[['21','18','30'],['19','21','29']]
assert r['fieldEvidence']['periodScores']['checkedAt']==r['checkedAt']
assert r['prices']==[None,None] and r['round']=='Final'
for patch in ({'winner':2},{'winner':True},{'score':[2,2]},{'score':['2','1']},
              {'periodScores':[[21,21,21],[18,18,18]]},
              {'periodScores':[[21,18,31],[19,21,29]]},
              {'periodScores':[[21,18,21],[20,21,19]]},
              {'periodScores':[[21],[19]]},{'resultType':'retired'},
              {'checkedAt':'2026-11-30T15:00:00+07:00'},{'status':'scheduled'}):
 try:I['normalize'](dict(final,**patch),now)
 except ValueError:pass
 else:raise AssertionError('Invalid final accepted')
with tempfile.TemporaryDirectory() as temp:
 p=pathlib.Path(temp)/'feed.json'
 scheduled={k:v for k,v in final.items() if k not in ('resultType','winner','score','periodScores')}
 scheduled.update(status='scheduled',checkedAt='2026-11-30T14:00:00+07:00')
 p.write_text(json.dumps({'schema':1,'authorized':True,'matches':[scheduled,final]}))
 assert I['load'](p,now)[0][0]['status']=='completed'
 newer=dict(scheduled,checkedAt='2026-11-30T21:00:00+07:00')
 p.write_text(json.dumps({'schema':1,'authorized':True,'matches':[final,newer]}))
 assert I['load'](p,now)[1]['blockedIdentityGroups']==1
 conflict=dict(final,checkedAt='2026-11-30T21:00:00+07:00',score=[2,0],periodScores=[[21,21],[18,19]])
 p.write_text(json.dumps({'schema':1,'authorized':True,'matches':[final,conflict]}))
 assert not I['load'](p,now)[0]
print('PASS: authorized explicit regular finals, ordered game validation and conflicting final rejection')

# Invalid newer or same-time observations must not resurrect old fixtures.
with tempfile.TemporaryDirectory() as temp:
 p=pathlib.Path(temp)/'feed.json'
 def load_rows(items):
  p.write_text(json.dumps({'schema':1,'authorized':True,'matches':items}))
  return I['load'](p,now)
 other=dict(x,matchId='m2')
 for invalid in (dict(x,checkedAt='2026-11-30T21:00:00+07:00',start='bad'),
                 dict(x,start='bad'),dict(x,checkedAt='bad')):
  for items in ([x,invalid,other],[invalid,x,other]):
   rows,report=load_rows(items)
   assert [r['sourceMatchId'] for r in rows]==['m2']
   assert report['blockedIdentityGroups']==1 and report['status']=='partial'
 older=dict(x,checkedAt='2026-11-30T19:00:00+07:00',start='bad')
 rows,report=load_rows([x,older])
 assert len(rows)==1 and report['blockedIdentityGroups']==0
 newer=dict(x,checkedAt='2026-11-30T21:00:00+07:00',status='cancelled')
 rows,report=load_rows([newer,x])
 assert len(rows)==1 and rows[0]['status']=='cancelled'
 rows,report=load_rows([dict(x,eventId='a-b',matchId='c'),dict(x,eventId='a',matchId='b-c'),other])
 assert len(rows)==1 and report['blockedIdentityGroups']==2
print('PASS: order-of-play newer malformed updates, exact identity collision and independent valid fixture retention')
# Report selected dates, not all locally parsed fixtures, and retain the
# source observation time instead of treating a repeated import as fresh.
bwfrow=I['normalize'](x,now)
outside=I['normalize'](dict(x,matchId='m2',start='2026-12-20T09:00:00+07:00'),now)
other=I['normalize'](dict(x,matchId='m3',start='2026-12-01T09:00:00+07:00'),now)
selected,report=I['scope_rows']([bwfrow,outside,other],{'2026-11-30','2026-12-01'},{other['id']:{'2026-11-29'}},{'status':'ok','provider':'BWF import','date':None})
assert selected==[bwfrow] and report['parsedMatches']==3 and report['matches']==1
assert report['outsideRefreshWindow']==1 and report['rescheduleConflicts']==1 and report['status']=='partial'
assert report['byDate']=={'2026-11-30':{'matches':1,'checkedAt':bwfrow['checkedAt']}}
assert report['checkedAt']==bwfrow['checkedAt']
selected,report=I['scope_rows']([outside],{'2026-11-30'},{},{'status':'ok'})
assert not selected and report['matches']==0 and report['outsideRefreshWindow']==1 and not report['byDate'] and 'checkedAt' not in report
print('PASS: bounded BWF import scope, reschedule conflicts and original observation timestamps')
# Extend only the authorized local export; no synthetic empty boards.
day0=now.date()
base_days={day0,day0+dt.timedelta(days=1)}
future_rows=[I['normalize'](dict(x,matchId='h'+str(n),start=(day0+dt.timedelta(days=n)).isoformat()+'T09:00:00+07:00'),now) for n in (7,14,30,31)]
assert I['import_days'](base_days,day0,[])==base_days
extended=I['import_days'](base_days,day0,future_rows+[dict(future_rows[3],provider='Scores24',date=(day0+dt.timedelta(days=20)).isoformat())])
assert extended==base_days|{day0+dt.timedelta(days=n) for n in (7,14,30)}
# A merged canonical row can carry an official alias rather than the BWF ID.
alias_id=future_rows[0]['id']
archive_day=day0.isoformat()
archive={'sport':'badminton','date':archive_day,'matches':[dict(bwfrow,date=archive_day),{'id':'scores24-badminton-42','provider':'Scores24','date':archive_day,'alsoReportedBy':[{'provider':'BWF import','sourceMatchId':alias_id}]}]}
existing=I['archive_dates'](archive,archive_day,{})
assert existing=={bwfrow['id']:{archive_day},alias_id:{archive_day}}
selected,report=I['scope_rows'](future_rows,{d.isoformat() for d in extended},existing,{'status':'ok'})
assert len(selected)==2 and report['rescheduleConflicts']==1 and report['outsideRefreshWindow']==1
try:I['archive_dates'](dict(archive,sport='tennis'),archive_day,{})
except ValueError:pass
else:raise AssertionError('Wrong archive sport accepted')
print('PASS: authorized 7/14/30-day BWF horizon, alias-aware reschedule protection and archive scope')
# Public provenance must not carry credentials or arbitrary redirect paths.
for bad_source in ('https://bwf.tournamentsoftware.com/tournament/example?token=synthetic',
                   'https://bwf.tournamentsoftware.com/tournament/example#private',
                   'https://user@bwf.tournamentsoftware.com/tournament/example',
                   'https://bwf.tournamentsoftware.com:8443/tournament/example',
                   'https://bwf.tournamentsoftware.com/tournament/../private',
                   'https://bwf.tournamentsoftware.com/tournament/%2e%2e/private',
                   'https://bwf.tournamentsoftware.com/tournament/',
                   'https://bwf.tournamentsoftware.com.evil.invalid/tournament/example',
                   'http://bwf.tournamentsoftware.com/tournament/example'):
 try:I['normalize'](dict(x,source=bad_source),now)
 except ValueError:pass
 else:raise AssertionError('Unsafe official source accepted')
assert I['normalize'](dict(x,source='https://bwf.tournamentsoftware.com/tournament/example/matches'),now)['source'].endswith('/matches')
with tempfile.TemporaryDirectory() as temp:
 p=pathlib.Path(temp)/'feed.json'
 p.write_text(json.dumps({'schema':True,'authorized':True,'matches':[x]}))
 assert I['load'](p,now)[1]['status']=='failed'
 p.write_text(json.dumps({'schema':1,'authorized':True,'matches':[x]}))
 link=p.with_name('link.json');link.symlink_to(p)
 assert I['load'](link,now)[1]['status']=='failed'
 link.unlink();link.symlink_to(p.with_name('missing.json'))
 assert I['load'](link,now)[1]['status']=='failed'
 p.write_text(json.dumps({'schema':1,'authorized':True,'matches':[dict(x,source=x['source']+'?token=synthetic-secret')]}))
 rows,report=I['load'](p,now)
 assert not rows and report['status']=='partial' and 'synthetic-secret' not in json.dumps(report)
print('PASS: BWF public provenance, redacted invalid export and symlink guards')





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
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('identity','badminton_name_key','badminton_competition_key','badminton_exact_association','badminton_field_fill')]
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

# All badminton providers use strict association; never collapse different events
# merely because their labels and minute of kickoff agree.
import copy
tree=ast.parse((root/'scripts/refresh-sports-daily.py').read_text())
names={'badminton_name_key','badminton_competition_key','badminton_exact_association','badminton_merge_proofs','badminton_archive_links','badminton_reported_sources','badminton_can_merge','badminton_duplicate_review','badminton_field_fill','deduplicate'}
scope={'dt':dt,'collections':collections,'copy':copy,'re':re,'identity':lambda v:''.join(c for c in str(v).lower() if c.isalnum()),'CONTEXT':{'select_price':lambda row:row,'reverse_quote':lambda q:None,'BADMINTON_BINDING':runpy.run_path(str(root/'scripts/badminton-data-quality.py'))['row_binding_matches']}}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),'badminton-dedup','exec'),scope)
base={'id':'scores24-badminton-1','provider':'Scores24','source':'https://scores24.live/m-1','checkedAt':'2026-12-01T01:00:00Z','date':'2026-12-01','time':'10:00','start':'2026-12-01T10:00:00+07:00','a':'Alpha','b':'Beta','aId':'1','bId':'2','competition':'Open','gender':'men','discipline':'singles','status':'scheduled','score':[None,None],'prices':[None,None]}
other=dict(base,id='aiscore-badminton-2',provider='AiScore',source='https://aiscore.com/m-2',country='THA')
assert len(scope['deduplicate']([base,other]))==1
different=dict(other,competition='Other Open')
assert len(scope['deduplicate']([base,different]))==2
assert scope['badminton_duplicate_review']([base,different])['candidatePairs']==1
assert len(scope['deduplicate']([base,dict(other,start='2026-12-01T10:00:30+07:00')]))==2
assert len(scope['deduplicate']([base,dict(other,discipline='doubles')]))==2
merged=scope['deduplicate']([base,other])[0]
again=dict(base,id='scores24-badminton-3',source='https://scores24.live/m-3')
# A previously represented provider with a different event ID is not interchangeable.
assert not scope['badminton_can_merge'](merged,again)
print('PASS: strict all-provider identity, review-only duplicates and independent source provenance')

# Keep original field-level evidence rather than restamping cached country data.
target=dict(base,country='')
source=dict(base,id='badmintonapi-badminton-ev_a',provider='Badminton API',country='THA',countryBasis='provider_tournament_calendar',fieldEvidence={'country':{'provider':'Badminton API','source':'https://badmintonapi.com/documentation/calendar','checkedAt':'2026-11-30T12:00:00Z','sourceTournamentId':'tr_test'}})
scope['badminton_field_fill'](target,source)
assert target['country']=='THA' and target['fieldEvidence']['country']==source['fieldEvidence']['country']
print('PASS: retained exact field provenance during cross-source recovery')

# Placeholders are missing metadata, not actual categories or valid recovered values.
target=dict(base,country='N/A',round=' TBD ',gender='unknown',discipline='-')
source=dict(other,country='THA',round='Final',gender='men',discipline='singles')
assert scope['badminton_exact_association'](target,source)
scope['badminton_field_fill'](target,source)
assert (target['country'],target['round'],target['gender'],target['discipline'])==('THA','Final','men','singles')
blank=dict(base,country='',round='');scope['badminton_field_fill'](blank,dict(other,country='unknown',round='N/A'))
assert blank['country']=='' and blank['round']==''
assert not scope['badminton_exact_association'](target,dict(other,gender='women'))
# A malformed score or awarded outcome cannot create game evidence or abort the refresh.
completed=dict(base,status='completed',winner=1,score=['2','0'],periodScores=[[],[]])
valid=dict(other,status='completed',winner=1,score=['2','0'],periodScores=[['21','21'],['15','17']])
for score in (2,'20',[2,True],[2,9]):
 invalid=dict(completed,score=score);scope['badminton_field_fill'](invalid,dict(valid,score=score));assert invalid['periodScores']==[[],[]]
awarded=dict(completed,statusDetail='Awarded');scope['badminton_field_fill'](awarded,valid);assert awarded['periodScores']==[[],[]]
print('PASS: placeholder-aware exact association, missing field recovery, malformed scores and awarded guards')

# A valid repeated event outside the requested Bangkok day still conflicts
# with the same source ID inside that day; partial metadata cannot claim full coverage.
result_raw={'id':'ev_audit','status':'finished','team_event':False,'discipline':'MS','start':'2026-11-29T20:00:00Z','tournament':{'id':'tr_test','name':'Synthetic test event'},'side1':{'players':[{'id':'pl_a','name':'Test A'}]},'side2':{'players':[{'id':'pl_b','name':'Test B'}]},'sets':[2,0],'games':[[21,15],[21,17]],'winner':1}
clock=dt.datetime.fromisoformat('2026-11-30T15:00:00+00:00');meta={'as_of':clock.isoformat()}
rows,report=Y['collect'](clock,{'2026-11-30'},fetch=lambda:{'data':[result_raw,dict(result_raw,start='2026-11-28T20:00:00Z')],'meta':meta},enabled=True)
assert not rows and report['conflictingIds']==1 and report['status']=='partial'
for marker in ({'total':2},{'total_pages':2},{'next_cursor':'more'}):
 rows,report=Y['collect'](clock,{'2026-11-30'},fetch=lambda:{'data':[result_raw],'meta':dict(meta,**marker)},enabled=True)
 assert len(rows)==1 and report['paginationIncomplete'] and report['status']=='partial'
print('PASS: result pagination and conflicting source IDs across requested day boundaries')

# Recovery cannot restamp invalid or independently unbound field proof.
clean=dict(base,country='',round='',fieldEvidence='damaged')
src=dict(other,country='THA',round='Final',fieldEvidence={'country':{'provider':'AiScore','source':other['source'],'checkedAt':'invalid'}})
scope['badminton_field_fill'](clean,src)
assert clean['country']=='' and clean['round']=='Final' and clean['fieldEvidence']['round']['provider']=='AiScore'
for invalid in (dict(other,checkedAt='invalid'),dict(other,checkedAt='2026-12-01T12:00:00'),dict(other,fieldEvidence='damaged')):
 t=dict(base,country='');scope['badminton_field_fill'](t,invalid);assert t['country']==''
proof={'provider':'Badminton API','source':'https://example.invalid/source','checkedAt':'2026-11-30T12:00:00Z'}
src=dict(other,country='THA',fieldEvidence={'country':proof})
t=dict(base,country='');scope['badminton_field_fill'](t,src);assert t['country']==''
src['alsoReportedBy']=[dict(proof)];scope['badminton_field_fill'](t,src)
assert t['country']=='THA' and t['fieldEvidence']['country']==proof
# Game recovery retains original evidence rather than the current board timestamp.
prior_game_proof={'provider':'AiScore','source':other['source'],'checkedAt':'2026-11-30T12:00:00Z'}
t=dict(completed);scope['badminton_field_fill'](t,dict(valid,fieldEvidence={'periodScores':prior_game_proof}))
assert t['periodScores']==valid['periodScores'] and t['fieldEvidence']['periodScores']==prior_game_proof
boolwin=dict(completed,winner=True);scope['badminton_field_fill'](boolwin,dict(valid,winner=True));assert boolwin['periodScores']==[[],[]]
print('PASS: guarded recovery, malformed field evidence isolation and original game provenance')
# Current-hour guard must not reuse future observations or supplemental rows.
clock=dt.datetime.fromisoformat('2026-12-01T02:00:00+00:00')
for patch in (dict(checkedAt='2026-12-01T03:00:00Z'),dict(supplemental=True)):
 t=dict(base,country='',round='')
 scope['badminton_field_fill'](t,dict(other,country='THA',round='Final',**patch),now=clock)
 assert t['country']=='' and t['round']==''
t=dict(base,country='',round='')
src=dict(other,country='THA',round='Final',fieldEvidence={'country':dict(provider=other['provider'],source=other['source'],checkedAt='2026-12-01T03:00:00Z')})
scope['badminton_field_fill'](t,src,now=clock)
assert t['country']=='' and t['round']=='Final'
t=dict(base,gender='',discipline='singles')
scope['badminton_field_fill'](t,dict(other,gender='mixed'),now=clock)
assert t['gender']==''
t=dict(base,gender='',discipline='')
scope['badminton_field_fill'](t,dict(other,gender='unsupported',discipline='team'),now=clock)
assert t['gender']=='' and t['discipline']==''
print('PASS: hourly field recovery rejects future source/field timestamps, supplemental rows and unsupported categories')


# Scores24 dated board: isolate malformed rows and conflicting source IDs.
import unittest.mock as mock
import json as _json
s24=runpy.run_path(str(root/'scripts/scores24-sports.py'))
fixture24={'id':101,'slug':'test-match','teams':[{'id':1,'name':'Alpha Test'},{'id':2,'name':'Beta Test'}],'matchDate':'2026-12-01T02:00:00Z','status':{'name':'finished'},'isFinished':True,'resultScore':'2:0','winner':1,'resultScores':[{'type':1,'value':'21:15'},{'type':2,'value':'21:17'}]}
league24={'name':'Test Men Singles','slug':'test','country':{'name':'Thailand'}}
assert s24['normalize'](fixture24,league24,'badminton','stamp')['status']=='completed'
for code,pair in {'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}.items():
 row=s24['normalize'](fixture24,dict(league24,name='Synthetic Open, '+code),'badminton','stamp')
 assert (row['gender'],row['discipline'])==pair
native24=dict(fixture24,type='singles',teams=[dict(t,gender='female') for t in fixture24['teams']])
row=s24['normalize'](native24,dict(league24,name='Synthetic Open'),'badminton','stamp')
assert (row['gender'],row['discipline'])==('women','singles')
assert row['fieldEvidence']['gender']['sourceTeamIds']==['1','2']
row=s24['normalize'](dict(native24,type='doubles'),dict(league24,name='Synthetic Open'),'badminton','stamp')
assert row['gender']=='' and row['discipline']=='doubles'
for match,league in ((dict(fixture24,type='doubles'),league24),
                     (dict(fixture24,uniqueTournamentName='Synthetic Open, WS'),league24),
                     (fixture24,dict(league24,name='Synthetic Open Mixed Singles')),
                     (native24,league24)):
 row=s24['normalize'](match,league,'badminton','stamp')
 assert not row['gender'] and not row['discipline'] and row['categoryBasis'].startswith('conflicting_native_')
assert s24['normalize'](fixture24,dict(league24,name='Synthetic Open'),'badminton','stamp')['discipline']==''
print('PASS: Scores24 explicit category evidence, native match type and participant conflict guards')
assert s24['normalize'](dict(fixture24,winner=True),league24,'badminton','stamp')['status']=='unconfirmed'
for bad in (dict(fixture24,matchDate='2026-12-01T02:00:00'),dict(fixture24,teams=[{'id':1,'name':'TBD'},{'id':2,'name':'Beta Test'}]),dict(fixture24,teams=[{'id':1,'name':'Alpha Test'},{'id':'1','name':'Beta Test'}])):
 try:s24['normalize'](bad,league24,'badminton','stamp')
 except ValueError:pass
 else:raise AssertionError('Unverified badminton fixture accepted')
state24={'queries':[{'queryKey':[{'_id':'sportLeagues','path':{'sportSlug':'badminton'},'query':{'date_between[]':['2026-12-01 00:00','2026-12-01 23:59']}}],'state':{'data':{'data':[{'league':league24,'matches':[fixture24,fixture24,None,dict(fixture24,id=102),dict(fixture24,id=102,matchDate='2026-12-01T03:00:00Z'),dict(fixture24,id=103)]}]}}}]}
body24='window.__REACT_QUERY_STATE__=JSON.parse('+_json.dumps(_json.dumps(state24))+')'
with mock.patch('urllib.request.urlopen') as net:
 net.return_value.__enter__.return_value.read.return_value=body24.encode()
 rows,report=s24['fetch']('badminton','2026-12-01','stamp')
 assert net.call_count==1 and {r['id'] for r in rows}=={'scores24-badminton-101','scores24-badminton-103'} and report['status']=='partial' and len(report['rejected'])==2
assert report['categoryEvidence']['categories']=={'MS':2} and report['categoryEvidence']['categoryConflicts']==0
print('PASS: Scores24 badminton identity, timezone, duplicate quarantine and independent row recovery')

# A source correction must not overwrite a disputed previously confirmed final.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_retain_final')
exec(compile(ast.Module(body=[node],type_ignores=[]),'retain-final','exec'),scope)
retain=scope['badminton_retain_final']
prior=dict(base,status='completed',score=['2','0'],winner=1,periodScores=[['21','21'],['15','17']])
new=dict(prior,score=['1','2'],winner=2,checkedAt='2026-12-01T13:00:00Z')
saved=retain(prior,new)
assert saved['score']==prior['score'] and saved['winner'] is None and saved['checkedAt']==prior['checkedAt']
assert saved['sourceConflicts'][0]['score']==new['score'] and saved['sourceConflicts'][0]['checkedAt']==new['checkedAt']
assert prior['winner']==1 and 'sourceConflicts' not in prior
assert len(retain(saved,dict(new,checkedAt='2026-12-01T14:00:00Z'))['sourceConflicts'])==1
assert retain(saved,prior)['winner'] is None
assert retain(prior,dict(prior,checkedAt=new['checkedAt'])) is None
assert retain(prior,dict(new,aId='other')) is None
assert retain(prior,dict(new,status='live')) is None
assert retain(prior,dict(new,score=['9','0'])) is None
print('PASS: preserve original badminton final evidence, bounded contradiction history and no silent resolution')

# Empty or absent legacy conflict containers must not create phantom evidence.
for empty in (None,False,[],{}):
 r=retain(dict(prior,sourceConflicts=empty),new)
 assert len(r['sourceConflicts'])==1 and r['sourceConflicts'][0]['score']==new['score']
assert retain(dict(prior,sourceConflicts=True),new)['sourceConflicts'][0]['reason']=='previously_disputed_result'
print('PASS: no phantom previous conflict when original evidence is clean')

# Equal match totals may hide contradictory complete game observations.
# Do not let a later agreeing refresh silently erase the dispute.
first=dict(completed,periodScores=[['21','21'],['15','17']])
second=dict(valid,periodScores=[['21','21'],['16','17']])
original=copy.deepcopy(first)
scope['badminton_field_fill'](first,second)
assert first['periodScoreConflict'] is True and first['periodScores']==original['periodScores'] and first['winner']==1
fresh=dict(original);scope['badminton_field_fill'](fresh,first | {'provider':'Scores24','source':base['source'],'checkedAt':base['checkedAt']})
assert fresh['periodScoreConflict'] is True
same=dict(original);scope['badminton_field_fill'](same,dict(valid,periodScores=[[21,21],[15,17]]));assert not same.get('periodScoreConflict')
invalid=dict(original);scope['badminton_field_fill'](invalid,dict(second,periodScores=[['21','21'],['20','17']]))
assert not invalid.get('periodScoreConflict')
invalid=dict(original);scope['badminton_field_fill'](invalid,dict(second,fieldEvidence={'periodScores':{'provider':'AiScore','source':other['source'],'checkedAt':'invalid'}}))
assert not invalid.get('periodScoreConflict')
# The existing archive merge must exclude a disputed game series without
# removing the independently agreed match winner.
assert merge([{'aKey':'A','status':'completed','periodScores':first['periodScores'],'periodScoreConflict':True}],{'aKey':'A'})['periodScoreConflict']
print('PASS: conflicting complete game scores persist without invalidating agreeing match totals')
# Preserve explicit indexed holes; a later complete series may fill
# null cells, but must agree with every retained non-null cell.
for partial in ([[None,'21'],['15',None]], [[21,None],[15,17]], [[],[15,None]], [[None,None],[None,None]]):
 t=dict(completed,periodScores=copy.deepcopy(partial))
 scope['badminton_field_fill'](t,valid)
 assert t['periodScores']==valid['periodScores']
 assert t['fieldEvidence']['periodScores']['checkedAt']==valid['checkedAt']
 assert t['winner']==completed['winner'] and t['score']==completed['score']
for partial in ([[None,'20'],['15',None]], [[True,None],[15,17]], [['',None],[15,17]], [[None,None,None],[None,None]], [[-1],[15]]):
 t=dict(completed,periodScores=copy.deepcopy(partial))
 scope['badminton_field_fill'](t,valid)
 assert t['periodScores']==partial
for patch in (dict(periodScoreConflict=True),dict(statusDetail='retired'),dict(winner=2)):
 t=dict(completed,periodScores=[[None,'21'],['15',None]],**{k:v for k,v in patch.items() if k!='winner'})
 if 'winner' in patch:t['winner']=patch['winner']
 scope['badminton_field_fill'](t,valid)
 assert t['periodScores']==[[None,'21'],['15',None]]
t=dict(completed,score=['2','1'],winner=1,periodScores=[[21,None,30],[19,21,None]])
three=dict(valid,score=['2','1'],winner=1,periodScores=[[21,18,30],[19,21,29]])
scope['badminton_field_fill'](t,three)
assert t['periodScores']==three['periodScores'] and t['winner']==1
print('PASS: exact-index null game score recovery, two/three games, deuce, incompatible cells and existing conflicts')


# Rotate the existing D+2 public slot; never add a call or change other jobs.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_upcoming_jobs')
exec(compile(ast.Module(body=[node],type_ignores=[]),'upcoming-rotation','exec'),scope)
rotate=scope['badminton_upcoming_jobs'];today=dt.date(2026,12,1);clock=dt.datetime(2026,12,1,0,tzinfo=dt.timezone.utc)
work=[(provider,sport,None,None,today+dt.timedelta(days=n)) for n in (0,1,-1,2,-2,-3) for sport in ('football','badminton') for provider in ('beta','scores24')]
selected=set()
for hour in range(6):
 ordered,day=rotate(work,today,2,clock+dt.timedelta(hours=hour));selected.add(day)
 assert len(ordered)==len(work)
 assert [j for j in ordered if j[:2]!=('scores24','badminton')]==[j for j in work if j[:2]!=('scores24','badminton')]
 assert all(j in ordered for j in work if j!=('scores24','badminton',None,None,today+dt.timedelta(days=2)))
 assert ordered[ordered.index(('scores24','badminton',None,None,today))+1]==('scores24','badminton',None,None,day)
assert selected=={today+dt.timedelta(days=n) for n in range(2,8)}
assert rotate(work,today,7,clock)==(work,None)
assert rotate([],today,2,clock)==([],None)
print('PASS: rotate existing badminton upcoming board through D+2..D+7 without additional requests')

# Reusing an exact source fixture must not leak prior tournament metadata,
# participant mappings or prices into a different source edition/category.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_prior_compatible')
exec(compile(ast.Module(body=[node],type_ignores=[]),'prior-identity','exec'),scope)
compatible=scope['badminton_prior_compatible']
assert compatible(base,dict(base,checkedAt='2026-12-01T13:00:00Z',country='THA'))
assert compatible(dict(base,gender='',discipline=''),base)
for changed in (dict(base,competition='Other Open'),dict(base,gender='women'),dict(base,discipline='doubles'),dict(base,provider='Other'),dict(base,source='https://example.invalid/other'),dict(base,aId='different'),dict(base,sourceTournamentId='tr_new'),dict(base,sourceLeagueId=3),dict(base,sourceConflicts=True)):
 assert not compatible(base,changed)
assert compatible(dict(base,sourceTournamentId='tr_one'),dict(base,sourceTournamentId='tr_one'))
assert not compatible(dict(base,sourceTournamentId='tr_one'),dict(base,sourceTournamentId='tr_two'))
print('PASS: same-source retained metadata, alias and quote identity guard')
# Retain completed results even when a later exact source observation
# reports an incomplete status; only missing metadata is recoverable.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_recover_retained_final')
exec(compile(ast.Module(body=[node],type_ignores=[]),'recover-retained-final','exec'),scope)
recover_final=scope['badminton_recover_retained_final']
finished=dict(base,status='completed',winner=1,score=['2','0'],periodScores=[['21','21'],['15','17']],
              checkedAt='2026-12-01T05:00:00Z',round='',country='THA',gender='',discipline='singles')
later=dict(base,status='scheduled',checkedAt='2026-12-01T06:00:00Z',round='Final',country='Other')
clock=dt.datetime.fromisoformat('2026-12-01T07:00:00+00:00')
original=copy.deepcopy(finished)
recovered=recover_final(finished,later,clock)
assert recovered['round']=='Final' and recovered['gender']=='men' and recovered['country']=='THA'
assert recovered['fieldEvidence']['round']['checkedAt']==later['checkedAt']
assert all(recovered[k]==finished[k] for k in ('status','winner','score','periodScores','checkedAt','aId','bId'))
assert finished==original and recover_final(recovered,later,clock) is None
for patch in (dict(aId='changed'),dict(competition='Other Open'),dict(checkedAt='2026-12-01T08:00:00Z'),
              dict(checkedAt='2026-12-01T04:00:00Z'),dict(supplemental=True),dict(sourceConflicts=[{}]),
              dict(discipline='doubles'),dict(status='cancelled')):
 assert recover_final(finished,dict(later,**patch),clock) is None
print('PASS: retained final metadata recovery, exact binding, observation order, original result preserved')

# A completed observation with no score must not erase a confirmed result.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_keep_incomplete_final')
exec(compile(ast.Module(body=[node],type_ignores=[]),'keep-incomplete-final','exec'),scope)
keep=scope[node.name]
missing=dict(later,status='completed',score=[None,None],winner=None,periodScores=[[],[]])
saved=keep(finished,missing,clock)
assert saved['score']==finished['score'] and saved['winner']==1
assert saved['periodScores']==finished['periodScores'] and saved['checkedAt']==finished['checkedAt']
assert saved['incompleteFinalRetained']['checkedAt']==missing['checkedAt']
assert finished==original
assert keep(finished,dict(missing,score=['2','0']),clock)['winner']==1
for patch in (dict(score=['1','2']),dict(score=['2',None]),dict(winner=2),dict(periodScores=[[21],[10]]),
              dict(aId='changed'),dict(competition='Other Open'),dict(statusDetail='Retired'),
              dict(checkedAt='2026-12-01T04:00:00Z'),dict(checkedAt='2026-12-01T08:00:00Z'),
              dict(sourceConflicts=[{}]),dict(supplemental=True),dict(winner=True)):
 assert keep(finished,dict(missing,**patch),clock) is None
print('PASS: incomplete final retention with original score, game evidence and observation clock')



# Upcoming source observation history is independent of archive write time.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_board_observations')
exec(compile(ast.Module(body=[node],type_ignores=[]),'upcoming-observations','exec'),scope)
observations=scope['badminton_board_observations'];stamp1='2026-12-01T08:00:00Z';stamp2='2026-12-01T09:00:00Z'
first=observations({},[{'provider':'Scores24','date':'2026-12-04','status':'ok','matches':0},{'provider':'Scores24','date':'2026-12-02','status':'partial','matches':3},{'provider':'SportsAPI','date':'2026-12-05','status':'ok','matches':8}],today,stamp1)
assert first['2026-12-04']['lastUsableRows']==0 and first['2026-12-02']['lastUsableStatus']=='partial' and '2026-12-05' not in first
second=observations(first,[{'provider':'Scores24','date':'2026-12-04','status':'failed'},{'provider':'Scores24','date':'2026-12-08','status':'ok','matches':1}],today,stamp2)
assert second['2026-12-04']['attemptedAt']==stamp2 and second['2026-12-04']['lastUsableAt']==stamp1 and second['2026-12-04']['status']=='failed'
assert second['2026-12-02']==first['2026-12-02'] and first['2026-12-04']['status']=='ok'
assert '2026-12-02' not in observations(second,[],dt.date(2026,12,3),stamp2)
assert observations(None,[],today,stamp1)=={}
print('PASS: upcoming board source timestamps, failed attempts and unsampled dates')
# A distant board consumes one existing slot, only after all six near
# dates have been attempted. Cooldown also applies to failed attempts.
near={(today+dt.timedelta(days=n)).isoformat():{'attemptedAt':(clock-dt.timedelta(hours=n-2)).isoformat()} for n in range(2,8)}
ordered,distant=rotate(work,today,2,clock,near,extended=True)
assert 8<=(distant-today).days<=14 and len(ordered)==len(work)
assert [j for j in ordered if j[:2]!=('scores24','badminton')]==[j for j in work if j[:2]!=('scores24','badminton')]
after=observations(near,[{'provider':'Scores24','date':distant.isoformat(),'status':'failed'}],today,clock.isoformat())
assert distant.isoformat() in after
assert 2<=(rotate(work,today,2,clock+dt.timedelta(minutes=1),after,extended=True)[1]-today).days<=7
stale=dict(near);stale[(today+dt.timedelta(days=3)).isoformat()]={'attemptedAt':(clock-dt.timedelta(hours=9)).isoformat()}
assert rotate(work,today,2,clock,stale,extended=True)[1]==today+dt.timedelta(days=3)
later=observations(after,[{'provider':'Scores24','date':distant.isoformat(),'status':'ok','matches':2}],today,stamp1)
empty_partial=observations(later,[{'provider':'Scores24','date':distant.isoformat(),'status':'partial','matches':0}],today,stamp2)
assert empty_partial[distant.isoformat()]['lastUsableAt']==stamp1 and empty_partial[distant.isoformat()]['lastUsableRows']==2
assert (today+dt.timedelta(days=15)).isoformat() not in observations({},[{'provider':'Scores24','date':(today+dt.timedelta(days=15)).isoformat(),'status':'ok','matches':1}],today,stamp1)
print('PASS: bounded distant board rotation, near-date priority and empty partial observation guard')


# Repeated manual refreshes within the same hour must visit distinct dates;
# missing hourly runs must not permanently skip an offset. Failed attempts
# consume a turn, while malformed/future timestamps cannot starve a date.
ledger={};visited=[]
for minute in range(6):
 at=clock+dt.timedelta(minutes=minute)
 ordered,day=rotate(work,today,2,at,ledger);visited.append(day)
 assert len(ordered)==len(work)
 ledger=observations(ledger,[{'provider':'Scores24','date':day.isoformat(),'status':'failed'}],today,at.isoformat())
assert len(set(visited))==6
assert rotate(work,today,2,clock+dt.timedelta(minutes=6),ledger)[1]==visited[0]
malformed={day.isoformat():{'attemptedAt':(clock-dt.timedelta(hours=1)).isoformat()} for day in selected}
malformed['2026-12-06']={'attemptedAt':'invalid'}
assert rotate(work,today,2,clock,malformed)[1]==dt.date(2026,12,6)
malformed['2026-12-06']={'attemptedAt':(clock+dt.timedelta(days=1)).isoformat()}
assert rotate(work,today,2,clock,malformed)[1]==dt.date(2026,12,6)
assert rotate(work,today,7,clock,ledger)==(work,None)
print('PASS: least-recently-attempted upcoming date fairness under missed and repeated runs')

# Rotating away from D+2 must not make an untouched archive look newly checked.
nodes=[n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name in ('badminton_write_days','badminton_day_health')]
exec(compile(ast.Module(body=nodes,type_ignores=[]),'write-days','exec'),scope)
write_days=scope['badminton_write_days'];window=[today+dt.timedelta(days=n) for n in range(-2,3)];displaced=today+dt.timedelta(days=2);sample=today+dt.timedelta(days=4)
reports=[{'provider':'Scores24','date':sample.isoformat(),'status':'ok','matches':0},{'provider':'SportsAPI','date':displaced.isoformat(),'status':'deferred'}]
actual=write_days(window,today,sample,reports,[])
assert displaced not in actual and sample in actual and today in actual
assert displaced in write_days(window,today,sample,reports+[{'provider':'SportsAPI','date':displaced.isoformat(),'status':'ok'}],[])
assert displaced in write_days(window,today,sample,reports,[{'provider':'Scores24','date':displaced.isoformat()}])
assert sample not in write_days(window,today,sample,[{'provider':'Scores24','date':sample.isoformat(),'status':'failed'}],[])
assert write_days(window,today,None,[],[])==set(window)
assert displaced in write_days(window,today,displaced,[],[])
assert sample in write_days(window,today,sample,[],[{'provider':'Scores24','date':sample.isoformat()}])
print('PASS: preserve unsampled upcoming snapshots, retain real observed dates and actual attempts')
distant_day=today+dt.timedelta(days=14)
assert distant_day in write_days(window,today,distant_day,[{'provider':'Scores24','date':distant_day.isoformat(),'status':'ok','matches':2}],[])
assert distant_day not in write_days(window,today,distant_day,[{'provider':'Scores24','date':distant_day.isoformat(),'status':'failed'}],[])
assert distant_day in write_days(window,today,sample,[],[{'provider':'Scores24','date':distant_day.isoformat()}])
print('PASS: persist actual distant board observations without synthetic failed-date snapshots')

bwf_report={'provider':'BWF import','date':None,'status':'ok','matches':3,'byDate':{today.isoformat():{'matches':2,'checkedAt':'2026-12-01T00:00:00Z'},sample.isoformat():{'matches':1,'checkedAt':'2026-12-01T01:00:00Z'}}}
status,errors,relevant=scope['badminton_day_health'](today.isoformat(),[bwf_report],[{'provider':'BWF import','date':today.isoformat()}])
assert status=='ok' and relevant[0]['matches']==2 and relevant[0]['checkedAt']=='2026-12-01T00:00:00Z'
status,errors,relevant=scope['badminton_day_health'](displaced.isoformat(),[bwf_report],[])
assert status=='unavailable' and relevant[0]['matches']==0 and relevant[0]['checkedAt'] is None
assert bwf_report['matches']==3
print('PASS: date-specific BWF health and no false board coverage outside selected dates')


# Public Betapilive badminton board: reject contradictory IDs and invalid
# final totals without dropping independent valid matches or adding calls.
# These offline tests exercise normalized data and pagination, not HTML parsing.
import concurrent.futures,time
from zoneinfo import ZoneInfo
beta={'dt':dt,'re':re,'concurrent':concurrent,'time':time,'TZ':ZoneInfo('Asia/Bangkok'),'BETA':'https://stats.betapilive.com','SPORT_IDS':{'badminton':16},'SOURCE_ERRORS':{},'request':None,'beta_extract':None}
nodes=[n for n in ast.parse((root/'scripts/expanded-sports.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name in ('gender','outcome','beta_normalize','beta_fetch','volleyball_followup_order')]
exec(compile(ast.Module(body=nodes,type_ignores=[]),'beta-offline','exec'),beta)
B=beta['beta_normalize'];stage={'title':'Test Men Singles','tournament':{'country':{'title':'Thailand'}}}
game={'id':'100','slug':'sample','sportId':16,'home':{'id':'1','title':'Alpha'},'away':{'id':'2','title':'Beta'},'startsAt':int(dt.datetime(2026,12,2,2,tzinfo=dt.timezone.utc).timestamp()),'status':'finished','scoreHome':2,'scoreAway':0,'winner':1}
assert B(game,stage,'badminton',stamp1)['winner']==1
assert (B(game,stage,'badminton',stamp1)['gender'],B(game,stage,'badminton',stamp1)['discipline'])==('men','singles')
for code,pair in {'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}.items():
 row=B(game,dict(stage,title='Synthetic Open, '+code),'badminton',stamp1)
 assert (row['gender'],row['discipline'])==pair and row['categoryBasis']=='explicit_native_stage_category'
native=dict(game,home=dict(game['home'],gender='female'),away=dict(game['away'],gender='female'))
row=B(native,dict(stage,title='Synthetic Open Singles'),'badminton',stamp1)
assert row['gender']=='women' and row['genderBasis']=='both_explicit_native_participant_gender_fields'
assert B(native,dict(stage,title='Synthetic Open Doubles'),'badminton',stamp1)['gender']==''
assert B(game,dict(stage,title='Synthetic Open Mixed'),'badminton',stamp1)['discipline']==''
for title in ('Synthetic Open, MS WD','Synthetic Open Mixed Singles','Synthetic Open Men Women Doubles'):
 row=B(game,dict(stage,title=title),'badminton',stamp1)
 assert not row['gender'] and not row['discipline'] and row['categoryBasis']=='conflicting_native_stage_category'
row=B(native,stage,'badminton',stamp1)
assert row['categoryBasis']=='conflicting_native_participant_gender' and not row['gender'] and not row['discipline']
row=B(dict(game,stage={'title':'Other event'}),stage,'badminton',stamp1)
assert row['categoryBasis']=='conflicting_native_stage_category'
generic=dict(stage,title='Synthetic Open')
row=B(dict(game,category='WD'),generic,'badminton',stamp1)
assert (row['gender'],row['discipline'])==('women','doubles') and row['categoryBasis']=='explicit_native_match_or_stage_fields'
row=B(dict(game,discipline='singles'),dict(generic,gender='female'),'badminton',stamp1)
assert (row['gender'],row['discipline'])==('women','singles')
row=B(dict(game,category='MD'),dict(generic,discipline='singles'),'badminton',stamp1)
assert not row['gender'] and not row['discipline'] and row['categoryBasis']=='conflicting_native_stage_category'
row=B(dict(game,category=1,gender=2,type='singles'),generic,'badminton',stamp1)
assert not row['gender'] and not row['discipline']
print('PASS: explicit Betapilive badminton category parsing and native singles gender agreement')
# Round fields are separate from category, title and stage identity.
for raw,expected in [('Round of 32','Round of 32'),({'name':'Quarterfinals'},'Quarter-final'),
                     ('Qualifying round 2','Qualification round 2'),('Final','Final')]:
 row=B(dict(game,round=raw),stage,'badminton',stamp1)
 assert row['round']==expected and row['fieldEvidence']['round']['checkedAt']==stamp1
 assert row['fieldEvidence']['round']['sourceMatchId']==row['id']
assert B(dict(game,round='Semi-final'),dict(stage,roundName='Semifinals'),'badminton',stamp1)['round']=='Semi-final'
row=B(dict(game,round='Final'),dict(stage,roundName='Round of 16'),'badminton',stamp1)
assert not row.get('round') and row['roundBasis']=='conflicting_native_round_fields'
for raw in (2,True,'2026','Game 1','Super 300','Round of 8',{'id':4}):
 assert not B(dict(game,round=raw),stage,'badminton',stamp1).get('round')
assert not B(dict(game,round='Final',roundName=2),stage,'badminton',stamp1).get('round')
assert not B(game,dict(stage,title='Test Men Singles - Final'),'badminton',stamp1).get('round')
assert not B(dict(game,round='Final',stage={'title':'Other event'}),stage,'badminton',stamp1).get('round')
for patch in (dict(roundBasis='conflicting_native_round_fields'),):
 t=dict(base,round='',**patch)
 scope['badminton_field_fill'](t,dict(other,round='Final'))
 assert t['round']==''
 t=dict(base,round='')
 scope['badminton_field_fill'](t,dict(other,round='Final',**patch))
 assert t['round']==''
print('PASS: exact native round fields, provenance, unsupported and contradictory labels, retained recovery quarantine')

for bad in (dict(game,scoreHome=3),dict(game,scoreAway=True),dict(game,winner=True)):
 assert B(bad,stage,'badminton',stamp1)['status']=='unconfirmed'
for bad in (dict(game,home={'id':'1','title':'TBD'}),dict(game,away={'id':1,'title':'Beta'}),dict(game,startsAt=True)):
 try:B(bad,stage,'badminton',stamp1)
 except ValueError:pass
 else:raise AssertionError('Badminton placeholder/identity accepted')
# Mock the existing two public page requests; duplicate rows from page
# boundaries must not silently overwrite a different observation.
page1={'pageCount':2,'gamesCount':4,'startIndex':0,'stages':[{'stage':stage,'games':[game,dict(game,id='101'),None]}]}
page2={'pageCount':2,'gamesCount':4,'startIndex':3,'stages':[{'stage':stage,'games':[game,dict(game,id='101',scoreHome=0,scoreAway=2,winner=2),dict(game,id='102')]}]}
calls=[]
def beta_request(url):
 calls.append(url);return (page2,stamp2) if '?page=' in url else (page1,stamp1)
with mock.patch.dict(beta['beta_fetch'].__globals__,{'request':beta_request,'beta_extract':lambda body,*args:body,'SOURCE_ERRORS':{}}):
 rows,report=beta['beta_fetch']('badminton','2026-12-02')
assert len(calls)==2 and {r['id'] for r in rows}=={'betapilive-badminton-100','betapilive-badminton-102'} and report['status']=='partial' and len(report['rejected'])==2
assert all(r['checkedAt']==stamp2 for r in rows)
print('PASS: Betapilive badminton strict participant/result validation and duplicate-page isolation')

# Actual observed provider formatting patterns (synthetic participant names).
full_names=dict(base,a='Given Alpha',b='Other Beta',competition='Test Masters',discipline='singles')
comma_names=dict(other,a='Alpha, Given',b='Beta, Other',competition='Test Masters, Singles',discipline='singles')
assert scope['badminton_exact_association'](full_names,comma_names)
merged_names=scope['deduplicate']([full_names,comma_names]);assert len(merged_names)==1
assert merged_names[0]['alsoReportedBy'][0]['sourceMatchId'] in (full_names['id'],comma_names['id'])
for bad in (dict(comma_names,a='Alpha G.'),dict(comma_names,competition='Test Masters 2027, Singles'),dict(comma_names,competition='Test Masters, Doubles'),dict(comma_names,start='2026-12-01T10:10:00+07:00')):
 assert not scope['badminton_exact_association'](full_names,bad)
assert len(scope['deduplicate']([full_names,comma_names,dict(comma_names,id='aiscore-badminton-3',source='https://aiscore.com/m-3')]))==3
assert len(scope['deduplicate']([full_names,dict(comma_names,a=comma_names['b'],b=comma_names['a'],aId='2',bId='1')]))==1
assert not scope['badminton_exact_association'](dict(full_names,gender='women'),dict(comma_names,competition='Test Masters Men Singles',gender=''))
print('PASS: explicit comma-name and tournament category formatting, exact kickoff and bilateral uniqueness')

# Source fixture, participant and tournament IDs survive a completed-row
# promotion, and inherited links follow the canonical A/B orientation.
left=dict(base,sourceLeagueId='league-left',sourceTournamentId='edition-left')
right=dict(other,id='sportsapi-badminton-20',provider='SportsAPI',status='completed',winner=1,score=['2','0'],sourceLeagueId='league-right',sourceTournamentId='edition-right',alsoReportedBy=[{'provider':'Third','source':'https://example.invalid/third','checkedAt':stamp1,'sourceMatchId':'third-badminton-1','teamIds':['third-a','third-b']}])
result=scope['deduplicate']([left,right]);assert len(result)==1
r=result[0];assert r['status']=='completed'
p={v['provider']:v for v in r['alsoReportedBy']}
assert p['Scores24']['sourceMatchId']==left['id'] and p['Scores24']['sourceLeagueId']=='league-left' and p['Scores24']['teamIds']==['1','2']
assert p['Third']['teamIds']==['third-a','third-b']
# Force the second input to sort later, with a reversed source orientation.
reverse=dict(base,id='sportsapi-badminton-10',provider='SportsAPI',source='https://example.invalid/sportsapi',a=base['b'],b=base['a'],aId='s-b',bId='s-a',alsoReportedBy=[{'provider':'Third','source':'https://example.invalid/third','checkedAt':stamp1,'sourceMatchId':'third-badminton-1','teamIds':['third-b','third-a']}])
r=scope['deduplicate']([base,reverse])[0];p={v['provider']:v for v in r['alsoReportedBy']}
assert p['SportsAPI']['teamIds']==['s-a','s-b'] and p['Third']['teamIds']==['third-a','third-b']
print('PASS: retain source fixture, tournament and side-aligned inherited mapping evidence')

# A board URL is not a fixture ID. A changed or conflicted archived binding
# must not authorize a second merge, even when participants and kickoff agree.
r=scope['deduplicate']([base,reverse])[0]
assert scope['badminton_can_merge'](r,reverse)
assert not scope['badminton_can_merge'](r,dict(reverse,id='sportsapi-badminton-11'))
assert not scope['badminton_can_merge'](r,dict(reverse,aId='changed-side'))
assert not scope['badminton_can_merge'](r,dict(reverse,bId='changed-side'))
aligned=dict(reverse,a=reverse['b'],b=reverse['a'],aId=reverse['bId'],bId=reverse['aId'])
assert scope['badminton_can_merge'](r,aligned)
assert not scope['badminton_can_merge'](r,dict(aligned,aId='changed-side'))
for key in ('sourceLeagueId','sourceTournamentId'):
 archived=scope['deduplicate']([base,dict(reverse,**{key:'edition-1'})])[0]
 assert scope['badminton_can_merge'](archived,dict(reverse,**{key:'edition-1'}))
 assert not scope['badminton_can_merge'](archived,dict(reverse,**{key:'edition-2'}))
 assert len(scope['deduplicate']([archived,dict(reverse,**{key:'edition-2'})]))==2
third={'provider':'Third','source':'https://example.invalid/shared-board','checkedAt':stamp1,'sourceMatchId':'third-badminton-1','teamIds':['third-a','third-b'],'sourceTournamentId':'edition-1'}
left=dict(base,alsoReportedBy=[third])
right=dict(other,alsoReportedBy=[dict(third,sourceTournamentId='edition-2')],status='completed',score=['2','0'],winner=1)
r=scope['deduplicate']([left,right])[0]
proof=next(p for p in r['alsoReportedBy'] if p['provider']=='Third')
assert proof['mappingConflict'] and 'sourceMatchId' not in proof and 'teamIds' not in proof
assert not scope['badminton_can_merge'](r,dict(base,provider='Third',source=third['source'],id=third['sourceMatchId']))
# A prior conflict from either input remains sticky after canonical promotion.
for a,b in ((dict(base,alsoReportedBy=[proof]),dict(other,alsoReportedBy=[third])),(dict(base,alsoReportedBy=[third]),dict(other,alsoReportedBy=[proof]))):
 result=scope['deduplicate']([a,b])
 assert len(result)==1
 p=next(p for p in result[0]['alsoReportedBy'] if p['provider']=='Third')
 assert p['mappingConflict'] and 'sourceMatchId' not in p
# A complete direct ID cannot silently overwrite inherited conflicting IDs.
inherited={'provider':base['provider'],'source':base['source'],'checkedAt':stamp1,'sourceMatchId':base['id'],'teamIds':['wrong','2']}
contradictory=dict(other,alsoReportedBy=[inherited],status='completed',score=['2','0'],winner=1)
assert not scope['badminton_can_merge'](base,contradictory)
separate=scope['deduplicate']([base,contradictory])
assert len(separate)==2 and {v['id'] for v in separate}=={base['id'],other['id']}
assert next(v for v in separate if v['id']==base['id'])['status']==base['status']
print('PASS: sticky badminton mapping conflicts, source board identity and canonical promotion')

# Initial-name candidates are review only. Exact fixture linkage is unchanged.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_initial_review')
exec(compile(ast.Module(body=[node],type_ignores=[]),'initial-review','exec'),scope)
review=scope['badminton_initial_review']
long=dict(base,a='Given Alpha',b='Other Beta',competition='Test Masters')
short=dict(other,a='Alpha G.',b='Beta O.',competition='Test Masters, Singles')
assert review([long,short])['uniqueReviewPairs']==1
assert len(scope['deduplicate']([long,short]))==2
assert review([long,dict(short,a='Alpha, Given',b='Beta, Other')])['candidatePairs']==0
assert review([long,dict(short,start='2026-12-01T10:01:00+07:00')])['candidatePairs']==0
assert review([long,dict(short,competition='Test Masters Women Singles')])['candidatePairs']==0
assert review([long,short,dict(short,id='aiscore-badminton-9')])['ambiguousPairs']==2
assert review([long,dict(short,a='Beta O.',b='Alpha G.')])['examples'][0]['reversed'] is True
assert review([long,dict(short,discipline='doubles')])['candidatePairs']==0
assert review([dict(long,alsoReportedBy=[{'provider':short['provider']}]),short])['candidatePairs']==0
assert review([dict(long,discipline=''),dict(short,discipline='',competition='Test Masters')])['candidatePairs']==0
assert review([dict(long,discipline='unknown'),dict(short,discipline='singles')])['candidatePairs']==1
assert review([long,dict(short,status='withdrawn')])['candidatePairs']==0
assert review([dict(long,alsoReportedBy=[{'provider':'Third','mappingConflict':True}]),short])['candidatePairs']==0
assert review([long,dict(short,id=long['id'])])['candidatePairs']==0
print('PASS: review-only initial aliases, bilateral uniqueness, explicit singles evidence and disputed identity guards')

# Repeated refreshes of the same canonical source must not grow alias
# lists or silently clear conflicts, even when there is no new cross-source row.
link={'provider':'Third','source':'https://example.invalid/archive','checkedAt':stamp1,'sourceMatchId':'third-badminton-1','teamIds':['third-a','third-b']}
current=dict(base,alsoReportedBy=[link])
prior=dict(base,alsoReportedBy=[copy.deepcopy(link)])
for _ in range(5):
 current['alsoReportedBy']=scope['badminton_archive_links'](current,prior)
 assert len(current['alsoReportedBy'])==1 and current['alsoReportedBy'][0]['sourceMatchId']==link['sourceMatchId']
prior['alsoReportedBy']=[dict(link,teamIds=['different','third-b'])]
current['alsoReportedBy']=scope['badminton_archive_links'](current,prior)
assert len(current['alsoReportedBy'])==1 and current['alsoReportedBy'][0]['mappingConflict']
assert scope['deduplicate']([current])[0]['alsoReportedBy']==current['alsoReportedBy']
# Existing field evidence cannot be copied from a disputed association.
field={'provider':'Third','source':link['source'],'checkedAt':stamp1}
target=dict(base,country='')
source=dict(other,country='THA',fieldEvidence={'country':field},alsoReportedBy=current['alsoReportedBy'])
scope['badminton_field_fill'](target,source)
assert target['country']==''
source=dict(other,country='THA',fieldEvidence={'country':field},alsoReportedBy=[link])
target=dict(base,country='',alsoReportedBy=current['alsoReportedBy'])
scope['badminton_field_fill'](target,source)
assert target['country']==''
print('PASS: same-source archive refresh mapping reconciliation and disputed field recovery guard')

# Preserve source-specific last usable timestamps when free quota is exhausted,
# without treating a fresh archive write or rejected response as a new result.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_source_history')
import copy
source_scope={'dt':dt,'copy':copy}
exec(compile(ast.Module(body=[node],type_ignores=[]),'source-observation-history','exec'),source_scope)
source_history=source_scope[node.name]
day=dt.date(2026,12,2);t1='2026-12-02T10:00:00+07:00';t2='2026-12-02T11:00:00+07:00';t3='2026-12-02T12:00:00+07:00'
sa={'provider':'SportsAPI','date':day.isoformat(),'status':'ok','matches':86}
ba={'provider':'Badminton API','date':None,'scope':'yesterday UTC results only','status':'partial','matches':2,'checkedAt':t1}
one=source_history({},[sa,ba],day,t1)
a_key='SportsAPI|2026-12-02|board';b_key='Badminton API|-|yesterday UTC results only'
assert one[a_key]['lastUsableRows']==86 and one[b_key]['lastUsableRows']==2
two=source_history(one,[dict(sa,status='deferred',matches=0),dict(ba,matches=0,checkedAt=t2)],day,t2)
assert two[a_key]['status']=='deferred' and two[a_key]['attemptedAt']==t2 and two[a_key]['lastUsableAt']==t1
assert two[b_key]['lastUsableAt']==t1 and two[b_key]['lastUsableRows']==2
assert one[a_key]['status']=='ok'
three=source_history(two,[dict(sa,matches=0),dict(ba,matches=3,checkedAt='2026-12-02T09:00:00+07:00'),dict(sa,scope='player_search'),dict(sa,date='2026-12-10')],day,t3)
assert three[a_key]['lastUsableAt']==t3 and three[a_key]['lastUsableRows']==0
assert three[b_key]['lastUsableAt']==t1 and len(three)==2
assert a_key not in source_history(three,[],day+dt.timedelta(days=8),t3)
print('PASS: source observation history, quota deferrals, rejected rows, empty dated boards and bounded dates')
distant=(day+dt.timedelta(days=14)).isoformat()
far=source_history({},[dict(sa,provider='Scores24',date=distant,matches=3),dict(sa,date=distant),dict(sa,provider='Scores24',date=(day+dt.timedelta(days=15)).isoformat())],day,t1)
assert len(far)==1 and far['Scores24|'+distant+'|board']['lastUsableRows']==3
assert source_history(far,[],day,t2)==far
print('PASS: distant public board health retains only Scores24 date scope')



# Explicit doubles partner reordering is a review signal, not proof that
# two providers refer to the same fixture or individual player identities.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_doubles_order_review')
exec(compile(ast.Module(body=[node],type_ignores=[]),'doubles-review','exec'),scope)
review=scope['badminton_doubles_order_review']
pair_a=dict(base,a='Given Alpha / Other Beta',b='First Gamma / Last Delta',discipline='doubles',competition='Test Masters')
pair_b=dict(other,a='Other Beta + Given Alpha',b='Last Delta + First Gamma',discipline='doubles',competition='Test Masters Men Doubles')
result=review([pair_a,pair_b])
assert result['uniqueReviewPairs']==1 and not result['examples'][0]['reversed']
assert len(scope['deduplicate']([pair_a,pair_b]))==2
result=review([pair_a,dict(pair_b,a=pair_b['b'],b=pair_b['a'])])
assert result['uniqueReviewPairs']==1 and result['examples'][0]['reversed']
assert review([pair_a,pair_b,dict(pair_b,id='aiscore-badminton-99')])['ambiguousPairs']==2
for bad in (dict(pair_b,a='O. Beta + Given Alpha'),dict(pair_b,a='Given Alpha + Given Alpha'),
            dict(pair_b,b='Given Alpha + Last Delta'),dict(pair_b,discipline='singles'),
            dict(pair_b,gender='women'),dict(pair_b,competition='Other Open Men Doubles'),
            dict(pair_b,start='2026-12-01T10:00:30+07:00'),dict(pair_b,status='withdrawn'),
            dict(pair_b,sourceConflicts=[{}]),dict(pair_b,alsoReportedBy=[{'provider':'Third','mappingConflict':True}])):
 assert review([pair_a,bad])['candidatePairs']==0
assert review([dict(pair_a,alsoReportedBy=[{'provider':pair_b['provider']}]),pair_b])['candidatePairs']==0
assert review([pair_a,dict(pair_b,a=pair_a['a'],b=pair_a['b'])])['candidatePairs']==0
print('PASS: doubles full-name pair order review, bilateral uniqueness, exact kickoff, category and conflict guards')


# Preserve true observation times when a public board falls back to cache.
base_url=beta['BETA']+'/badminton/2026-12-02'
with mock.patch.dict(beta['beta_fetch'].__globals__,{'request':beta_request,'beta_extract':lambda body,*args:body,'SOURCE_ERRORS':{base_url:'Conservative source request budget reached; deferred to next hour'}}):
 cached_rows,cached_report=beta['beta_fetch']('badminton','2026-12-02')
assert cached_rows and cached_report['status']=='partial'
assert cached_report['retainedObservation'] is True
assert cached_report['checkedAt']==min((stamp1,stamp2),key=dt.datetime.fromisoformat)
import hashlib
ai_scope={'AI':'https://www.aiscore.com','hashlib':hashlib,'SOURCE_ERRORS':{'https://www.aiscore.com/en/today-matches/badminton':'Source temporarily unavailable: HTTP 403'},'request':lambda url:(b'cached',t1),'aiscore_extract':lambda body,sport,checked:([{'id':'test'}],{'provider':'AiScore','status':'ok','checkedAt':checked})}
node=next(n for n in ast.parse((root/'scripts/expanded-sports.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='aiscore_fetch')
exec(compile(ast.Module(body=[node],type_ignores=[]),'ai-offline','exec'),ai_scope)
_,ai_report=ai_scope['aiscore_fetch']('badminton')
assert ai_report['status']=='partial' and ai_report['retainedObservation'] and ai_report['checkedAt']==t1 and ai_report['matches']==1
_,other_report=ai_scope['aiscore_fetch']('football')
assert other_report['status']=='ok' and 'retainedObservation' not in other_report
old_beta={'provider':'Betapilive','date':day.isoformat(),'status':'ok','matches':30,'checkedAt':t1}
beta_key='Betapilive|2026-12-02|board'
ledger=source_history({},[old_beta],day,t1)
ledger=source_history(ledger,[dict(old_beta,status='partial',matches=40,checkedAt=t2,retainedObservation=True)],day,t2)
assert ledger[beta_key]['attemptedAt']==t2 and ledger[beta_key]['lastUsableAt']==t1 and ledger[beta_key]['lastUsableRows']==30
assert not any('lastUsableAt' in v for v in source_history({},[ai_report],day,t2).values())
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_public_failure_status')
exec(compile(ast.Module(body=[node],type_ignores=[]),'public-failure','exec'),source_scope)
classify=source_scope[node.name]
for msg in ('Conservative source request budget reached; deferred to next hour','Source frequency limit; retry after 2026-12-02T12:00:00+07:00','Source returned HTTP 429; respecting Retry-After','Deferred to next hourly update: time budget reached','Page deferred to next hourly update'):
 assert classify(TimeoutError(msg))=='deferred'
assert classify(TimeoutError('network timed out'))=='failed'
assert classify(ValueError('Conservative source request budget reached'))=='failed'
print('PASS: public badminton source deferrals, true page timestamps, cache retention and freshness history')


# A missing second page must not mark the freshly loaded first page as
# retained cache. Explicitly report the observed page and row shortfalls.
missing_url=base_url+'?page=2'
def first_only(url):
 if url==missing_url:
  beta['SOURCE_ERRORS'][url]='Conservative source request budget reached; deferred to next hour'
  raise TimeoutError(beta['SOURCE_ERRORS'][url])
 return page1,stamp1
with mock.patch.dict(beta['beta_fetch'].__globals__,{'request':first_only,'beta_extract':lambda body,*args:body,'SOURCE_ERRORS':{}}):
 partial_rows,partial_report=beta['beta_fetch']('badminton','2026-12-02')
assert partial_rows and partial_report['status']=='partial'
assert partial_report['missingPages']==[2] and partial_report['missingPageCount']==1
assert partial_report['retainedPages']==[] and not partial_report['retainedObservation']
assert partial_report['pageCoveragePct']==50.0
assert partial_report['advertisedRowShortfall']==4-len(partial_rows)
assert partial_report['checkedAt']==stamp1
ledger=source_history({},[partial_report],day,t3)
# The observed stamp is retained when eligible, not the later archive time.
assert ledger[beta_key]['lastUsableAt']==stamp1
with mock.patch.dict(beta['beta_fetch'].__globals__,{'request':beta_request,'beta_extract':lambda body,*args:body,'SOURCE_ERRORS':{missing_url:'Source temporarily unavailable: HTTP 503'}}):
 _,retained_report=beta['beta_fetch']('badminton','2026-12-02')
assert retained_report['retainedPages']==[2] and retained_report['missingPages']==[]
assert retained_report['retainedObservation'] and retained_report['pageCoveragePct']==100.0
assert retained_report['status']=='partial'
print('PASS: distinguish missing versus retained badminton pages and preserve genuine partial observations')


# Numbered Scores24 badminton game evidence must not be shifted by
# source ordering, gaps, duplicate entries or contradictory final totals.
league24={'name':'Test Men Singles','slug':'test'}
def game_row(values,**changes):
 return s24['normalize'](dict(fixture24,resultScores=values,**changes),league24,'badminton',t1)
ordered=[{'type':1,'value':'21:15'},{'type':2,'value':'21:17'}]
assert game_row(ordered[::-1])['periodScores']==[['21','21'],['15','17']]
assert game_row(ordered+[ordered[0]])['periodScores']==[['21','21'],['15','17']]
assert game_row(ordered[:1])['periodScores']==[['21'],['15']]
for bad in ([ordered[1]], [{'type':1,'value':'31:15'}],[{'type':1,'value':'21:20'}],None):
 assert game_row(bad)['periodScores']==[[],[]]
for bad in (ordered+[{'type':2,'value':'21:18'}],ordered+[{'type':3,'value':'21:12'}],
            [{'type':1,'value':'15:21'},{'type':2,'value':'17:21'}]):
 row=game_row(bad)
 assert row['periodScores']==[[],[]] and row['periodScoreConflict'] and row['winner']==1
live=game_row([ordered[0],{'type':2,'value':'11:9'}],isFinished=False,isLive=True,status={'name':'live'},resultScore='1:0')
assert live['status']=='live' and live['periodScores']==[['21','11'],['15','9']]
assert game_row(ordered,isFinished=False,status={'name':'not started'})['periodScores']==[[],[]]
print('PASS: numbered Scores24 badminton games, contiguous prefixes, duplicate conflicts and live game scores')


# Diagnostic counts use the existing board response only, never generate
# missing prices or count quarantined fixtures as verified coverage.
price_markets=[{'name':'w1','value':1.8,'bookmaker':{'name':'Book A'}},{'name':'w2','value':2.1,'bookmaker':{'name':'Book A'}}]
price_fixture=dict(fixture24,isFinished=False,status={'name':'scheduled'},markets=price_markets)
price_row=s24['normalize'](price_fixture,league24,'badminton',t1)
def price_audit(markets):
 counters={}
 q=s24['badminton_board_quotes'](dict(price_fixture,markets=markets),price_row,'https://example.invalid',t1,counters)
 return q,counters
q,c=price_audit(price_markets)
assert len(q)==1 and c['openFixtures']==1 and c['fixturesWithVerifiedPairs']==1
for markets,key in ((None,'noMarkets'),(17,'invalidMarketContainer'),([{'name':'other'}],'noWinnerMarket'),
                     ([{'name':'w1','value':1.8}],'missingBookmakerRecords'),
                     ([dict(price_markets[0],phase='opening')],'nonCurrentRecords'),
                     ([dict(price_markets[0],value=True)],'invalidPriceRecords'),
                     ([price_markets[0]],'incompleteBookmakerGroups'),
                     (price_markets+[dict(price_markets[0],value=1.9)],'conflictingBookmakerGroups')):
 q,c=price_audit(markets)
 assert not q and c[key]==1
assert 'fixturesWithVerifiedPairs' not in c
board_rows=[price_fixture,price_fixture,dict(price_fixture,id=102,markets=None),
            dict(price_fixture,id=103),dict(price_fixture,id=103,matchDate='2026-12-01T03:00:00Z')]
test_state={'queries':[{'queryKey':[{'_id':'sportLeagues','path':{'sportSlug':'badminton'},'query':{'date_between[]':['2026-12-01 00:00','2026-12-01 23:59']}}],'state':{'data':{'data':[{'league':league24,'matches':board_rows}]}}}]}
test_body='window.__REACT_QUERY_STATE__=JSON.parse('+_json.dumps(_json.dumps(test_state))+')'
with mock.patch('urllib.request.urlopen') as net:
 net.return_value.__enter__.return_value.read.return_value=test_body.encode()
 rows,report=s24['fetch']('badminton','2026-12-01',t1)
 assert net.call_count==1 and len(rows)==2
 audit=report['priceGapAudit']
 assert audit['openFixtures']==2 and audit['fixturesWithVerifiedPairs']==1 and audit['noMarkets']==1
 assert audit['winnerMarketRecords']==2
print('PASS: badminton price-gap audit excludes duplicate and quarantined fixtures and uses existing board request only')

# With an unchanged current board size, try missing/retained pages first.
# A changed board size must discard stale ordering hints.
prior={'pagesExpected':4,'pageProofs':[{'page':1,'retainedObservation':False},{'page':2,'retainedObservation':False},{'page':3,'retainedObservation':True}],'followupPageOrder':[2,3,4]}
order=beta['volleyball_followup_order']
assert order(4,prior)==[3,4,2]
assert order(3,prior)==[2,3]
assert order(4,None)==[2,3,4]
assert order(4,dict(prior,followupPageOrder=[3,4,2]))==[4,3,2]
# Existing page-one request still validates the board; follow-up pages
# remain inside the same request function and are attempted at most once.
test_calls=[]
def missing_first_request(url):
 test_calls.append(url)
 page=int(url.rsplit('=',1)[1]) if '?page=' in url else 1
 if page==4:raise TimeoutError('Source returned HTTP 429; respecting Retry-After')
 return {'pageCount':4,'gamesCount':4,'startIndex':page-1,'stages':[{'stage':stage,'games':[dict(game,id=str(200+page))]}]},stamp1
with mock.patch.dict(beta['beta_fetch'].__globals__,{'request':missing_first_request,'beta_extract':lambda body,*args:body,'SOURCE_ERRORS':{}}):
 recovered,report=beta['beta_fetch']('badminton','2026-12-02',previous=prior)
assert test_calls==[base_url,base_url+'?page=3',base_url+'?page=4',base_url+'?page=2']
assert len(recovered)==3 and report['missingPages']==[4] and report['followupPageOrder']==[3,4,2]
assert report['status']=='partial' and report['pagesLoaded']==3
print('PASS: missing badminton pages prioritized within existing request slots; changed bounds reset prior order')

# Persist exact-date recovery hints without claiming fresh board observations.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_beta_page_history')
page_scope={'dt':dt}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(root),'exec'),page_scope)
page_history=page_scope[node.name]
day=dt.date(2026,12,2);date=day.isoformat()
obs={'provider':'Betapilive','date':date,'status':'partial','pagesExpected':3,'pageProofs':[{'page':1,'retainedObservation':False},{'page':2,'retainedObservation':True}],'followupPageOrder':[3,2]}
saved=page_history({},[obs],day,stamp1)
assert saved[date]['lastBoardAttemptAt']==stamp1 and saved[date]['followupPageOrder']==[3,2]
for status in ('deferred','failed'):
 assert page_history(saved,[dict(obs,status=status)],day,stamp2)==saved
assert page_history(saved,[],day,stamp2)==saved
assert page_history(saved,[dict(obs,pageProofs=[{'page':1,'retainedObservation':False},{'page':1,'retainedObservation':False}])],day,stamp2)==saved
assert page_history(saved,[dict(obs,pagesExpected=101)],day,stamp2)==saved
assert page_history(saved,[dict(obs,provider='Scores24')],day,stamp2)==saved
assert page_history(saved,[],day+dt.timedelta(days=8),stamp2)=={}
new=page_history(saved,[dict(obs,pagesExpected=2,pageProofs=[{'page':1,'retainedObservation':False}],followupPageOrder=[3,2])],day,stamp2)
assert new[date]['pagesExpected']==2 and new[date]['followupPageOrder']==[2] and new[date]['lastBoardAttemptAt']==stamp2
assert beta['volleyball_followup_order'](3,saved[date])==[2,3]
assert 'status' not in saved[date] and 'matches' not in saved[date]
print('PASS: persistent badminton page ordering hints survive failures and deferrals without restamping or claiming coverage')

# Current-day Betapilive follow-ups must finish before another date can
# consume the shared budget; independent early public jobs remain parallel.
wave_node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='current_beta_wave')
wave_scope={}
exec(compile(ast.Module(body=[wave_node],type_ignores=[]),'beta-wave','exec'),wave_scope)
wave=wave_scope['current_beta_wave']
day=dt.date(2026,12,2);next_day=day+dt.timedelta(days=1)
sports=('football','basketball','volleyball','badminton')
current=[('beta',s,None,None,day) for s in sports]
independent=[('ai',s,None,None,None) for s in sports]
later=[('beta','badminton',None,None,next_day),('scores24','badminton',None,None,day),('beta','football',None,None,next_day)]
jobs=current+independent+later
class FakeFuture:
 def __init__(self,fn,job,pool):self.fn=fn;self.job=job;self.pool=pool
 def result(self):
  self.pool.finished.append(self.job)
  return self.fn(self.job)
class FakePool:
 def __init__(self):self.submitted=[];self.finished=[];self.batches=[]
 def submit(self,fn,job):
  self.submitted.append(job)
  return FakeFuture(fn,job,self)
 def map(self,fn,items):
  self.batches.append(list(items))
  if self.submitted:
   assert all(j in self.finished for j in current)
   assert self.submitted==current+independent
   assert not any(j in self.finished for j in independent)
  return map(fn,items)
pool=FakePool()
assert list(wave(jobs,day,lambda j:j,pool))==jobs
assert pool.batches==[later] and len(pool.submitted)==8
pool=FakePool()
assert list(wave(later,day,lambda j:j,pool))==later and not pool.submitted
# Same jobs and same shared request limit; the barrier cannot add a request.
assert sorted(map(str,jobs))==sorted(map(str,pool.batches[0]+current+independent))
# Deterministic fair rotation for the production shared wire guard.
class RotatedPool(FakePool):
 def map(self,fn,items):
  self.batches.append(list(items))
  assert all(j in self.finished for j in current)
  assert not any(j in self.finished for j in independent)
  return map(fn,items)
for hour in range(8):
 pool=RotatedPool()
 expected=current[hour%4:]+current[:hour%4]
 remaining=list(later)
 if hour%2==0:
  expected=[current[3],later[0]]+[j for j in expected if j!=current[3]]
  remaining.remove(later[0])
 observed=list(wave(jobs,day,lambda j:j,pool,rotation=hour))
 assert observed==expected+independent+remaining
 assert pool.submitted==independent+expected
 assert pool.batches==[remaining] and len(pool.submitted)==len(independent)+len(expected)
 assert sorted(map(str,observed))==sorted(map(str,jobs))
print('PASS: alternate-hour badminton today/tomorrow priority, other-hour rotation, unchanged job count and independent first-wave jobs')

# Public Betapilive rate-limit state must never be shortened by a second
# in-flight 429 or bypassed by malformed upstream Retry-After values.
import email.utils
import math
import tempfile
import time
import threading
import hashlib
import gzip
import urllib.error
import urllib.parse
from zoneinfo import ZoneInfo
nodes=[n for n in ast.parse((root/'scripts/expanded-sports.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name in ('source_state','save_source_state','public_retry_deadline','request')]
retry_scope={'dt':dt,'email':email,'math':math,'json':_json,'time':time,'threading':threading,
 'hashlib':hashlib,'gzip':gzip,'urllib':urllib,'re':__import__('re'),'TZ':ZoneInfo('Asia/Bangkok'),
 'SOURCE_LOCK':threading.Lock(),'BETA_WIRE_LOCK':threading.Lock(),'HTTP_LIMIT':threading.BoundedSemaphore(8),'SOURCE_ERRORS':{},
 'BETA':'https://stats.betapilive.com'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'public-retry','exec'),retry_scope)
retry=retry_scope['public_retry_deadline']
for bad in (None,'','invalid','NaN','inf','-inf','0','-60','Wed, 02 Dec 2026 12:00:00','Thu, 01 Jan 1970 00:00:00 GMT'):
 assert retry(bad,100)==3700,bad
assert retry('60',100)==160
assert retry('60',100,9000)==9000
assert retry('7200',100,200)==7300
assert retry('Thu, 01 Jan 1970 02:00:00 GMT',100)==7200
assert retry('60',100,float('nan'))==160
with tempfile.TemporaryDirectory() as td:
 from pathlib import Path
 retry_scope.update(CACHE=Path(td),SOURCE_STATE=Path(td)/'source-state.json')
 url='https://stats.betapilive.com/badminton/2026-12-02?page=2'
 # One actual request, then defer while the persisted pause is active.
 with mock.patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError(url,429,'Too Many Requests',{'Retry-After':'NaN'},None)) as net:
  try:retry_scope['request'](url)
  except TimeoutError as e:assert 'HTTP 429' in str(e)
  else:raise AssertionError('Expected 429')
  state=retry_scope['source_state']()['stats.betapilive.com']
  assert state['requests']==1 and state['retryAfter']>time.time()+3500
  try:retry_scope['request'](url)
  except TimeoutError as e:assert 'retry after' in str(e)
  else:raise AssertionError('Expected persisted cooldown')
  assert net.call_count==1
# Two sports competing for the shared host must not reserve a second
# wire call before the first HTTP 429 has persisted its pause.
with tempfile.TemporaryDirectory() as td:
 retry_scope.update(CACHE=Path(td),SOURCE_STATE=Path(td)/'source-state.json',SOURCE_ERRORS={})
 barrier=threading.Barrier(2)
 def concurrent_beta(url):
  barrier.wait(timeout=5)
  try:retry_scope['request'](url)
  except TimeoutError as e:return str(e)
  raise AssertionError('Expected rate-limited request')
 urls=['https://stats.betapilive.com/badminton/2026-12-02','https://stats.betapilive.com/volleyball/2026-12-02']
 with mock.patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError(urls[0],429,'Too Many Requests',{'Retry-After':'3600'},None)) as net:
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   failures=list(pool.map(concurrent_beta,urls))
  assert net.call_count==1 and sum('HTTP 429' in e for e in failures)==1 and sum('retry after' in e for e in failures)==1
  assert retry_scope['source_state']()['stats.betapilive.com']['requests']==1
print('PASS: malformed Retry-After falls back safely, concurrent pauses cannot shrink, and repeated requests remain blocked')

# Equal displayed odds are not equivalent evidence. In the production
# context refresh retain both verified and unverified observations.
CTX=runpy.run_path(str(root/'scripts/sports-context.py'))
stamp='2026-12-05T03:00:00+00:00'
fixture={'id':'scores24-badminton-regression','provider':'Scores24','a':'Alpha','b':'Beta','aId':'a','bId':'b','start':'2026-12-05T06:00:00+00:00','date':'2026-12-05','competition':'Open','status':'scheduled','sourceContexts':[]}
bind={k:fixture[k] for k in ('id','aId','bId','start')}
verified={'market':'match_winner','phase':'source_display','source':'https://example.invalid','provider':'Scores24','checkedAt':stamp,'identityVerified':True,'sameBookmaker':True,'sourceMatchId':'regression','rowBinding':bind,'sides':[{'price':1.8,'bookmaker':'Book'},{'price':2.1,'bookmaker':'Book'}]}
unverified=dict(verified,identityVerified=False,checkedAt='2026-12-05T03:05:00+00:00')
invalid=dict(verified,rowBinding=dict(bind,bId='other'))
state={'offers':{fixture['id']:[verified]},'tables':{},'contexts':{}}
out=CTX['apply'](dict(fixture,priceQuotes=[unverified,invalid]),state,'badminton')
assert out['priceInfo']==verified
assert len(out['priceQuotes'])==2 and invalid not in out['priceQuotes']
assert any(q['identityVerified'] is False for q in out['priceQuotes'])
assert CTX['apply'](dict(fixture,priceQuotes=[]),state,'badminton')['priceInfo']==verified
print('PASS: badminton context refresh retains distinct verified proof and rejects mismatched cached bindings')

# Observed provider titles use commas, periods and spaces for the same
# explicit category. Preserve year/location and reject conflicting categories.
category_row={'id':'scores24-badminton-category-test','a':'Alpha Example','b':'Beta Example','date':'2026-12-05','start':'2026-12-05T10:00:00+07:00','competition':'Guwahati Masters. Women. Doubles','gender':'women','discipline':'doubles'}
for title in ('Guwahati Masters Women Doubles','Guwahati Masters, Women Doubles','Guwahati Masters. Women','Guwahati Masters. Doubles'):
 assert D['badminton_exact_association'](category_row,dict(category_row,competition=title,gender='',discipline=''))
for title in ('Guwahati Masters. Men. Doubles','Guwahati Masters. Mixed. Doubles','Guwahati Masters. Women. Singles','Guwahati Masters Junior. Women. Doubles','2025 Guwahati Masters Women Doubles','Other Guwahati Masters Women Doubles'):
 assert not D['badminton_exact_association'](category_row,dict(category_row,competition=title,gender='',discipline=''))
assert not D['badminton_exact_association'](dict(category_row,gender='men'),category_row)
assert not D['badminton_exact_association'](category_row,dict(category_row,start='2026-12-05T10:00:01+07:00'))
assert D['badminton_competition_key']('Guwahati Masters. Doubles',with_category=True)==('guwahatimasters',None,'doubles')
assert D['badminton_competition_key']('Guwahati Masters. Women',with_category=True)==('guwahatimasters','women',None)
print('PASS: explicit punctuated competition categories, exact kickoff and conflicting category rejection')

# Category gaps are filled only by the row's own explicit source title.
node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_category_recovery')
exec(compile(ast.Module(body=[node],type_ignores=[]),'badminton-category-recovery','exec'),D)
category_now=dt.datetime.fromisoformat('2026-12-05T10:20:00+07:00')
category_base=dict(category_row,provider='Scores24',source='https://example.invalid/match',checkedAt='2026-12-05T10:00:00+07:00',gender='',discipline='')
recover_rows=[dict(category_base),dict(category_base,competition='Guwahati Masters. Women'),dict(category_base,competition='Guwahati Masters. Doubles'),dict(category_base,competition='Guwahati Masters'),dict(category_base,gender='men'),dict(category_base,competition='Guwahati Masters Mixed Singles'),dict(category_base,sourceConflicts=[{}]),dict(category_base,checkedAt='2026-12-05T11:00:00+07:00'),dict(category_base,fieldEvidence={'gender':{'source':'retained'}}),dict(category_base,alsoReportedBy=[{'provider':'Scores24','source':category_base['source'],'mappingConflict':True}])]
audit=D['badminton_category_recovery'](recover_rows,category_now)
assert audit=={'genderFilled':2,'disciplineFilled':2,'conflictingRows':2,'unverifiedRows':4}
assert recover_rows[0]['gender']=='women' and recover_rows[0]['discipline']=='doubles'
assert recover_rows[0]['fieldEvidence']['gender']=={'provider':'Scores24','source':category_base['source'],'checkedAt':category_base['checkedAt'],'sourceMatchId':category_base['id'],'associationBasis':'explicit_source_competition_category'}
assert recover_rows[1]['gender']=='women' and not recover_rows[1]['discipline']
assert recover_rows[2]['discipline']=='doubles' and not recover_rows[2]['gender']
assert all(not row['discipline'] for row in recover_rows[3:])
assert recover_rows[4]['gender']=='men'
assert D['badminton_category_recovery'](recover_rows[:3],category_now)['genderFilled']==0
print('PASS: explicit source category gap recovery, original evidence and conflict rejection')
# Scores24 retained daily labels use explicit terminal category codes.
codes={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}
for code,(gender,discipline) in codes.items():
 for delimiter in (', ','. '):
  title='Odisha Masters 2024'+delimiter+code
  assert D['badminton_competition_key'](title,with_category=True)==('odishamasters2024',gender,discipline)
  row=dict(category_base,competition=title)
  assert D['badminton_category_recovery']([row],category_now)['genderFilled']==1
  assert (row['gender'],row['discipline'])==(gender,discipline)
  assert D['badminton_exact_association'](row,dict(row,competition='Odisha Masters 2024 '+gender+' '+discipline))
  assert not D['badminton_exact_association'](row,dict(row,competition='Odisha Masters 2026, '+code))
  assert D['badminton_category_recovery']([row],category_now)['disciplineFilled']==0
for title in ('Odisha Masters MD','Odisha Masters, MDA','Odisha Masters, WD Invitational','Odisha Masters'):
 row=dict(category_base,competition=title)
 assert D['badminton_category_recovery']([row],category_now)['genderFilled']==0
assert not D['badminton_exact_association'](dict(category_row,competition='Guwahati Masters, MD'),category_row)
impossible=dict(category_row,competition='Guwahati Masters Mixed Singles',gender='mixed',discipline='singles')
assert not D['badminton_exact_association'](impossible,impossible)
conflicted=dict(category_base,competition='Odisha Masters, XD',gender='men')
assert D['badminton_category_recovery']([conflicted],category_now)['conflictingRows']==1 and not conflicted['discipline']
native_conflict=dict(category_base,competition='Synthetic Open, MS',categoryBasis='conflicting_native_participant_gender')
assert D['badminton_category_recovery']([native_conflict],category_now)['conflictingRows']==1
assert not native_conflict.get('gender') and not native_conflict.get('discipline')
print('PASS: five delimited category codes, source provenance, unchanged edition, and no mixed singles association')


# A canonical merge must retain a valid provider-qualified quote rather
# than rejecting its fifth field; invalid bindings may never migrate.
# AiScore sorts before Scores24 for these existing synthetic fixture IDs.
owner=dict(other,priceQuotes=[])
partner=dict(base,priceQuotes=[])
binding={k:owner[k] for k in ('id','aId','bId','start','provider')}
qualified=dict(verified,rowBinding=binding)
legacy=dict(qualified,rowBinding={k:v for k,v in binding.items() if k!='provider'},checkedAt='2026-12-01T01:05:00Z')
owner['priceQuotes']=[qualified,legacy,dict(qualified,rowBinding=dict(binding,provider='Scores24')),dict(qualified,rowBinding={}),dict(qualified,rowBinding=None)]
partner['priceQuotes']=[dict(qualified,rowBinding={k:partner[k] for k in binding})]
merged=scope['deduplicate']([owner,partner])
assert len(merged)==1 and merged[0]['id']==owner['id']
assert merged[0]['priceQuotes']==[qualified,legacy]
assert len(scope['deduplicate']([owner,partner])[0]['priceQuotes'])==2
print('PASS: exact four- and five-field canonical quote bindings survive badminton deduplication')

# Production selection must prefer the compatible observation rather than
# a newer incompatible quote, and retain rejected offers for history.
selector=runpy.run_path(str(root/'scripts/sports-context.py'))['select_price']
pre=dict(verified,phase='prematch',checkedAt='2026-12-05T02:00:00Z')
live=dict(verified,phase='source_display',stage='in-play',inPlay=True,checkedAt='2026-12-05T02:10:00Z')
conflicted=dict(live,inPlay=False)
source_row=dict(fixture,priceQuotes=[pre,live,conflicted])
assert selector(dict(source_row,status='scheduled'))['priceInfo']==pre
assert selector(dict(source_row,status='live'))['priceInfo']==live
for bad in (conflicted,dict(pre,identityVerified=False),dict(pre,phase='closing'),dict(pre,rowBinding={}),dict(pre,checkedAt='2099-12-05T00:00:00Z')):
 test=selector(dict(fixture,status='scheduled',prices=[1.8,2.1],priceInfo=bad,priceQuotes=[bad]))
 assert test['prices']==[None,None] and 'priceInfo' not in test and test['priceQuotes']==[bad]
test=selector(dict(fixture,status='scheduled',prices=[1.8,2.1],priceInfo=pre,priceQuotes=[]))
assert test['priceInfo']==pre
assert selector(dict(fixture,status='live',prices=[1.8,2.1],priceInfo=pre,priceQuotes=[]))['prices']==[None,None]
assert selector(dict(source_row,status='scheduled',sourceConflicts=[{}]))['prices']==[None,None]
print('PASS: stage-compatible active badminton price selection and retained historical evidence')

# The limited exact-market recovery queue must not treat an incompatible
# or incorrectly bound active observation as a complete current pair.
MKT=runpy.run_path(str(root/'scripts/scores24-markets.py'))
queue_now=dt.datetime.fromisoformat('2026-12-05T10:15:00+07:00')
queue_row={'id':'scores24-badminton-queue','provider':'Scores24','date':'2026-12-05','status':'scheduled','start':'2026-12-05T12:00:00+07:00','aId':'a','bId':'b','prices':[1.8,2.1]}
queue_bind={k:queue_row[k] for k in ('id','provider','aId','bId','start')}
queue_quote=dict(verified,rowBinding=queue_bind,phase='prematch',checkedAt='2026-12-05T10:00:00+07:00')
gap=MKT['winner_coverage_gap']
assert gap(dict(queue_row,priceQuotes=[queue_quote]),'badminton',queue_now)==0
assert gap(dict(queue_row,priceInfo=queue_quote),'badminton',queue_now)==0
assert gap(dict(queue_row,prices=[1.9,2.1],priceInfo=queue_quote),'badminton',queue_now)==2
assert gap(dict(queue_row,priceQuotes=[dict(queue_quote,checkedAt='2026-12-05T08:00:00+07:00')]),'badminton',queue_now)==1
for bad in (dict(queue_quote,rowBinding=dict(queue_bind,bId='wrong')),dict(queue_quote,phase='live',stage='prematch'),dict(queue_quote,identityVerified=False),dict(queue_quote,observationBasis='Last Price Change')):
 assert gap(dict(queue_row,priceQuotes=[bad]),'badminton',queue_now)==2
assert gap(dict(queue_row,sourceConflicts=[{}],priceQuotes=[queue_quote]),'badminton',queue_now)==2
assert gap(dict(queue_row,priceQuotes=[queue_quote]),'badminton',queue_now+dt.timedelta(hours=2))==2
live_row=dict(queue_row,status='live',start='2026-12-05T09:00:00+07:00')
live_quote=dict(queue_quote,rowBinding={k:live_row[k] for k in queue_bind},phase='source_display',stage='in-play',inPlay=True)
assert gap(dict(live_row,priceQuotes=[live_quote]),'badminton',queue_now)==0
assert gap(dict(live_row,priceQuotes=[dict(live_quote,checkedAt='2026-12-05T08:59:00+07:00')]),'badminton',queue_now)==2
# Old deferred timestamps were not actual request attempts.
targets={'deferred':[(dict(queue_row,id='deferred'),{})],'attempted':[(dict(queue_row,id='attempted'),{})]}
checks={'marketChecks':{'deferred':{'status':'deferred','checkedAt':'2026-12-05T10:14:00+07:00'},'attempted':{'status':'ok','attemptedAt':'2026-12-05T09:00:00+07:00'}}}
assert MKT['ordered_recovery_slugs'](targets,queue_now.date(),checks,'badminton',queue_now)==['deferred','attempted']
prior={'source':'https://example.invalid/m','attemptedAt':'2026-12-05T09:00:00+07:00','checkedAt':'2026-12-05T09:01:00+07:00'}
defer=MKT['deferred_market_check'](prior,prior['source'],queue_now.isoformat(),'time_budget')
assert defer['attemptedAt']==prior['attemptedAt'] and defer['checkedAt']==prior['checkedAt'] and defer['deferredAt']==queue_now.isoformat()
print('PASS: badminton exact-market recovery priority uses compatible verified observations and actual request times')

# The exact market response may omit a bookmaker even though the separate
# dated board supplied one. Do not invent a bookmaker or refresh its clock.
CTX2=runpy.run_path(str(root/'scripts/sports-context.py'))
retain=CTX2['merge_badminton_exact_offer']
stamp2='2026-12-05T10:15:00+07:00'
board_row={'id':'scores24-badminton-retain','provider':'Scores24','aId':'a','bId':'b','start':'2026-12-05T12:00:00+07:00','status':'scheduled'}
board_bind={k:board_row[k] for k in ('id','provider','aId','bId','start')}
named=dict(verified,provider='Scores24',source='https://scores24.live/en/badminton/odds?date=2026-12-05',checkedAt='2026-12-05T10:00:00+07:00',phase='source_display',sourceMatchId='123',teamIds=['a','b'],sourceTeamIds=['a','b'],rowBinding=board_bind)
unnamed={'market':'match_winner','provider':'Scores24','source':'https://scores24.live/en/badminton/m-test','checkedAt':stamp2,'phase':'source_display','sourceMatchId':'123','teamIds':['a','b'],'sourceTeamIds':['a','b'],'identityVerified':True,'bookmakerStatus':'not_disclosed','sameBookmaker':None,'sides':[{'price':1.9,'bookmaker':None},{'price':2.0,'bookmaker':None}]}
state2={'offers':{board_row['id']:[named]}}
assert retain(state2,board_row,unnamed)==1
assert state2['offers'][board_row['id']]==[unnamed,named]
assert named['checkedAt']=='2026-12-05T10:00:00+07:00' and unnamed['sides'][0]['bookmaker'] is None
for bad in (dict(named,checkedAt='2026-12-05T09:00:00+07:00'),dict(named,rowBinding=dict(board_bind,bId='wrong')),dict(named,sourceMatchId='other'),dict(named,sourceTeamIds=['b','a']),dict(named,stage='live'),dict(named,source='https://example.invalid/odds'),dict(named,identityVerified=False)):
 state2={'offers':{board_row['id']:[bad]}}
 assert retain(state2,board_row,unnamed)==0 and state2['offers'][board_row['id']]==[unnamed]
for bad in (dict(board_row,status='live'),dict(board_row,sourceConflicts=[{}]),dict(board_row,start='2026-12-05T10:00:00+07:00')):
 state2={'offers':{board_row['id']:[named]}}
 assert retain(state2,bad,unnamed)==0
print('PASS: exact badminton named board evidence survives unnamed detail without invented names or timestamps')

# A valid selected observation must survive a nonempty unrelated/unnamed
# offers list. Neither selection nor archiving may transplant its evidence.
archive=runpy.run_path(str(root/'scripts/build-odds-history.py'))['badminton_archive_quotes']
quality=runpy.run_path(str(root/'scripts/badminton-data-quality.py'))
now_fixed=dt.datetime.fromisoformat('2026-12-05T02:20:00+00:00')
newer=dict(pre,identityVerified=False,checkedAt='2026-12-05T02:15:00Z')
retained=dict(fixture,status='scheduled',prices=[1.8,2.1],priceInfo=pre,priceQuotes=[newer])
assert archive(retained,now_fixed,quality)==[newer,pre]
chosen=selector(dict(retained),now_fixed)
assert chosen['priceInfo']==pre and chosen['priceQuotes']==[newer,pre]
assert selector(chosen,now_fixed)['priceQuotes']==[newer,pre]
for rejected in (dict(retained,prices=[1.9,2.1]),dict(retained,sourceConflicts=[{}]),dict(retained,priceInfo=dict(pre,rowBinding={})),dict(retained,priceInfo=dict(pre,conflict=True)),dict(retained,status='live')):
 assert archive(rejected,now_fixed,quality)==[newer]
 assert selector(dict(rejected),now_fixed)['prices']==[None,None]
fresh=dict(pre,checkedAt='2026-12-05T02:12:00Z',sides=[dict(pre['sides'][0],price=1.9),pre['sides'][1]])
both=dict(retained,priceQuotes=[fresh])
assert archive(both,now_fixed,quality)==[fresh,pre]
assert selector(dict(both),now_fixed)['priceInfo']==fresh
assert archive(dict(retained,priceQuotes=[pre]),now_fixed,quality)==[pre]
print('PASS: independently verified selected badminton evidence survives nonempty offer lists and archives without duplicate promotion')

# Reconcile the shared guard with main after selected observation retention.
guard=runpy.run_path(str(root/'scripts/badminton-data-quality.py'))
guard_now=dt.datetime.fromisoformat('2026-12-05T10:15:00+07:00')
guard_q={'market':'match_winner','phase':'source_display','source':'https://example.invalid','identityVerified':True,'sameBookmaker':True,'checkedAt':'2026-12-05T10:00:00+07:00','sides':[{'price':1.8,'bookmaker':'Book A'},{'price':2.1,'bookmaker':'book a'}]}
assert guard['quote_state'](guard_q,guard_now)=='fresh'
assert guard['quote_state'](guard_q,guard_now+dt.timedelta(hours=2))=='stale'
assert guard['quote_state'](dict(guard_q,checkedAt=guard_now.isoformat()),guard_now)=='fresh'
for placeholder in ('None','NULL','TBD','TBA','not_available','not-disclosed','not__disclosed','not   available','no data','ไม่ระบุ','ไม่มีข้อมูล','-','—','__','unknown','N/A','N.A.'):
 q=dict(guard_q,sides=[{'price':1.8,'bookmaker':placeholder},{'price':2.1,'bookmaker':placeholder}])
 assert guard['quote_state'](q,guard_now)=='unverified'
for q in (dict(guard_q,stage='history'),dict(guard_q,phase='Historical'),dict(guard_q,observationBasis='Last  Price--Change'),dict(guard_q,sourceConflicts=[{}]),dict(guard_q,conflict=True)):
 assert guard['quote_state'](q,guard_now)=='unverified'
 row={'status':'scheduled','prices':[1.8,2.1],'priceInfo':q}
 assert guard['selected_quote_state'](row,guard_now)=='unverified'
assert guard['quote_state'](dict(guard_q,sides=[{'price':1.8,'bookmaker':'Book-A'},{'price':2.1,'bookmaker':'Book A'}]),guard_now)=='unverified'
print('PASS: shared badminton quote quality rejects placeholder, historical and disputed evidence without conflating distinct named bookmakers')

# Exact-source quote classification and shared quality must agree. Keep
# original labels and never derive a bookmaker from the opposing side.
exact_ctx={'source':'https://scores24.live/en/badminton/m-guard-test','providerMatchId':'123','teamIds':['a','b'],'sourceTeamIds':['a','b']}
def exact_sample(a,b,sport='badminton'):
 return {'sport_slug':sport,'slug':'guard-test','id':123,'markets':[{'name':'w1','value':1.8,'bookmaker':a},{'name':'w2','value':2.1,'bookmaker':b}]}
for placeholder in ('not__disclosed','N.A.','TBA','—','no data'):
 raw=exact_sample({'name':placeholder},{'name':placeholder})
 parsed=MKT['quote'](raw,'badminton',exact_ctx,guard_now.isoformat())
 assert parsed['bookmakerStatus']=='not_disclosed' and parsed['sameBookmaker'] is None
 assert MKT['badminton_market_gap'](raw,parsed,exact_ctx)=='bookmaker_not_disclosed'
 assert guard['quote_state'](parsed,guard_now)=='unverified'
raw=exact_sample({'name':'Book A','id':7},{'name':'book  a','id':'7'})
parsed=MKT['quote'](raw,'badminton',exact_ctx,guard_now.isoformat())
assert parsed['sameBookmaker'] is True and parsed['sides'][1]['bookmaker']=='book  a'
assert guard['quote_state'](parsed,guard_now)=='fresh'
assert MKT['badminton_market_gap'](raw,parsed,exact_ctx)=='named_same_bookmaker_pair'
for right in ({'name':'Book-A','id':7},{'name':'Book A','id':8}):
 raw=exact_sample({'name':'Book A','id':7},right)
 parsed=MKT['quote'](raw,'badminton',exact_ctx,guard_now.isoformat())
 assert parsed['sameBookmaker'] is False and guard['quote_state'](parsed,guard_now)=='unverified'
 assert MKT['badminton_market_gap'](raw,parsed,exact_ctx)=='different_bookmakers'
raw=exact_sample({'name':'Book A'},{'name':'book a'},'volleyball')
assert MKT['quote'](raw,'volleyball',exact_ctx,guard_now.isoformat())['sameBookmaker'] is False
print('PASS: badminton exact-source labels share quality rules without inventing names or merging conflicting bookmaker IDs')

# Same-source retention and final selector must use the same evidence
# policy as the exact parser. Never refresh an existing observation's time.
same_source=dict(named,source=unnamed['source'],sides=[{'price':1.8,'bookmaker':'Book A'},{'price':2.1,'bookmaker':'book  a'}])
state3={'offers':{board_row['id']:[same_source]}}
assert retain(state3,board_row,unnamed)==1
assert state3['offers'][board_row['id']]==[unnamed,same_source]
assert same_source['checkedAt']==named['checkedAt'] and unnamed['sides'][0]['bookmaker'] is None
row3=dict(board_row,prices=[None,None],priceQuotes=state3['offers'][board_row['id']])
assert selector(row3,guard_now)['priceInfo']==same_source
assert selector(row3,guard_now)['prices']==[1.8,2.1]
for old in (dict(same_source,source='https://scores24.live/en/badminton/m-other'),dict(same_source,checkedAt='2026-12-05T08:00:00+07:00'),dict(same_source,sourceMatchId='other'),dict(same_source,rowBinding=dict(board_bind,bId='wrong'))):
 state3={'offers':{board_row['id']:[old]}}
 assert retain(state3,board_row,unnamed)==0
for incoming in (dict(unnamed,sameBookmaker=False),dict(unnamed,source='https://example.invalid/m-test')):
 state3={'offers':{board_row['id']:[same_source]}}
 assert retain(state3,board_row,incoming)==0
print('PASS: badminton selector and same exact-source retention preserve valid independent evidence')

# A known source winner with missing aggregate scores is an exact-detail
# recovery candidate, not a confirmed result. Require a full regular series
# and agreement with each surviving score and numbered game.
score_sample={'sport':'badminton','id':199,'home':{'id':1,'name':'Test A','kind':'individual'},'away':{'id':2,'name':'Test B','kind':'individual'},'league':{'id':5,'name':'Test Men Singles','country':{'name':'Testland'}},'round':{'name':'Final'},'startTime':'2026-12-01T02:00:00Z','status':{'type':'finished','finish':'regular'},'winner':'home','homeScore':{'current':2,'periods':{'period1':21}},'awayScore':{'periods':{'period1':15}}}
score_day='2026-12-01';score_stamp='2026-12-01T10:00:00+07:00'
score_row=SA['normalize'](score_sample,score_day,score_stamp)
assert score_row['status']=='unconfirmed' and score_row['winner'] is None
assert SA['final_score_gap'](score_row) and SA['detail_gaps'](score_row)==1
assert SA['detail_targets']([score_row],[score_day],0)==[score_row]
full=copy.deepcopy(score_sample)
full['homeScore']['periods']['period2']=21
full['awayScore'].update(current=0,periods={'period1':15,'period2':17})
completed=copy.deepcopy(score_row)
assert SA['recover_detail'](completed,full,score_stamp)==1
assert completed['status']=='completed' and completed['winner']==1 and completed['score']==['2','0'] and SA['valid_games'](completed)
assert 'sourceFinalScoreMissing' not in completed
assert completed['fieldEvidence']['score']['basis']=='exact_regular_result_detail'
assert SA['detail_signature'](score_row)!=SA['detail_signature'](completed)
for bad in (dict(full,awayScore={'current':2,'periods':{'period1':15,'period2':17}}),dict(full,homeScore={'current':2,'periods':{'period1':22,'period2':21}},awayScore={'current':0,'periods':{'period1':20,'period2':17}}),dict(full,stale=True),dict(full,winner='away')):
 trial=copy.deepcopy(score_row)
 assert SA['recover_detail'](trial,bad,score_stamp)==0 and trial['status']=='unconfirmed'
bad_summary=dict(score_sample,homeScore={'current':1,'periods':{'period1':21}})
assert not SA['final_score_gap'](SA['normalize'](bad_summary,score_day,score_stamp))
assert not SA['final_score_gap'](SA['normalize'](dict(score_sample,status={'type':'finished','finish':'retired'}),score_day,score_stamp))
print('PASS: SportsAPI badminton missing final totals recover only with exact corroborating regular detail')

# A complete game sequence with missing winner and totals warrants an
# exact result-detail query, not an inferred public final.
no_final=copy.deepcopy(full)
no_final.pop('winner')
for k in ('homeScore','awayScore'):no_final[k].pop('current')
missing_both=SA['normalize'](no_final,score_day,score_stamp)
assert missing_both['status']=='unconfirmed' and missing_both['winner'] is None and missing_both['score']==[None,None]
assert missing_both['sourceFinalScoreMissing']=={'winner':1,'score':[None,None],'basis':'complete_regular_game_counts'}
assert SA['final_score_gap'](missing_both)
assert SA['detail_targets']([missing_both],[score_day],0)==[missing_both]
trial=copy.deepcopy(missing_both)
assert SA['recover_detail'](trial,full,score_stamp)==1 and SA['valid_games'](trial)
assert trial['score']==['2','0'] and trial['winner']==1
# Different but valid detail series cannot replace observed games.
other=copy.deepcopy(full)
other['awayScore']['periods']['period2']=19
trial=copy.deepcopy(missing_both)
assert SA['recover_detail'](trial,other,score_stamp)==0 and trial['status']=='unconfirmed'
assert not SA['final_score_gap'](dict(missing_both,periodScores=[['21'],['15']]))
assert not SA['final_score_gap'](dict(missing_both,sourceFinalScoreMissing={'winner':2,'score':[None,None],'basis':'complete_regular_game_counts'}))
for bad in (dict(no_final,winner='unknown'),dict(no_final,homeScore={'current':1,'periods':no_final['homeScore']['periods']}),dict(no_final,awayScore={'periods':{'period1':15}}),dict(no_final,stale=True)):
 assert not SA['final_score_gap'](SA['normalize'](bad,score_day,score_stamp))
print('PASS: SportsAPI badminton complete games target missing final evidence without inferring public results')

# Per-kind result recovery is not the number of metadata fields filled.
assert SA['result_gap_type'](score_row)=='missing_final_totals'
assert SA['result_gap_type'](missing_both)=='missing_winner_and_totals'
def result_audit_fetch(url):
 if '?' in url:
  return {'data':[no_final],'meta':{'date':score_day,'sport':'badminton','tz':'Asia/Bangkok','complete':True,'nextCursor':None}}
 return {'data':full}
rows,reports=SA['collect']([score_day],fetch=result_audit_fetch,enabled=True)
detail_report=next(r for r in reports if r.get('scope')=='exact_fixture_detail')
assert detail_report['resultRecovery']['missing_winner_and_totals']=={'candidates':1,'eligible':1,'requested':1,'recovered':1}
assert len(rows)==1 and SA['valid_games'](rows[0])
def metadata_only_fetch(url):
 if '?' in url:
  return {'data':[dict(no_final,round=None)],'meta':{'date':score_day,'sport':'badminton','tz':'Asia/Bangkok','complete':True,'nextCursor':None}}
 return {'data':dict(no_final,round={'name':'Final'})}
rows,reports=SA['collect']([score_day],fetch=metadata_only_fetch,enabled=True)
detail_report=next(r for r in reports if r.get('scope')=='exact_fixture_detail')
assert detail_report['filledFields']==1
assert detail_report['resultRecovery']['missing_winner_and_totals']=={'candidates':1,'eligible':1,'requested':1,'recovered':0}
assert rows[0]['status']=='unconfirmed'
print('PASS: SportsAPI result recovery audit distinguishes actual final recovery from metadata-only fills')

# Board and exact-source bookmaker validation must agree. Reject explicitly
# incompatible scopes and disputed duplicates without poisoning other books.
board_guard_row={'id':'scores24-badminton-42','aId':'a','bId':'b','status':'scheduled'}
def board_guard(markets):
 return S['badminton_board_quotes']({'id':42,'teams':[{'id':'a'},{'id':'b'}],'markets':markets},board_guard_row,'https://scores24.live/en/badminton/odds',guard_now.isoformat())
w1={'name':'w1','value':1.8,'bookmaker':{'name':'Book A','id':7}}
w2={'name':'w2','value':2.1,'bookmaker':{'name':'book  a','id':'7'}}
assert len(board_guard([w1,w2]))==1
assert guard['quote_state'](board_guard([w1,w2])[0],guard_now)=='fresh'
for placeholder in ('not__disclosed','TBA','N.A.','—','ไม่มีข้อมูล'):
 assert not board_guard([dict(w1,bookmaker={'name':placeholder}),dict(w2,bookmaker={'name':placeholder})])
assert not board_guard([w1,dict(w2,bookmaker={'name':'Book A','id':8})])
for flag in ({'period':'set1'},{'unit':'points'},{'line':1.5},{'period':'match-inplay'},{'observationBasis':'Last  Price--Change'},{'bookmakerStatus':'not_disclosed'}):
 assert not board_guard([w1,dict(w2,**flag)])
independent=[dict(w1,bookmaker={'name':'Other','id':9}),dict(w2,bookmaker={'name':'Other','id':9})]
for flag in ({'identityVerified':False},{'sameBookmaker':False},{'sourceConflicts':[{}]},{'conflict':True}):
 for markets in ([dict(w1,**flag),w1,w2],[w1,w2,dict(w1,**flag)]):
  assert not board_guard(markets)
  assert len(board_guard(markets+independent))==1 and board_guard(markets+independent)[0]['sides'][0]['bookmaker']=='Other'
print('PASS: badminton board scope and bookmaker identity guard preserves independent valid groups')

# A forbidden badminton public board must not be hammered hourly. The
# persisted cooldown does not extend when the next run is locally deferred.
cooldown_nodes=[n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name in ('badminton_public_cooldown','badminton_public_cooldown_update')]
cooldown_scope={'dt':dt,'re':re}
exec(compile(ast.Module(body=cooldown_nodes,type_ignores=[]),'badminton-public-cooldown','exec'),cooldown_scope)
active=cooldown_scope['badminton_public_cooldown']
update=cooldown_scope['badminton_public_cooldown_update']
clock=dt.datetime.fromisoformat('2026-12-08T12:00:00+07:00')
denial={'provider':'AiScore','date':None,'status':'failed','error':'HTTP Error 403: Forbidden'}
saved=update(None,[denial],clock)
assert saved['reason']=='http_403' and saved['retryAt']=='2026-12-08T18:00:00+07:00'
assert active(saved,clock+dt.timedelta(hours=1))==saved
assert update(saved,[dict(denial,status='deferred')],clock+dt.timedelta(hours=1))==saved
assert active(saved,clock+dt.timedelta(hours=6)) is None
assert update(saved,[dict(denial,status='ok')],clock+dt.timedelta(hours=2)) is None
assert update(None,[dict(denial,provider='Scores24')],clock) is None
assert update(None,[dict(denial,error='HTTP Error 429: Too Many Requests')],clock) is None
assert update(None,[dict(denial,status='partial',retainedObservation=True,error='Source temporarily unavailable: HTTP 403')],clock)==saved
assert active(dict(saved,retryAt='2026-12-09T18:00:00+07:00'),clock) is None
assert active(saved,clock-dt.timedelta(hours=1)) is None
print('PASS: badminton-only access denial cooldown, retry and preserved deferral evidence')

# During a confirmed access denial use the existing independent slot
# for the current Scores24 board, preserving all other jobs and quotas.
fallback_node=next(n for n in ast.parse((root/'scripts/refresh-sports-daily.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_fallback_order')
fallback_scope={'dt':dt}
exec(compile(ast.Module(body=[fallback_node],type_ignores=[]),'badminton-fallback-order','exec'),fallback_scope)
fallback=fallback_scope['badminton_fallback_order']
day=dt.date(2026,12,8);clock=dt.datetime.fromisoformat('2026-12-08T12:00:00+07:00')
next_day=day+dt.timedelta(days=1)
sports=('football','basketball','volleyball','badminton')
current=[('beta',s,None,None,day) for s in sports]
independent=[('ai',s,None,None,None) for s in sports]
today_job=('scores24','badminton',None,None,day)
tomorrow_job=('scores24','badminton',None,None,next_day)
work=current+independent+[('scores24','football',None,None,day),today_job,('scores24','badminton',None,None,day+dt.timedelta(days=5)),tomorrow_job]
blocked={'reason':'http_403'}
ordered,audit=fallback(work,day,clock,blocked,{})
assert audit['active'] and audit['prioritizedDates']==[day.isoformat(),next_day.isoformat()]
assert sorted(map(str,ordered))==sorted(map(str,work))
assert ordered[:7]==work[:7] and ordered[7:10]==[today_job,tomorrow_job,independent[-1]]
assert [j for j in ordered if j[1]!='badminton']==[j for j in work if j[1]!='badminton']
key='Scores24|'+next_day.isoformat()+'|board'
fresh={key:{'provider':'Scores24','date':next_day.isoformat(),'scope':'board','attemptedAt':clock.isoformat(),'lastUsableAt':(clock-dt.timedelta(minutes=30)).isoformat(),'lastUsableStatus':'ok','lastUsableRows':0}}
ordered,audit=fallback(work,day,clock,blocked,fresh)
assert audit['prioritizedDates']==[day.isoformat()] and ordered[7]==today_job
for stamp,status in (((clock-dt.timedelta(hours=2)).isoformat(),'ok'),('bad','ok'),((clock+dt.timedelta(hours=1)).isoformat(),'ok'),(clock.isoformat(),'partial')):
 assert fallback(work,day,clock,blocked,{key:dict(fresh[key],lastUsableAt=stamp,lastUsableStatus=status)})[1]['prioritizedDates']==[day.isoformat(),next_day.isoformat()]
assert fallback(work,day,clock,None,{})[0]==work
assert not fallback([j for j in work if j!=today_job],day,clock,blocked,{})[1]['active']
print('PASS: existing badminton board priority, tomorrow freshness and unchanged request inventory')
# Beta-only fallback must require exact, recent deferral evidence.
beta_key='Betapilive|'+day.isoformat()+'|board'
beta=dict(provider='Betapilive',date=day.isoformat(),scope='board',status='deferred',
          attemptedAt=(clock-dt.timedelta(minutes=30)).isoformat(),
          lastUsableAt=(clock-dt.timedelta(hours=3)).isoformat(),lastUsableStatus='ok',lastUsableRows=4)
ordered,audit=fallback(work,day,clock,None,{beta_key:beta})
assert audit['active'] and audit['reason']=='recent_beta_failure_or_deferral_with_stale_board'
assert ordered[7:10]==[independent[-1],today_job,tomorrow_job]
assert sorted(map(str,ordered))==sorted(map(str,work))
assert [j for j in ordered if j[1]!='badminton']==[j for j in work if j[1]!='badminton']
for patch in (dict(lastUsableAt=(clock-dt.timedelta(minutes=45)).isoformat()),dict(attemptedAt='bad'),
              dict(attemptedAt=(clock-dt.timedelta(hours=4)).isoformat()),
              dict(attemptedAt=(clock+dt.timedelta(hours=1)).isoformat()),
              dict(date=next_day.isoformat()),dict(scope='exact_fixture_detail'),dict(status='ok')):
 assert not fallback(work,day,clock,None,{beta_key:dict(beta,**patch)})[1]['active']
assert fallback(work,day,clock,None,{beta_key:dict(beta,status='failed')})[1]['active']
assert fallback(work,day,clock,blocked,{beta_key:beta})[1]['reason']=='aiscore_access_denied'
print('PASS: stale Beta fallback preserves all original jobs, AiScore priority and other sports')
# A valid empty observation does not prove a worldwide empty schedule.
score_key='Scores24|'+day.isoformat()+'|board'
empty=dict(fresh[key],date=day.isoformat())
ordered,audit=fallback(work,day,clock,None,{score_key:empty})
assert audit['reason']=='empty_current_board_without_positive_beta_evidence'
assert ordered[7:10]==[independent[-1],today_job,tomorrow_job]
assert sorted(map(str,ordered))==sorted(map(str,work))
positive=dict(beta,status='ok',lastUsableAt=(clock-dt.timedelta(minutes=45)).isoformat())
assert not fallback(work,day,clock,None,{score_key:empty,beta_key:positive})[1]['active']
assert not fallback(work,day,clock,None,{score_key:dict(empty,date=next_day.isoformat())})[1]['active']
assert not fallback(work,day,clock,None,{score_key:dict(empty,lastUsableRows=True)})[1]['active']
assert fallback(work,day,clock,None,{beta_key:dict(beta,lastUsableAt=clock.isoformat())})[1]['active']
assert fallback(work,day,clock,blocked,{key:dict(fresh[key],lastUsableAt=(clock-dt.timedelta(minutes=61)).isoformat())})[1]['prioritizedDates']==[day.isoformat(),next_day.isoformat()]
obs_day=dt.date(2026,12,1)
obs_start='2026-12-01T08:00:00Z';obs_end='2026-12-01T09:00:00Z'
obs_prior=observations({},[{'provider':'Scores24','date':'2026-12-04','status':'ok','matches':0}],obs_day,obs_start)
retained=observations(obs_prior,[{'provider':'Scores24','date':'2026-12-04','status':'ok','matches':7,'retainedObservation':True}],obs_day,obs_end)
assert retained['2026-12-04']['lastUsableAt']==obs_start and retained['2026-12-04']['lastUsableRows']==0
dated=observations(obs_prior,[{'provider':'Scores24','date':'2026-12-04','status':'ok','matches':2,'checkedAt':'2026-12-01T08:30:00Z'}],obs_day,obs_end)
assert dated['2026-12-04']['lastUsableAt']=='2026-12-01T08:30:00Z'
future=observations(obs_prior,[{'provider':'Scores24','date':'2026-12-04','status':'ok','matches':9,'checkedAt':'2026-12-01T10:00:00Z'}],obs_day,obs_end)
assert future['2026-12-04']['lastUsableAt']==obs_start
print('PASS: empty-board recovery, exact-day evidence, one-hour freshness and retained timestamps')

