"""Read-only regulation volleyball result and set analysis."""
from collections import Counter
from datetime import date
import re
from zoneinfo import ZoneInfo

from volleyball_archive_import_v3 import _number, verified_sets
from volleyball_source_integration_v2 import _stamp

WINDOWS = (5, 10, 15, 20, 25)
TARGETS = {"indoor": 3, "beach": 2}
BANGKOK = ZoneInfo("Asia/Bangkok")


def result(home, away, discipline):
    target = TARGETS.get(discipline)
    home, away = _number(home), _number(away)
    if target is None or max(home, away) != target or min(home, away) >= target:
        raise ValueError("Unsupported final regulation score")
    return home, away


def season_evidence(row):
    """Read an ESPN season only from a context for this fixture's own teams."""
    explicit = row.get("season")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    if row.get("provider") != "ESPN":
        return ""
    years = set()
    for context in row.get("sourceContexts") or []:
        if not isinstance(context, dict) or context.get("provider") != "ESPN":
            continue
        year, slug = str(context.get("seasonYear")), context.get("leagueSlug")
        ids = context.get("teamIds")
        feed = f"volleyball/{slug}"
        if (slug and re.fullmatch(r"(?:19|20|21)\d{2}", year) and
            context.get("feed") == feed and context.get("tableKey") == f"ESPN|{feed}|{year}" and
            isinstance(ids, list) and len(ids) == 2 and {str(i) for i in ids} == {row.get("aId"), row.get("bId")}):
            years.add(year)
    return next(iter(years)) if len(years) == 1 else ""


def source_match(row, day, cutoff, discipline):
    """Project one archived result. Keep source orientation and observation time."""
    if not isinstance(row, dict):
        return None, "invalid_row"
    if row.get("sourceConflicts"):
        return None, "source_conflict"
    if row.get("status") != "completed":
        return None, "not_completed"
    if row.get("discipline") != {"indoor": "teams", "beach": "beach"}[discipline]:
        return None, "unverified_format"
    try:
        start, observed = _stamp(row.get("start")), _stamp(row.get("checkedAt"))
    except (TypeError, ValueError, OverflowError):
        return None, "invalid_timestamp"
    if observed > cutoff or start > cutoff:
        return None, "after_cutoff"
    if observed < start or row.get("date") != day or start.astimezone(BANGKOK).date().isoformat() != day:
        return None, "invalid_timestamp"
    if row.get("kickoffConfirmed") is False:
        return None, "unconfirmed_kickoff"
    mid, provider = row.get("id"), row.get("provider")
    home_id, away_id = row.get("aId"), row.get("bId")
    bad = {"0", "none", "null", "unknown", "undefined"}
    if (not all(isinstance(v, str) and v.strip() for v in
                (mid, provider, home_id, away_id, row.get("a"), row.get("b"), row.get("source"))) or
        home_id == away_id or any(v.lower() in bad or v.startswith("-") for v in (home_id, away_id))):
        return None, "missing_identity_or_source"
    try:
        score = row.get("score")
        if not isinstance(score, list) or len(score) != 2:
            raise ValueError("Missing final score")
        final = result(*score, discipline)
        winner = row.get("winner")
        if winner is not None and (type(winner) is not int or winner != (1 if final[0] > final[1] else 2)):
            raise ValueError("Winner conflicts with final score")
    except ValueError:
        return None, "invalid_final_result"
    gender = row.get("gender")
    gender = gender if gender in ("men", "women") else ""
    sets, state = [], "missing"
    if row.get("periodScoreConflict"):
        state = "invalid"
    else:
        try:
            sets = [list(p[1:]) for p in verified_sets(row.get("periodScores"), *final, discipline)]
            if sets:
                state = "complete"
        except ValueError:
            state = "invalid"
    return {
        "id": mid, "provider": provider, "date": day, "start": start.isoformat(timespec="microseconds"),
        "observed": observed.isoformat(timespec="microseconds"),
        "teams": [[f"{provider}|{discipline}|{gender}|{identity}", label]
                  for identity, label in ((home_id, row["a"]), (away_id, row["b"]))],
        "competition": row.get("competition") or "", "country": row.get("country") or "",
        "season": season_evidence(row), "gender": gender, "discipline": discipline,
        "final": list(final), "sets": sets, "setState": state,
    }, None


