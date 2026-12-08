"""Offline SportsAPI detail-gap tests; no credentials or network."""
import pathlib,runpy
S=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-sportsapi.py')))
raw={'id':99,'sport':'badminton','home':{'id':1,'name':'Test A','kind':'individual'},'away':{'id':2,'name':'Test B','kind':'individual'},'league':{'id':5,'name':'Test Men Singles'},'startTime':'2026-12-01T02:00:00Z','status':{'type':'finished','finish':'regular'},'winner':'home','homeScore':{'current':2,'periods':{'period1':21}},'awayScore':{'current':0,'periods':{'period1':15}}}
day='2026-12-01';checked='2026-12-01T12:00:00+07:00'
full=dict(raw,round={'name':'Final'},venue={'country':{'name':'Testland'}},homeScore={'current':2,'periods':{'period1':21,'period2':21}},awayScore={'current':0,'periods':{'period1':15,'period2':17}})
row=S['normalize'](raw,day,checked)
assert S['detail_gaps'](row)==3
assert S['recover_detail'](row,full,checked)==3
assert row['round']=='Final' and row['country']=='Testland' and S['valid_games'](row)
assert row['prices']==[None,None] and row['fieldEvidence']['round']['sourceMatchId']==row['id']
for bad in (dict(full,id=100),dict(full,home=raw['away'],away=raw['home']),dict(full,startTime='2026-12-01T03:00:00Z'),dict(full,league={'id':6,'name':'Test Men Singles'})):
 try:S['recover_detail'](S['normalize'](raw,day,checked),bad,checked)
 except ValueError:pass
 else:raise AssertionError('Unexpected identity accepted')
invalid=dict(full,homeScore={'current':2,'periods':{'period1':21,'period2':21}},awayScore={'current':0,'periods':{'period1':15,'period2':20}})
row=S['normalize'](raw,day,checked);assert S['recover_detail'](row,invalid,checked)==2 and row['periodScores']==[['21'],['15']]
assert S['normalize'](dict(full,awarded=True),day,checked)['status']=='unconfirmed'
assert S['normalize'](dict(full,awarded=True),day,checked)['winner'] is None
calls=[]
def fetch(url):
 calls.append(url)
 return {'data':full} if url.endswith('/99') else {'data':[raw],'meta':{'date':day,'sport':'badminton','tz':'Asia/Bangkok','nextCursor':None,'complete':True}}
rows,reports=S['collect']([day],fetch=fetch,enabled=True)
assert len(calls)==2 and reports[-1]['filledFields']==3 and rows[0]['round']=='Final'
calls.clear()
assert S['collect']([day],fetch=fetch,enabled=False)[1][0]['status']=='not_configured' and not calls
print('PASS: bounded missing-field detail retrieval, exact source identity and consistent game results')

# Result-only is a restriction on live coverage, not final game scores.
row=S['normalize'](dict(raw,finalResultOnly=True),day,checked)
assert S['detail_gaps'](row)==3
assert S['recover_detail'](row,dict(full,finalResultOnly=True),checked)==3
# Stale upstream rows cannot overwrite a previously recorded result.
rows,reports=S['collect']([day],fetch=lambda url:{'data':[dict(raw,stale=True)],'meta':{'date':day,'sport':'badminton','tz':'Asia/Bangkok','nextCursor':None,'complete':True}},enabled=True)
assert rows==[] and reports[0]['status']=='failed' and reports[0]['rejected']==1
targets=[dict(S['normalize'](raw,day,checked),id='m'+str(i)) for i in range(5)]
assert len({S['detail_targets'](targets,[day],h)[0]['id'] for h in range(5)})==5
assert len(S['detail_targets'](targets,[day],0))==2
print('PASS: final-only completed game recovery, stale evidence rejection and rotating detail budget')

# A detail success or yesterday's board cannot mark today's schedule available.
import ast
tree=ast.parse(pathlib.Path(__file__).with_name('refresh-sports-daily.py').read_text())
scope={}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='badminton_day_health'],type_ignores=[]),'health','exec'),scope)
H=scope['badminton_day_health'];day='2026-12-01'
yesterday={'provider':'Scores24','date':'2026-11-30','status':'ok'}
detail={'provider':'SportsAPI','date':None,'scope':'exact_fixture_detail','status':'ok'}
deferred={'provider':'SportsAPI','date':day,'status':'deferred'}
assert H(day,[yesterday,detail,deferred],[])[0]=='unavailable'
assert H(day,[yesterday,detail,deferred],[])[1]==[deferred]
today={'provider':'Scores24','date':day,'status':'ok'}
assert H(day,[today,deferred],[])[0]=='partial'
assert H(day,[today,yesterday],[])[0]=='ok'
bwf={'provider':'BWF import','date':None,'status':'ok'}
assert H(day,[bwf],[])[0]=='unavailable'
assert H(day,[bwf],[{'provider':'BWF import','date':day}])[0]=='ok'
print('PASS: day-specific source coverage, deferrals and detail-only checks')

