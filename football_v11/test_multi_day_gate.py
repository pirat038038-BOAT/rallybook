import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from football_v11 import multi_day_gate as M

class MultiDayGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.start = dt.date(2026,12,1)
        self.now = dt.datetime(2026,12,1,tzinfo=dt.timezone.utc)

    def board(self, day):
        path = self.root / "dist/sports-daily/football" / (day+".json.gz")
        path.parent.mkdir(parents=True,exist_ok=True)
        path.touch()

    def test_missing_38_days(self):
        result = M.scan(self.start,self.start+dt.timedelta(days=37),self.root,self.now)
        self.assertEqual(len(result["days"]),38)
        self.assertFalse(result["allDaysPass"])
        self.assertTrue(all(d["gate"]=="missing_board" for d in result["days"]))
        self.assertEqual(result["apiRequests"],0)
        self.assertEqual(result["boardsWritten"],0)

    def test_invalid_range(self):
        for end in (self.start-dt.timedelta(days=1),self.start+dt.timedelta(days=38)):
            with self.assertRaises(ValueError):
                M.scan(self.start,end,self.root,self.now)

    def test_weighted_coverage(self):
        for day in ("2026-12-01","2026-12-02"):
            self.board(day)
        def read(path):
            return dict(date=path.name[:10],sport="football",matches=[])
        def report(matches,forms,day,now):
            n,a = (10,9) if day.endswith("01") else (90,45)
            return dict(date=day,gate="measured_targets_met",columns={"a":{"eligible":n,"available":a}})
        with patch.dict(M.G.A,{"read":read}), patch.object(M.G,"report",side_effect=report):
            result=M.scan(self.start,self.start+dt.timedelta(days=1),self.root,self.now)
        self.assertEqual(result["columns"]["a"]["coveragePct"],54)
        self.assertEqual(result["columns"]["a"]["missing"],46)

    def test_wrong_board_identity(self):
        self.board("2026-12-01")
        with patch.dict(M.G.A,{"read":lambda p:dict(date="2026-12-02",sport="football")}):
            result=M.scan(self.start,self.start,self.root,self.now)
        self.assertEqual(result["days"][0]["gate"],"read_error")
        self.assertFalse(result["allDaysPass"])

if __name__ == "__main__":
    unittest.main()
