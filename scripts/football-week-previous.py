"""Fill previous-rank cells from complete, closed editions of the same league.

The current season supplies competition identity only. Scores24 IDs never
enter an ESPN lookup. A verified result in an adjacent tier is kept separate
from the same-division rank and makes no claim about why a club changed tiers.
"""
from collections import Counter, defaultdict
import datetime as dt
from pathlib import Path
import re
import runpy

TABLE = runpy.run_path(str(Path(__file__).with_name("football-week-standings.py")))
stamp = TABLE["instant"]

# Reviewed prior editions for the additional cross-source paths. Reject a
# partial table even when all rows that happen to be present have ranks.
def groups(code, year):
    short = f"{year-1}-{year % 100:02}"
    return {
        "eng.1": {f"English Premier League {year-1}-{year}": 20},
        "eng.2": {f"{short} English League Championship": 24},
        "eng.3": {f"{year-1}-{year} English League One": 24},
        "eng.4": {f"{year-1}-{year} English League Two": 24},
        "esp.1": {f"{short} LALIGA": 20},
        "esp.2": {f"{year-1}-{year} Spanish LALIGA 2": 22},
        "fra.1": {f"French Ligue 1 {short}": 18},
        "fra.2": {f"{year-1}/{year} French Ligue 2": 18},
        "ind.1": {f"{short} ISL": 14},
        "sco.1": {f"{short} Scottish Premiership": 12},
        "sco.2": {f"{year-1}-{year} Scottish Championship": 10},
        "ita.2": {f"{year-1}-{year} Italian Serie B": 20},
        "eng.5": {f"{year-1}/{year} English Nationwide Con": 24},
        "ita.1": {f"{year-1}-{year} Italian Serie A": 20},
        "por.1": {f"{year-1}-{year} Portuguese Liga": 18},
        "aus.1": {f"{short} A-League Men": 12},
        "bel.1": {"Champions Playoffs": 6, "Europe Playoffs": 6, "Relegation Playoffs": 4},
    }.get(code)


def closed_table(prior, code, year, now):
    expected = groups(code, year)
    table = prior.get(f"ESPN|soccer/{code}|{year}")
    if not expected or not isinstance(table, dict):
        return
    teams = table.get("teams")
    end, checked = stamp(table.get("end")), stamp(table.get("checkedAt"))
    url = (f"https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings"
           f"?season={year-1}&groups=50&limit=1000")
    seasons = {f"{year-1}-{year % 100:02} {name}" for name in TABLE["TITLES"][code]}
    if (table.get("source") != url or table.get("currentSeason", False) is not False
            or not isinstance(table.get("season"), str) or table["season"] not in seasons
            or not end or end.year != year or not 4 <= end.month <= 7 or not checked
            or not end < checked <= now or not isinstance(teams, dict)
            or len(teams) != sum(expected.values())):
        return
    places = set()
    for team, entries in teams.items():
        if (not isinstance(team, str) or not re.fullmatch(r"[1-9][0-9]*", team)
                or not isinstance(entries, list) or len(entries) != 1
                or not isinstance(entries[0], list) or len(entries[0]) != 2):
            return
        rank, scope = entries[0]
        # The retained Ligue 2 group label sometimes ends in a line break.
        if code == "fra.2" and isinstance(scope, str):
            scope = scope.removesuffix("\r\n")
        if (type(rank) is not int or not isinstance(scope, str)
                or not 1 <= rank <= expected.get(scope, 0) or (scope, rank) in places):
            return
        places.add((scope, rank))
    return table


