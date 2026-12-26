"""Bangkok fixture receipts. Only bounded counters and original clocks go public."""
from collections import Counter, defaultdict
import argparse
import datetime as dt
import gzip
import hashlib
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


def crossing_proof(row):
    """Bind the original observation before other sources enrich the board."""
    fields = ('id', 'provider', 'source', 'checkedAt', 'sourceBoardDate', 'date', 'start',
              'time', 'competition', 'round', 'gender', 'discipline', 'aId', 'a', 'bId', 'b',
              'status', 'winner', 'score', 'periodScores')
    return hashlib.sha256(json.dumps([row.get(k) for k in fields], sort_keys=True).encode()).hexdigest()


AISCORE_BOARD = 'https://www.aiscore.com/en/today-matches/badminton'


def aiscore_fingerprint(row):
    # Bind ordered partners, competition, game format and result before merging.
    fields = ('sourceLeagueId', 'aMemberIds', 'bMemberIds', 'gamePointTarget',
              'bestOf', 'statusDetail', 'categoryBasis')
    if row.get('categoryBasis') == 'native_league_stage':
        fields += ('sourceStage', 'stageEvidence', 'clubEvidence')
    return hashlib.sha256(json.dumps([crossing_proof(row)] + [row.get(k) for k in fields],
                                     sort_keys=True).encode()).hexdigest()


def aiscore_identity(row, checked):
    start = instant(row.get('start'))
    if (not start or row.get('provider') != 'AiScore' or row.get('checkedAt') != checked
            or row.get('date') != start.astimezone(TZ).date().isoformat()
            or row.get('time') != start.astimezone(TZ).strftime('%H:%M')
            or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False
            or not row.get('competition') or row.get('discipline') not in ('singles', 'doubles')):
        return False
    link = re.fullmatch(r'https://www\.aiscore\.com/badminton/match-[^/?#\s]+/([a-z0-9]+)',
                        str(row.get('source')))
    if not link or row.get('id') != 'aiscore-badminton-' + link[1]:
        return False
    ids = [row.get(k) for k in ('aId', 'bId', 'sourceLeagueId')]
    if not all(isinstance(s, str) and re.fullmatch('[a-z0-9]+', s) for s in ids) or ids[0] == ids[1]:
        return False
    if not all(isinstance(row.get(k), str) and normalized(row[k]) for k in ('a','b')):
        return False
    sides = participants(row)
    n = 2 if row['discipline'] == 'doubles' else 1
    if (any(len(side) != n or not all(side) for side in sides)
            or len({p for side in sides for p in side}) != 2*n):
        return False
    if n == 2:
        members = [row.get(k) for k in ('aMemberIds', 'bMemberIds')]
        if not all(isinstance(team, list) and len(team) == 2 and
                   all(isinstance(s, str) and re.fullmatch('[a-z0-9]+', s) for s in team)
                   for team in members) or len(set(members[0]+members[1])) != 4:
            return False
    return True


def aiscore_receipts(rows, report):
    """The rolling feed proves individual rows, never an empty Bangkok date."""
    listed = report.get('receivedByDay')
    if (report.get('provider') != 'AiScore' or report.get('source') != AISCORE_BOARD
            or report.get('sourceSportId') != 24 or not instant(report.get('checkedAt'))
            or report.get('retainedObservation') or report.get('status') not in ('ok','partial')
            or not isinstance(listed, dict)
            or not re.fullmatch('[0-9a-f]{64}', str(report.get('sourceHash')))):
        return []
    groups = defaultdict(dict)
    identities = Counter(r.get('id') for r in rows)
    for row in rows:
        if identities[row.get('id')] != 1 or not aiscore_identity(row, report['checkedAt']):
            continue
        groups[row['date']][row['id']] = aiscore_fingerprint(row)
    result = []
    for day, proofs in groups.items():
        raw = count(listed.get(day))
        if not len(proofs) <= raw <= count(report.get('listedMatches')):
            continue
        result.append(dict(provider='AiScore', source=AISCORE_BOARD, scope='board',
                           basis='rolling_bangkok_fixtures', date=day, sourceSportId=24,
                           sourceHash=report['sourceHash'], checkedAt=report['checkedAt'],
                           received=raw, validated=len(proofs), matches=len(proofs),
                           eventProofs=proofs, status='partial'))
        if report.get('leaguePages'):
            result[-1]['leaguePages'] = [url for url in report['leaguePages'] if isinstance(url, str)
                                           and re.fullmatch(r'https://www[.]aiscore[.]com/badminton/tournament-/[a-z0-9]{15}', url)][:5]
    return result


