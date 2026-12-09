import copy,datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v941-quota-priority-evidence.py')))
class Quota(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat('2026-12-08T16:00:00+00:00')
        v=dict(missing=8,staleComplete=1,freshComplete=1,terminalMissing=3,recoverableMissing=2,unconfirmedStatusMissing=3,terminalStale=1)
        self.doc={'generatedAt':self.now.isoformat(),'coverageDate':'2026-12-08','coverage':{'football':{'matches':10}},'recoveryPlanning':{'mode':'read_only_no_extra_requests','status':'ok','sports':{'football':{'priorityCounts':{'live':2,'verify_fixture_status':5,'historical_source_only':3},'queuedFixtures':10,'marketGaps':{k:dict(v) for k in M['MARKETS']}}}}}
    def test_ceiling(self):
        r=M['report'](self.doc,self.now)
        self.assertEqual(r['markets']['1x2']['activeOnlyCeiling'],4)
        self.assertEqual(r['markets']['1x2']['gapAfterActiveRecovery'],5)
        self.assertFalse(r['apiFootballPublicationApproved'])
        self.assertEqual(r['networkRequests'],0)
    def test_reject_bad_snapshot(self):
        for delta in (-1,7201):
            with self.assertRaises(ValueError):M['report'](self.doc,self.now+dt.timedelta(seconds=delta))
        d=copy.deepcopy(self.doc);d['recoveryPlanning']['sports']['football']['marketGaps']['1x2']['recoverableMissing']=3
        with self.assertRaises(ValueError):M['report'](d,self.now)
if __name__=='__main__':unittest.main()
