"""Regression tests for explicit native gender and safe retained evidence."""
import copy
from datetime import datetime, timezone
from pathlib import Path
from runpy import run_path
import unittest
from volleyball_native_gender_v674 import resolve, beta_gender, scores_gender, summarize
from volleyball_daily_recovery_v411 import retain_native_gender, native_gender_proof, historical_gender_index, fill_gender

HERE=Path(__file__).resolve().parent
R=run_path(str(HERE/"test-volleyball-current-rank-recovery-v671.py"))
NOW=R["NOW"]

def fixture():
    row=R["fixture"]()
    row["gender"]=""
    return row

def native(row, gender="women"):
    row=copy.deepcopy(row)
    row.update(gender=gender,genderBasis="explicit_native_gender_fields")
    row["fieldEvidence"]={"gender":{"provider":row["provider"],"source":row["source"],
        "sourceMatchId":row["id"],"sourceTeamIds":[str(row["aId"]),str(row["bId"])],
        "checkedAt":row["checkedAt"],"basis":row["genderBasis"],"gender":gender}}
    return row

class GenderTests(unittest.TestCase):
    def test_explicit_sources(self):
        self.assertEqual(resolve([{"gender":"female"}],[],[{},{}]),("women","explicit_native_gender_fields"))
        self.assertEqual(resolve([],["League Women's"],[{},{}])[0],"women")
        self.assertEqual(resolve([],["League Mens"],[{},{}])[0],"men")
        self.assertEqual(resolve([],[],[{"gender":"F"},{"gender":"women"}])[0],"women")
        for teams in ([{"gender":"male"},{}],[{"gender":1},{"gender":1}],[{"name":"A (W)"},{"name":"B (W)"}]):
            self.assertEqual(resolve([],[],teams)[0],"")

    def test_conflicts(self):
        for objects,titles,teams in (([{"gender":"male"}],["League Women"],[{},{}]),
            ([],["Men and Women"],[{},{}]),([],["Mixed"],[{},{}]),
            ([],["Women"],[{"gender":"male"},{}]),
            ([],[],[{"gender":"female"},{"gender":"male"}]),
            ([],["Women"],[{"name":"A (M)"},{}])):
            self.assertEqual(resolve(objects,titles,teams)[1],"conflicting_native_gender")
        self.assertEqual(beta_gender({"stage":{"id":"b","title":"League"}},{"id":"a","title":"League","gender":"female"},"League",[{},{}])[1],"conflicting_native_stage_gender")

    def test_scores_parser(self):
        s=run_path(str(HERE/"scores24-sports.py"))
        raw=dict(id=123,slug="alpha-beta",matchDate="2026-12-16T12:00Z",
                 status={"code":"0","name":"not started"},teams=[{"id":10,"name":"Alpha"},{"id":20,"name":"Beta"}],gender="female")
        league={"name":"Example League","slug":"example","country":{"name":"Italy"}}
        row=s["normalize"](raw,league,"volleyball","2026-12-16T08:00Z")
        self.assertEqual(row["gender"],"women")
        self.assertTrue(native_gender_proof(row,NOW))
        self.assertEqual(s["normalize"](raw,{**league,"name":"League Men"},"volleyball",row["checkedAt"])["gender"],"")

    def test_beta_parser(self):
        e=run_path(str(HERE/"expanded-sports.py"))
        game={"id":"abc","slug":"alpha-beta","sportId":6,"home":{"id":"10","title":"Alpha"},
              "away":{"id":"20","title":"Beta"},"startsAt":datetime.fromisoformat("2026-12-16T12:00Z").timestamp(),
              "status":"scheduled"}
        stage={"title":"Example League","gender":"women","tournament":{"country":{"title":"Italy"}}}
        row=e["beta_normalize"](game,stage,"volleyball","2026-12-16T08:00Z")
        self.assertEqual(row["gender"],"women")
        self.assertTrue(native_gender_proof(row,NOW))
        self.assertEqual(e["beta_normalize"]({**game,"gender":"male"},stage,"volleyball",row["checkedAt"])["gender"],"")

    def test_retention_and_tampering(self):
        target=fixture(); prior=native(target)
        self.assertTrue(retain_native_gender(target,[prior],NOW))
        self.assertEqual(target["fieldEvidence"]["gender"],prior["fieldEvidence"]["gender"])
        self.assertFalse(retain_native_gender(target,[prior],NOW))
        for patch in ({"sourceMatchId":"other"},{"sourceTeamIds":["20","10"]},{"gender":"men"},
                      {"checkedAt":"2026-12-17T08:00Z"},{"basis":"derived"}):
            bad=copy.deepcopy(prior);bad["fieldEvidence"]["gender"].update(patch)
            self.assertFalse(retain_native_gender(fixture(),[bad],NOW))
        self.assertFalse(retain_native_gender(fixture(),[prior,native(fixture(),"men")],NOW))
        self.assertFalse(retain_native_gender({**fixture(),"genderBasis":"conflicting_native_gender"},[prior],NOW))

    def test_historical_original_proof_only(self):
        a=fixture();a.update(id="scores24-volleyball-124",b="Other",bId="30",
          date="2026-12-15",start="2026-12-15T12:00Z",checkedAt="2026-12-15T15:00Z",
          status="completed",score=[3,1],winner=1)
        b={**a,"id":"scores24-volleyball-125","a":"Other","aId":"30","b":"Beta","bId":"20"}
        a,b=native(a),native(b)
        index=historical_gender_index([], [a,b], NOW)
        self.assertTrue(fill_gender(fixture(),index,NOW))
        self.assertFalse(fill_gender({**fixture(),"genderBasis":"conflicting_native_gender"},index,NOW))
        b["fieldEvidence"]["gender"]["basis"]="retained_exact_two_native_team_identities"
        self.assertFalse(fill_gender(fixture(),historical_gender_index([], [a,b],NOW),NOW))

    def test_diagnostics(self):
        report=summarize([native(fixture()),fixture(),{**fixture(),"genderBasis":"conflicting_native_gender"}])
        self.assertEqual(report["categories"],{"men":0,"women":1,"unknown":2})
        self.assertEqual(report["byBasis"]["conflicting_native_gender"],1)

if __name__=="__main__":
    unittest.main()
