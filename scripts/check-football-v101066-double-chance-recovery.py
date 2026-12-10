import copy
import datetime as dt
import pathlib
import runpy
import unittest
B=runpy.run_path(str(pathlib.Path(__file__).with_name('bridge-daily-odds.py')))
class DoubleChance(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10'
        self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
        self.row=dict(id='fixture',provider='Betapilive',date=self.day,status='scheduled',
            start=self.day+'T20:00:00+07:00',a='Alpha',b='Beta')
    def quotes(self,**patch):
        return [dict(matchId='fixture',a='Alpha',b='Beta',market='doubleChance',period='match',unit='winner',
            line='',selection=k,price=v,provider='MoviOdds',bookmaker='Book',source='https://moviodds.com/odds?sport=soccer',
            observationBasis='market_polled_at',sourceMatchId='101',checkedAt=self.day+'T11:30:00+07:00',
            phase='source_display',stage='prematch',identityVerified=True)|patch for k,v in zip(('1X','12','X2'),(1.4,1.5,1.6))]
    def project(self,quotes,strict=True):
        return B['football_market_quotes']([self.row],quotes,self.now,strict_active_double_chance=strict)
    def test_complete_and_stale(self):
        qs=self.quotes()
        self.assertEqual(self.project(qs),{'doubleChance':1})
        self.assertEqual(self.row['doubleChanceQuote']['prices'],{'1X':1.4,'12':1.5,'X2':1.6})
        self.assertEqual(self.project(qs),{})
        old=self.quotes(checkedAt=self.day+'T08:00:00+07:00')
        self.project(old+qs)
        self.assertEqual(B['R']['instant'](self.row['doubleChanceQuote']['checkedAt']),B['R']['instant'](qs[0]['checkedAt']))
        self.row.pop('doubleChanceQuote')
        self.project(old)
        self.assertEqual(B['R']['instant'](self.row['doubleChanceQuote']['checkedAt']),B['R']['instant'](old[0]['checkedAt']))
    def test_bad(self):
        for patch in ({'stage':None},{'identityVerified':False},{'identityVerified':None},{'checkedAt':'2026-12-09T11:59:59+07:00'},
            {'checkedAt':self.day+'T13:00:00+07:00'},{'a':'Wrong'},{'bookmaker':'Unknown'},{'phase':'close'},{'conflict':True}):
            self.project(self.quotes(**patch))
            self.assertNotIn('doubleChanceQuote',self.row,patch)
        for qs in (self.quotes()[:2],self.quotes()+[dict(self.quotes()[0],price=1.7)],
                    self.quotes()+[dict(self.quotes()[0],sourceMatchId='102')]):
            self.project(qs)
            self.assertNotIn('doubleChanceQuote',self.row)
    def test_live_and_historical(self):
        self.row.update(status='live',start=self.day+'T11:00:00+07:00')
        self.project(self.quotes())
        self.assertNotIn('doubleChanceQuote',self.row)
        live=self.quotes(stage='inplay',phase='live',period='match-inplay')
        self.project(live)
        self.assertEqual(self.row['doubleChanceQuote']['stage'],'inplay')
        self.project(self.quotes(stage='inplay',phase='live',period='match-inplay',checkedAt=self.day+'T10:59:00+07:00'))
        self.assertNotIn('doubleChanceQuote',self.row)
        self.row.update(status='completed')
        self.project(self.quotes(checkedAt='2026-12-09T07:00:00+07:00',identityVerified=None))
        self.assertIn('doubleChanceQuote',self.row)
    def test_isolation(self):
        for patch in ({'supplemental':True},{'kickoffConfirmed':False},{'sourceConflicts':True}):
            row=copy.deepcopy(self.row);self.row.update(patch)
            self.project(self.quotes())
            self.assertNotIn('doubleChanceQuote',self.row)
            self.row=row
        self.row['start']=self.day+'T11:59:00+07:00'
        self.project(self.quotes())
        self.assertNotIn('doubleChanceQuote',self.row)
        # Historical replay retains its original behavior.
        self.project(self.quotes(),False)
        self.assertIn('doubleChanceQuote',self.row)
    def test_production_keeps_legacy_pending_source_evidence(self):
        qs=self.quotes()
        for q in qs:q.pop('identityVerified')
        board=dict(sport='football',date=self.day,matches=[self.row])
        archive=dict(sport='football',date=self.day,records=qs)
        B['bridge'](board,archive,'football',self.day,self.now)
        self.assertEqual(self.row['doubleChanceQuote']['prices'],{'1X':1.4,'12':1.5,'X2':1.6})
        preview=copy.deepcopy(self.row)
        B['football_market_quotes']([preview],qs,self.now,strict_active_double_chance=True)
        self.assertNotIn('doubleChanceQuote',preview)
        self.assertIn('doubleChanceQuote',self.row)
if __name__=='__main__':unittest.main()
