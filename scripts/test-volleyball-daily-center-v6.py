"""Synthetic SQLite test; run python scripts/test-volleyball-daily-center-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_daily_center_v6 as v6
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch

class DailyTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,?,?,?,?)",[
            (1,'2026-01-01T16:59:00+00:00','completed',3,0),
            (2,'2026-01-01T17:00:00+00:00','completed',3,1),
            (3,'2026-01-02T16:59:00+00:00','scheduled',None,None),
            (4,'2026-01-02T17:00:00+00:00','scheduled',None,None)])
        c.executemany("INSERT INTO vb2_set_scores VALUES(2,?,?,?)",[(1,25,20),(2,20,25),(3,25,21),(4,25,22)])
        c.commit()
        self.now='2026-01-02T12:00:00+00:00'
    def test_bangkok_boundaries_and_group(self):
        r=v6.daily(self.conn,'2026-01-02',self.now,gender='W',country='Italy',page_size=1)
        self.assertEqual(r['total'],2)
        self.assertEqual(r['rows'][0]['id'],2)
        self.assertEqual(r['rows'][0]['time'],'00:00')
        self.assertEqual(r['rows'][0]['set_scores'],'25:20 / 20:25 / 25:21 / 25:22')
        self.assertEqual(r['groups'][0]['matches'],2)
        self.assertIn('23:59',r['groups'][0]['last'])
        self.assertEqual(r['page_coverage']['score']['percent'],100)
        self.assertEqual(r['page_coverage']['rank_a']['percent'],0)
        self.assertIsNone(r['rows'][0]['form_a'])
        r=v6.daily(self.conn,'2026-01-02',self.now,page=2,page_size=1)
        self.assertEqual(r['rows'][0]['id'],3)
        self.assertIsNone(r['page_coverage']['score']['percent'])
    def test_upcoming_scope_and_cutoff(self):
        r=v6.daily(self.conn,'2026-01-02',self.now,upcoming=True,days=2)
        self.assertEqual([x['id'] for x in r['rows']],[3,4])
        self.assertEqual(v6.daily(self.conn,'2026-01-02',self.now,gender='M')['total'],0)
        with self.assertRaises(ValueError):v6.daily(self.conn,'2026-01-02',self.now,standing_source_id=1)
        with patch.object(v6,'team_form',return_value=None) as f:
            v6.daily(self.conn,'2026-01-02',self.now)
            self.assertTrue(all(call.kwargs['require_observation'] for call in f.call_args_list))
            self.assertTrue(all(v6._stamp(call.args[2])<=v6._stamp(self.now) for call in f.call_args_list))
            self.assertIn(v6._stamp('2026-01-01T17:00:00+00:00'),[v6._stamp(call.args[2]) for call in f.call_args_list])

if __name__=='__main__':unittest.main()
