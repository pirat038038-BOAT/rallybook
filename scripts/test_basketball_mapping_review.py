import unittest
from basketball_mapping_review import review

class MappingReviewTests(unittest.TestCase):
    def test_review_categories(self):
        row={"sourceMatchId":"1","home":"A","away":"B","league":"L","kickoff":"2026-11-30T16:00:00Z",
             "candidates":[{"a":"B","b":"A","start":"2026-11-30T23:00:00+07:00","sameLeague":False}]}
        shift=dict(row,sourceMatchId="2",candidates=[dict(row["candidates"][0],start="2026-11-30T23:10:00+07:00")])
        ambiguity=dict(row,sourceMatchId="3",candidates=row["candidates"]*2)
        doc={"sport":"basketball","reviewOnly":[row,shift,ambiguity],"sourceCatalog":[
             {"league":"Ebasketball Battle","kickoffUtc":row["kickoff"]},
             {"league":"NBA","kickoffUtc":"2026-11-30T18:00:00Z"}]}
        result=review(doc,"2026-11-30")
        self.assertEqual(result["categories"],{"competition_label_review":1,"kickoff_shift_review":1,"ambiguous_or_missing_candidate":1})
        self.assertEqual(result["catalogLabels"],{"virtual_label":1})
        self.assertEqual(result["approvalsCreated"],0)
        self.assertEqual(review(doc,"2026-12-01")["reviewRows"],0)
    def test_invalid_report(self):
        with self.assertRaises(ValueError):
            review({"sport":"football","reviewOnly":[]})
if __name__=="__main__":
    unittest.main()
