"""Offline tests for exact source observation and unchanged request budgets."""
import datetime as dt
import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).with_name('basketball-source-freshness.py')))
DAY=dt.date(2026,12,31)
D=DAY.isoformat()
NEXT='2027-01-01'
AT='2026-12-31T03:00:00Z'
END='2026-12-31T03:01:00Z'
LATER='2026-12-31T04:00:00Z'
LATER_END='2026-12-31T04:01:00Z'

def report(provider='Scores24',day=D,**kw):
    return dict({'provider':provider,'date':day,'status':'ok','matches':3,'checkedAt':AT},**kw)

class Tests(unittest.TestCase):
    def test_observation_vs_attempt(self):
        old=M['update']({},[report()],[],DAY,AT,END)
        self.assertEqual(old[D]['Scores24']['lastUsableRows'],3)
        for status in ('failed','deferred','partial'):
            new=M['update'](old,[report(status=status,matches=0,checkedAt=LATER)],[],DAY,LATER,LATER_END)
            self.assertEqual(new[D]['Scores24']['lastUsableAt'],AT)
            self.assertEqual(new[D]['Scores24']['attemptedAt'],LATER)
        for bad in (report(checkedAt=LATER,retainedObservation=True),report(checkedAt=LATER,retainedPages=[1]),report(checkedAt=AT),report(checkedAt='2027-01-01T00:00:00Z'),report(checkedAt=None),report(checkedAt=LATER,matches=True)):
            new=M['update'](old,[bad],[],DAY,LATER,LATER_END)
            self.assertEqual(new[D]['Scores24']['lastUsableAt'],AT)
        self.assertEqual(old[D]['Scores24']['attemptedAt'],AT)
        new=M['update'](old,[report(checkedAt=LATER,matches=0)],[],DAY,LATER,LATER_END)
        self.assertEqual(new[D]['Scores24']['lastUsableRows'],0)
        self.assertEqual(new[D]['Scores24']['lastUsableAt'],LATER)
    def test_scope_and_duplicate(self):
        rows=[{'provider':'AiScore','date':NEXT,'id':'x'},{'provider':'AiScore','date':NEXT,'id':'x'}]
        r=M['update']({},[report('AiScore',None),report('ESPN',NEXT,feed='basketball/nba',accepted=2),report('ESPN',NEXT,feed='basketball/wnba',accepted=0),report('ESPN',NEXT,feed='wrong'),report(),report()],rows,DAY,AT,END)
        self.assertEqual(r[D]['AiScore']['status'],'no_date_observation')
        self.assertNotIn('lastUsableAt',r[D]['AiScore'])
        self.assertEqual(r[NEXT]['AiScore']['lastUsableRows'],1)
        self.assertEqual(r[NEXT]['ESPN|basketball/nba']['lastUsableRows'],2)
        self.assertEqual(r[NEXT]['ESPN|basketball/wnba']['lastUsableRows'],0)
        self.assertEqual(r[D]['Scores24']['status'],'ambiguous_attempt')
        self.assertNotIn('lastUsableAt',r[D]['Scores24'])
        self.assertNotIn('ESPN|wrong',r[NEXT])
        self.assertNotIn('2027-01-08',r)
    def test_rotation(self):
        jobs=[(p,s,'basketball/nba' if p=='espn' else None,None,DAY+dt.timedelta(days=i)) for i in (0,-1,1,3) for s in ('football','basketball','badminton') for p in ('beta','espn','scores24')]
        now=M['instant'](LATER)
        result=M['prioritize'](jobs,DAY,now,{})
        self.assertCountEqual(result,jobs)
        for i,j in enumerate(jobs):
            if j[1]!='basketball' or j[0]=='beta' or j[4]==DAY:self.assertEqual(result[i],j)
        self.assertLess(result.index(('scores24','basketball',None,None,DAY+dt.timedelta(days=1))),result.index(('scores24','basketball',None,None,DAY-dt.timedelta(days=1))))
        good={'lastUsableAt':LATER,'lastUsableStatus':'ok','status':'ok'}
        self.assertEqual(M['prioritize'](jobs,DAY,now,{NEXT:{'Scores24':good,'ESPN|basketball/nba':good}}),jobs)
        self.assertEqual(M['prioritize'](jobs,DAY,now,{NEXT:{'Scores24':dict(good,status='failed'),'ESPN|basketball/nba':good}})[jobs.index(('espn','basketball','basketball/nba',None,DAY-dt.timedelta(days=1)))],('scores24','basketball',None,None,DAY+dt.timedelta(days=1)))

if __name__=='__main__':unittest.main()
