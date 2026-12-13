"""Synthetic SQLite tests. Run python scripts/test-volleyball-player-stats-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_player_stats_v6 as v6
from volleyball_source_integration_v2 import bind_reviewed_batch

class PlayerStatsTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        v6.migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'Test','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.execute("INSERT INTO vb2_people VALUES(1,'Player','player',NULL,NULL)")
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-01-02T12:00:00+00:00','completed',3,0)")
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00+00:00") for k,e,i in [('season','s',1),('team','t',1),('person','p',1),('match','m',1)]],reviewer='test',review_note='synthetic',reviewed_at='2026-01-01T01:00:00+00:00')
        c.commit()
        p=patch.object(v6,'mapping',return_value={'rows':[{'key':'test','state':'bound','approved_bindings':[{'sourceId':1}],'seasons':[{'id':1}]}]})
        p.start()
        self.addCleanup(p.stop)

    def insert(self,points=4,dry_run=False):
        return v6.import_stats(self.conn,'test',1,'s','m','p','t',observed_at='2026-01-02T15:00:00+00:00',evidence_url='https://example.invalid/stats',metrics={'sets_played':2,'total_points':8,'attack_points':6,'block_points':1,'serve_aces':1},sets=[{'set_no':1,'metrics':{'total_points':points}},{'set_no':2,'metrics':{'total_points':4}}],now='2026-01-03T00:00:00+00:00',appearance_confirmed=True,dry_run=dry_run)

    def test_import_cutoff_and_scope(self):
        self.insert(dry_run=True)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_player_match_stats").fetchone()[0],0)
        self.assertEqual(self.insert()['set_rows_added'],2)
        self.assertEqual(self.insert()['set_rows_added'],0)
        early=v6.player_form(self.conn,1,1,'2026-01-02T14:00:00+00:00')
        self.assertEqual(early['eligible_matches'],0)
        stats=v6.player_form(self.conn,1,1,'2026-01-03T00:00:00+00:00',window=5,side='home')
        self.assertEqual(stats['match_summary']['points_per_set'],4)
        self.assertEqual(stats['set_analysis']['1']['metrics']['total_points']['sum'],4)
        self.assertIsNone(stats['set_analysis']['3']['metrics']['total_points']['sum'])
        self.assertEqual(v6.player_form(self.conn,1,1,'2026-01-03T00:00:00+00:00',side='away')['eligible_matches'],0)

    def test_reject_conflicting_set_totals(self):
        with self.assertRaises(ValueError):self.insert(points=5)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_player_match_stats").fetchone()[0],0)

if __name__=='__main__':unittest.main()