def select(matches, *, team, opponent=None, side="overall", competition=None,
           season=None, gender=None, discipline=None, start=None, end=None, as_of, window=None):
    """Select newest eligible matches after all filters, using Bangkok start dates."""
    if (side not in ("overall", "home", "away") or
        (window is not None and (type(window) is not int or window not in WINDOWS)) or
        opponent == team):
        raise ValueError("Invalid analysis filters")
    for day in (start, end):
        if day is not None and date.fromisoformat(day).isoformat() != day:
            raise ValueError("Expected a date in YYYY-MM-DD format")
    if start and end and start > end:
        raise ValueError("Invalid date range")
    cutoff = _stamp(as_of)
    chosen = []
    for match in matches:
        home, away = (team_row[0] for team_row in match["teams"])
        if team not in (home, away):
            continue
        is_home = home == team
        if opponent is not None and opponent != (away if is_home else home):
            continue
        if side != "overall" and side != ("home" if is_home else "away"):
            continue
        if any(value is not None and match[key] != value for key, value in
               (("competition", competition), ("season", season), ("gender", gender), ("discipline", discipline))):
            continue
        if _stamp(match["observed"]) > cutoff or (start and match["date"] < start) or (end and match["date"] > end):
            continue
        chosen.append(dict(match, selected_side=0 if is_home else 1))
    chosen.sort(key=lambda m: (m["start"], m["id"]), reverse=True)
    return chosen[:window]


def summarize(matches):
    """Final totals use every eligible result. Point metrics use validated set sequences."""
    c = Counter()
    scores = Counter()
    per_set = [Counter() for _ in range(5)]
    for match in matches:
        side = match["selected_side"]
        won, lost = match["final"][side], match["final"][1 - side]
        win = won > lost
        target = TARGETS[match["discipline"]]
        c["matches"] += 1
        c["wins"] += win
        c["sets_won"] += won
        c["sets_lost"] += lost
        c["straight_wins"] += win and lost == 0
        c["straight_losses"] += not win and won == 0
        c["deciding_matches"] += won + lost == 2 * target - 1
        c["deciding_wins"] += win and won + lost == 2 * target - 1
        scores[f"{won}-{lost}"] += 1
        c["set_" + match["setState"]] += 1
        if match["setState"] != "complete":
            continue
        first = match["sets"][0]
        first_win = first[side] > first[1 - side]
        c["first_wins"] += first_win
        c["first_losses"] += not first_win
        c["after_first_win"] += first_win and win
        c["comebacks"] += not first_win and win
        for index, pair in enumerate(match["sets"]):
            a, b = pair[side], pair[1 - side]
            threshold = 15 if index + 1 == 2 * target - 1 else (25 if target == 3 else 21)
            deuce = min(a, b) >= threshold - 1
            c["deuce_sets"] += deuce
            c["deuce_wins"] += deuce and a > b
            values = {"played": 1, "wins": int(a > b), "points_for": a, "points_against": b}
            per_set[index].update(values)
            c.update(points_sets=1, points_for=a, points_against=b)

    def rate(n, d):
        return round(100 * n / d, 2) if d else None

    return {
        "matches": c["matches"], "wins": c["wins"], "losses": c["matches"] - c["wins"],
        "win_pct": rate(c["wins"], c["matches"]), "sets_played": c["sets_won"] + c["sets_lost"],
        "sets_won": c["sets_won"], "sets_lost": c["sets_lost"],
        "set_win_pct": rate(c["sets_won"], c["sets_won"] + c["sets_lost"]),
        "set_complete": c["set_complete"], "set_missing": c["set_missing"], "set_invalid": c["set_invalid"],
        "set_coverage_pct": rate(c["set_complete"], c["matches"]), "points_sets": c["points_sets"],
        "points_for": c["points_for"] if c["points_sets"] else None,
        "points_against": c["points_against"] if c["points_sets"] else None,
        "points_total": (c["points_for"] + c["points_against"]) if c["points_sets"] else None,
        "point_differential": (c["points_for"] - c["points_against"]) if c["points_sets"] else None,
        "average_scored": round(c["points_for"] / c["points_sets"], 2) if c["points_sets"] else None,
        "average_conceded": round(c["points_against"] / c["points_sets"], 2) if c["points_sets"] else None,
        "straight_wins": c["straight_wins"], "straight_losses": c["straight_losses"],
        "deciding_matches": c["deciding_matches"], "deciding_wins": c["deciding_wins"],
        "deciding_win_pct": rate(c["deciding_wins"], c["deciding_matches"]),
        "deuce_sets": c["deuce_sets"], "deuce_wins": c["deuce_wins"],
        "first_wins": c["first_wins"], "first_losses": c["first_losses"],
        "after_first_win_pct": rate(c["after_first_win"], c["first_wins"]),
        "after_first_loss_pct": rate(c["comebacks"], c["first_losses"]),
        "comebacks": c["comebacks"], "comeback_pct": rate(c["comebacks"], c["set_complete"]),
        "score_distribution": dict(sorted(scores.items())),
        "by_set": [dict(set=index, **row) for index, row in enumerate(per_set, 1) if row],
    }
