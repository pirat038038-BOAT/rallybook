import unittest
from volleyball_profiles import profiles
from volleyball_statistics import summarize

def match(i, **kw):
    return dict(dict(id=i,source="x",home_id="A",away_id="B",start_at="2026-11-30T10:00:00Z",status="finished",sets=[[25,20],[25,20],[25,20]]),**kw)

class ProfileTests(unittest.TestCase):
    def test_scope(self):
        rows=profiles([match("1"),match("2",source="y")])
        a=[r for r in rows if r["team_id"]=="A"]
        self.assertEqual(len(a),2)
        self.assertTrue(all(r["windows"]["all"]["all"]["wins"]==1 for r in a))
    def test_venue(self):
        a=next(r for r in profiles([match("1",neutral=True)]) if r["team_id"]=="A")
        self.assertEqual(a["windows"]["home"]["25"]["matches"],0)
        self.assertEqual(a["windows"]["neutral"]["25"]["matches"],1)
    def test_full_history(self):
        a=next(r for r in profiles([match(str(i)) for i in range(30)]) if r["team_id"]=="A")
        self.assertEqual(a["windows"]["all"]["all"]["matches"],30)
        self.assertEqual(len(a["windows"]["all"]["all"]["trend"]),25)
        self.assertEqual(a["windows"]["all"]["5"]["matches"],5)
    def test_absolute_time(self):
        a=match("a",start_at="2026-11-30T10:00:00+07:00")
        b=match("b",start_at="2026-11-30T09:00:00Z")
        self.assertEqual(summarize([a,b],"A")["trend"][-1]["id"],"b")
