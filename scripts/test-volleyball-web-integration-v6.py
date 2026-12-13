"""Synthetic route smoke tests. Run python scripts/test-volleyball-web-integration-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
from volleyball_source_integration_v2 import migrate
import volleyball_web_center_v3 as web

class WebIntegrationTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_competitions VALUES(1,'Test League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test Season')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'Team A'),(2,'Team B')])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2090-01-02T12:00:00+00:00','scheduled',NULL,NULL)")
        c.commit()
        c.execute("PRAGMA query_only=ON")

    def test_season_links(self):
        html=web.render(self.conn,"/season-center",{"season_id":"1"})
        self.assertIn("Test Season",html)
        self.assertIn("kind=match",html)
        self.assertIn("Fixtures",html)
        self.assertIn("Standings",html)
        self.assertIn("Priority A Coverage",html)
        form=web.render(self.conn,"/season-center",{"season_id":"1","tab":"form"})
        self.assertIn("Observed form",form)
        standings=web.render(self.conn,"/season-center",{"season_id":"1","tab":"standings"})
        self.assertIn("No approved standings snapshot",standings)

    def test_match_links_and_h2h(self):
        match=web.render(self.conn,"/detail",{"kind":"match","id":"1"})
        self.assertIn("/h2h?match_id=1",match)
        self.assertIn("/season-center?season_id=1",match)
        self.assertIn("kind=team",match)
        html=web.render(self.conn,"/h2h",{"match_id":"1","window":"10","side":"home"})
        self.assertIn("Pre-match scope fixed",html)
        self.assertIn("Meeting history",html)
        self.assertIn("Team A",html)
        self.assertIn("No records",html)
        with self.assertRaises(ValueError):
            web.render(self.conn,"/h2h",{"team_a":"1","team_b":"1"})

    def test_coverage_and_empty_selection(self):
        html=web.render(self.conn,"/coverage",{})
        self.assertIn("Stored data coverage",html)
        self.assertIn("90",html)
        self.assertIn("not official season totals",html)
        self.assertIn("Select a stored season",web.render(self.conn,"/season-center",{}))
        self.assertIsNone(web.render(self.conn,"/unknown",{}))

if __name__=="__main__":unittest.main()
