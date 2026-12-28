"""Recover empty ESPN standings pairs from the existing football table archive."""
from collections import Counter, defaultdict
import datetime as dt
from pathlib import Path
import re
import runpy
from zoneinfo import ZoneInfo

RULES = runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))
TZ = RULES["TZ"]
instant = RULES["instant"]
TITLES = {**RULES["ESPN_GENDER_TITLES"], "aus.1": {"Australian A-League Men"},
          "aus.w.1": {"Australian A-League Women"}, "bel.1": {"Belgian Pro League"},
          "ksa.1": {"Saudi Pro League"}, "ind.1": {"Indian Super League"}}
DISPLAY = {**RULES["ESPN_GENDER_DISPLAY_ALIASES"], "aus.w.1": {"A-League Women"},
           "por.1": {"Liga Portugal"}, "fra.1": {"Ligue 1"}, "fra.2": {"Ligue 2"},
           "esp.1": {"LALIGA"}, "esp.2": {"LALIGA 2"}}
# These short scoreboard titles are only useful alongside a verified league
# table, venue country, event URL, both ESPN IDs and both exact names.
COUNTRIES = {"aus.1": ("Australia", "New Zealand"), "aus.w.1": ("Australia", "New Zealand"),
             "por.1": ("Portugal",), "fra.1": ("France", "Monaco"), "fra.2": ("France",),
             "esp.1": ("Spain",), "esp.2": ("Spain", "Andorra"), "ind.1": ("India",),
             "bel.1": ("Belgium",), "ksa.1": ("Saudi Arabia",)}
SLUG = r"([a-z]{3}(?:\.w)?\.[1-9])"
AGE_LIMIT = dt.timedelta(days=14)
METRICS = {
    "rank": "rank", "played": "played", "wins": "wins", "draws": "draws",
    "losses": "losses", "points": "points", "goalsFor": "for",
    "goalsAgainst": "against", "goalDifference": "difference",
}


def tables_by_title(doc, day, now):
    index = defaultdict(list)
    if not isinstance(doc, dict) or doc.get("sport") != "football":
        return index
    generated = instant(doc.get("generatedAt"))
    tables = doc.get("tables")
    if not generated or generated > now or not isinstance(tables, list):
        return index
    keys = Counter(t["key"] for t in tables if isinstance(t, dict) and isinstance(t.get("key"), str))
    # Only reviewed domestic competitions with explicit two-year season labels.
    year = day.year if day.month >= 7 else day.year - 1
    for t in tables:
        if not isinstance(t, dict) or t.get("provider") != "ESPN":
            continue
        key = t.get("key")
        if not isinstance(key, str) or keys[key] != 1:
            continue
        match = re.fullmatch(r"ESPN\|soccer/" + SLUG + r"\|" + str(year), key)
        if not match:
            continue
        code = match[1]
        url = (f"https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings"
               f"?season={year}&groups=50&limit=1000")
        checked = instant(t.get("checkedAt"))
        if (not checked or checked > generated or t.get("source") != url
                or not isinstance(t.get("leagueName"), str)
                or t["leagueName"] not in TITLES.get(code, ())
                or not isinstance(t.get("rows"), list)
                or not all(isinstance(r, dict) for r in t["rows"])):
            continue
        for title in TITLES[code] | DISPLAY.get(code, set()):
            index[title].append((t, code, year, checked))
    return index


def standing(table, year, team_id, name, gender):
    # teamKey is a cross-provider graph key. Only the native teamId identifies
    # the ESPN table entry. A competing owner of either ID or name is ambiguous.
    rows = [s for s in table["rows"] if str(s.get("teamId")) == team_id or s.get("name") == name]
    if len(rows) != 1:
        return
    s = rows[0]
    season = f"{year}-{(year + 1) % 100:02} {table['leagueName']}"
    if (s.get("teamId") != team_id or s.get("name") != name or s.get("season") != season
            or not isinstance(s.get("scope"), str) or not s["scope"].strip()
            or s.get("gender") not in (None, gender) or s.get("seasonYear", year) != year
            or any(s.get(k, table[k]) != table[k] for k in ("source", "provider", "checkedAt"))
            or s.get("league", table["leagueName"]) != table["leagueName"]):
        return
    views = s.get("views")
    overall = views.get("overall") if isinstance(views, dict) else None
    if not isinstance(overall, dict):
        return
    values = {k: overall.get(v) for k, v in METRICS.items()}
    for k, value in values.items():
        if type(value) is not int or abs(value) > 1_000_000 or (value < 0 and k not in ("points", "goalDifference")):
            return
        if k in s and (type(s[k]) is not int or s[k] != value):
            return
    # Points may include deductions. Preserve ESPN's actual value.
    if (not values["rank"] or values["played"] != sum(values[k] for k in ("wins", "draws", "losses"))
            or values["goalsFor"] - values["goalsAgainst"] != values["goalDifference"]):
        return
    return dict(values, teamId=team_id, name=name, season=season, seasonYear=year,
                scope=s["scope"], league=table["leagueName"], provider="ESPN", unit="points",
                source=table["source"], checkedAt=table["checkedAt"], basis="latest_verified_table",
                views={"overall": {v: values[k] for k, v in METRICS.items()}})