def aiscore_receipt(report, day, now):
    stamp = instant(report.get('checkedAt'))
    proofs = report.get('eventProofs')
    return (report.get('provider') == 'AiScore' and report.get('source') == AISCORE_BOARD
            and report.get('basis') == 'rolling_bangkok_fixtures' and report.get('scope') == 'board'
            and report.get('date') == day and report.get('status') == 'partial'
            and report.get('sourceSportId') == 24 and not report.get('retainedObservation')
            and re.fullmatch('[0-9a-f]{64}', str(report.get('sourceHash')))
            and stamp and dt.timedelta(0) <= now-stamp <= dt.timedelta(hours=1)
            and isinstance(proofs, dict) and 0 < len(proofs) == count(report.get('matches'))
            == count(report.get('validated')) <= count(report.get('received'))
            and all(re.fullmatch(r'aiscore-badminton-[a-z0-9]+', str(mid)) and
                    re.fullmatch('[0-9a-f]{64}', str(v)) for mid,v in proofs.items()))


def aiscore_bound(row, reports):
    return any(r.get('provider') == 'AiScore' and r.get('date') == row.get('date')
               and aiscore_identity(row, r.get('checkedAt'))
               and r.get('eventProofs', {}).get(row['id']) == aiscore_fingerprint(row)
               for r in reports)



def separate_aiscore_rubbers(row, prior, reports):
    """One athlete can play singles, doubles and mixed for the same club."""
    if (row.get('provider') != 'AiScore' or prior.get('provider') != 'AiScore'
            or row.get('id') == prior.get('id') or row.get('start') == prior.get('start')
            or row.get('sourceLeagueId') == prior.get('sourceLeagueId')
            or participants(row) == participants(prior)):
        return False
    if not any(aiscore_bound(row, [r]) and aiscore_bound(prior, [r]) for r in reports):
        return False

    return distinct_club_members(row, prior)


def distinct_club_members(row, prior):
    """Compare both partnerships only after validating each native record."""
    def players(m):
        return {pid: normalized(name)
                for side in ('a','b')
                for pid, name in zip(m.get(side+'MemberIds') or [m[side+'Id']], m[side].split('/'), strict=True)}

    a, b = players(row), players(prior)
    common = a.keys() & b.keys()
    return (bool(common) and a.keys() != b.keys()
            and all(a[pid] == b[pid] for pid in common)
            and {a[pid] for pid in common} == set(a.values()) & set(b.values()))


def record_crossings(rows, report):
    """A UTC evening match can be on the next Bangkok day's schedule."""
    if report.get('provider') not in ('Scores24', 'Betapilive'):
        return
    source_day = report['date']
    for row in rows:
        if row['date'] != source_day:
            row['sourceBoardDate'] = source_day
            report.setdefault('bangkokCrossings', {}).setdefault(row['date'], {})[row['id']] = crossing_proof(row)


def reconcile_crossings(rows, reports):
    # A changing kickoff or identity across independently fetched boards
    # cannot publish the same source ID on two days. Keep the prior archive.
    moved = {r['id'] for r in rows if r.get('sourceBoardDate')}
    if not moved:
        return rows
    by_id = defaultdict(list)
    for row in rows:
        if row['id'] in moved:
            by_id[row['id']].append(row)
    kept = [r for r in rows if r['id'] not in moved]
    for mid, group in by_id.items():
        # Identical observations on two boards prefer the exact dated report.
        conflict = len({crossing_proof(dict(r, sourceBoardDate=None, checkedAt=None)) for r in group}) != 1
        selected = None if conflict else min(group, key=lambda r: bool(r.get('sourceBoardDate')))
        if selected:
            kept.append(selected)
        for row in group:
            if row is selected:
                continue
            for report in reports:
                if (report.get('provider') == row['provider']
                        and report.get('date') == row.get('sourceBoardDate', row['date'])):
                    report.get('bangkokCrossings', {}).get(row['date'], {}).pop(mid, None)
                    if conflict:
                        if mid not in report.setdefault('crossingReview', []):
                            report['crossingReview'].append(mid)
                        report['status'] = 'partial'
                    else:
                        report['identicalDuplicates'] = count(report.get('identicalDuplicates')) + 1
    return kept


