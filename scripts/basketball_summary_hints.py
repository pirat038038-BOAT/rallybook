"""Validate offline hints without expanding the set of authorized ESPN jobs."""
import datetime as dt
import json
import re
from collections import Counter
from pathlib import Path

WEIGHTS = json.loads(Path(__file__).with_name("basketball-recovery-weights.json").read_text())["ESPN"]
BASIS = "offline_recovery_candidates_not_request_authorization"


def native_leagues(master):
    if not isinstance(master, dict) or master.get("sport") != "basketball":
        return {}
    rows = master.get("leagues")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return {}
    ids = [row.get("id") for row in rows]
    if not all(isinstance(key, str) and key for key in ids) or len(set(ids)) != len(ids):
        return {}
    bindings = {}
    for row in rows:
        binding = row.get("binding")
        if not isinstance(binding, dict) or binding.get("provider") != "ESPN":
            continue
        feed = binding.get("feed")
        if isinstance(feed, str) and feed:
            # An ambiguous native binding cannot be treated as a reviewed identity.
            bindings[feed] = (row["id"], row.get("gender")) if feed not in bindings else None
    return bindings


def load_recovery_hints(path, now):
    if not path:
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or type(doc.get("schema")) is not int or doc["schema"] != 1:
            return {}
        if doc.get("basis") != BASIS or doc.get("requestsAttempted") != 0:
            return {}
        checked = dt.datetime.fromisoformat(doc["sourceCheckedAt"].replace("Z", "+00:00"))
        if not 0 <= (now - checked).total_seconds() <= 3600:
            return {}
    except (OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError):
        return {}

    rows = doc.get("queue")
    if not isinstance(rows, list) or doc.get("taskCount") != len(rows):
        return {}
    counts = Counter(row["matchId"] for row in rows
                     if isinstance(row, dict) and isinstance(row.get("matchId"), str))
    hints = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("provider") != "ESPN" or row.get("status") != "manual_review":
            continue
        mid, day = row.get("matchId"), row.get("date")
        if not isinstance(mid, str) or not re.fullmatch(r"espn-basketball-[1-9][0-9]*", mid) or counts[mid] != 1:
            continue
        try:
            if dt.date.fromisoformat(day).isoformat() != day:
                continue
        except (ValueError, TypeError):
            continue
        if any(not isinstance(row.get(k), str) or not row[k].strip()
               for k in ("leagueId", "nativeLeagueId", "season", "start")):
            continue
        teams, score = row.get("teamIds"), row.get("score")
        if not isinstance(teams, list) or len(teams) != 2 or teams[0] == teams[1]:
            continue
        if not isinstance(score, list) or len(score) != 2 or not all(type(v) is int and 0 <= v <= 10000 for v in score):
            continue
        fields = row.get("missingFields")
        if not isinstance(fields, list):
            continue
        supported = {field for field in fields if isinstance(field, str) and field in WEIGHTS}
        if supported:
            hints[(mid, day)] = {**row, "missingFields": supported}
    return hints


def matched_fields(hint, leagues, fixture, feed, season, retained, parser):
    if not hint or not leagues.get(feed):
        return []
    league_id, gender = leagues[feed]
    if not gender or (fixture.get("gender"), hint["leagueId"], hint["nativeLeagueId"]) != (gender, league_id, feed):
        return []
    if hint["season"] != str(season) or hint["start"] != fixture["start"]:
        return []
    if hint["teamIds"] != [str(fixture["aId"]), str(fixture["bId"])]:
        return []
    if hint["score"] != list(map(parser["BOX"]["count"], fixture["score"])):
        return []
    contexts = [c for c in fixture["sourceContexts"] if isinstance(c, dict) and c.get("provider") == "ESPN"]
    if len(contexts) != 1 or contexts[0].get("tableKey") != f"ESPN|{feed}|{season}":
        return []

    missing = set(WEIGHTS)
    if retained:
        missing.remove("teamBox")
        players = retained.get("playerBoxscore")
        if players:
            missing.remove("playerBox")
            if not parser["PLAYERS"]["missing_shooting"](players):
                missing.remove("playerShooting")
        if retained.get("matchEvents"):
            missing.remove("events")
        if all(all(team.get(k) is not None for k in ("fg", "three", "ft"))
               for team in retained["boxscore"]["teams"]):
            missing.remove("shooting")
        if all(team.get("estimatedPossessions") is not None for team in retained["efficiency"]["teams"]):
            missing.remove("ratings")
    return sorted(missing.intersection(hint["missingFields"]))
