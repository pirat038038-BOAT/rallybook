"""Offline fixture stage and matchweek normalization."""
import datetime as dt
import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name("football-data-free-recovery.py")))
class Rounds(unittest.TestCase):
    def test_stage(self):
        for stage,expected in (("ROUND_OF_32","Round of 32"),("LAST_16","Round of 16"),("QUARTER_FINALS","Quarter-finals"),("SEMI_FINALS","Semi-finals"),("FINAL","Final"),("THIRD_PLACE","Third-place play-off")):
            self.assertEqual(M["fixture_round"]({"stage":stage}),expected)
    def test_matchday(self):
        for stage,expected in (("REGULAR_SEASON","Matchweek 12"),("LEAGUE_STAGE","League stage matchday 12"),("GROUP_STAGE","Group stage matchday 12")):
            self.assertEqual(M["fixture_round"]({"stage":stage,"matchday":12}),expected)
        for value in (None,True,0,101,"12",12.5):
            self.assertIsNone(M["fixture_round"]({"stage":"REGULAR_SEASON","matchday":value}))
        self.assertIsNone(M["fixture_round"]({"stage":"UNKNOWN","matchday":12}))
    def test_feed_normalization(self):
        raw={"matches":[{"id":42,"competition":{"code":"PL","name":"Premier League"},"utcDate":"2026-12-08T15:00:00Z","homeTeam":{"id":1,"name":"Team A"},"awayTeam":{"id":2,"name":"Team B"},"status":"TIMED","stage":"REGULAR_SEASON","matchday":15}]}
        rows=M["normalize_matches"](raw,dt.date(2026,12,8),"2026-12-08T14:00:00+00:00")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["round"],"Matchweek 15")
        raw["matches"][0].pop("stage")
        self.assertIsNone(M["normalize_matches"](raw,dt.date(2026,12,8),"2026-12-08T14:00:00+00:00")[0]["round"])
if __name__=="__main__":unittest.main()