# Free quota is 100/day; reserve at most 90 attempts in the local UTC ledger.
import tempfile,datetime as dt,json
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)/'quota.json';now=dt.datetime(2026,11,30,23,59,tzinfo=dt.timezone.utc)
 p.write_text(json.dumps({'date':'2026-11-30','attempts':89}))
 assert S['reserve_request'](p,now)==90
 try:S['reserve_request'](p,now)
 except S['QuotaDeferred']:pass
 else:raise AssertionError('Exceeded daily cap')
 assert S['reserve_request'](p,now+dt.timedelta(minutes=1))==1
 p.write_text('invalid')
 try:S['reserve_request'](p,now)
 except ValueError:pass
 else:raise AssertionError('Corrupt quota ledger accepted')
assert S['HOURLY_CAP']==4 and S['DAILY_CAP']==90
# Page budget includes details, and all unattempted dates remain visible.
requests=[]
def paged(url):
 requests.append(url)
 return {'data':[],'meta':{'date':day,'sport':'badminton','tz':'Asia/Bangkok','nextCursor':str(len(requests)),'complete':True}}
rr,health=S['collect']([day,'2026-12-02','2026-12-03'],fetch=paged,enabled=True)
assert len(requests)==4 and len(health)==3 and health[-1]['status']=='deferred'
print('PASS: UTC quota reset, fail-closed ledger, four-request total cap and explicit deferrals')

# Empty responses are only complete with an explicitly confirmed local day.
meta={'date':day,'sport':'badminton','tz':'Asia/Bangkok','nextCursor':None,'complete':True}
assert S['board_meta'](meta,day)==(None,True)
assert S['board_meta'](dict(meta,complete=False),day)==(None,False)
assert S['board_meta'](dict(meta,nextCursor='next',hasNextPage=True),day)==('next',False)
for bad in (dict(meta,tz='UTC'),dict(meta,date='2026-11-30'),dict(meta,nextCursor='next',hasNextPage=False),dict(meta,hasNextPage=True)):
 try:S['board_meta'](bad,day)
 except ValueError:pass
 else:raise AssertionError('Ambiguous date or pagination accepted')
assert S['collect']([day],fetch=lambda url:{'data':[],'meta':dict(meta,tz='UTC')},enabled=True)[1][0]['status']=='failed'
# When there are no missing details, do not waste the last board request.
from urllib.parse import urlparse,parse_qs
seen=[]
def empty_board(url):
 date=parse_qs(urlparse(url).query)['date'][0];seen.append(date)
 return {'data':[],'meta':dict(meta,date=date)}
requested=[day,'2026-11-30','2026-12-02','2026-12-03']
_,health=S['collect'](requested,fetch=empty_board,enabled=True)
assert set(seen)==set(requested) and len(seen)==4 and all(r['status']=='ok' for r in health)
print('PASS: timezone confirmation, pagination integrity and unused detail allowance')

# Final game evidence gets priority on alternating hours; metadata still gets a turn.
completed=S['normalize'](raw,day,checked)
metadata=dict(completed,id='metadata',status='scheduled',winner=None,score=[None,None],periodScores=[[],[]])
assert S['detail_targets']([metadata,completed],[day],0)[0]['id']==completed['id']
assert {S['detail_targets']([metadata,completed],[day],h)[0]['id'] for h in (0,1,3)} <= {metadata['id'],completed['id']}
print('PASS: completed-game recovery priority within unchanged request cap')

# The last free request is reserved for an actual detail gap even on page-heavy days.
requests=[]
def long_board(url):
 requests.append(url)
 if url.endswith('/99'):return {'data':full}
 return {'data':[raw],'meta':dict(meta,nextCursor=str(len(requests)))}
