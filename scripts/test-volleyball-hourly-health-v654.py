"""Synthetic hourly scoped refresh regression."""
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch
from volleyball_hourly_health_v654 import migrate,refresh,build
from volleyball_source_integration_v2 import bind_reviewed_batch
URL="https://example.invalid/results"
NOW="2026-12-15T04:00:00Z"
class HourlyHealthTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.executemany("INSERT INTO vb2_seasons VALUES(?,1,?)",[(1,"2026/27"),(2,"2025/26")])
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,?,?,?,?,?,?,?)",[(1,1,1,2,"2026-12-15T00:00:00Z","scheduled",None,None),(2,2,1,2,"2025-12-15T00:00:00Z","scheduled",None,None)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2025-01-01T00:00:00Z") for k,e,i in [("competition","c",1),("season","s",1),("season","old",2),("team","a",1),("team","b",2),("match","m",1),("match","old",2)]],reviewer="test",review_note="Synthetic only",reviewed_at="2025-01-02T00:00:00Z")
        c.commit()
        self.record=dict(external_id="m",home_external_id="a",away_external_id="b",observed_at="2026-12-15T03:00:00Z",evidence_url=URL,home_sets=3,away_sets=0)
    def run_refresh(self,now=NOW,*,dry=True,records=None):
        return refresh(self.conn,now,league_key="VB_ITA_M_01",season_id=1,source_id=1,fetch=lambda:[self.record] if records is None else records,dry_run=dry)
    def state(self,now):
        return next(r for r in build(self.conn,now,league_key="VB_ITA_M_01")["rows"] if r["seasonId"]==1)
    def test_hourly(self):
        self.assertEqual(self.state(NOW)["state"],"never_attempted")
        self.assertEqual(self.run_refresh()["outcome"],"success")
        self.assertEqual(self.conn.execute("SELECT status FROM vb2_matches WHERE id=1").fetchone()[0],"scheduled")
        self.assertEqual(self.run_refresh(dry=False)["updated"],1)
        self.assertEqual(self.state(NOW)["state"],"recent_success")
        self.assertEqual(self.run_refresh("2026-12-15T04:30:00Z",dry=False)["outcome"],"not_due")
        self.assertEqual(self.state("2026-12-15T05:00:00Z")["state"],"hourly_attempt_due")
        self.assertEqual(self.run_refresh("2026-12-15T05:00:00Z",dry=False)["retained"],1)
        r=self.state("2026-12-15T05:00:00Z")
        self.assertEqual(r["observationAgeMinutes"],120)
        self.assertEqual(r["lastSuccessAgeMinutes"],0)
        self.assertEqual(r["attemptCount"],2)
    def test_failure_and_retry(self):
        r=self.run_refresh(dry=False,records=[self.record,dict(self.record,external_id="old")])
        self.assertEqual(r["outcome"],"failed")
        self.assertEqual(self.conn.execute("SELECT status FROM vb2_matches WHERE id=1").fetchone()[0],"scheduled")
        self.assertEqual(self.state(NOW)["state"],"cooldown")
        self.assertEqual(self.run_refresh("2026-12-15T04:05:00Z",dry=False)["outcome"],"cooldown")
        self.assertEqual(self.state("2026-12-15T04:15:00Z")["state"],"retry_due")
        self.assertEqual(self.run_refresh("2026-12-15T04:15:00Z",dry=False)["outcome"],"success")
        self.assertEqual(self.state("2026-12-15T04:15:00Z")["consecutiveFailures"],0)
    def test_web(self):
        from volleyball_web_center_v3 import render
        self.conn.execute("PRAGMA query_only=ON")
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/hourly-health",{"league_key":"VB_ITA_M_01"})
        self.assertIn("250 League Hourly Health",html)
        self.assertIn("never_attempted",html)
if __name__=="__main__":unittest.main()
