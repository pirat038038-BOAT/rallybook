"""Synthetic archive tests only; no network or provider requests."""
import copy
import runpy
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parent
archive=runpy.run_path(str(ROOT/"build-odds-history.py"))
sync=runpy.run_path(str(ROOT/"sync-volleyball-daily-odds.py"))
audit=runpy.run_path(str(ROOT/"volleyball-column-audit.py"))
NOW=datetime(2026,12,14,5,tzinfo=timezone.utc)

class PriceBindingTest(unittest.TestCase):
    def setUp(self):
        self.row=dict(id="scores24-volleyball-123",provider="Scores24",a="Team A",b="Team B",aId="1",bId="2",
            date="2026-12-14",start="2026-12-14T10:00:00+00:00",status="scheduled")
        self.binding={k:self.row[k] for k in ("id","aId","bId","start","provider")}
        self.quote=dict(market="match_winner",period="match",phase="prematch",provider="Scores24",
            source="https://example.invalid/event",checkedAt="2026-12-14T04:30:00+00:00",
            sourceMatchId="123",identityVerified=True,rowBinding=self.binding,sameBookmaker=True,
            sides=[dict(bookmaker="Example",price=1.5),dict(bookmaker="Example",price=2.5)])
        self.row.update(prices=[1.5,2.5],priceInfo=self.quote)
        self.records=[dict(matchId=self.row["id"],a=self.row["a"],b=self.row["b"],market="moneyline",
            period="match",unit="winner",line="",bookmaker="Example",selection=side,price=price,
            checkedAt=self.quote["checkedAt"],phase="prematch",source=self.quote["source"],provider="Scores24",
            **archive["volleyball_archive_evidence"](self.row,self.quote)) for side,price in (("A",1.5),("B",2.5))]

    def test_original_quote_and_binding_retained(self):
        proof=archive["volleyball_archive_evidence"](self.row,self.quote)
        self.assertEqual(proof["dailyBinding"],self.binding)
        self.assertEqual(proof["sourceMatchId"],"123")
        self.assertEqual(proof["start"],self.row["start"])
        prior={**self.quote,"checkedAt":"2026-12-14T04:00:00+00:00"}
        row={**self.row,"priceQuotes":[prior]}
        self.assertEqual(archive["volleyball_archive_quotes"](row,NOW,audit["fresh_pair"]),[prior,self.quote])
        projected={**self.quote,"observationBasis":"archive_verified_pair"}
        self.assertEqual(archive["volleyball_archive_quotes"]({**row,"priceQuotes":[projected],"priceInfo":projected},NOW,audit["fresh_pair"]),[])
        invalid={**self.quote,"rowBinding":{**self.binding,"aId":"9"}}
        self.assertFalse(archive["volleyball_archive_evidence"](self.row,invalid)["identityVerified"])

    def test_no_mixed_binding_or_changed_kickoff(self):
        p=sync["pairs"]([self.row],self.records,NOW)[self.row["id"]]
        self.assertEqual(p["archiveBindingBasis"],"explicit_daily_binding")
        legacy=copy.deepcopy(self.records[1])
        for k in ("dailyBinding","aId","bId","start"):legacy.pop(k)
        self.assertEqual(sync["pairs"]([self.row],[self.records[0],legacy],NOW),{})
        changed={**self.row,"start":"2026-12-14T11:00:00+00:00"}
        self.assertEqual(sync["pairs"]([changed],self.records,NOW),{})
        conflict=[{**r,"identityVerified":False} for r in self.records]
        self.assertEqual(sync["pairs"]([self.row],conflict,NOW),{})
        legacy_pair=[{k:v for k,v in r.items() if k not in ("dailyBinding","aId","bId","start")} for r in self.records]
        self.assertEqual(sync["pairs"]([self.row],legacy_pair,NOW)[self.row["id"]]["archiveBindingBasis"],"legacy_ordered_names")

    def test_freshness_monitor_bands_and_groups(self):
        from volleyball_coverage_target_v412 import build
        reports=runpy.run_path(str(ROOT/"volleyball-all-column-recovery.py"))
        rows=[]
        for i,age in enumerate((0,900,1800,3600,3601,-1)):
            r=copy.deepcopy(self.row)
            r.update(id="fixture-"+str(i),country="Italy",competition="League",gender="men",time="17:00")
            r["priceInfo"]["rowBinding"]["id"]=r["id"]
            r["priceInfo"]["checkedAt"]=(NOW-timedelta(seconds=age)).isoformat()
            rows.append(r)
        missing={**self.row,"id":"no-price","country":"Japan","competition":"League","priceInfo":None,"prices":None}
        rows.append(missing)
        unnamed=copy.deepcopy(rows[0]);unnamed["id"]="unnamed";unnamed["priceInfo"]["rowBinding"]["id"]="unnamed"
        unnamed["priceInfo"]["bookmakerStatus"]="not_disclosed"
        rows.append(unnamed)
        completed={**rows[0],"id":"completed","status":"completed"}
        doc={"sport":"volleyball","date":"2026-12-14","matches":rows+[completed]}
        original=copy.deepcopy(doc)
        result=audit["audit"](doc,{},NOW)
        monitor=result["freshPriceMonitor"]
        self.assertEqual(doc,original)
        self.assertEqual((monitor["applicable"],monitor["fresh"],monitor["missing"]),(8,4,4))
        self.assertEqual(monitor["additionalNeeded"],4)
        self.assertEqual(monitor["reasons"],{"bookmaker_not_disclosed":1,"expired_quote":1,
            "fresh":4,"invalid_observation_time":1,"no_selected_quote":1})
        self.assertEqual(monitor["ageBands"]["over_60_minutes"],1)
        self.assertEqual(monitor["ageBands"]["future_timestamp"],1)
        self.assertEqual(monitor["byQuoteProvider"][0]["quoteProvider"],"Scores24")
        self.assertEqual(sum(r["applicable"] for r in monitor["byCompetition"]),8)
        self.assertEqual(result["columns"]["freshPrice"]["available"],monitor["fresh"])
        self.assertEqual(len(monitor["reviewWorklist"]),4)
        entry={"audit":result,"recovered":{},"formStatus":"ok","archiveStatus":"ok"}
        report=reports["report"]({"2026-12-14":entry},NOW)
        current=build(report,NOW)["days"]["2026-12-14"]["freshPriceMonitor"]
        self.assertEqual(current["state"],"below_target")
        self.assertTrue(current["reportFresh"])
        stale=build(report,NOW+timedelta(seconds=3601))["days"]["2026-12-14"]["freshPriceMonitor"]
        self.assertEqual(stale["state"],"stale_report")
        self.assertFalse(stale["reportFresh"])

if __name__=="__main__":unittest.main()