rows,health=S['collect']([day,'2026-12-02'],fetch=long_board,enabled=True)
assert len(requests)==4 and requests[-1].endswith('/99')
assert health[0]['status']=='partial' and 'reserved' in health[0]['error']
assert health[1]['status']=='deferred'
assert health[-1]['filledFields']==3 and rows[0]['round']=='Final'
print('PASS: multi-page board reserves missing-field detail within four requests')

# Don't burn repeated free requests on unchanged no-gain detail responses.
row=S['normalize'](raw,day,checked)
stamp=dt.datetime.fromisoformat('2026-12-01T06:00:00+00:00')
history={row['id']:{'signature':S['detail_signature'](row),'checkedAt':stamp.isoformat(),'filled':0}}
assert not S['detail_eligible'](row,history,stamp+dt.timedelta(hours=5))
assert S['detail_eligible'](row,history,stamp+dt.timedelta(hours=6))
assert S['detail_eligible'](dict(row,status='live'),history,stamp)
assert S['detail_eligible'](dict(row,round='Semi-final'),history,stamp)
with tempfile.TemporaryDirectory() as td:
 path=pathlib.Path(td)/'history.json'
 S['save_detail_history'](path,history)
 assert S['detail_history'](path,stamp)==history
 assert S['detail_history'](path,stamp+dt.timedelta(days=8))=={}
 calls=[]
 def board(url):
  calls.append(url)
  if url.endswith('/99'):return {'data':raw}
  return {'data':[raw],'meta':dict(meta,date=day)}
 first,health=S['collect']([day],fetch=board,enabled=True,detail_cache_path=path)
 # Use a new empty cache for deterministic real-time test.
 path.unlink(missing_ok=True);calls.clear()
 first,health=S['collect']([day],fetch=board,enabled=True,detail_cache_path=path)
 assert len(calls)==2 and health[-1]['filledFields']==0
 calls.clear()
 second,health=S['collect']([day],fetch=board,enabled=True,detail_cache_path=path)
 assert len(calls)==1 and health[-1]['cooldownMatches']==1 and health[-1]['eligibleMatches']==0
print('PASS: no-gain detail cooldown, state changes reopen recovery, no extra requests')

# Provider placeholder labels must not consume completeness credit or suppress detail recovery.
placeholder=dict(raw,round={'name':' TBD '},venue={'country':{'name':'unknown'}},league=dict(raw['league'],country={'name':' Testland '}))
r=S['normalize'](placeholder,day,checked)
assert r['round']=='' and r['country']=='Testland' and r['countryBasis']=='league'
assert S['detail_gaps'](r)==2
r['round']='N/A';r['country']='ไม่มีข้อมูล'
assert S['detail_gaps'](r)==3
assert S['recover_detail'](r,full,checked)==3 and r['country']=='Testland' and r['round']=='Final'
for x in [dict(raw,home=dict(raw['home'],name='-')),dict(raw,league=dict(raw['league'],name='null'))]:
 try:S['normalize'](x,day,checked)
 except ValueError:pass
 else:raise AssertionError('Placeholder identity accepted')
print('PASS: placeholder metadata triggers real missing-field recovery, valid league country fallback')

# Provider 429 backoff survives hourly/manual runs and UTC midnight.
with tempfile.TemporaryDirectory() as td:
 path=pathlib.Path(td)/'quota.json';stamp=dt.datetime(2026,12,1,23,30,tzinfo=dt.timezone.utc)
 assert S['reserve_request'](path,stamp)==1
 until=S['record_rate_limit'](path,stamp,'10800')
 assert until==stamp+dt.timedelta(hours=3)
 assert json.loads(path.read_text())['attempts']==1
 for delta in (dt.timedelta(minutes=1),dt.timedelta(hours=1),dt.timedelta(hours=2,minutes=59)):
  try:S['reserve_request'](path,stamp+delta)
  except S['QuotaDeferred']:pass
  else:raise AssertionError('Provider cooldown bypassed')
 assert S['reserve_request'](path,until)==1
 assert S['record_rate_limit'](path,until,'Wed, 02 Dec 2026 06:00:00 GMT')==dt.datetime(2026,12,2,6,tzinfo=dt.timezone.utc)
 assert S['record_rate_limit'](path,until,'invalid')==dt.datetime(2026,12,2,6,tzinfo=dt.timezone.utc)
