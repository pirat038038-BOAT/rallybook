"""Offline regression: today's and tomorrow's volleyball targets are independent."""
import datetime as dt
from pathlib import Path
from runpy import run_path
import unittest
from unittest.mock import patch
from volleyball_coverage_target_v412 import FOCUS_COLUMNS,focus_target

HERE=Path(__file__).resolve().parent
M=run_path(str(HERE/"daily-column-recovery.py"))
P=run_path(str(HERE/"scores24-markets.py"))
TODAY=dt.date(2026,12,16)
NOW=dt.datetime(2026,12,16,5,tzinfo=dt.timezone.utc)
D0,D1,D2=[(TODAY+dt.timedelta(days=i)).isoformat() for i in range(3)]

def row(day,slug):
    return {"id":slug,"date":day,"status":"scheduled","start":day+"T20:00:00+07:00",
            "sourceContexts":[{"provider":"Scores24","leagueSlug":slug,"tableKey":"Scores24|volleyball|"+slug,"teamIds":["1","2"]}]}

def day_record():
    return {"state":"target_met","matches":10,"reportFresh":True,"columns":{
        k:{"applicable":10,"available":9,"state":"target_met","additionalNeeded":0} for k in FOCUS_COLUMNS}}

class FocusTests(unittest.TestCase):
    def test_tomorrow_table_slot_reserved(self):
        rows=[row(D0,"today"),row(D1,"tomorrow"),row(D2,"later")]
        docs={("volleyball",r["date"]):(None,{"matches":[r]}) for r in rows}
        current=M["volleyball_today_priority"](docs,TODAY)
        future=M["volleyball_forward_priority"](docs,TODAY,NOW)
        tomorrow=M["volleyball_forward_priority"](docs,TODAY,NOW,offsets=(1,))
        a,b,c=[r["sourceContexts"][0]["tableKey"] for r in rows]
        self.assertEqual(tomorrow,{b:24})
        jobs=[(k,{"sport":"volleyball"}) for k in (c,b,a)]
        state={"tableChecks":{a:{"checkedAt":"2026-12-16T04:00Z"},b:{"checkedAt":"2026-12-16T04:00Z"}}}
        self.assertEqual([k for k,_ in M["ordered_jobs"](jobs,{c:999},state,current,volleyball_forward=future,volleyball_tomorrow=tomorrow)],[a,b,c])
        self.assertEqual([k for k,_ in M["ordered_jobs"](jobs,{c:999},state,current,volleyball_forward=future)],[a,c,b])

    def test_board_focus_precedes_older_far_gap(self):
        rows=[row(D1,"tomorrow"),row(D2,"later")]
        docs={("volleyball",r["date"]):(None,{"matches":[r]}) for r in rows}
        jobs=[("volleyball",D2),("basketball",D0),("volleyball",D1)]
        state={"oddsChecks":{"volleyball|"+D1:{"attemptedAt":"2026-12-16T04:00Z"}}}
        self.assertEqual(M["volleyball_board_recovery_order"](jobs,docs,TODAY,state,NOW,lambda *args:2),
                         [jobs[2],jobs[1],jobs[0]])

    def test_exact_event_focus_and_no_duplicate_requests(self):
        targets={f"today-{i:02}":[(row(D0,f"today-{i:02}"),{})] for i in range(80)}
        targets.update({slug:[(row(day,slug),{})] for day,slug in ((D1,"tomorrow"),(D2,"later"))})
        order=P["ordered_recovery_slugs"]
        with patch.dict(order.__globals__,{"winner_coverage_gap":lambda *args,**kw:2}):
            result=order(targets,TODAY,{},"volleyball",NOW,volleyball_focus=True)
            self.assertEqual(result[2],"tomorrow")
            self.assertEqual(result[-1],"later")
            self.assertEqual(len(result),len(targets))
            self.assertEqual(set(result),set(targets))
            self.assertEqual(order(targets,TODAY,{},"basketball",NOW,volleyball_focus=True),
                             order(targets,TODAY,{},"basketball",NOW))

    def test_prior_queue_exact_scope_and_cooldown(self):
        native=run_path(str(HERE/"test-volleyball-current-rank-recovery-v671.py"))
        fixture=native["fixture"]();tables=native["cache"]();key=native["KEY"];now=native["NOW"]
        queue=M["volleyball_scores24_focus_prior_queue"]
        def run(rows,cache=None,checks=None,table_data=None):
            return queue({("volleyball",D0):(None,{"matches":rows})},TODAY,
                         tables if table_data is None else table_data,cache or {},checks or {},now)
        self.assertEqual(run([fixture]),[key])
        self.assertEqual(run([fixture],cache={key:{}}),[])
        old={'season':'2025/26','currentSeason':'2026/27','fixtureYears':['2026','2027'],'source':native['URL']+'?season=2025%2F26','checkedAt':'2026-12-16T07:00Z','teams':{'10':[[3,'League']]}}
        self.assertEqual(run([fixture],cache={key:old}),[key])
        full={**old,'teams':{**old['teams'],'20':[[5,'League']]}}
        self.assertEqual(run([fixture],cache={key:full}),[])
        self.assertEqual(run([fixture],cache={key:old},checks={key:{'checkedAt':now.isoformat()}}),[])
        self.assertEqual(run([fixture],checks={key:{"checkedAt":now.isoformat()}}),[])
        self.assertEqual(run([fixture],checks={key:{"checkedAt":(now-dt.timedelta(hours=6)).isoformat()}}),[key])
        self.assertEqual(run([fixture,fixture]),[])
        self.assertEqual(run([dict(fixture,sourceConflicts=True)]),[])
        self.assertEqual(run([dict(fixture,status="completed")]),[])
        self.assertEqual(run([fixture],table_data={}),[])

    def test_independent_column_gate(self):
        days={D0:day_record(),D1:day_record()}
        self.assertEqual(focus_target(days,TODAY)["state"],"target_met")
        days[D1]["columns"]["rankA"].update(available=8,state="below_target",additionalNeeded=1)
        days[D1]["columns"]["rankB"].update(available=10)
        report=focus_target(days,TODAY)
        self.assertEqual(report["state"],"not_verified")
        self.assertEqual(report["days"][D0]["state"],"target_met")
        self.assertEqual(report["days"][D1]["coveragePct"],90)
        self.assertEqual(report["days"][D1]["additionalFieldsTo90"],1)
        self.assertEqual(report["days"][D1]["priority"][0]["column"],"rankA")

    def test_stale_missing_empty_and_unmeasured_not_pass(self):
        for patch_data,expected in (({"reportFresh":False},"stale_report"),({"matches":0},"no_applicable_data"),
                                    ({"columns":{}},"no_applicable_data")):
            report=focus_target({D0:day_record(),D1:{**day_record(),**patch_data}},TODAY)
            self.assertEqual(report["days"][D1]["state"],expected)
            self.assertEqual(report["state"],"not_verified")
        day=day_record();day["columns"].pop("rankA")
        self.assertEqual(focus_target({D0:day_record(),D1:day},TODAY)["days"][D1]["state"],"incomplete_audit")
        self.assertEqual(focus_target({D0:day_record()},TODAY)["days"][D1]["state"],"missing_report")

    def test_not_applicable_is_not_missing(self):
        day=day_record()
        day["columns"]["score"]={"applicable":0,"available":0,"state":"not_applicable","additionalNeeded":0}
        result=focus_target({D0:day_record(),D1:day},TODAY)
        self.assertEqual(result["state"],"target_met")
        self.assertEqual(result["days"][D1]["notApplicableColumns"],1)

if __name__=="__main__":unittest.main()
