"""Offline tests for evidence-bound football type recovery."""
import copy
import datetime as dt
import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name("football-daily-field-recovery.py")))
class Recovery(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat("2026-12-08T22:00:00+07:00")
        self.row=dict(id="betapilive-football-42",provider="Betapilive",date="2026-12-08",time="23:00",start="2026-12-08T23:00:00+07:00",a="Roma",b="Bologna",aId="11",bId="22",country="Italy",countryBasis="league",competition="Italy. Serie A",source="https://example.org/fixture",checkedAt="2026-12-08T21:00:00+07:00")
    def test_exact_mapping(self):
        r=copy.deepcopy(self.row)
        self.assertEqual(M["recover_verified_competition_type"](r,self.now),2)
        self.assertEqual((r["gender"],r["discipline"]),("men","teams"))
        self.assertEqual(r["fieldEvidence"]["gender"]["leagueCode"],"ita.1")
        self.assertEqual(M["recover_verified_competition_type"](r,self.now),0)
    def test_not_guessed(self):
        for patch in ({"competition":"Unknown Cup"},{"a":"Roma Women"},{"b":"Bologna U19"},{"countryBasis":"venue"},{"provider":"ESPN","id":"espn-football-42"}):
            r={**self.row,**patch}
            self.assertEqual(M["recover_verified_competition_type"](r,self.now),1)
            self.assertNotIn("gender",r)
    def test_reject_invalid_identity(self):
        for patch in ({"aId":"22"},{"a":"TBD"},{"sourceConflicts":True},{"checkedAt":"2026-12-09T01:00:00+07:00"},{"kickoffConfirmed":False},{"supplemental":True}):
            r={**self.row,**patch}
            before=copy.deepcopy(r)
            self.assertEqual(M["recover_verified_competition_type"](r,self.now),0)
            self.assertEqual(r,before)
    def test_preserve_explicit_type(self):
        r={**self.row,"gender":"women","discipline":"teams"}
        self.assertEqual(M["recover_verified_competition_type"](r,self.now),0)
        self.assertEqual(r["gender"],"women")
if __name__=="__main__":unittest.main()
