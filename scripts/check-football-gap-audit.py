import copy
import datetime as dt
import runpy
import unittest
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name("football-gap-audit.py")))["audit"]

def fixture(ident="espn-football-1", **changes):
    row = dict(id=ident, provider="ESPN", a="Alpha", b="Beta",
               competition="Test League", start="2026-12-08T12:00:00+00:00",
               date="2026-12-08", time="19:00", country="England",
               countryBasis="league", gender="men", discipline="teams", round="1")
    row.update(changes)
    return row

class AuditTests(unittest.TestCase):
    def test_counts_and_gaps(self):
        rows = [fixture(), fixture("scores-football-2", provider="Scores24", round=""),
                fixture(), fixture("espn-football-3", a="TBD"),
                fixture("espn-football-4", start="invalid"), {"id":"tennis-1"}, None]
        before = copy.deepcopy(rows)
        report = audit(rows)
        self.assertEqual(report["eligibleRows"], 2)
        self.assertEqual(report["duplicateRows"], 1)
        self.assertEqual(report["pendingRows"], 1)
        self.assertEqual(report["invalidRows"], 2)
        self.assertEqual(report["excludedRows"], 1)
        self.assertEqual(report["gaps"][0]["fields"], ["round"])
        self.assertEqual(rows, before)
    def test_empty_and_invalid_container(self):
        self.assertEqual(audit([])["eligibleRows"], 0)
        with self.assertRaises(ValueError):
            audit({})
    def test_wrong_timezone_display(self):
        report = audit([fixture(time="12:00", countryBasis="unknown")])
        self.assertEqual(report["gaps"][0]["fields"], ["time", "country"])

    def test_verified_type(self):
        fill=runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))["recover_verified_competition_type"]
        row=fixture("beta-football-1",provider="Betapilive",country="Germany",competition="Germany. Bundesliga",gender="",discipline="",source="https://example.org/fixture",checkedAt="2026-12-08T08:00:00+00:00")
        self.assertEqual(fill(row),2)
        self.assertEqual((row["gender"],row["discipline"]),("men","teams"))
        for change in ({"competition":"Unknown League"},{"a":"Alpha Women"},{"countryBasis":"venue"}):
            candidate=fixture("beta-football-2",provider="Betapilive",country="Germany",competition="Germany. Bundesliga",gender="",discipline="",source="https://example.org/fixture",checkedAt="2026-12-08T08:00:00+00:00")
            candidate.update(change)
            self.assertEqual(fill(candidate),1)
            self.assertEqual(candidate["gender"],"")
        self.assertEqual(fill(fixture(gender="",discipline="")),0)

