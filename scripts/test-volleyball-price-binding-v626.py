"""Synthetic archive tests only; no network or provider requests."""
import copy
import runpy
import unittest
from datetime import datetime,timezone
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

if __name__=="__main__":unittest.main()
