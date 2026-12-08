import datetime as dt
import json
import runpy
import unittest
from pathlib import Path

plan = runpy.run_path(str(Path(__file__).with_name("football-fallback-plan.py")))["plan"]
NOW = dt.datetime(2026, 12, 8, tzinfo=dt.timezone.utc)

class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.env = {"API_SPORTS_FREE_KEY": "dummy-a", "FOOTBALLDATA": "dummy-b",
                    "SPORTAPI_AI_FREE_KEY": "dummy-c"}
        self.auth = dict.fromkeys(("api_sports", "football_data", "sportapi_ai"), True)
        self.credits = dict.fromkeys(self.auth, 1)
        self.health = dict.fromkeys(self.auth, "ok")

    def result(self):
        return plan(self.env, NOW, self.auth, self.credits, self.health)

    def test_order_and_no_secrets(self):
        result = self.result()
        self.assertEqual(result["candidates"], list(self.auth))
        self.assertEqual(result["apiRequests"], 0)
        self.assertTrue(result["requiresCollectorQuotaReservation"])
        self.assertNotIn("dummy-", json.dumps(result))

    def test_expiry(self):
        self.env["RALLYBOOK_API_LIFECYCLE_JSON"] = json.dumps(
            {"api_sports": {"plan": "trial", "expiresAt": NOW.isoformat()}})
        self.assertEqual(self.result()["candidates"], ["football_data", "sportapi_ai"])

    def test_unknown_or_exhausted_quota(self):
        for value in (None, 0, -1, True, "5"):
            self.credits["api_sports"] = value
            self.assertNotIn("api_sports", self.result()["candidates"])

    def test_authorization_health_and_credentials(self):
        self.auth["api_sports"] = False
        self.health["football_data"] = "failed"
        del self.env["SPORTAPI_AI_FREE_KEY"]
        self.assertEqual(self.result()["candidates"], [])

    def test_invalid_policy_blocks_all(self):
        self.env["RALLYBOOK_API_LIFECYCLE_JSON"] = "{"
        self.assertEqual(self.result()["candidates"], [])

    def test_missing_trial_expiry_blocks(self):
        self.env["RALLYBOOK_API_LIFECYCLE_JSON"] = json.dumps({"api_sports":{"plan":"trial"}})
        self.assertNotIn("api_sports", self.result()["candidates"])

if __name__ == "__main__":
    unittest.main()
