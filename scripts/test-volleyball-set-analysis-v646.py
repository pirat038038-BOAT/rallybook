"""Synthetic regression of applicable-set denominators and evidence."""
import sqlite3
import unittest
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_set_analysis_v646 import build

NOW="2026-12-15T00:00:00Z"
URL="https://example.invalid/result"
class SetAnalysisTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,'completed',?,?)",[
            (1,1,2,"2026-12-10T00:00:00Z",3,0),(2,2,1,"2026-12-11T00:00:00Z",3,2)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.executemany("INSERT INTO vb2_result_observations VALUES(?,?,?,?,?,?)",[
            (1,1,"2026-12-10T12:00:00Z",URL,3,0),(1,2,"2026-12-11T12:00:00Z",URL,3,2)])
        c.executemany("INSERT INTO vb6_set_score_observations VALUES(?,?,?,?,?,?,?)",[
            (1,1,"2026-12-10T12:00:00Z",URL,i,25,20) for i in range(1,4)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_sets(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,1,1)
        self.assertEqual(len(r["rows"]),25)
        self.assertEqual(r["targetCompetitions"],250)
        by={(x["window"],x["setNo"]):x for x in r["rows"]}
        self.assertEqual(by[5,1]["applicableSets"],2)
        self.assertEqual(by[5,1]["observedSets"],1)
        self.assertEqual(by[5,1]["coveragePct"],50)
        self.assertEqual(by[5,1]["averagePointsFor"],25)
        self.assertEqual(by[5,5]["applicableSets"],1)
        self.assertEqual(by[5,5]["observedSets"],0)
        self.assertIsNone(by[5,5]["winRatePct"])
        h=build(self.conn,NOW,1,1,side="home",opponent_id=2)
        self.assertEqual(h["rows"][3]["applicableSets"],0)
        self.assertIsNone(h["rows"][3]["coveragePct"])
        self.assertEqual(h["distribution"][0]["score"],"25:20")
        b=build(self.conn,NOW,1,2,side="away")
        self.assertEqual(b["rows"][0]["averagePointsFor"],20)
        self.assertEqual(b["rows"][0]["losses"],1)
        self.assertEqual(self.conn.total_changes,before)
    def test_invalid(self):
        with self.assertRaises(ValueError):build(self.conn,NOW,1,1,opponent_id=1)
        with self.assertRaises(ValueError):build(self.conn,NOW,99,1)
    def test_web(self):
        from volleyball_web_center_v3 import render
        from unittest.mock import patch
        from datetime import datetime
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/set-analysis",{"league_key":"VB_ITA_M_01","season_id":"1","team_id":"1"})
        self.assertIn("250 League Set Analysis",html)
        self.assertIn("applicableSets",html)
        self.assertIn("25:20",html)
if __name__=="__main__":unittest.main()
