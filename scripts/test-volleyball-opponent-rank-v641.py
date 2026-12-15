"""Offline V6.41 regression: as-of rank pairing, ambiguity and opponent bands."""
import sqlite3
import unittest
from volleyball_official_standings_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_opponent_rank_v641 import build

NOW="2026-12-15T00:00:00Z"
class OpponentRankTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,?,'completed',?,?)",[
            (1,"2026-12-05T12:00:00Z",3,1),(2,"2026-12-10T12:00:00Z",0,3),
            (3,"2026-12-01T12:00:00Z",3,0),(4,"2026-12-12T12:00:00Z",3,2)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,
            source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2),("match","m3",3)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        # Latest effective date alone is insufficient: late observations cannot leak.
        for snap,phase,eff,obs,r1,r2 in [
            (1,"regular","2026-12-02T00:00:00Z","2026-12-02T01:00:00Z",8,3),
            (2,"regular","2026-12-04T00:00:00Z","2026-12-05T12:00:00Z",2,12),
            (3,"regular","2026-12-08T00:00:00Z","2026-12-11T00:00:00Z",1,21),
            (4,"playoff","2026-12-07T00:00:00Z","2026-12-07T01:00:00Z",1,2)]:
            c.execute("INSERT INTO vb6_standing_snapshots VALUES(?,1,1,'overall',?,'all',?,?,?)",(snap,phase,eff,obs,"https://example.invalid/table"))
            c.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",[(snap,1,r1,4,3,1,10,5,9),(snap,2,r2,4,1,3,5,10,3)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_as_of(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,phase="regular",team_id=1)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["total"],4)
        rows={x["id"]:x for x in r["rows"]}
        self.assertEqual((rows[1]["rankA"],rows[1]["rankB"],rows[1]["rankDifference"]),(8,3,-5))
        self.assertEqual(rows[1]["snapshotId"],1)
        self.assertEqual(rows[2]["snapshotId"],2)
        self.assertEqual(rows[2]["rankB"],12)
        self.assertEqual(rows[3]["rankState"],"no_pre_match_snapshot")
        self.assertEqual(rows[4]["rankState"],"match_identity_review_required")
        self.assertIsNone(rows[4]["rankA"])
        self.assertEqual(r["rankPairsAvailable"],2)
        self.assertEqual(r["rankPairStoredCoveragePct"],50)
        self.assertEqual(r["additionalPairsTo90"],2)
        self.assertEqual(r["opponentBands"],[{"band":"1-5","wins":1,"losses":0,"played":1,"winRatePct":100.0},{"band":"11-20","wins":0,"losses":1,"played":1,"winRatePct":0.0}])
        self.assertIsNone(r["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)
    def test_ambiguous(self):
        r=build(self.conn,NOW)
        rows={x["id"]:x for x in r["rows"]}
        self.assertEqual(rows[2]["rankState"],"ambiguous_table_scope")
        self.assertIsNone(rows[2]["rankB"])
        self.assertEqual(build(self.conn,NOW,phase="regular",page=2,page_size=1)["rows"][0]["id"],2)
    def test_missing_and_invalid(self):
        with sqlite3.connect(":memory:") as c:self.assertEqual(build(c,NOW)["state"],"schema_missing")
        with self.assertRaises(ValueError):build(self.conn,NOW,days=0)
    def test_web(self):
        from volleyball_web_center_v3 import render
        from unittest.mock import patch
        from datetime import datetime
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/opponent-rank",{"country":"Italy","phase":"regular","team_id":"1"})
        self.assertIn("250 League Historical Opponent Ranking",html)
        self.assertIn("rankDifference",html)
        self.assertIn("Opponent rank bands",html)
        self.assertIn("VB_ITA_M_01",html)
if __name__=="__main__":unittest.main()
