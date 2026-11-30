import unittest
from volleyball_statistics import summarize, head_to_head

def match(id="1", sets=None, **kwargs):
    return dict({"id":id,"start_at":"2026-11-30T10:00:00Z","home_id":"A","away_id":"B","status":"finished","sets":sets if sets is not None else [[25,20],[25,22],[25,23]]}, **kwargs)

class VolleyballTests(unittest.TestCase):
    def test_sweep(self):
        r=summarize([match()], "A")
        self.assertEqual((r["wins"],r["sets_won"],r["points_for"]), (1,3,75))
        self.assertEqual(r["by_set"][3]["win_pct"], None)
    def test_away(self):
        self.assertEqual(summarize([match()], "B", venue="away")["losses"],1)
    def test_duplicate(self):
        self.assertEqual(summarize([match(),match()], "A")["matches"],1)
    def test_invalid(self):
        for scores in ([[25,24],[25,20],[25,20]], [[26,20],[25,20],[25,20]], [[25,20]]*4):
            self.assertEqual(summarize([match(sets=scores)], "A")["matches"],0)
    def test_live(self):
        self.assertIsNone(summarize([match(status="live")],"A")["win_pct"])
    def test_beach(self):
        m=match(sets=[[19,21],[23,21],[15,13]],discipline="beach")
        self.assertEqual(summarize([m],"A")["matches"],0)
        r=summarize([m],"A",discipline="beach")
        self.assertEqual(r["comeback_win_pct"],100)
        self.assertEqual(r["deciding_set_win_pct"],100)
    def test_h2h(self):
        self.assertEqual(head_to_head([match(),match("2",away_id="C")],"A","B")["matches"],1)
    def test_neutral(self):
        self.assertEqual(summarize([match(neutral=True)],"A",venue="home")["matches"],0)
    def test_limit(self):
        self.assertEqual(summarize([match(str(i)) for i in range(8)],"A",limit=5)["matches"],5)

if __name__ == "__main__":
    unittest.main()
