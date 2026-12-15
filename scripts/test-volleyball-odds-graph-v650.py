"""V6.50 historical price alignment and missing-data regression."""
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch
from volleyball_official_standings_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_odds_graph_v650 import build,svg

NOW="2026-12-15T00:00:00Z"
URL="https://example.invalid/odds"
class OddsGraphTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,'completed',?,?)",[
            (1,1,2,"2026-12-05T12:00:00Z",3,1),(2,2,1,"2026-12-10T12:00:00Z",3,0),(3,1,2,"2026-12-12T12:00:00Z",3,2)])
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-01-01T00:00:00Z")
            for k,e,i in [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m1",1),("match","m2",2),("match","m3",3)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.execute("INSERT INTO vb6_standing_snapshots VALUES(1,1,1,'overall','regular','all','2026-12-02T00:00:00Z','2026-12-02T01:00:00Z',?)",(URL,))
        c.executemany("INSERT INTO vb6_standing_entries VALUES(?,?,?,?,?,?,?,?,?)",[(1,1,8,4,2,2,8,8,6),(1,2,3,4,3,1,10,5,9)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
        self.docs={}
        for mid,day,home,away in [(1,"2026-12-05","a","b"),(2,"2026-12-10","b","a")]:
            records=[]
            binding=dict(id="synthetic-"+str(mid),provider="Synthetic",aId=home,bId=away,start=day+"T12:00:00Z")
            for t,a,b in [("09:00",1.5,2.5),("11:00",1.7,2.2),("13:00",1.1,5.0)]:
                for side,p in (("A",a),("B",b)):
                    records.append(dict(matchId=binding["id"],provider="Synthetic",aId=home,bId=away,start=binding["start"],dailyBinding=binding,
                        sourceMatchId="m"+str(mid),identityVerified=True,market="moneyline",period="match",unit="winner",line="",phase="prematch",
                        bookmaker="Book A",source=URL,checkedAt=day+"T"+t+":00Z",selection=side,price=p))
            self.docs[day]=dict(sport="volleyball",date=day,records=records)
    def loader(self,day,days):
        return ([self.docs[day]],[],[]) if day in self.docs else ([],[day],[])
    def report(self):
        with patch("volleyball_odds_graph_v650.load_archives",side_effect=self.loader):
            return build(self.conn,NOW,league_key="VB_ITA_M_01",season="2026/27",team_id=1,odds_source_id=1,bookmaker="Book A",window=5)
    def test_alignment(self):
        before=self.conn.total_changes
        r=self.report()
        self.assertEqual(r["pricePairs"],2)
        self.assertEqual([v["ownPrice"] for v in r["rows"]],[1.7,2.2,None])
        self.assertEqual([v["opponentPrice"] for v in r["rows"]],[2.2,1.7,None])
        self.assertEqual(r["rows"][2]["oddsState"],"archive_missing")
        self.assertEqual(r["missingArchiveDays"],["2026-12-12"])
        self.assertEqual(r["rows"][0]["priceObservedAt"],"2026-12-05T11:00:00+00:00")
        html=svg(r["rows"])
        self.assertIn("Historical ranking dual axis chart",html)
        self.assertIn("Historical prematch odds aligned chart",html)
        self.assertEqual(html.count('stroke-dasharray="6 4"'),2)
        self.assertEqual(self.conn.total_changes,before)
    def test_ambiguous_series(self):
        self.docs["2026-12-05"]["records"]+= [dict(q,observationBasis="different") for q in self.docs["2026-12-05"]["records"]]
        r=self.report()
        self.assertEqual(r["rows"][0]["oddsState"],"ambiguous_series")
        self.assertIsNone(r["rows"][0]["ownPrice"])
        self.assertNotIn('stroke-dasharray="6 4"',svg(r["rows"]))
    def test_web(self):
        from volleyball_web_center_v3 import render
        with patch("volleyball_odds_graph_v650.load_archives",side_effect=self.loader),patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/odds-graph",{"league_key":"VB_ITA_M_01","season":"2026/27","team_id":"1","window":"5","odds_source_id":"1","bookmaker":"Book A"})
        self.assertIn("250 League Ranking &amp; Odds Graph",html)
        self.assertIn("Available odds pairs",html)
        self.assertIn("Historical prematch odds aligned chart",html)
        self.assertIn("archive_missing",html)
if __name__=="__main__":unittest.main()