class StoredColumnAuditTests(unittest.TestCase):
    def setUp(self):
        self.measure=runpy.run_path(str(Path(__file__).with_name("football-column-audit.py")))["measure"]
        self.now=dt.datetime.fromisoformat("2026-12-08T20:00:00+07:00")
        self.day="2026-12-08"

    def test_malformed_nested_evidence_does_not_erase_denominator(self):
        row=fixture(status="completed", score=[0,0], winner=True,
                    matchMetadata="bad", standings=[{"views":42},{}],
                    priceInfo="bad", prices=42, doubleChanceQuote={"prices":[]},
                    asianHandicapQuote="bad", goalsTotalQuote=[1],
                    source="https://example.org/", checkedAt="2026-12-09T00:00:00+07:00")
        forms={row["id"]:{"ids":[None,None],"start":row["start"],"records":[[1,2,3],[2,1,3]]}}
        rows=[row, {"id":[]}, fixture("duplicate"), fixture("duplicate"), None]
        before=copy.deepcopy(rows)
        report=self.measure(rows,forms,self.day,self.now)
        self.assertEqual(report["inputRows"],5)
        self.assertEqual(report["evaluatedRows"],1)
        self.assertEqual(report["excluded"]["invalid_or_duplicate"],4)
        for col in ("winner","source","archiveFormA","priceA","doubleChanceQuote","verifiedFirstHalf"):
            self.assertEqual(report["columns"][col]["eligible"],1)
            self.assertEqual(report["columns"][col]["available"],0)
        self.assertEqual(report["columns"]["score"]["available"],1)
        self.assertEqual(rows,before)

    def test_valid_bound_form_and_explicit_cup_winner(self):
        row=fixture(status="completed",score=[1,1],winner=1,aId="a1",bId="b2")
        form={"ids":["a1","b2"],"start":row["start"],"records":[[1,2,3],[2,1,3]]}
        report=self.measure([row],{row["id"]:form},self.day,self.now)
        self.assertEqual(report["columns"]["winner"]["available"],1)
        self.assertEqual(report["columns"]["archiveFormA"]["available"],1)
        form["ids"]=["b2","a1"]
        self.assertEqual(self.measure([row],{row["id"]:form},self.day,self.now)["columns"]["archiveFormA"]["available"],0)

    def test_provider_breakdown_and_recent_price_denominators(self):
        recent={"checkedAt":"2026-12-08T19:30:00+07:00","draw":3.1}
        rows=[fixture(status="live",prices=[2,3],priceInfo=recent),
              fixture("scores-football-2",provider="Scores24",status="scheduled",prices=[2,3],priceInfo={**recent,"phase":"open"}),
              fixture("scores-football-3",provider="Scores24",status="completed",prices=[2,3],priceInfo=recent),
              fixture("scores-football-4",provider="Scores24",status="cancelled")]
        report=self.measure(rows,{},self.day,self.now)
        self.assertEqual(report["columns"]["priceA"]["available"],3)
        self.assertEqual(report["columns"]["priceARecentlyChecked"]["eligible"],2)
        self.assertEqual(report["columns"]["priceARecentlyChecked"]["available"],1)
        self.assertEqual(report["byFixtureProvider"]["ESPN"]["rows"],1)
        self.assertEqual(report["byFixtureProvider"]["Scores24"]["rows"],3)
        for key,col in report["columns"].items():
            for metric in ("eligible","available","missing"):
                self.assertEqual(col[metric],sum(p["columns"].get(key,{}).get(metric,0) for p in report["byFixtureProvider"].values()))
        for checked in ("2026-12-08T20:01:00+07:00","2026-12-08T18:59:00+07:00","invalid"):
            r=fixture(status="live",prices=[2,3],priceInfo={**recent,"checkedAt":checked})
            self.assertEqual(self.measure([r],{},self.day,self.now)["columns"]["priceARecentlyChecked"]["available"],0)

    def test_type_recovery_preview_is_read_only_and_unique(self):
        preview=runpy.run_path(str(Path(__file__).with_name("football-column-audit.py")))["type_recovery_preview"]
        row=fixture("beta-football-1",provider="Betapilive",country="Germany",competition="Germany. Bundesliga",gender="",discipline="",source="https://example.org/fixture",checkedAt="2026-12-08T08:00:00+00:00")
        duplicate={**row,"id":"beta-football-2"}
        rows=[row,duplicate,copy.deepcopy(duplicate)]
        before=copy.deepcopy(rows)
        result=preview(rows)
        self.assertEqual(result["byFixtureProvider"]["Betapilive"],{"rows":1,"genderRecovered":1,"disciplineRecovered":1})
        self.assertEqual(result["apiRequests"],0)
        self.assertEqual(rows,before)

    def test_round_preview_exact_identity_and_freshness(self):
        preview=runpy.run_path(str(Path(__file__).with_name("football-column-audit.py")))["round_recovery_preview"]
        row=fixture(round="",sourceContexts=[{"provider":"ESPN","feed":"soccer/eng.1"}])
        q=dict(sourceMatchId=1,date=self.day,start=row["start"],a=row["a"],b=row["b"],competitionCode="PL",round="Matchweek 15",source="https://www.football-data.org/",checkedAt="2026-12-08T19:00:00+07:00")
        doc=dict(provider="Football-Data.org",enabled=True,checkedAt=q["checkedAt"],dateFrom=self.day,dateTo=self.day,matches=[q])
        before=copy.deepcopy([row,doc])
        report=preview([row],doc,self.day,self.now)
        self.assertEqual(report["recoverableRounds"],1)
        self.assertEqual(report["exactCandidates"],1)
        self.assertEqual([row,doc],before)
        for change in ({"round":None},{"round":"TBD"},{"a":"Beta","b":"Alpha"},{"competitionCode":"ELC"},{"checkedAt":"2026-12-06T19:00:00+07:00"}):
            self.assertEqual(preview([row],{**doc,"matches":[{**q,**change}]},self.day,self.now)["recoverableRounds"],0)
        self.assertEqual(preview([row],{**doc,"matches":[q,{**q,"sourceMatchId":2}]},self.day,self.now)["recoverableRounds"],0)
        self.assertEqual(preview([row],{**doc,"matches":[q,copy.deepcopy(q)]},self.day,self.now)["recoverableRounds"],0)
        self.assertEqual(preview([row],{**doc,"enabled":False},self.day,self.now)["status"],"unavailable_or_stale")
        self.assertEqual(preview([{**row,"gender":"women"}],doc,self.day,self.now)["recoverableRounds"],0)

    def test_invalid_container_and_naive_clock(self):
        with self.assertRaises(ValueError):
            self.measure({}, {}, self.day, self.now)
        with self.assertRaises(ValueError):
            self.measure([], {}, self.day, self.now.replace(tzinfo=None))


if __name__ == "__main__":
    unittest.main()
