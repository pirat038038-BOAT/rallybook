import unittest
from volleyball_players import player_views
from volleyball_points import point_views

def match(i="m",**kw):
    return dict(dict(id=i,source="x",home_id="A",away_id="B",home_name="Alpha",away_name="Beta",status="finished",start_at="2026-11-30T10:00:00Z",sets=[[25,0],[25,0],[25,0]]),**kw)

class PlayerPointTests(unittest.TestCase):
    def test_missing_not_zero(self):
        p=dict(source="x",player_id="p",appearances=[dict(match_id="m",team_id="A",points=0)])
        r=player_views([match()],[p])[0]
        self.assertEqual(r["windows"]["5"]["metrics"]["points"]["average"],0)
        self.assertIsNone(r["windows"]["5"]["metrics"]["aces"]["average"])
        self.assertIsNone(r["current_team"])
    def test_source_scope(self):
        p=dict(source="y",player_id="p",appearances=[dict(match_id="m",team_id="A",points=4)])
        self.assertEqual(player_views([match()],[p])[0]["appearances"],[])
    def test_history_and_correction(self):
        p=dict(source="x",player_id="p",appearances=[dict(match_id="m",team_id="A",points=4)])
        old=player_views([match()],[p])
        p["appearances"][0]["points"]=5
        new=player_views([match()],[p],old)[0]
        self.assertEqual(len(new["appearances"]),1)
        self.assertEqual(new["windows"]["all"]["metrics"]["points"]["total"],5)
    def test_current_team_not_inferred(self):
        p=dict(source="x",player_id="p",current_team=dict(team_id="C",name="Gamma",as_of="2026-12-01T00:00:00Z"),appearances=[dict(match_id="m",team_id="A")])
        r=player_views([match()],[p])[0]
        self.assertEqual(r["current_team"]["team_id"],"C")
        self.assertEqual(r["observed_teams"][0]["team_id"],"A")
    def test_complete_rally(self):
        r,bad=point_views([match()],[dict(match_id="m",source="x",set=1,scores=[[i,0] for i in range(1,26)])])
        self.assertEqual(bad,0)
        self.assertTrue(r[0]["complete"])
        self.assertEqual(r[0]["max_run_a"],25)
    def test_gap_rejected(self):
        r,bad=point_views([match()],[dict(match_id="m",source="x",set=1,scores=[[1,0],[3,0]])])
        self.assertEqual((r,bad),([],1))
    def test_partial_run(self):
        r,bad=point_views([match(status="live",sets=[])],[dict(match_id="m",source="x",set=1,scores=[[1,0],[1,1],[1,2],[2,2]])])
        self.assertFalse(r[0]["complete"])
        self.assertEqual((r[0]["max_run_a"],r[0]["max_run_b"]),(1,2))
    def test_wrong_final(self):
        r,bad=point_views([match(sets=[[25,1]])],[dict(match_id="m",source="x",set=1,scores=[[i,0] for i in range(1,26)])])
        self.assertEqual((r,bad),([],1))

    def test_truncated_snapshot_retains_rallies(self):
        full=dict(match_id="m",source="x",set=1,scores=[[i,0] for i in range(1,26)])
        old,_=point_views([match()],[full])
        short=dict(full,scores=full["scores"][:10])
        new,bad=point_views([match()],[short],old)
        self.assertEqual(bad,0)
        self.assertTrue(new[0]["complete"])
        self.assertEqual(new[0]["rallies"],25)
