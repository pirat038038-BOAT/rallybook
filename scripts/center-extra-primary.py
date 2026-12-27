"""Supplementary public Scores24 boards, excluding the three ESPN leagues."""
import argparse
from collections import Counter
from datetime import timedelta
from pathlib import Path
import re
import runpy
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
EXTRA = runpy.run_path(str(ROOT / 'scripts/refresh-extra-sports.py'))
SOURCE = runpy.run_path(str(ROOT / 'scripts/center-rackets.py'))
read, now, iso = SOURCE['read'], SOURCE['now'], SOURCE['iso']
SPORTS = {'BS':'baseball', 'IH':'hockey', 'AF':'americanfootball'}
MAJOR = re.compile(r'^(?:MLB|NHL|NFL|Major League Baseball|National Hockey League|National Football League)\b', re.I)


def load(sport):
    path = OUT / (sport + '-extra.json.gz')
    doc = read(path)
    if doc:
        if doc['sport'] != sport:
            raise ValueError('Feed mismatch')
        return doc
    rows = {}
    for p in sorted((ROOT / 'dist/sports-extra' / SPORTS[sport]).glob('????-??-??.json.gz')):
        for row in read(p).get('matches', []):
            if allowed(row, sport):
                rows[row['id']] = row
    return dict(sport=sport, matches=list(rows.values()), teams={})


def allowed(row, sport):
    return (row.get('provider') == 'Scores24' and row['id'].startswith('scores24-' + SPORTS[sport] + '-')
            and not MAJOR.match(row['competition'].strip()) and not row.get('sourceConflicts')
            and all(row.get(k) for k in ('a', 'b', 'aId', 'bId', 'competition', 'date', 'start', 'checkedAt'))
            and row['aId'] != row['bId'])


def refresh(backfill=False):
    feeds = {s:load(s) for s in SPORTS}
    policy = read(ROOT / 'data/sports-source-backoff.json')
    if (policy.get('scores24.live', {}).get('retryAfter', 0) > time.time()
            or SOURCE['blocked']('TT', read(OUT / 'TT.json.gz'))
            or any(d.get('retryAfter') and SOURCE['instant'](d['retryAfter']) > now() for d in feeds.values())):
        print('Scores24 shared backoff')
        return
    today = now().astimezone(EXTRA['TZ']).date()
    days = {str(today+timedelta(days=i)) for i in (-1, 0, 1)}
    observed = {s:[] for s in SPORTS}
    reports = {s:[] for s in SPORTS}
    retry = None
    deadline = time.monotonic() + 55
    requests = [(day, sport) for day in EXTRA['source_day_plan'](today) for sport in SPORTS]
    if backfill:
        # Close the gap since the last archived NCAA results, including bowls.
        first = today - timedelta(days=10)
        days.update(str(first + timedelta(days=i)) for i in range(9))
        requests = [(today - timedelta(days=n), 'AF') for n in range(3, 12)]
    for day, sport in requests:
        slug = SPORTS[sport]
        if retry or time.monotonic() >= deadline:
            break
        try:
            rows, proof = EXTRA['fetch'](slug, day.isoformat(), iso(now()))
            observed[sport].extend(r for r in rows if r['date'] in days and allowed(r, sport))
            reports[sport].append(proof)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            print(sport, day, type(exc).__name__, getattr(exc, 'code', ''), flush=True)
            if isinstance(exc, HTTPError) and exc.code in (401, 403, 429):
                retry = SOURCE['backoff'](exc)
        finally:
            time.sleep(0.45)
    for s, packet in feeds.items():
        if not reports[s] and not retry and (OUT / (s + '-extra.json.gz')).exists():
            continue
        fresh = observed[s]
        path = OUT / (s + '-extra.json.gz')
        rows = {r['id']:r for r in packet['matches']}
        for row in fresh:
            prior = rows.get(row['id'])
            if prior:
                if not EXTRA['exact_identity'](prior, row):
                    continue
                if prior['status'] == 'completed' and (row['status'] != 'completed'
                        or row['score'] != prior['score'] or row['winner'] != prior['winner']):
                    continue
                row = EXTRA['recover_metadata'](prior, row)
            rows[row['id']] = row
        if not rows:
            continue
        if fresh:
            matches = sorted(rows.values(), key=lambda m: (m['start'], m['id']))
            EXTRA['recover_league_countries'](matches, matches)
            packet.update(checkedAt=iso(now()), matches=matches, sourceReports=reports[s])
            packet.pop('retryAfter', None)
        elif not path.exists():
            packet['checkedAt'] = max((r['checkedAt'] for r in rows.values()), key=SOURCE['instant'])
        elif not retry:
            continue
        if retry:
            packet['retryAfter'] = retry
        EXTRA['save'](path, packet)
        print(s, len(rows), 'retained', len(fresh), 'observed', Counter(r['date'] for r in fresh), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh', action='store_true')
    mode.add_argument('--backfill', action='store_true', help='Backfill the preceding week of NCAA results')
    refresh(parser.parse_args().backfill)