def espn_clock(row):
    """Verify the native ESPN clock for legacy rows lacking a confirmation flag."""
    if "kickoffConfirmed" in row:
        return row["kickoffConfirmed"] is True
    start = instant(row.get("start"))
    if (not start or start.second or start.microsecond or row.get("provider") != "ESPN"
            or row.get("status") != "scheduled" or row.get("statusType") in ("STATUS_TIME_TBD", "STATUS_POSTPONED")):
        return False
    local = start.astimezone(ZoneInfo("America/New_York"))
    suffix = "th" if 11 <= local.day <= 13 else {1:"st", 2:"nd", 3:"rd"}.get(local.day % 10, "th")
    detail = f"{local:%a, %B} {local.day}{suffix} at {local.hour % 12 or 12}:{local:%M %p %Z}"
    return row.get("statusDetail") == detail


def recover_pair(row, candidates, day, now, *, prior_only=False):
    if (len(candidates) != 1 or row.get("provider") != "ESPN" or row.get("date") != day
            or row.get("status") not in ("scheduled", "live", "completed")
            or row.get("genderConflict") or row.get("competitionConflict") or row.get("countryConflict")
            or row.get("kickoffConflict") or row.get("timeConflict") or row.get("identityVerified") is False
            or row.get("discipline") not in (None, "", "teams") or row.get("roundConflict")
            or row.get("sourceConflicts") or row.get("supplemental")
            or not espn_clock(row)
            or row.get("standings") not in (None, [None, None])):
        return
    table, code, year, observed = candidates[0]
    gender = "women" if code == "aus.w.1" else "men"
    if (row.get("gender") not in ("", None, gender) or (gender == "women" and row.get("gender") != gender)
            or (code in COUNTRIES and row.get("country") not in COUNTRIES[code])):
        return
    start, checked = instant(row.get("start")), instant(row.get("checkedAt"))
    if (not start or not checked or checked > now or observed >= start
            or (not prior_only and start - observed > AGE_LIMIT)
            or start.astimezone(TZ).strftime("%Y-%m-%d %H:%M") != f"{day} {row.get('time')}"):
        return
    event = re.fullmatch(r"espn-football-([1-9][0-9]*)", row["id"])
    ids = [row.get("aId"), row.get("bId")]
    names = [row.get("a"), row.get("b")]
    source = row.get("source")
    if (not event or ids[0] == ids[1] or not isinstance(source, str)
            or not all(isinstance(i, str) and re.fullmatch(r"[1-9][0-9]*", i) for i in ids)
            or not all(isinstance(n, str) and n.strip() for n in names)
            or not re.fullmatch(r"https://www\.espn\.com/soccer/match/_/gameId/" + event[1] + r"(?:/[^/?#\s]+)?/?", source)):
        return
    metadata = row.get("matchMetadata")
    verified = instant(metadata.get("checkedAt")) if isinstance(metadata, dict) else None
    if (not verified or verified > checked or metadata.get("eventId") != event[1]
            or metadata.get("homeAwayVerified") is not True or metadata.get("teamIds") != ids
            or any(metadata.get(k) != row[k] for k in ("provider", "start", "source"))):
        return
    pair = [standing(table, year, team, name, gender) for team, name in zip(ids, names)]
    a, b = pair
    if not a or not b or a["scope"] != b["scope"] or a["rank"] == b["rank"]:
        return
    binding = dict(provider="ESPN", source=source, teamIds=ids, leagueSlug=code,
                   feed="soccer/" + code, seasonYear=year, tableKey=table["key"])
    contexts = row.get("sourceContexts")
    if contexts in (None, []):
        contexts = [dict(binding, leagueName=table["leagueName"], basis="exact_native_espn_table_pair",
                         tableSource=table["source"], tableCheckedAt=table["checkedAt"])]
    elif (not isinstance(contexts, list) or len(contexts) != 1 or not isinstance(contexts[0], dict)
          or contexts[0].get("tableEligible", True) is not True
          or type(contexts[0].get("seasonYear")) is not int
          or any(contexts[0].get(k) != v for k, v in binding.items())):
        return
    # Apply the existing competition and youth/reserve checks on a disposable
    # proposal. Leave classification and its evidence to the metadata pass.
    if code in COUNTRIES:
        invalid = r"\b(?:youth|mixed|reserves?|virtual|simulated|esports?|u[- ]?\d{2}|tbd|tba|unknown)\b"
        if gender == "men":
            invalid += r"|\b(?:women|ladies|girls|female)\b|\(w\)"
        if re.search(invalid, " ".join(names), re.I):
            return
    else:
        probe = dict(row, sourceContexts=contexts, gender="", fieldEvidence={})
        RULES["recover_verified_competition_type"](probe, now)
        if probe.get("gender") != "men":
            return
    row.update(standings=pair, sourceContexts=contexts)
    return code


