"""Synthetic regression tests; run python scripts/test-volleyball-performance-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_team_form_v4 import team_form
from volleyball_daily_center_v6 import daily
from volleyball_league_center_v5 import league_center
from volleyball_performance_v6 import install_indexes

class PerformanceTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,?,?,?)",[
            (1,1,2,'2026-01-01T10:00:00+00:00','completed',3,1),
            (2,2,1,'2026-01-02T10:00:00+00:00','completed',3,2),
            (3,1,2,'2026-01-02T16:59:59.999999+00:00','scheduled',None,None),
            (4,1,2,'2026-01-03T00:00:00+07:00','scheduled',None,None),
            (5,1,2,None,'unknown',None,None)])
        bind_reviewed_batch(c,1,[dict(entity_type='match',external_id=str(i),canonical_id=i,source_url='https://example.invalid/test',observed_at='2025-12-01T00:00:00+00:00') for i in (1,2)],reviewer='test',review_note='synthetic',reviewed_at='2025-12-02T00:00:00+00:00')
        c.executemany("INSERT INTO vb2_result_observations VALUES(1,?,?,'https://example.invalid/test',?,?)",[(1,'2026-01-01T12:00:00+00:00',3,1),(2,'2026-01-02T12:00:00+00:00',3,2)])
        c.commit()
        self.now='2026-01-02T13:00:00+00:00'

    def test_compact_parity(self):
        for opponent in (None,2):
            kwargs=dict(season_id=1,opponent_id=opponent,require_observation=True)
            full=team_form(self.conn,1,self.now,**kwargs)
            for window in (5,10,15,20,25,"all"):
                compact=team_form(self.conn,1,self.now,compact_window=window,**kwargs)
                for side in ("overall","home","away"):
                    small=compact["windows"][side][str(window)]
                    big=full["windows"][side][str(window)]
                    self.assertEqual(small,{k:big[k] for k in small})
                    self.assertNotIn("set_analysis",small)
                self.assertEqual(compact["missing_result_evidence"],full["missing_result_evidence"])

    def test_daily_exact_date(self):
        data=daily(self.conn,'2026-01-02',self.now)
        self.assertEqual([r["id"] for r in data["rows"]],[2,3])
        self.assertEqual(data["undated_in_filter"],1)
        self.assertEqual([r["id"] for r in daily(self.conn,'2026-01-03',self.now)["rows"]],[4])

    def test_lazy_view(self):
        with patch("volleyball_league_center_v5.team_form",side_effect=AssertionError("Unexpected form calculation")):
            with patch("volleyball_league_center_v5.latest_round",return_value=None) as rounds:
                result=league_center(self.conn,1,self.now,view="fixtures",page_size=1)
                self.assertEqual(result["fixtures"]["total"],2)
                self.assertEqual(len(result["fixtures"]["rows"]),1)
                self.assertEqual(rounds.call_count,1)
                self.assertEqual(result["form"]["rows"],[])

    def test_indexes(self):
        plan=install_indexes(self.conn)
        self.assertTrue(any(r["state"]=="planned" for r in plan["indexes"]))
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='vb618_match_home_season'").fetchone())
        installed=install_indexes(self.conn,dry_run=False)
        self.assertTrue(any(r["state"]=="created" for r in installed["indexes"]))
        self.assertFalse(any(r["state"]=="created" for r in install_indexes(self.conn,dry_run=False)["indexes"]))
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_matches").fetchone()[0],5)

if __name__=="__main__":unittest.main()
