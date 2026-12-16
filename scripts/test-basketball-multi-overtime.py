"""Offline exact-fixture multi-overtime recovery checks."""
import copy
import datetime as dt
import runpy
import unittest
from pathlib import Path

F=runpy.run_path(str(Path(__file__).with_name('basketball-field-recovery.py')))
R=runpy.run_path(str(Path(__file__).with_name('recover-basketball-native-columns.py')))
DAY='2026-12-16'
NOW=dt.datetime.fromisoformat(DAY+'T12:00:00+00:00')
URL='https://www.espn.com/nba/game/_/gameId/123'
PERIODS=[[20,20,20,20,10,12],[18,22,21,19,10,8]]
HALVES=[[40,40],[40,40]]
def espn():
    return {'id':'espn-basketball-123','provider':'ESPN','source':URL,'date':DAY,'start':DAY+'T08:00:00Z','checkedAt':DAY+'T11:00:00Z','a':'Team A','b':'Team B','aId':'1','bId':'2','competition':'NBA','gender':'men','discipline':'basketball','status':'completed','statusDetail':'Final/2OT','winner':1,'score':[102,98],'periodScores':copy.deepcopy(PERIODS),'halfScores':None,'sourceContexts':[{'provider':'ESPN','source':URL,'feed':'basketball/nba','leagueSlug':'nba','teamIds':['1','2']}]}
def beta():
    return {**espn(),'id':'betapilive-basketball-456','provider':'Betapilive','source':'https://stats.betapilive.com/basketball/game/456','aId':'101','bId':'102','sourceContexts':[],'checkedAt':DAY+'T11:30:00Z'}

class Tests(unittest.TestCase):
    def test_native_and_replay(self):
        row=espn();board={'sport':'basketball','date':DAY,'matches':[row]}
        out,report=R['recover'](board,DAY,NOW)
        self.assertEqual(report['recoveredFields'],{'halfScores':1})
        recovered=out['matches'][0]
        self.assertEqual(recovered['halfScores'],HALVES)
        self.assertEqual(recovered['periodScores'],PERIODS)
        self.assertEqual(recovered['score'],[102,98])
        self.assertEqual(recovered['fieldEvidence']['halfScores']['overtimePeriods'],2)
        self.assertEqual(recovered['fieldEvidence']['halfScores']['checkedAt'],row['checkedAt'])
        self.assertIsNone(row['halfScores'])
        self.assertEqual(R['recover'](out,DAY,NOW)[1]['changedFixtures'],0)

    def test_cross_source_and_retention(self):
        source=espn();target=beta()
        self.assertTrue(F['beta_espn_regulation_halves'](target,source,NOW))
        self.assertEqual(target['halfScores'],HALVES)
        self.assertEqual(target['fieldEvidence']['halfScores']['overtimePeriods'],2)
        self.assertIsNone(source['halfScores'])
        later={**beta(),'checkedAt':DAY+'T11:45:00Z'}
        self.assertTrue(F['retained_beta_espn_halves'](later,target,NOW))
        self.assertEqual(later['fieldEvidence'],target['fieldEvidence'])
        self.assertEqual(later['checkedAt'],DAY+'T11:45:00Z')
        for change in ({'overtimePeriods':1},{'overtimePeriods':True},{'overtimePeriods':None}):
            bad=copy.deepcopy(target);bad['fieldEvidence']['halfScores'].update(change)
            self.assertFalse(F['retained_beta_espn_halves'](beta(),bad,NOW))

    def test_invalid_overtime(self):
        for change in ({'statusDetail':'Final/OT'},{'score':[103,98]},{'periodScoreConflict':True},{'sourceConflicts':True},{'checkedAt':DAY+'T13:00:00Z'}):
            self.assertFalse(F['beta_espn_regulation_halves'](beta(),{**espn(),**change},NOW))
        # Equal final sums are not enough: the end of OT1 must be tied.
        bad=espn();bad['periodScores'][0][4]=11;bad['periodScores'][0][5]=11
        target={**beta(),'periodScores':copy.deepcopy(bad['periodScores'])}
        self.assertFalse(F['beta_espn_regulation_halves'](target,bad,NOW))
        self.assertFalse(F['espn_regulation_halves'](bad))
        self.assertIsNone(target['halfScores'])
        self.assertFalse(F['beta_espn_regulation_halves']({**beta(),'gender':'women'},espn(),NOW))

if __name__=='__main__':
    unittest.main()
