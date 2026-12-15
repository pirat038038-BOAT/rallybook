"""Regression tests for the standalone Football V11 ranking module."""
import unittest
from football_v11.historical_ranking import enrich

class HistoricalRankingTests(unittest.TestCase):
    def setUp(self):
        self.match = dict(league_id="L", season="2026", home_team_id="A",
                          away_team_id="B", kickoff="2026-12-15T12:00:00Z")
    def snapshot(self, team, rank, at, **overrides):
        return dict(dict(league_id="L", season="2026", team_id=team,
                         rank=rank, published_at=at), **overrides)
    def test_strict_pre_kickoff(self):
        rows = [self.snapshot("A", 3, "2026-12-15T10:00:00Z"),
                self.snapshot("A", 1, "2026-12-15T12:00:00Z"),
                self.snapshot("B", 7, "2026-12-15T18:00:00+07:00"),
                self.snapshot("B", 2, "2026-12-16T10:00:00Z")]
        result = enrich([self.match], rows)[0]
        self.assertEqual((result["home_rank"], result["away_rank"], result["rank_gap"]), (3, 7, 4))
        self.assertNotIn("home_rank", self.match)
    def test_scope_and_missing(self):
        rows = [self.snapshot("A", 1, "2026-12-14T12:00:00Z", season="2025"),
                self.snapshot("B", 2, "2026-12-14T12:00:00Z", league_id="other")]
        result = enrich([self.match], rows)[0]
        self.assertIsNone(result["home_rank"])
        self.assertIsNone(result["away_rank"])
        self.assertIsNone(result["rank_gap"])
    def test_conflict(self):
        rows = [self.snapshot("A", n, "2026-12-14T12:00:00Z") for n in (1, 2)]
        with self.assertRaises(ValueError):
            enrich([self.match], rows)
    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            enrich([dict(self.match, kickoff="2026-12-15T12:00:00")], [])
    def test_invalid_rank(self):
        with self.assertRaises(ValueError):
            enrich([self.match], [self.snapshot("A", True, "2026-12-14T12:00:00Z")])

if __name__ == "__main__":
    unittest.main()