# Actual collector network boundary: one simulated 429; next run makes no call.
from unittest.mock import patch
import os,urllib.error
with tempfile.TemporaryDirectory() as td:
 path=pathlib.Path(td)/'quota.json'
 with patch.dict(os.environ,{'SPORTSAPI_BADMINTON_KEY':'offline-test','SPORTSAPI_BADMINTON_PUBLICATION_APPROVED':'true'}),patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError('https://example.invalid',429,'Rate limit',{'Retry-After':'3600'},None)) as net:
  rows,health=S['collect']([day,'2026-12-02'],quota_path=path)
  assert not rows and net.call_count==1 and health[0]['error']=='HTTP 429'
  rows,health=S['collect']([day,'2026-12-02'],quota_path=path)
  assert not rows and net.call_count==1 and health[0]['status']=='deferred' and 'cooldown' in health[0]['error']
  assert json.loads(path.read_text())['attempts']==1
print('PASS: persisted provider rate limit, Retry-After, no repeated network calls, UTC rollover')

# Recover a missing match-level game total only from complete regular games.
no_total=dict(full,homeScore={'periods':{'period1':21,'period2':21}},awayScore={'periods':{'period1':15,'period2':17}})
r=S['normalize'](no_total,day,checked)
assert r['status']=='completed' and r['score']==['2','0'] and r['winner']==1 and S['valid_games'](r)
assert r['fieldEvidence']['score']['basis']=='complete_regular_game_counts'
assert r['fieldEvidence']['score']['checkedAt']==checked
partial=dict(no_total,homeScore=dict(no_total['homeScore'],current=2))
assert S['normalize'](partial,day,checked)['score']==['2','0']
for bad in (dict(no_total,homeScore=dict(no_total['homeScore'],current=1)),dict(no_total,homeScore=dict(no_total['homeScore'],current='2')),dict(no_total,winner='away'),dict(no_total,status={'type':'finished','finish':'retired'}),dict(no_total,homeScore={'periods':{'period1':21,'period3':21}}),dict(no_total,homeScore={'periods':{'period1':21,'period2':21,'period3':21}},awayScore={'periods':{'period1':15,'period2':17,'period3':17}}),dict(no_total,homeScore={'periods':{'period1':21,'period2':21,'period4':21}}),dict(no_total,homeScore={'periods':{'period1':21,'period2':21}},awayScore={'periods':{'period1':20,'period2':17}}),dict(no_total,awarded=True)):
 row=S['normalize'](bad,day,checked);assert row['status']=='unconfirmed' and row['winner'] is None and 'score' not in row.get('fieldEvidence',{})
three=dict(no_total,homeScore={'periods':{'period1':19,'period2':21,'period3':30}},awayScore={'periods':{'period1':21,'period2':17,'period3':29}})
r=S['normalize'](three,day,checked);assert r['score']==['2','1'] and S['valid_games'](r)
print('PASS: recover missing final score from complete regular games with explicit winner and no contradictory totals')

# A corrupt attempt entry cannot erase cooldowns for other fixtures.
with tempfile.TemporaryDirectory() as td:
 path=pathlib.Path(td)/'history.json';stamp=dt.datetime.now(dt.timezone.utc)
 row=S['normalize'](raw,day,checked)
 entry={'signature':S['detail_signature'](row),'checkedAt':stamp.isoformat(),'filled':0}
 path.write_text(json.dumps({'sportsapi-badminton-bad':{'checkedAt':'invalid'},row['id']:entry}))
 assert S['detail_history'](path,stamp)=={row['id']:entry}
 # A failed detail request rotates away instead of spending every hourly slot.
 path.unlink();calls=[]
 def broken_detail(url):
  calls.append(url)
  if url.endswith('/99'):raise ValueError('Invalid response')
  return {'data':[raw],'meta':dict(meta,date=day)}
 rows,health=S['collect']([day],fetch=broken_detail,enabled=True,detail_cache_path=path)
 assert len(calls)==2 and health[-1]['failedDetails']==1 and health[-1]['status']=='partial'
 calls.clear();rows,health=S['collect']([day],fetch=broken_detail,enabled=True,detail_cache_path=path)
 assert len(calls)==1 and health[-1]['cooldownMatches']==1 and health[-1]['requested']==0
