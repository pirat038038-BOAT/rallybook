"""Synthetic V6.47 exact canonical odds binding tests."""
import sqlite3
import unittest
from volleyball_source_integration_v2 import migrate,bind_reviewed_batch
from volleyball_league_odds_v647 import build
NOW="2026-12-15T00:00:00Z"
URL="https://example.invalid/odds"
class LeagueOddsTest(unittest.TestCase):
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
    def quote(self,side,price,**extra):
        b=dict(id="synthetic-m",provider="Synthetic",aId="b",bId="a",start="2026-12-15T02:00:00Z")
        return dict(matchId=b["id"],provider=b["provider"],aId=b["aId"],bId=b["bId"],start=b["start"],
            dailyBinding=b,sourceMatchId="m",identityVerified=True,market="moneyline",period="match",unit="winner",line="",
            phase="prematch",bookmaker="Test Book",source=URL,checkedAt="2026-12-14T23:30:00Z",selection=side,price=price)|extra
    def run_report(self,records,**kwargs):
        return build(self.conn,NOW,[dict(sport="volleyball",date="2026-12-15",records=records)],**kwargs)
    def test_reversed_pair(self):
        before=self.conn.total_changes
        r=self.run_report([self.quote("A",2.25),self.quote("B",1.65)])
        self.assertEqual(r["targetCompetitions"],250)
        self.assertEqual(r["matchesWithPairs"],1)
        self.assertEqual(r["freshMatches"],1)
        self.assertEqual((r["rows"][0]["priceA"],r["rows"][0]["priceB"]),(1.65,2.25))
        self.assertEqual(r["rows"][0]["key"],"VB_ITA_M_01")
        self.assertEqual(self.conn.total_changes,before)
    def test_guards(self):
        a,b=self.quote("A",2.25),self.quote("B",1.65)
        for change in [dict(provider="Other"),dict(identityVerified=False),dict(sourceMatchId="unknown"),dict(bookmaker="Other"),dict(checkedAt="2026-12-15T01:00:00Z"),dict(phase="opening"),dict(dailyBinding=None)]:
            with self.subTest(change=change):
                self.assertEqual(self.run_report([a,b|change])["total"],0)
        r=self.run_report([a,b,a|dict(price=3)])
        self.assertEqual(r["rejections"]["conflicting_pair"],1)
        self.assertEqual(r["total"],0)
        self.assertEqual(self.run_report([a,b],gender="W")["total"],0)
    def test_stale_and_no_archive(self):
        r=self.run_report([self.quote("A",2,checkedAt="2026-12-14T22:00:00Z"),self.quote("B",1.7,checkedAt="2026-12-14T22:00:00Z")])
        self.assertEqual(r["total"],1)
        self.assertEqual(r["freshMatches"],0)
        self.assertEqual(build(self.conn,NOW,[])["missingArchiveDays"],["2026-12-15"])
        with sqlite3.connect(":memory:") as c:self.assertEqual(build(c,NOW,[])["state"],"schema_missing")
    def test_web(self):
        from unittest.mock import patch
        from datetime import datetime
        from volleyball_web_center_v3 import render
        docs=[dict(sport="volleyball",date="2026-12-15",records=[self.quote("A",2.25),self.quote("B",1.65)])]
        with patch("volleyball_league_odds_v647.load_archives",return_value=(docs,[],[])),patch("volleyball_web_center_v3.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NOW.replace("Z","+00:00"))
            html=render(self.conn,"/league-odds",{"league_key":"VB_ITA_M_01"})
        self.assertIn("250 League Odds",html)
        self.assertIn("1.65",html)
        self.assertIn("2.25",html)
if __name__=="__main__":unittest.main()
