"""Recover empty ESPN standings pairs from the existing football table archive."""
from collections import Counter, defaultdict
import datetime as dt
from pathlib import Path
import re
import runpy

RULES = runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))
TZ = RULES["TZ"]
instant = RULES["instant"]
TITLES = RULES["ESPN_GENDER_TITLES"]
DISPLAY = RULES["ESPN_GENDER_DISPLAY_ALIASES"]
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
        match = re.fullmatch(r"ESPN\|soccer/([a-z]{3}\.[1-9])\|" + str(year), key)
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


def standing(table, year, team_id, name):
    # teamKey is a cross-provider graph key. Only the native teamId identifies
    # the ESPN table entry. A competing owner of either ID or name is ambiguous.
    rows = [s for s in table["rows"] if str(s.get("teamId")) == team_id or s.get("name") == name]
    if len(rows) != 1:
        return
    s = rows[0]
    season = f"{year}-{(year + 1) % 100:02} {table['leagueName']}"
    if (s.get("teamId") != team_id or s.get("name") != name or s.get("season") != season
            or not isinstance(s.get("scope"), str) or not s["scope"].strip()
            or s.get("gender") not in (None, "men") or s.get("seasonYear", year) != year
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


def recover_pair(row, candidates, day, now):
    if (len(candidates) != 1 or row.get("provider") != "ESPN" or row.get("date") != day
            or row.get("status") not in ("scheduled", "live", "completed")
            or row.get("gender") not in (None, "", "men") or row.get("genderConflict")
            or row.get("discipline") not in (None, "", "teams") or row.get("roundConflict")
            or row.get("sourceConflicts") or row.get("supplemental")
            or row.get("kickoffConfirmed") is not True
            or row.get("standings") not in (None, [None, None])):
        return
    table, code, year, observed = candidates[0]
    start, checked = instant(row.get("start")), instant(row.get("checkedAt"))
    if (not start or not checked or checked > now or not dt.timedelta() < start - observed <= AGE_LIMIT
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
    pair = [standing(table, year, team, name) for team, name in zip(ids, names)]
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
