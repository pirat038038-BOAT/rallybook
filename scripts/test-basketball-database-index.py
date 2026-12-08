"""Offline SQLite index regression tests using synthetic fixtures."""
import pathlib
import runpy
import sqlite3
import tempfile
import unittest
from collections import Counter
from contextlib import closing

BUILD=runpy.run_path(str(pathlib.Path(__file__).with_name("build-basketball-database.py")))["build"]

def classify(rows, day):
    c=Counter()
    for row in rows:
        if row.get("status")!="completed": continue
        reason=("identity_review" if not row.get("id") or row.get("date")!=day
                else "complete" if row.get("halfScores") else "missing_halves")
        c[reason]+=1
    return {"completedRows":sum(c.values()),"completeRows":c["complete"],"counts":dict(c)}

def row(day,mid,league,halves=None):
    return dict(id=mid,date=day,competition=league,country="Test",gender="men",
                a="A",b="B",status="completed",score=[80,75],halfScores=halves)

QUERY=runpy.run_path(str(pathlib.Path(__file__).with_name("query-basketball-team-form.py")))["query"]

class IndexTests(unittest.TestCase):
    def test_explicit_season_scope(self):
        day="2026-12-06"
        def game(mid,year,hour):
            source="https://www.espn.com/nba/game/_/gameId/"+mid
            r=row(day,"espn-basketball-"+mid,"NBA")
            r.update(provider="ESPN",source=source,checkedAt=day+"T23:00:00Z",
                     aId="1",bId="2",winner=1,start=day+"T"+hour+":00:00Z",
                     sourceContexts=[{"provider":"ESPN","leagueSlug":"nba",
                      "feed":"basketball/nba","seasonYear":year,
                      "tableKey":"ESPN|basketball/nba|"+str(year),
                      "teamIds":["1","2"],"source":source}])
            return r
        first=game("100",2027,"01")
        second=game("101",2026,"02")
        unbound=game("102",2027,"03")
        unbound["sourceContexts"][0]["teamIds"]=["2","1"]
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);out=root/"index.sqlite"
            BUILD(root/"dist",out,day,day,reader=lambda p,d:({"matches":[first,second,unbound]},"ok"),classify=classify)
            with closing(sqlite3.connect(out)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM match_season").fetchone()[0],2)
                self.assertEqual(db.execute("SELECT played,wins,losses FROM observed_season_results WHERE season_year=2027 AND team='A'").fetchone(),(1,1,0))
                self.assertEqual(db.execute("SELECT played,wins,losses FROM observed_season_results WHERE season_year=2027 AND team='B'").fetchone(),(1,0,1))
            result=QUERY(out,"A","NBA","Test","men",day+"T09:00:00Z",None,"basketball/nba",2027)
            self.assertEqual(result["eligibleResults"],1)
            self.assertEqual(result["scope"]["seasonYear"],2027)
            self.assertEqual(QUERY(out,"A","NBA","Test","men",day+"T09:00:00Z")["eligibleResults"],3)
            with self.assertRaises(ValueError):
                QUERY(out,"A","NBA","Test","men",day+"T09:00:00Z",None,"basketball/nba")

    def test_periods_and_scoped_id(self):
        day="2026-12-06"
        proof={"provider":"API-Basketball","source":"https://api-sports.io/sports/basketball",
               "basis":"authorized_exact_fixture","periodBasis":"verified_quarter_sum",
               "overtimeExcluded":True,"checkedAt":day+"T08:00:00Z","sourceMatchId":"123"}
        valid=row(day,"a","League A",[[40,35],[40,40]])
        valid.update(winner=1,start=day+"T01:00:00Z",
                     periodScores=[[20,20,20,20],[15,20,20,20]],
                     halfScoreBasis="verified_quarter_sum",fieldEvidence={"halfScores":proof})
        unknown={**valid,"id":"b","start":day+"T02:00:00Z","fieldEvidence":{}}
        ot={**valid,"id":"c","start":day+"T03:00:00Z","score":[85,82],
            "periodScores":[[20,20,20,20,5],[20,20,20,20,2]],"halfScores":[[40,40],[40,40]]}
        women={**valid,"id":"d","gender":"women"}
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);out=root/"index.sqlite"
            BUILD(root/"dist",out,day,day,reader=lambda p,d:({"matches":[valid,unknown,ot,women]},"ok"),classify=classify)
            result=QUERY(out,"A","League A","Test","men",day+"T09:00:00Z","B")
            other=QUERY(out,"A","League A","Test","women",day+"T09:00:00Z")
            self.assertNotEqual(result["scopedTeamId"],other["scopedTeamId"])
            self.assertEqual(result["eligibleResults"],3)
            q=result["periods"]["5"]["Q1"]
            self.assertEqual((q["sampleSize"],q["windowMatches"],q["avgPointsFor"],q["avgPointsAgainst"]),(2,3,20.0,17.5))
            self.assertEqual(result["periods"]["5"]["OT"]["sampleSize"],1)
            self.assertEqual(result["periods"]["5"]["OT"]["avgPointsFor"],5.0)
            self.assertEqual(result["h2hPeriods"]["5"]["2H"]["sampleSize"],2)
            BUILD(root/"dist",out,day,day,True,reader=lambda p,d:({"matches":[valid,unknown,ot,women]},"ok"),classify=classify)
            self.assertEqual(QUERY(out,"A","League A","Test","men",day+"T09:00:00Z")["scopedTeamId"],result["scopedTeamId"])

    def test_verified_form(self):
        day="2026-12-06"
        def game(mid,hour,**extra):
            r=row(day,mid,"League A")
            r.update(winner=1,start=f"{day}T{hour}:00:00+00:00")
            r.update(extra)
            return r
        rows=[game("win","01"),game("loss","02",score=[60,75],winner=2),
              game("bad","03",winner=2),game("conflict","04",sourceConflicts=["x"]),
              game("future","10"),game("same1","05"),game("same2","05"),
              game("other","06",gender="women"),game("no-time","07",start=None)]
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);out=root/"index.sqlite"
            BUILD(root/"dist",out,day,day,reader=lambda p,d:({"matches":rows},"ok"),classify=classify)
            result=QUERY(out,"A","League A","Test","men",day+"T09:00:00Z","B")
            self.assertEqual(result["eligibleResults"],2)
            self.assertEqual(result["ambiguousTimeRowsExcluded"],2)
            self.assertEqual(result["overall"]["5"],{"requested":5,"sampleSize":2,"wins":1,
                "losses":1,"winPct":50.0,"avgPointsFor":70.0,"avgPointsAgainst":75.0})
            self.assertEqual(result["h2h"]["25"]["sampleSize"],2)
            other=QUERY(out,"B","League A","Test","men",day+"T09:00:00Z")
            self.assertEqual(other["overall"]["5"]["avgPointsFor"],75.0)
            self.assertEqual(other["overall"]["5"]["avgPointsAgainst"],70.0)
            with self.assertRaises(ValueError):
                QUERY(out,"A","League A","Test","men",day+"T09:00:00")

    def test_coverage_duplicate_and_missing_day(self):
        day="2026-12-06"
        rows=[row(day,"a","League A",[[40,40],[35,40]]),
              row(day,"b","League A"),row(day,"dup","League A"),
              row(day,"dup","League B")]
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);out=root/"index.sqlite"
            def read(path,d):
                return ({"matches":rows},"ok") if d==day else ({},"missing")
            result=BUILD(root/"dist",out,day,"2026-12-07",reader=read,classify=classify)
            self.assertEqual((result["measuredDays"],result["indexedRows"],result["completePct"]),(1,2,25.0))
            with closing(sqlite3.connect(out)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM match").fetchone()[0],2)
                self.assertEqual(db.execute("SELECT SUM(completed_count) FROM league_coverage").fetchone()[0],4)
                self.assertEqual(db.execute("SELECT status,complete_pct FROM daily_coverage WHERE day='2026-12-07'").fetchone(),("missing",None))
            with self.assertRaises(ValueError):
                BUILD(root/"dist",out,day,day,True,reader=lambda p,d: ({}, "missing"),classify=classify)
            with closing(sqlite3.connect(out)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM match").fetchone()[0],2)
            with closing(sqlite3.connect(out)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM team_matches").fetchone()[0],4)
                self.assertEqual(db.execute("SELECT appearances FROM team_directory WHERE team='A'").fetchone()[0],2)
                self.assertEqual(db.execute("SELECT fixture_count FROM league_directory WHERE competition='League A'").fetchone()[0],2)
            with self.assertRaisesRegex(ValueError,"previous readable dates"):
                BUILD(root/"dist",out,"2026-12-07","2026-12-07",True,
                      reader=lambda p,d: ({"matches":[]},"ok"),classify=classify)
            rows[1]["halfScores"]=[[40,40],[35,40]]
            result=BUILD(root/"dist",out,day,day,True,reader=read,classify=classify)
            self.assertEqual(result["completePct"],50.0)

    def test_unrelated_database_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);out=root/"other.sqlite"
            with closing(sqlite3.connect(out)) as db:
                db.execute("CREATE TABLE unrelated(x)")
                db.commit()
            with self.assertRaises(ValueError):
                BUILD(root/"dist",out,"2026-12-06","2026-12-06",True,
                      reader=lambda p,d: ({}, "missing"),classify=classify)
            with closing(sqlite3.connect(out)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM unrelated").fetchone()[0],0)

if __name__=="__main__":
    unittest.main()