# A repeated fixture across pages with recovered score evidence is not a
# conflicting event merely because observation timestamps differ.
a=S['normalize'](no_total,day,checked);b=S['normalize'](no_total,day,'2026-12-01T12:01:00+07:00')
assert S['fixture_content'](a)==S['fixture_content'](b)
assert S['fixture_content'](a)!=S['fixture_content'](dict(b,score=['2','1']))
import copy
changed=copy.deepcopy(b);changed['fieldEvidence']['score']['basis']='different'
assert S['fixture_content'](a)!=S['fixture_content'](changed)
assert a['fieldEvidence']['score']['checkedAt']==checked
print('PASS: failed-detail cooldown, isolated malformed cache entries and stable recovered score evidence across pages')

# Invalid or disputed game evidence cannot count as complete or consume a
# game-only detail request. Preserve independent metadata recovery.
complete=S['normalize'](full,day,checked)
assert S['valid_games'](complete) and S['detail_gaps'](complete)==0
for flags in ({'winner':True},{'periodScoreConflict':True},{'sourceConflicts':[{'reason':'disputed'}]},{'statusDetail':'awarded'},{'statusDetail':'retired'}):
 disputed=dict(complete,**flags)
 assert not S['valid_games'](disputed) and not S['game_gap'](disputed) and S['detail_gaps'](disputed)==0
 assert not S['detail_targets']([disputed],[day],0)
row=S['normalize'](raw,day,checked);row['periodScoreConflict']=True
assert S['detail_gaps'](row)==2 and S['recover_detail'](row,full,checked)==2
assert row['periodScores']==[['21'],['15']] and row['periodScoreConflict'] is True
assert row['country']=='Testland' and row['round']=='Final'
assert S['detail_signature'](complete)!=S['detail_signature'](dict(complete,periodScoreConflict=True))
assert S['detail_signature'](complete)!=S['detail_signature'](dict(complete,statusDetail='retired'))
print('PASS: strict SportsAPI game evidence and useful detail requests only')


# Missing explicit winner can use the existing exact-detail slot, but a
# contradictory winner or irregular result never becomes a recovery candidate.
missing=dict(raw,winner=None,round={'name':'Final'},venue={'country':{'name':'Testland'}})
row=S['normalize'](missing,day,checked)
assert row['status']=='unconfirmed' and row['winner'] is None and S['winner_gap'](row)
assert S['detail_gaps'](row)==1 and S['detail_targets']([row],[day],0)==[row]
assert S['recover_detail'](row,full,checked)==1
assert row['status']=='completed' and row['winner']==1 and S['valid_games'](row)
assert row['fieldEvidence']['winner']['basis']=='exact_regular_result_detail'
assert not S['winner_gap'](row) and 'sourceWinnerMissing' not in row
for bad in (dict(missing,winner='away'),dict(missing,stale=True),dict(missing,awarded=True),
            dict(missing,status={'type':'finished','finish':'retired'}),
            dict(missing,homeScore={'current':1},awayScore={'current':1}),
            dict(missing,homeScore={'current':0,'periods':{'period1':21,'period2':21}},
                 awayScore={'current':2,'periods':{'period1':15,'period2':17}})):
 assert not S['winner_gap'](S['normalize'](bad,day,checked))
for detail in (dict(full,winner=None),dict(full,winner='away'),dict(full,awarded=True),
               dict(full,homeScore={'current':2,'periods':{'period1':21,'period2':21}},
                    awayScore={'current':0,'periods':{'period1':16,'period2':17}}),
               dict(full,homeScore={'current':2,'periods':{'period1':21,'period2':19,'period3':21}},
                    awayScore={'current':1,'periods':{'period1':15,'period2':21,'period3':17}})):
 candidate=S['normalize'](missing,day,checked)
 assert S['recover_detail'](candidate,detail,checked)==0
 assert candidate['status']=='unconfirmed' and candidate['winner'] is None
for flags in ({'sourceConflicts':[{}]},{'periodScoreConflict':True}):
 candidate=dict(S['normalize'](missing,day,checked),**flags)
 assert not S['winner_gap'](candidate)
 assert S['recover_detail'](candidate,full,checked)==0
calls=[]
def missing_board(url):
 calls.append(url)
 return {'data':full} if url.endswith('/99') else {'data':[missing],'meta':dict(meta,date=day)}
rows,health=S['collect']([day],fetch=missing_board,enabled=True)
assert len(calls)==2 and rows[0]['winner']==1 and health[-1]['filledFields']==1
assert S['HOURLY_CAP']==4 and S['DAILY_CAP']==90
print('PASS: explicit missing winner recovery, matching game prefixes, conflict rejection and unchanged detail quota')


