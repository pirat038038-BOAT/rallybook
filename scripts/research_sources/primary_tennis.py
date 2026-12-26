"""Read completed matches from the indexed, local Bangkok tennis snapshots."""

import gzip
import json
import re
import zlib
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


def _sets(detail, winner, summary, discipline):
    """Require a deciding last set and agreement with both supplied result fields."""
    tokens = re.split(r"[\s,;]+", detail)
    if not 2 <= len(tokens) <= 5:
        return None
    wins = [0, 0]
    for i, token in enumerate(tokens):
        pair = re.fullmatch(r"([0-9]{1,2})[-:]([0-9]{1,2})(?:\([0-9]{1,2}\))?", token)
        if not pair:
            return None
        a, b = map(int, pair.groups())
        hi, lo = max(a, b), min(a, b)
        regular = (hi == 6 and lo <= 4) or (hi == 7 and lo in (5, 6)) or (hi >= 8 and hi - lo == 2)
        # The daily importer also records a ten-point match tiebreak in singles.
        # Require a split match and a corroborating summary for this format.
        decider = (i == 2 and len(tokens) == 3 and wins == [1, 1] and hi == 10
                   and lo <= 8 and (discipline == "doubles" or summary is not None))
        if not (regular or decider):
            return None
        wins[int(b > a)] += 1
    if (wins[winner - 1] not in (2, 3) or wins[2 - winner] >= wins[winner - 1]
            or (a > b) != (winner == 1)):
        return None
    if summary is not None and (not isinstance(summary, list)
                                or [str(n) for n in summary] != [str(n) for n in wins]):
        return None
    return wins


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _row(day, m, players, events):
    if not isinstance(m, list) or len(m) < 11 or m[5] != "completed":
        return None
    winner = m[6]
    if type(winner) is not int or winner not in (1, 2):
        return None
    info = m[16] if len(m) > 16 and m[16] is not None else {}
    if (not isinstance(info, dict) or any(info.get(k) or isinstance(info.get(k), dict)
                                         for k in ("sourceConflicts", "conflict"))
            or info.get("winner", winner) != winner
            or info.get("statusCode") not in (None, "", "FINISHED", "COMPLETED")):
        return None
    match_id = str(m[0]) if type(m[0]) is int else _text(m[0])
    event_id, a_key, b_key = map(_text, m[2:5])
    if not match_id or not event_id or not a_key or not b_key or a_key == b_key:
        return None
    fields = info.get("matchFields", {})
    if (info.get("participantKeys", [a_key, b_key]) != [a_key, b_key]
            or not isinstance(fields, dict) or fields.get("matchId", match_id) != match_id
            or fields.get("participants", [a_key, b_key]) != [a_key, b_key]
            or fields.get("discipline", m[10]) != m[10]):
        return None
    a, b = players.get(a_key), players.get(b_key)
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    name_a, name_b = _text(a.get("name")), _text(b.get("name"))
    if (not name_a or not name_b or name_a.casefold() == name_b.casefold()
            or any(a.get(k) and a[k] == b.get(k) for k in ("id", "url"))):
        return None
    if any(key.startswith("doubles-team/") for key in (a_key, b_key)):
        if m[10] != "doubles" or not all(re.fullmatch(r"doubles-team/[^/]+/[^/]+", key)
                                       for key in (a_key, b_key)):
            return None
        if len(set(a_key.split("/")[1:] + b_key.split("/")[1:])) != 4:
            return None
    detail = _text(m[7])
    scores = _sets(detail, winner, info.get("resultSummary"), m[10])
    if not scores:
        return None
    event = events.get(event_id)
    if not isinstance(event, dict) or not _text(event.get("title")):
        return None
    gender = (m[15] if len(m) > 15 else None) or event.get("gender")
    discipline = m[10] if m[10] in ("singles", "doubles") else "unknown"
    time = _text(m[1])
    if time and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", time):
        return None
    return [day, time, name_a, name_b, *scores, _text(event["title"]), "Rallybook tennis snapshot",
            match_id, gender if gender in ("men", "women", "mixed") else "unknown",
            discipline, detail, a_key, b_key]


def _checked_at(index):
    for key in ("updatedAt", "lastSuccessAt"):
        value = _text(index.get(key))
        try:
            instant = datetime.fromisoformat(value)
            if instant.tzinfo:
                return instant.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except (ValueError, OverflowError):
            continue
    return ""


def _primary(base, days):
    rows = []
    audit = {"read": 0, "missing": [], "invalid": [], "checkedAt": ""}
    try:
        index = json.loads((base / "index.json").read_bytes())
        if (not isinstance(index, dict) or not isinstance(index.get("dates"), dict)
                or index.get("timezone", "Asia/Bangkok") != "Asia/Bangkok"):
            raise ValueError("Invalid tennis index")
    except FileNotFoundError:
        audit["missing"] = days
        return rows, audit
    except (OSError, ValueError):
        audit["invalid"] = days
        return rows, audit
    audit["checkedAt"] = _checked_at(index)
    for day in days:
        if day not in index["dates"]:
            audit["missing"].append(day)
            continue
        try:
            with gzip.open(base / "dates" / f"{day}.json.gz", "rb") as stream:
                doc = json.load(stream)
        except FileNotFoundError:
            audit["missing"].append(day)
            continue
        except (OSError, EOFError, ValueError, zlib.error):
            audit["invalid"].append(day)
            continue
        if (not isinstance(doc, dict) or doc.get("date") != day or doc.get("sport", "tennis") != "tennis"
                or not isinstance(doc.get("matches"), list)):
            audit["invalid"].append(day)
            continue
        matches = doc["matches"]
        audit["read"] += len(matches)
        players, events = doc.get("players", {}), doc.get("events", {})
        entry = index["dates"][day]
        if (not isinstance(entry, dict) or entry.get("matches", len(matches)) != len(matches)
                or not isinstance(players, dict) or not isinstance(events, dict)
                or (matches and (not players or not events))):
            audit["invalid"].append(day)
            continue
        for match in matches:
            row = _row(day, match, players, events)
            if row:
                rows.append(row)
    return rows, audit


