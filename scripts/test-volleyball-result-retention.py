import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).with_name("volleyball-result-retention.py")))

def row(**kw):
    return dict(dict(id="v1",start="2026-11-30T12:00:00Z",aId="a",bId="b",a="Alpha",b="Beta",status="completed",score=["3","0"],winner=1,periodScores=[[],[]]),**kw)

def prior():
    return row(periodScores=[["25"]*3,["20"]*3],volleyballResultRecovery={"provider":"VolleyballAPI","source":"https://api.volleyballapi.com/v1/matches/mt_a","checkedAt":"2026-11-30T14:00:00Z"})

class RetentionTests(unittest.TestCase):
    def test_fill_partial(self):
        r=row(periodScores=[["25"],["20",None]])
        self.assertTrue(M["retain"](r,prior()))
        self.assertEqual(r["periodScores"],prior()["periodScores"])
        self.assertEqual(r["volleyballResultRecovery"],prior()["volleyballResultRecovery"])
    def test_reject_conflicting_score(self):
        for r in (row(periodScores=[["25"],["19"]]),row(score=["3","1"]),row(sourceConflicts=["disputed"])):
            self.assertFalse(M["retain"](r,prior()))
    def test_reject_changed_identity(self):
        for change in (dict(aId="c"),dict(start="2026-11-30T13:00:00Z"),dict(id="v2"),dict(status="live")):
            self.assertFalse(M["retain"](row(**change),prior()))
    def test_reject_invalid_prior(self):
        for parts in ([["25"],["20"]],[["25"]*3,["24"]*3],[["25","25","30"],["20","20","25"]]):
            p=prior();p["periodScores"]=parts
            self.assertFalse(M["retain"](row(),p))
    def test_keep_complete_new_result(self):
        r=row(periodScores=[["25"]*3,["20"]*3])
        self.assertFalse(M["retain"](r,prior()))
        self.assertNotIn("volleyballResultRecovery",r)
    def test_missing_provenance(self):
        p=prior();del p["volleyballResultRecovery"]
        self.assertFalse(M["retain"](row(),p))

    def test_invalid_evidence_time_and_source(self):
        for patch in (dict(checkedAt="bad"),dict(checkedAt="2026-11-30T14:00:00"),dict(checkedAt="2026-11-30T11:00:00Z"),dict(source="https://api.volleyballapi.com/v1/matches/"),dict(source="https://api.volleyballapi.com/v1/matches/mt_a?key=bad")):
            p=prior();p["volleyballResultRecovery"].update(patch)
            self.assertFalse(M["retain"](row(),p))
        self.assertFalse(M["retain"](row(winner=True),prior()))

if __name__=="__main__":
    unittest.main()
