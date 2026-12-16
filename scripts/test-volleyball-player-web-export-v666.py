"""Regression for local Player Center export; uses existing reviewed fixture."""
import runpy
import unittest
from pathlib import Path
from volleyball_player_web_export_v666 import export

fixture=runpy.run_path(str(Path(__file__).with_name("test-volleyball-player-profile-v652.py")))
NOW=fixture["NOW"]

class LocalPlayerExportTest(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture["PlayerProfileTest"]()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.conn=self.fixture.conn

    def report(self,**kwargs):
        return export(self.conn,NOW,league_key="VB_ITA_M_01",season_id=1,team_id=1,**kwargs)

    def test_directory(self):
        before=self.conn.total_changes
        d=self.report()
        self.assertEqual(d["schema"],"rallybook.volleyball.player.local.v1")
        self.assertEqual({p["id"] for p in d["directory"]},{1,2})
        self.assertIsNone(d["detail"])
        self.assertEqual(self.conn.total_changes,before)

    def test_profile(self):
        d=self.report(person_id=1,source_id=1)
        x=d["detail"]
        self.assertEqual(x["historyTotal"],2)
        self.assertEqual(len(x["history"]),2)
        self.assertEqual(len(x["forms"]),18)
        self.assertNotIn("photoUrl",x["profiles"][0])
        self.assertEqual(x["profiles"][0]["heightCm"],190)
        self.assertTrue(all(r["sourceId"]==1 for r in x["forms"]))

    def test_roster_not_appearance(self):
        self.assertEqual(self.report(person_id=2,source_id=1)["detail"]["history"],[])

    def test_invalid_scope(self):
        for kw in ({"person_id":1},{"source_id":1},{"person_id":3,"source_id":1},{"person_id":1,"source_id":999}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.report(**kw)

if __name__=="__main__":
    unittest.main()
