"""Offline volleyball round parser and evidence retention tests."""
import copy
from datetime import datetime, timezone
from pathlib import Path
from runpy import run_path
import unittest
from volleyball_native_round_v673 import round_label, explicit_round, beta_round
from volleyball_daily_recovery_v411 import retain_fixture_metadata

HERE=Path(__file__).resolve().parent
NOW=datetime(2026,12,16,9,tzinfo=timezone.utc)
STAMP="2026-12-16T07:00Z"
START="2026-12-16T12:00Z"

class RoundTests(unittest.TestCase):
    def test_labels(self):
        for value,expected in (("Regular season","Regular Season"),("group stage","Group Stage"),
                               ("play-offs","Playoffs"),("quarter-finals","Quarterfinal"),
                               ("semi-final","Semifinal"),("Final","Final"),("round 12","Round 12"),
                               ({"name":"Pool B"},"Pool B"),("Round of 16","Round of 16"),
                               ("Regular Season - Round 10","Regular Season - Round 10")):
            self.assertEqual(round_label(value),expected)
        for value in (12,True,"12","League 2026","Group 2","Final Cup","Round 0","Round 1 - Round 2"):
            self.assertIsNone(round_label(value))

    def test_explicit_claims(self):
        self.assertEqual(explicit_round({"round":"semi-final","roundName":"semifinals"}),
                         ("Semifinal","explicit_native_round_fields"))
        self.assertEqual(explicit_round({"round":"Final","roundName":"Round 3"})[1],"conflicting_native_round_fields")
        self.assertEqual(explicit_round({"round":2,"roundName":"Final"})[1],"unsupported_native_round_fields")
        self.assertEqual(explicit_round({"league":{"round":"Final"}}),(None,None))

    def test_beta_scope(self):
        stage={"title":"League","id":"x","roundName":"Final"}
        self.assertEqual(beta_round({"stage":{"title":"League","id":"x"}},stage,"League")[0],"Final")
        for inner in ({"title":"Other"},{"title":"League","id":"y"}):
            self.assertEqual(beta_round({"stage":inner},stage,"League")[1],"conflicting_native_stage_identity")
        self.assertIsNone(beta_round({"round":"Round 2"},stage,"League")[0])
        self.assertEqual(beta_round({},{"title":"League - Round 2"},"League - Round 2",suffix="Round 2"),
                         ("Round 2","explicit_numbered_native_stage_title"))

    def test_scores24_parser(self):
        s=run_path(str(HERE/"scores24-sports.py"))
        raw=dict(id=123,slug="alpha-beta",matchDate=START,status={"code":"0","name":"not started"},
                 teams=[{"id":10,"name":"Alpha"},{"id":20,"name":"Beta"}],roundName="Group stage")
        league={"name":"Example League Women","slug":"example","country":{"name":"Italy"}}
        row=s["normalize"](raw,league,"volleyball",STAMP)
        self.assertEqual(row["round"],"Group Stage")
        self.assertEqual(row["fieldEvidence"]["round"]["sourceTeamIds"],["10","20"])
        self.assertNotIn("round",s["normalize"]({**raw,"round":2},league,"volleyball",STAMP))
        self.assertNotIn("round",s["normalize"]({k:v for k,v in raw.items() if k!="roundName"},
                         {**league,"roundName":"Final"},"volleyball",STAMP))

    def test_beta_parser(self):
        e=run_path(str(HERE/"expanded-sports.py"))
        game={"id":"abc","slug":"alpha-beta","sportId":6,"home":{"id":"10","title":"Alpha"},
              "away":{"id":"20","title":"Beta"},"startsAt":datetime.fromisoformat(START).timestamp(),
              "status":"scheduled","round":{"name":"Quarterfinal"}}
        stage={"title":"Example League Women","tournament":{"country":{"title":"Italy"}}}
        row=e["beta_normalize"](game,stage,"volleyball",STAMP)
        self.assertEqual(row["round"],"Quarterfinal")
        self.assertEqual(row["fieldEvidence"]["round"]["sourceMatchId"],row["id"])
        self.assertNotIn("round",e["beta_normalize"]({**game,"roundName":"Final"},stage,"volleyball",STAMP))

    def test_retention_preserves_original_proof(self):
        rank=run_path(str(HERE/"test-volleyball-current-rank-recovery-v671.py"))
        row=rank["fixture"]()
        old=copy.deepcopy(row)
        old.update(round="Final",roundBasis="explicit_native_round_fields",checkedAt=STAMP)
        old["fieldEvidence"]={"round":{"provider":old["provider"],"source":old["source"],
             "checkedAt":STAMP,"sourceMatchId":old["id"],"sourceTeamIds":["10","20"],
             "basis":"explicit_native_round_fields"}}
        self.assertEqual(retain_fixture_metadata(row,[old],NOW),["round"])
        self.assertEqual(row["fieldEvidence"]["round"],old["fieldEvidence"]["round"])
        self.assertEqual(retain_fixture_metadata(row,[old],NOW),[])
        for patch in ({"sourceMatchId":"other"},{"sourceTeamIds":["20","10"]},{"checkedAt":"2026-12-17T07:00Z"}):
            bad=copy.deepcopy(old)
            bad["fieldEvidence"]["round"].update(patch)
            self.assertEqual(retain_fixture_metadata(rank["fixture"](),[bad],NOW),[])
        conflict={**rank["fixture"](),"roundBasis":"conflicting_native_round_fields"}
        self.assertEqual(retain_fixture_metadata(conflict,[old],NOW),[])
        other=copy.deepcopy(old);other["round"]="Semifinal"
        self.assertEqual(retain_fixture_metadata(rank["fixture"](),[old,other],NOW),[])

if __name__=="__main__":
    unittest.main()
