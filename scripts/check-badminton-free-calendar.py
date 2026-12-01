"""Offline free calendar and quota checks."""
import datetime as dt,pathlib,runpy,tempfile
Y=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-yesterday-results.py')))
now=dt.datetime.fromisoformat('2026-12-01T06:00:00+00:00')
raw={'id':'tr_test','name':'Synthetic Open','start':'2026-12-02','end':'2026-12-06','level':'senior','status':'upcoming','country':'THA','prize_money':25000,'venue':{'name':'Synthetic arena'}}
payload={'data':[raw],'meta':{'as_of':now.isoformat()}}
assert Y['calendar_events'](payload,2026,now)['events'][0]['from']=='2026-12-02'
assert Y['calendar_events'](dict(payload,data=[dict(raw,start='2026-12-02T00:00:00Z')]),2026,now)['rejected']==1
try:Y['calendar_events'](dict(payload,meta=dict(payload['meta'],next_cursor='more')),2026,now)
except ValueError:pass
else:raise AssertionError('Partial calendar accepted')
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

# Search returns discovery candidates, not a verified player association.
rawSearch={'data':[{'kind':'player','id':'pl_a','name':'Test Álpha','country':'THA','score':100},{'kind':'player','id':'pl_b','name':'Test Alpha','country':'DEN','score':95},{'kind':'tournament','id':'tr_test','name':'Test Alpha','score':100}],'meta':{'as_of':now.isoformat()}}
q=Y['player_search_result'](rawSearch,'Test Alpha',now)
assert len(q['candidates'])==2 and all(x['exactName'] for x in q['candidates'])
assert q['policy']=='unbound_discovery_only'
assert Y['next_player_query'](['Test Alpha','Test Beta'],{'test alpha':q},now)=='Test Beta'
assert Y['next_player_query'](['A / B','Unknown Player'],{},now) is None
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td);c=p/'calendar.json'
 Y['save_json'](c,{'schema':1,'seasons':{str(y):{'checkedAt':now.isoformat(),'events':[]} for y in (2026,2027)},'catalogs':{k:{'checkedAt':now.isoformat(),'entries':[]} for k in ('countries','series')}})
 calls=[]
 def fetch_search(url):
  calls.append(url)
  return rawSearch if '/search?' in url else {'data':[],'meta':{'as_of':now.isoformat()}}
 for _ in range(2):
  rows,reports=Y['collect_free'](now,{'2026-12-01'},c,p/'q.json',fetch_search,search_names=['Test Alpha'])
  assert rows==[]
 assert len(calls)==3 and sum('/search?' in u for u in calls)==1
 assert Y['read_json'](c,{})['playerSearch']['test alpha']['policy']=='unbound_discovery_only'
print('PASS: documented player search, ambiguity preserved, cached optional-slot requests')
