"""V6.45 all-league matrix and filtered export regression."""
import csv
import io
import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate
from volleyball_league_modules_v645 import build,csv_text,MODULES
NOW="2026-12-15T00:00:00Z"

class ModuleCenterTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-15T02:00:00Z','scheduled',NULL,NULL)")
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_matrix(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(len(MODULES),20)
        self.assertEqual(r["targetModuleCells"],5000)
        self.assertEqual(sum(r["states"].values()),5000)
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        m=build(self.conn,NOW,league_key="VB_ITA_M_01")
        self.assertEqual(m["selectedModuleCells"],20)
        row=m["rows"][0]
        self.assertEqual(row["modules"]["daily"]["count"],1)
        self.assertEqual(row["modules"]["upcoming"]["count"],1)
        self.assertEqual(row["modules"]["history"]["count"],0)
        self.assertEqual(row["modules"]["odds"]["state"],"not_measured")
        self.assertEqual(row["modules"]["lineups"]["state"],"schema_missing")
        self.assertEqual(row["modules"]["export"]["state"],"matrix_csv_ready")
        exported=list(csv.DictReader(io.StringIO(csv_text(m))))
        self.assertEqual(len(exported),20)
        self.assertTrue(all(x["league_id"]=="VB_ITA_M_01" for x in exported))
        self.assertEqual(self.conn.total_changes,before)
    def test_web(self):
        from volleyball_web_center_v3 import render
        html=render(self.conn,"/league-modules",{"league_key":"VB_ITA_M_01"})
        self.assertIn("250 League Module Center",html)
        self.assertIn("5000",html)
        self.assertIn("Download filtered matrix CSV",html)
        self.assertIn("20. CSV/Excel Export",html)
        self.assertIn("competition_id=1",html)
        self.assertIn("league_key=VB_ITA_M_01",html)
    def test_missing(self):
        with sqlite3.connect(":memory:") as c:self.assertEqual(build(c,NOW)["state"],"schema_missing")
if __name__=="__main__":unittest.main()
