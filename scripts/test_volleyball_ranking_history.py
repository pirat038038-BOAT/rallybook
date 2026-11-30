import unittest
from volleyball_ranking_history import ranking_history

class RankingHistoryTests(unittest.TestCase):
    def test_limit_preserves_cumulative(self):
        rows=[dict(id=str(i),source="x",league_id="L",season="2026",home_id="A",away_id="B",status="finished",
                   start_at=f"2026-11-{i:02d}T10:00:00Z",sets=[[25,20]]*3) for i in range(1,5)]
        history=ranking_history(rows,"x","L","2026",max_dates=2)
        self.assertEqual([r["league_points"] for r in history["A"]],[9,12])
        self.assertEqual([r["position"] for r in history["A"]],[1,1])
        self.assertEqual([r["date"] for r in history["A"]],["2026-11-03","2026-11-04"])
    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            ranking_history([],"x","L","2026",max_dates=0)
