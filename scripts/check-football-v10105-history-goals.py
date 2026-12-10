import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v10105-history-goals.py')))

class HistoricalGoals(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.a='ESPN|football|men||1';self.b='ESPN|football|men||2'
        self.row=dict(id='fixture',provider='ESPN',aId='1',bId='2',gender='men',date=self.day,
            start=self.day+'T20:00:00+07:00')
        self.form=dict(ids=['1','2'],keys=[self.a,self.b],start=self.row['start'])
    def match(self,id,day,score,reverse=False,**extra):
        a,b=(self.b,self.a) if reverse else (self.a,self.b)
        return dict(id=id,provider='ESPN',aId='2' if reverse else '1',bId='1' if reverse else '2',
            aKey=a,bKey=b,gender='men',date=day,start=day+'T20:00:00+07:00',
            status='completed',score=score,winner='draw' if score[0]==score[1] else 1 if score[0]>score[1] else 2,**extra)
    def test_partial_sample_and_orientation(self):
        archive=[self.match('one','2026-12-01',[3,1]),self.match('two','2026-12-02',[2,0],True),
            self.match('three','2026-12-03',[1,1],statusDetail='Penalty shootout'),
            self.match('four',self.day,[8,0])]
        g=M['Goals'](archive).project(self.row,self.form,self.day)
        self.assertEqual(g['teams'][0]['overall']['5'],dict(played=3,scoreSamples=2,complete=False,goalsFor=3,goalsAgainst=3,goalDifference=0))
        self.assertEqual(g['teams'][0]['home']['5']['goalsFor'],3)
        self.assertEqual(g['teams'][0]['away']['5']['goalDifference'],-2)
        self.assertEqual(g['teams'][1]['away']['5']['goalDifference'],-2)
        self.assertEqual(g['h2h']['5']['scoreSamples'],2)
    def test_complete_window_and_cutoff(self):
        archive=[self.match(str(i),'2026-12-0'+str(i),[0,0]) for i in range(1,9)]
        g=M['Goals'](archive).project(self.row,self.form,self.day)
        self.assertTrue(g['h2h']['5']['complete'])
        self.assertEqual(g['h2h']['5']['goalsFor'],0)
        self.assertEqual(g['h2h']['10']['played'],8)
        self.assertFalse(g['h2h']['10']['complete'])
        self.assertIsNone(g['teams'][0]['away']['5']['goalsFor'])
    def test_identity_and_ambiguity(self):
        r=self.match('one','2026-12-01',[3,1]);g=M['Goals']([r])
        self.assertIsNone(g.project(dict(self.row,aId='99'),self.form,self.day))
        self.assertIsNone(g.project(self.row,dict(self.form,keys=[self.b,self.a]),self.day))
        self.assertIsNone(M['Goals']([r,r]).project(self.row,self.form,self.day))
        self.assertIsNone(M['Goals']([self.match('same',self.day,[1,0])]).project(self.row,self.form,self.day))
        self.assertIsNone(g.project(dict(self.row,sourceConflicts=True),self.form,self.day))
if __name__=='__main__':unittest.main()
