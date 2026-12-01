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
  return {'data':[],'meta':{'as_of':now.isoformat()}}
 for _ in range(3):
  rows,reports=Y['collect_free'](now,{'2026-12-01'},p/'calendar.json',q,fetch)
  assert rows==[]
 assert len([u for u in calls if '/calendar' in u])==2
 assert len(calls)==5
 assert len(Y['read_json'](p/'calendar.json',{})['seasons'])==2
print('PASS: authorized free calendar, 45-attempt ledger, cache, no fabricated fixtures')
