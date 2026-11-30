"""Standalone offline regression; does not contact providers or publish data."""
import datetime as dt
import gzip
import json
import pathlib
import runpy
import unittest
import copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
DAY='2026-11-30'
NOW=dt.datetime(2026,11,30,12,tzinfo=dt.timezone.utc)
def fixture():
 return {'id':'m','a':'Alpha','b':'Beta','date':DAY,'start':'2026-11-30T14:00:00Z','status':'scheduled','prices':[None,None]}
def doc(row=None):
 return {'sport':'basketball','date':DAY,'matches':[row if row is not None else fixture()]}
def archive(rows):
 return {'sport':'basketball','date':DAY,'records':rows}
def quotes(**extra):
 return [dict(matchId='m',a='Alpha',b='Beta',market='moneyline',period='match',unit='winner',line='',selection=k,price=p,provider='API-Basketball',bookmaker='Book',source='https://api-sports.io/sports/basketball',checkedAt='2026-11-30T11:45:00Z',phase='source_display',observationBasis='provider_snapshot_update',sourceMatchId='101',**extra) for k,p in [('A',1.8),('B',2.1)]]
class BridgeTests(unittest.TestCase):
 def test_api(self):
  d=doc();q=quotes()
  r=B['bridge'](d,archive(q),'basketball',DAY,NOW)
  self.assertEqual(r['updated'],1)
  self.assertEqual(d['matches'][0]['prices'],[1.8,2.1])
  self.assertEqual(r['updatedByProvider'],{'API-Basketball':1})
  for key,v in [('provider','API-Volleyball'),('source','https://example.com/'),('observationBasis','market_polled_at'),('sourceMatchId',None),('checkedAt','2026-11-30T09:00:00Z')]:
   self.assertEqual(B['bridge'](doc(),archive([dict(x,**{key:v}) for x in q]),'basketball',DAY,NOW)['updated'],0,key)
 def test_recorded(self):
  q=[dict(x,checkedAt='2026-11-30T09:00:00Z') for x in quotes()]
  d=doc()
  self.assertEqual(B['basketball_recorded_winners'](d,archive(q),DAY,NOW),1)
  self.assertEqual(d['matches'][0]['prices'],[None,None])
  self.assertNotIn('priceInfo',d['matches'][0])
  self.assertNotIn('priceCheck',d['matches'][0])
  self.assertEqual(B['basketball_recorded_winners'](d,archive(q),DAY,NOW),0)
  for bad in [q[:1],q+[dict(q[0],price=3)], [q[0],dict(q[1],stage='prematch')],[dict(x,stage='live',phase='prematch') for x in q],[dict(x,inPlay=True) for x in q],[dict(x,a='Beta',b='Alpha') for x in q]]:
   self.assertEqual(B['basketball_recorded_winners'](doc(),archive(bad),DAY,NOW),0)
 def test_recorded_markets(self):
  q=[dict(quotes()[0],market='handicap',unit='points',line=-3.5,selection=k,price=p) for k,p in [('A',1.9),('B',1.95)]]
  q+=[dict(quotes()[0],market='totals',unit='points',line=180.5,selection=k,price=p) for k,p in [('Over',1.85),('Under',2.0)]]
  d=doc()
  self.assertEqual(B['basketball_recorded_markets'](d,archive(q),DAY,NOW),1)
  self.assertEqual(len(d['matches'][0]['archivedMarketInfo']),2)
  self.assertEqual(d['matches'][0]['prices'],[None,None])
  self.assertEqual(B['basketball_recorded_markets'](d,archive(q),DAY,NOW),0)
  for bad in [q[:1],[dict(x,period='quarter-1') for x in q],[dict(x,phase='live') for x in q],[dict(x,unit='sets') for x in q],q[:2]+[dict(q[0],price=3)]]:
   self.assertEqual(B['basketball_recorded_markets'](doc(),archive(bad),DAY,NOW),0)
  close=[dict(x,phase='close') for x in q]
  self.assertEqual(B['basketball_recorded_markets'](doc(),archive(close),DAY,NOW),0)
  self.assertEqual(B['basketball_recorded_markets'](doc(dict(fixture(),status='completed')),archive(close),DAY,NOW),1)
 def test_actual_archive(self):
  p=ROOT/'dist/sports-daily/basketball'/(DAY+'.json.gz')
  a=ROOT/'dist/odds-history/basketball'/(DAY+'.json.gz')
  if not p.exists() or not a.exists():self.skipTest('archived input missing')
  d=json.loads(gzip.decompress(p.read_bytes()));q=json.loads(gzip.decompress(a.read_bytes()))
  now=dt.datetime(2026,12,1,0,tzinfo=dt.timezone.utc)
  before=copy.deepcopy(d)
  B['basketball_recorded_winners'](d,q,DAY,now)
  n=sum(bool(r.get('archivedWinnerInfo')) for r in d['matches'])
  B['basketball_recorded_markets'](d,q,DAY,now)
  print('Actual recorded market matches:',{m:sum(any(q['market']==m for q in r.get('archivedMarketInfo',[])) for r in d['matches']) for m in ('handicap','totals')},flush=True)
  for r,old in zip(d['matches'],before['matches']):
   for k in ('id','prices','priceInfo','priceCheck','score','status'):
    self.assertEqual(r.get(k),old.get(k))
  print('Actual archived basketball fixtures:',len(d['matches']),'recorded-only display pairs:',n,flush=True)
if __name__=='__main__':unittest.main(verbosity=2)
