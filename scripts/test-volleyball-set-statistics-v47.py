import gzip
import json
from pathlib import Path
import runpy
import tempfile
import unittest

from volleyball_set_statistics_v47 import result, select, source_match, summarize
from volleyball_source_integration_v2 import _stamp

builder = runpy.run_path(str(Path(__file__).with_name("build-volleyball-set-analysis.py")))
DAY = "2026-12-12"
NOW = _stamp("2026-12-12T12:00:00Z")

def fixture(**override):
    return dict({
        "id": "synthetic-1", "provider": "ESPN", "source": "https://example.invalid/game",
        "aId": "1", "bId": "2", "a": "A", "b": "B", "gender": "women", "discipline": "teams",
        "competition": "League", "country": "TH", "date": DAY, "start": "2026-12-11T17:30:00Z",
        "checkedAt": "2026-12-12T02:00:00Z", "status": "completed", "score": ["3", "2"], "winner": 1,
        "periodScores": [[22, 26, 18, 25, 17], [25, 24, 25, 19, 15]]
    }, **override)

class SetStatistics(unittest.TestCase):
    def test_indoor_comeback_deuce_and_away_orientation(self):
        match, rejection = source_match(fixture(), DAY, NOW, "indoor")
        self.assertIsNone(rejection)
        a, b = [team[0] for team in match["teams"]]
        home = summarize(select([match], team=a, opponent=b, side="home", as_of=NOW.isoformat()))
        away = summarize(select([match], team=b, opponent=a, side="away", as_of=NOW.isoformat()))
        self.assertEqual((home["matches"], home["sets_won"], home["sets_played"], home["wins"]), (1, 3, 5, 1))
        self.assertEqual((home["deuce_sets"], home["deuce_wins"], home["comebacks"]), (2, 2, 1))
        self.assertEqual((home["points_for"], home["points_against"], home["point_differential"]), (108, 108, 0))
        self.assertEqual((home["after_first_loss_pct"], away["after_first_win_pct"]), (100, 0))
        self.assertEqual(away["score_distribution"], {"2-3": 1})
        self.assertEqual(len(home["by_set"]), 5)

    def test_beach_and_verified_formats_only(self):
        beach = fixture(discipline="beach", score=[2, 1], periodScores=[[21, 19, 15], [18, 21, 11]])
        match, rejection = source_match(beach, DAY, NOW, "beach")
        self.assertIsNone(rejection)
        data = summarize(select([match], team=match["teams"][0][0], as_of=NOW.isoformat()))
        self.assertEqual((data["points_sets"], data["deciding_wins"]), (3, 1))
        self.assertEqual(source_match(beach, DAY, NOW, "indoor")[1], "unverified_format")
        with self.assertRaises(ValueError):
            result(2, 0, "other")

    def test_missing_and_conflicting_scores_stay_unknown(self):
        no_sets, _ = source_match(fixture(periodScores=None), DAY, NOW, "indoor")
        partial, _ = source_match(fixture(id="other", periodScores=[[25], [20]]), DAY, NOW, "indoor")
        conflict, _ = source_match(fixture(id="conflict", periodScoreConflict=True), DAY, NOW, "indoor")
        data = summarize(select([no_sets, partial, conflict], team=no_sets["teams"][0][0], as_of=NOW.isoformat()))
        self.assertEqual((data["matches"], data["set_missing"], data["set_invalid"]), (3, 1, 2))
        self.assertIsNone(data["points_for"])
        self.assertIsNone(data["after_first_win_pct"])
        self.assertEqual(source_match(fixture(winner=2), DAY, NOW, "indoor")[1], "invalid_final_result")
        self.assertEqual(source_match(fixture(sourceConflicts=True), DAY, NOW, "indoor")[1], "source_conflict")

    def test_as_of_date_format_and_filters(self):
        context = {"provider":"ESPN","teamIds":["1","2"],"leagueSlug":"college",
                   "seasonYear":2026,"feed":"volleyball/college","tableKey":"ESPN|volleyball/college|2026"}
        match, _ = source_match(fixture(sourceContexts=[context]), DAY, NOW, "indoor")
        options = {"team":match["teams"][0][0], "as_of":NOW.isoformat()}
        self.assertEqual(match["season"], "2026")
        self.assertEqual(source_match(fixture(sourceContexts=[dict(context, teamIds=["1","3"])]), DAY, NOW, "indoor")[0]["season"], "")
        self.assertEqual(source_match(fixture(), "2026-12-11", NOW, "indoor")[1], "invalid_timestamp")
        self.assertEqual(source_match(fixture(), DAY, _stamp("2026-12-12T01:59:59Z"), "indoor")[1], "after_cutoff")
        self.assertEqual(select([match], **{**options, "as_of":"2026-12-12T01:59:59Z"}), [])
        self.assertEqual(select([match], **options, gender="men"), [])
        self.assertEqual(select([match], **options, season="2025"), [])
        self.assertEqual(len(select([dict(match, id=f"r{i}") for i in range(28)], **options, window=25,
                                    season="2026", discipline="indoor", competition="League",start=DAY,end=DAY)), 25)
        with self.assertRaises(ValueError):
            select([match], **options, start=DAY, end="2026-12-11")

    def test_duplicates_and_conflicting_aliases(self):
        match, _ = source_match(fixture(), DAY, NOW, "indoor")
        from collections import Counter
        counters = Counter()
        self.assertEqual(len(builder["select_records"]([match, match], {}, counters)), 1)
        opposite, _ = source_match(fixture(score=[2,3], winner=2, periodScores=None), DAY, NOW, "indoor")
        self.assertEqual(builder["select_records"]([match, opposite], {}, counters), [])
        reversed_match, _ = source_match(fixture(id="alt", aId="2", bId="1", provider="Other",
            score=[2,3],winner=2,periodScores=[[25,24,25,19,15],[22,26,18,25,17]]), DAY,NOW,"indoor")
        aliases = {k: ({"id":"x","date":DAY,"start":match["start"],"gender":"women","discipline":"teams","aliasIds":[match["id"],"alt"]},rev)
                   for k,rev in ((match["id"],False),("alt",True))}
        self.assertEqual(len(builder["select_records"]([match,reversed_match],aliases,counters)),1)

    def test_read_only_builder_and_retention(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for folder in builder["ARCHIVES"].values():
                (root/folder).mkdir(parents=True)
            history=root/"sports-detail/volleyball/history.json.gz"
            history.parent.mkdir(parents=True)
            history.write_bytes(gzip.compress(b'{"sport":"volleyball","matches":[],"lookup":{},"reversedAliases":[]}'))
            archive=root/builder["ARCHIVES"]["indoor"]/(DAY+".json.gz")
            archive.write_bytes(gzip.compress(json.dumps({"sport":"volleyball","date":DAY,"matches":[fixture()]}).encode()))
            before=archive.read_bytes()
            feed=builder["build"](root,NOW)
            output=history.with_name("set-analysis.json.gz")
            builder["publish"](output,feed)
            self.assertEqual(feed["meta"]["complete"],1)
            self.assertEqual(archive.read_bytes(),before)
            stable=output.read_bytes()
            archive.write_bytes(b"broken")
            invalid=builder["build"](root,NOW)
            self.assertEqual(invalid["meta"]["inventory"]["indoor"]["days"][DAY]["state"],"invalid")
            with self.assertRaises(ValueError):
                builder["publish"](output,invalid)
            self.assertEqual(output.read_bytes(),stable)

if __name__ == "__main__":
    unittest.main()
