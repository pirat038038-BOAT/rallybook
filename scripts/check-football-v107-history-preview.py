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

    def test_scoped_h2h_and_all(self):
        reverse=dict(self.history[0],id='reverse',date='2026-12-06',start='2026-12-06T10:00:00+00:00',
            aKey=self.keys[1],bKey=self.keys[0],aId='22',bId='11',winner=1)
        archive=self.history+[reverse]
        idx=M['H']['Archive'](archive)
        p=idx.project_bound_h2h(self.r,self.keys,self.day)
        self.assertEqual(p['scopes']['overall']['all'],dict(played=6,wins=5,draws=0,losses=1,archiveOnly=True))
        self.assertEqual(p['scopes']['home']['5']['wins'],5)
        self.assertEqual(p['scopes']['away']['all']['losses'],1)
        self.assertFalse(p['scopes']['away']['5']['complete'])
        other=dict(self.r,aId='22',bId='11')
        rev=idx.project_bound_h2h(other,self.keys[::-1],self.day)
        self.assertEqual(rev['scopes']['overall']['all']['wins'],1)
        self.assertEqual(rev['scopes']['away']['5']['losses'],5)
        f=dict(self.form,footballH2HScopes=p)
        result=self.audit(form=f,archive=archive)['h2hScopes']
        self.assertEqual(result['overall.5']['storedAgrees'],1)
        self.assertEqual(result['home.5']['archiveCoveragePct'],100)
        self.assertEqual(result['away.5']['archiveMissingTo90'],1)
        self.assertEqual(result['away.all']['archiveCoveragePct'],100)
        cols=M['A']['measure']([self.r],{self.r['id']:f},self.day,self.now)['columns']
        self.assertEqual(cols['h2hHome5']['available'],1)
        self.assertEqual(cols['h2hAway5']['available'],0)
        self.assertEqual(cols['h2hAwayArchiveAll']['available'],1)
        p['scopes']['away']['all']['played']=2
        cols=M['A']['measure']([self.r],{self.r['id']:f},self.day,self.now)['columns']
        self.assertEqual(cols['h2hHome5']['available'],0)
    def test_scoped_identity_and_cutoff(self):
        idx=M['H']['Archive'](self.history)
        for patch in ({'provider':'Other'},{'gender':'women'},{'genderConflict':True},{'aId':'0'},
                      {'supplemental':True},{'kickoffConfirmed':False},{'start':'2026-12-10T10:00:00+00:00'}):
            self.assertIsNone(idx.project_bound_h2h(dict(self.r,**patch),self.keys,self.day),patch)
        self.assertIsNone(idx.project_bound_h2h(self.r,self.keys[::-1],self.day))
        conflict=dict(self.history[0],id='conflict',date='2026-12-06',start='2026-12-06T10:00:00+00:00',aKey='other')
        self.assertIsNone(M['H']['Archive'](self.history+[conflict]).project_bound_h2h(self.r,self.keys,self.day))
        future=dict(conflict,date=self.day,start=self.r['start'])
        self.assertIsNotNone(M['H']['Archive'](self.history+[future]).project_bound_h2h(self.r,self.keys,self.day))
        report=self.audit(form=dict(self.form,keys=self.keys[::-1]))['h2hScopes']['overall.5']
        self.assertEqual((report['eligible'],report['unbound'],report['archiveMissingTo90']),(1,1,1))
if __name__=='__main__':unittest.main()
