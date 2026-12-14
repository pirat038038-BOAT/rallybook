"""Synthetic fixtures only; run python scripts/test-volleyball-historical-recovery-v6.py."""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_historical_recovery_v6 as v6
import volleyball_historical_results_v6 as results
from volleyball_source_integration_v2 import bind_reviewed_batch

class RecoveryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        c.row_factory=sqlite3.Row
        self.addCleanup(c.close)
        v6.migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-01-02T12:00:00+00:00','scheduled',NULL,NULL)")
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url='https://example.invalid/test',observed_at='2026-01-01T00:00:00+00:00') for k,e,i in [('season','s',1),('team','a',1),('team','b',2),('match','m',1)]],reviewer='test',review_note='synthetic',reviewed_at='2026-01-01T01:00:00+00:00')
        c.commit()
        mapped={'rows':[{'key':'test','state':'bound','country':'Italy','gender':'W','league':'League','approved_bindings':[{'sourceId':1}],'seasons':[{'id':1,'label':'Test'}]}]}
        for module in (v6,results):
            p=patch.object(module,'mapping',return_value=mapped)
            p.start();self.addCleanup(p.stop)
        self.row=dict(provider='Test',id='m',status='completed',date='2026-01-02',start='2026-01-02T12:00:00+00:00',checkedAt='2026-01-02T15:00:00+00:00',gender='women',discipline='teams',aId='a',bId='b',score=[3,0],winner=1,periodScores=[[25,25,25],[20,20,20]],source='https://example.invalid/test')
        self.now='2026-01-03T00:00:00+00:00'

    def run_rows(self,rows,dry=True):
        return v6.recovery(self.conn,'test',1,'s',dict(sport='volleyball',date='2026-01-02',matches=rows),now=self.now,dry_run=dry)

    def test_recovery_and_idempotence(self):
        self.assertEqual(self.run_rows([self.row])['counts']['eligible'],1)
        self.assertEqual(self.conn.execute('SELECT status FROM vb2_matches').fetchone()[0],'scheduled')
        self.assertEqual(self.run_rows([self.row],False)['counts']['applied'],1)
        self.assertEqual(self.run_rows([self.row],False)['counts']['sets_added_or_planned'],0)
        report=v6.coverage(self.conn,self.now)['rows'][0]
        self.assertEqual(report['columns']['set_scores']['percent'],100)
        self.assertEqual(report['columns']['result_evidence']['percent'],100)

    def test_skip_duplicates_and_unbound(self):
        result=self.run_rows([self.row,self.row,{**self.row,'id':'missing'}],False)
        self.assertEqual(result['counts']['review_required'],2)
        self.assertEqual(result['counts']['unbound_match'],1)
        self.assertEqual(self.conn.execute('SELECT status FROM vb2_matches').fetchone()[0],'scheduled')

if __name__=='__main__':unittest.main()