def native_pair(row, index, day, now):
    """Validate a retained ESPN pair independently of the displayed standings."""
    candidates = index.get(row["competition"], [])
    direct = TABLE["bound_snapshot"](row, day, now, prior_only=True)
    if direct:
        return direct
    if len(candidates) != 1:
        return
    table, code, year, _ = candidates[0]
    pair = row.get("standings")
    probe = dict(row, standings=[None, None])
    if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(s, dict) for s in pair):
        return
    if all(s.get("provider") == "ESPN" for s in pair):
        # ESPN sometimes displays a short name (e.g. OH Leuven) alongside
        # the official full name. Require both names on the same native ID.
        for key, s in zip(("a", "b"), pair):
            if row.get(key) == s.get("name"):
                continue
            aliases = s.get("aliases")
            if (not isinstance(s.get("name"), str) or not isinstance(aliases, list)
                    or row.get(key) not in aliases or s["name"] not in aliases
                    or any(t.get("name") == row[key] and t.get("teamId") != s.get("teamId") for t in table["rows"])):
                return
            probe[key] = s["name"]
        if not TABLE["bound_snapshot"](dict(probe, standings=pair), day, now, prior_only=True):
            return
    else:
        # Explicitly distinguish the short titles Serie A and Liga Portugal
        # from other countries, divisions, cups and secondary teams.
        scope = {"ita.1": ("Italy", "italy-serie-a", "Serie A", "Serie A"),
                 "por.1": ("Portugal", "portugal-primeira-liga", "Liga Portugal", "Primeira Liga")}.get(code)
        if not scope:
            return
        country, slug, title, season = scope
        url = f"https://scores24.live/en/soccer/l-{slug}/standings"
        label = f"{title} {year % 100:02}/{(year + 1) % 100:02}"
        if row.get("country") != country or pair[0].get("teamId") == pair[1].get("teamId"):
            return
        for key, s in zip(("a", "b"), pair):
            at = stamp(s.get("checkedAt"))
            if (s.get("provider") != "Scores24" or s.get("source") != url or s.get("name") != row.get(key)
                    or s.get("season") != f"{season} {year}-{year+1}" or s.get("gender") != "men"
                    or s.get("league") != label or s.get("scope") != label or not s.get("teamId")
                    or not at or at > now or at >= stamp(row["start"]) or s["checkedAt"] != pair[0].get("checkedAt")):
                return
    if TABLE["recover_pair"](probe, candidates, day, now, prior_only=True):
        return probe


def bridge(row, source, day, now):
    """Recheck the stored bridge against the original ESPN event and both teams."""
    proof = row.get("standingsEvidence")
    key = TABLE["beta_key"](row, day, now)
    if not key or not isinstance(proof, dict) or not source:
        return
    at = stamp(proof.get("checkedAt"))
    verified = TABLE["bound_snapshot"](source, day, now, prior_only=True)
    if not verified or not at or not at <= stamp(source["checkedAt"]) <= now or at >= key[1]:
        return
    context = verified["sourceContexts"][0]
    fields = ("id", "aId", "bId", "a", "b", "start", "competition", "country", "source")
    if (key != (context["leagueSlug"], stamp(source["start"]), source["a"], source["b"])
            or source.get("country") != row["country"] or source["status"] != row["status"]
            or proof.get("basis") != "verified_espn_fixture_exact_league_kickoff_ordered_names"
            or proof.get("dailyBinding") != {k: row[k] for k in fields}
            or proof.get("sourceMatchId") != source["id"] or proof.get("source") != source["source"]
            or proof.get("sourceTeamIds") != [source["aId"], source["bId"]]
            or proof.get("sourceNames") != [source["a"], source["b"]]
            or row.get("standings") != verified["standings"]):
        return
    return verified


def usable(row, day):
    fields = ("id", "aId", "bId", "a", "b", "competition", "country", "source", "start")
    if (not isinstance(row, dict) or row.get("date") != day or row.get("sport", "football") != "football"
            or not all(isinstance(row.get(k), str) and row[k].strip() for k in fields)
            or row.get("provider") not in ("ESPN", "Betapilive")
            or row.get("status") not in ("scheduled", "live", "completed") or not stamp(row["start"])
            or any(row.get(k) for k in ("supplemental", "conflict", "sourceConflicts", "mappingConflict",
                                        "genderConflict", "competitionConflict", "virtual", "simulated"))):
        return False
    others = row.get("alsoReportedBy", [])
    return isinstance(others, list) and all(isinstance(r, dict) and not r.get("mappingConflict") for r in others)


# Ordered senior men's league systems whose preceding full editions can be
# validated by exact table size and scope. Cups and other tiers are excluded.
SYSTEMS = {
    "eng": ("England", ("eng.1", "eng.2", "eng.3", "eng.4", "eng.5")),
    "sco": ("Scotland", ("sco.1", "sco.2")),
    "ita": ("Italy", ("ita.1", "ita.2")),
    "esp": ("Spain", ("esp.1", "esp.2")),
    "fra": ("France", ("fra.1", "fra.2")),
}


