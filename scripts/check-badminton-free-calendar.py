"""Offline free calendar and quota checks."""
import datetime as dt,pathlib,runpy,tempfile
Y=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-yesterday-results.py')))
now=dt.datetime.fromisoformat('2026-12-01T06:00:00+00:00')
raw={'id':'tr_test','name':'Synthetic Open','start':'2026-12-02','end':'2026-12-06','level':'senior','status':'upcoming','country':'THA','prize_money':25000,'venue':{'name':'Synthetic arena'}}
payload={'data':[raw],'meta':{'as_of':now.isoformat()}}
assert Y['calendar_events'](payload,2026,now)['events'][0]['from']=='2026-12-02'
assert Y['calendar_events'](dict(payload,data=[dict(raw,start='2026-12-02T00:00:00Z')]),2026,now)['rejected']==1
partial=Y['calendar_events'](dict(payload,meta=dict(payload['meta'],next_cursor='more')),2026,now)
assert partial['paginationIncomplete'] and len(partial['events'])==1
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);q=p/'quota.json'
 for i in range(45):assert Y['reserve'](q,now)==i+1
 try:Y['reserve'](q,now)
 except Y['Deferred']:pass
 else:raise AssertionError('Quota exceeded')
 assert Y['reserve'](q,now+dt.timedelta(days=1))==1
 calls=[]
 def fetch(url):
  calls.append(url)
  if '/calendar' in url:
   year=int(url[-4:]);return dict(payload,data=[dict(raw,start=f'{year}-12-02',end=f'{year}-12-06')])
  if '/countries' in url:return {'data':[{'code':'THA','name':'Thailand','players':20,'active_players':10,'titles':3,'titles_by_discipline':{'MS':3}}],'meta':{'as_of':now.isoformat()}}
  if '/series' in url:return {'data':[{'series':'test-open','name':'Test Open','first_year':2020,'last_year':2026,'editions':7,'level':'senior'}],'meta':{'as_of':now.isoformat()}}
  return {'data':[],'meta':{'as_of':now.isoformat()}}
 for _ in range(5):
  rows,reports=Y['collect_free'](now,{'2026-12-01'},p/'calendar.json',q,fetch)
  assert rows==[]
 assert len([u for u in calls if '/calendar' in u])==2
 assert len(calls)==9
 assert len([u for u in calls if '/countries' in u])==1 and len([u for u in calls if '/series' in u])==1
 catalogs=Y['read_json'](p/'calendar.json',{})['catalogs']
 assert catalogs['countries']['entries'][0]['active_players']==10
 assert catalogs['series']['entries'][0]['editions']==7
 assert len(Y['read_json'](p/'calendar.json',{})['seasons'])==2
print('PASS: authorized free calendar, 45-attempt ledger, cache, no fabricated fixtures')

for payload in ({'data':[{'code':'THA','name':'Thailand','players':1,'active_players':2}],'meta':{'as_of':now.isoformat()}},{'data':[],'meta':{'as_of':now.isoformat()}}):
 try:Y['catalog_entries'](payload,'countries',now)
 except ValueError:pass
 else:raise AssertionError('Invalid country catalog accepted')
print('PASS: country and series reference cache, no additional per-run calls')

# Unknown dates are documented, not corrupt records or invented fixtures.
missing=dict(raw,id='tr_unknown',start=None,end=None,status='unknown',series='test-open',elevation_m=200)
half=dict(raw,id='tr_half',end=None)
report=Y['calendar_events'](dict(payload,data=[raw,missing,half]),2026,now)
assert report['received']==3 and report['rejected']==0 and report['incompleteDates']==2
events={e['id']:e for e in report['events']}
assert events['badmintonapi-tr_unknown']['from'] is None and events['badmintonapi-tr_unknown']['to'] is None
assert events['badmintonapi-tr_half']['to'] is None and events['badmintonapi-tr_half']['dateStatus']=='incomplete_dates'
assert events['badmintonapi-tr_unknown']['series']=='test-open' and events['badmintonapi-tr_unknown']['elevationM']==200
invalid=Y['calendar_events'](dict(payload,data=[dict(raw,end='2026-01-01')]),2026,now)
assert invalid['rejectionReasons']=={'Invalid calendar interval':1}
print('PASS: undated tournament metadata retained without inventing intervals')

# Idle reference budget can seed a free, explicitly unbound player directory.
names=Y['search_names']([{'discipline':'singles','status':'scheduled','a':'Alpha Test','b':'Beta Test'},{'discipline':'doubles','status':'scheduled','a':'A / B','b':'C / D'},{'discipline':'singles','status':'scheduled','a':'TBD','b':'Unknown'}])
assert names==['Alpha Test','Beta Test']
response={'data':[{'kind':'player','id':'pl_test','name':'Alpha Test','country':'THA','score':100},{'kind':'player','id':'pl_other','name':'Alpha T','country':None,'score':75}],'meta':{'as_of':now.isoformat()}}
found=Y['player_search'](response,'Alpha Test',now)
assert found['bindingStatus']=='unverified_candidates' and len(found['candidates'])==2
assert Y['choose_player_query'](names,{'alpha test':found},now)=='Beta Test'
assert Y['choose_player_query'](['Alpha Test'],{'alpha test':found},now+dt.timedelta(days=7))=='Alpha Test'
try:Y['player_search'](dict(response,data=[dict(response['data'][0],id='tr_wrong')]),'Alpha Test',now)
except ValueError:pass
else:raise AssertionError('Wrong entity kind accepted')
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';stamp=now.isoformat()
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}})
 calls=[]
 def lookup(url):
  calls.append(url)
  return response if '/search?' in url else {'data':[],'meta':{'as_of':stamp}}
 _,reports=Y['collect_free'](now,{'2026-12-01'},cache,p/'quota.json',lookup,player_names=names)
 assert len(calls)==2 and 'kind=player' in calls[1] and reports[-1]['scope']=='player_search'
 assert Y['read_json'](cache,{})['playerSearch']['alpha test']['bindingStatus']=='unverified_candidates'
print('PASS: free player search, one idle slot, cached candidates only')

# Partial season refresh retains old observations without making them newly checked.
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';stamp=now.isoformat();previous=(now-dt.timedelta(hours=7)).isoformat()
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':previous,'events':[{'id':'badmintonapi-tr_old','name':'Old Open','observedAt':previous,'from':'2026-12-02','to':'2026-12-06'},{'id':'badmintonapi-tr_legacy','name':'Legacy Open','from':None,'to':None}]},'2027':{'checkedAt':stamp}}})
 def partial_lookup(url):
  if '/calendar' in url:return {'data':[raw,dict(raw,id='tr_bad',end='2026-01-01')],'meta':{'as_of':stamp}}
  return {'data':[],'meta':{'as_of':stamp}}
 _,reports=Y['collect_free'](now,{'2026-12-01'},cache,p/'quota.json',partial_lookup)
 season=Y['read_json'](cache,{})['seasons']['2026'];events={e['id']:e for e in season['events']}
 assert season['status']=='partial' and season['retainedCount']==2 and reports[-1]['retainedCount']==2
 assert events['badmintonapi-tr_old']['observedAt']==previous and events['badmintonapi-tr_old']['retainedPrevious'] is True
 assert 'observedAt' not in events['badmintonapi-tr_legacy']
 assert events['badmintonapi-tr_test']['observedAt']==stamp and events['badmintonapi-tr_test']['retainedPrevious'] is False
print('PASS: partial calendar preserves per-event evidence and never refreshes legacy timestamps')

# A partial board may contain the same ID but conflicting or missing facts.
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';stamp=now.isoformat();previous=now-dt.timedelta(hours=7)
 prior_rows=[dict(raw,id='tr_conflict'),dict(raw,id='tr_regression'),dict(raw,id='tr_compatible')]
 prior=Y['calendar_events']({'data':prior_rows,'meta':{'as_of':previous.isoformat()}},2026,previous)
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':prior,'2027':{'checkedAt':stamp}}})
 calls=[]
 def refresh_partial(url):
  calls.append(url)
  if '/calendar' in url:
   return {'data':[dict(prior_rows[0],start='2026-12-03'),dict(prior_rows[1],end=None),dict(prior_rows[2],status='in_progress'),dict(raw,id='tr_new')],'meta':{'as_of':stamp,'next_cursor':'more'}}
  return {'data':[],'meta':{'as_of':stamp}}
 _,reports=Y['collect_free'](now,{'2026-12-01'},cache,p/'quota.json',refresh_partial)
 season=Y['read_json'](cache,{})['seasons']['2026'];events={e['id']:e for e in season['events']}
 assert season['status']=='partial' and season['retainedCount']==2 and len(calls)==2
 assert season['retainedConflictCount']==1 and season['retainedRegressionCount']==1
 assert reports[-1]['retainedConflictCount']==1 and reports[-1]['retainedRegressionCount']==1
 for ident in ('tr_conflict','tr_regression'):
  e=events['badmintonapi-'+ident]
  assert e['from']=='2026-12-02' and e['to']=='2026-12-06' and e['retainedPrevious'] is True and e['observedAt']==previous.isoformat()
 for ident in ('tr_compatible','tr_new'):
  e=events['badmintonapi-'+ident]
  assert e['retainedPrevious'] is False and e['observedAt']==stamp
print('PASS: partial calendar cannot overwrite conflicting or erase known dates; compatible and new entries remain usable')


