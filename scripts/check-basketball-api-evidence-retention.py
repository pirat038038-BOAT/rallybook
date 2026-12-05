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
        self.assertEqual(set(F['fill'](new,old)),{'country','round','periodScores','halfScores'})
        self.assertEqual(new['periodScores'],[['20']*4,['15']*4])
        self.assertEqual(new['halfScores'],[[40,30],[40,30]])
        self.assertEqual(new['halfScoreBasis'],'verified_quarter_sum')
        for k in ('country','round','periodScores','halfScores'):
            self.assertEqual(new['fieldEvidence'][k],old['fieldEvidence'][k])
            self.assertEqual(new['fieldEvidence'][k]['provider'],'API-Basketball')
        self.assertIsNot(new['fieldEvidence']['periodScores'],old['fieldEvidence']['periodScores'])
        self.assertEqual(F['fill'](new,old),[])
    def test_retain_halves_when_periods_already_present(self):
        old,new=old_and_new()
        new['periodScores']=copy.deepcopy(old['periodScores'])
        new['checkedAt']='2026-12-01T04:00:00Z'
        old['fieldEvidence']['halfScores']['recoveryMode']='retained_source_snapshot'
        changed=F['fill'](new,old)
        self.assertIn('halfScores',changed)
        self.assertNotIn('periodScores',changed)
        self.assertEqual(new['halfScores'],[[40,30],[40,30]])
        self.assertEqual(new['fieldEvidence']['halfScores'],old['fieldEvidence']['halfScores'])
        self.assertEqual(F['fill'](new,old),[])
    def test_halves_conflicts_and_invalid_evidence(self):
        for key,value in [('sourceMatchId',''),('source','https://example.com'),('checkedAt','2026-11-29T00:00:00Z'),('periodBasis','unknown'),('overtimeExcluded',False),('totalBasis','unknown')]:
            old,new=old_and_new()
            old['fieldEvidence']['halfScores'][key]=value
            self.assertNotIn('halfScores',F['fill'](new,old),key)
            self.assertIsNone(new.get('halfScores'))
        for changes in [{'halfScoreConflict':True},{'periodScoreConflict':True},{'halfScores':[[41,30],[39,30]]},{'periodScores':[['21','19','20','20'],['15']*4]},{'score':['81','60']}]:
            old,new=old_and_new();new.update(changes)
            before=copy.deepcopy(new.get('halfScores'))
            self.assertNotIn('halfScores',F['fill'](new,old),changes)
            self.assertEqual(new.get('halfScores'),before)
        old,new=old_and_new()
        old['halfScores']=[[41,30],[39,30]]
        self.assertNotIn('halfScores',F['fill'](new,old))
    def test_overtime_halves_retention(self):
        old,new=old_and_new()
        for r in (old,new):r.update(score=['85','82'],winner=1)
        old['periodScores']=[['20']*4+['5'],['20']*4+['2']]
        old['halfScores']=[[40,40],[40,40]]
        self.assertIn('halfScores',F['fill'](new,old))
        self.assertEqual(new['halfScores'],[[40,40],[40,40]])
        self.assertEqual(new['score'],['85','82'])
        old,new=old_and_new()
        for r in (old,new):r.update(score=['85','64'],winner=1)
        old['periodScores']=[['20']*4+['5'],['15']*4+['4']]
        self.assertNotIn('halfScores',F['fill'](new,old))
    def test_detail_projection_exact_id(self):
        old,new=old_and_new()
        new['checkedAt']='2026-12-01T04:00:00Z'
        new['prices']=[1.9,2.0]
        self.assertTrue(F['project_api_detail_result'](new,old))
        self.assertEqual(new['halfScores'],[[40,30],[40,30]])
        self.assertEqual(new['periodScores'],[['20']*4,['15']*4])
        self.assertEqual(new['fieldEvidence']['halfScores'],old['fieldEvidence']['halfScores'])
        self.assertEqual(new['fieldEvidence']['periodScores'],old['fieldEvidence']['periodScores'])
        self.assertEqual(new['prices'],[1.9,2.0])
        self.assertEqual(new['checkedAt'],'2026-12-01T04:00:00Z')
        for field,value in [('id','alias-id'),('score',['81','60']),('status','unconfirmed'),('sourceConflicts',True),('halfScores',[[41,30],[39,30]]),('periodScores',[['21','19','20','20'],['15']*4])]:
            old,new=old_and_new()
            new[field]=value
            before=copy.deepcopy(new)
            self.assertFalse(F['project_api_detail_result'](new,old),field)
            self.assertEqual(new,before)
        old,new=old_and_new()
        old['fieldEvidence']['halfScores']['sourceMatchId']=''
        before=copy.deepcopy(new)
        self.assertFalse(F['project_api_detail_result'](new,old))
        self.assertEqual(new,before)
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
