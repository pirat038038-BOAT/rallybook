"""Retain superseded ESPN tipoffs while publishing a single confirmed day."""
import argparse
from collections import defaultdict
from copy import deepcopy
import datetime as dt
import gzip
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Asia/Bangkok')
MATCH_ID = re.compile(r'espn-basketball-([1-9][0-9]*)')
SOURCE = re.compile(r'https://www\.espn\.com/(?:mens-college-basketball|womens-college-basketball|nba|wnba)/game/_/gameId/([1-9][0-9]*)(?:/[A-Za-z0-9_-]+)?')
NATIVE_SCOPE = ('id', 'provider', 'source', 'aId', 'bId', 'a', 'b', 'competition', 'gender')


def stamp(value):
    try:
        parsed = dt.datetime.fromisoformat(value)
        return parsed if parsed.utcoffset() is not None else None
    except (TypeError, ValueError):
        return None


def proof(row, day, now):
    match = MATCH_ID.fullmatch(str(row.get('id', '')))
    source = SOURCE.fullmatch(str(row.get('source', '')))
    start, observed = (stamp(row.get(k)) for k in ('start', 'checkedAt'))
    teams = tuple(row.get(k) for k in ('aId', 'bId'))
    if (row.get('provider') != 'ESPN' or not match or not source or match[1] != source[1]
            or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False
            or not all(re.fullmatch(r'[1-9][0-9]*', str(v)) for v in teams) or str(teams[0]) == str(teams[1])
            or not all(isinstance(row.get(k), str) and row[k].strip() for k in ('a', 'b', 'competition'))
            or row.get('gender') not in ('men', 'women') or row.get('discipline') not in (None, '', 'teams')
            or not start or not observed or observed > now or row.get('date') != day
            or start.astimezone(TZ).date().isoformat() != day):
        return None
    return observed, start


def clean_scheduled(row, observed, start):
    return (row.get('status') == 'scheduled' and observed < start
            and row.get('score') in (None, [], [None, None]) and row.get('winner') is None
            and not row.get('periodScoreConflict') and not row.get('halfScoreConflict')
            and row.get('periodScores') in (None, [], [[], []], [None, None]))


def has_verified_latest_status(row, observed, start):
    if clean_scheduled(row, observed, start):
        return True
    scores = row.get('score')
    if (row.get('status') not in ('live', 'completed') or observed < start
            or not isinstance(scores, list) or len(scores) != 2
            or not all(re.fullmatch(r'[0-9]{1,4}', str(v)) for v in scores)):
        return False
    winner = row.get('winner')
    if row['status'] == 'live':
        return winner is None
    return type(winner) is int and winner in (1, 2) and int(scores[winner-1]) > int(scores[2-winner])


def reconcile(boards, now):
    by_id = defaultdict(list)
    moves = defaultdict(dict)
    for day, doc in boards.items():
        if doc.get('sport') != 'basketball' or doc.get('date') != day or not isinstance(doc.get('matches'), list):
            raise ValueError('Invalid basketball date board: ' + day)
        for row in doc['matches']:
            if isinstance(row, dict) and MATCH_ID.fullmatch(str(row.get('id', ''))):
                by_id[row['id']].append((day, row))
    for match_id, rows in by_id.items():
        # Multiple copies on a single date cannot confirm an exact move.
        if len(rows) < 2 or len({day for day, _ in rows}) != len(rows):
            continue
        observed = [proof(row, day, now) for day, row in rows]
        if not all(observed):
            continue
        if len({at for at, _ in observed}) != len(observed):
            continue
        latest_index = max(range(len(rows)), key=lambda i: observed[i][0])
        latest_day, latest = rows[latest_index]
        if not has_verified_latest_status(latest, *observed[latest_index]):
            continue
        older = [(day, row, at) for i, ((day, row), at) in enumerate(zip(rows, observed))
                 if i != latest_index]
        if any(not clean_scheduled(row, *at) or any(row.get(k) != latest.get(k) for k in NATIVE_SCOPE)
               for _, row, at in older):
            continue
        for day, row, _ in older:
            moves[day][match_id] = {
                'previous': deepcopy(row), 'rescheduledTo': latest_day,
                'confirmedStart': latest['start'], 'confirmedAt': latest['checkedAt'],
                'basis': 'newer_exact_native_espn_fixture',
            }

    changes = {}
    for day, replacements in moves.items():
        old = boards[day]
        history = old.get('supersededFixtures', [])
        if not isinstance(history, list) or any(not isinstance(e, dict) for e in history):
            raise ValueError('Invalid basketball reschedule evidence: ' + day)
        def occurrence(entry):
            row = entry['previous']
            return row.get('id'), row.get('start'), row.get('checkedAt')
        recorded = {occurrence(e) for e in history if isinstance(e.get('previous'), dict)}
        history = history + [r for r in replacements.values() if occurrence(r) not in recorded]
        active = [r for r in old['matches'] if not isinstance(r, dict) or r.get('id') not in replacements]
        counts = old.get('providerCounts', {})
        changes[day] = {**old, 'matches': active, 'supersededFixtures': history,
                        'providerCounts': {k: sum(isinstance(r, dict) and r.get('provider') == k for r in active) for k in counts}}
    return changes


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def replace(path, content):
    temp = path.with_suffix('.fixture-date-tmp')
    try:
        temp.write_bytes(content)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def run(dist, today, now, apply=False):
    base = dist / 'sports-daily'
    boards = {}
    for i in range(-2, 8):
        day = (today + dt.timedelta(days=i)).isoformat()
        path = base / 'basketball' / (day + '.json.gz')
        if path.is_file():
            boards[day] = read(path)
    changes = reconcile(boards, now)
    if apply and changes:
        index_path = base / 'index.json'
        index = json.loads(index_path.read_text())
        dates = index['sports']['basketball']['dates']
        # Validate every index entry before writing either part.
        for day in changes:
            if dates[day]['matches'] != len(boards[day]['matches']):
                raise ValueError('Basketball reschedule daily index mismatch: ' + day)
        for day, board in changes.items():
            dates[day]['matches'] = len(board['matches'])
            replace(base / 'basketball' / (day + '.json.gz'),
                    gzip.compress(json.dumps(board, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0))
        replace(index_path, (json.dumps(index, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
    return dict(mode='apply' if apply else 'dry_run', changedDates=sorted(changes),
                supersededCopies=sum(len(boards[d]['matches']) - len(v['matches']) for d, v in changes.items()),
                networkRequests=0)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply', action='store_true')
    p.add_argument('--dist', type=Path, default=ROOT / 'dist')
    p.add_argument('--date', type=dt.date.fromisoformat)
    args = p.parse_args()
    now = dt.datetime.now(TZ)
    print(json.dumps(run(args.dist, args.date or now.date(), now, args.apply), ensure_ascii=False), flush=True)