# A failing optional calendar or catalog must not starve other free data.
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[];clock=[now]
 def rotating_fetch(url):
  calls.append(url);stamp=clock[0].isoformat()
  if 'year=2026' in url or '/countries' in url:raise ValueError('Synthetic source failure')
  if 'year=2027' in url:return {'data':[dict(raw,start='2027-12-02',end='2027-12-06')],'meta':{'as_of':stamp}}
  if '/series' in url:return {'data':[{'series':'test-open','name':'Test Open'}],'meta':{'as_of':stamp}}
  if '/search?' in url:return {'data':[],'meta':{'as_of':stamp}}
  return {'data':[],'meta':{'as_of':stamp}}
 # Same-hour manual refreshes still use one optional call at most.
 for _ in range(5):
  before=len(calls);Y['collect_free'](clock[0],{'2026-12-01'},cache,p/'quota.json',rotating_fetch,player_names=['Alpha Test']);assert len(calls)-before==2
 assert sum('year=2026' in u for u in calls)==1 and sum('/countries' in u for u in calls)==1
 assert sum('year=2027' in u for u in calls)==1 and sum('/series' in u for u in calls)==1 and sum('/search?' in u for u in calls)==1
 saved=Y['read_json'](cache,{})
 assert '2026' not in saved['seasons'] and 'countries' not in saved['catalogs']
 assert saved['seasons']['2027']['events'][0]['from']=='2027-12-02'
 clock[0]=now+dt.timedelta(hours=2)
 Y['collect_free'](clock[0],{'2026-12-01'},cache,p/'quota.json',rotating_fetch)
 assert sum('year=2026' in u for u in calls)==2
print('PASS: optional endpoint failure cooldown, fair free reference rotation and genuine timestamps')

# Country recovery from an already collected exact provider tournament.
match={'id':'badmintonapi-badminton-ev_a','provider':'Badminton API','sourceTournamentId':'tr_test','competition':'Synthetic Open','date':'2026-12-03','country':''}
event=Y['calendar_events']({'data':[raw],'meta':{'as_of':now.isoformat()}},2026,now)['events'][0]
cache={'seasons':{'2026':{'events':[event]}}}
r=dict(match)
assert Y['recover_calendar_country']([r],cache,now)==1 and r['country']=='THA'
assert r['fieldEvidence']['country']['sourceTournamentId']=='tr_test'
assert r['fieldEvidence']['country']['checkedAt']==event['observedAt']
for bad in [dict(event,retainedPrevious=True),dict(event,name='Different Open'),dict(event,observedAt='2026-11-29T00:00:00Z'),dict(event,country='UNK'),dict(event,to='2026-12-02')]:
 r=dict(match)
 assert Y['recover_calendar_country']([r],{'seasons':{'2026':{'events':[bad]}}},now)==0 and r['country']==''
assert Y['recover_calendar_country']([dict(match)],{'seasons':{'2026':{'events':[event,event]}}},now)==0
print('PASS: exact cached tournament country, source evidence and ambiguity guards')

# A failed player query must not monopolize the optional reference slot.
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';stamp=now.isoformat()
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}})
 calls=[]
 def lookup(url):
  calls.append(url)
  if 'Alpha+Test' in url:raise ValueError('Synthetic malformed player response')
  return {'data':[],'meta':{'as_of':stamp}}
 for _ in range(3):Y['collect_free'](now,{'2026-12-01'},cache,p/'quota.json',lookup,player_names=['Alpha Test','Beta Test'])
 assert sum('Alpha+Test' in u for u in calls)==1 and sum('Beta+Test' in u for u in calls)==1 and len(calls)==5
 saved=Y['read_json'](cache,{})
 assert 'alpha test' not in saved['playerSearch'] and saved['playerSearch']['beta test']['checkedAt']==stamp
 assert saved['playerSearchAttempts']['alpha test']==stamp
 assert Y['choose_player_query'](['Alpha Test',None],{},now+dt.timedelta(hours=5),saved['playerSearchAttempts']) is None
 assert Y['choose_player_query'](['Alpha Test'],{},now+dt.timedelta(hours=6),saved['playerSearchAttempts'])=='Alpha Test'
 assert Y['search_names']([{'discipline':'singles','status':'scheduled','a':'ไม่มีข้อมูล','b':'null'}])==[]
print('PASS: failed player searches rotate to other names without replacing source timestamps or adding calls')

# Discover explicitly identified doubles members from yesterday's validated results.
doubles={'id':'ev_pair','status':'finished','team_event':False,'discipline':'MD','start':'2026-11-30T02:00:00Z','tournament':{'id':'tr_test','name':'Synthetic Open'},'side1':{'players':[{'id':'pl_a','name':'Alpha One'},{'id':'pl_b','name':'Beta Two'}]},'side2':{'players':[{'id':'pl_c','name':'Gamma Three'},{'id':'pl_d','name':'Delta Four'}]},'sets':[2,0],'games':[[21,15],[21,17]],'winner':1}
r=Y['normalize'](doubles,now)
assert Y['search_names']([r])==['Alpha One','Beta Two','Delta Four','Gamma Three']
for invalid in (dict(r,sourceConflicts=True),dict(r,sourcePlayers=r['sourcePlayers'][:3]),dict(r,aId='pl_wrong+pl_b'),dict(r,provider='Other')):
 assert not Y['search_names']([invalid])
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';stamp=now.isoformat();calls=[]
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}})
 def lookup(url):
  calls.append(url)
  return {'data':[] if '/search?' in url else [doubles],'meta':{'as_of':stamp}}
 rows,reports=Y['collect_free'](now,{'2026-11-30'},cache,p/'quota.json',lookup)
 assert len(rows)==1 and len(calls)==2 and 'q=Alpha+One' in calls[1]
 assert reports[-1]['bindingStatus']=='unverified_candidates'
print('PASS: explicit doubles member discovery within existing optional call budget')

# Persistent provider cooldown survives UTC rollover and does not consume calls.
import json,os,urllib.error
from unittest.mock import patch
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);ledger=p/'quota.json';stamp=dt.datetime(2026,12,1,23,30,tzinfo=dt.timezone.utc)
 assert Y['reserve'](ledger,stamp)==1
 until=Y['record_backoff'](ledger,stamp,'10800')
 assert until==stamp+dt.timedelta(hours=3)
 for minutes in (1,60,179):
  try:Y['reserve'](ledger,stamp+dt.timedelta(minutes=minutes))
  except Y['Deferred']:pass
  else:raise AssertionError('Cooldown bypassed')
 assert Y['reserve'](ledger,until)==1
 assert Y['record_backoff'](ledger,until,'Wed, 02 Dec 2026 06:00:00 GMT')==dt.datetime(2026,12,2,6,tzinfo=dt.timezone.utc)
 ledger.unlink()
 stamp=dt.datetime(2026,12,1,10,tzinfo=dt.timezone.utc)
 assert Y['record_backoff'](ledger,stamp,daily_exhausted=True)==dt.datetime(2026,12,2,tzinfo=dt.timezone.utc)
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);ledger=p/'quota.json';cache=p/'calendar.json';clock=dt.datetime.now(dt.timezone.utc)
 with patch.dict(os.environ,{'BADMINTONAPI_FREE_KEY':'offline-test','BADMINTONAPI_PUBLICATION_APPROVED':'true'}),patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError('https://example.invalid',429,'Rate limit',{'Retry-After':'3600'},None)) as net:
  rows,reports=Y['collect_free'](clock,{'2026-12-01'},cache,ledger)
  assert not rows and net.call_count==1 and reports[0]['error']=='HTTP 429'
  rows,reports=Y['collect_free'](clock,{'2026-12-01'},cache,ledger)
  assert not rows and net.call_count==1 and reports[0]['status']=='deferred' and 'cooldown' in reports[0]['error']
  assert json.loads(ledger.read_text())['attempts']==1 and not cache.exists()
 # A successful response declaring zero daily quota is retained, but no
 # optional call is attempted and the next run defers before opening a URL.
 ledger.unlink()
 from unittest.mock import MagicMock
 response=MagicMock();response.headers={'X-Quota-Remaining':'0'};response.read.return_value=json.dumps({'data':[],'meta':{'as_of':clock.isoformat()}}).encode()
 with patch.dict(os.environ,{'BADMINTONAPI_FREE_KEY':'offline-test','BADMINTONAPI_PUBLICATION_APPROVED':'true'}),patch('urllib.request.urlopen') as net:
  net.return_value.__enter__.return_value=response
  rows,reports=Y['collect_free'](clock,{'2026-12-01'},cache,ledger)
  assert reports[0]['status']=='ok' and reports[-1]['status']=='deferred' and net.call_count==1
  rows,reports=Y['collect_free'](clock,{'2026-12-01'},cache,ledger)
  assert reports[0]['status']=='deferred' and net.call_count==1 and not cache.exists()
print('PASS: free Badminton API provider backoff, exhausted daily quota and no wasted optional calls')

