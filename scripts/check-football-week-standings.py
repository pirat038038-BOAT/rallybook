"""Offline tests for the pre-kickoff ESPN table projection."""
import copy
import datetime as dt
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).parent
W = runpy.run_path(str(HERE / "football-week-standings.py"))
apply = W["apply"]
metadata = runpy.run_path(str(HERE / "football-v109-hourly-metadata.py"))["apply"]
measure = runpy.run_path(str(HERE / "football-v913-column-audit.py"))["measure"]


class Standings(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime.fromisoformat("2026-12-31T16:00:00Z")
        self.day = "2027-01-01"
        url = "https://www.espn.com/soccer/match/_/gameId/42/bravo-alpha"
        proof = dict(provider="ESPN", source=url, checkedAt="2026-12-27T12:00:00Z",
                     start="2026-12-31T17:30:00Z")
        self.row = dict(proof, id="espn-football-42", date=self.day, time="00:30",
                        status="scheduled", aId="11", bId="22", a="Alpha", b="Bravo",
                        competition="EFL Championship", kickoffConfirmed=True,
                        sourceContexts=[], standings=[None, None], priceInfo={"draw": 3.1},
                        matchMetadata=dict(proof, eventId="42", homeAwayVerified=True, teamIds=["11", "22"]))
        title = "English League Championship"
        season = "2026-27 " + title
        side = dict(teamId="11", name="Alpha", rank=2, season=season, scope=season,
                    wins=0, losses=1, points=0, views={"overall": {
                        "played": 1, "wins": 0, "draws": 0, "losses": 1, "rank": 2,
                        "points": 0, "for": 0, "against": 2, "difference": -2}})
        other = copy.deepcopy(side)
        other.update(teamId="22", name="Bravo", rank=1, wins=1, losses=0, points=2)
        other["views"]["overall"].update({"rank": 1, "wins": 1, "losses": 0,
                                          "points": 2, "for": 2, "against": 0, "difference": 2})
        self.table = dict(key="ESPN|soccer/eng.2|2026", leagueName=title, provider="ESPN",
                          source="https://site.api.espn.com/apis/v2/sports/soccer/eng.2/standings?season=2026&groups=50&limit=1000",
                          checkedAt="2026-12-30T12:00:00Z", rows=[other, side])
        self.doc = dict(sport="football", generatedAt="2026-12-31T15:00:00Z", tables=[self.table])

    def rejected(self, row=None, doc=None, duplicate=False):
        rows = [self.row if row is None else row]
        if duplicate:
            rows.append(copy.deepcopy(rows[0]))
        before = copy.deepcopy(rows)
        report = apply(rows, self.doc if doc is None else doc, self.day, self.now)
        self.assertEqual(report["fixtures"], 0)
        self.assertEqual(rows, before)

    def test_real_column_projection_and_idempotence(self):
        original, tables = copy.deepcopy(self.row), copy.deepcopy(self.doc)
        report = apply([self.row], self.doc, self.day, self.now)
        self.assertEqual(report, dict(fixtures=1, teamSides=2, contexts=1, byLeague={"eng.2": 1}))
        self.assertEqual(self.doc, tables)
        self.assertEqual({**self.row, "standings": [None, None], "sourceContexts": []}, original)
        a, b = self.row["standings"]
        self.assertEqual((a["teamId"], a["rank"], a["goalsFor"], a["goalDifference"]), ("11", 2, 0, -2))
        self.assertEqual((b["teamId"], b["rank"], b["points"]), ("22", 1, 2))
        self.assertEqual(a["checkedAt"], self.table["checkedAt"])
        self.assertEqual(b["source"], self.table["source"])
        self.assertEqual(self.row["sourceContexts"][0]["teamIds"], ["11", "22"])
        self.rejected()
        self.assertEqual(metadata([self.row], self.day, self.now)["appliedByField"], {"gender": 1, "discipline": 1})
        columns = measure([self.row], {}, self.day, self.now)["columns"]
        for key in ("rank", "points", "wins", "draws", "losses", "played", "goalsFor", "goalsAgainst", "goalDifference"):
            for side in "AB":
                self.assertEqual(columns[key + side]["available"], 1, key + side)

    def test_fixture_binding_and_conflicts(self):
        self.rejected(duplicate=True)
        for patch in (dict(id="espn-football-43"), dict(provider="Scores24"), dict(aId="22"),
                      dict(a="Other"), dict(bId="33"), dict(kickoffConfirmed=False),
                      dict(time="17:30"), dict(date="2026-12-31"), dict(gender="women"),
                      dict(sourceConflicts=True), dict(genderConflict=True), dict(supplemental=True),
                      dict(status="cancelled"), dict(competition="English League One"),
                      dict(standings=[{"rank": 2}, None]), dict(sourceContexts=[{"tableEligible": False}])):
            with self.subTest(patch=patch):
                self.rejected(row={**self.row, **patch})
        for patch in (dict(teamIds=["22", "11"]), dict(eventId="43"), dict(homeAwayVerified=False),
                      dict(checkedAt=None), dict(source="https://www.espn.com/"), dict(start="2026-12-31T17:31Z")):
            self.rejected(row=dict(self.row, matchMetadata={**self.row["matchMetadata"], **patch}))
        self.row["a"] = self.table["rows"][1]["name"] = "Alpha U19"
        self.rejected()

    def test_metadata_time_is_independent_but_cannot_follow_fixture_check(self):
        for at in ("2026-12-27T12:00:01Z", "2027-01-01T02:30:00Z", "2026-12-26T12:00:00", ""):
            self.rejected(row=dict(self.row, matchMetadata=dict(self.row["matchMetadata"], checkedAt=at)))
        self.row["matchMetadata"]["checkedAt"] = "2026-12-01T09:00:00+07:00"
        self.assertEqual(apply([self.row], self.doc, self.day, self.now)["fixtures"], 1)
        self.assertEqual(self.row["matchMetadata"]["checkedAt"], "2026-12-01T09:00:00+07:00")

    def test_reuse_only_an_exact_single_context(self):
        context = dict(provider="ESPN", source=self.row["source"], teamIds=["11", "22"],
                       feed="soccer/eng.2", leagueSlug="eng.2", seasonYear=2026,
                       tableKey=self.table["key"], leagueName="ฟุตบอลใน scoreboard รวม ESPN")
        for patch in (dict(provider="Scores24"), dict(source=self.row["source"] + "x"),
                      dict(teamIds=["22", "11"]), dict(feed="soccer/eng.1"), dict(leagueSlug="eng.1"),
                      dict(seasonYear=2025), dict(tableKey="ESPN|soccer/eng.1|2026"), dict(tableEligible=False)):
            with self.subTest(patch=patch):
                self.rejected(row=dict(self.row, sourceContexts=[{**context, **patch}]))
        self.rejected(row=dict(self.row, sourceContexts=[context, context]))
        self.row["sourceContexts"] = [copy.deepcopy(context)]
        result = apply([self.row], self.doc, self.day, self.now)
        self.assertEqual((result["fixtures"], result["contexts"]), (1, 0))
        self.assertEqual(self.row["sourceContexts"], [context])

    def test_table_scope_and_timing(self):
        self.rejected(doc=dict(self.doc, sport="basketball"))
        self.rejected(doc=dict(self.doc, tables=[self.table, self.table]))
        self.rejected(doc=dict(self.doc, generatedAt="2027-01-02T02:00Z"))
        for patch in (dict(key="ESPN|soccer/eng.2|2025"), dict(provider="Other"),
                      dict(source=self.table["source"].replace("2026", "2025")),
                      dict(checkedAt="2026-12-31T15:05Z"), dict(checkedAt="2026-12-29T08:00"),
                      dict(checkedAt="2026-12-17T17:29:59Z"), dict(leagueName="English League One")):
            with self.subTest(patch=patch):
                self.rejected(doc=dict(self.doc, tables=[{**self.table, **patch}]))
        self.now += dt.timedelta(days=1)
        self.doc["generatedAt"] = self.now.isoformat()
        self.table["checkedAt"] = self.row["start"]
        self.rejected()
        self.table["checkedAt"] = "2026-12-17T17:30:00Z"
        self.assertEqual(apply([self.row], self.doc, self.day, self.now)["fixtures"], 1)

    def test_ambiguous_or_inconsistent_rows(self):
        a, b = self.table["rows"]
        for patch in (dict(scope="Other"), dict(season="2025-26 English League Championship"),
                      dict(source="https://example.org"), dict(gender="women"), dict(name="Other"),
                      dict(teamId="33"), dict(rank=True), dict(points=3), dict(views=None)):
            self.rejected(doc=dict(self.doc, tables=[dict(self.table, rows=[a, {**b, **patch}])]))
        for patch in (dict(played=3), dict(wins=False), dict(difference=2), {"against": -2}):
            overall = {**b["views"]["overall"], **patch}
            self.rejected(doc=dict(self.doc, tables=[dict(self.table, rows=[a, dict(b, views={"overall": overall})])]))
        for extra in (a, dict(b, teamId="44"), dict(b, name="Other")):
            self.rejected(doc=dict(self.doc, tables=[dict(self.table, rows=[a, b, extra])]))
        b["rank"] = b["views"]["overall"]["rank"] = 1
        self.rejected()


    def scope(self, code, competition, title, country, gender):
        self.row.update(competition=competition, country=country, gender=gender)
        self.table.update(key=f"ESPN|soccer/{code}|2026", leagueName=title,
                          source=self.table["source"].replace("eng.2", code))
        for r in self.table["rows"]:
            r.update(scope="Regular Season", season="2026-27 " + title)

    def test_womens_table_and_explicit_competition(self):
        self.scope("aus.w.1", "A-League Women", "Australian A-League Women", "Australia", "women")
        for patch in (dict(gender="men"), dict(gender=""), dict(competition="A-League Men"),
                      dict(country="England"), dict(competition="A-League Women Cup")):
            self.rejected(row={**self.row, **patch})
        result = apply([self.row], self.doc, self.day, self.now)
        self.assertEqual(result["byLeague"], {"aus.w.1": 1})
        self.assertEqual(self.row["sourceContexts"][0]["leagueSlug"], "aus.w.1")
        self.assertEqual(self.row["gender"], "women")

    def test_short_titles_need_country_and_full_pair(self):
        self.scope("fra.1", "Ligue 1", "French Ligue 1", "France", "")
        for patch in (dict(country="Algeria"), dict(gender="women"), dict(a="Alpha U19")):
            self.rejected(row={**self.row, **patch})
        self.assertEqual(apply([self.row], self.doc, self.day, self.now)["fixtures"], 1)

    def test_cross_provider_requires_unique_native_counterpart(self):
        self.scope("eng.5", "National League", "English National League", "England", "men")
        self.row["b"] = self.table["rows"][0]["name"] = "AFC Fylde"
        self.assertEqual(apply([self.row], self.doc, self.day, self.now)["fixtures"], 1)
        sid = "a"*24
        beta = dict(provider="Betapilive", id="betapilive-football-" + sid, country="England",
                    competition="England. National League", countryBasis="league", discipline="teams",
                    aId="b"*24, bId="c"*24, a="Alpha", b="Fylde", status="scheduled",
                    start="2027-01-01T00:30:00+07:00", time="00:30", date=self.day,
                    source="https://stats.betapilive.com/football/match/alpha-fylde-" + sid,
                    checkedAt=self.now.isoformat())
        bridge = W["fill_same_fixture"]
        for patch in (dict(country="Other"), dict(a="Fylde", b="Alpha"), dict(source="https://other"),
                      dict(time="00:31"), dict(competition="England. National League North"),
                      dict(kickoffConfirmed=False), dict(standings=[{},None]), dict(gender="women")):
            self.assertEqual(bridge([self.row, {**beta, **patch}], self.day, self.now), 0)
        self.assertEqual(bridge([self.row, self.row, beta], self.day, self.now), 0)
        self.assertEqual(bridge([dict(self.row, standings=self.row["standings"][::-1]), beta], self.day, self.now), 0)
        self.assertEqual(bridge([self.row, beta], self.day, self.now), 1)
        self.assertEqual(beta["standings"][1]["teamId"], "22")
        self.assertEqual(beta["bId"], "c"*24)
        self.assertNotIn("sourceContexts", beta)
        self.assertEqual(bridge([self.row, beta], self.day, self.now), 0)

    def test_legacy_espn_clock_requires_exact_local_detail_and_native_metadata(self):
        self.row.pop("kickoffConfirmed")
        self.row["statusDetail"] = "Thu, December 31st at 12:30 PM EST"
        for change in (dict(kickoffConfirmed=False), dict(statusDetail="Thu, December 31st at 1:30 PM EST"),
                       dict(matchMetadata={}), dict(statusDetail="TBD")):
            self.rejected(row={**self.row, **change})
        self.assertEqual(apply([self.row], self.doc, self.day, self.now)["fixtures"], 1)

    def test_women_fixture_has_a_separate_namespace(self):
        self.scope("aus.w.1", "A-League Women", "Australian A-League Women", "Australia", "women")
        self.row["a"] = self.table["rows"][1]["name"] = "Western Sydney "
        self.row["b"] = self.table["rows"][0]["name"] = "Canberra United "
        self.assertEqual(apply([self.row], self.doc, self.day, self.now)["fixtures"], 1)
        sid = "a"*24
        target = dict(provider="Betapilive", id="betapilive-football-" + sid, country="Australia",
                      competition="Australia. A League. Women", countryBasis="league", discipline="teams",
                      aId="b"*24, bId="c"*24, a="Western Sydney Wanderers (Women)", b="Canberra United (Women)",
                      status="scheduled", gender="women", start="2027-01-01T00:30:00+07:00", time="00:30",
                      date=self.day, source="https://stats.betapilive.com/football/match/women-" + sid,
                      checkedAt=self.now.isoformat())
        for change in (dict(gender="men"), dict(gender=""), dict(a="Western Sydney"),
                       dict(competition="Australia. A League")):
            self.assertEqual(W["fill_same_fixture"]([self.row, dict(target, **change)], self.day, self.now), 0)
        self.assertEqual(W["fill_same_fixture"]([self.row, target], self.day, self.now), 1)
        self.assertEqual(target["standingsEvidence"]["sourceTeamIds"], ["11", "22"])


if __name__ == "__main__":
    unittest.main()
