import unittest
from volleyball_daily import daily_groups, price_coverage

def fixture(i="1", **kw):
    return dict(dict(id=i,start_at="2026-11-30T18:00:00Z",country="TH",league_id="L",status="scheduled"), **kw)

def quote(side, **kw):
    return dict(dict(match_id="1",market="match_winner",side=side,decimal=1.9,bookmaker="X",observed_at="2026-11-30T17:00:00Z"), **kw)

class DailyTests(unittest.TestCase):
    def test_timezone_and_duplicates(self):
        m=fixture()
        self.assertEqual(daily_groups([m],"2026-11-30"),[])
        self.assertEqual(daily_groups([m,m],"2026-12-01")[0]["match_count"],1)
    def test_coverage(self):
        r=price_coverage([fixture(),fixture("2")],[quote("A"),quote("B")])
        self.assertEqual(r["coverage_pct"],50)
        self.assertEqual(r["missing_ids"],["2"])
    def test_no_cross_bookmaker(self):
        self.assertEqual(price_coverage([fixture()],[quote("A"),quote("B",bookmaker="Y")])["covered"],0)
    def test_no_cross_timestamp(self):
        self.assertEqual(price_coverage([fixture()],[quote("A"),quote("B",observed_at="2026-11-30T16:00:00Z")])["covered"],0)
    def test_no_fixtures(self):
        self.assertIsNone(price_coverage([fixture(status="finished")],[])["coverage_pct"])
    def test_invalid_odds(self):
        self.assertEqual(price_coverage([fixture()],[quote("A",decimal=float("nan")),quote("B")])["covered"],0)

if __name__=="__main__":
    unittest.main()
