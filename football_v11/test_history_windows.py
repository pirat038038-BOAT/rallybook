import unittest
from football_v11.history_windows import build

class HistoryWindowsTests(unittest.TestCase):
    def test_cutoff_and_perspective(self):
        def match(mid, day, h, a, score):
            return dict(id=mid,date=day,home_id=h,away_id=a,score=score,status="completed")
        rows = [match("1","2026-12-01","A","B",[2,0]),
                match("2","2026-12-02","B","A",[1,1]),
                match("3","2026-12-03","B","A",[3,0]),
                match("4","2026-12-04","A","B",[9,0])]
        result = build(rows,"A","B","2026-12-04")
        self.assertEqual(result["h2h"]["5"],dict(played=3,wins=1,draws=1,losses=1,complete=False))
        self.assertEqual(result["teams"][0]["home"]["5"]["wins"],1)
        self.assertEqual(result["teams"][1]["home"]["5"]["wins"],1)

    def test_duplicates_and_conflicts(self):
        row = dict(id="1",date="2026-12-01",home_id="A",away_id="B",score=[1,0],status="completed")
        self.assertEqual(build([row,row],"A","B","2026-12-02")["h2h"]["5"]["played"],1)
        self.assertEqual(build([row,dict(row,score=[0,1])],"A","B","2026-12-02")["h2h"]["5"]["played"],0)

    def test_full_windows(self):
        rows = [dict(id=str(i),date="2026-12-01",home_id="A",away_id="B",score=[1,0],status="completed") for i in range(26)]
        result = build(rows,"A","B","2026-12-02")
        for n in (5,10,15,20,25):
            self.assertEqual(result["h2h"][str(n)]["wins"],n)
            self.assertTrue(result["h2h"][str(n)]["complete"])

if __name__ == "__main__":
    unittest.main()
