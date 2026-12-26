"""Read the four public team archives, using the research module 01 eligibility rules."""
import datetime as dt
import gzip
import json
import re
import zlib
from collections import Counter, defaultdict
from pathlib import Path

TH = dt.timezone(dt.timedelta(hours=7))
SPORTS = ('football', 'basketball', 'volleyball', 'badminton')
BAD = re.compile(r'retir|walk.?over|withdraw|abandon|cancel|forfeit|penalt|awarded|default', re.I)
CLOCK = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)', re.I)
READ_ERRORS = (OSError, ValueError, EOFError, zlib.error, KeyError, TypeError, AttributeError)


def _time(v):
    if isinstance(v, str) and CLOCK.fullmatch(v):
        try:
            return dt.datetime.fromisoformat(v.upper()).astimezone(dt.timezone.utc)
        except (ValueError, OverflowError):
            pass
    return None


def _text(v):
    return str(v).strip() if type(v) in (str, int) else ''


def _score(v):
    if type(v) is str and re.fullmatch('[0-9]{1,16}', v):
        v = int(v)
    if type(v) is int and 0 <= v <= 2**53-1:
        return v
    return None


def _detail(sport, raw, final, discipline):
    """A bad period invalidates the breakdown, not a separately verified final."""
    if (not isinstance(raw, list) or len(raw) != 2 or not all(isinstance(side, list) for side in raw)
            or len(raw[0]) != len(raw[1]) or not 2 <= len(raw[0]) <= 20):
        return ''
    n = len(raw[0])
    a, b = ([_score(x) for x in side] for side in raw)
    if None in a or None in b:
        return ''
    if sport in ('football', 'basketball'):
        if [sum(a), sum(b)] != final or (n != 2 and (sport == 'football' or n < 4)):
            return ''
        if any(sum(a[:i]) != sum(b[:i]) for i in range(4, n)):
            return ''
    else:
        badminton = sport == 'badminton'
        if badminton and discipline not in ('singles', 'doubles'):
            return ''
        target = 2 if badminton else 3
        if max(final) != target or sum(final) != n:
            return ''
        wins = [0, 0]
        for i, (x, y) in enumerate(zip(a, b)):
            if target in wins:
                return ''
            lo, hi = sorted((x, y))
            threshold = 21 if badminton else (15 if i == 4 else 25)
            normal = hi == threshold and lo <= threshold-2
            extended = hi > threshold and hi-lo == 2
            capped = badminton and hi == 30 and lo == 29
            if (badminton and hi > 30) or not (normal or extended or capped):
                return ''
            wins[int(x < y)] += 1
        if wins != final:
            return ''
    return ' '.join(f'{x}-{y}' for x, y in zip(a, b))


def _conflict(m):
    return (bool(m.get('sourceConflicts')) or isinstance(m.get('sourceConflicts'), dict)
            or bool(m.get('periodScoreConflict')))


def _row(m, sport, now):
    if m.get('status') != 'completed' or _conflict(m) or BAD.search(_text(m.get('statusDetail'))):
        return None
    start = _time(m.get('start'))
    if not start or start > now or start.astimezone(TH).date().isoformat() != m['date']:
        return None
    checked = _time(m.get('checkedAt'))
    if m.get('checkedAt') is not None and not (checked and start <= checked <= now+dt.timedelta(minutes=5)):
        return None
    key, provider, ak, bk = (_text(m.get(k)) for k in ('id','provider','aKey','bKey'))
    if not all((key, provider, ak, bk)) or ak == bk:
        return None
    raw = m.get('score')
    if not isinstance(raw, list) or len(raw) != 2:
        return None
    score = [_score(v) for v in raw]
    if None in score:
        return None
    x, y = score
    winner = 1 if x > y else 2 if x < y else 'draw'
    if type(m.get('winner')) is not type(winner) or m['winner'] != winner or (x == y and sport != 'football'):
        return None
    gender = m.get('gender') if m.get('gender') in ('men','women','mixed') else 'unknown'
    discipline = 'teams'
    if sport == 'badminton':
        discipline = m.get('discipline') if m.get('discipline') in ('singles','doubles','teams') else 'unknown'
    details = _detail(sport, m.get('periodScores'), score, discipline)
    return [m['date'], start.astimezone(TH).strftime('%H:%M'), _text(m.get('a')) or ak,
            _text(m.get('b')) or bk, x, y, _text(m.get('competition')), provider, key,
            gender, discipline, details, ak, bk]


