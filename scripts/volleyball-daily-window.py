"""Project native volleyball fixture receipts onto Bangkok dates before archive merging."""
import datetime as dt
import re
from collections import defaultdict
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
HORIZON = 7
FEEDS = {'volleyball/mens-college-volleyball': 'men',
         'volleyball/womens-college-volleyball': 'women'}
PROVIDERS = ('ESPN', 'Scores24', 'Betapilive')


def extend_jobs(jobs, feeds, days, today, ahead):
    """Append weekly public boards only after the existing D0/D1 and paginated jobs."""
    extra = sorted({today + dt.timedelta(days=i) for i in range(min(ahead, HORIZON) + 1)} - set(days))
    for day in extra:
        jobs.append(('scores24', 'volleyball', None, None, day))
        jobs.extend(('espn', 'volleyball', feed, label, day) for feed, label in feeds)
    return sorted(set(days).union(extra))


def _instant(value):
    try:
        t = dt.datetime.fromisoformat(value)
        return t if t.tzinfo else None
    except (TypeError, ValueError):
        return None


def _url(provider, feed, day):
    if provider == 'ESPN' and feed in FEEDS:
        return f'https://site.api.espn.com/apis/site/v2/sports/{feed}/scoreboard?dates={day.replace("-", "")}&limit=1000'
    if provider == 'Scores24':
        return 'https://scores24.live/en/volleyball/' + day
    if provider == 'Betapilive':
        return 'https://stats.betapilive.com/volleyball/' + day


def _binding(row):
    score = row.get('score')
    terms = [row.get(k) for k in ('start', 'aId', 'bId', 'checkedAt', 'status', 'winner', 'source')]
    return [*terms, list(score) if isinstance(score, list) else score]


def _native(row, provider, feed):
    mid, url = row.get('id'), row.get('source')
    start, seen = _instant(row.get('start')), _instant(row.get('checkedAt'))
    if (not start or not seen or row.get('provider') != provider or row.get('sourceConflicts')
            or not isinstance(mid, str) or not isinstance(url, str) or row.get('kickoffConfirmed') is False
            or row.get('date') != str(start.astimezone(TZ).date())
            or row.get('time') != start.astimezone(TZ).strftime('%H:%M')
            or row.get('aId') == row.get('bId') or not row.get('aId') or not row.get('bId')
            or row.get('status') in ('completed', 'live') and start > seen):
        return False
    if provider == 'Betapilive':
        match = re.fullmatch(r'betapilive-volleyball-([0-9a-f]{24})', mid)
        return bool(match and url.startswith('https://stats.betapilive.com/volleyball/match/')
                    and url.endswith('-' + match[1]))
    if provider == 'Scores24':
        return bool(re.fullmatch(r'scores24-volleyball-[1-9]\d*', mid)
                    and url.startswith('https://scores24.live/en/volleyball/m-'))
    return (provider == 'ESPN' and feed in FEEDS and row.get('gender') == FEEDS[feed]
            and bool(re.fullmatch(r'espn-volleyball-[1-9]\d*', mid))
            and url.startswith('https://www.espn.com/'))


def _fresh_page(board, checked):
    return any(isinstance(p, dict) and p.get('retainedObservation') is False and p.get('checkedAt') == checked
               for p in board.get('pageProofs') or [])


def observations(rows, report, checked=None):
    """Record accepted native observations before a prior board can supply any rows."""
    provider, feed = report.get('provider'), report.get('feed')
    if provider not in PROVIDERS or report.get('status') not in ('ok', 'partial'):
        return
    stamp = checked or report.get('checkedAt') or (rows[0].get('checkedAt') if rows else None)
    evidence = {}
    report.update(attemptedAt=stamp, observations=evidence)
    count = report.get('accepted', report.get('matches'))
    if type(count) is not int or count != len(rows):
        report['status'] = 'invalid_count'
        return
    for row in rows:
        bound = (_fresh_page(report, row.get('checkedAt')) if provider == 'Betapilive'
                 else row.get('checkedAt') == stamp)
        if not bound or not _native(row, provider, feed):
            report['status'] = 'partial'
            continue
        mid = row['id']
        if mid in evidence:
            report['status'] = 'partial'
            evidence[mid] = None
        else:
            evidence[mid] = [row['date'], *_binding(row)]


def _valid(board, provider, feed, stamp):
    day = board.get('date')
    return (isinstance(day, str) and board.get('status') in ('ok', 'partial')
            and board.get('source') == _url(provider, feed, day) and bool(board.get('source'))
            and (stamp is None or board.get('attemptedAt') == stamp)
            and (provider == 'Betapilive' or not board.get('retainedObservation')))


