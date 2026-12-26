"""Retain the previous scheduled kickoff linked to a historical price binding.

Only a past, completed fixture with a second, native observation
can carry the evidence. Never edit prices, results, or either kickoff.
"""
import argparse
import datetime as dt
import gzip
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BKK = dt.timezone(dt.timedelta(hours=7))
IDENTITY = ('id', 'date', 'provider', 'source', 'competition', 'a', 'b', 'aId', 'bId')
DRAW = ('category', 'gender', 'discipline', 'round')


def stamp(value):
    instant = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if instant.utcoffset() is None:
        raise ValueError('timezone required')
    return instant.astimezone(BKK)


def trusted(m):
    if not all(isinstance(m.get(k), str) and m[k].strip() for k in IDENTITY):
        return False
    beta = (m['provider'] == 'Betapilive' and re.fullmatch('betapilive-badminton-[a-f0-9]{24}', m['id'])
            and re.fullmatch(r'https://stats\.betapilive\.com/badminton/match/[a-z0-9-]+-' + m['id'][-24:], m['source']))
    scores = (m['provider'] == 'Scores24' and re.fullmatch('scores24-badminton-[1-9][0-9]*', m['id'])
              and re.fullmatch(r'https://scores24\.live/en/badminton/m-[A-Za-z0-9-]+', m['source']))
    return ((beta or scores) and m['aId'] != m['bId'] and m['a'] != m['b']
            and not any(m.get(k) for k in ('sourceConflicts', 'supplemental', 'historyIdentityReview',
                                           'roundConflict', 'periodScoreConflict'))
            and m.get('kickoffConfirmed') is not False
            and not any(not isinstance(r, dict) or r.get('mappingConflict') for r in m.get('alsoReportedBy', [])))


def retain(board, previous, archive, revision, today):
    day = board['date']
    if (not re.fullmatch('[a-f0-9]{40}', revision) or dt.date.fromisoformat(day) >= today
            or any(d.get('sport') != 'badminton' or d.get('date') != day for d in (board, previous, archive))):
        raise ValueError('invalid history scope')
    old = {m['id']: m for m in previous['matches']}
    if len(old) != len(previous['matches']) or len({m['id'] for m in board['matches']}) != len(board['matches']):
        raise ValueError('duplicate fixture')
    observed = set()
    for q in archive['records']:
        b = q.get('dailyBinding')
        if (q.get('provider') in ('MoviOdds', 'Scores24') and q.get('market') == 'moneyline' and isinstance(b, dict)
                and q.get('matchId') == b.get('id') and b.get('id') in old
                and all(b.get(k) == old[b['id']].get(k) for k in ('id', 'aId', 'bId', 'start'))):
            observed.add(q['matchId'])
    changes = 0
    for m in board['matches']:
        if (m['id'] not in observed or 'previousSchedule' in m or m.get('status') != 'completed'
                or m.get('statusDetail') not in ('finished', 'ended') or not trusted(m)):
            continue
        p = old[m['id']]
        if (p.get('status') != 'scheduled' or not trusted(p)
                or any(m.get(k) != p.get(k) for k in IDENTITY + DRAW)):
            continue
        try:
            before, after = stamp(p['start']), stamp(m['start'])
            if (before.date().isoformat() != day or after.date().isoformat() != day
                    or not dt.timedelta() < abs(after-before) <= dt.timedelta(hours=1)
                    or not stamp(p['checkedAt']) < min(before, after) <= max(before, after) <= stamp(m['checkedAt'])):
                continue
        except (KeyError, ValueError, AttributeError, TypeError):
            continue
        fields = IDENTITY + DRAW + ('start', 'status', 'checkedAt')
        m['previousSchedule'] = dict({k: p[k] for k in fields if k in p}, revision=revision)
        changes += 1
    return changes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('day', type=dt.date.fromisoformat)
    parser.add_argument('revision', help='full commit containing the earlier dated board')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch('[a-f0-9]{40}', args.revision):
        parser.error('full revision required')
    name = args.day.isoformat() + '.json.gz'
    path = ROOT / 'dist/sports-daily/badminton' / name
    history = ROOT / 'dist/odds-history/badminton' / name
    raw = subprocess.check_output(['git', 'show', f'{args.revision}:{path.relative_to(ROOT)}'], cwd=ROOT)
    current = json.loads(gzip.decompress(path.read_bytes()))
    changes = retain(current, json.loads(gzip.decompress(raw)), json.loads(gzip.decompress(history.read_bytes())),
                     args.revision, dt.datetime.now(BKK).date())
    if args.write and changes:
        tmp = path.with_suffix('.tmp')
        tmp.write_bytes(gzip.compress(json.dumps(current, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0))
        tmp.replace(path)
    print(json.dumps(dict(date=args.day.isoformat(), evidenceRows=changes, written=bool(args.write and changes))))
