import datetime as dt
import pathlib
import runpy
import unittest
A=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v910-market-gap.py')))['audit']
class Coverage(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-08'
        self.now=dt.datetime.fromisoformat('2026-12-08T15:00:00+00:00')
        q={'measurement':'complete_named_bookmaker_set','recordedFullMatchCount':68,'freshFullMatchCount':13}
        self.doc={'generatedAt':'2026-12-08T14:51:50+00:00','coverageDate':self.day,'coverage':{'football':{'matches':193,'marketCoverage':{'1x2':q},'explicitAsianHandicap':{'recordedFullMatchCount':59,'freshFullMatchCount':1}}}}
    def test_gap_and_separate_freshness(self):
        r=A(self.doc,self.day,self.now)
        self.assertEqual(r['targetMatchCount'],174)
        self.assertEqual(r['markets']['1x2']['recordedGapToTarget'],106)
        self.assertEqual(r['markets']['1x2']['freshGapToTarget'],161)
        self.assertEqual(r['markets']['1x2']['completeNotFresh'],55)
        self.assertEqual(r['markets']['1x2']['noCompleteSet'],125)
        self.assertEqual(r['explicitAsianHandicap']['freshCompleteAtReport'],1)
    def test_stale_and_date(self):
        self.assertEqual(A(self.doc,'2026-12-09',self.now)['status'],'wrong_date_or_timestamp')
        self.assertEqual(A(self.doc,self.day,self.now+dt.timedelta(hours=2))['status'],'stale_report')
        self.assertEqual(A(self.doc,self.day,self.now-dt.timedelta(hours=2))['status'],'wrong_date_or_timestamp')
    def test_invalid_counts_and_presence_only(self):
        q=self.doc['coverage']['football']['marketCoverage']['1x2']
        q['freshFullMatchCount']=69
        self.assertEqual(A(self.doc,self.day,self.now)['markets']['1x2']['status'],'inconsistent_counts')
        q['measurement']='presence_only'
        self.assertEqual(A(self.doc,self.day,self.now)['markets']['1x2']['status'],'unverified_measurement')
    def test_empty_denominator(self):
        f=self.doc['coverage']['football']
        f['matches']=0
        f['marketCoverage']['1x2'].update(recordedFullMatchCount=0,freshFullMatchCount=0)
        self.assertIsNone(A(self.doc,self.day,self.now)['markets']['1x2']['recordedCoveragePct'])
if __name__=='__main__':unittest.main()
