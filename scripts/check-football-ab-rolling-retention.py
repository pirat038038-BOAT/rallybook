import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
P=runpy.run_path(str(ROOT/'scripts/scores24-markets.py'))
class Retention(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-14'
        self.now=dt.datetime.fromisoformat(self.day+'T10:00:00+07:00')
        self.row=dict(id='espn-football-101',provider='ESPN',date=self.day,status='scheduled',start=self.day+'T20:00:00+07:00',a='Alpha',b='Beta',aId='11',bId='22',source='https://www.espn.com/soccer/match/_/gameId/101')
        self.q=dict(provider='ESPN',source=self.row['source'],sourceMatchId='101',identityVerified=True,sameBookmaker=True,market='match_winner',phase='current',stage='prematch',period='match',observationBasis='market_polled_at',checkedAt=self.day+'T08:00:00+07:00',sides=[dict(price=2.1,bookmaker='Book'),dict(price=3.0,bookmaker='Book')],draw=3.2,drawBookmaker='Book',rowBinding={k:self.row[k] for k in ('id','provider','aId','bId','start')})
    def test_retained_over_partial(self):
        partial={**self.q,'checkedAt':self.day+'T09:45:00+07:00','draw':None,'identityVerified':False}
        row={**self.row,'priceQuotes':[self.q,partial]}
        C['select_price'](row,self.now)
        self.assertEqual(row['prices'],[2.1,3.0])
        self.assertEqual(row['priceInfo']['draw'],3.2)
        self.assertTrue(row['priceInfo']['retainedPrematch'])
        self.assertEqual(row['priceInfo']['checkedAt'],self.q['checkedAt'])
        self.assertNotIn('retainedPrematch',self.q)
        self.assertEqual(len(row['priceQuotes']),2)
    def test_newer_complete(self):
        new={**self.q,'checkedAt':self.day+'T09:45:00+07:00','draw':3.4}
        row={**self.row,'priceQuotes':[self.q,new]}
        C['select_price'](row,self.now)
        self.assertEqual(row['priceInfo'],new)
    def test_invalid_proof(self):
        for patch in ({'rowBinding':None},{'drawBookmaker':'Different'},{'stage':'inplay'},{'checkedAt':'2026-12-13T09:59:59+07:00'},{'checkedAt':self.day+'T10:01:00+07:00'}):
            self.assertFalse(C['football_bound_prematch_triplet'](self.row,{**self.q,**patch},self.now),patch)
        self.assertFalse(C['football_bound_prematch_triplet']({**self.row,'start':self.day+'T21:00:00+07:00'},self.q,self.now))
    def test_rolling_collection_priority(self):
        today=self.now.date()
        targets={}
        for i in range(12):
            r={**self.row,'id':'today-'+str(i),'priceQuotes':[]}
            targets[r['id']]=[(r,{})]
        for offset in (1,2):
            day=(today+dt.timedelta(days=offset)).isoformat()
            r={**self.row,'id':'future-'+str(offset),'date':day,'start':day+'T20:00:00+07:00','priceQuotes':[]}
            targets[r['id']]=[(r,{})]
        terminal={**self.row,'id':'terminal','status':'completed','priceQuotes':[]}
        targets['terminal']=[(terminal,{})]
        order=P['ordered_recovery_slugs'](targets,today,{},'football',self.now)
        self.assertEqual(len(order),len(targets))
        self.assertEqual(set(order),set(targets))
        self.assertTrue(order[8].startswith('future-'))
        self.assertLess(order.index('future-2'),order.index('terminal'))
        partial={**self.q,'checkedAt':self.day+'T09:45:00+07:00','draw':None}
        self.assertEqual(P['winner_coverage_gap']({**self.row,'priceQuotes':[partial]},'football',self.now),2)
        fresh={**self.q,'checkedAt':self.day+'T09:45:00+07:00'}
        self.assertEqual(P['winner_coverage_gap']({**self.row,'priceQuotes':[fresh]},'football',self.now),0)
    def test_rolling_target(self):
        row={**self.row,'prices':[2.1,3.0],'priceInfo':self.q}
        missing={**self.row,'id':'espn-football-102'}
        board=dict(sport='football',date=self.day,matches=[row,missing],connectionStatus='partial')
        old=copy.deepcopy(board)
        r=B['football_ab_target'](board,self.day,self.now)
        self.assertEqual((r['eligible'],r['stored'],r['fresh'],r['targetCount'],r['storedShortfall'],r['freshShortfall']),(2,1,0,2,1,2))
        self.assertEqual(board,old)
        self.assertEqual(B['football_ab_target'](dict(board,matches=[]),self.day,self.now)['status'],'no_eligible_scheduled_fixtures')
if __name__=='__main__':unittest.main()