# Useful calendar rows survive a truncated free response, without inventing
# fixtures or discarding an unobserved previously accepted tournament.
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';stamp=now.isoformat();previous=(now-dt.timedelta(hours=8)).isoformat();calls=[]
 old={'id':'badmintonapi-tr_old','name':'Old Open','from':'2026-12-10','to':'2026-12-12','provider':'Badminton API','observedAt':previous,'retainedPrevious':False}
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':previous,'events':[old]},'2027':{'checkedAt':stamp,'events':[]}}})
 def page(url):
  calls.append(url)
  return {'data':[raw],'meta':{'as_of':stamp,'total_pages':2,'total':4,'next_cursor':'more'}} if '/calendar?' in url else {'data':[],'meta':{'as_of':stamp}}
 rows,reports=Y['collect_free'](now,{'2026-12-01'},cache,p/'quota.json',page)
 season=Y['read_json'](cache,{})['seasons']['2026'];events={x['id']:x for x in season['events']}
 assert len(calls)==2 and not rows and season['status']=='partial' and season['paginationIncomplete'] and reports[-1]['paginationIncomplete']
 assert len(events)==2 and events[old['id']]['retainedPrevious'] and events[old['id']]['observedAt']==previous
 assert events['badmintonapi-tr_test']['observedAt']==stamp and events['badmintonapi-tr_test']['retainedPrevious'] is False
 for marker in ({'total':2},{'total_pages':2},{'next_cursor':'more'}):
  assert Y['calendar_events']({'data':[raw],'meta':dict(as_of=stamp,**marker)},2026,now)['paginationIncomplete']
 conflict=Y['calendar_events']({'data':[raw,dict(raw,name='Different')],'meta':{'as_of':stamp,'next_cursor':'more'}},2026,now)
 assert conflict['events']==[] and conflict['conflictingIds']==1 and conflict['paginationIncomplete']
print('PASS: preserve valid partial calendar entries, retained timestamps and duplicate quarantine within existing call budget')

# Result reject reasons must identify the real blocker without publishing raw
# provider payloads, arbitrary exception messages or additional API requests.
match={'id':'ev_diag','status':'finished','team_event':False,'discipline':'MS','start':'2026-12-01T01:00:00Z','tournament':{'id':'tr_test','name':'Test'},'side1':{'players':[{'id':'pl_a','name':'Player A'}]},'side2':{'players':[{'id':'pl_b','name':'Player B'}]},'sets':[2,0],'games':[[21,15],[21,17]],'winner':1}
invalid=[dict(match,team_event=True),dict(match,discipline='unknown_secret_like_value'),dict(match,games=[]),dict(match,sets=[1,0]),dict(match,start='2026-12-01'),dict(match,side1={'players':[]}),dict(match,games=[[21,20],[21,17]])]
rows,report=Y['collect'](now,{'2026-12-01'},fetch=lambda:{'data':[match,*invalid],'meta':{'as_of':now.isoformat()}},enabled=True)
assert len(rows)==1 and report['received']==8 and report['rejected']==7
assert report['rejectionReasons']=={'not_confirmed_individual_event':1,'missing_or_unknown_field':1,'missing_or_incomplete_games':1,'invalid_match_result':1,'unverified_start':1,'invalid_side_count':1,'invalid_game_score':1}
assert sum(report['rejectionReasons'].values())==report['rejected'] and 'unknown_secret_like_value' not in str(report)
print('PASS: bounded result-rejection diagnostics without exposing raw values')

# A later contradictory result invalidates every previous observation of its
# source ID, including identical duplicates. Unrelated valid fixtures survive.
conflicting=dict(match,games=[[21,16],[21,17]])
other=dict(match,id='ev_other')
rows,report=Y['collect'](now,{'2026-12-01'},fetch=lambda:{'data':[match,match,conflicting,match,other],'meta':{'as_of':now.isoformat()}},enabled=True)
assert [r['id'] for r in rows]==['badmintonapi-badminton-ev_other']
assert report['received']==5 and report['matches']==1 and report['conflictingIds']==1
assert report['rejected']==4 and report['rejectionReasons']=={'conflicting_source_id':4}
# Identical repetitions alone are deduplicated, not rejected.
rows,report=Y['collect'](now,{'2026-12-01'},fetch=lambda:{'data':[match,match,other],'meta':{'as_of':now.isoformat()}},enabled=True)
assert len(rows)==2 and report['rejected']==0 and report['rejectionReasons']=={}
print('PASS: all quarantined result observations counted; identical-only repeats remain valid')

# The observed API returned twelve generic malformed_field failures.
# Distinguish invalid container/type shapes without disclosing upstream values.
malformed=[None,dict(match,discipline=[]),dict(match,start=None),dict(match,side1=None),dict(match,side1={'players':['raw-provider-value']}),dict(match,tournament=None)]
rows,report=Y['collect'](now,{'2026-12-01'},fetch=lambda:{'data':[match,*malformed],'meta':{'as_of':now.isoformat()}},enabled=True)
assert len(rows)==1 and report['rejected']==6
assert report['rejectionReasons']=={'invalid_row_shape':1,'invalid_discipline_type':1,'invalid_start_type':1,'invalid_side_shape':1,'invalid_participant_shape':1,'invalid_tournament_shape':1}
assert 'raw-provider-value' not in str(report)
print('PASS: bounded malformed result shape diagnostics, no source payload disclosure')

# Use only the existing idle free reference slot for independently verified
# detail recovery of a rejected string-participant result from yesterday UTC.
clock=now+dt.timedelta(days=1);stamp=clock.isoformat();day={'2026-12-01'}
summary=dict(match,side1={'players':['pl_a']},side2={'players':['Player B']})
detail={'data':match,'meta':{'as_of':stamp}}
assert Y['recover_result_detail'](summary,detail,clock,day)['id']=='badmintonapi-badminton-ev_diag'
assert not Y['detail_candidate'](summary,now,day)
for bad in (dict(match,id='ev_other'),dict(match,games=[[21,16],[21,17]]),dict(match,side1={'players':[{'id':'pl_wrong','name':'Other Player'}]}),dict(match,side2={'players':['Player B']}),dict(match,tournament={'id':'tr_wrong','name':'Wrong'}),dict(match,start='2026-12-01T02:00:00Z')):
 try:Y['recover_result_detail'](summary,dict(detail,data=bad),clock,day)
 except (ValueError,TypeError,KeyError,AttributeError):pass
 else:raise AssertionError('Unverified detail accepted')
for original in (dict(summary,winner=True),dict(summary,side2={'players':['B. P.']})):
 try:Y['recover_result_detail'](original,detail,clock,day)
 except (ValueError,TypeError,KeyError,AttributeError):pass
 else:raise AssertionError('Unverified summary accepted')
try:Y['recover_result_detail'](summary,dict(detail,meta={'as_of':(clock-dt.timedelta(hours=3)).isoformat()}),clock,day)
except ValueError:pass
else:raise AssertionError('Stale detail accepted')
for records in ([summary,summary],[summary,match]):
 candidates=[]
 Y['collect'](clock,day,fetch=lambda:{'data':records,'meta':{'as_of':stamp}},enabled=True,detail_candidates=candidates)
 assert not candidates
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}})
 def detail_fetch(url):
  calls.append(url)
  if '/events/' in url:return detail
  return {'data':[summary],'meta':{'as_of':stamp}}
 rows,reports=Y['collect_free'](clock,day,cache,p/'quota.json',detail_fetch)
 assert len(calls)==2 and calls[-1].endswith('/events/ev_diag') and len(rows)==1
 assert reports[0]['rejected']==1 and reports[-1]['scope']=='yesterday_result_detail' and reports[-1]['matches']==1
 assert 'ev_diag' not in str(reports)
 rows,reports=Y['collect_free'](clock,day,cache,p/'quota.json',detail_fetch)
 assert len(calls)==3 and not rows
print('PASS: bounded yesterday detail recovery, exact source/participant proof, stale/conflict guards and shared optional budget')

# Participant diagnostics reveal only fixed types and counts, not raw labels.
candidates=[]
bad_shapes=[dict(match,id='ev_number',side1={'players':[123]}),dict(match,id='ev_null',side1={'players':[None]}),dict(match,id='ev_array',side1={'players':[['raw-private-value']]}),summary]
rows,report=Y['collect'](clock,day,fetch=lambda:{'data':bad_shapes,'meta':{'as_of':stamp}},enabled=True,detail_candidates=candidates)
assert not rows and report['rejected']==4 and report['detailCandidateMatches']==1
assert report['rejectedParticipantTypes']=={'array':1,'null':1,'number':1,'object':3,'string':2}
assert 'raw-private-value' not in str(report) and 'pl_a' not in str(report)
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}})
 def detail_fetch(url):
  calls.append(url)
  if '/events/' in url:raise urllib.error.HTTPError(url,403,'private-provider-error',{},None)
  return {'data':[summary],'meta':{'as_of':stamp}}
 rows,reports=Y['collect_free'](clock,day,cache,p/'quota.json',detail_fetch)
 assert not rows and len(calls)==2 and reports[0]['detailRecoveryStatus']=='detail_not_verified'
 assert reports[-1]['error']=='HTTP 403' and 'private-provider-error' not in str(reports)
 rows,reports=Y['collect_free'](clock,day,cache,p/'quota.json',detail_fetch)
 assert len(calls)==3 and reports[0]['detailRecoveryStatus']=='retry_cooldown'
print('PASS: participant type diagnostics, detail status and HTTP errors without raw values or extra calls')

# Don't use the free detail request on rows whose other evidence is invalid.
for bad in (dict(summary,winner=True),dict(summary,games=[]),dict(summary,tournament={'id':'unknown','name':'Test'}),dict(summary,side1={'players':['unknown']}),dict(summary,side2={'players':[{'id':'pl_b','name':42}]})):
 assert not Y['detail_candidate'](bad,clock,day)