def apply(rows, tables, day, now):
    """Only fill previously empty pairs. Never update fixture or observation times."""
    if now.utcoffset() is None:
        raise ValueError("Expected timezone-aware observation time")
    index = tables_by_title(tables, dt.date.fromisoformat(day), now)
    ids = Counter(r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str))
    counts = Counter()
    additions = 0
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get("id"), str) or ids[row["id"]] != 1
                or not isinstance(row.get("competition"), str)):
            continue
        missing = not row.get("sourceContexts")
        code = recover_pair(row, index.get(row["competition"], []), day, now)
        if code:
            counts[code] += 1
            additions += int(missing)
    n = sum(counts.values())
    return dict(fixtures=n, teamSides=2*n, contexts=additions, byLeague=dict(counts))


def bound_snapshot(row, day, now, *, prior_only=False):
    """Revalidate two archived standings for the exact original ESPN fixture.

    Older pairs may establish membership for a closed season lookup. Never
    project them as current ranks on a different fixture after the age limit.
    """
    pair = row.get("standings")
    if (row.get("provider") != "ESPN" or not isinstance(pair, list) or len(pair) != 2
            or not all(isinstance(s, dict) and s.get("provider") == "ESPN" for s in pair)):
        return
    a, b = pair
    if any(s.get("teamId") != row.get(k + "Id") or s.get("name") != row.get(k)
           for s, k in zip(pair, ("a", "b"))):
        return
    fields = ("source", "league", "seasonYear", "checkedAt")
    if any(not a.get(k) or a[k] != b.get(k) for k in fields):
        return
    source = a["source"]
    m = re.fullmatch(r"https://site\.api\.espn\.com/apis/v2/sports/soccer/" + SLUG
                     + r"/standings\?season=(\d{4})&groups=50&limit=1000", source) if isinstance(source, str) else None
    if not m or int(m[2]) != a["seasonYear"]:
        return
    table = dict(provider="ESPN", key=f"ESPN|soccer/{m[1]}|{m[2]}", source=source,
                 checkedAt=a["checkedAt"], leagueName=a["league"], rows=pair)
    doc = dict(sport="football", generatedAt=now.isoformat(), tables=[table])
    candidates = tables_by_title(doc, dt.date.fromisoformat(day), now).get(row.get("competition"), [])
    probe = dict(row, standings=[None, None])
    if recover_pair(probe, candidates, day, now, prior_only=prior_only):
        return probe


# Exact, league-specific native display names. No fuzzy matching, prefix
# removal, reversed fixtures or use of a price provider for team identities.
BETA_LEAGUES = {
    ("England", "England. National League"): ("eng.5", {
        "Fylde": "AFC Fylde", "Halifax Town": "FC Halifax Town", "Hornchurch": "AFC Hornchurch"}),
    ("Belgium", "Belgium. Jupiler League"): ("bel.1", {
        "Kortrijk": "KV Kortrijk", "Cercle Brugge": "Cercle Brugge KSV", "R. Charleroi": "Royal Charleroi SC"}),
    ("Australia", "Australia. A League"): ("aus.1", {"Western Sydney Wanderers": "Western Sydney Wanderers FC",
                                                      "Sydney": "Sydney FC", "Macarthur Sydney": "Macarthur FC"}),
    ("Australia", "Australia. A League. Women"): ("aus.w.1", {
        "Western Sydney Wanderers (Women)": "Western Sydney", "Canberra United (Women)": "Canberra United",
        **{name + " (Women)": name for name in ("Melbourne Victory", "Wellington Phoenix", "Melbourne City",
            "Adelaide United", "Brisbane Roar", "Central Coast Mariners", "Newcastle Jets", "Perth Glory", "Sydney FC")},
    }),
}


