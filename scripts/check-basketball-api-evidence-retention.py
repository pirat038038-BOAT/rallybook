"""Offline integration: API game recovery followed by a new canonical refresh."""
import datetime as dt
import pathlib
import runpy
import unittest
import copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
G=runpy.run_path(str(ROOT/'scripts/check-api-basketball-games-recovery.py'))
STAMP=G['STAMP']
def old_and_new():
    board=G['board']()
    fresh=board['matches'][0]
    fresh.update(id='espn-basketball-1',provider='ESPN',source='https://www.espn.com/',checkedAt='2026-12-01T02:00:00Z',aId='1',bId='2')
    prior=copy.deepcopy(board)
    result=G['F']['apply'](prior,[G['game']()],STAMP)
    assert result['periodScores']==1
    return prior['matches'][0],fresh
class Retain(unittest.TestCase):
    def test_original_provenance(self):
        old,new=old_and_new()
        new['checkedAt']='2026-12-01T04:00:00Z'
        self.assertEqual(set(F['fill'](new,old)),{'country','round','periodScores'})
        self.assertEqual(new['periodScores'],[['20']*4,['15']*4])
        for k in ('country','round','periodScores'):
            self.assertEqual(new['fieldEvidence'][k],old['fieldEvidence'][k])
            self.assertEqual(new['fieldEvidence'][k]['provider'],'API-Basketball')
        self.assertIsNot(new['fieldEvidence']['periodScores'],old['fieldEvidence']['periodScores'])
        self.assertEqual(F['fill'](new,old),[])
    def test_invalid_provenance(self):
        for field,bad in [('source','https://example.org'),('basis','unknown'),('sourceMatchId',''),('checkedAt','unknown')]:
            old,new=old_and_new()
            old['fieldEvidence']['periodScores'][field]=bad
            self.assertNotIn('periodScores',F['fill'](new,old))
            self.assertEqual(new['periodScores'],[[],[]])
    def test_no_stale_score_or_identity(self):
        for changes in [{'score':['81','60']},{'start':'2026-11-30T18:00:00Z'},{'competition':'Other League'},{'sourceConflicts':[{}]},{'status':'scheduled'},{'periodScoreConflict':True},{'periodScores':[['21'],['15']]}]:
            old,new=old_and_new()
            new.update(changes)
            before=copy.deepcopy(new['periodScores'])
            self.assertNotIn('periodScores',F['fill'](new,old))
            self.assertEqual(new['periodScores'],before)
if __name__=='__main__':unittest.main(verbosity=2)
