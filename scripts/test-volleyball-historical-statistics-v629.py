"""Synthetic local-only historical audit checks."""
import sqlite3
import unittest
from unittest.mock import patch
from volleyball_system_v6 import initialize
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_historical_statistics_v629 import audit
from volleyball_web_center_v3 import render

NOW="2026-01-03T00:00:00+00:00"
class HistoricalStatisticsTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        initialize(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,?,'completed',3,0)",[(1,'2026-01-02T12:00:00+00:00'),(2,None)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url='https://example.invalid/test',observed_at='2026-01-01T00:00:00+00:00') for k,e,i in [('season','s',1),('team','a',1),('team','b',2),('match','m',1)]],reviewer='test',review_note='synthetic',reviewed_at='2026-01-01T01:00:00+00:00')
        c.execute("INSERT INTO vb2_result_observations VALUES(1,1,'2026-01-02T15:00:00+00:00','https://example.invalid/test',3,0)")
        c.executemany("INSERT INTO vb6_set_score_observations VALUES(1,1,'2026-01-02T15:00:00+00:00','https://example.invalid/test',?,25,20)",[(1,),(2,),(3,)])
        c.commit()
        self.mapped={'rows':[{'key':'test','state':'bound','country':'Italy','gender':'W','league':'League','approved_bindings':[{'sourceId':1}],'seasons':[{'id':1,'label':'Test'}]}]}

    def test_denominators_and_rights(self):
        c=self.conn
        c.execute("PRAGMA query_only=ON")
        with patch("volleyball_historical_statistics_v629.mapping",return_value=self.mapped):
            s=audit(c,NOW)["rows"][0]["statistics"]
            self.assertEqual(s["completed_stored"],2)
            self.assertEqual(s["invalid_or_undated_completed"],1)
            self.assertEqual(s["columns"]["result_evidence"]["coverage_percent"],50)
            self.assertEqual(s["columns"]["set_score_evidence"]["coverage_percent"],50)
            self.assertEqual(s["columns"]["player_stats_both_teams"]["present"],0)
            self.assertEqual(s["form_windows"]["overall"]["5"]["applicable_stored"],2)
            self.assertEqual(s["h2h_observed_pairs"],1)
            self.assertEqual(s["h2h_windows"]["5"]["present"],0)
            self.assertEqual(audit(c,NOW,gender="M")["rows"],[])
            c.execute("PRAGMA query_only=OFF")
            c.execute("UPDATE vb2_sources SET import_permission='display_only' WHERE id=1")
            c.commit()
            self.assertEqual(audit(c,NOW)["rows"][0]["statistics"]["columns"]["result_evidence"]["present"],0)

    def test_unmapped_and_web(self):
        with patch("volleyball_historical_statistics_v629.mapping",return_value={'rows':[{**self.mapped['rows'][0],"state":"review_required"}]}):
            self.assertEqual(audit(self.conn,NOW)["rows"][0]["statistics"]["columns"]["result_evidence"]["present"],0)
        self.conn.execute("PRAGMA query_only=ON")
        self.assertIn("Historical Statistics Coverage",render(self.conn,"/statistics-coverage",{}))

if __name__=="__main__":unittest.main()
