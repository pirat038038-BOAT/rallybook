import datetime as dt
import runpy
import unittest
from pathlib import Path

diagnose = runpy.run_path(str(Path(__file__).with_name("football-source-health.py")))["diagnose"]
NOW = dt.datetime.fromisoformat("2026-12-08T19:26:00+07:00")
DAY = "2026-12-08"

def index(stamp="2026-12-08T17:55:00+07:00", reports=None):
    return {"sports": {"football": {"dates": {DAY: {"matches": 191, "checkedAt": stamp}},
            "lastAttemptAt": stamp, "sources": reports or []}}}

class HealthTests(unittest.TestCase):
    def test_failure_classification(self):
        reports = [
            {"provider":"ESPN","date":DAY,"status":"ok"},
            {"provider":"Scores24","date":DAY,"status":"ok"},
            {"provider":"AiScore","date":None,"status":"failed","error":"HTTP Error 403: Forbidden"},
            {"provider":"Betapilive","date":DAY,"status":"failed","error":"Conservative source request budget reached"},
        ]
        result = diagnose(index(reports=reports), NOW)
        self.assertEqual(result["ageMinutes"], 91)
        self.assertEqual(result["freshness"], "stale")
        self.assertEqual(result["storedMatches"], 191)
        self.assertEqual([r["states"] for r in result["sources"]],
                         [["ok"], ["ok"], ["access_denied"], ["budget_deferred"]])
        self.assertEqual(result["apiRequests"], 0)

    def test_freshness_boundary(self):
        self.assertEqual(diagnose(index("2026-12-08T18:26:00+07:00"), NOW)["freshness"], "fresh")
        self.assertEqual(diagnose(index("2026-12-08T18:25:59+07:00"), NOW)["freshness"], "stale")

    def test_unknown_timestamp(self):
        for stamp in (None, "bad", "2026-12-08T18:00:00", "2026-12-08T20:00:00+07:00"):
            self.assertEqual(diagnose(index(stamp), NOW)["freshness"], "unknown")

    def test_previous_day_ignored_and_backoff(self):
        reports = [{"provider":"ESPN","date":"2026-12-07","status":"ok"},
                   {"provider":"Betapilive","date":DAY,"status":"failed","error":"HTTP 429 Retry-After"}]
        result = diagnose(index(reports=reports), NOW)
        self.assertEqual(result["sources"][0]["states"], ["not_observed"])
        self.assertEqual(result["sources"][-1]["states"], ["respect_backoff"])

    def test_missing_board(self):
        result = diagnose({}, NOW)
        self.assertIsNone(result["storedMatches"])
        self.assertEqual(result["freshness"], "unknown")

if __name__ == "__main__":
    unittest.main()
