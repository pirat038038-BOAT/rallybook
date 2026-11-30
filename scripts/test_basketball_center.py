"""Integration checks for the portable basketball center bundle."""
import json
import unittest
from basketball_center_export import build_center

class CenterTests(unittest.TestCase):
    def setUp(self):
        self.m=dict(id="1",league_id="L",season="2026",status="final",start="2026-11-30T12:00:00Z",home_id="A",away_id="B",quarters=[[25,20],[25,20],[25,20],[25,20]],overtimes=[],final=[100,80])
        self.p=dict(player_id="P",match_id="1",league_id="L",season="2026",status="final",played=True,start=self.m["start"],team_id="A",points=20)
    def test_bundle(self):
        other=dict(self.m,league_id="other")
        result=build_center([self.m,other],[self.p],"L","2026","A","B")
        self.assertEqual(result["schema"],"basketball-center-v1")
        self.assertEqual(result["input_counts"]["matches"],1)
        self.assertEqual(result["standings"]["table"][0]["team_id"],"A")
        self.assertEqual(result["team_dashboard"]["h2h"]["selected"],1)
        self.assertEqual(result["player_profiles"][0]["summary"]["points"]["average"],20)
        self.assertEqual(result["ranking_history"]["monthly"]["snapshots"][0]["period"],"2026-11")
        self.assertFalse(result["official"])
        json.dumps(result,allow_nan=False)
    def test_missing_players(self):
        result=build_center([self.m],[],"L","2026","A")
        self.assertEqual(result["player_profiles"],[])
        self.assertEqual(result["leaderboards"]["points"]["table"],[])
    def test_scope(self):
        with self.assertRaises(ValueError):
            build_center([self.m],[],"L","2027","A")
        with self.assertRaises(ValueError):
            build_center([self.m],[],"L","2026","A","A")

if __name__=="__main__":
    unittest.main()
