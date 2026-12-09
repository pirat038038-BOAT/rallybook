import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v944-season-archive-stats.py')))
class Season(unittest.TestCase):
    def setUp(self):
        self.cut=dt.date(2026,12,9)
        self.r=dict(id='espn-football-42',provider='ESPN',gender='men',status='completed',winner=1,score=['2','1'],date='2026-12-08',start='2026-12-08T12:00:00Z',a='Team A',b='Team B',aId='11',bId='22',aKey='ESPN|men|11',bKey='ESPN|men|22',tableKeys=['ESPN|soccer/eng.1|2026'])
    def test_views(self):
        r=M['build']([self.r],self.cut)
        self.assertEqual(r['teamSeasonRows'],2)
        a,b=r['teams']
        self.assertEqual(a['scopes']['home'],dict(played=1,wins=1,draws=0,losses=0,goalsFor=2,goalsAgainst=1,goalDifference=1))
        self.assertEqual(b['scopes']['away']['losses'],1)
        self.assertEqual(b['scopes']['home']['played'],0)
    def test_exclusions(self):
        for patch in ({'tableKeys':[]},{'tableKeys':['ESPN|soccer/eng.1|2020']},{'tableKeys':['ESPN|soccer/eng.1|2026','ESPN|soccer/eng.2|2026']},{'winner':2},{'sourceConflicts':True},{'date':'2026-12-09','start':'2026-12-09T12:00:00Z'}):
            self.assertEqual(M['build']([{**self.r,**patch}],self.cut)['teamSeasonRows'],0)
        self.assertEqual(M['build']([self.r,self.r],self.cut)['teamSeasonRows'],0)
    def test_separate_seasons(self):
        old={**self.r,'id':'espn-football-43','date':'2025-12-08','start':'2025-12-08T12:00:00Z','tableKeys':['ESPN|soccer/eng.1|2025']}
        self.assertEqual(M['build']([self.r,old],self.cut)['teamSeasonRows'],4)
if __name__=='__main__':unittest.main()
