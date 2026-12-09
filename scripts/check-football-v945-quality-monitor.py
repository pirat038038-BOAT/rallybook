import datetime as dt,pathlib,runpy,unittest,copy
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v945-quality-monitor.py')))
class Health(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat('2026-12-09T02:00:00+00:00')
        t=self.now.isoformat()
        self.h={'checkedAt':t,'dates':{'football':{'2026-12-09':{'matches':10,'rankedSides':12,'pricedMatches':5,'sourceUpdatedAt':t,'enrichedAt':t}}}}
        v={'recordedFullMatchCount':5,'freshFullMatchCount':2}
        self.p={'generatedAt':t,'coverageDate':'2026-12-09','coverage':{'football':{'matches':10,'marketCoverage':{k:dict(v) for k in M['MARKETS']},'explicitAsianHandicap':dict(v)}}}
    def test_valid(self):
        r=M['monitor'](self.h,self.p,self.now)
        self.assertEqual(r['markets']['1x2']['recordedPct'],50)
        self.assertEqual(r['markets']['1x2']['freshPct'],20)
        self.assertEqual(r['networkRequests'],0)
        self.assertEqual({i['code'] for i in r['issues']},{'below_planning_target'})
    def test_mismatch(self):
        p=copy.deepcopy(self.p);p['coverage']['football']['matches']=11
        r=M['monitor'](self.h,p,self.now)
        self.assertEqual(r['markets'],{})
        self.assertIn('snapshot_denominator_mismatch',{i['code'] for i in r['issues']})
    def test_stale_future_and_invalid(self):
        h=copy.deepcopy(self.h);h['checkedAt']=(self.now-dt.timedelta(minutes=61)).isoformat()
        p=copy.deepcopy(self.p);p['generatedAt']=(self.now+dt.timedelta(seconds=1)).isoformat()
        p['coverage']['football']['marketCoverage']['1x2']['freshFullMatchCount']=6
        r=M['monitor'](h,p,self.now)
        self.assertTrue({'older_than_one_hour','invalid_timestamp','invalid_market_counts'}<={i['code'] for i in r['issues']})
        self.assertNotIn('1x2',r['markets'])
if __name__=='__main__':unittest.main()
