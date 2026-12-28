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
        "aus.w.1": {"Regular Season": 11},
        "bel.1": {"Champions Playoffs": 6, "Europe Playoffs": 6, "Relegation Playoffs": 4},
    }.get(code)


def closed_table(prior, code, year, now):
    expected = groups(code, year)
    table = prior.get(f"ESPN|soccer/{code}|{year}")
    if not expected or not isinstance(table, dict):
        return
    teams = table.get("teams")
    end, checked = stamp(table.get("end")), stamp(table.get("checkedAt"))
    if code == "aus.w.1" and table.get("end") == f"{year}-07-01":
        # This archive supplies a date only. Wait until it has ended worldwide.
        end = dt.datetime(year, 7, 2, 12, tzinfo=dt.timezone.utc)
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
    if (key != TABLE["espn_key"](source, context["leagueSlug"])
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


def portuguese_rank(native, side, year, league, tables, now):
    """Reviewed article IDs for clubs whose current table is already verified by ESPN."""
    if (not league or not tables or native.get("country") != "Portugal"
            or native.get("competition") != "Liga Portugal"
            or native["sourceContexts"][0].get("leagueSlug") != ("portugal-primeira-liga" if native.get("provider")=="Scores24" else "por.1")):
        return
    k = ("a", "b")[side]
    team = native[k+"Id"]
    scores = native.get("provider")=="Scores24"
    club = ({("3007","Maritimo Madeira"): ("C.S._Marítimo", "Marítimo")} if scores else {
        ("552", "Maritimo"): ("C.S._Marítimo", "Marítimo"),
        ("21607", "Académico de Viseu"): ("Académico_de_Viseu_F.C.", "Académico de Viseu"),
    }).get((team, native[k]))
    if not club:
        return
    key = ("Liga_Portugal_2", year, ("Standings", "League table"), ())
    prior = league["snapshot"](key, tables, now, True)
    if (not prior or len(prior["rows"]) != 18 or prior.get("asOf") is not None
            or stamp(prior["checkedAt"]) >= stamp(native["start"])):
        return
    hits = [r for r in prior["rows"] if r["teamId"] == club[0] or r["name"] == club[1]]
    if (len(hits) != 1 or (hits[0]["teamId"], hits[0]["name"]) != club
            or any(r["played"] != 34 for r in prior["rows"])):
        return
    return dict(**league["attributes"](prior), rank=hits[0]["rank"], name=club[1],
                teamId=club[0], sourceTeamId=club[0], sourceMatchId=native["id"], nativeTeamId=team,
                country="Portugal", league="Liga Portugal 2", currentLeague="Liga Portugal",
                priorTier=2, currentTier=1, basis="closed_adjacent_wikipedia_division")


def scores_portugal(row, form, prior, year, league, tables, day, now):
    """Bind the reviewed Marítimo club to the Scores24 namespace independently."""
    if (row.get("country")!="Portugal" or row.get("competition")!="Liga Portugal"
            or row.get("status")!="scheduled" or row.get("date")!=day or row.get("gender") not in (None,"","men")
            or any(row.get(k) for k in ("sourceConflicts","competitionConflict","genderConflict","kickoffConflict","timeConflict"))
            or row.get("identityVerified") is False or not stamp(row.get("checkedAt")) or stamp(row["checkedAt"])>now
            or row.get("kickoffConfirmed") is False or not stamp(row.get("start")) or stamp(row["start"])<=now
            or not re.fullmatch(r"https://scores24[.]live/en/soccer/m-[a-z0-9-]+",row.get("source",""))):
        return 0
    key = "Scores24|football|portugal-primeira-liga"
    pair, contexts = row.get("standings"),row.get("sourceContexts")
    ids = [row.get("aId"),row.get("bId")]
    old = form["matches"].get(row["id"]) or {}
    archive = prior.get(key) or {}
    if (not isinstance(pair,list) or len(pair)!=2 or not all(ids) or ids[0]==ids[1]
            or old.get("ids")!=ids or old.get("start")!=row["start"] or len(old.get("previous",[]))!=2
            or not isinstance(contexts,list) or len(contexts)!=1 or contexts[0].get("tableKey")!=key
            or contexts[0].get("leagueSlug")!="portugal-primeira-liga"
            or contexts[0].get("provider")!="Scores24" or contexts[0].get("source")!=row["source"]
            or contexts[0].get("sourceTeamIds")!=ids or contexts[0].get("teamIds")!=ids
            or row["id"]!="scores24-football-"+str(contexts[0].get("providerMatchId"))
            or archive.get("season")!=f"Primeira Liga {year-1}-{year}" or len(archive.get("teams",{}))!=18):
        return 0
    for i,k in enumerate(("a","b")):
        team = pair[i]
        if (not isinstance(team,dict) or team.get("provider")!="Scores24" or team.get("name")!=row[k]
                or team.get("teamId")!=ids[i] or team.get("season")!=f"Primeira Liga {year}-{year+1}"
                or team.get("source")!="https://scores24.live/en/soccer/l-portugal-primeira-liga/standings"
                or not stamp(team.get("checkedAt")) or stamp(team["checkedAt"])>now):
            return 0
    for i,k in enumerate(("a","b")):
        if (ids[i],row[k])!=("3007","Maritimo Madeira") or old["previous"][i] or ids[i] in archive["teams"]:
            continue
        result = portuguese_rank(row,i,year,league,tables,now)
        if result:
            old["previous"][i]=result
            return 1
    return 0


def apply(rows, form, prior, day, now, retained=None, league=None, tables=None):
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
    for row in rows:
        if isinstance(row,dict) and row.get("provider")=="Scores24" and ids[row.get("id")]==1:
            stats["priorDivisionSides"] += scores_portugal(row,form,prior,year,league,tables,day,now)
    valid = [r for r in rows if usable(r, day)]
    for row in valid:
        if row["provider"] == "ESPN":
            for code, _ in TABLE["BETA_LEAGUES"].values():
                if row["competition"] in TABLE["TITLES"][code] | TABLE["DISPLAY"].get(code, set()):
                    sources[TABLE["espn_key"](row, code)].append(row)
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
            # Independent current standings must survive the ESPN lookup.
            # Rebuild a unique, verified fixture bridge on a disposable copy.
            pair = row.get("standings")
            if (not native and key[0] == "aus.1" and not row.get("standingsEvidence")
                    and isinstance(pair, list) and len(pair) == 2
                    and all(isinstance(s, dict) and s.get("provider") == "AiScore"
                            and s.get("source") == "https://www.aiscore.com/tournament-australia-a-league/2j374oi184f4qo6/standings"
                            and s.get("league") == "Australia A-League" and s.get("name") == row[k]
                            and s.get("season") == f"{year%100:02}-{(year+1)%100:02}"
                            for k, s in zip(("a", "b"), pair))):
                probe = dict(row, standings=[None, None])
                if TABLE["fill_same_fixture"]([probe, source], day, now):
                    native = bridge(probe, source, day, now)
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
                if not adjacent[i] and ctx["leagueSlug"] == "por.1":
                    result[i] = portuguese_rank(native, i, year, league, tables, now)
                    stats["priorDivisionSides"] += int(result[i] is not None)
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
