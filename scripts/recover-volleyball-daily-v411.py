"""Apply bounded volleyball field recovery to the retained daily boards."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import gzip
import json
import os
import tempfile

from volleyball_daily_recovery_v411 import (
    TH, before_kickoff_table, cached_native_points_pair, cached_native_rank_pair, cached_native_record_pair, fill_cbv_final, fill_espn, fill_gender, gender_blocked, historical_gender_index, retain_native_gender, ids, known_identity,
    previous_table, reconcile_placeholders, recover_points_pair, recover_rank_pair, recover_win_loss_pair, retained_native_rank_pair, result_index, retain_fixture_metadata, retain_result_sets, standings_index, team_form, time, valid_win_loss,
)

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "data/volleyball-v411-reviewed-espn-fields.json"
MAX_ARCHIVE_BYTES = 32 * 1024 * 1024


def read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as stream:
        data = stream.read(MAX_ARCHIVE_BYTES + 1)
    if len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("Volleyball recovery input exceeds size limit")
    return json.loads(data)


def checked_board(doc, day):
    if (not isinstance(doc, dict) or doc.get("sport") != "volleyball" or doc.get("date") != day or
        not isinstance(doc.get("matches"), list) or not all(isinstance(r, dict) for r in doc["matches"])):
        raise ValueError(f"Invalid volleyball archive {day}")
    if "supersededBracketSlots" in doc and not isinstance(doc["supersededBracketSlots"], dict):
        raise ValueError(f"Invalid historical slot evidence {day}")
    return doc


def recovery(docs, history, observations, days, now, saved_tables=(), previous_tables=None, context_tables=None):
    """Mutate only selected day boards. Return timestamped field and conflict evidence."""
    active = {day: docs[day] for day in days if day in docs}
    retired = reconcile_placeholders(active, now)
    rows = [r for d in docs.values() for r in d["matches"]]
    history = list(history)
    gender = historical_gender_index(rows, history, now)
    tables, table_conflicts = standings_index(rows + [r for r in history if isinstance(r,dict)], now, saved_tables)
    retained = defaultdict(list)
    for row in history:
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            retained[row["id"]].append(row)
    forms = result_index(rows + list(history), now)
    evidence = defaultdict(list)
    for item in observations:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            evidence[item["id"]].append(item)
    reports = {}
    for day, doc in active.items():
        duplicates = Counter(r.get("id") for r in doc["matches"] if isinstance(r.get("id"), str))
        counts, review = Counter(), Counter()
        for row in doc["matches"]:
            kickoff = time(row.get("start"))
            seen = time(row.get("checkedAt"))
            if row.get("sourceConflicts"):
                review["source_conflict"] += 1
                continue
            if not known_identity(row) or duplicates[row["id"]] != 1:
                review["unresolved_or_duplicate"] += 1
                continue
            if (row.get("date") != day or not kickoff or kickoff.astimezone(TH).date().isoformat() != day
                or row.get("kickoffConfirmed") is False or not seen or seen > now):
                review["unverified_kickoff_or_observation"] += 1
                continue
            native = evidence.get(row["id"], [])
            if len(native) == 1:
                fill = fill_cbv_final if native[0].get("provider") == "CBV" else fill_espn
                counts.update(fill(row, native[0], now))
            if retain_native_gender(row, retained.get(row["id"], []), now):
                counts["gender"] += 1
                counts["nativeGenderRetained"] += 1
            elif fill_gender(row, gender, now):
                counts["gender"] += 1
            elif gender_blocked(row):
                review["gender_conflicting_native_evidence"] += 1
            counts.update(retain_fixture_metadata(row, retained.get(row["id"], []), now))
            if retain_result_sets(row, retained.get(row["id"], []), now):
                counts["periodScores"] += 1
            table = before_kickoff_table(row, tables, now)
            rank_pair = table if row.get("provider") == "ESPN" else retained_native_rank_pair(row, retained.get(row["id"], []), now)
            counts["nativeRankSides"] += recover_rank_pair(row, rank_pair, now)
            current = row.get("standings")
            missing_rank = not isinstance(current,list) or len(current)!=2 or any(
                not isinstance(s,dict) or type(s.get("rank")) not in (int,float)
                or not 0<s["rank"]<1000000 or int(s["rank"])!=s["rank"] for s in current)
            if missing_rank and row.get("provider")=="Scores24" and context_tables is not None:
                cached, reason = cached_native_rank_pair(row, context_tables, now)
                if cached:
                    added = recover_rank_pair(row, cached, now)
                    counts["nativeRankSides"] += added
                    counts["cachedNativeRankSides"] += added
                    if not added:review["cached_rank_existing_evidence_mismatch"] += 1
                else:
                    review["cached_rank_"+reason] += 1
            points_pair = retained_native_rank_pair(row, retained.get(row["id"], []), now, metric="points")
            counts["nativePointsSides"] += recover_points_pair(row, points_pair, now)
            current = row.get("standings")
            missing_points = not isinstance(current,list) or len(current)!=2 or any(
                not isinstance(s,dict) or type(s.get("points")) not in (int,float)
                or not 0<=s["points"]<1000000 or int(s["points"])!=s["points"] for s in current)
            if missing_points and row.get("provider")=="Scores24" and context_tables is not None:
                cached, reason = cached_native_points_pair(row, context_tables, now)
                if cached:
                    added = recover_points_pair(row, cached, now)
                    counts["nativePointsSides"] += added
                    counts["cachedNativePointsSides"] += added
                    if not added:review["cached_points_existing_evidence_mismatch"] += 1
                else:
                    review["cached_points_"+reason] += 1
            record_pair = table if row.get("provider") == "ESPN" else retained_native_rank_pair(row, retained.get(row["id"], []), now, metric="record")
            counts["nativeWinLossFields"] += recover_win_loss_pair(row, record_pair, now)
            current = row.get("standings")
            missing_record = not isinstance(current,list) or len(current)!=2 or not all(valid_win_loss(s) for s in current)
            if missing_record and row.get("provider")=="Scores24" and context_tables is not None:
                cached, reason = cached_native_record_pair(row, context_tables, now)
                if cached:
                    added = recover_win_loss_pair(row, cached, now)
                    counts["nativeWinLossFields"] += added
                    counts["cachedNativeWinLossFields"] += added
                    if not added:review["cached_record_existing_evidence_mismatch"] += 1
                else:
                    review["cached_record_"+reason] += 1
            previous_ranks = previous_table(row, table, previous_tables or {}, now)
            form = team_form(row, forms, now)
            previous = row.get("volleyballRecovery")
            if table is None and form is None:
                continue
            result = {"schema": 1, "id": row["id"], "date": day, "start": row["start"],
                      "teamIds": list(ids(row)), "provider": row["provider"], "gender": row.get("gender"),
                      "competition": row["competition"], "discipline": row["discipline"]}
            if table:
                result["standings"] = table
            if previous_ranks:
                result["previous"] = previous_ranks
            if form:
                result["form"] = form
            if previous != result:
                row["volleyballRecovery"] = result
                counts["preKickoffTableSides"] += len(table or [])
                counts["previousRankSides"] += sum(bool(s) for s in previous_ranks or [])
                counts["formSides"] += sum(s["scopes"]["overall"]["25"]["played"] > 0 for s in (form or []))
        reports[day] = {"recovered": dict(counts), "review": dict(review)}
    return reports, retired, tables, table_conflicts


def encoded(doc):
    return gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)


def stage(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(content)
    return Path(stream.name)


def publish_batch(files):
    """Stage all files before replacement. Restore replaced bytes if a write fails."""
    original = {p: p.read_bytes() if p.exists() else None for p in files}
    pending = {}
    written = []
    try:
        for path, raw in files.items():
            pending[path] = stage(path, raw)
        for path, prepared in pending.items():
            os.replace(prepared, path)
            written.append(path)
    except OSError:
        for path in reversed(written):
            old = original[path]
            if old is None:
                path.unlink(missing_ok=True)
            else:
                temp = stage(path, old)
                try:
                    os.replace(temp, path)
                finally:
                    temp.unlink(missing_ok=True)
        raise
    finally:
        for prepared in pending.values():
            prepared.unlink(missing_ok=True)


def run(root, now, apply=False, out=None):
    directory = root / "dist/sports-daily/volleyball"
    docs, files = {}, {}
    for path in sorted(directory.glob("*.json.gz")):
        day = path.name.removesuffix(".json.gz")
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError("Unexpected daily file name")
        docs[day] = checked_board(read(path), day)
        files[day] = path
    today = now.astimezone(TH).date()
    days = [(today + timedelta(days=n)).isoformat() for n in (-2, -1, 0, 1, 2)]
    before = {day: encoded(docs[day]) for day in days if day in docs}
    manifests = (EVIDENCE.name, "volleyball-v411-reviewed-cbv-final.json")
    observations = [record for name in manifests if (manifest := root / "data" / name).exists()
                    for record in read(manifest).get("records", [])]
    history_path = root / "data/sports-history.json.gz"
    history = read(history_path).get("matches", {}).get("volleyball", {}) if history_path.exists() else {}
    snapshot_path = root / "data/volleyball-v411-standings.json.gz"
    saved_tables = read(snapshot_path)["observations"] if snapshot_path.exists() else []
    prior_path = root / "data/previous-league-tables.json.gz"
    previous_tables = read(prior_path) if prior_path.exists() else {}
    from volleyball_cached_season_review_v659 import read_cache
    context_tables = read_cache(root / "data/sports-context.json.gz").get("tables", {})
    reports, retired, tables, conflicts = recovery(docs, history.values(), observations, days, now, saved_tables, previous_tables, context_tables)
    report = {"version": "4.11", "date": str(today), "checkedAt": now.isoformat(), "days": reports,
              "standingsConflicts": conflicts, "superseded": [{k: v for k, v in s.items() if k != "original"} for s in retired],
              "standingsSnapshots": sum(map(len, tables.values()))}
    writes = {}
    if apply:
        destination = (out / "dist/sports-daily/volleyball") if out else directory
        for day in before:
            data = encoded(docs[day])
            if before[day] != data or out:
                writes[destination / files[day].name] = data
        if retired:
            index_path = root / "dist/sports-daily/index.json"
            index = read(index_path)
            dates = index["sports"]["volleyball"]["dates"]
            for day in before.keys() & dates.keys():
                dates[day]["matches"] = len(docs[day]["matches"])
            writes[(out or root) / "dist/sports-daily/index.json"] = json.dumps(
                index, ensure_ascii=False, separators=(",", ":"),
            ).encode()
        # The index consists solely of standings already present in retained public boards.
        snapshot_path = (out / "data" / snapshot_path.name) if out else snapshot_path
        snapshots = [{"tableKey": key[0], "teamId": key[1], "observations": sorted(rows, key=lambda s: time(s["checkedAt"]))}
                     for key, rows in sorted(tables.items())]
        data = encoded({"schema": 1, "observations": snapshots, "scope": "retained_public_espn_league_tables"})
        if not snapshot_path.exists() or snapshot_path.read_bytes() != data:
            writes[snapshot_path] = data
        publish_batch(writes)
    report["writtenBoards"] = sum(p.parent.name == "volleyball" for p in writes)
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--now", type=time)
    args = parser.parse_args()
    if args.out and not args.apply:
        parser.error("--out requires --apply")
    print(json.dumps(run(ROOT, args.now or datetime.now(timezone.utc), args.apply, args.out), ensure_ascii=False))


if __name__ == "__main__":
    main()
