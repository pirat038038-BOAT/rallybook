"""Offline regression for volleyball previous-season cache retention."""
import unittest
from datetime import datetime, timezone
from volleyball_previous_cache_v670 import decision, retry_due, espn_retry_key, RETRY_FIELD

NOW = datetime(2026, 12, 16, 13, tzinfo=timezone.utc)
KEY = "Scores24|volleyball|example"
ESPN = "ESPN|volleyball/womens-college-volleyball|2026"
OLD = dict(source="https://scores24.live/en/volleyball/l-example/standings?season=2025%2F26",
           season="2025/26", currentSeason="2026/27", fixtureYears=["2026","2027"],
           checkedAt="2026-12-01T00:00:00Z", teams={"1":[[2,"League"]],"2":[[4,"League"]]})
NEW = {**OLD,"checkedAt":"2026-12-16T12:00:00Z"}

class CacheTests(unittest.TestCase):
    def test_unchanged_does_not_move_evidence_clock(self):
        self.assertEqual(decision(KEY,OLD,NEW,NOW),"unchanged_retained")
        self.assertEqual(OLD["checkedAt"],"2026-12-01T00:00:00Z")
        self.assertEqual(decision(KEY,NEW,OLD,NOW),"newer_cache_retained")

    def test_partial_ambiguous_and_wrong_scope(self):
        for teams in ({"1":[[2,"League"]]},
                      {"1":[[2,"League"]],"2":[[4,"League"],[5,"Other"]]},
                      {"1":[[2,"League"]],"2":[[4,"Other"]]}):
            self.assertEqual(decision(KEY,OLD,{**NEW,"teams":teams},NOW),"partial_retained")
        for change in ({"source":NEW["source"].replace("l-example","l-other")},
                       {"season":"2024/25"},{"fixtureYears":["2025","2026"]},
                       {"checkedAt":"2026-12-17T00:00:00Z"},
                       {"teams":{"1":[[True,"League"]]}}):
            self.assertEqual(decision(KEY,OLD,{**NEW,**change},NOW),"invalid_response")

    def test_complete_correction_and_rollover(self):
        self.assertEqual(decision(KEY,OLD,{**NEW,"teams":{"1":[[3,"League"]],"2":[[4,"League"]]}},NOW),"replace")
        rollover={**NEW,"source":NEW["source"].replace("2025%2F26","2026%2F27"),
                  "season":"2026/27","currentSeason":"2027/28","fixtureYears":["2027","2028"]}
        self.assertEqual(decision(KEY,OLD,rollover,NOW),"replace")
        self.assertEqual(decision(KEY,rollover,NEW,NOW),"older_season_retained")

    def test_espn_closed_season_and_retry(self):
        old=dict(source="https://site.api.espn.com/apis/v2/sports/volleyball/womens-college-volleyball/standings?season=2025&groups=50&limit=1000",
                 season="2025",end="2025-12-31",checkedAt=OLD["checkedAt"],teams=OLD["teams"])
        new={**old,"checkedAt":NEW["checkedAt"]}
        self.assertEqual(decision(ESPN,old,new,NOW),"unchanged_retained")
        self.assertEqual(decision(ESPN,old,{**new,"end":"2026-12-31"},NOW),"invalid_response")
        self.assertTrue(retry_due(old,NOW))
        self.assertFalse(retry_due({**old,RETRY_FIELD:NOW.isoformat()},NOW))
        self.assertEqual(espn_retry_key([KEY,ESPN],{ESPN:old},NOW),ESPN)
        self.assertIsNone(espn_retry_key([ESPN],{ESPN:new},NOW))

if __name__ == "__main__":
    unittest.main()
