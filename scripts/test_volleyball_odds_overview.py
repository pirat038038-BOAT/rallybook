import unittest
from volleyball_odds_overview import aggregate_history

def pair(book,minute,a,b,**kw):
    return [dict(dict(match_id="m",market="match_winner",period="match",line=None,phase="prematch",bookmaker=book,observed_at=f"2026-12-01T11:{minute:02d}:00+00:00",side=s,decimal=v),**kw) for s,v in [("A",a),("B",b)]]

class OverviewTests(unittest.TestCase):
    def test_median_and_range(self):
        r=aggregate_history(pair("X",5,1.7,2.2)+pair("Y",10,1.9,2.0))
        self.assertEqual((r[0]["decimal"],r[0]["book_count"],r[0]["minimum"],r[0]["maximum"]),(1.8,2,1.7,1.9))
    def test_one_snapshot_per_book(self):
        r=aggregate_history(pair("X",5,1.7,2.2)+pair("X",10,1.9,2.0))
        self.assertEqual((r[0]["decimal"],r[0]["book_count"]),(1.9,1))
    def test_incomplete_not_counted(self):
        self.assertEqual(aggregate_history(pair("X",5,1.7,2.2)[:1]+pair("Y",5,1.7,2.2)[1:]),[])
    def test_phase_isolation(self):
        r=aggregate_history(pair("X",5,1.7,2.2)+pair("X",10,1.9,2.0,phase="live"))
        self.assertEqual(len(r),4)
        self.assertTrue(all(x["book_count"]==1 for x in r))
    def test_hour_boundary(self):
        a=pair("X",59,1.7,2.2)
        b=pair("X",0,1.9,2.0,observed_at="2026-12-01T12:00:00+00:00")
        self.assertEqual(len(aggregate_history(a+b)),4)
