import datetime as dt
import pathlib
import runpy
import unittest

M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v107-history-preview.py')))

class HistoryPreview(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T06:00:00+00:00')
        self.r=dict(id='espn-football-100',date=self.day,start=self.day+'T10:00:00+00:00',
            provider='ESPN',gender='men',aId='11',bId='22')
        self.keys=['ESPN|football|men||11','ESPN|football|men||22']
        self.form=dict(ids=['11','22'],start=self.r['start'],keys=self.keys)
        self.history=[]
        for i in range(5):
            day='2026-12-0'+str(i+1)
            self.history.append(dict(self.r,id='espn-football-'+str(i+1),
                date=day,start=day+'T10:00:00+00:00',aKey=self.keys[0],bKey=self.keys[1],
                score=[2,1],status='completed',winner=1))
    def audit(self,rows=None,form=None,archive=None):
        return M['audit']([self.r] if rows is None else rows,
            {self.r['id']:self.form if form is None else form},
            self.history if archive is None else archive,self.day,self.now)
    def test_windows(self):
        r=self.audit()
        self.assertEqual(r['windows']['A.overall.5']['complete'],1)
        self.assertEqual(r['windows']['A.overall.10']['partial'],1)
        self.assertEqual(r['windows']['B.home.5']['empty'],1)
        self.assertEqual(r['windows']['h2h.5']['missingStored'],1)
        self.assertEqual(r['writes'],0)
    def test_cutoff(self):
        extra=dict(self.history[0],id='new',date=self.day,start=self.r['start'])
        r=self.audit(archive=self.history+[extra])
        self.assertEqual(r['windows']['A.overall.10']['partial'],1)
        projection=M['H']['Archive'](self.history+[extra]).project(self.keys,self.day)
        self.assertEqual(projection['teams'][0]['overall']['10']['played'],5)
    def test_reject(self):
        self.assertEqual(self.audit(rows=[self.r,self.r])['windows'],{})
        self.assertEqual(self.audit(form=dict(self.form,ids=['22','11']))['windows'],{})
        self.assertEqual(self.audit(form=dict(self.form,keys=self.keys[::-1]))['windows'],{})
    def test_stored_comparison(self):
        saved=M['H']['Archive'](self.history).project(self.keys,self.day)
        r=self.audit(form=dict(self.form,footballHistoryWindows=saved))
        self.assertEqual(r['windows']['A.overall.5']['storedAgrees'],1)
        saved['teams'][0]['overall']['5']['wins']=4
        r=self.audit(form=dict(self.form,footballHistoryWindows=saved))
        self.assertEqual(r['windows']['A.overall.5']['storedDisagrees'],1)

if __name__=='__main__':unittest.main()
