"""Synthetic evidence and coverage regression tests; no network."""
import unittest
from datetime import datetime, timezone
from volleyball_daily_recovery_v411 import historical_gender_index,fill_gender,retain_fixture_metadata
from volleyball_coverage_target_v412 import build

NOW=datetime(2026,12,14,5,tzinfo=timezone.utc)
def row(mid,start,day,a,aid,b,bid,gender=None):
    return {"id":mid,"provider":"Example","country":"Italy","competition":"Example League",
        "discipline":"teams","a":a,"aId":aid,"b":b,"bId":bid,"gender":gender,
        "start":start,"date":day,"source":"https://example.invalid/fixtures",
        "checkedAt":"2026-12-14T04:00:00+00:00","status":"scheduled"}
def history(mid,a,aid,b,bid,gender="men"):
    r=row(mid,"2026-12-10T10:00:00+00:00","2026-12-10",a,aid,b,bid,gender)
    r.update(status="completed",score=[3,1],winner=1,checkedAt="2026-12-10T12:00:00+00:00")
    return r

class CoverageTest(unittest.TestCase):
    def test_history_two_teams_and_conflicts(self):
        target=row("target","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2")
        a=history("a","A","1","C","3")
        b=history("b","D","4","B","2")
        index=historical_gender_index([target],[a,b],NOW)
        result=dict(target)
        self.assertTrue(fill_gender(result,index,NOW))
        self.assertEqual(result["gender"],"men")
        self.assertEqual(result["fieldEvidence"]["gender"]["basis"],"retained_exact_two_native_team_identities")
        for invalid in ({**b,"gender":"women"},{**b,"score":[2,0]},{**b,"fieldEvidence":{"gender":{ "basis":"derived"}}},{**b,"checkedAt":"2026-12-15T00:00:00+00:00"}):
            self.assertFalse(fill_gender(dict(target),historical_gender_index([target],[a,invalid],NOW),NOW))

    def test_retained_round_and_metadata(self):
        target=row("target","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target["fieldEvidence"]=None
        prior={**target,"round":"Round 8","season":"2026/27","pool":"A","venue":"Hall 1",
               "checkedAt":"2026-12-13T10:00:00+00:00"}
        actual=dict(target)
        self.assertEqual(set(retain_fixture_metadata(actual,[prior],NOW)),{"round","season","pool","venue"})
        self.assertEqual(actual["round"],"Round 8")
        self.assertEqual(actual["fieldEvidence"]["round"]["basis"],"retained_exact_native_fixture_metadata")
        self.assertEqual(retain_fixture_metadata(actual,[prior],NOW),[])
        for invalid in ({**prior,"id":"other"},{**prior,"aId":"9"},{**prior,"gender":"women"},
            {**prior,"start":"2026-12-14T11:00:00+00:00"},{**prior,"source":"https://other.invalid/fixtures"},
            {**prior,"checkedAt":"2026-12-15T00:00:00+00:00"},{**prior,"sourceConflicts":["x"]}):
            self.assertEqual(retain_fixture_metadata(dict(target),[invalid],NOW),[])
        self.assertEqual(retain_fixture_metadata(dict(target),[prior,{**prior,"round":"Round 9"}],NOW),[])
        self.assertEqual(retain_fixture_metadata({**target,"season":"2025/26"},[prior],NOW),[])
        derived={**prior,"fieldEvidence":{"round":{"basis":"derived"}}}
        recovered=dict(target)
        self.assertNotIn("round",retain_fixture_metadata(recovered,[derived],NOW))
        self.assertNotIn("round",recovered)
        existing={**target,"round":"Round 8"}
        self.assertNotIn("round",retain_fixture_metadata(existing,[prior],NOW))

    def test_target_worklist_and_freshness(self):
        source={"generatedAt":"2026-12-14T04:30:00+00:00","dates":{"2026-12-14":{
            "matches":10,"columns":{"round":{"applicable":10,"available":2,"sourceRoutes":["example"]},"score":{"applicable":0,"available":0}},
            "byPrimaryProvider":{"Example":{"columns":{"round":{"applicable":10,"available":2}}}},
            "byCompetition":[{"provider":"Example","country":"Italy","competition":"League","gender":"men","matches":10,"missingByColumn":{"round":8}}]}}}
        day=build(source,NOW)["days"]["2026-12-14"]
        self.assertEqual(day["additionalFieldsTo90"],7)
        self.assertEqual(day["worklist"]["providers"][0]["additionalFieldsTo90"],7)
        self.assertEqual(day["worklist"]["competitions"][0]["missingPriorityFields"],8)
        self.assertTrue(day["reportFresh"])
        source["generatedAt"]="2026-12-13T00:00:00+00:00"
        stale=build(source,NOW)["days"]["2026-12-14"]
        self.assertEqual(stale["state"],"stale_report")
        self.assertFalse(stale["reportFresh"])

if __name__=="__main__":unittest.main()
