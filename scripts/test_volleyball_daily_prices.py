import unittest
from volleyball_odds import eligible_match_prices,daily_prices

class DailyPriceTests(unittest.TestCase):
    def pair(self,**kw):
        return dict(dict(match_id="m",market="match_winner",period="match",phase="prematch",bookmaker="A",observed_at="2026-12-01T11:30:00+00:00",prices={"A":1.9,"B":2.0}),**kw)
    def test_live_not_prematch(self):
        rows=[self.pair(),self.pair(phase="live",bookmaker="B")]
        self.assertEqual(eligible_match_prices([dict(id="m",status="live")],rows),rows[1:])
    def test_scheduled_not_live(self):
        rows=[self.pair(phase="unknown"),self.pair(phase="live")]
        self.assertEqual(eligible_match_prices([dict(id="m",status="scheduled")],rows),rows[:1])
    def test_finished_excluded(self):
        self.assertEqual(eligible_match_prices([dict(id="m",status="finished")],[self.pair()]),[])
    def test_pair_not_mixed(self):
        a=self.pair()
        b=self.pair(bookmaker="B",observed_at="2026-12-01T11:40:00+00:00",prices={"A":2.0,"B":1.8})
        self.assertEqual(daily_prices([a,b])["m"],b)