def local_reports(reports, days):
    """Merge two native calendar dates without copying a positive count across midnight."""
    result = []
    groups = defaultdict(lambda: defaultdict(list))
    for report in reports:
        provider = report.get('provider')
        if provider not in PROVIDERS:
            result.append(report)
            continue
        groups[provider, report.get('feed')][report.get('date')].append(report)
    for (provider, feed), by_date in groups.items():
        identities, snapshots, clashes = {}, {}, set()
        for queries in by_date.values():
            if len(queries) != 1 or not _valid(queries[0], provider, feed, None):
                continue
            evidence = queries[0].get('observations')
            if not isinstance(evidence, dict):
                continue
            for mid, proof in evidence.items():
                if (not isinstance(proof, list) or len(proof) != 9 or not _instant(proof[4])
                        or identities.setdefault(mid, proof[:4]) != proof[:4]
                        or snapshots.setdefault((mid, proof[4]), proof[5:]) != proof[5:]):
                    clashes.add(mid)
        for day in days:
            local, previous = str(day), str(day - dt.timedelta(days=1))
            fixtures, conflicts, parts, valid = {}, set(), [], []
            current = {}
            for native in (previous, local):
                queries = by_date.get(native, [])
                if len(queries) != 1:
                    parts.append(dict(date=native, status='ambiguous_attempt' if queries else 'not_checked'))
                    continue
                board = queries[0]
                if native == local:
                    current = {k:v for k,v in board.items() if k != 'observations'}
                part = {k:board[k] for k in ('date','source','status','attemptedAt','pageProofs',
                                             'retainedObservation','accepted','matches') if k in board}
                parts.append(part)
                if not _valid(board, provider, feed, None) or not isinstance(board.get('observations'), dict):
                    if part['status'] in ('ok','partial'):
                        part['status'] = 'invalid_receipt'
                    continue
                valid.append(board)
                for mid, proof in board['observations'].items():
                    if mid in clashes:
                        conflicts.add(mid)
                    elif proof[0] == local:
                        if mid not in fixtures or _instant(proof[4]) >= _instant(fixtures[mid][4]):
                            fixtures[mid] = [native, *proof[1:]]
            if not fixtures and not any(v.get('date') == local for v in valid):
                if current:
                    if current['status'] in ('ok', 'partial'):
                        current['status'] = 'failed'
                    result.append(current)
                continue
            complete = (not conflicts and len(valid) == 2 and all(b['status'] == 'ok' and
                        not b.get('retainedObservation') for b in valid))
            # Preserve exact-date pagination metadata for the next bounded source pass.
            current.update(provider=provider, date=local, scope='bangkok_day', boards=parts,
                           observations=fixtures, conflicts=sorted(conflicts),
                           source=valid[-1]['source'], attemptedAt=valid[-1].get('attemptedAt'),
                           status='ok' if complete else 'partial')
            if provider == 'ESPN':
                current['feed'] = feed
            current['accepted' if provider == 'ESPN' else 'matches'] = len(fixtures)
            result.append(current)
    return result


def proven(row, reports, stamp=None):
    """Require the current provider board, source day, both team IDs and exact observation."""
    provider, mid, local = row.get('provider'), row.get('id'), row.get('date')
    matches = [r for r in reports if r.get('provider') == provider and r.get('date') == local
               and r.get('scope') == 'bangkok_day' and mid in (r.get('observations') or {})]
    if len(matches) != 1:
        return False
    report = matches[0]
    feed = report.get('feed')
    proof = report['observations'][mid]
    if (not _native(row, provider, feed) or report.get('status') not in ('ok','partial')
            or report.get('accepted', report.get('matches')) != len(report['observations'])
            or stamp is not None and report.get('attemptedAt') != stamp
            or not isinstance(proof, list) or proof[1:] != _binding(row) or mid in report.get('conflicts', [])):
        return False
    if (proof[0] not in (local, str(dt.date.fromisoformat(local) - dt.timedelta(days=1)))
            or report.get('source') not in {_url(provider, feed, d) for d in (local, proof[0])}):
        return False
    boards = [p for p in report.get('boards', []) if p.get('date') == proof[0]]
    return (len(boards) == 1 and _valid(boards[0], provider, feed, stamp)
            and boards[0].get('accepted', boards[0].get('matches', 0)) > 0
            and (_fresh_page(boards[0], row['checkedAt']) if provider == 'Betapilive'
                 else boards[0].get('attemptedAt') == row['checkedAt']))


def source_zero(reports, stamp=None):
    """An empty NCAA board alone gives no evidence for a wider volleyball schedule."""
    for report in reports:
        provider = report.get('provider')
        if (provider not in ('Scores24','Betapilive') or report.get('scope') != 'bangkok_day'
                or report.get('matches') != 0 or report.get('observations') != {}
                or report.get('status') != 'ok' or report.get('conflicts')):
            continue
        boards = report.get('boards') or []
        try:
            local = dt.date.fromisoformat(report['date'])
        except (KeyError, TypeError, ValueError):
            continue
        if (_valid(report, provider, None, stamp) and len(boards) == 2
                and [b.get('date') for b in boards] == [str(local - dt.timedelta(days=1)), str(local)]
                and all(p.get('status') == 'ok' and not p.get('retainedObservation')
                        and _valid(p, provider, None, stamp) for p in boards)):
            return True
    return False