assert Y['detail_candidate'](summary,clock,day)
second=dict(summary,id='ev_second')
candidate,attempts,count=Y['detail_attempt_selection']([summary,second],{},clock)
assert candidate in (summary,second) and count==2 and not attempts
first_key=Y['detail_attempt_key'](candidate)
attempts[first_key]=stamp
next_candidate,attempts,count=Y['detail_attempt_selection']([summary,second],attempts,clock+dt.timedelta(hours=2))
assert next_candidate!=candidate and count==1 and len(attempts)==1
attempts[Y['detail_attempt_key'](next_candidate)]=(clock+dt.timedelta(hours=2)).isoformat()
assert Y['detail_attempt_selection']([summary,second],attempts,clock+dt.timedelta(hours=4))[0] is None
assert Y['detail_attempt_selection']([summary,second],attempts,clock+dt.timedelta(hours=6))[0]==candidate
assert not Y['detail_attempt_selection']([],dict(attempts,invalid=stamp),clock+dt.timedelta(days=2))[1]
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}})
 def detail_fetch(url):
  calls.append(url)
  if '/events/' in url:raise urllib.error.HTTPError(url,403,'private-provider-error',{},None)
  return {'data':[summary,second],'meta':{'as_of':stamp}}
 rows,reports=Y['collect_free'](clock,day,cache,p/'quota.json',detail_fetch)
 assert not rows and len(calls)==2 and reports[0]['detailEligibleUncooledMatches']==2
 retained=Y['read_json'](cache,{})['resultDetailAttempts']
 assert len(retained)==1 and list(retained)[0] in (Y['detail_attempt_key'](summary),Y['detail_attempt_key'](second))
 assert 'ev_diag' not in str(retained) and 'ev_second' not in str(retained)
print('PASS: strict summary eligibility, hashed per-event retry rotation and unchanged free call budget')

# Exact provider IDs in a result can use the provider's own player search
# identity, never infer a binding from the original query or candidate score.
reference_entry={'source':Y['SEARCH_URL'],'checkedAt':stamp,'bindingStatus':'unverified_candidates','query':'unrelated name','candidates':[{'id':'pl_a','name':'Player A'},{'id':'pl_b','name':'Player B'}]}
cache_data={'schema':1,'playerSearch':{'unrelated':reference_entry}}
index=Y['player_reference_index'](cache_data,clock)
assert set(index)=={'pl_a','pl_b'}
id_summary=dict(match,side1={'players':['pl_a']},side2={'players':['pl_b']})
rows,report=Y['collect'](clock,day,fetch=lambda:{'data':[id_summary],'meta':{'as_of':stamp}},enabled=True,player_reference=index)
assert len(rows)==1 and rows[0]['aId']=='pl_a' and rows[0]['a']=='Player A' and rows[0]['winner']==1
assert len(rows[0]['playerIdentityEvidence'])==2 and rows[0]['playerIdentityEvidence'][0]['associationBasis']=='exact_provider_player_id'
assert report['referenceRecoveredMatches']==1 and not report['rejected']
# String names, unresolved IDs, stale references and conflicting names
# cannot recover a match; do not infer identity even for exact query names.
for bad in (dict(id_summary,side2={'players':['Player B']}),dict(id_summary,side2={'players':['pl_missing']})):
 rows,report=Y['collect'](clock,day,fetch=lambda:{'data':[bad],'meta':{'as_of':stamp}},enabled=True,player_reference=index)
 assert not rows and report['rejected']==1
 assert 'pl_missing' not in str(report)
conflicting=dict(reference_entry,candidates=[{'id':'pl_a','name':'Different Player'}])
assert set(Y['player_reference_index']({'schema':1,'playerSearch':{'a':reference_entry,'b':conflicting}},clock))=={'pl_b'}
assert not Y['player_reference_index'](cache_data,clock+dt.timedelta(days=8))
assert not Y['player_reference_index'](cache_data,clock-dt.timedelta(seconds=1))
assert not Y['player_reference_index']({'schema':1,'playerSearch':{'a':dict(reference_entry,source='https://example.invalid')}},clock)
# Mixed identities and bad scores retain the original strict guards.
for bad in (dict(id_summary,games=[]),dict(id_summary,side2={'players':['pl_a']})):
 rows,report=Y['collect'](clock,day,fetch=lambda:{'data':[bad],'meta':{'as_of':stamp}},enabled=True,player_reference=index)
 assert not rows and report['rejected']==1
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 Y['save_json'](cache,dict(cache_data,seasons={'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},catalogs={'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}))
 def reference_fetch(url):
  calls.append(url)
  return {'data':[id_summary] if url==Y['URL'] else [],'meta':{'as_of':stamp}}
 rows,reports=Y['collect_free'](clock,day,cache,p/'quota.json',reference_fetch)
 assert len(rows)==1 and reports[0]['referenceRecoveredMatches']==1 and reports[0]['referencePlayerIds']==2
 assert len(calls)<=2 and not any('/events/' in u for u in calls)
print('PASS: exact provider ID cache recovery, conflict and freshness guards, no additional requests')

assert Y['detail_failure_reason'](ValueError('Invalid participant shape'))=='detail_participant_shape'
assert Y['detail_failure_reason'](ValueError('Conflicting detail participant'))=='participant_mismatch'
assert Y['detail_failure_reason'](ValueError('sensitive unrecognized value'))=='invalid_detail_value'
assert Y['detail_failure_reason'](KeyError('private_key_name'))=='missing_detail_field'
assert Y['detail_failure_reason'](urllib.error.HTTPError('https://example.invalid',403,'private',{},None))=='http_error'
print('PASS: specific bounded detail rejection reasons')

# Production reported 24 participant strings but no eligible detail rows.
# Identify the next blocker without changing acceptance or request limits.
cases=[(dict(summary,id='ev_no_games',games=[]),'incomplete_games'),
       (dict(summary,id='ev_bad_game',games=[[21,20],[21,17]]),'invalid_game_score'),
       (dict(summary,id='ev_bad_winner',winner=True),'invalid_match_score'),
       (dict(summary,id='ev_bad_tour',tournament={'id':'bad','name':'Test'}),'tournament_identity'),
       (dict(summary,id='ev_bad_name',side1={'players':['unknown']}),'participant_identity'),
       (dict(summary,id='ev_bad_start',start='2026-12-01'),'start_timezone'),
       (dict(summary,id='ev_outside',start='2026-11-30T01:00:00Z'),'outside_yesterday_utc')]
for row,reason in cases:
 assert Y['detail_eligibility'](row,clock,day)==reason
 assert not Y['detail_candidate'](row,clock,day)
candidates=[]
rows,report=Y['collect'](clock,day,fetch=lambda:{'data':[summary,*[row for row,reason in cases]],'meta':{'as_of':stamp}},enabled=True,detail_candidates=candidates)
assert not rows and candidates==[summary]
assert report['detailEligibilityReasons']==dict([('eligible',1)]+[(reason,1) for row,reason in cases])
assert 'ev_no_games' not in str(report) and 'unknown' not in str(report['detailEligibilityReasons'])
candidates=[]
rows,report=Y['collect'](clock,day,fetch=lambda:{'data':[summary,summary],'meta':{'as_of':stamp}},enabled=True,detail_candidates=candidates)
assert not candidates and report['detailEligibilityReasons']=={'duplicate_event_observation':2}
print('PASS: exact detail eligibility reason counts without relaxing result validation')

# Both live collectors pace the persistent UTC ledger across repeated runs.
# Local caps remain 45 and 90; no extra free quota is assumed.
S=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-sportsapi.py')))
for scope,fn,cap,per_hour,exception,backoff in (
 (Y,'reserve',45,2,Y['Deferred'],'record_backoff'),
 (S,'reserve_request',90,4,S['QuotaDeferred'],'record_rate_limit')):
 with tempfile.TemporaryDirectory() as td:
  path=pathlib.Path(td)/'quota.json'
  first=dt.datetime(2026,12,2,0,0,tzinfo=dt.timezone.utc)
  total=0
  for hour in range(24):
   current=first+dt.timedelta(hours=hour)
   spent=0
   for _ in range(10):
    try:
     total=scope[fn](path,current,paced=True)
     spent+=1
    except exception:break
   assert spent<=per_hour and total<=cap*(hour+1)//24
  assert total==cap
  assert scope[fn](path,first+dt.timedelta(days=1),paced=True)==1
  # Persist hour counts through a provider cooldown write.
  current=first+dt.timedelta(days=1)
  scope[backoff](path,current,'7200')
  state=Y['read_json'](path,{})
  assert state['hourAttempts']==1 and state['attempts']==1
  try:scope[fn](path,current+dt.timedelta(minutes=30),paced=True)
  except exception:pass
  else:raise AssertionError('Provider cooldown bypassed')
  assert scope[fn](path,current+dt.timedelta(hours=2),paced=True)==2
  # Upgrade a pre-pacing ledger without resetting already spent daily quota.
  Y['save_json'](path,{'date':'2026-12-02','attempts':cap})
  try:scope[fn](path,first+dt.timedelta(hours=7),paced=True)
  except exception:pass
  else:raise AssertionError('Exhausted existing ledger bypassed')
print('PASS: persistent hourly quota pacing for both badminton free APIs')

