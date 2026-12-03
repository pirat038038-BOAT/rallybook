"""Focused approved-provider bridge regression, no HTTP, no writes to dist."""
import datetime as dt
import pathlib
import runpy
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
NOW=dt.datetime(2026,12,1,2,tzinfo=dt.timezone.utc)
DAY='2026-12-01'
def run(sport,quotes,**row_fields):
 row={'id':'test','date':DAY,'status':'scheduled','start':'2026-12-01T04:00:00Z','a':'Alpha','b':'Beta','prices':[None,None],**row_fields}
 board={'sport':sport,'date':DAY,'matches':[row]}
 archive={'sport':sport,'date':DAY,'records':quotes}
 return B['bridge'](board,archive,sport,DAY,NOW),row
def pair(sport):
 provider={'basketball':'API-Basketball','volleyball':'API-Volleyball'}[sport]
 return [dict(matchId='test',a='Alpha',b='Beta',market='moneyline',period='match',unit='winner',line='',selection=k,price=p,provider=provider,source='https://api-sports.io/sports/'+sport,bookmaker='Book',phase='source_display',checkedAt='2026-12-01T01:45:00Z',observationBasis='provider_snapshot_update',sourceMatchId='10') for k,p in [('A',1.8),('B',2.1)]]

class BridgeTest(unittest.TestCase):
 def test_valid(self):
  for sport in ('basketball','volleyball'):
   q=pair(sport)
   stats,row=run(sport,q)
   self.assertEqual(stats['updated'],1)
   self.assertEqual(stats['completeRecentAfter'],1)
   self.assertEqual(row['prices'],[1.8,2.1])
   self.assertEqual(row['priceInfo']['sourceMatchId'],'10')
   self.assertEqual(row['priceInfo']['checkedAt'],'2026-12-01T01:45:00+00:00')
   self.assertEqual(run(sport,q,**row)[0]['updated'],0)
 def test_reject(self):
  for sport in ('basketball','volleyball'):
   q=pair(sport)
   for k,v in [('source','https://example.com/'),('sourceMatchId',True),('sourceMatchId',None),('observationBasis','market_polled_at'),('checkedAt','2026-12-01T00:45:00Z'),('stage','live'),('inPlay',True),('period','quarter-1'),('identityVerified',False)]:
    with self.subTest(sport=sport,field=k):
     self.assertEqual(run(sport,[dict(x,**{k:v}) for x in q])[0]['updated'],0)
   for invalid in [q[:1],q+[dict(q[0],price=3.1)],[q[0],dict(q[1],bookmaker='Other')],[q[0],dict(q[1],sourceMatchId='11')],[dict(x,a='Beta',b='Alpha') for x in q]]:
    self.assertEqual(run(sport,invalid)[0]['updated'],0)
   for other in ('football','basketball','volleyball','badminton'):
    if other!=sport:self.assertEqual(run(other,q)[0]['updated'],0)
   for status in ('live','completed','cancelled'):
    self.assertEqual(run(sport,q,status=status)[0]['updated'],0)

class FootballDoubleChance(unittest.TestCase):
 def test_triplets_require_one_snapshot(self):
  now=dt.datetime(2026,12,3,10,tzinfo=dt.timezone.utc)
  base={'id':'id','a':'Alpha','b':'Beta'}
  common=dict(matchId='id',a='Alpha',b='Beta',sourceMatchId='11',provider='MoviOdds',source='https://moviodds.com/odds?sport=soccer',period='match',phase='source_display',market='doubleChance',unit='winner',bookmaker='Book',observationBasis='market_polled_at',checkedAt=now.isoformat())
  qs=[dict(common,selection=k,price=1.3+i/10) for i,k in enumerate(('1X','12','X2'))]
  row=dict(base);project=B['football_double_chance']
  self.assertEqual(project([row],qs,now),1)
  self.assertEqual(project([row],qs,now),0)
  self.assertEqual(set(row['doubleChanceQuote']['prices']),{'1X','12','X2'})
  for field,value in [('checkedAt','2026-12-02T10:00:00Z'),('bookmaker','Other'),('period','match-inplay'),('phase','opening'),('a','other'),('sourceMatchId','12'),('market','totals'),('price',1)]:
   self.assertEqual(project([dict(base)],[*qs[:2],dict(qs[2],**{field:value})],now),0)
  self.assertEqual(project([dict(base)],qs+[dict(qs[0],price=3.2)],now),0)
  self.assertEqual(project([dict(base),dict(base)],qs,now),0)
  self.assertEqual(project([dict(base)],qs+[dict(q,sourceMatchId='12') for q in qs],now),0)
  live=dict(base);self.assertEqual(project([live],[dict(q,phase='live',period='match-inplay') for q in qs],now),1)
  self.assertEqual(live['doubleChanceQuote']['stage'],'inplay')
if __name__=='__main__':unittest.main(verbosity=2)