# Every observation of a disputed source ID must be counted as rejected,
# including identical repeats before and after the contradictory page.
clean=dict(full,id=100)
conflicting=dict(full,homeScore={'current':2,'periods':{'period1':21,'period2':21}},
                 awayScore={'current':0,'periods':{'period1':16,'period2':17}})
calls=[]
def disputed_pages(url):
 calls.append(url)
 if len(calls)==1:
  return {'data':[full,full,clean],'meta':dict(meta,count=3,nextCursor='second')}
 return {'data':[conflicting,full],'meta':dict(meta,count=2)}
rows,health=S['collect']([day],fetch=disputed_pages,enabled=True)
assert len(calls)==2 and [r['id'] for r in rows]==['sportsapi-badminton-100']
assert health[0]['received']==5 and health[0]['rejected']==4 and health[0]['conflictingIds']==1
assert health[0]['identicalDuplicates']==0 and health[0]['status']=='partial'
rows,health=S['collect']([day],fetch=lambda url:{'data':[full,full,clean],'meta':dict(meta,count=3)},enabled=True)
assert len(rows)==2 and health[0]['received']==3 and health[0]['identicalDuplicates']==1
assert health[0]['rejected']==0 and health[0]['status']=='ok'
for count in (0,True,'1'):
 rows,health=S['collect']([day],fetch=lambda url:{'data':[full],'meta':dict(meta,count=count)},enabled=True)
 assert not rows and health[0]['status']=='failed'
print('PASS: SportsAPI page count validation, all disputed observations accounted for, identical duplicate handling')
# A malformed/stale copy sharing an explicit badminton ID invalidates
# that group regardless of ordering or pagination. Other sports cannot
# invalidate a valid badminton row just by reusing a numeric source ID.
for bad in (dict(full,stale=True),dict(full,startTime='invalid'),
            dict(full,startTime='2026-12-02T02:00:00Z'),
            dict(full,home=None),dict(full,league={'id':5,'name':'TBD'})):
 for items in ([full,bad,clean],[bad,full,clean],[full,full,bad,clean],[bad,bad,full,clean]):
  rows,health=S['collect']([day],fetch=lambda url:{'data':items,'meta':dict(meta,count=len(items))},enabled=True)
  assert [r['id'] for r in rows]==['sportsapi-badminton-100']
  assert health[0]['rejected']==len(items)-1 and health[0]['conflictingIds']==1
  assert health[0]['identicalDuplicates']==0
  assert health[0]['received']==health[0]['matches']+health[0]['rejected']+health[0]['identicalDuplicates']
 for first,second in ((full,bad),(bad,full)):
  calls=[]
  def malformed_pages(url):
   calls.append(url)
   return {'data':[first,clean],'meta':dict(meta,count=2,nextCursor='second')} if len(calls)==1 else {'data':[second],'meta':dict(meta,count=1)}
  rows,health=S['collect']([day],fetch=malformed_pages,enabled=True)
  assert len(calls)==2 and [r['id'] for r in rows]==['sportsapi-badminton-100']
  assert health[0]['received']==3 and health[0]['rejected']==2 and health[0]['conflictingIds']==1
rows,health=S['collect']([day],fetch=lambda url:{'data':[full,dict(full,sport='football')],'meta':dict(meta,count=2)},enabled=True)
assert len(rows)==1 and health[0]['rejected']==1 and health[0]['conflictingIds']==0
rows,health=S['collect']([day],fetch=lambda url:{'data':[dict(full,stale=True)],'meta':dict(meta,count=1)},enabled=True)
assert not rows and health[0]['rejected']==1 and health[0]['conflictingIds']==0
print('PASS: malformed and stale duplicate isolation, cross-page accounting and wrong-sport separation')



# Distinct explicit pair rosters can establish doubles, but conflicting
# title/kind evidence or repeated athletes cannot establish a valid match.
pair=dict(full,home={'id':10,'name':'Test A / Test C','kind':'pair'},
          away={'id':20,'name':'Test B / Test D','kind':'pair'},
          league={'id':7,'name':'Test Mixed Doubles'},
          homeMembers=[{'id':1},{'id':3}],awayMembers=[{'id':2},{'id':4}])
