"""Synthetic SQLite fixtures only. Run: python scripts/test-volleyball-official-standings-v6.py"""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_official_standings_v6 as v6
from volleyball_source_integration_v2 import bind_reviewed_batch

class StandingsTest(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        v6.migrate(self.conn)
        self.conn.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic test')")
        self.conn.execute("INSERT INTO vb2_competitions VALUES(1,'Test League','Italy','M','indoor','1')")
        self.conn.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        self.conn.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','M','indoor','club')",[(1,'A'),(2,'B')])
        self.conn.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-01-03T12:00:00+00:00','scheduled',NULL,NULL)")
        rows=[dict(entity_type=k,external_id=e,canonical_id=i,source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00+00:00") for k,e,i in [('season','s',1),('team','a',1),('team','b',2)]]
        bind_reviewed_batch(self.conn,1,rows,reviewer='test',review_note='synthetic',reviewed_at='2026-01-01T01:00:00+00:00')
        self.conn.commit()
        self.patch=patch.object(v6,'mapping',return_value={'rows':[{'key':'test','state':'bound','approved_bindings':[{'sourceId':1}],'seasons':[{'id':1}]}]})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.conn.close)

    def insert(self,day,*,observed=None,scope='overall',reverse=False,dry_run=False):
        rows=[dict(external_team_id=e,rank=rank,played=2,wins=1,losses=1,points=3) for e,rank in [('a',2 if reverse else 1),('b',1 if reverse else 2)]]
        return v6.import_snapshot(self.conn,'test',1,'s',scope=scope,phase='regular',pool='main',
            effective_at=day,observed_at=observed or day,evidence_url='https://example.invalid/table',
            entries=rows,now='2026-01-06T00:00:00+00:00',official_confirmed=True,complete_confirmed=True,dry_run=dry_run)

    def test_cutoff_and_scope(self):
        self.insert('2026-01-01T12:00:00+00:00')
        self.insert('2026-01-02T12:00:00+00:00',reverse=True)
        self.insert('2026-01-03T12:00:00+00:00')
        self.insert('2026-01-02T13:00:00+00:00',scope='home')
        self.insert('2026-01-03T10:00:00+00:00',observed='2026-01-04T00:00:00+00:00')
        pair=v6.prematch_pair(self.conn,1,1,phase='regular',pool='main',now='2026-01-06T00:00:00+00:00')
        self.assertEqual((pair['team_a']['rank'],pair['team_a']['previous_rank']),(2,1))
        self.assertEqual(pair['team_b']['rank'],1)

    def test_dry_run_idempotence_and_conflict(self):
        day='2026-01-02T12:00:00+00:00'
        self.assertIsNone(self.insert(day,dry_run=True)['snapshot_id'])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb6_standing_snapshots").fetchone()[0],0)
        first=self.insert(day)
        self.assertEqual(first['snapshot_id'],self.insert(day)['snapshot_id'])
        with self.assertRaises(ValueError):self.insert(day,reverse=True)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb6_standing_snapshots").fetchone()[0],1)

if __name__=='__main__':unittest.main()
