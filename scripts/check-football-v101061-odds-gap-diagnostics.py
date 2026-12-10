import datetime as dt
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v101061-odds-gap-diagnostics.py')))
class Gaps(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10';self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
        self.rows=[dict(id=str(i),date=self.day,status='scheduled',start=self.day+'T20:00:00+07:00',a='Alpha',b='Beta',provider='ESPN',competition='League '+str(i%2),country='England',gender='men') for i in range(6)]
        self.board=dict(sport='football',date=self.day,matches=self.rows)
    def quotes(self,mid,stamp='11:30',**patch):
        return [dict(matchId=mid,a='Alpha',b='Beta',market='1x2',period='match',unit='winner',line='',selection=k,price=v,provider='API-Football',bookmaker='Book',source='https://www.api-football.com/',observationBasis='provider_snapshot_update',sourceMatchId='101',checkedAt=self.day+'T'+stamp+':00+07:00',phase='source_display',stage='prematch',identityVerified=True)|patch for k,v in zip(('A','X','B'),(2.1,3.2,3.0))]
    def test_partition(self):
        quotes=self.quotes('0')
        M['B']['bridge'](self.board,dict(sport='football',date=self.day,records=quotes),'football',self.day,self.now)
        records=quotes+self.quotes('1')+self.quotes('2','09:00')+self.quotes('3')[:2]+self.quotes('4',a='Wrong')
        d=M['diagnose'](self.board,dict(sport='football',date=self.day,records=records),self.day,self.now)
        self.assertEqual(d['overall']['eligible'],6)
        self.assertEqual(d['overall']['missingDailyFresh'],5)
        for key in ('daily_fresh','fresh_archive_not_on_daily','complete_archive_stale','partial_or_conflicting_sets','archive_records_rejected','no_archive_1x2_records'):
            self.assertEqual(d['overall']['reasons'][key],1)
        self.assertEqual(sum(x['missingDailyFresh'] for x in d['byScope']),5)
        self.assertEqual(d['byQuoteProvider']['API-Football']['freshFixtures'],2)
    def test_missing_and_invalid(self):
        self.rows.extend([self.rows[0],dict(self.rows[1],id='conflict',sourceConflicts=True),dict(self.rows[2],id='supp',supplemental=True)])
        d=M['diagnose'](self.board,None,self.day,self.now)
        self.assertEqual(d['overall']['eligible'],5)
        self.assertEqual(d['overall']['reasons']['archive_missing'],5)
        with self.assertRaises(ValueError):M['diagnose'](self.board,{'sport':'tennis'},self.day,self.now)
    def test_conflicting_and_wrong_clock(self):
        records=self.quotes('0')+[dict(self.quotes('0')[0],price=9)]+self.quotes('1','13:00')
        d=M['diagnose'](self.board,dict(sport='football',date=self.day,records=records),self.day,self.now)
        self.assertEqual(d['overall']['reasons']['partial_or_conflicting_sets'],1)
        self.assertEqual(d['overall']['reasons']['archive_records_rejected'],1)
if __name__=='__main__':unittest.main()
