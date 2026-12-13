"""Synthetic SQLite tests. Run python scripts/test-volleyball-team-stats-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_team_stats_v6 as v6
from volleyball_source_integration_v2 import bind_reviewed_batch

class TeamStatsTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        v6.migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'Test League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-01-02T12:00:00+00:00','completed',3,0)")
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url='https://example.invalid/test',observed_at='2026-01-01T00:00:00+00:00') for k,e,i in [('season','s',1),('team','a',1),('team','b',2),('match','m',1)]],reviewer='test',review_note='synthetic',reviewed_at='2026-01-01T01:00:00+00:00')
        c.commit()
        p=patch.object(v6,'mapping',return_value={'rows':[{'key':'test','state':'bound','approved_bindings':[{'sourceId':1}],'seasons':[{'id':1}]}]})
        p.start()
        self.addCleanup(p.stop)

    def insert(self,rows,dry_run=False):
        return v6.import_team_stats(self.conn,'test',1,'s','m',rows=rows,observed_at='2026-01-02T15:00:00+00:00',evidence_url='https://example.invalid/stats',now='2026-01-03T00:00:00+00:00',dry_run=dry_run)

    def pair(self,no=0):
        return [{'external_team_id':'a','set_no':no,'metrics':{'attack_points':10,'attack_errors':2,'attack_attempts':20,'serve_aces':0}},
                {'external_team_id':'b','set_no':no,'metrics':{'attack_points':8,'attack_attempts':20}}]

    def test_pair_cutoff_and_missing(self):
        rows=self.pair()
        self.insert(rows,dry_run=True)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM vb6_team_stats').fetchone()[0],0)
        self.assertEqual(self.insert(rows)['rows_added'],2)
        self.assertEqual(self.insert(rows)['rows_added'],0)
        early=v6.comparison(self.conn,1,1,'2026-01-02T14:00:00+00:00')
        self.assertEqual(early['paired_metrics'],0)
        result=v6.comparison(self.conn,1,1,'2026-01-03T00:00:00+00:00')
        metrics={r['metric']:r for r in result['rows']}
        self.assertEqual(metrics['attack_efficiency_percent']['team_a'],40)
        self.assertIsNone(metrics['attack_efficiency_percent']['team_b'])
        self.assertEqual(metrics['serve_aces']['team_a'],0)
        self.assertIsNone(metrics['serve_aces']['team_b'])

    def test_reject_unpaired_or_conflicting(self):
        with self.assertRaises(ValueError):self.insert(self.pair()[:1])
        self.insert(self.pair())
        rows=self.pair(1)
        rows[0]['metrics']['attack_points']=11
        with self.assertRaises(ValueError):self.insert(rows)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM vb6_team_stats').fetchone()[0],2)

if __name__=='__main__':unittest.main()
