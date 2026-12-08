import copy
import datetime as dt
import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).with_name("volleyball_volleybox_enrichment.py")))
now=dt.datetime.fromisoformat("2026-12-08T14:00:00+00:00")
row={"id":"fixture-example","provider":"Scores24","source":"https://scores24.live/en/volleyball/m-example","aId":"1","bId":"2","a":"Alpha","b":"Beta","competition":"Example League","country":"Italy","discipline":"teams","start":"2026-12-08T10:00:00Z","date":"2026-12-08","status":"completed","score":["3","0"],"winner":1,"periodScores":[[],[]],"gender":""}
def sample():
    doc={"sport":"volleyball","date":row["date"],"matches":[copy.deepcopy(row)]}
    manifest={"source":"Volleybox","permission":{"durableStorage":True,"redistribution":False,"reference":"synthetic test only","reviewer":"test","reviewedAt":"2026-12-08T00:00:00Z","expiresAt":"2026-12-09T00:00:00Z","fields":["gender","round","periodScores"]},"fixtures":[{"externalId":"example","binding":{k:row[k] for k in M["BIND"]},"sourceUrl":"https://volleybox.net/example-c123","observedAt":"2026-12-08T13:00:00Z","start":row["start"],"gender":"men","score":["3","0"],"winner":1,"fields":{"gender":"men","round":"Round 1","periodScores":[[25,25,25],[20,21,22]]}}]}
    return doc,manifest

class Tests(unittest.TestCase):
    def test_preview_and_apply(self):
        d,m=sample();before=copy.deepcopy(d)
        out,report=M["apply"](d,m,now)
        self.assertEqual(out,before)
        self.assertEqual(report["filledFields"],{"gender":1,"round":1,"periodScores":1})
        self.assertFalse(report["publicationAuthorized"])
        out,report=M["apply"](d,m,now,dry_run=False)
        self.assertEqual(d,before)
        self.assertEqual(out["matches"][0]["gender"],"men")
        self.assertEqual(out["matches"][0]["fieldEvidence"]["gender"]["provider"],"Volleybox")
        _,again=M["apply"](out,m,now,dry_run=False)
        self.assertEqual(again["filledFields"],{})
    def test_permission(self):
        for patch in ({"durableStorage":False},{"reference":""},{"expiresAt":"2026-12-07T00:00:00Z"},{"fields":["rank"]}):
            d,m=sample();m["permission"].update(patch)
            with self.assertRaises(PermissionError):M["apply"](d,m,now)
    def test_identity_and_scope(self):
        for patch in ({"aId":"9"},{"start":"2026-12-08T11:00:00Z"},{"sourceConflicts":["disputed"]},{"gender":"women"},{"round":"Round 9"},{"periodScores":[[25],[19]]}):
            d,m=sample();d["matches"][0].update(patch)
            before=copy.deepcopy(d)
            out,r=M["apply"](d,m,now,dry_run=False)
            self.assertEqual(out,before)
            self.assertEqual(r["filledFields"],{})
    def test_reject_wrong_url_or_result(self):
        for patch in ({"sourceUrl":"https://volleybox.net.evil.example/a"},{"sourceUrl":"https://women.volleybox.net/a"},{"observedAt":"2026-12-09T00:00:00Z"},{"score":[3,1]}):
            d,m=sample();m["fixtures"][0].update(patch)
            out,r=M["apply"](d,m,now,dry_run=False)
            self.assertEqual(out,d)
            self.assertEqual(r["filledFields"],{})
        d,m=sample();m["fixtures"]*=2
        with self.assertRaises(ValueError):M["apply"](d,m,now)

if __name__=="__main__":unittest.main()