def espn_key(row, code):
    # ESPN's A-League Women team labels sometimes include trailing spaces.
    names = [row.get(k) for k in ("a", "b")]
    if code == "aus.w.1":
        names = [n.rstrip(" ") if isinstance(n, str) else n for n in names]
    return code, instant(row.get("start")), *names


def beta_key(row, day, now):
    league = BETA_LEAGUES.get((row.get("country"), row.get("competition")))
    genders = ("women",) if league and league[0] == "aus.w.1" else ("men", "", None)
    if (not league or row.get("provider") != "Betapilive" or row.get("countryBasis") != "league"
            or row.get("date") != day or row.get("discipline") != "teams"
            or row.get("gender") not in genders or row.get("kickoffConfirmed") is False
            or row.get("sourceContexts") not in (None, []) or row.get("identityVerified") is False
            or any(row.get(k) for k in ("sourceConflicts", "countryConflict", "competitionConflict",
                                       "genderConflict", "timeConflict", "roundConflict", "supplemental",
                                       "kickoffConflict", "mappingConflict"))
            or not all(isinstance(row.get(k), str) for k in ("a", "b"))
            or not RULES["eligible"](row)):
        return
    mid = re.fullmatch(r"betapilive-football-([0-9a-f]{24})", row["id"])
    source = row.get("source")
    if (not mid or not isinstance(source, str) or not re.fullmatch(
            r"https://stats\.betapilive\.com/football/match/[A-Za-z0-9_-]+-" + mid[1], source)):
        return
    ids = [row.get("aId"), row.get("bId")]
    if ids[0] == ids[1] or not all(isinstance(i, str) and re.fullmatch("[0-9a-f]{24}", i) for i in ids):
        return
    start, checked = instant(row.get("start")), instant(row.get("checkedAt"))
    if not checked or checked > now or start.astimezone(TZ).strftime("%H:%M") != row.get("time"):
        return
    code, aliases = league
    if code == "aus.w.1" and any(row[k] not in aliases for k in ("a", "b")):
        return
    names = [aliases.get(row[k], row[k]) for k in ("a", "b")]
    return (code, start, *names)


def fill_same_fixture(rows, day, now):
    """Bridge only a unique, independently bound ESPN counterpart on this board."""
    ids = Counter(r["id"] for r in rows)
    targets = defaultdict(list)
    sources = defaultdict(list)
    for r in rows:
        if ids[r["id"]] != 1:
            continue
        if r.get("provider") == "Betapilive":
            key = beta_key(r, day, now)
            if key:
                targets[key].append(r)
        elif r.get("provider") == "ESPN":
            codes = [c for c, _ in BETA_LEAGUES.values()
                     if r.get("competition") in TITLES[c] | DISPLAY.get(c, set())]
            for code in codes:
                sources[espn_key(r, code)].append(r)
    count = 0
    for key, candidates in targets.items():
        if len(candidates) != 1 or len(sources[key]) != 1:
            continue
        target, source = candidates[0], sources[key][0]
        if (target.get("standings") not in (None, [None, None]) or target.get("standingsEvidence")
                or target.get("status") != "scheduled" or source.get("status") != "scheduled"
                or key[1] <= now or source.get("country") != target.get("country")):
            continue
        verified = bound_snapshot(source, day, now)
        if not verified:
            continue
        target["standings"] = verified["standings"]
        target["standingsEvidence"] = dict(
            basis="verified_espn_fixture_exact_league_kickoff_ordered_names",
            sourceMatchId=source["id"], source=source["source"], checkedAt=source["checkedAt"],
            sourceTeamIds=[source["aId"], source["bId"]], sourceNames=[source["a"], source["b"]],
            dailyBinding={k:target[k] for k in ("id","aId","bId","a","b","start","competition","country","source")})
        count += 1
    return count
