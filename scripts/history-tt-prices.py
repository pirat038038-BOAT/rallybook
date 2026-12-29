"""Recover Scores24 prices for TT matches rotated out of the rolling source.

The release's native ID map connects the source fixture to the archived
Rallybook match and Thai date. No approximate names or date-only joins.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
import argparse
import gzip
import json
import re
import runpy

UTIL = runpy.run_path(str(Path(__file__).with_name('history-odds-source.py')))
FILE = 'data/history-tt-prices/TT.json.gz'
PREFIX = 'https://scores24.live/en/table-tennis/m-'
NATIVE = 'scores24-tabletennis-'
WEEK = 7 * 86400


def seed(matches, refs, active, now):
    """Index only matches absent from the current Scores24 feed."""
    index = defaultdict(list)
    for key, ref in refs.items():
        if key.startswith(NATIVE) and len(ref) == 2:
            index[tuple(ref)].append(key[len(NATIVE):])
    fixtures = []
    for r in matches:
        link = r.get('source') or ''
        if (not link.startswith(PREFIX) or link in active or r.get('provider') != 'Scores24'
                or r.get('status') != 'completed' or r.get('prices') or r.get('identityReview')
                or r.get('sourceConflicts') or r.get('historyIdentityReview')):
            continue
        ids = index[r['date'], r['id']]
        start = UTIL['instant'](r.get('start'))
        points = UTIL['points'](r)
        if (len(ids) != 1 or not start or start >= now
                or str(start.astimezone(UTIL['TH']).date()) != r['date']
                or not points or points[0] == points[1]
                or r.get('winner') != ('a' if points[0] > points[1] else 'b')
                or not re.fullmatch(r'[\w-]{1,180}', link[len(PREFIX):], re.ASCII)
                or not re.fullmatch(r'[\w-]{1,64}', ids[0], re.ASCII)):
            continue
        fixtures.append([link[len(PREFIX):], ids[0], r['start'], r['a'], r['b'], *points, r['id']])
    slugs, ids = (Counter(r[i] for r in fixtures) for i in (0, 1))
    return [r for r in fixtures if slugs[r[0]] == ids[r[1]] == 1]


def refresh(read_committed):
    """Retry one bounded historical batch a week. Preserve prior verified prices."""
    read = UTIL['read']
    doc = read(read_committed, FILE)
    now = datetime.now(timezone.utc)
    clock = int(now.timestamp())
    if not doc.get('pending') or doc.get('next', 0) > clock:
        return {}
    policy = read(read_committed, 'data/sports-source-backoff.json').get(UTIL['HOST'], {})
    checkpoint = read(read_committed, UTIL['PATH'] + 'checkpoint.json')
    tt = read(read_committed, 'dist/center-feeds/TT.json.gz')
    retry = UTIL['instant'](tt.get('retryAfter'))
    if clock < max(policy.get('retryAfter', 0), checkpoint.get('next', 0)) or retry and retry > now:
        return {}
    pending = doc['pending']
    active = {m.get('source') for m in tt.get('matches', ())}
    work = [r for r in pending if r[1] not in doc['prices'] and PREFIX + r[0] not in active
            and checkpoint.get('absent', {}).get('TT/' + r[1], 0) <= clock]
    batch = next(UTIL['batches']('TT', work), None)
    if not batch:
        return {}
    doc['next'] = clock + WEEK
    try:
        quotes = UTIL['collect']('TT', batch)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        if isinstance(exc, HTTPError):
            doc['next'] = max(doc['next'], UTIL['pause'](exc))
        print('::warning::Retaining prior table tennis prices', type(exc).__name__)
    else:
        doc['prices'].update(quotes)
        attempted = {r[1] for r in batch}
        doc['pending'] = [r for r in pending if r[1] not in attempted] + [
            r for r in batch if r[1] not in quotes]
    return {FILE: UTIL['packed'](doc)}


def attach(records, doc, now):
    # Match ID and URL must agree before the common kickoff + names + result checks.
    prices = doc.get('prices', {})
    by_game = defaultdict(list)
    for native, quote in prices.items():
        if len(quote) == 10 and quote[1] == native:
            by_game[quote[7]].append(quote)
    targets = []
    for rows in records.values():
        for r in rows:
            offers = by_game.get(r['id'])
            if not offers or len(offers) != 1 or r.get('identityReview'):
                continue
            if r.get('source') == PREFIX + offers[0][0]:
                targets.append(r)
    return UTIL['apply_scores']('TT', {'matches': targets}, now, prices)


def apply(code, meta, records, now):
    if code != 'TT':
        return 0
    return attach(records, UTIL['read'](UTIL['read_disk'], FILE), now)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--seed', type=Path, metavar='TOUR', help='Directory of sn-TT-*.json.gz files')
    group.add_argument('--refresh', action='store_true')
    parser.add_argument('--refs', type=Path, help='Matching release center/data/refs/TT.json.gz')
    args = parser.parse_args()
    if args.seed:
        if not args.refs:
            parser.error('--seed requires --refs')
        read = UTIL['read']
        doc = read(UTIL['read_disk'], FILE) or {'prices': {}, 'pending': [], 'next': 0}
        refs = json.loads(gzip.decompress(args.refs.read_bytes()))
        active = {r['source'] for r in read(UTIL['read_disk'], 'dist/center-feeds/TT.json.gz')['matches']}
        games = (r for path in sorted(args.seed.glob('sn-TT-*.json.gz'))
                 for rows in json.loads(gzip.decompress(path.read_bytes())).values() for r in rows)
        seen = set(doc['prices']) | {r[1] for r in doc['pending']}
        doc['pending'].extend(r for r in seed(games, refs, active, datetime.now(timezone.utc))
                              if r[1] not in seen)
        updates = {FILE: UTIL['packed'](doc)}
    else:
        updates = refresh(UTIL['read_disk'])
    for name, body in updates.items():
        out = UTIL['ROOT'] / name
        out.parent.mkdir(exist_ok=True, parents=True)
        tmp = out.with_suffix('.tmp')
        tmp.write_bytes(body)
        tmp.replace(out)
