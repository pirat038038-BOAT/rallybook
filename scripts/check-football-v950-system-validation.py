import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v950-system-validation.py')))
class Validation(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09';self.now=dt.datetime.fromisoformat('2026-12-09T03:00:00+00:00')
        self.r=dict(id='espn-football-42',date=self.day,start='2026-12-09T02:00:00+00:00',time='09:00',provider='ESPN',a='Team A',b='Team B',aId='11',bId='22',status='completed',score=['2','1'],winner=1,round='Matchweek 15',roundConflict=True)
        self.halves=dict(id=self.r['id'],teamIds=['11','22'],start=self.r['start'],basis='ESPN explicit period IDs, regulation final',periods=[1,2],source='https://www.espn.com/',checkedAt='2026-12-09T01:00:00+00:00',scores=[[1,1],[0,1]],final=[2,1])
        self.board=dict(sport='football',date=self.day,matches=[self.r])
        self.history=dict(sport='football',lookup={self.r['id']:self.r['id']})
        self.form=dict(matches={self.r['id']:dict(ids=['11','22'],start=self.r['start'],footballHalves=self.halves)})
    def test_guards(self):
        r=M['validate'](self.board,self.history,self.form,{}, {},self.day,self.now)
        self.assertEqual(r['exactFormBindingPresent'],1)
        self.assertEqual(r['columns']['round']['stored']['available'],0)
        self.assertEqual(r['columns']['verifiedFirstHalf']['stored']['available'],0)
        self.halves['checkedAt']='2026-12-09T02:30:00+00:00'
        self.assertEqual(M['validate'](self.board,self.history,self.form,{}, {},self.day,self.now)['columns']['verifiedFirstHalf']['stored']['available'],1)
    def test_missing_routes_and_form(self):
        r=M['validate'](self.board,dict(sport='football',lookup={}),{}, {},{},self.day,self.now)
        self.assertIn('missing_detail_lookup',r['structuralIssues'])
        self.assertIn('missing_or_unbound_form',r['structuralIssues'])
    def test_wrong_sport(self):
        with self.assertRaises(ValueError):M['validate']({**self.board,'sport':'tennis'},self.history,self.form,{}, {},self.day,self.now)
if __name__=='__main__':unittest.main()
