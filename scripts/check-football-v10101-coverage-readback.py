import datetime as dt
import pathlib
import runpy
import unittest
D=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v10101-coverage-readback.py')))
class Digest(unittest.TestCase):
    def test_mismatch_and_empty_coverage(self):
        day='2026-12-09'
        row=dict(id='test-1',date=day,provider='ESPN',aId='1',bId='2',
            a='A',b='B',start=day+'T22:00:00+07:00',checkedAt=day+'T10:00:00+07:00')
        b=dict(sport='football',date=day,matches=[row])
        h=dict(sport='football',lookup={'test-1':'test-1'},matches=[
            dict(row,date='2026-12-10',start='2026-12-10T22:00:00+07:00',
                checkedAt=day+'T11:00:00+07:00')])
        now=dt.datetime.fromisoformat(day+'T12:00:00+07:00')
        r=D['V']['validate'](b,{},h,None,day,now)
        out=D['digest'](r,b,h)
        self.assertEqual(out['recovery16']['eligible'],16)
        self.assertEqual(out['recovery16']['missing'],16)
        self.assertEqual(out['directDateMismatchReview'][0]['review'],'possible_reschedule_requires_evidence')
        self.assertFalse(out['structuralPass'])
        self.assertEqual(out['markets'],{})
        row['standings']=[{'goalsFor':0,'goalsAgainst':5,'goalDifference':-5},
                          {'goalsFor':10,'goalsAgainst':5,'goalDifference':4}]
        r=D['V']['validate'](b,{},h,None,day,now)
        g=D['digest'](r,b,h)['storedGoalColumns']
        self.assertEqual(g['goalsForA']['stored'],1)
        self.assertEqual(g['goalDifferenceA']['stored'],1)
        self.assertEqual(g['goalDifferenceB']['stored'],0)
        h['matches'][0]['aId']='3'
        self.assertEqual(D['digest'](r,b,h)['directDateMismatchReview'][0]['review'],'date_identity_requires_review')
        b['matches']=[];h['matches']=[];h['lookup']={}
        r=D['V']['validate'](b,{},h,None,day,now)
        out=D['digest'](r,b,h)
        self.assertIsNone(out['recovery16']['storedPct'])
        self.assertEqual(out['directDateMismatchReview'],[])
        self.assertIsNone(out['storedGoalColumns']['goalDifferenceA']['storedPct'])
if __name__=='__main__':unittest.main()
