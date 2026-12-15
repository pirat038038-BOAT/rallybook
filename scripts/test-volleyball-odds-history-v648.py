"""Synthetic history series regression."""
import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate,bind_reviewed_batch
from volleyball_league_odds_v647 import build
from volleyball_odds_history_v648 import summarize

NOW="2026-12-15T00:00:00Z"
URL="https://example.invalid/odds"
class HistoryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Synthetic','https://example.invalid','owned','Test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,?,?,?,?)",[(1,"A","Italy","M","indoor","club"),(2,"B","Italy","M","indoor","club")])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-15T02:00:00Z','scheduled',NULL,NULL)")
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-01-01T00:00:00Z") for k,e,i in
            [("competition","c",1),("season","s",1),("team","a",1),("team","b",2),("match","m",1)]],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        c.commit()
        c.execute("PRAGMA query_only=ON")
        self.records=[]
        for t,a,b,book,basis in [("22:00",1.5,2.6,"Book A","poll"),("23:00",1.6,2.4,"Book A","poll"),("23:30",1.6,2.4,"Book A","poll"),("23:30",1.8,2.1,"Book B","poll"),("23:30",1.7,2.3,"Book A","other")]:
            binding=dict(id="synthetic-m",provider="Synthetic",aId="a",bId="b",start="2026-12-15T02:00:00Z")
            for side,price in (("A",a),("B",b)):
                self.records.append(dict(matchId=binding["id"],provider=binding["provider"],aId=binding["aId"],bId=binding["bId"],start=binding["start"],dailyBinding=binding,sourceMatchId="m",identityVerified=True,market="moneyline",period="match",unit="winner",line="",phase="prematch",bookmaker=book,source=URL,checkedAt="2026-12-14T"+t+":00Z",selection=side,price=price,observationBasis=basis))
    def report(self,**kw):
        return build(self.conn,NOW,[dict(sport="volleyball",date="2026-12-15",records=self.records)],history=True,**kw)
    def test_history(self):
        before=self.conn.total_changes
        r=self.report()
        self.assertEqual(r["seriesTotal"],3)
        self.assertEqual(r["total"],5)
        h=next(x for x in r["series"] if x["observations"]==3)
        self.assertEqual((h["firstPriceA"],h["lastPriceA"],h["changeA"]),(1.5,1.6,0.1))
        self.assertEqual(h["changes"],1)
        self.assertEqual(h["changeB"],-0.2)
        self.assertEqual(self.report(bookmaker="Book B")["seriesTotal"],1)
        q=self.report(selected_series=h["seriesId"],page_size=1)
        self.assertEqual(q["total"],3)
        self.assertEqual(q["series"][0]["observations"],3)
        self.assertEqual(len(q["rows"]),1)
        self.assertEqual(self.report(source_id=99)["total"],0)
        self.assertEqual(self.report(phase_filter="live")["total"],0)
        single=next(x for x in r["series"] if x["bookmaker"]=="Book B")
        self.assertIsNone(single["changeA"])
        self.assertEqual(self.conn.total_changes,before)
    def test_web(self):
        from unittest.mock import patch
        from datetime import datetime
        from volleyball_web_center_v3 import render
        docs=[dict(sport="volleyball",date="2026-12-15",records=self.records)]
        with patch("volleyball_league_odds_v647.load_archives",return_value=(docs,[],[])),patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/league-odds-history",{"league_key":"VB_ITA_M_01"})
        self.assertIn("250 League Odds History",html)
        self.assertIn("First and last observed prices",html)
        self.assertIn("Book A",html)
        self.assertIn("series=",html)
if __name__=="__main__":unittest.main()
