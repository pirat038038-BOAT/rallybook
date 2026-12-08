import copy
import runpy
import unittest
from pathlib import Path
retain=runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))["retain_regulation_halves"]
def fixture():
    return {"id":"espn-football-1","provider":"ESPN","competition":"Test League",
            "a":"Alpha","b":"Beta","aId":"1","bId":"2","date":"2026-12-08",
            "start":"2026-12-08T12:00:00+00:00","status":"completed","score":["2","1"],
            "matchMetadata":{"provider":"ESPN","eventId":"1","teamIds":["1","2"],"homeAwayVerified":True,
                "start":"2026-12-08T12:00:00+00:00","source":"https://www.espn.com/",
                "checkedAt":"2026-12-08T14:00:00+00:00","regulationHalves":None}}
class Retention(unittest.TestCase):
    def setUp(self):
        self.row=fixture()
        self.prior=fixture()
        self.prior["matchMetadata"]["regulationHalves"]={"basis":"ESPN explicit period IDs, regulation final","periods":[1,2],"scores":[[1,1],[0,1]]}
    def test_restore(self):
        self.assertTrue(retain(self.row,self.prior))
        self.assertEqual(self.row["matchMetadata"]["regulationHalves"]["scores"],[[1,1],[0,1]])
        self.assertEqual(self.row["matchMetadata"]["regulationHalvesEvidence"]["sourceMatchId"],self.row["id"])
    def test_mismatch_or_conflict(self):
        for changes in ({"aId":"3"},{"score":["3","1"]},{"status":"live"},{"sourceConflicts":[{}]}):
            r={**copy.deepcopy(self.row),**changes}
            self.assertFalse(retain(r,self.prior))
    def test_invalid_totals(self):
        self.prior["matchMetadata"]["regulationHalves"]["scores"]=[[3,1],[0,1]]
        self.assertFalse(retain(self.row,self.prior))
    def test_no_overwrite(self):
        self.row["matchMetadata"]["regulationHalves"]={"new":True}
        self.assertFalse(retain(self.row,self.prior))
        self.assertEqual(self.row["matchMetadata"]["regulationHalves"],{"new":True})
class Projection(unittest.TestCase):
    def test_exact_daily_binding(self):
        project=runpy.run_path(str(Path(__file__).with_name("team-match-form.py")))["football_daily_halves"]
        row=fixture()
        hist=copy.deepcopy(row)
        hist["matchMetadata"]["regulationHalves"]={"basis":"ESPN explicit period IDs, regulation final","periods":[1,2],"scores":[[1,1],[0,1]]}
        self.assertEqual(project(row,hist)["scores"],[[1,1],[0,1]])
        self.assertIsNone(project({**row,"aId":"3"},hist))
        self.assertIsNone(project({**row,"score":["3","1"]},hist))
        self.assertIsNone(project(row,{**hist,"sourceConflicts":True}))

if __name__=="__main__":unittest.main()
