"""Offline tests for exact cached season W/L, not a partial form window."""
import copy
from pathlib import Path
from runpy import run_path
import unittest

from volleyball_daily_recovery_v411 import (
    cached_native_record_pair, cached_native_points_pair, recover_points_pair,
    recover_win_loss_pair,
)

HERE=Path(__file__).resolve().parent
RANK=run_path(str(HERE/"test-volleyball-current-rank-recovery-v671.py"))
NOW,KEY,DAY=(RANK[k] for k in ("NOW","KEY","DAY"))
fixture=RANK["fixture"]

def cache():
    tables=RANK["cache"]()
    for row,(w,l) in zip(tables[KEY]["rows"],((0,0),(6,2))):
        row.update(wins=w,losses=l,points=0,unit="points",
                   views={"overall":{"wins":w,"losses":l,"played":w+l,"draws":0,"points":0}})
    return tables

class RecordTests(unittest.TestCase):
    def test_explicit_zero_and_idempotence(self):
        row=fixture();tables=cache();before=copy.deepcopy(tables)
        pair,reason=cached_native_record_pair(row,tables,NOW)
        self.assertEqual(reason,"verified_cached_pair")
        self.assertEqual(recover_win_loss_pair(row,pair,NOW),4)
        self.assertEqual([(s["wins"],s["losses"]) for s in row["standings"]],[(0,0),(6,2)])
        self.assertNotIn("rank",row["standings"][0])
        self.assertNotIn("points",row["standings"][0])
        self.assertEqual(recover_win_loss_pair(row,pair,NOW),0)
        self.assertEqual(tables,before)

    def test_invalid_native_counts_and_scope(self):
        for patch in ({"wins":True},{"wins":-1},{"losses":1.5},{"wins":None},
                      {"unit":"sets"},{"played":9},{"draws":1},
                      {"views":{"overall":{"wins":7}}},{"views":{"overall":{"played":7}}},
                      {"views":{"overall":{"draws":True}}},{"views":{"overall":[]}},
                      {"scope":"Other pool"},{"season":"2025/26"},{"volleyballStanding":False}):
            tables=cache();tables[KEY]["rows"][1].update(patch)
            self.assertIsNone(cached_native_record_pair(fixture(),tables,NOW)[0],patch)

    def test_scope_clock_and_identity(self):
        for patch in ({"season":None},{"gender":"men"},{"sourceConflicts":True},
                      {"kickoffConfirmed":False},{"provider":"Betapilive"},{"aId":"99"}):
            self.assertIsNone(cached_native_record_pair({**fixture(),**patch},cache(),NOW)[0],patch)
        for stamp in ("2026-12-14T07:00Z","2026-12-16T10:00Z","2026-12-16T12:00Z"):
            tables=cache();tables[KEY]["checkedAt"]=stamp
            for s in tables[KEY]["rows"]:s["checkedAt"]=stamp
            self.assertIsNone(cached_native_record_pair(fixture(),tables,NOW)[0],stamp)
        row={**fixture(),"start":"2026-12-16T06:00Z","status":"completed"}
        self.assertIsNone(cached_native_record_pair(row,cache(),NOW)[0])

    def test_duplicate_and_conflicting_existing_evidence(self):
        tables=cache();a=tables[KEY]["rows"][0]
        tables[KEY]["rows"].append(copy.deepcopy(a))
        self.assertIsNotNone(cached_native_record_pair(fixture(),tables,NOW)[0])
        tables[KEY]["rows"][-1].update(wins=1,views={"overall":{"wins":1,"losses":0,"played":1}})
        self.assertEqual(cached_native_record_pair(fixture(),tables,NOW)[1],"ambiguous_native_team_record")
        pair,_=cached_native_record_pair(fixture(),cache(),NOW)
        for patch in ({"wins":1},{"checkedAt":"2026-12-16T06:00Z"},{"basis":"unverified"},
                      {"views":{"overall":{"played":2}}}):
            row=fixture();row["standings"]=[dict(pair[0],**patch),None]
            before=copy.deepcopy(row)
            self.assertEqual(recover_win_loss_pair(row,pair,NOW),0)
            self.assertEqual(row,before)

    def test_partial_fields_and_later_points(self):
        row=fixture();tables=cache();pair,_=cached_native_record_pair(row,tables,NOW)
        row["standings"]=[dict(pair[0],losses=None,rank=2,views={"overall":{"wins":0}}),None]
        self.assertEqual(recover_win_loss_pair(row,pair,NOW),3)
        self.assertEqual(row["standings"][0]["views"]["overall"]["losses"],0)
        points,_=cached_native_points_pair(row,tables,NOW)
        self.assertEqual(recover_points_pair(row,points,NOW),2)
        self.assertEqual(row["standings"][0]["rank"],2)

    def test_driver_same_snapshot_and_no_history_inference(self):
        driver=run_path(str(HERE/"recover-volleyball-daily-v411.py"))["recovery"]
        row=fixture();docs={DAY:{"date":DAY,"sport":"volleyball","matches":[row]}}
        report,*_=driver(docs,[],[],[DAY],NOW,context_tables=cache())
        counts=report[DAY]["recovered"]
        self.assertEqual(counts["cachedNativeRankSides"],2)
        self.assertEqual(counts["cachedNativePointsSides"],2)
        self.assertEqual(counts["cachedNativeWinLossFields"],4)
        self.assertEqual([(s["rank"],s["points"],s["wins"],s["losses"]) for s in row["standings"]],
                         [(2,0,0,0),(4,0,6,2)])
        report,*_=driver(docs,[],[],[DAY],NOW,context_tables=cache())
        self.assertEqual(report[DAY]["recovered"].get("cachedNativeWinLossFields",0),0)
        row=fixture();docs[DAY]["matches"]=[row]
        report,*_=driver(docs,[],[],[DAY],NOW,context_tables={})
        self.assertEqual(report[DAY]["review"]["cached_record_missing_native_table"],1)
        self.assertFalse(row.get("standings"))

    def test_raw_parser_preserves_rank_and_points_on_record_conflict(self):
        parse=run_path(str(HERE/"sports-context.py"))["score24_standings"]
        entry=dict(leagueSlug="example",sportSlug="volleyball",team={"id":10,"name":"Alpha","gender":"female"},
                   positionTotal=2,pointsTotal=12,winTotal=4,lossTotal=2,matchesTotal=6,drawTotal=0,seasonName="2026/27")
        def parse_entry(patch):
            payload={"uniqueTournament":"example","tables":[{"leagueTableName":"League","items":[dict(entry,**patch)]}]}
            return parse(payload,"volleyball","example",RANK["URL"],"2026-12-16T07:00Z")[0]
        self.assertEqual((parse_entry({})["wins"],parse_entry({})["losses"]),(4,2))
        for patch in ({"matchesTotal":5},{"matchesTotal":True},{"drawTotal":1},{"drawTotal":False}):
            s=parse_entry(patch)
            self.assertEqual((s["rank"],s["points"]),(2,12))
            self.assertIsNone(s["wins"]);self.assertIsNone(s["losses"])
            self.assertIsNone(s["views"]["overall"]["wins"])

    def test_coverage_distinguishes_standing_and_form(self):
        audit=run_path(str(HERE/"volleyball-column-audit.py"))["audit"]
        row=fixture()
        row.update(time="19:00",score=[None,None],periodScores=[[],[]])
        row["standings"]=[{"wins":0,"losses":0},None]
        doc={"sport":"volleyball","date":DAY,"matches":[row]}
        form={"matches":{row["id"]:{"start":row["start"],"ids":[row["aId"],row["bId"]],
                                    "records":[[1,0,2],[3,0,4]]}}}
        a=audit(doc,form,NOW)
        self.assertEqual(a["winLossAvailabilityBasis"]["winsA"],
                         {"standing_count":1,"history_form_count":0,"missing":0})
        self.assertEqual(a["winLossAvailabilityBasis"]["lossesB"],
                         {"standing_count":0,"history_form_count":1,"missing":0})
        self.assertEqual(a["columns"]["winsA"]["available"],1)
        self.assertEqual(a["columns"]["lossesB"]["available"],1)
        report=run_path(str(HERE/"volleyball-all-column-recovery.py"))["report"](
            {DAY:{"audit":a,"recovered":{},"formStatus":"ok","archiveStatus":"ok"}},NOW)
        self.assertEqual(report["dates"][DAY]["winLossAvailabilityBasis"],a["winLossAvailabilityBasis"])

if __name__=="__main__":
    unittest.main()
