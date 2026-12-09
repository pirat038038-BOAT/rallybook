import datetime as dt,pathlib,runpy,unittest,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/refresh-football-summaries.py'))
F=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
class Halves(unittest.TestCase):
    def setUp(self):
        self.r=dict(id='espn-football-42',provider='ESPN',status='completed',winner=1,score=['2','1'],date='2026-12-08',start='2026-12-08T12:00:00+00:00',aId='11',bId='22',tableKeys=['ESPN|soccer/eng.1|2026'])
        self.h=dict(basis='ESPN explicit period IDs, regulation final',periods=[1,2],scores=[[1,1],[0,1]])
        self.other={**self.h,'scores':[[0,2],[0,1]]}
        self.url='https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary?event=42'
        self.item=dict(binding=M['binding'](self.r),feed='soccer/eng.1',source=self.url,checkedAt='2026-12-08T14:00:00+00:00',regulationHalves=self.h)
        self.native=dict(provider='ESPN',eventId='42',teamIds=['11','22'],start=self.r['start'],homeAwayVerified=True,source='https://www.espn.com/',checkedAt='2026-12-08T14:00:00+00:00')
    def enrich(self,native,item=None):
        return M['enrich']({**self.r,'matchMetadata':native},{self.r['id']:item or self.item})
    def test_invalid_native_recovery(self):
        v=self.enrich({**self.native,'regulationHalves':{'scores':[[9,9],[0,1]]}})
        self.assertEqual(v['regulationHalves'],self.h)
        self.assertEqual(v['regulationHalvesSource'],self.url)
    def test_disagreement(self):
        v=self.enrich({**self.native,'regulationHalves':self.other})
        self.assertTrue(v['regulationHalvesConflict'])
        self.assertNotIn('regulationHalves',v)
        cached=M['retain_sections'](self.item,{**self.item,'regulationHalves':self.other})
        self.assertTrue(cached['regulationHalvesConflict'])
        self.assertNotIn('regulationHalves',cached)
        self.assertTrue(M['retain_sections'](cached,self.item)['regulationHalvesConflict'])
        self.assertTrue(self.enrich(self.native,cached)['regulationHalvesConflict'])
    def test_projection_time(self):
        now=dt.datetime.fromisoformat('2026-12-09T02:00:00+00:00')
        m={**self.native,'regulationHalves':self.h}
        self.assertIsNotNone(F['football_daily_halves'](self.r,{**self.r,'matchMetadata':m},now))
        for patch in ({'checkedAt':'2026-12-08T11:00:00+00:00'},{'regulationHalvesConflict':True}):
            self.assertIsNone(F['football_daily_halves'](self.r,{**self.r,'matchMetadata':{**m,**patch}},now))
if __name__=='__main__':unittest.main()
