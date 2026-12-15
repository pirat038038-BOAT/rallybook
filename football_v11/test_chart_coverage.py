"""Regression tests for Football V11 chart and coverage modules."""
import unittest
import json
from football_v11.chart_series import series, prematch_prices
from football_v11.overlay_report import report

class FootballTests(unittest.TestCase):
    def setUp(self):
        self.start="2026-12-15T12:00:00Z"
        self.quote={"start":self.start,"prices":[1.5,3.0],
                    "priceInfo":{"checkedAt":"2026-12-15T11:00:00Z","phase":"prematch"}}
        self.entry={"id":"m1","identity":json.dumps(["m1","ESPN","1","2",self.start,
                  "2026-12-15","League","England","men","teams"]),
                  "ranks":[None,None],"prematch":self.quote}
    def test_away_orientation(self):
        data={"version":1,"sport":"football","entries":[self.entry]}
        p=series(data,"ESPN","2")["points"][0]
        self.assertEqual((p["own_odds"],p["opponent_odds"],p["venue"]),(3.0,1.5,"away"))
        self.assertIsNone(p["rank_gap"])
    def test_reject_live_and_conflict(self):
        self.assertIsNone(prematch_prices(dict(self.entry,prematchConflict=True),self.start))
        self.quote["priceInfo"]["inPlay"]=True
        self.assertIsNone(prematch_prices(self.entry,self.start))
    def test_reject_late(self):
        self.quote["priceInfo"]["checkedAt"]=self.start
        self.assertIsNone(prematch_prices(self.entry,self.start))
    def test_coverage_target(self):
        counts=dict(completed=11,rankA=9,rankB=10,both=9,comparableRanks=8,preOddsAB=7,chartReady=6)
        data=dict(version=1,sport="football",coverage=dict(counts,groups=[dict(counts,country="England",competition="League")]))
        out=report(data)
        self.assertEqual(out["overall"]["rankA"]["missing_to_90"],1)
        self.assertEqual(out["overall"]["chartReady"]["missing_to_90"],4)
        data["coverage"]["groups"][0]["completed"]=12
        with self.assertRaises(ValueError):
            report(data)

if __name__=="__main__":
    unittest.main()
