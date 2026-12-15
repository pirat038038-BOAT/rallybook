"""Offline recovery preview preserves inputs and reports coverage deltas."""
import unittest
from copy import deepcopy
from datetime import datetime
from unittest.mock import patch
from volleyball_recovery_preview_v659 import preview

NOW=datetime.fromisoformat("2026-12-15T04:00:00+00:00")
DAY="2026-12-15"
def board():
    return {DAY:{"sport":"volleyball","date":DAY,"matches":[{
        "id":"scores24-volleyball-123","provider":"Scores24","source":"https://scores24.live/en/volleyball/m-test",
        "date":DAY,"time":"19:00","start":DAY+"T12:00:00Z","checkedAt":DAY+"T03:00:00Z",
        "a":"A","b":"B","aId":"11","bId":"22","country":"Italy","competition":"SuperLega",
        "gender":"men","discipline":"teams","status":"scheduled"}]}}
class PreviewTest(unittest.TestCase):
    def test_preview(self):
        docs=board();before=deepcopy(docs)
        r=preview(docs,[],[],[DAY,"2026-12-16"],NOW)
        self.assertEqual(docs,before)
        self.assertEqual(r["writtenBoards"],0)
        self.assertEqual(r["missingDays"],["2026-12-16"])
        a=r["days"][DAY]
        self.assertEqual(a["priorityA"]["targetLeagues"],33)
        self.assertEqual(a["priorityA"]["candidateLeaguesObserved"],1)
        self.assertEqual(a["beforeMatches"],1)
        self.assertEqual(a["afterMatches"],1)
        self.assertTrue(any(x["column"]=="rankA" for x in a["priorityWorklist"]))
        m={x["column"]:x for x in a["columns"]}
        self.assertEqual(m["priceA"]["additionalTo90"],1)
        self.assertEqual(m["priceA"]["netAvailableChange"],0)
        self.assertIsNone(m["score"]["afterPct"])
    def test_actual_recovery_delta(self):
        docs=board()
        original=deepcopy(docs)
        from volleyball_recovery_preview_v659 import load_script
        engine=load_script("test_engine_v659","recover-volleyball-daily-v411.py")
        auditor=load_script("test_audit_v659","volleyball-column-audit.py")
        def recover(working,*args):
            working[DAY]["matches"][0]["standings"]=[{"rank":1},{"rank":2}]
            return {DAY:{"recovered":{"nativeRankSides":2},"review":{}}},[],{},0
        with patch("volleyball_recovery_preview_v659.load_script",side_effect=[engine,auditor]),patch.object(engine,"recovery",side_effect=recover):
            r=preview(docs,[],[],[DAY],NOW)
        self.assertEqual(docs,original)
        m={x["column"]:x for x in r["days"][DAY]["columns"]}
        self.assertEqual(m["rankA"]["netAvailableChange"],1)
        self.assertEqual(m["rankB"]["additionalTo90"],0)
    def test_invalid(self):
        with self.assertRaises(ValueError):preview({DAY:{"sport":"tennis","date":DAY,"matches":[]}},[],[],[DAY],NOW)
if __name__=="__main__":unittest.main()