# Tournament metadata is independent of fixture and player identity. Real
# observed Guwahati label forms are represented with synthetic metadata.
calendar_now=dt.datetime.fromisoformat('2026-12-03T05:00:00+00:00')
calendar_stamp='2026-12-03T02:25:00+00:00'
event={'id':'badmintonapi-tr_test','name':'2026 Guwahati Masters','from':'2026-12-01','to':'2026-12-06','dateStatus':'confirmed_range','country':'IND','city':'Example City','venue':'Example Arena','prizeMoney':120000,'provider':'Badminton API','source':'https://badmintonapi.com/documentation/calendar','observedAt':calendar_stamp,'retainedPrevious':False}
catalog={'source':Y['CATALOG_URLS']['countries'],'status':'ok','checkedAt':calendar_stamp,'entries':[{'id':'IND','name':'India'}]}
calendar_cache={'schema':1,'seasons':{'2026':{'events':[event]}},'catalogs':{'countries':catalog}}
forms=['Guwahati Masters','Guwahati Masters. Women. Doubles','Guwahati Masters. Mixed','Guwahati Masters Mixed Doubles','Guwahati Masters, Women Singles','2026 Guwahati Masters, Singles']
fixtures=[{'id':'synthetic-'+str(i),'provider':'Scores24','date':'2026-12-03','competition':name,'country':'India' if i%2 else 'World','aId':'a','bId':'b'} for i,name in enumerate(forms)]
audit=Y['enrich_fixture_calendar'](fixtures,calendar_cache,calendar_now)
assert audit['matched']==len(forms) and audit['venue']==len(forms) and audit['prizeMoney']==len(forms)
assert all(r['tournamentCalendar']['hostCountry']=='India' and r['tournamentCalendar']['prizeMoney']=={'amount':120000,'currency':None} for r in fixtures)
assert all(r['aId']=='a' and r['bId']=='b' and 'sourceTournamentId' not in r for r in fixtures)
assert fixtures[0]['country']=='World'
assert Y['enrich_fixture_calendar'](fixtures,calendar_cache,calendar_now+dt.timedelta(days=2))['matched']==0
assert all('tournamentCalendar' not in r for r in fixtures)
for replacement in ({'name':'2026 Guwahati Masters Junior'},{'name':'2025 Guwahati Masters'},{'from':'2026-12-04'},{'retainedPrevious':True},{'country':'MAS'}):
 testrow=dict(fixtures[1]);bad=dict(calendar_cache,seasons={'2026':{'events':[dict(event,**replacement)]}})
 assert Y['enrich_fixture_calendar']([testrow],bad,calendar_now)['matched']==0
ambiguous=dict(calendar_cache,seasons={'2026':{'events':[event,dict(event,id='badmintonapi-tr_other')]}})
assert Y['enrich_fixture_calendar']([dict(fixtures[0])],ambiguous,calendar_now)['ambiguous']==1
assert Y['enrich_fixture_calendar']([dict(fixtures[1],country='Malaysia')],calendar_cache,calendar_now)['countryConflict']==1
assert Y['enrich_fixture_calendar']([dict(fixtures[1],sourceConflicts=[{}])],calendar_cache,calendar_now)['matched']==0
print('PASS: exact calendar title/date metadata, country consistency, currency uncertainty and stale evidence removal')
# Missing cache is not a new negative observation. Preserve a still-fresh
# attached proof only when relevant season entries are wholly unavailable.
retained=dict(fixtures[0])
assert Y['enrich_fixture_calendar']([retained],calendar_cache,calendar_now)['matched']==1
prior_proof=retained['tournamentCalendar'].copy()
empty_cache={'schema':1,'seasons':{}}
audit=Y['enrich_fixture_calendar']([retained],empty_cache,calendar_now)
assert audit['retainedFreshProof']==audit['matched']==1
assert retained['tournamentCalendar']==prior_proof
for patch in (dict(competition='Different Open'),dict(competition='2025 Guwahati Masters'),dict(country='Malaysia'),
              dict(supplemental=True),dict(sourceConflicts=[{}]),dict(alsoReportedBy=[{'mappingConflict':True}])):
 row=dict(retained,**patch)
 assert Y['enrich_fixture_calendar']([row],empty_cache,calendar_now)['retainedFreshProof']==0
 assert 'tournamentCalendar' not in row
stale=dict(retained)
assert Y['enrich_fixture_calendar']([stale],empty_cache,calendar_now+dt.timedelta(days=2))['matched']==0
assert 'tournamentCalendar' not in stale
future=dict(retained,tournamentCalendar=dict(prior_proof,checkedAt=(calendar_now+dt.timedelta(hours=1)).isoformat()))
assert Y['enrich_fixture_calendar']([future],empty_cache,calendar_now)['matched']==0
# A present season record, including an explicit empty season, must not
# silently restore old metadata in place of the current cache.
for cache in (ambiguous,{'schema':1,'seasons':{'2026':{'events':[]}}}):
 row=dict(retained)
 assert Y['enrich_fixture_calendar']([row],cache,calendar_now)['retainedFreshProof']==0
 assert 'tournamentCalendar' not in row
print('PASS: fresh retained calendar proof survives absent cache, but not stale, conflicting or present negative evidence')

# Retained Scores24 Odisha labels explicitly say 2024 while the calendar
# names the 2026 edition. A date match must not overwrite that contradiction.
odisha=dict(event,name='2026 Odisha Masters',**{'from':'2026-12-08','to':'2026-12-13'})
odisha_cache=dict(calendar_cache,seasons={'2026':{'events':[odisha]}})
odisha_rows=[dict(fixtures[0],date='2026-12-08',competition='Odisha Masters 2024, MD') for _ in range(16)]
audit=Y['enrich_fixture_calendar'](odisha_rows,odisha_cache,calendar_now)
assert audit['editionYearConflict']==16 and audit['unmatched']==16 and audit['matched']==0
assert all('tournamentCalendar' not in row for row in odisha_rows)
for label in ('Odisha Masters 2026, MD','2026 Odisha Masters, MD','Odisha Masters. MD','Odisha Masters 2026, Women Singles'):
 row=dict(fixtures[0],date='2026-12-08',competition=label)
 assert Y['enrich_fixture_calendar']([row],odisha_cache,calendar_now)['matched']==1
for label in ('Odisha Masters 2024, MD','2024 Odisha Masters. WD'):
 row=dict(fixtures[0],date='2026-12-08',competition=label)
 assert Y['enrich_fixture_calendar']([row],odisha_cache,calendar_now)['editionYearConflict']==1
 assert Y['enrich_fixture_calendar']([row],odisha_cache,calendar_now+dt.timedelta(days=2))['editionYearConflict']==0
cross_event=dict(event,name='2025 Example Open',**{'from':'2025-12-30','to':'2026-01-02'})
cross_cache=dict(calendar_cache,seasons={'2025':{'events':[cross_event]}})
cross=dict(fixtures[0],date='2026-01-01',competition='Example Open 2025, MD')
assert Y['enrich_fixture_calendar']([cross],cross_cache,calendar_now)['matched']==1
assert Y['enrich_fixture_calendar']([dict(cross,competition='Example Open 2026, MD')],cross_cache,calendar_now)['matched']==0
print('PASS: edition-year conflicts remain unmatched; same-year category labels and cross-year ranges')


# When the results request uses the last paced slot, a calendar request
# rejected locally must not create a false two-hour retry cooldown.
import os,json
from unittest.mock import patch,MagicMock
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);ledger=p/'quota.json';cache=p/'calendar.json'
 clock=dt.datetime.now(dt.timezone.utc)
 ceiling=Y['FREE_CAP']*(clock.hour+1)//24
 Y['save_json'](ledger,{'date':clock.date().isoformat(),'attempts':ceiling-1,'hour':clock.strftime('%Y-%m-%dT%H'),'hourAttempts':0})
 body=json.dumps({'data':[],'meta':{'as_of':clock.isoformat()}}).encode()
 with patch.dict(os.environ,{'BADMINTONAPI_FREE_KEY':'offline-test','BADMINTONAPI_PUBLICATION_APPROVED':'true'}),patch('urllib.request.urlopen') as net:
  response=net.return_value.__enter__.return_value
  response.headers={};response.read.return_value=body
  rows,reports=Y['collect_free'](clock,{clock.date().isoformat()},cache,ledger)
  assert not rows and net.call_count==1
  assert reports[0]['status']=='ok' and any(r['scope']=='season_calendar' and r['status']=='deferred' for r in reports)
  assert not Y['read_json'](cache,{}).get('optionalAttempts')
  assert Y['read_json'](ledger,{})['attempts']==ceiling
# A real optional request that fails still records its attempt, preserving
# existing cooldown behavior without spending extra requests.
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);calls=[]
 def fail_optional(url):
  calls.append(url)
  if '/calendar' in url:raise OSError('offline fixture')
  return {'data':[],'meta':{'as_of':clock.isoformat()}}
 rows,reports=Y['collect_free'](clock,{clock.date().isoformat()},p/'calendar.json',p/'quota.json',fail_optional)
 assert len(calls)==2 and len(Y['read_json'](p/'calendar.json',{})['optionalAttempts'])==1
 assert any(r['scope']=='season_calendar' and r['status']=='failed' for r in reports)
print('PASS: local quota deferrals do not consume optional endpoint cooldown; real failures do')

