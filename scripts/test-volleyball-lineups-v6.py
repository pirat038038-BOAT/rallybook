"""Synthetic SQLite fixtures only. Run python scripts/test-volleyball-lineups-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_lineups_v6 as v6
from volleyball_source_integration_v2 import bind_reviewed_batch

class LineupTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        v6.migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.executemany("INSERT INTO vb2_people VALUES(?,?,'player',NULL,NULL)",[(i,'Player '+str(i)) for i in range(1,9)])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-01-02T12:00:00+00:00','completed',3,0)")
        c.execute("INSERT INTO vb2_set_scores VALUES(1,1,25,20)")
        ids=[('season','s',1),('team','a',1),('team','b',2),('match','m',1)]+[('person',str(i),i) for i in range(1,9)]
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url='https://example.invalid/test',observed_at='2026-01-01T00:00:00+00:00') for k,e,i in ids],reviewer='test',review_note='synthetic',reviewed_at='2026-01-01T01:00:00+00:00')
        c.commit()
        p=patch.object(v6,'mapping',return_value={'rows':[{'key':'test','state':'bound','approved_bindings':[{'sourceId':1}],'seasons':[{'id':1}]}]})
        p.start()
        self.addCleanup(p.stop)

    def players(self):
        return [dict(external_person_id=str(i),role='starter',rotation_position=i,jersey=str(i)) for i in range(1,7)]+[dict(external_person_id='7',role='reserve'),dict(external_person_id='8',role='libero')]

    def insert(self,players=None,substitutions=None,dry_run=False,set_no=1):
        return v6.import_lineup(self.conn,'test',1,'s','m','a',set_no=set_no,players=self.players() if players is None else players,
            substitutions=[dict(sequence=1,outgoing_external_id='1',incoming_external_id='7',home_points=10,away_points=8)] if substitutions is None else substitutions,
            observed_at='2026-01-02T15:00:00+00:00',evidence_url='https://example.invalid/lineup',now='2026-01-03T00:00:00+00:00',
            starting_six_confirmed=True,dry_run=dry_run)

    def test_snapshot_cutoff_and_idempotence(self):
        self.insert(dry_run=True)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM vb6_lineup_snapshots').fetchone()[0],0)
        first=self.insert()
        self.assertEqual(first['snapshot_id'],self.insert()['snapshot_id'])
        early=v6.lineups(self.conn,1,1,'2026-01-02T14:00:00+00:00')
        self.assertIsNone(early['teams'][0]['snapshot'])
        result=v6.lineups(self.conn,1,1,'2026-01-03T00:00:00+00:00')
        self.assertEqual([p['rotation_position'] for p in result['teams'][0]['players'] if p['role']=='starter'],list(range(1,7)))
        self.assertEqual(result['teams'][0]['substitutions'][0]['incoming_id'],7)
        self.assertIsNone(result['teams'][1]['snapshot'])

    def test_reject_invalid_rotation_and_substitution(self):
        players=self.players()
        players[1]['rotation_position']=1
        with self.assertRaises(ValueError):self.insert(players=players)
        with self.assertRaises(ValueError):self.insert(set_no=4)
        with self.assertRaises(ValueError):self.insert(substitutions=[dict(sequence=1,outgoing_external_id='1',incoming_external_id='8')])
        with self.assertRaises(ValueError):self.insert(substitutions=[dict(sequence=1,outgoing_external_id='1',incoming_external_id='7',home_points=26,away_points=8)])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM vb6_lineup_snapshots').fetchone()[0],0)

if __name__=='__main__':unittest.main()
