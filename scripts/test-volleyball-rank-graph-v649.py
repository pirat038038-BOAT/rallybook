"""V6.49 local chart regression for selected-team orientation and gap handling."""
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch
from volleyball_official_standings_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_rank_graph_v649 import build,svg

NOW="2026-12-15T00:00:00Z"
URL="https://example.invalid/table"
class RankingGraphTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B <&","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,'completed',?,?)",[
            (1,1,2,"2026-12-05T12:00:00Z",3,1),(2,2,1,"2026-12-10T12:00:00Z",3,0),(3,1,2,"2026-12-12T12:00:00Z",3,2)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.execute("INSERT INTO vb6_standing_snapshots VALUES(1,1,1,'overall','regular','all','2026-12-02T00:00:00Z','2026-12-02T01:00:00Z',?)",(URL,))
        c.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",[(1,1,8,4,2,2,8,8,6),(1,2,3,4,3,1,10,5,9)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_graph(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,league_key="VB_ITA_M_01",season="2026/27",team_id=1,window=5)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["plottedMatches"],3)
        self.assertEqual(r["rankPairs"],2)
        self.assertEqual([x["id"] for x in r["rows"]],[1,2,3])
        self.assertEqual([x["rankDifference"] for x in r["rows"]],[-5,-5,None])
        self.assertEqual([x["result"] for x in r["rows"]],["W","L","W"])
        self.assertEqual(r["rows"][1]["side"],"away")
        self.assertEqual(r["rows"][1]["ownRank"],8)
        s=svg(r["rows"])
        self.assertIn('aria-label="Historical ranking dual axis chart"',s)
        self.assertEqual(s.count("<circle "),4)
        self.assertEqual(s.count('stroke="#1d4ed8"'),1)
        self.assertEqual(s.count('stroke="#ea580c"'),1)
        self.assertIn('fill="#dc2626"',s)
        self.assertIn('fill="#2563eb"',s)
        # A missing rank or change of phase must break both lines.
        changed=[r["rows"][0],dict(r["rows"][1],phase="playoff"),r["rows"][2]]
        self.assertNotIn('stroke="#1d4ed8"',svg(changed))
        gap=[r["rows"][0],r["rows"][2],r["rows"][1]]
        self.assertNotIn('stroke="#ea580c"',svg(gap))
        self.assertEqual(self.conn.total_changes,before)
    def test_web(self):
        from volleyball_web_center_v3 import render
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/ranking-graph",{"league_key":"VB_ITA_M_01","season":"2026/27","team_id":"1","window":"5"})
        self.assertIn("250 League Ranking Graph",html)
        self.assertIn("Dual-axis historical ranking",html)
        self.assertIn("<svg",html)
        self.assertIn("B &lt;&amp;",html)
        self.assertIn("Match rank evidence",html)
    def test_local_web_export_v668(self):
        from volleyball_rank_web_export_v668 import export
        before=self.conn.total_changes
        d=export(self.conn,NOW,league_key="VB_ITA_M_01",season="2026/27",team_id=1)
        self.assertEqual(d["schema"],"rallybook.volleyball.rank.local.v1")
        self.assertEqual(d["storedMatches"],3)
        self.assertEqual([r["id"] for r in d["rows"]],[1,2,3])
        self.assertEqual([r["rankDifference"] for r in d["rows"]],[-5,-5,None])
        self.assertEqual(d["rows"][1]["side"],"away")
        self.assertEqual(d["rows"][0]["startUtc"],"2026-12-05T12:00:00+00:00")
        self.assertIsNone(d["rows"][2]["snapshotId"])
        self.assertEqual(self.conn.total_changes,before)
        with self.assertRaises(ValueError):
            export(self.conn,NOW,league_key="VB_ITA_M_01",season="2026/27",team_id=999)
    def test_invalid(self):
        with self.assertRaises(ValueError):build(self.conn,NOW,league_key="",season="2026/27",team_id=1)
        with self.assertRaises(ValueError):build(self.conn,NOW,league_key="VB_ITA_M_01",season="2026/27",team_id=1,window=6)
        self.assertIn("No stored matches",svg([]))
if __name__=="__main__":unittest.main()
