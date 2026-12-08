import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v923-column-delta.py')))
class Delta(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-08';self.now=dt.datetime.fromisoformat('2026-12-08T23:00:00+07:00')
        self.row=dict(id='espn-football-1',provider='ESPN',date=self.day,start=self.day+'T19:00:00+07:00',time='19:00',a='Team A',b='Team B',aId='11',bId='22',status='scheduled')
    def test_exact_cohort(self):
        new={**self.row,'gender':'men','round':'Matchweek 1'}
        r=M['compare']([self.row],[new,{**new,'id':'espn-football-2'}],{},{},self.day,self.now)
        self.assertEqual(r['exactCommonFixtures'],1)
        self.assertEqual(r['addedIds'],1)
        self.assertEqual(r['columns']['gender']['availableDelta'],1)
        self.assertEqual(r['columns']['round']['coveragePointDelta'],100)
        self.assertNotIn('priceARecentlyChecked',r['columns'])
    def test_identity_change(self):
        r=M['compare']([self.row],[{**self.row,'aId':'33'}],{},{},self.day,self.now)
        self.assertEqual(r['changedOrUnboundCommonIds'],1)
        self.assertEqual(r['columns'],{})
    def test_status_change(self):
        r=M['compare']([self.row],[{**self.row,'status':'completed','score':[2,1],'winner':1}],{},{},self.day,self.now)
        self.assertEqual(r['exactCommonFixtures'],1)
        self.assertIsNone(r['columns']['score']['availableDelta'])
        self.assertIsNone(r['columns']['priceA']['availableDelta'])
    def test_duplicate(self):
        r=M['compare']([self.row,self.row],[self.row],{},{},self.day,self.now)
        self.assertEqual(r['oldRows'],0)
        self.assertEqual(r['exactCommonFixtures'],0)
if __name__=='__main__':unittest.main()