def adjacent_rank(native, team, prior, verified, year):
    code = native["sourceContexts"][0]["leagueSlug"]
    country, tiers = SYSTEMS.get(code.split(".")[0], (None, ()))
    # A Welsh home venue does not change the league. Require a reviewed
    # native home ID, club label and the verified English event context.
    welsh_home = (country == "England" and native.get("country") == "Wales"
                  and (native.get("aId"), native.get("a")) in {
                      ("352", "Wrexham"), ("318", "Swansea City"), ("635", "Newport County")})
    if (code not in tiers or native.get("gender") not in ("men", "", None)
            or (native.get("country") != country and not welsh_home) or team in verified[code]["teams"]):
        return
    # An ambiguous or unverified competing occurrence cannot be resolved by
    # taking whichever division happens to be encountered first.
    hits = []
    for slug in tiers:
        table = prior.get(f"ESPN|soccer/{slug}|{year}")
        if not isinstance(table, dict) or not isinstance(table.get("teams"), dict):
            continue
        if team in table["teams"]:
            hits.append(slug)
    if len(hits) != 1 or abs(tiers.index(hits[0]) - tiers.index(code)) != 1:
        return
    slug = hits[0]
    table = verified.get(slug)
    if not table or stamp(table["checkedAt"]) >= stamp(native["start"]):
        return
    rank, scope = table["teams"][team][0]
    return dict(rank=rank, scope=scope.rstrip("\r\n"), season=table["season"], source=table["source"],
                league=table["season"].split(" ", 1)[1], country=native["country"], leagueSlug=slug,
                currentLeagueSlug=code, sourceMatchId=native["id"], sourceTeamId=team,
                checkedAt=table["checkedAt"], basis="closed_adjacent_espn_division")


def apply(rows, form, prior, day, now, retained=None):
    """Add only missing slots, retaining both provider-specific ID namespaces."""
    stats = dict(previousRankSides=0, previousEspnSides=0, previousBridgedSides=0, priorDivisionSides=0)
    if (not isinstance(form, dict) or not isinstance(form.get("matches"), dict)
            or form.get("date", day) != day or form.get("sport", "football") != "football"
            or not isinstance(prior, dict) or not isinstance(rows, list) or now.utcoffset() is None):
        return stats
    date = dt.date.fromisoformat(day)
    year = date.year if date.month >= 7 else date.year - 1
    index = TABLE["tables_by_title"](retained, date, now)
    verified = {code: closed_table(prior, code, year, now) for code in TABLE["TITLES"]}
    ids = Counter(r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str))
    sources, targets = defaultdict(list), defaultdict(list)
    valid = [r for r in rows if usable(r, day)]
    for row in valid:
        if row["provider"] == "ESPN":
            for code, _ in TABLE["BETA_LEAGUES"].values():
                if row["competition"] in TABLE["TITLES"][code] | TABLE["DISPLAY"].get(code, set()):
                    sources[code, stamp(row["start"]), row["a"], row["b"]].append(row)
        else:
            key = TABLE["beta_key"](row, day, now)
            if key:
                targets[key].append(row)

    for row in valid:
        mid = row["id"]
        if ids[mid] != 1:
            continue
        base = dict(ids=[row["aId"], row["bId"]], start=row["start"])
        stored = form["matches"].get(mid, base)
        if not isinstance(stored, dict) or any(stored.get(k) != v for k, v in base.items()):
            continue
        old = stored.get("previous", [None, None])
        if not isinstance(old, list) or len(old) != 2 or None not in old:
            continue
        if row["provider"] == "ESPN":
            native = native_pair(row, index, day, now)
            counter = "previousEspnSides"
        else:
            key = TABLE["beta_key"](row, day, now)
            if not key or len(targets[key]) != 1 or len(sources[key]) != 1:
                continue
            source = sources[key][0]
            if ids[source["id"]] != 1:
                continue
            native = bridge(row, source, day, now)
            counter = "previousBridgedSides"
        if native is None:
            continue
        ctx = native["sourceContexts"][0]
        table = verified.get(ctx["leagueSlug"])
        if not table or stamp(table["checkedAt"]) >= stamp(row["start"]):
            continue
        other = stored.get("priorDivision", [None, None])
        if not isinstance(other, list) or len(other) != 2:
            continue
        result, adjacent = old.copy(), other.copy()
        for i, team in enumerate(ctx["teamIds"]):
            if old[i] is not None or other[i] is not None:
                continue
            if team not in table["teams"]:
                adjacent[i] = adjacent_rank(native, team, prior, verified, year)
                stats["priorDivisionSides"] += int(adjacent[i] is not None)
                continue
            rank, scope = table["teams"][team][0]
            result[i] = dict(rank=rank, scope=scope.rstrip("\r\n"), season=table["season"], source=table["source"],
                             basis="closed_same_league_native_espn_team", checkedAt=table["checkedAt"],
                             sourceMatchId=native["id"], sourceTeamId=team, tableKey=ctx["tableKey"])
            stats[counter] += 1
            stats["previousRankSides"] += 1
        if result != old or adjacent != other:
            updated = dict(stored)
            if result != old:
                updated["previous"] = result
            if adjacent != other:
                updated["priorDivision"] = adjacent
            form["matches"][mid] = updated
    return stats