r=S['normalize'](pair,day,checked)
assert r['discipline']=='doubles' and r['gender']=='mixed'
unknown=dict(pair,home={'id':10,'name':'Pair A'},away={'id':20,'name':'Pair B'},league={'id':7,'name':'Test Open'})
assert S['normalize'](unknown,day,checked)['discipline']=='doubles'
assert S['normalize'](dict(unknown,homeMembers=[{'id':1}],awayMembers=[{'id':2}]),day,checked)['discipline']==''
assert S['normalize'](dict(unknown,homeMembers=[{'id':True},{'id':3}]),day,checked)['discipline']==''
for bad in (dict(pair,homeMembers=[{'id':1},{'id':1}]),
            dict(pair,awayMembers=[{'id':2},{'id':3}]),
            dict(pair,league={'id':7,'name':'Test Men Singles'}),
            dict(pair,home=dict(pair['home'],kind='individual')),
            dict(full,homeMembers=[{'id':1},{'id':3}],awayMembers=[{'id':2},{'id':4}])):
 try:S['normalize'](bad,day,checked)
 except ValueError:pass
 else:raise AssertionError('Contradictory badminton participants accepted')
rows,health=S['collect']([day],fetch=lambda url:{'data':[pair,dict(pair,id=101,awayMembers=[{'id':2},{'id':3}])],'meta':dict(meta,count=2)},enabled=True)
assert len(rows)==1 and health[0]['rejected']==1 and health[0]['status']=='partial'
print('PASS: explicit badminton pair membership, category conflicts and partial roster guards')

# Explicit regular final totals are not sufficient when complete numbered
# games prove a different series score or winner. Preserve the fixture,
# quarantine disputed game evidence, and do not schedule result recovery.
opposite=dict(full,homeScore={'current':2,'periods':{'period1':15,'period2':17}},awayScore={'current':0,'periods':{'period1':21,'period2':21}})
wrong_total=dict(full,homeScore={'current':2,'periods':{'period1':21,'period2':19,'period3':21}},awayScore={'current':0,'periods':{'period1':15,'period2':21,'period3':17}})
for fixture in (opposite,wrong_total,dict(opposite,winner=None),dict(full,winner='away'),dict(full,homeScore=dict(full['homeScore'],current=1)),dict(full,homeScore=dict(full['homeScore'],current='2'))):
 row=S['normalize'](fixture,day,checked)
 assert row['status']=='unconfirmed' and row['winner'] is None
 assert row['periodScoreConflict'] is True and row['periodScores']==[[],[]]
 assert not S['game_gap'](row) and not S['winner_gap'](row)
 assert 'score' not in row.get('fieldEvidence',{})
 assert S['recover_detail'](row,full,checked)==0
assert S['valid_games'](S['normalize'](full,day,checked))
assert S['game_gap'](S['normalize'](raw,day,checked))
assert S['valid_games'](S['normalize'](no_total,day,checked))
assert S['winner_gap'](S['normalize'](missing,day,checked))
assert S['HOURLY_CAP']==4 and S['DAILY_CAP']==90
print('PASS: contradictory complete regular games quarantine result evidence without extra detail requests')

# Payment-required is an account-level denial, not a per-date error.
# First 402 stops all remaining dates and the persisted backoff blocks
# subsequent hourly runs without consuming another reservation.
with tempfile.TemporaryDirectory() as td:
 path=pathlib.Path(td)/'quota.json'
 with patch.dict(os.environ,{'SPORTSAPI_BADMINTON_KEY':'offline-test','SPORTSAPI_BADMINTON_PUBLICATION_APPROVED':'true'}),patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError('https://example.invalid',402,'Payment required',{},None)) as net:
  rows,health=S['collect']([day,'2026-12-02','2026-12-03'],quota_path=path)
  assert not rows and net.call_count==1 and health[0]['error']=='HTTP 402'
  assert all(x['status']=='deferred' for x in health[1:])
  rows,health=S['collect']([day,'2026-12-02'],quota_path=path)
  assert not rows and net.call_count==1 and health[0]['status']=='deferred'
  assert 'payment required cooldown' in health[0]['error']
  saved=json.loads(path.read_text())
  assert saved['attempts']==1 and saved['cooldownReason']=='payment_required'
  assert S['dt'].datetime.fromisoformat(saved['cooldownUntil'])>S['dt'].datetime.now(S['dt'].timezone.utc)
