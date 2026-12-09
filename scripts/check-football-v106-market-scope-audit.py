import datetime as dt
import pathlib
import runpy
import unittest

M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v106-market-scope-audit.py')))
class ScopeAudit(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T04:00:00+00:00')
        self.r=dict(id='espn-football-42',date=self.day,start=self.day+'T10:00:00+00:00',
            a='A',b='B',provider='ESPN',status='scheduled',country='England',
            competition='League A',gender='men')
        self.r2=dict(self.r,id='espn-football-43',a='C',b='D',competition='League B')
    def quotes(self,r,provider,**patch):
        return [dict(matchId=r['id'],a=r['a'],b=r['b'],provider=provider,
            bookmaker='Example',market='1x2',selection=s,price=2.0,
            period='match',unit='winner',phase='source_display',stage='prematch',
            observationBasis='market_polled_at',source='https://example.test/',
            sourceMatchId=r['id'].split('-')[-1],checkedAt=self.day+'T03:30:00+00:00')|patch
            for s in ('1','X','2')]
    def audit(self,rows,quotes):
        return M['audit'](rows,quotes,self.day,self.now)
    def test_partition(self):
        q=self.quotes(self.r,'A')+self.quotes(self.r,'B')+self.quotes(self.r2,'A',checkedAt=self.day+'T02:00:00+00:00')
        r=self.audit([self.r,self.r2],q)
        self.assertEqual(r['overall']['activeEligible'],2)
        scopes={s['competition']:s['markets']['1x2'] for s in r['scopes']}
        self.assertEqual(scopes['League A']['freshPct'],100)
        self.assertEqual(scopes['League B']['freshPct'],0)
        self.assertEqual(scopes['League B']['recordedPct'],100)
        self.assertEqual(scopes['League B']['staleComplete'],1)
        self.assertEqual(r['writes'],0)
        self.assertEqual(r['apiRequests'],0)
    def test_duplicate_across_scopes(self):
        r=self.audit([self.r,dict(self.r,competition='League B'),self.r2],self.quotes(self.r,'A'))
        self.assertEqual(r['overall']['activeEligible'],1)
        self.assertEqual(len(r['scopes']),1)
        self.assertEqual(r['scopes'][0]['markets']['1x2']['unionRecorded'],0)
    def test_partial_and_conflicting_observations(self):
        q=self.quotes(self.r,'A')
        for quotes in (q[:2],q+[dict(q[0],price=3.0)],self.quotes(self.r,'A',a='Wrong')):
            r=self.audit([self.r],quotes)
            self.assertEqual(r['scopes'][0]['markets']['1x2']['recordedPct'],0)
    def test_empty(self):
        r=self.audit([],[])
        self.assertEqual(r['scopes'],[])
        self.assertEqual(r['overall']['activeEligible'],0)

if __name__=='__main__':unittest.main()
