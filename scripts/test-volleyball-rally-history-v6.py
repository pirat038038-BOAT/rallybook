"""Synthetic tests; run python scripts/test-volleyball-rally-history-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_rally_history_v6 as v6
from volleyball_source_integration_v2 import bind_reviewed_batch

def sequence(sides):
    h=a=0;rows=[]
    for i,side in enumerate(sides,1):
        h+=int(side=="A");a+=int(side=="B")
        rows.append(dict(sequence=i,home_points=h,away_points=a))
    return rows

class RallyTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        v6.migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-01-02T12:00:00+00:00','completed',3,0)")
        c.executemany("INSERT INTO vb2_set_scores VALUES(1,?,?,?)",[(1,25,2),(2,25,20),(3,25,20)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url='https://example.invalid/test',observed_at='2026-01-01T00:00:00+00:00') for k,e,i in [('season','s',1),('match','m',1)]],reviewer='test',review_note='synthetic',reviewed_at='2026-01-01T01:00:00+00:00')
        c.commit()
        p=patch.object(v6,'mapping',return_value={'rows':[{'key':'test','state':'bound','approved_bindings':[{'sourceId':1}],'seasons':[{'id':1}]}]})
        p.start();self.addCleanup(p.stop)

    def insert(self,points=None,dry_run=False,seen='2026-01-02T15:00:00+00:00'):
        return v6.import_history(self.conn,'test',1,'s','m',set_no=1,points=sequence('ABBA'+'A'*23) if points is None else points,observed_at=seen,evidence_url='https://example.invalid/rally',now='2026-01-03T00:00:00+00:00',complete_confirmed=True,dry_run=dry_run)

    def test_statistics(self):
        clean=v6.validate_points(sequence('ABBA'+'A'*23),(25,2),1)
        stats=v6.analyze(clean)['summary']
        self.assertEqual(stats['ties'],2)
        self.assertEqual(stats['lead_changes'],2)
        self.assertEqual(stats['max_lead_a'],23)
        self.assertEqual(stats['max_lead_b'],1)
        self.assertEqual(stats['longest_run_a'],24)
        self.assertEqual(stats['longest_run_b'],2)

    def test_import_cutoff_and_dry_run(self):
        self.insert(dry_run=True)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM vb6_rally_snapshots').fetchone()[0],0)
        one=self.insert()
        self.assertEqual(one['snapshot_id'],self.insert()['snapshot_id'])
        self.assertIsNone(v6.history(self.conn,1,1,'2026-01-02T14:00:00+00:00'))
        result=v6.history(self.conn,1,1,'2026-01-03T00:00:00+00:00')
        self.assertEqual(result['final_score'],[25,2])
        self.assertEqual(len(result['rows']),27)
        self.assertEqual(result['rows'][-1]['difference'],23)

    def test_reject_gaps_and_conflicts(self):
        with self.assertRaises(ValueError):self.insert(sequence('ABBA'+'A'*22))
        rows=sequence('ABBA'+'A'*23);del rows[4]
        with self.assertRaises(ValueError):self.insert(rows)
        self.insert()
        with self.assertRaises(ValueError):self.insert(sequence('BAAB'+'A'*23))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM vb6_rally_snapshots').fetchone()[0],1)

    def test_deciding_set_deuce(self):
        self.assertEqual(len(v6.validate_points(sequence('AB'*14+'AA'),(16,14),5)),30)
        with self.assertRaises(ValueError):v6.validate_points(sequence('A'*15+'B'*13+'A'),(16,13),5)

if __name__=='__main__':unittest.main()