# Exact tournament reference recovery must not accept a guessed event name,
# stale calendar entry or conflicting provider ID. Use an independent clock.
ref_clock=dt.datetime.fromisoformat('2026-12-02T12:00:00+00:00')
ref_day={'2026-12-01'}
ref_event={'id':'badmintonapi-tr_test','name':'Test','from':'2026-12-01','to':'2026-12-03','dateStatus':'confirmed_range','provider':'Badminton API','source':'https://badmintonapi.com/documentation/calendar','observedAt':(ref_clock-dt.timedelta(hours=1)).isoformat(),'retainedPrevious':False}
ref_cache={'schema':1,'seasons':{'2026':{'events':[ref_event]}}}
ref_summary=dict(summary,tournament='tr_test')
ref_payload={'data':[ref_summary],'meta':{'as_of':ref_clock.isoformat()}}
candidates=[]
rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:ref_payload,enabled=True,detail_candidates=candidates,tournament_cache=ref_cache)
assert not rows and len(candidates)==1 and candidates[0]['tournament']=={'id':'tr_test','name':'Test'}
assert report['tournamentReferenceShapes']=={'provider_tournament_id':1}
assert report['tournamentReferenceResolvedObservations']==1 and report['tournamentReferenceRecoveredMatches']==0
assert Y['recover_result_detail'](candidates[0],{'data':match,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)['sourceTournamentId']=='tr_test'
for tour in ('tr_test',{'id':'tr_test'}):
 rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:{'data':[dict(match,tournament=tour)],'meta':{'as_of':ref_clock.isoformat()}},enabled=True,tournament_cache=ref_cache)
 assert len(rows)==1 and rows[0]['tournamentIdentityEvidence']['sourceTournamentId']=='tr_test'
 assert report['tournamentReferenceRecoveredMatches']==1
for tour in ('Test','tr_other',{'id':'tr_test','name':42},None):
 x=dict(ref_summary,tournament=tour)
 assert Y['tournament_reference'](x,ref_cache,ref_clock)==(x,None)
for bad in (dict(ref_event,retainedPrevious=True),dict(ref_event,observedAt=(ref_clock-dt.timedelta(days=2)).isoformat()),dict(ref_event,provider='Other'),dict(ref_event,source='https://example.invalid'),dict(ref_event,**{'from':'2026-12-02'}),dict(ref_event,dateStatus='incomplete_dates')):
 cache={'schema':1,'seasons':{'2026':{'events':[bad]}}}
 assert Y['tournament_reference'](ref_summary,cache,ref_clock)==(ref_summary,None)
duplicate={'schema':1,'seasons':{'2026':{'events':[ref_event,ref_event]}}}
assert Y['tournament_reference'](ref_summary,duplicate,ref_clock)==(ref_summary,None)
print('PASS: strict tournament reference recovery, detail eligibility, stale and ambiguous calendar guards')

# A summary with a stable tournament ID can use the existing detail slot
# even without a usable calendar. Only a complete matching detail is published.
for tour in ('tr_test',{'id':'tr_test'}):
 candidate=dict(summary,tournament=tour)
 assert Y['detail_eligibility'](candidate,ref_clock,ref_day)=='eligible'
 row=Y['recover_result_detail'](candidate,{'data':match,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)
 assert row['sourceTournamentId']=='tr_test' and row['competition']=='Test'
 try:Y['recover_result_detail'](candidate,{'data':dict(match,tournament={'id':'tr_other','name':'Test'}),'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)
 except ValueError:pass
 else:raise AssertionError('Mismatched detail tournament ID accepted')
 for invalid_tour in ('Test',None,{'id':'tr_test','name':42}):
  assert Y['detail_eligibility'](dict(candidate,tournament=invalid_tour),ref_clock,ref_day)=='tournament_identity'
print('PASS: exact ID-only tournament detail eligibility without calendar and no name-only association')

# Missing names can be recovered only with stable IDs in the same side,
# while an ID-looking string must not match the other player's name.
for candidate in (dict(match,tournament='tr_test'),dict(match,side1={'players':[{'id':'pl_a'}]}),dict(match,side2={'players':[{'id':'pl_b','name':''}]})):
 assert Y['detail_eligibility'](candidate,ref_clock,ref_day)=='eligible'
 row=Y['recover_result_detail'](candidate,{'data':match,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)
 assert row['aId']=='pl_a' and row['bId']=='pl_b' and row['competition']=='Test'
for bad in (dict(summary,side1={'players':[{'id':'pl_a','name':42}]}),dict(summary,side1={'players':[{'id':'pl_b'}]},side2={'players':['pl_b']})):
 assert Y['detail_eligibility'](bad,ref_clock,ref_day)=='participant_identity'
wrong_id=dict(match,side1={'players':[{'id':'pl_other','name':'pl_a'}]})
for bad in (wrong_id,dict(match,side1={'players':[{'id':'pl_a','name':'Other Player'}]})):
 candidate=summary if bad==wrong_id else dict(summary,side1={'players':[{'id':'pl_a','name':'Player A'}]})
 try:Y['recover_result_detail'](candidate,{'data':bad,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)
 except ValueError:pass
 else:raise AssertionError('Conflicting participant identity accepted')
assert Y['detail_eligibility'](match,ref_clock,ref_day)=='no_string_participant'
print('PASS: ID-only detail recovery and strict participant identity without name fallback for provider IDs')

# Reuse the validated provider identity cache for ID-only player objects;
# this must not consume the optional detail slot or overwrite explicit names.
ref_entry={'source':Y['SEARCH_URL'],'checkedAt':ref_clock.isoformat(),'bindingStatus':'unverified_candidates','candidates':[{'id':'pl_a','name':'Player A'},{'id':'pl_b','name':'Player B'}]}
ref_index=Y['player_reference_index']({'schema':1,'playerSearch':{'test':ref_entry}},ref_clock)
object_summary=dict(match,side1={'players':[{'id':'pl_a'}]},side2={'players':[{'id':'pl_b','name':''}]})
object_candidates=[]
rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:{'data':[object_summary],'meta':{'as_of':ref_clock.isoformat()}},enabled=True,detail_candidates=object_candidates,player_reference=ref_index)
assert len(rows)==1 and not object_candidates and report['referenceRecoveredMatches']==1
assert rows[0]['a']=='Player A' and rows[0]['b']=='Player B'
assert len(rows[0]['playerIdentityEvidence'])==2
for bad in (dict(object_summary,side1={'players':[{'id':'pl_a','name':42}]}),dict(object_summary,side1={'players':[{'id':'pl_missing'}]}),dict(object_summary,side1={'players':[{'id':'pl_b'}]})):
 rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:{'data':[bad],'meta':{'as_of':ref_clock.isoformat()}},enabled=True,player_reference=ref_index)
 assert not rows and report['rejected']==1
explicit=dict(object_summary,side1={'players':[{'id':'pl_a','name':'Explicit Player Name'}]})
row=Y['normalize_with_reference'](explicit,ref_clock,ref_index)
assert row['a']=='Explicit Player Name' and len(row['playerIdentityEvidence'])==1
print('PASS: cache-based ID-only player object recovery before optional detail calls')

# Yesterday results expire at UTC rollover. When a fresh current-season
# observation already exists, give one eligible detail candidate priority
# over due catalogs and next season, then return to normal rotation.
priority_event=dict(ref_event,observedAt=(ref_clock-dt.timedelta(hours=7)).isoformat())
priority_cache={'schema':1,'seasons':{'2026':{'checkedAt':priority_event['observedAt'],'status':'partial','events':[priority_event]}}}
assert Y['prioritize_result_detail'](priority_cache,ref_clock,summary,{})
assert not Y['prioritize_result_detail'](priority_cache,ref_clock,None,{})
assert not Y['prioritize_result_detail'](priority_cache,ref_clock,summary,{'result_detail':(ref_clock-dt.timedelta(hours=3)).isoformat()})
assert Y['prioritize_result_detail'](priority_cache,ref_clock,summary,{'result_detail':(ref_clock-dt.timedelta(hours=4)).isoformat()})
assert not Y['prioritize_result_detail'](priority_cache,ref_clock+dt.timedelta(hours=6),summary,{})
for invalid in (dict(priority_event,retainedPrevious=True),dict(priority_event,source='https://example.invalid')):
 bad_cache={'schema':1,'seasons':{'2026':dict(priority_cache['seasons']['2026'],events=[invalid])}}
 assert not Y['prioritize_result_detail'](bad_cache,ref_clock,summary,{})
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 Y['save_json'](cache,priority_cache)
 def priority_fetch(url):
  calls.append(url)
  if '/events/' in url:return {'data':match,'meta':{'as_of':ref_clock.isoformat()}}
  if '/calendar' in url:return {'data':[],'meta':{'as_of':ref_clock.isoformat()}}
  return {'data':[summary],'meta':{'as_of':ref_clock.isoformat()}}
 rows,reports=Y['collect_free'](ref_clock,ref_day,cache,p/'quota.json',priority_fetch)
 assert len(calls)==2 and '/events/' in calls[-1] and len(rows)==1
 assert reports[0]['boundedDetailPriority'] is True and reports[0]['detailRecoveryStatus']=='recovered'
 rows,reports=Y['collect_free'](ref_clock,ref_day,cache,p/'quota.json',priority_fetch)
 assert len(calls)==4 and '/calendar' in calls[-1] and not rows
 assert reports[0]['boundedDetailPriority'] is False
print('PASS: bounded expiring-result priority, metadata refresh guard and unchanged optional call budget')

# A plain tournament title cannot publish a result or bind a calendar ID.
# It may corroborate the independently fetched exact event detail, where
# both sides, start, category and complete score must still match.
named_summary=dict(summary,tournament='Example International Open',side1={'players':['Player A']},side2={'players':['Player B']})
named_detail=dict(match,tournament={'id':'tr_test','name':'Example International Open'})
named_payload={'data':[named_summary],'meta':{'as_of':ref_clock.isoformat()}}
candidates=[]
rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:named_payload,enabled=True,detail_candidates=candidates,tournament_cache=ref_cache)
assert not rows and candidates==[named_summary]
assert report['tournamentReferenceShapes']=={'detail_title_candidate':1} and report['namedTournamentDetailCandidates']==1
assert report['tournamentReferenceResolvedObservations']==0
assert Y['detail_eligibility'](named_summary,ref_clock,ref_day)=='eligible'
assert Y['detail_eligibility'](dict(named_summary,tournament='example international open'),ref_clock,ref_day)=='eligible'
row=Y['recover_result_detail'](named_summary,{'data':named_detail,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)
assert row['sourceTournamentId']=='tr_test' and row['aId']=='pl_a' and row['bId']=='pl_b'
assert row['tournamentIdentityEvidence']['associationBasis']=='exact_event_detail_id_title_and_result'
assert row['tournamentIdentityEvidence']['sourceTournamentId']=='tr_test'
for title in ('Unknown tournament','not available','not disclosed','Test','tr_bad id','https://example.invalid/Open','2026 1234'):
 assert Y['detail_eligibility'](dict(named_summary,tournament=title),ref_clock,ref_day)=='tournament_identity'
for bad in (dict(named_detail,tournament={'id':'tr_test','name':'Example International Junior Open'}),dict(named_detail,id='ev_other'),dict(named_detail,start='2026-12-01T01:00:01Z'),dict(named_detail,side1={'players':[{'id':'pl_a','name':'Different Player'}]}),dict(named_detail,sets=[2,1],games=[[21,15],[15,21],[21,17]])):
 try:Y['recover_result_detail'](named_summary,{'data':bad,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)
 except ValueError:pass
 else:raise AssertionError('Uncorroborated tournament detail accepted')
dupes=[]
rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:dict(named_payload,data=[named_summary,named_summary]),enabled=True,detail_candidates=dupes)
assert not rows and not dupes and report['detailEligibilityReasons']=={'duplicate_event_observation':2}
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 stamp=ref_clock.isoformat()
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}}})
 def named_fetch(url):
  calls.append(url)
  return {'data':named_detail,'meta':{'as_of':stamp}} if '/events/' in url else named_payload
 rows,reports=Y['collect_free'](ref_clock,ref_day,cache,p/'quota.json',named_fetch)
 assert len(calls)==2 and len(rows)==1 and reports[0]['detailRecoveredMatches']==1
