import copy
import runpy
import unittest
from pathlib import Path
from volleyball_native_batch_v661 import integrate
from volleyball_source_integration_v2 import bind_reviewed_batch

base=runpy.run_path(str(Path(__file__).with_name("test-volleyball-native-adapter-v660.py")))
NativeAdapterTest=base["NativeAdapterTest"]
NOW=base["NOW"]

class BatchTest(unittest.TestCase):
    def setUp(self):
        fixture=NativeAdapterTest("test_atomic_apply")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.conn=fixture.conn
        self.row=fixture.row
        r=copy.deepcopy(self.row)
        r.update(id="scores24-volleyball-124",date="2026-12-14",
            start="2026-12-14T12:00:00Z",checkedAt="2026-12-14T14:00:00Z",
            source="https://scores24.live/en/volleyball/m-example-124")
        r["sourceContexts"][0].update(providerMatchId="124",source=r["source"])
        self.second=r
        c=self.conn
        c.execute("INSERT INTO vb2_matches VALUES(2,1,1,2,'2026-12-14T12:00:00Z','scheduled',NULL,NULL)")
        bind_reviewed_batch(c,1,[dict(entity_type="match",external_id=r["id"],canonical_id=2,
            source_url=r["source"],observed_at="2026-12-01T00:00:00Z")],reviewer="test",
            review_note="Synthetic only",reviewed_at="2026-12-02T00:00:00Z")
        c.commit()
    def run_batch(self,dry=True,rows=None):
        rows=rows if rows is not None else [self.row,self.second]
        return integrate(self.conn,NOW,league_key="VB_ITA_M_01",season_id=1,source_id=1,
            competition_external_id="italy-superlega",season_external_id="native-season",
            batches=[{"document":{"sport":"volleyball","date":r["date"],"matches":[r]},
                      "match_ids":[r["id"]]} for r in rows],dry_run=dry)
    def test_dry_run_and_repeat(self):
        report=self.run_batch()
        self.assertEqual(report["selected"],2)
        self.assertEqual(report["setScoresAddedOrPlanned"],6)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)
        report=self.run_batch(False)
        self.assertEqual(report["updatedOrPlanned"],2)
        self.assertEqual(self.run_batch(False)["setScoresAddedOrPlanned"],0)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],2)
    def test_rollback_after_first_write(self):
        # The older board passes first; a conflicting existing result in the
        # later board must roll back even the first already-applied result.
        c=self.conn
        c.execute("UPDATE vb2_matches SET status='completed',home_sets=0,away_sets=3 WHERE id=1")
        c.commit()
        with self.assertRaises(ValueError):self.run_batch(False)
        self.assertEqual(c.execute("SELECT status FROM vb2_matches WHERE id=2").fetchone()[0],"scheduled")
        self.assertEqual(c.execute("SELECT count(*) FROM vb2_set_scores").fetchone()[0],0)
        self.assertEqual(c.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)
    def test_duplicate_and_unreviewed(self):
        for rows in ([self.row,self.row],[self.row,{**self.second,"id":"scores24-volleyball-999"}]):
            with self.assertRaises(ValueError):self.run_batch(False,rows)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)

if __name__=="__main__":unittest.main()
