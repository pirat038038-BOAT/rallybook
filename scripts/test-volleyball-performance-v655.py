"""V6.55 regression: index readiness, scoped SQL and deterministic parity."""
import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate
from volleyball_performance_v6 import install_indexes
from volleyball_performance_v655 import season_rows,register_day,build

class PerformanceTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.executemany("INSERT INTO vb2_seasons VALUES(?,1,?)",[(i,str(i)) for i in range(1,502)])
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','M','indoor','club')",[(1,'A'),(2,'B')])
        c.executemany("INSERT INTO vb2_matches VALUES(?,?,1,2,?,'scheduled',NULL,NULL)",
            [(i,2+(i%500),"2026-01-01T10:00:00Z") for i in range(1,20001)])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,?,'scheduled',NULL,NULL)",
            [(20001,"2026-12-14T17:00:00Z"),(20002,"2026-12-15T00:00:00+07:00"),(20003,"2026-12-15T17:00:00Z"),(20004,None),(20005,"invalid")])
        c.commit()
    def test_scope(self):
        c=self.conn;register_day(c)
        q="SELECT m.id FROM vb2_matches m WHERE {scope}"
        r=list(season_rows(c,q,[1],extra=" AND (vb655_bangkok_day(m.start_utc)=? OR vb655_bangkok_day(m.start_utc) IS NULL)",params=("2026-12-15",)))
        self.assertEqual({v[0] for v in r},{20001,20002,20004,20005})
        self.assertEqual(len(list(season_rows(c,q,range(1,502)))),20005)
        self.assertEqual(list(season_rows(c,q,[])),[])
    def test_indexes_and_benchmark(self):
        c=self.conn
        old=build(c,season_id=1)
        self.assertTrue(old["benchmark"]["sameResults"])
        self.assertIn("planned",{r["state"] for r in old["indexes"]})
        install_indexes(c,dry_run=False)
        c.execute("PRAGMA query_only=ON")
        new=build(c,season_id=1)
        self.assertEqual(new["benchmark"]["after"]["rows"],5)
        self.assertGreater(new["benchmark"]["vmReductionPct"],90)
        self.assertTrue(any("INDEX" in p for p in new["benchmark"]["after"]["plan"]))
        print("V6.55 synthetic benchmark:",new["benchmark"])
        from volleyball_web_center_v3 import render
        html=render(c,"/performance",{"season_id":"1"})
        self.assertIn("Before / after query benchmark",html)
        self.assertIn("VM step reduction",html)
        self.assertEqual(c.execute("SELECT count(*) FROM vb2_matches").fetchone()[0],20005)
if __name__=="__main__":unittest.main()