def _recover(m, board, reversed_ids, now):
    """Use the daily result only to complete an existing, identically ordered fixture."""
    r = board.get(_text(m.get('id')))
    if (not r or r.get('status') != 'completed' or _conflict(m) or BAD.search(_text(m.get('statusDetail')))
            or any(v.get('supplemental') or v.get('halfScoreConflict') or v.get('kickoffConfirmed') is False
                   for v in (m, r))):
        return None
    if any(not _text(m.get(k)) or m[k] != r.get(k) for k in ('id','provider','date','aId','bId','competition')):
        return None
    if m['aId'] == m['bId'] or any(_text(m[k]) in ('0','-1','-2','None') for k in ('aId','bId')):
        return None
    if any(_text(m.get(k)) and _text(r.get(k)) and m[k] != r[k] for k in ('gender','discipline','country','a','b')):
        return None
    start, old, new = _time(m.get('start')), _time(m.get('checkedAt')), _time(r.get('checkedAt'))
    if not (start and old and new and start == _time(r.get('start')) and old < new <= now and start <= new):
        return None
    aliases = m.get('aliasIds') or []
    if not isinstance(aliases, list):
        return None
    for alias in aliases:
        alias = _text(alias)
        if alias == _text(m['id']) or alias not in board:
            continue
        alt = board[alias]
        if not alt or _conflict(alt) or alt.get('halfScoreConflict'):
            return None
        if alt.get('status') == 'completed':
            score = alt.get('score')
            if not isinstance(score, list) or len(score) != 2 or not isinstance(r.get('score'), list):
                return None
            if list(map(str, score[::-1] if alias in reversed_ids else score)) != list(map(str, r['score'])):
                return None
        elif alt.get('status') in ('cancelled','postponed','abandoned'):
            at = _time(alt.get('checkedAt'))
            if at and at >= new:
                return None
    return dict(r, aKey=m.get('aKey'), bKey=m.get('bKey'), gender=r.get('gender') or m.get('gender'),
                discipline=r.get('discipline') or m.get('discipline'))


def _archive(path, sport):
    with gzip.open(path, 'rb') as handle:
        doc = json.load(handle)
    if doc.get('sport') != sport or not isinstance(doc.get('matches'), list):
        raise ValueError('wrong sport or invalid archive')
    return doc


def _daily(dist, sport, dates, generated, invalid):
    if not dates or not generated:
        return
    root = dist/'sports-daily'
    try:
        doc = json.loads((root/'index.json').read_bytes())
        index = doc['sports'][sport]['dates']
        if doc.get('timezone', 'Asia/Bangkok') != 'Asia/Bangkok' or not isinstance(index, dict):
            raise ValueError('invalid daily index')
    except READ_ERRORS:
        invalid.update(dates)
        return
    for day in sorted(dates):
        entry = index.get(day)
        if not entry:
            continue
        try:
            count, checked = entry.get('matches'), _time(entry.get('checkedAt'))
            if type(count) is not int or count < 0 or (count and not checked):
                raise ValueError('bad daily count or timestamp')
            if not count or checked <= generated:
                continue
            doc = _archive(root/sport/(day+'.json.gz'), sport)
            if doc.get('date') != day or len(doc['matches']) != count or count > 20000:
                raise ValueError('invalid daily document')
            board = {}
            for m in doc['matches']:
                key = _text(m.get('id'))
                if key:
                    board[key] = None if key in board else m
            yield day, board
        except READ_ERRORS:
            invalid.add(day)


def collect(dist: Path, sport: str, start: str, end: str):
    """Return compact verified rows and an audit for the inclusive Bangkok date range."""
    first, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if sport not in SPORTS or first > last or first.isoformat() != start or last.isoformat() != end:
        raise ValueError('invalid sport or dates')
    days = {(first+dt.timedelta(days=i)).isoformat() for i in range((last-first).days+1)}
    audit = {'read': 0, 'missing': [], 'invalid': [], 'checkedAt': ''}
    try:
        archive = _archive(dist/'sports-detail'/sport/'history.json.gz', sport)
    except FileNotFoundError:
        audit['missing'] = sorted(days)
        return [], audit
    except READ_ERRORS:
        audit['invalid'] = sorted(days)
        return [], audit

    now = dt.datetime.now(dt.timezone.utc)
    generated = _time(archive.get('generatedAt'))
    latest = generated if generated and generated <= now else None
    aliases = archive.get('reversedAliases') or []
    reversed_ids = {_text(k) for k in aliases} if isinstance(aliases, list) else None
    observed, invalid = set(), set()
    pending = defaultdict(list)
    rows, ids, pairs = [], Counter(), Counter()

    def accept(m):
        nonlocal latest
        row = _row(m, sport, now)
        if not row:
            return
        checked = _time(m.get('checkedAt'))
        if checked and checked <= now and (not latest or checked > latest):
            latest = checked
        scope = (row[7], row[9], row[10])
        key = scope, row[8]
        pair = scope, row[0], _time(m['start']), *sorted(row[-2:])
        ids[key] += 1
        pairs[pair] += 1
        rows.append((row, key, pair))

    for m in archive['matches']:
        if not isinstance(m, dict) or not isinstance(m.get('date'), str) or m['date'] not in days:
            continue
        audit['read'] += 1
        if audit['read'] > 100000:
            raise ValueError('team history exceeds module 01 limit')
        observed.add(m['date'])
        if m.get('status') in ('scheduled', 'live'):
            pending[m['date']].append(m)
        else:
            accept(m)
    if reversed_ids is None:
        # Alias orientation cannot be verified. Keep only historical results.
        invalid.update(pending)
        pending.clear()
    for day, board in _daily(dist, sport, pending, generated, invalid):
        for m in pending[day]:
            final = _recover(m, board, reversed_ids, now)
            if final:
                accept(final)
    audit.update(missing=sorted(days-observed), invalid=sorted(invalid),
                 checkedAt=latest.isoformat().replace('+00:00', 'Z') if latest else '')
    kept = [row for row, key, pair in rows if ids[key] == 1 and pairs[pair] == 1]
    return sorted(kept, key=lambda r: (r[0],r[1],r[8])), audit
