import unittest
from datetime import datetime, timezone, timedelta
from volleyball_coverage_history import snapshot_history, rollup

NOW=datetime(2026,12,1,12,10,tzinfo=timezone.utc)

def snap(previous=(),now=NOW,n=5,k=4):
    return snapshot_history(previous,dict(eligible=n,covered=k),
        {"indoor":dict(eligible=n,covered=k),"beach":dict(eligible=0,covered=0)},now)

class CoverageHistoryTests(unittest.TestCase):
    def test_same_hour_replaced(self):
        rows=snap(snap(),NOW+timedelta(minutes=20),10,7)
        self.assertEqual(len(rows),3)
        self.assertEqual(next(r for r in rows if r["scope"]=="all")["coverage_pct"],70)
    def test_weighted_not_average(self):
        rows=snap(snap(),NOW+timedelta(hours=1),10,5)
        r=next(r for r in rollup(rows,"day") if r["scope"]=="all")
        self.assertEqual(r["eligible"],15)
        self.assertEqual(r["covered"],9)
        self.assertEqual(r["coverage_pct"],60)
        self.assertEqual(r["snapshots"],2)
    def test_no_data(self):
        r=next(r for r in rollup(snap(),"month") if r["scope"]=="beach")
        self.assertIsNone(r["coverage_pct"])
    def test_thai_boundary(self):
        t=datetime(2026,12,1,16,50,tzinfo=timezone.utc)
        rows=snap(snap(now=t),t+timedelta(minutes=20))
        self.assertEqual({r["period"] for r in rollup(rows,"day")},{"2026-12-01","2026-12-02"})
    def test_retention(self):
        rows=snap(snap(now=NOW-timedelta(days=91)))
        self.assertEqual(len(rows),3)
    def test_reject_corrupt_previous(self):
        old=[dict(scope="all",observed_at=(NOW-timedelta(hours=1)).isoformat(),eligible=1,covered=2)]
        self.assertEqual(len(snap(old)),3)