def verified_crossings(day, rows, reports, verify, now):
    """Return exact fixture grants, never coverage for an adjacent whole board."""
    allowed, proofs = set(), []
    source_day = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    for report in reports:
        if not isinstance(report, dict) or report.get('date') != source_day:
            continue
        claims = report.get('bangkokCrossings', {}).get(day, {})
        if not claims or report.get('provider') not in ('Scores24', 'Betapilive'):
            continue
        receipt = verify(report, source_day, now)
        if not receipt or len(claims) > receipt[1]:
            continue
        clocks = {report['checkedAt']} if receipt[0] == 'Scores24' else {
            p.get('checkedAt') for p in report.get('pageProofs', []) if not p.get('retainedObservation')}
        accepted = {}
        for mid, proof in claims.items():
            row = rows.get(mid, {})
            start = instant(row.get('start'))
            if (row.get('provider') == receipt[0] and row.get('checkedAt') in clocks
                    and row.get('sourceBoardDate') == source_day
                    and row.get('date') == day and start and start.astimezone(TZ).date().isoformat() == day
                    and start.astimezone(dt.timezone.utc).date().isoformat() == source_day
                    and crossing_proof(row) == proof and not row.get('sourceConflicts')):
                allowed.add(mid)
                accepted[mid] = proof
        if accepted:
            proofs.append(dict(provider=receipt[0], date=day, sourceDate=source_day, scope='adjacent_fixture',
                               source=report['source'], checkedAt=report['checkedAt'], status='partial',
                               matches=len(accepted), eventProofs=accepted))
    return allowed, proofs


def entry(provider, status, checked, now, received=0, validated=0, deduplicated=0,
          review=0, published=0):
    when = instant(checked)
    if status not in STATES:
        status = 'unknown'
    if status in ('ok', 'partial', 'empty'):
        if not when or when > now:
            status = 'invalid'
        elif now - when > dt.timedelta(minutes=420 if provider == 'OddsPapi' else 60):
            status = 'stale'
        elif type(received) is not int or received < 0 or type(validated) is not int or not 0 <= validated <= received:
            status = 'invalid'
        elif status == 'ok' and not received:
            status = 'empty'
        elif status == 'empty' and received:
            status = 'invalid'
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
        elif not r.get('date') and provider in ('Badminton API', 'AiScore'):
            # A today-only transport failure or a global result count cannot
            # establish either failure or success for a different Bangkok day.
            if (provider == 'Badminton API' or day != now.astimezone(TZ).date().isoformat()
                    or state in ('ok','partial') and not submitted[provider]):
                if not submitted[provider] and state != 'not_configured':
                    state, checked = 'unknown', None
                r = dict(r, received=submitted[provider], validated=submitted[provider])
        if state == 'ok' and not any(type(r.get(k)) is int for k in ('received', 'listedMatches', 'matches')):
            state = 'unknown'
        repeated = count(r.get('identicalDuplicates'))
        moved = [x for x in observed if x['provider'] == provider and x['date'] == day and x.get('sourceBoardDate')]
        valid = count(r.get('validated', count(r.get('matches', submitted[provider] - len(moved))) + repeated))
        raw = count(r.get('received', r.get('listedMatches', valid)))
        if state == 'partial' and not raw and not valid and not checked:
            state = 'failed'
        review = max(0, raw - valid) + count(r.get('conflictingIds')) + len(r.get('crossingReview', []))
        sent = sum(len(ids) for ids in r.get('bangkokCrossings', {}).values())
        actual = entry(provider, state, checked, now, raw, valid, repeated + aliases[provider],
                       review, published[provider])
        if moved or sent:
            # Retain the dated board counters separately. Local day counters
            # apply the measured timezone moves, never a tournament date range.
            actual.update(boardReceived=raw, boardStatus=actual['status'], movedIn=len(moved), movedOut=sent,
                          received=max(0, raw-sent)+len(moved), validated=max(0, valid-sent)+len(moved))
            if moved and actual['status'] in ('empty', 'unknown'):
                checked = min((x['checkedAt'] for x in moved), key=instant)
                actual.update(status=entry(provider, 'partial', checked, now, len(moved), len(moved))['status'],
                              checkedAt=checked)
            elif sent and not actual['received'] and actual['status'] == 'ok':
                actual['status'] = 'partial'
        out.append(actual)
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
    if not c and status in ('ok', 'empty'):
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
            if r.get('boardStatus') in STATES:
                rows[-1].update(boardStatus=r['boardStatus'], boardReceived=count(r.get('boardReceived')),
                                movedIn=count(r.get('movedIn')), movedOut=count(r.get('movedOut')))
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
