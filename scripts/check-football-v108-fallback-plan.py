import copy
import datetime as dt
import pathlib
import runpy
import unittest

M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v108-fallback-plan.py')))

class Fallback(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T04:00:00+00:00')
        self.r=dict(id='espn-football-42',date=self.day,provider='ESPN',
            start=self.day+'T10:00:00+00:00',status='scheduled',a='A',b='B',
            aId='11',bId='22',gender='men',discipline='teams',country='England',
            competition='English Premier League',sourceContexts=[dict(provider='ESPN',
                feed='soccer/eng.1',seasonYear=2026,teamIds=['11','22'],
                tableKey='ESPN|soccer/eng.1|2026')])
        self.q=dict(binding=M['S']['P']['B']['binding'](self.r),
            standings=[dict(provider='SportAPI.ai',source='https://sportapi.ai/',
                scope='English Premier League',season='2026/27',rank=i,
                checkedAt=self.day+'T03:00:00+00:00',played=10,wins=5,
                draws=2,losses=3,points=17) for i in (1,2)])
    def plan(self,rows,form=None):
        return M['plan'](rows,form or {},self.day,self.now)
    def test_retained_first(self):
        rows=[self.r]
        before=copy.deepcopy(rows)
        r=self.plan(rows,{'providerStandings':{self.r['id']:self.q}})
        self.assertEqual(r['retainedByStage']['leagueStatistics'],10)
        self.assertEqual(r['fallbackQueue'],[])
        self.assertEqual(rows,before)
        self.assertEqual(r['apiRequests'],0)
    def test_fallback_group(self):
        r=self.plan([self.r,dict(self.r,id='espn-football-43')])
        self.assertEqual(r['fallbackQueue'][0]['missingCells'],16)
        self.assertEqual(r['fallbackQueue'][0]['fixtures'],2)
        self.assertTrue(r['fallbackQueue'][0]['requiresExistingQuotaAndPublicationGates'])
    def test_guards(self):
        for rows in ([self.r,self.r],[dict(self.r,status='completed')],
                     [dict(self.r,sourceConflicts=True)],[dict(self.r,gender='women')],
                     [dict(self.r,start=self.day+'T01:00:00+00:00')]):
            self.assertEqual(self.plan(rows)['fallbackQueue'],[])
    def test_unsupported_scope(self):
        r=self.plan([dict(self.r,sourceContexts=[])])
        self.assertEqual(r['fallbackQueue'],[])
        self.assertEqual(r['unresolvedCellsByReason']['noSupportedLeagueContext'],8)

if __name__=='__main__':unittest.main()