_TH = timezone(timedelta(hours=7))
_LIVE = "LiveTennisAPI"


def _instant(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)", value):
        return None
    try:
        return datetime.fromisoformat(value).astimezone(_TH)
    except (ValueError, OverflowError):
        return None


def _live_row(m, day, stamp, now):
    # Completed fixture status alone is not evidence for either side's score.
    result = m.get("finalResult")
    if (m.get("provider") != _LIVE or m.get("date") != day or m.get("status") != "completed"
            or not re.fullmatch(r"lta-tennis-[1-9][0-9]*", m["id"])
            or m.get("contestKind") == "team" or m.get("settlementPending")
            or m.get("conflict") or m.get("sourceConflicts") or m.get("dateBasis")
            or {"liveSnapshot", "score", "winner", "unclassifiedBinding"} & m.keys()
            or not isinstance(result, dict)
            or result.keys() != {"winnerSide", "version", "binding", "observedAt", "sets", "games"}):
        return None
    start, checked, observed = map(_instant, (m.get("start"), m.get("checkedAt"), result["observedAt"]))
    if (not start or not checked or not observed or start.date().isoformat() != day
            or start.strftime("%H:%M") != m.get("time") or not start <= checked <= stamp
            or (checked < stamp) != (m.get("retained") is True)
            or not start <= observed <= now or observed - checked > timedelta(minutes=10)):
        return None
    a, b, league = (_text(m.get(k)) for k in ("a", "b", "competition"))
    gender = m.get("gender")
    if not league or gender not in ("men", "women", "mixed"):
        return None
    # The public sidecar omits numeric player IDs. These keys are only for
    # same-day/time duplicate detection and are discarded by the index writer.
    names = [[part.strip().casefold() for part in side.split("/")] for side in (a, b)]
    if (len(names[0]) != len(names[1]) or len(names[0]) not in (1, 2)
            or any(part in ("", "tbd", "tba", "unknown") for side in names for part in side)
            or len(set(names[0] + names[1])) != 2 * len(names[0])):
        return None
    draw = "doubles" if len(names[0]) == 2 else "singles"
    binding = result["binding"]
    if not isinstance(binding, str) or not re.fullmatch(r"[0-9a-f]{64}", binding):
        return None
    if "matchFields" in m or "matchEndpoint" in m:
        fields = m.get("matchFields")
        if (not isinstance(fields, dict) or fields.get("binding") != binding or fields.get("draw") != draw
                or m.get("matchEndpoint", "detail") != "detail"):
            return None
    winner, sets, games = result["winnerSide"], result["sets"], result["games"]
    if (type(result["version"]) is not int or result["version"] < 1
            or type(winner) is not int or winner not in (1, 2)
            or not isinstance(sets, list) or len(sets) != 2 or any(type(n) is not int for n in sets)
            or not isinstance(games, list) or len(games) != 2
            or not all(isinstance(g, list) and 2 <= len(g) <= 5
                       and all(type(n) is int and 0 <= n <= 99 for n in g) for g in games)
            or len(games[0]) != len(games[1])):
        return None
    detail = " ".join(f"{x}-{y}" for x, y in zip(*games))
    # The LiveTennisAPI collector permits deciding match tiebreaks only in doubles.
    if _sets(detail, winner, None, draw) != sets:
        return None
    keys = [f"{_LIVE}|{gender}|{draw}|" + "/".join(sorted(side)) for side in names]
    return [day, m["time"], a, b, *sets, league, _LIVE, m["id"], gender, draw, detail, *keys]


def _supplement(path, day, now):
    try:
        with gzip.open(path, "rb") as stream:
            doc = json.load(stream)
    except (OSError, EOFError, ValueError, zlib.error):
        return [], 0
    if (not isinstance(doc, dict) or type(doc.get("schema")) is not int or doc["schema"] != 1
            or doc.get("sport") != "tennis" or doc.get("date") != day or doc.get("provider") != _LIVE
            or not isinstance(doc.get("scope"), dict) or doc["scope"].get("endpoint") != "/fixtures"
            or not isinstance(doc.get("matches"), list) or len(doc["matches"]) > 20000):
        return [], 0
    stamp = _instant(doc.get("checkedAt"))
    if not stamp or stamp > now or stamp.date().isoformat() != day:
        return [], 0
    matches = doc["matches"]
    identified = [m for m in matches if isinstance(m, dict) and isinstance(m.get("id"), str)]
    ids = Counter(m["id"] for m in identified)
    rows = [_live_row(m, day, stamp, now) for m in identified if ids[m["id"]] == 1]
    return [row for row in rows if row], len(matches)


def collect(dist: Path, start: str, end: str):
    """Inclusive closed-day range. Preserve primary audit even on supplemented days."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first.isoformat() != start or last.isoformat() != end or first > last:
        raise ValueError("Invalid tennis date range")
    days = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
    rows, audit = _primary(dist / "daily", days)
    audit["supplement"] = []
    covered = {row[0] for row in rows}
    now = datetime.now(_TH)
    for day in days:
        if day in covered:
            continue
        extra, count = _supplement(dist / "live-tennis-daily" / "tennis" / f"{day}.json.gz", day, now)
        audit["read"] += count
        if extra:
            audit["supplement"].append(day)
            rows.extend(extra)
    return rows, audit
