import unittest
from volleyball_competition_views import competition_views,h2h_views

def match(i, **kw):
    return dict(dict(id=i,source="x",league_id="L",season="2026",home_id="A",away_id="B",home_name="Alpha",away_name="Beta",start_at="2026-11-30T10:00:00Z",status="finished",sets=[[25,20],[25,20],[25,20]]),**kw)

class CompetitionViewTests(unittest.TestCase):
    def test_standings_points(self):
        rows=competition_views([match("1"),match("2",sets=[[25,20],[20,25],[25,20],[20,25],[15,12]])])[0]["rows"]
        self.assertEqual((rows[0]["team_id"],rows[0]["league_points"],rows[1]["league_points"]),("A",5,1))
    def test_season_isolation(self):
        self.assertEqual(len(competition_views([match("1"),match("2",season="2027")])),2)
    def test_h2h_reverse(self):
        rows=h2h_views([match("1"),match("2",home_id="B",away_id="A",home_name="Beta",away_name="Alpha")])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["windows"]["all"]["wins"],1)
        self.assertEqual(rows[0]["windows"]["all"]["losses"],1)
    def test_h2h_sources(self):
        self.assertEqual(len(h2h_views([match("1"),match("2",source="y")])),2)
    def test_invalid_and_future(self):
        self.assertEqual(h2h_views([match("1",status="scheduled"),match("2",sets=[[25,24]])]),[])
