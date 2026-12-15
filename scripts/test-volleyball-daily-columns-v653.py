"""V6.53 full-day coverage and strict as-of enrichment regression."""
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch
from volleyball_official_standings_v6 import migrate
from volleyball_historical_results_v6 import migrate as results
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_daily_columns_v653 import build
NOW="2026-12-15T04:00:00Z"
URL="https://example.invalid/day"
class DailyColumnsTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c);results(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,?,?,?,?,?,?,?)",[
            (1,1,1,2,"2026-12-15T00:00:00Z","completed",3,0),
            (2,1,2,1,"2026-12-15T12:00:00Z","scheduled",None,None)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-01-01T00:00:00Z") for k,e,i in
            [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2)]],reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        for i,eff,obs,ar,br in [(1,"2026-12-12T00:00:00Z","2026-12-12T01:00:00Z",8,3),(2,"2026-12-14T00:00:00Z","2026-12-14T01:00:00Z",6,4),(3,"2026-12-15T01:00:00Z","2026-12-15T02:00:00Z",2,7)]:
            c.execute("INSERT INTO vb6_standing_snapshots VALUES(?,1,1,'overall','regular','all',?,?,?)",(i,eff,obs,URL))
            c.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",[(i,1,ar,4,2,2,8,8,6),(i,2,br,4,3,1,10,5,9)])
        c.execute("INSERT INTO vb2_result_observations VALUES(1,1,'2026-12-15T02:00:00Z',?,3,0)",(URL,))
        c.executemany("INSERT INTO vb6_set_score_observations VALUES(?,?,?,?,?,?,?)",[(1,1,"2026-12-15T02:00:00Z",URL,n,25,20) for n in (1,2,3)])
        c.commit();c.execute("PRAGMA query_only=ON")
    def test_full_coverage(self):
        before=self.conn.total_changes
        r=build(self.conn,NOW,league_key="VB_ITA_M_01",page_size=1)
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["total"],2)
        self.assertEqual(len(r["rows"]),1)
        a=r["rows"][0]
        self.assertEqual((a["rankA"],a["rankB"],a["previousRankA"],a["rankDifference"]),(6,4,8,-2))
        self.assertEqual((a["score"],a["set3"],a["set4"]),("3:0","25:20",None))
        c={v["column"]:v for v in r["coverage"]}
        self.assertEqual(c["rankA"]["available"],2)
        self.assertEqual(c["score"]["applicableStored"],1)
        self.assertEqual(c["set4"]["applicableStored"],0)
        self.assertEqual(c["priceA"]["additionalTo90"],2)
        b=build(self.conn,NOW,league_key="VB_ITA_M_01",page_size=1,page=2)["rows"][0]
        self.assertEqual((b["rankA"],b["rankB"]),(7,2))
        self.assertEqual(b["formA"],"0W / 1L (1)")
        self.assertIsNone(b["score"])
        self.assertEqual(r["leagues"][0]["lastTime"],"19:00")
        self.assertEqual(self.conn.total_changes,before)
    def test_odds(self):
        binding=dict(id="synthetic-m2",provider="Synthetic",aId="b",bId="a",start="2026-12-15T12:00:00Z")
        records=[dict(matchId=binding["id"],provider="Synthetic",aId="b",bId="a",start=binding["start"],dailyBinding=binding,sourceMatchId="m2",identityVerified=True,market="moneyline",period="match",unit="winner",line="",phase="prematch",bookmaker="Book A",source=URL,checkedAt="2026-12-15T03:30:00Z",selection=s,price=p) for s,p in (("A",1.8),("B",2.1))]
        with patch("volleyball_daily_columns_v653.load_archives",return_value=([dict(sport="volleyball",date="2026-12-15",records=records)],[],[])):
            r=build(self.conn,NOW,league_key="VB_ITA_M_01",odds_source_id=1,bookmaker="Book A")
        self.assertEqual(r["rows"][1]["priceA"],1.8)
        self.assertTrue(r["rows"][1]["oddsFresh"])
        self.assertEqual(next(v for v in r["coverage"] if v["column"]=="priceA")["available"],1)
    def test_web(self):
        from volleyball_web_center_v3 import render
        with patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/daily-columns",{"league_key":"VB_ITA_M_01","day":"2026-12-15"})
        self.assertIn("250 League Daily Columns",html)
        self.assertIn("all selected matches",html)
        self.assertIn("25:20",html)
if __name__=="__main__":unittest.main()
