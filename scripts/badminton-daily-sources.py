"""Bangkok fixture receipts. Only bounded counters and original clocks go public."""
from collections import Counter, defaultdict
import argparse
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import unicodedata
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Asia/Bangkok')
PRIMARY = ('Scores24', 'Betapilive', 'AiScore', 'SportsAPI', 'BWF import', 'Badminton API')
STATES = ('ok', 'empty', 'partial', 'failed', 'invalid', 'not_configured', 'stale', 'deferred', 'unknown')


def instant(value):
    try:
        stamp = dt.datetime.fromisoformat(value)
        return stamp if stamp.tzinfo else None
    except (TypeError, ValueError):
        return None


def normalized(name):
    return ' '.join(sorted(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', str(name or '')).casefold())))


def participants(row):
    # Keep partner boundaries. Reordering members or reversing the two sides
    # cannot make an independent fixture. Never transfer data on a name hit.
    return tuple(sorted(tuple(sorted(normalized(n) for n in re.split(r'[/&+]', row[side])))
                        for side in ('a', 'b')))


def signatures(sides):
    return tuple(sorted(tuple(sorted(tuple(sorted(word[0] for word in p.split()))
                                    for p in side)) for side in sides))


def collision_index(rows):
    # Index the exact candidate set for collision() on larger fixture boards.
    groups = defaultdict(list)

    def keys(row):
        sides = participants(row)
        yield ('initials', signatures(sides))
        for side in sides:
            for player in side:
                yield ('member', player)
        if row.get('provider') == 'OddsPapi':
            yield ('sides', tuple(sorted([row['aId'], row['bId']])))

    for row in rows:
        for key in keys(row):
            groups[key].append(row)

    def candidates(row):
        for key in keys(row):
            yield from groups.get(key, ())
    return candidates


def collision(row, prior):
    """Quarantine signal only. It never binds players, results or markets."""
    if row.get('date') != prior.get('date'):
        return None
    x, y = participants(row), participants(prior)
    kick, other = instant(row.get('start')), instant(prior.get('start'))
    if x == y:
        context = ('competition', 'gender', 'discipline', 'round')
        exact = kick and kick == other and all(
            row.get(k) and normalized(row[k]) == normalized(prior.get(k)) for k in context)
        return 'duplicate' if exact else 'review'
    if not kick or not other or abs((kick-other).total_seconds()) > 3600:
        return None
    if {p for side in x for p in side} & {p for side in y for p in side}:
        return 'review'
    # Potential abbreviated names require manual review on both sides.
    abbreviated = any(len(word) == 1 for side in (*x, *y) for p in side for word in p.split())
    if abbreviated and signatures(x) == signatures(y):
        return 'review'
    return None


def count(n):
    return n if type(n) is int and 0 <= n <= 10_000_000 else 0


def entry(provider, status, checked, now, received=0, validated=0, deduplicated=0,
          review=0, published=0):
    when = instant(checked)
    if status not in STATES:
        status = 'unknown'
    if status in ('ok', 'partial', 'empty'):
        if not when or when > now:
            status = 'invalid'
        elif now - when > dt.timedelta(minutes=420 if provider == 'OddsPapi' else 90):
            status = 'stale'
        elif status == 'ok' and not received:
            status = 'empty'
        elif received and not validated:
            status = 'invalid'
    return dict(provider=provider, status=status, checkedAt=when.isoformat() if when else None,
                received=count(received), validated=count(validated),
                deduplicated=count(deduplicated), review=count(review), published=count(published))


def primary(day, reports, observed, clean, now):
    """Separate parser volume from cross-source aliases and retained publication."""
    submitted = Counter(r['provider'] for r in observed if r['date'] == day)
    published = Counter(r['provider'] for r in clean)
    submitted_ids = {r['id'] for r in observed if r['date'] == day}
    aliases = Counter(p['provider'] for r in clean for p in r.get('alsoReportedBy', [])
                      if not p.get('mappingConflict') and p.get('sourceMatchId') in submitted_ids)
    out = []
    for provider in PRIMARY:
        candidates = [r for r in reports if r.get('provider') == provider
                      and r.get('scope') in (None, 'board', 'utc_yesterday_results', 'yesterday UTC results only')
                      and r.get('date') in (None, day)]
        r = next((v for v in candidates if v.get('date') == day), candidates[0] if candidates else {})
        state = 'stale' if r.get('retainedObservation') else r.get('status', 'unknown')
        checked = r.get('checkedAt')
        if provider == 'BWF import':
            r = {**r, **r.get('parseByDate', {}).get(day, {})}
            checked = r.get('byDate', {}).get(day, {}).get('checkedAt')
            if day not in r.get('parseByDate', {}):
                r = dict(r, received=0, validated=0)
                if state in ('ok', 'partial'):
                    state = 'unknown'
            delivery = r.get('delivery', {})
            if delivery.get('status') in ('failed', 'invalid', 'empty', 'stale'):
                state, checked = delivery['status'], delivery.get('checkedAt')
                r = dict(received=0, validated=0)
        elif not r.get('date') and (provider == 'Badminton API' or
                                    provider == 'AiScore' and day != now.astimezone(TZ).date().isoformat()):
            # A result-only or today-only response cannot prove another dated board empty.
            if state in ('ok', 'partial') and not submitted[provider]:
                state = 'unknown'
            r = dict(r, received=submitted[provider])
        repeated = count(r.get('identicalDuplicates'))
        valid = count(r.get('validated', count(r.get('matches', submitted[provider])) + repeated))
        raw = count(r.get('received', r.get('listedMatches', valid)))
        if state == 'partial' and not raw and not valid and not checked:
            state = 'failed'
        out.append(entry(provider, state, checked, now, raw, valid, repeated + aliases[provider],
                         max(0, raw - valid) + count(r.get('conflictingIds')), published[provider]))
    return out


def read(path, fallback=None):
    if not path.exists():
        return fallback
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == '.gz' else data)


def visible_counts(day, board, overlay, backup, now):
    payload = dict(board=board, overlay=overlay, backup=backup, date=day, now=int(now.timestamp()*1000))
    result = subprocess.run(['node', 'scripts/badminton-visible-board.cjs', '--receipts'],
                            cwd=ROOT, input=json.dumps(payload), text=True, capture_output=True,
                            timeout=20, check=True)
    return json.loads(result.stdout)


def supplement(provider, doc, day, now):
    status = doc.get('status', 'unknown')
    if provider == 'OddsPapi':
        status = {'published': 'ok', 'empty_retained': 'empty',
                  'no_accepted_rows_retained': 'invalid', 'lifecycle_blocked': 'deferred',
                  'invalid_key_format': 'invalid', 'not_configured': 'not_configured'}.get(status, 'failed')
    c = doc.get('days', {}).get(day, {})
    if not c and status == 'ok':
        status = 'unknown'
    if doc.get('undatedRows') and status == 'ok':
        status = 'partial' if c.get('received') else 'invalid'
    return entry(provider, status, doc.get('checkedAt'), now, c.get('received'),
                 c.get('validated'), c.get('deduplicated'), c.get('review'))


def public_report(root, now, odds, movi):
    receipts = read(root / 'data/badminton-fixture-receipts.json', {})
    backup = read(root / 'dist/badminton-fixtures/oddspapi.json')
    output = dict(sport='badminton', checkedAt=now.isoformat(), days={})
    for delta in (0, 1):
        day = (now.astimezone(TZ).date()+dt.timedelta(days=delta)).isoformat()
        file = day + '.json.gz'
        board = read(root / 'dist/sports-daily/badminton' / file,
                     dict(sport='badminton', date=day, matches=[]))
        overlay = read(root / 'dist/moviodds-daily/badminton' / file)
        counts = visible_counts(day, board, overlay, backup, now)
        original = receipts.get('days', {}).get(day, board.get('sourcePipeline', []))
        if not original:
            reports = [*board.get('sourceHealth', []), *board.get('errors', [])]
            original = primary(day, reports, [], board['matches'], now)
        by_name = {r['provider']: r for r in original}
        rows = []
        for provider in PRIMARY:
            r = by_name.get(provider, {})
            rows.append(entry(provider, r.get('status'), r.get('checkedAt'), now,
                              r.get('received'), r.get('validated'), r.get('deduplicated'), r.get('review')))
        rows.extend([supplement('MoviOdds', movi, day, now), supplement('OddsPapi', odds, day, now)])
        for row in rows:
            actual = counts.get(row['provider'], {})
            row['published'] = count(actual.get('published'))
            for key in ('review', 'deduplicated'):
                row[key] += count(actual.get(key))
            if row['status'] in ('unknown', 'not_configured', 'deferred', 'failed') and not row['received']:
                row['received'] = row['validated'] = None
        output['days'][day] = rows
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--odds-receipt', type=Path, required=True)
    args = parser.parse_args()
    now = dt.datetime.now(TZ)
    odds = read(args.odds_receipt, {})
    if odds.get('status') == 'not_due':
        odds = read(ROOT / 'data/badminton-oddspapi-quota.json', {})
    if os.environ.get('MOVI_BADMINTON_CONFIGURED') == 'yes':
        attempt = read(ROOT / 'data/free-odds-last-attempt.json', {})
        movi = attempt.get('sports', {}).get('badminton', {'status': 'deferred'})
        movi.setdefault('checkedAt', attempt.get('attemptedAt'))
    else:
        movi = {'status': 'not_configured'}
    report = public_report(ROOT, now, odds, movi)
    target = ROOT / 'dist/badminton-fixtures/sources.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report, separators=(',', ':'))
    target.write_text(data, encoding='utf-8')
    print(data)


if __name__ == '__main__':
    main()
