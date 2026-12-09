"""Focused approved-provider bridge regression, no HTTP, no writes to dist."""
import datetime as dt
import pathlib
import runpy
import unittest
import tempfile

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

class BasketballHistory(unittest.TestCase):
 def test_missing_only_verified_prematch(self):
  now=NOW+dt.timedelta(hours=4)
  row={'id':'test','date':DAY,'status':'completed','start':'2026-12-01T04:00:00Z','a':'Alpha','b':'Beta','prices':[None,None],'score':[80,60]}
  def apply(records,**fields):
   r={**row,**fields};board={'sport':'basketball','date':DAY,'matches':[r]}
   stats=B['basketball_historical_winners'](board,{'sport':'basketball','date':DAY,'records':records},DAY,now)
   return stats,r
  q=pair('basketball');stats,r=apply(q)
  self.assertEqual(stats['updated'],1)
  self.assertEqual(r['prices'],[1.8,2.1]);self.assertEqual(r['score'],[80,60])
  self.assertEqual(r['priceInfo']['phase'],'previous')
  self.assertEqual(r['priceInfo']['checkedAt'],'2026-12-01T01:45:00+00:00')
  self.assertEqual(apply(q,**r)[0]['updated'],0)
  for field,value in [('status','live'),('sourceConflicts',True),('prices',[1.7,None]),('priceInfo',{'retained':True})]:
   self.assertEqual(apply(q,**{field:value})[0]['updated'],0)
  for k,v in [('checkedAt','2026-12-01T04:00:00Z'),('stage','live'),('source','https://example.com/'),('period','quarter-1'),('identityVerified',False)]:
   self.assertEqual(apply([dict(x,**{k:v}) for x in q])[0]['updated'],0)
  self.assertEqual(apply(q[:1])[0]['updated'],0)
  self.assertEqual(apply(q+[dict(x,sourceMatchId='11') for x in q])[0]['updated'],0)
  self.assertEqual(apply(q+[dict(q[0],price=2.2)])[0]['updated'],0)

class FootballDoubleChance(unittest.TestCase):
 def test_triplets_require_one_snapshot(self):
  now=dt.datetime(2026,12,3,10,tzinfo=dt.timezone.utc)
  base={'id':'id','a':'Alpha','b':'Beta'}
  common=dict(matchId='id',a='Alpha',b='Beta',sourceMatchId='11',provider='MoviOdds',source='https://moviodds.com/odds?sport=soccer',period='match',phase='source_display',market='doubleChance',unit='winner',bookmaker='Book',observationBasis='market_polled_at',checkedAt=now.isoformat())
  qs=[dict(common,selection=k,price=1.3+i/10) for i,k in enumerate(('1X','12','X2'))]
  row=dict(base)
  def project(rows,records,now):return B['football_market_quotes'](rows,records,now).get('doubleChance',0)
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
 def test_line_markets(self):
  now=dt.datetime(2026,12,5,12,tzinfo=dt.timezone.utc)
  common=dict(matchId='fixture',a='Alpha',b='Beta',sourceMatchId='12',provider='MoviOdds',source='https://moviodds.com/odds?sport=soccer',period='match',phase='source_display',market='totals',unit='goals',bookmaker='Book',observationBasis='market_polled_at',checkedAt=now.isoformat(),stage='prematch')
  pair=[dict(common,selection=s,price=p,line=2.5) for s,p in [('Over',1.8),('Under',1.9)]]
  def project(records):
   row=dict(id='fixture',a='Alpha',b='Beta')
   B['football_market_quotes']([row],records,now)
   self.assertEqual(B['football_market_quotes']([row],records,now),{})
   return row
  self.assertEqual(project(pair)['goalsTotalQuote']['line'],2.5)
  self.assertEqual(project(pair+[dict(q,line=3.5,price=p) for q,p in zip(pair,[1.12,2.9])])['goalsTotalQuote']['line'],2.5)
  for key,value in [('line',3),('line',True),('unit','corners'),('stage','live'),('period','half-1'),('a','Beta'),('checkedAt','2027-01-01T00:00:00Z'),('observationBasis','last_price_change')]:
   self.assertNotIn('goalsTotalQuote',project([pair[0],dict(pair[1],**{key:value})]))
  ah=[dict(q,market='handicap',selection=s,line=-0.75) for q,s in zip(pair,('A','B'))]
  self.assertNotIn('asianHandicapQuote',project(ah))
  self.assertEqual(project([dict(q,sourceMarketName='asian handicap') for q in ah])['asianHandicapQuote']['prices'],{'A':1.8,'B':1.9})
class FootballHistory(unittest.TestCase):
 def test_replay_only_fills_past_missing_fields(self):
  with tempfile.TemporaryDirectory() as work:
   root=pathlib.Path(work)
   boards=root/'sports-daily'/'football'; boards.mkdir(parents=True)
   archives=root/'odds-history'/'football'; archives.mkdir(parents=True)
   base=dict(id='fixture',a='Alpha',b='Beta',date=DAY,score=[2,1],doubleChanceQuote={'retained':True})
   quote=dict(matchId='fixture',a='Alpha',b='Beta',market='totals',line=2.5,unit='goals',phase='source_display',period='match',bookmaker='Book',provider='MoviOdds',sourceMatchId='44',source='https://moviodds.com/odds?sport=soccer',observationBasis='market_polled_at',checkedAt=NOW.isoformat())
   records=[dict(quote,selection=k,price=v) for k,v in [('Over',2.1),('Under',1.9)]]
   path=boards/(DAY+'.json.gz'); archive=archives/path.name
   B['save'](path,dict(sport='football',date=DAY,matches=[base]))
   B['save'](archive,dict(sport='football',date=DAY,records=records))
   raw=archive.read_bytes()
   self.assertEqual(B['recover_football_history'](root,DAY,NOW),{})
   self.assertEqual(B['recover_football_history'](root,'2026-12-02',NOW)[DAY],{'totals':1})
   filled=B['read'](path)['matches'][0]
   self.assertEqual(filled.pop('goalsTotalQuote')['prices'],{'Over':2.1,'Under':1.9})
   self.assertEqual(filled,base)
   board_bytes=path.read_bytes()
   cache={}
   self.assertEqual(B['recover_football_history'](root,'2026-12-02',NOW,cache)[DAY],{})
   self.assertEqual(B['recover_football_history'](root,'2026-12-02',NOW,cache),{})
   B['save'](path,dict(sport='football',date=DAY,matches=[base]))
   self.assertEqual(B['recover_football_history'](root,'2026-12-02',NOW,cache)[DAY],{'totals':1})
   self.assertEqual((path.read_bytes(),archive.read_bytes()),(board_bytes,raw))

if __name__=='__main__':unittest.main(verbosity=2)