print('PASS: named tournament corroboration through exact event detail, duplicate quarantine and unchanged request limit')

# Equivalent normalized observations with different reconstruction proofs
# are not conflicting results. Direct evidence supersedes reconstruction.
for data in ([match,dict(match,tournament='tr_test')],[dict(match,tournament='tr_test'),match],[match,object_summary],[object_summary,match]):
 rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:{'data':data,'meta':{'as_of':ref_clock.isoformat()}},enabled=True,player_reference=ref_index,tournament_cache=ref_cache)
 assert len(rows)==1 and report['rejected']==0 and report['conflictingIds']==0
 assert not rows[0].get('playerIdentityEvidence') and not rows[0].get('tournamentIdentityEvidence')
for data in ([dict(match,tournament='tr_test'),dict(match,tournament={'id':'tr_test','name':'Different Open'})],[object_summary,dict(match,side1={'players':[{'id':'pl_a','name':'Other Player'}]})]):
 rows,report=Y['collect'](ref_clock,ref_day,fetch=lambda:{'data':data,'meta':{'as_of':ref_clock.isoformat()}},enabled=True,player_reference=ref_index,tournament_cache=ref_cache)
 assert not rows and report['rejected']==2 and report['conflictingIds']==1
for original in (summary,dict(summary,tournament={'id':'tr_test','name':' Test '})):
 assert Y['recover_result_detail'](original,{'data':match,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)['competition']=='Test'
 try:Y['recover_result_detail'](original,{'data':dict(match,tournament={'id':'tr_test','name':'Different Open'}),'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day)
 except ValueError:pass
 else:raise AssertionError('Contradictory title with matching tournament ID accepted')
print('PASS: equivalent reconstructed results deduplicate; conflicting identities and supplied tournament titles remain rejected')

# A detail response may itself use reference IDs rather than full objects.
# Diagnose that shape and recover only with exact known IDs, never names.
id_detail=dict(match,side1={'players':['pl_a']},side2={'players':[{'id':'pl_b'}]})
diagnostics={}
row=Y['recover_result_detail'](summary,{'data':id_detail,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day,ref_index,diagnostics)
assert row['aId']=='pl_a' and row['bId']=='pl_b' and len(row['playerIdentityEvidence'])==2
assert diagnostics=={'participantTypes':{'provider_player_id':1,'object_id_only':1},'tournamentShape':'object_id_and_name','referenceResolvedParticipants':2,'tournamentReferenceResolved':False}
for bad in (dict(match,side1={'players':['Player A']}),dict(match,side1={'players':['pl_missing']}),dict(id_detail,side2={'players':[{'id':'pl_b','name':42}]})):
 diagnostics={}
 try:Y['recover_result_detail'](summary,{'data':bad,'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day,ref_index,diagnostics)
 except (ValueError,KeyError,TypeError,AttributeError):pass
 else:raise AssertionError('Unverified detail participant accepted')
 assert diagnostics.get('participantTypes') and 'Player A' not in str(diagnostics) and 'pl_missing' not in str(diagnostics)
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 stamp=ref_clock.isoformat()
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}},'playerSearch':{'test':ref_entry}})
 def detail_ref_fetch(url):
  calls.append(url)
  return {'data':dict(id_detail,tournament=named_detail['tournament']),'meta':{'as_of':stamp}} if '/events/' in url else named_payload
 rows,reports=Y['collect_free'](ref_clock,ref_day,cache,p/'quota.json',detail_ref_fetch)
 assert len(calls)==2 and len(rows)==1 and reports[0]['detailResponseShape']['referenceResolvedParticipants']==2
print('PASS: exact detail ID reference recovery and bounded shape diagnostics without extra requests or name-only bindings')

# An ID-only tournament in detail may be completed only from a unique,
# fresh independently confirmed edition covering the actual match date.
for tour in ('tr_test',{'id':'tr_test'}):
 diagnostics={}
 row=Y['recover_result_detail'](summary,{'data':dict(id_detail,tournament=tour),'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day,ref_index,diagnostics,ref_cache)
 assert row['sourceTournamentId']=='tr_test' and row['competition']=='Test'
 assert row['tournamentIdentityEvidence']['associationBasis']=='exact_provider_tournament_id_and_confirmed_date_range'
 assert diagnostics['tournamentReferenceResolved'] is True and diagnostics['referenceResolvedParticipants']==2
named_event=dict(ref_event,name='Example International Open')
named_cache={'schema':1,'seasons':{'2026':{'events':[named_event]}}}
row=Y['recover_result_detail'](named_summary,{'data':dict(id_detail,tournament='tr_test'),'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day,ref_index,{},named_cache)
assert row['tournamentIdentityEvidence']['associationBasis']=='exact_event_detail_id_calendar_title_and_result'
assert row['tournamentIdentityEvidence']['source']=='https://badmintonapi.com/documentation/calendar'
for cache in ({},ref_cache,{'schema':1,'seasons':{'2026':{'events':[dict(named_event,retainedPrevious=True)]}}},{'schema':1,'seasons':{'2026':{'events':[named_event,named_event]}}}):
 try:Y['recover_result_detail'](named_summary,{'data':dict(id_detail,tournament='tr_test'),'meta':{'as_of':ref_clock.isoformat()}},ref_clock,ref_day,ref_index,{},cache)
 except (ValueError,KeyError,TypeError,AttributeError):pass
 else:raise AssertionError('Unverified or conflicting detail tournament accepted')
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);cache=p/'calendar.json';calls=[]
 stamp=ref_clock.isoformat()
 Y['save_json'](cache,{'schema':1,'seasons':{'2026':{'checkedAt':stamp,'events':[named_event]},'2027':{'checkedAt':stamp}},'catalogs':{'countries':{'checkedAt':stamp},'series':{'checkedAt':stamp}},'playerSearch':{'test':ref_entry}})
 def detail_cal_fetch(url):
  calls.append(url)
  return {'data':dict(id_detail,tournament='tr_test'),'meta':{'as_of':stamp}} if '/events/' in url else named_payload
 rows,reports=Y['collect_free'](ref_clock,ref_day,cache,p/'quota.json',detail_cal_fetch)
 assert len(calls)==2 and len(rows)==1 and reports[0]['detailResponseShape']['tournamentReferenceResolved'] is True
print('PASS: independently corroborated ID-only detail tournament recovery without extra quota')

# Edition review preserves raw labels, candidate identity and example IDs.
review_rows=[dict(fixtures[0],id='review-'+str(i),date='2026-12-08',competition='Odisha Masters 2024, MD') for i in range(8)]
review=Y['enrich_fixture_calendar'](review_rows,odisha_cache,calendar_now)
assert review['editionYearConflict']==8 and review['editionReviewGroupCount']==1
group=review['editionReview'][0]
assert group['matches']==8 and group['fixtureYear']==2024 and len(group['sampleMatchIds'])==5
assert group['candidates'][0]['season']==2026 and group['candidates'][0]['id']==odisha['id']
assert all('tournamentCalendar' not in r for r in review_rows)
native=dict(fixtures[0],provider='Badminton API',sourceTournamentId='tr_test')
a=Y['enrich_fixture_calendar']([native],ambiguous,calendar_now)
assert a['matched']==1 and a['nativeIdDisambiguated']==1 and native['tournamentCalendar']['id']==event['id']
wrong=dict(native,date='2026-12-08',competition='Odisha Masters 2024, MD')
a=Y['enrich_fixture_calendar']([wrong],odisha_cache,calendar_now)
assert a['matched']==0 and a['editionYearConflict']==1 and 'tournamentCalendar' not in wrong
print('PASS: grouped edition review and strict native tournament-ID disambiguation')

# Fill only a genuine country gap using fresh, uniquely associated host
# metadata. Preserve explicit/generic source countries and original clocks.
for missing in ('','unknown','N/A',None,'ไม่ระบุ'):
 row=dict(fixtures[0],country=missing,checkedAt='2026-12-03T01:00:00+00:00')
 audit=Y['enrich_fixture_calendar']([row],calendar_cache,calendar_now)
 assert audit['countryFilled']==1 and row['country']=='IND'
 assert row['countryBasis']=='verified_tournament_host'
 assert row['fieldEvidence']['country']['checkedAt']==calendar_stamp
 assert row['checkedAt']=='2026-12-03T01:00:00+00:00'
 assert 'sourceTournamentId' not in row
 assert Y['enrich_fixture_calendar']([row],calendar_cache,calendar_now)['countryFilled']==0
for patch in ({'country':'World'},{'country':'Malaysia'},{'sourceConflicts':[{}]},
              {'fieldEvidence':{'country':{'checkedAt':calendar_stamp}}},{'fieldEvidence':False},
              {'competition':'2025 Guwahati Masters'}):
 row=dict(fixtures[0],country='',**{k:v for k,v in patch.items() if k!='country'});row.update(patch)
 before=row['country']
 assert Y['enrich_fixture_calendar']([row],calendar_cache,calendar_now)['countryFilled']==0 and row['country']==before
for cache,clock in ((ambiguous,calendar_now),(calendar_cache,calendar_now+dt.timedelta(days=2))):
 row=dict(fixtures[0],country='')
 assert Y['enrich_fixture_calendar']([row],cache,clock)['countryFilled']==0 and row['country']==''
print('PASS: verified tournament host fills missing country without overriding source evidence or consuming requests')

# Disputed edition rows get a review candidate from independently
# imported official fixtures, never an automatic edition correction.
review_clock=dt.datetime.fromisoformat('2026-12-08T13:00:00+00:00')
review_cache={'schema':1,'seasons':{'2026':{'events':[dict(odisha,observedAt=review_clock.isoformat())]}}}
bad_edition=dict(fixtures[0],id='scores24-badminton-123',date='2026-12-08',start='2026-12-08T10:00:00+07:00',competition='Odisha Masters 2024, MD',gender='men',discipline='doubles',status='scheduled',a='Alpha One / Bravo Two',b='Charlie Three / Delta Four')
official=dict(bad_edition,id='bwf-badminton-event-match',provider='BWF import',source='https://bwf.tournamentsoftware.com/tournament/event',sourceEventId='event',sourceMatchId='match',category='MD',checkedAt=review_clock.isoformat(),competition='2026 Odisha Masters, MD',a='Bravo Two / Alpha One')
rows=[dict(bad_edition),dict(official)]
audit=Y['enrich_fixture_calendar'](rows,review_cache,review_clock)
e=audit['editionEvidenceReview']
assert audit['editionYearConflict']==1 and audit['matched']==1
assert e['uniqueOfficialCandidates']==1 and e['automaticCorrections']==0
assert e['examples'][0]['officialFixtureId']==official['id']
assert rows[0]['competition']==bad_edition['competition'] and 'tournamentCalendar' not in rows[0]
for patch in ({'checkedAt':'2026-12-06T10:00:00+00:00'},{'source':'https://bwf.tournamentsoftware.com.example/tournament/event'},{'a':'Other Player / Bravo Two'},{'status':'cancelled'},{'start':'2026-12-08T10:01:00+07:00'},{'category':'WD'}):
 audit=Y['enrich_fixture_calendar']([dict(bad_edition),dict(official,**patch)],review_cache,review_clock)
 assert audit['editionEvidenceReview']['uniqueOfficialCandidates']==0
duplicate=dict(official,id='bwf-badminton-event-other',sourceMatchId='other')
audit=Y['enrich_fixture_calendar']([dict(bad_edition),dict(official),duplicate],review_cache,review_clock)
assert audit['editionEvidenceReview']['ambiguousOfficialCandidates']==1
audit=Y['enrich_fixture_calendar']([dict(bad_edition,a='A. One / B. Two'),dict(official)],review_cache,review_clock)
assert audit['editionEvidenceReview']['insufficientFixtureEvidence']==1
print('PASS: official edition review triage, strict source and fixture evidence, no automatic correction')

# A category before a trailing edition year must not hide the edition.
Q14=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-data-quality.py')))
for title in ('2026 Guwahati Masters, MS','Guwahati Masters 2026, WS','Guwahati Masters, MD 2026','Guwahati Masters, women doubles 2026'):
 assert Y['calendar_title'](title,2026)=='guwahati masters'
 assert Y['calendar_edition_parts'](title)==('guwahati masters',2026)
 assert Q14['calendar_label'](title)==('guwahati masters',2026)
assert Y['calendar_edition_parts']('Guwahati Masters, MD 2025')==('guwahati masters',2025)
assert Q14['calendar_label']('Guwahati Masters, MD 2025')==('guwahati masters',2025)
print('PASS: preserve explicit edition year after terminal category and align calendar proof normalization')


# A refreshed native row may carry its exact prior calendar proof into
# the existing enrichment validator; absence is not negative evidence.
import ast,copy
source=pathlib.Path(__file__).with_name('refresh-sports-daily.py')
node=next(n for n in ast.parse(source.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='badminton_carry_calendar_proof')
scope={'copy':copy}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),scope)
carry=scope[node.name]
prior=dict(retained,start='2026-12-03T15:00:00+07:00',tournamentCalendar=prior_proof)
fresh={k:v for k,v in prior.items() if k!='tournamentCalendar'}
fresh['checkedAt']=calendar_now.isoformat()
assert carry(fresh,prior)
assert fresh['tournamentCalendar']==prior_proof and fresh['tournamentCalendar'] is not prior_proof
assert Y['enrich_fixture_calendar']([fresh],empty_cache,calendar_now)['retainedFreshProof']==1
assert fresh['tournamentCalendar']['checkedAt']==prior_proof['checkedAt']
assert Y['enrich_fixture_calendar']([fresh],empty_cache,calendar_now+dt.timedelta(days=2))['matched']==0
for patch in ({'aId':'different'},{'country':'Malaysia'},{'competition':'2025 Guwahati Masters'},{'sourceTournamentId':'tr_other'},{'sourceConflicts':[{}]},{'alsoReportedBy':[{'mappingConflict':True}]}):
 row=dict({k:v for k,v in prior.items() if k!='tournamentCalendar'},**patch)
 assert not carry(row,prior) and 'tournamentCalendar' not in row
fresh={k:v for k,v in prior.items() if k!='tournamentCalendar'}
assert carry(fresh,prior)
assert Y['enrich_fixture_calendar']([fresh],ambiguous,calendar_now)['matched']==0
assert 'tournamentCalendar' not in fresh
print('PASS: native refresh carries exact calendar evidence without restamping; stale and contradictory evidence rejected')

def check_season_receipt():
 now=dt.datetime.fromisoformat('2026-12-01T06:00:00+00:00')
 raw=dict(id='tr_receipt',name='Test Open',start='2026-12-02',end='2026-12-06',status='upcoming')
 payload=dict(data=[raw],meta={'as_of':now.isoformat()})
 season=Y['calendar_events'](payload,2026,now)
 receipt=dict(provider=Y['PROVIDER'],source=Y['CALENDAR_URL'],scope='season_calendar',publicationApproved=True,
              year=2026,status='partial',events=1,seasonProof=Y['calendar_proof'](season))
 old={'seasons':{},'catalogs':{'old':True}}
 candidate={'seasons':{'2026':season},'catalogs':{'new':True}}
 merge=Y['retain_calendar']
 updated=merge(old,candidate,[receipt],now)
 assert updated==dict(old,seasons=candidate['seasons'])
 for patch in [dict(publicationApproved=False),dict(seasonProof='invalid'),dict(scope='board')]:
  assert merge(old,candidate,[dict(receipt,**patch)],now)==old
 assert merge(old,candidate,[receipt],now+dt.timedelta(hours=3))==old
 for patch in [dict(name='Another tournament'),dict(id='badmintonapi-tr_different'),dict(start='2026-12-03')]:
  later=now+dt.timedelta(minutes=10)
  changed=Y['calendar_events'](dict(data=[dict(raw,**patch)],meta={'as_of':later.isoformat()}),2026,later)
  proof=dict(receipt,seasonProof=Y['calendar_proof'](changed))
  assert merge(updated,dict(seasons={'2026':changed}),[proof],later)==updated
 print('PASS free calendar independent publication without losing stored events or publishing unrelated caches')
check_season_receipt()
