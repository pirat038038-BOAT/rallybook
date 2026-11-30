import unittest
from datetime import datetime,timezone
from volleyball_daily import daily_groups,price_coverage

class FreshCoverageTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,1,12,tzinfo=timezone.utc)
        self.m=dict(id="1",source="x",country="TH",league_id="L",status="scheduled",start_at="2026-12-01T14:00:00Z")
    def prices(self,stamp):
        return [dict(match_id="1",market="match_winner",side=s,bookmaker="B",observed_at=stamp,decimal=1.9) for s in ("A","B")]
    def test_fresh_boundary(self):
        self.assertEqual(price_coverage([self.m],self.prices("2026-12-01T11:00:00Z"),now=self.now)["coverage_pct"],100)
    def test_stale_future_invalid(self):
        for stamp in ("2026-12-01T10:59:59Z","2026-12-01T12:01:00Z","bad"):
            self.assertEqual(price_coverage([self.m],self.prices(stamp),now=self.now)["covered"],0)
    def test_equal_instants(self):
        q=self.prices("2026-12-01T11:30:00Z")
        q[1]["observed_at"]="2026-12-01T18:30:00+07:00"
        self.assertEqual(price_coverage([self.m],q,now=self.now)["covered"],1)
    def test_provider_collision(self):
        groups=daily_groups([self.m,dict(self.m,id="2",source="y")],"2026-12-01")
        self.assertEqual(len(groups),2)
        self.assertEqual({g["source"] for g in groups},{"x","y"})
