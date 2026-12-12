"""Build a compact volleyball analysis feed from retained public archives only."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import gzip
import json
import os
from pathlib import Path
import tempfile

from volleyball_archive_import_v3 import MAX_BYTES
from volleyball_set_statistics_v47 import BANGKOK, source_match
from volleyball_source_integration_v2 import _stamp

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = {"indoor": "sports-daily/volleyball", "beach": "sports-extra/beachvolleyball"}
SPORT = {"indoor": "volleyball", "beach": "beachvolleyball"}


def read(path):
    with gzip.open(path, "rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Archive exceeds bounded size")
    return json.loads(raw)


def canonical_aliases(path):
    history = read(path)
    if history.get("sport") != "volleyball":
        raise ValueError("Incorrect history sport")
    records = {m["id"]: m for m in history["matches"]}
    reversed_ids = set(history["reversedAliases"])
    return {aid: (records[mid], aid in reversed_ids) for aid, mid in history["lookup"].items()}


def canonical_match(match, aliases):
    """Use only the published match alias; provider IDs remain the team scope."""
    record, reverse = aliases.get(match["id"], (None, False))
    final, pairs = match["final"], match["sets"]
    if record and match["id"] in record.get("aliasIds", []) and len(record["aliasIds"]) > 1:
        # An alias with a conflicting date or scope remains in its provider domain.
        if (record["date"] == match["date"] and _stamp(record["start"]) == _stamp(match["start"]) and
            (record.get("gender") or "") == match["gender"] and record.get("discipline") == "teams"):
            if record.get("sourceConflicts"):
                return ("conflict", record["id"]), None
            return ("canonical", record["id"]), (
                tuple(reversed(final)) if reverse else tuple(final),
                tuple(tuple(reversed(p) if reverse else p) for p in pairs))
    return ("provider", match["provider"], match["id"]), (tuple(final), tuple(tuple(p) for p in pairs))


def select_records(records, aliases, excluded, blocked=()):
    groups = defaultdict(list)
    blocked = set(blocked)
    for match in records:
        key, oriented = canonical_match(match, aliases)
        groups[key].append((match, oriented))
    selected = []
    for key, rows in groups.items():
        if (any((r["provider"], r["id"]) in blocked for r, _ in rows) or
            any(v is None for _, v in rows) or len({v[0] for _, v in rows}) > 1 or
            len({(r["start"], r["discipline"], r["gender"]) for r, _ in rows}) > 1 or
            (key[0] == "provider" and len({tuple(t[0] for t in r["teams"]) for r, _ in rows}) > 1)):
            excluded["duplicate_or_alias_conflict"] += len(rows)
            continue
        sequences = {v[1] for _, v in rows if v[1]}
        best = min(rows, key=lambda r: (not r[1][1], r[0]["observed"], r[0]["id"]))[0]
        if len(sequences) > 1:
            best = dict(best, sets=[], setState="invalid")
        excluded["duplicate_collapsed"] += len(rows) - 1
        selected.append(best)
    return sorted(selected, key=lambda m: (m["start"], m["id"]), reverse=True)


def read_folder(folder, discipline, cutoff, excluded, blocked):
    boards, candidates = {}, []
    for filepath in sorted(folder.glob("*.json.gz")):
        day = filepath.name.removesuffix(".json.gz")
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError("Invalid date")
            if day > cutoff.astimezone(BANGKOK).date().isoformat():
                continue
            doc = read(filepath)
            if not isinstance(doc, dict) or doc.get("sport") != SPORT[discipline] or doc.get("date") != day or not isinstance(doc.get("matches"), list):
                raise ValueError("Archive scope mismatch")
        except (OSError, EOFError, ValueError, TypeError):
            boards[day] = {"state": "invalid"}
            continue
        rows = doc["matches"]
        boards[day] = {"state": "available" if rows else "empty", "rows": len(rows),
                       "completed": sum(isinstance(r, dict) and r.get("status") == "completed" for r in rows)}
        boards[day]["scheduled"] = sum(isinstance(r, dict) and r.get("status") == "scheduled" for r in rows)
        boards[day]["live"] = sum(isinstance(r, dict) and r.get("status") == "live" for r in rows)
        health = doc.get("sourceHealth") or doc.get("sourceReports") or []
        boards[day]["sources"] = [{"provider": h.get("provider"), "status": h.get("status")}
                                   for h in health if isinstance(h, dict) and h.get("provider") and h.get("status")]
        for row in rows:
            match, reason = source_match(row, day, cutoff, discipline)
            if match:
                candidates.append(match)
            else:
                excluded[reason] += 1
                if (reason in ("source_conflict", "invalid_final_result") and
                    isinstance(row.get("provider"), str) and isinstance(row.get("id"), str)):
                    blocked.add((row["provider"], row["id"]))
    if boards:
        start, end = date.fromisoformat(min(boards)), cutoff.astimezone(BANGKOK).date()
        for i in range((end - start).days + 1):
            boards.setdefault((start + timedelta(days=i)).isoformat(), {"state": "missing"})
    return dict(sorted(boards.items())), candidates


def periods(boards):
    weeks, months, years = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    for day, board in boards.items():
        d = date.fromisoformat(day)
        week_y, week, _ = d.isocalendar()
        for group in (weeks[f"{week_y}-W{week:02}"], months[day[:7]], years[day[:4]]):
            group[board["state"]] += 1
            group["rows"] += board.get("rows", 0)
            group["completed"] += board.get("completed", 0)
    return {"weeks": weeks, "months": months, "years": years}


def build(dist, cutoff):
    excluded = Counter()
    blocked = set()
    aliases = canonical_aliases(dist / "sports-detail/volleyball/history.json.gz")
    inventory, candidates = {}, []
    for discipline, path in ARCHIVES.items():
        folder = dist / path
        if not folder.is_dir():
            raise ValueError(f"Missing archive folder {path}")
        boards, rows = read_folder(folder, discipline, cutoff, excluded, blocked)
        inventory[discipline] = {"days": boards, **periods(boards)}
        candidates.extend(rows)
    matches = select_records(candidates, aliases, excluded, blocked)
    states = Counter(m["setState"] for m in matches)
    meta = {
        "publishedCutoff": cutoff.isoformat(timespec="microseconds"),
        "eligible": len(matches), "complete": states["complete"], "missing": states["missing"], "invalid": states["invalid"],
        "setCoverage": round(100 * states["complete"] / len(matches), 2) if matches else None,
        "genderKnown": sum(bool(m["gender"]) for m in matches),
        "seasonKnown": sum(bool(m["season"]) for m in matches),
        "latestObservation": max((m["observed"] for m in matches), default=None),
        "excluded": excluded, "inventory": inventory,
    }
    return {"version": "4.7", "schema": 1, "meta": meta, "matches": matches}


def publish(path, feed):
    if (not feed["matches"] or any(b["state"] == "invalid" for report in feed["meta"]["inventory"].values()
                                   for b in report["days"].values())):
        raise ValueError("Empty or malformed inputs; prior analytics asset is retained")
    raw = gzip.compress(json.dumps(feed, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(raw)
        os.replace(temp.name, path)
    finally:
        if os.path.exists(temp.name):
            os.unlink(temp.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--now", type=_stamp, default=datetime.now(timezone.utc))
    parser.add_argument("--report", action="store_true", help="measure existing records without writing")
    args = parser.parse_args()
    feed = build(args.dist, args.now)
    if not args.report:
        publish(args.dist / "sports-detail/volleyball/set-analysis.json.gz", feed)
    print(json.dumps({k: v for k, v in feed["meta"].items() if k != "inventory"}, sort_keys=True))


if __name__ == "__main__":
    main()