with tempfile.TemporaryDirectory() as td:
 path=pathlib.Path(td)/'quota.json'
 D=S['dt'];stamp=D.datetime(2026,12,7,23,30,tzinfo=D.timezone.utc)
 S['reserve_request'](path,stamp)
 until=S['record_payment_required'](path,stamp)
 assert until==stamp+D.timedelta(hours=24)
 try:S['reserve_request'](path,stamp+D.timedelta(hours=1))
 except S['QuotaDeferred']:pass
 else:raise AssertionError('Payment cooldown lost at UTC midnight')
 assert S['reserve_request'](path,until)==1
print('PASS: payment-required stops remaining dates and prevents repeated requests across runs and UTC midnight')

# Retained independent field/result gaps guide one historical board turn without
# treating the old archive as a current detail response.
historical=S['normalize'](raw,day,checked)
tomorrow='2026-12-03';today='2026-12-02'
current=dict(historical,id='sportsapi-badminton-100',source=S['BASE']+'/100',date=today)
retained={day:[historical],today:[current]}
assert S['historical_game_priority']([day,today],retained,3,today)==day
assert S['historical_game_priority']([day,today],retained,4,today) is None
for bad in (dict(historical,provider='Scores24'),dict(historical,source='https://example.invalid'),dict(S['normalize'](full,day,checked),periodScoreConflict=True),dict(S['normalize'](full,day,checked),statusDetail='Retired'),dict(historical,date=today),S['normalize'](full,day,checked)):
 assert S['historical_game_priority']([day],{day:[bad]},3,today) is None
assert S['detail_targets']([current,historical],[today,tomorrow,day],3,priority_date=day)[0] is historical
assert S['detail_targets']([current],[today,tomorrow,day],3,priority_date=day)[0] is current
calls=[]
def historical_fetch(url):
 calls.append(url)
 if '?' not in url:
  assert url==historical['source']
  return {'data':full}
 from urllib.parse import urlparse,parse_qs
 date=parse_qs(urlparse(url).query)['date'][0]
 return {'data':[raw] if date==day else [],'meta':{'date':date,'sport':'badminton','tz':'Asia/Bangkok','nextCursor':None,'complete':True}}
rows,reports=S['collect']([today,tomorrow,day],fetch=historical_fetch,enabled=True,priority_date=day)
assert len(calls)==4 and len(rows)==1 and S['valid_games'](rows[0])
report=next(r for r in reports if r.get('scope')=='exact_fixture_detail')
assert report['historicalGamePriorityDate']==day
assert report['resultRecovery']['missing_or_incomplete_games']['recovered']==1
assert S['HOURLY_CAP']==4 and S['DAILY_CAP']==90
print('PASS: historical game gap rotation and exact detail recovery under existing request cap')

# The same historical turn now covers missing metadata and explicit final
# result gaps as well; no new board or detail slots are allocated.
metadata_gap=dict(S['normalize'](full,day,checked),round='')
assert S['detail_gaps'](metadata_gap)==1 and not S['game_gap'](metadata_gap)
assert S['historical_game_priority']([day],{day:[metadata_gap]},3,today)==day
assert S['detail_targets']([current,metadata_gap],[today,tomorrow,day],3,priority_date=day)[0] is metadata_gap
winner_missing=S['normalize'](missing,day,checked)
assert S['winner_gap'](winner_missing)
assert S['historical_game_priority']([day],{day:[winner_missing]},3,today)==day
assert S['detail_targets']([current,metadata_gap,winner_missing],[today,tomorrow,day],3,priority_date=day)[0] is winner_missing
assert S['historical_game_priority']([day],{day:[dict(metadata_gap,provider='Scores24')]},3,today) is None
calls=[]
def historical_metadata_fetch(url):
 calls.append(url)
 if '?' not in url:
  assert url==metadata_gap['source']
  return {'data':full}
 from urllib.parse import urlparse,parse_qs
 date=parse_qs(urlparse(url).query)['date'][0]
 return {'data':[dict(full,round=None)] if date==day else [],'meta':{'date':date,'sport':'badminton','tz':'Asia/Bangkok','nextCursor':None,'complete':True}}
rows,reports=S['collect']([today,tomorrow,day],fetch=historical_metadata_fetch,enabled=True,priority_date=day)
assert len(calls)==4 and len(rows)==1 and rows[0]['round']=='Final'
report=next(r for r in reports if r.get('scope')=='exact_fixture_detail')
assert report['historicalFieldPriorityDate']==day and report['filledFields']==1
assert S['HOURLY_CAP']==4 and S['DAILY_CAP']==90
print('PASS: historical metadata and missing-winner priority, unchanged free request caps')
