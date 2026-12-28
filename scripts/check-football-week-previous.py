"""Offline regression tests for the missing-only previous-season projection."""
import copy
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).parent
P = runpy.run_path(str(HERE / "football-week-previous.py"))
sample = runpy.run_path(str(HERE / "check-football-week-standings.py"))
audit = runpy.run_path(str(HERE / "football-v913-column-audit.py"))["measure"]


def edition(code, first=11):
    title = next(iter(P["TABLE"]["TITLES"][code]))
    teams = {}
    for scope, size in P["groups"](code, 2026).items():
        for rank in range(1, size + 1):
            teams[str(len(teams) + first)] = [[rank, scope]]
    return dict(source=f"https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings?season=2025&groups=50&limit=1000",
                season="2025-26 " + title, end="2026-07-01T00:00:00Z",
                checkedAt="2026-11-27T12:00:00Z", teams=teams)


class Previous(unittest.TestCase):
    def setUp(self):
        self.fixture = sample["Standings"]()
        self.fixture.setUp()
        self.fixture.scope("eng.5", "National League", "English National League", "England", "men")
        self.day, self.now = self.fixture.day, self.fixture.now
        self.source, self.tables = self.fixture.row, self.fixture.doc
        self.source["b"] = self.fixture.table["rows"][0]["name"] = "AFC Fylde"
        P["TABLE"]["apply"]([self.source], self.tables, self.day, self.now)
        sid = "a" * 24
        self.target = dict(provider="Betapilive", id="betapilive-football-" + sid, country="England",
                           competition="England. National League", countryBasis="league", discipline="teams",
                           aId="b"*24, bId="c"*24, a="Alpha", b="Fylde", status="scheduled",
                           start="2027-01-01T00:30:00+07:00", time="00:30", date=self.day,
                           source="https://stats.betapilive.com/football/match/alpha-fylde-" + sid,
                           checkedAt=self.now.isoformat())
        self.rows = [self.source, self.target]
        self.assertEqual(P["TABLE"]["fill_same_fixture"](self.rows, self.day, self.now), 1)
        self.form = {"matches": {}}
        self.key = "ESPN|soccer/eng.5|2026"
        self.prior = {self.key: edition("eng.5")}

    def apply(self, rows=None, prior=None):
        args = (rows if rows is not None else self.rows, self.prior if prior is None else prior, self.tables)
        saved = copy.deepcopy(args)
        result = P["apply"](args[0], self.form, args[1], self.day, self.now, args[2])
        self.assertEqual(args, saved)
        return result

    def test_identity_preserving_bridge_and_idempotence(self):
        self.assertEqual(self.apply(), dict(previousRankSides=4, previousEspnSides=2,
                                           previousBridgedSides=2, priorDivisionSides=0))
        bound = self.form["matches"][self.target["id"]]
        self.assertEqual(bound["ids"], ["b"*24, "c"*24])
        self.assertEqual(bound["start"], self.target["start"])
        self.assertEqual([v["sourceTeamId"] for v in bound["previous"]], ["11", "22"])
        self.assertEqual([v["rank"] for v in bound["previous"]], [1, 12])
        measured = audit(self.rows, self.form["matches"], self.day, self.now)["columns"]
        self.assertEqual([measured["previousRank"+k]["available"] for k in "AB"], [2, 2])
        saved = copy.deepcopy(self.form)
        self.assertFalse(any(self.apply().values()))
        self.assertEqual(self.form, saved)

    def test_women_date_only_archive_must_have_already_ended(self):
        code = "aus.w.1"
        key = "ESPN|soccer/aus.w.1|2026"
        table = dict(edition(code), end="2026-07-01")
        self.assertEqual(P["closed_table"]({key: table}, code, 2026, self.now), table)
        table["checkedAt"] = "2026-07-01T21:00:00Z"
        self.assertIsNone(P["closed_table"]({key: table}, code, 2026, self.now))

    def test_portuguese_prior_requires_both_native_id_and_article(self):
        native = dict(country="Portugal", competition="Liga Portugal", sourceContexts=[{"leagueSlug":"por.1"}],
                      id="espn-football-42", aId="552", a="Maritimo", start=self.source["start"])
        rows = [dict(teamId=str(i), name=str(i), played=34, rank=i) for i in range(1,19)]
        rows[0].update(teamId="C.S._Marítimo", name="Marítimo")
        prior = dict(checkedAt=self.now.isoformat(), asOf=None, rows=rows)
        league = dict(snapshot=lambda *args:prior, attributes=lambda t:{"checkedAt":t["checkedAt"]})
        def rank():
            return P["portuguese_rank"](native, 0, 2026, league, {"prior":prior}, self.now)
        self.assertEqual(rank()["rank"], 1)
        native["aId"] = "553"
        self.assertIsNone(rank())
        native["aId"] = "552"
        rows[0]["teamId"] = "Marítimo"
        self.assertIsNone(rank())
        rows[0]["teamId"] = "C.S._Marítimo"
        rows[-1]["played"] = 33
        self.assertIsNone(rank())

    def test_scores24_portugal_requires_its_own_provider_ids(self):
        native = dict(provider="Scores24",country="Portugal",competition="Liga Portugal",
                      sourceContexts=[{"leagueSlug":"portugal-primeira-liga"}],id="scores24-football-teams",
                      aId="3007",a="Maritimo Madeira",start=self.source["start"])
        rows = [dict(teamId=str(i),name=str(i),played=34,rank=i) for i in range(1,19)]
        rows[0].update(teamId="C.S._Marítimo",name="Marítimo")
        league = dict(snapshot=lambda *args:dict(checkedAt=self.now.isoformat(),asOf=None,rows=rows),attributes=lambda t:{})
        def read():
            return P["portuguese_rank"](native,0,2026,league,{"prior":1},self.now)
        self.assertEqual(read()["rank"],1)
        native.update(aId="552",a="Maritimo")
        self.assertIsNone(read())

    def test_previous_evidence_must_be_complete(self):
        t = self.prior[self.key]
        teams = t["teams"]
        partial = dict(teams)
        partial.pop("34")
        for patch in (dict(currentSeason=True), dict(checkedAt="2026-04-01T00:00:00Z"),
                      dict(end="2027-01-01T00:00:00Z"), dict(checkedAt="2029-01-01T00:00:00Z"),
                      dict(season="2024-25 English National League"), dict(teams=partial),
                      dict(source=t["source"].replace("eng.5", "eng.4")),
                      dict(teams={**teams, "22": teams["11"]}), dict(teams={**teams,"11":[[True,"Invalid"]]})):
            with self.subTest(patch=patch):
                self.assertFalse(any(self.apply(prior={self.key:{**t, **patch}}).values()))
        self.assertEqual(self.form["matches"], {})

    def test_never_replace_existing_form_or_rebind_recycled_event(self):
        entry = dict(ids=["b"*24, "c"*24], start=self.target["start"], records=[[3,2,0],[1,0,3]],
                     previous=[{"rank": 7, "basis": "existing"}, None])
        original = copy.deepcopy(entry)
        self.form["matches"][self.target["id"]] = entry
        self.assertEqual(self.apply()["previousBridgedSides"], 1)
        out = self.form["matches"][self.target["id"]]
        self.assertEqual(out["previous"][0], original["previous"][0])
        self.assertEqual(out["records"], original["records"])
        for patch in (dict(ids=["c"*24, "b"*24]), dict(start="2027-01-01T02:30Z"), dict(previous=[None])):
            self.form["matches"][self.target["id"]] = {**original, **patch}
            before = copy.deepcopy(self.form)
            self.assertEqual(self.apply()["previousBridgedSides"], 0)
            self.assertEqual(self.form, before)

    def test_ambiguous_bridge_and_modified_proof(self):
        for rows in ([self.target], [self.target, self.source, self.source],
                     [self.source, self.target, self.target], [self.target, self.source, dict(self.source, id="other")]):
            self.assertEqual(self.apply(rows)["previousBridgedSides"], 0)
        proof = self.target["standingsEvidence"]
        for patch in (dict(sourceMatchId="espn-football-43"), dict(sourceTeamIds=["22", "11"]),
                      dict(sourceNames=["AFC Fylde", "Alpha"]), dict(dailyBinding={}), dict(source="https://other"),
                      dict(checkedAt="2027-01-02T13:00Z")):
            target = dict(self.target, standingsEvidence={**proof, **patch})
            self.assertEqual(self.apply([self.source, target])["previousBridgedSides"], 0)
        for patch in (dict(competition="England. National League South"), dict(gender="women"),
                      dict(supplemental=True), dict(standings=self.target["standings"][::-1]),
                      dict(sourceConflicts=True), dict(start="2027-01-01T01:30:00+07:00")):
            target = {**self.target, **patch}
            self.assertEqual(self.apply([self.source, target])["previousBridgedSides"], 0)
        self.assertNotIn(self.target["id"], self.form["matches"])

    def test_adjacent_division_kept_separate(self):
        self.prior[self.key] = edition("eng.5", 100)
        self.prior["ESPN|soccer/eng.4|2026"] = edition("eng.4")
        self.assertEqual(self.apply()["priorDivisionSides"], 4)
        for entry in self.form["matches"].values():
            self.assertNotIn("previous", entry)
            self.assertEqual([s["rank"] for s in entry["priorDivision"]], [1,12])
            self.assertEqual(entry["priorDivision"][0]["league"], "English League Two")
            self.assertEqual(entry["priorDivision"][0]["country"], "England")
        self.assertFalse(any(self.apply().values()))

    def test_ambiguous_nonadjacent_or_missing_division_rejected(self):
        tier = "ESPN|soccer/eng.4|2026"
        empty = {self.key:edition("eng.5", 100)}
        far = {"ESPN|soccer/eng.3|2026":edition("eng.3")}
        self.assertFalse(any(self.apply(prior={**empty, **far}).values()))
        complete = edition("eng.4")
        for prior in ({**empty, **far, tier:complete}, {tier:complete},
                      {**empty, tier:dict(complete, currentSeason=True)},
                      {**empty, tier:dict(complete, season="2024-25 English League Two")},
                      {**empty, "ESPN|soccer/ita.1|2026":edition("ita.1")}):
            self.assertFalse(any(self.apply(prior=prior).values()))
        for patch in (dict(gender="women"), dict(country="France"), dict(kickoffConfirmed=False)):
            self.assertFalse(any(self.apply([{**self.source, **patch}], {**empty, tier:complete}).values()))

    def test_other_provider_table_cannot_supply_espn_ids(self):
        self.fixture.setUp()
        self.source, self.tables = self.fixture.row, self.fixture.doc
        self.fixture.scope("por.1", "Liga Portugal", "Portuguese Primeira Liga", "Portugal", "men")
        self.source["sourceContexts"] = []
        self.source["standings"] = [
            dict(provider="Scores24", name=self.source[k], teamId=tid, checkedAt=self.now.isoformat(),
                 source="https://scores24.live/en/soccer/l-portugal-primeira-liga/standings",
                 league="Liga Portugal 26/27", scope="Liga Portugal 26/27",
                 season="Primeira Liga 2026-2027", gender="men")
            for k,tid in (("a","1001"),("b","1002"))]
        self.prior = {"ESPN|soccer/por.1|2026":edition("por.1")}
        self.assertEqual(self.apply([self.source])["previousRankSides"], 2)
        entry = self.form["matches"][self.source["id"]]
        self.assertEqual([s["sourceTeamId"] for s in entry["previous"]], ["11", "22"])
        self.form = {"matches":{}}
        self.fixture.table["rows"][1]["teamId"] = "1001"
        self.assertFalse(any(self.apply([self.source]).values()))

    def test_french_and_spanish_adjacent_editions(self):
        for current, other, country, label, league in (
                ("esp.1", "esp.2", "Spain", "LALIGA", "Spanish LALIGA"),
                ("esp.2", "esp.1", "Spain", "LALIGA 2", "Spanish LALIGA 2"),
                ("fra.1", "fra.2", "France", "Ligue 1", "French Ligue 1"),
                ("fra.2", "fra.1", "France", "Ligue 2", "French Ligue 2")):
            with self.subTest(division=current):
                self.fixture.setUp()
                self.fixture.scope(current, label, league, country, "men")
                row, self.tables = self.fixture.row, self.fixture.doc
                P["TABLE"]["apply"]([row], self.tables, self.day, self.now)
                self.form = {"matches": {}}
                closed = edition(other)
                if other == "fra.2":
                    for entries in closed["teams"].values():
                        entries[0][1] += "\r\n"
                self.prior = {f"ESPN|soccer/{current}|2026":edition(current, 100),
                              f"ESPN|soccer/{other}|2026":closed}
                self.assertEqual(self.apply([row])["priorDivisionSides"], 2)
                result = self.form["matches"][row["id"]]["priorDivision"]
                self.assertEqual([r["leagueSlug"] for r in result], [other,other])
                self.assertNotIn("\r", result[0]["scope"])
                self.form = {"matches": {}}
                closed["teams"]["11"][0][1] += " Playoffs"
                self.assertFalse(any(self.apply([row]).values()))

    def test_indian_super_league_requires_all_fourteen_places(self):
        self.fixture.setUp()
        self.fixture.scope("ind.1", "Indian Super League", "Indian Super League", "India", "")
        row, self.tables = self.fixture.row, self.fixture.doc
        P["TABLE"]["apply"]([row], self.tables, self.day, self.now)
        t = edition("ind.1")
        self.prior = {"ESPN|soccer/ind.1|2026":t}
        self.assertEqual(self.apply([row])["previousRankSides"], 2)
        self.form = {"matches": {}}
        del t["teams"]["24"]
        self.assertFalse(any(self.apply([row]).values()))

    def test_welsh_venue_requires_verified_english_home_club(self):
        self.fixture.setUp()
        self.fixture.scope("eng.2", "EFL Championship", "English League Championship", "Wales", "men")
        row, self.tables = self.fixture.row, self.fixture.doc
        row["a"] = self.fixture.table["rows"][1]["name"] = "Wrexham"
        self.prior = {"ESPN|soccer/eng.2|2026":edition("eng.2", 100),
                      "ESPN|soccer/eng.3|2026":edition("eng.3")}
        wrong_id = copy.deepcopy(row)
        P["TABLE"]["apply"]([wrong_id], self.tables, self.day, self.now)
        self.assertFalse(any(self.apply([wrong_id]).values()))
        row["aId"] = row["matchMetadata"]["teamIds"][0] = self.fixture.table["rows"][1]["teamId"] = "352"
        P["TABLE"]["apply"]([row], self.tables, self.day, self.now)
        self.assertEqual(self.apply([row])["priorDivisionSides"], 1)
        rank = self.form["matches"][row["id"]]["priorDivision"][1]
        self.assertEqual((rank["country"], rank["leagueSlug"]), ("Wales", "eng.3"))


    def test_short_name_requires_two_observations_of_the_native_id(self):
        self.fixture.setUp()
        self.fixture.scope("bel.1", "Belgian Pro League", "Belgian Pro League", "Belgium", "")
        row, self.tables = self.fixture.row, self.fixture.doc
        P["TABLE"]["apply"]([row], self.tables, self.day, self.now)
        row["a"] = "Short Alpha"
        self.prior = {"ESPN|soccer/bel.1|2026":edition("bel.1")}
        self.assertFalse(any(self.apply([row]).values()))
        row["standings"][0]["aliases"] = ["Alpha","Short Alpha"]
        self.assertEqual(self.apply([row])["previousRankSides"], 2)
        ranks = self.form["matches"][row["id"]]["previous"]
        self.assertEqual([r["scope"] for r in ranks], ["Champions Playoffs", "Europe Playoffs"])
        self.form = {"matches":{}}
        self.fixture.table["rows"][1]["teamId"] = "43"
        self.assertFalse(any(self.apply([row]).values()))


if __name__ == "__main__":
    unittest.main()
