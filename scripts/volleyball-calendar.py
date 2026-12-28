"""Daily public volleyball fixtures. Source dates can differ from Thai dates."""
import datetime as dt
import re
from zlib import error as ZlibError
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
HORIZON = 7
FEEDS = {'volleyball/mens-college-volleyball': 'men',
         'volleyball/womens-college-volleyball': 'women'}
PROVIDERS = ('Scores24', 'Betapilive', 'ESPN')


def window(jobs, feeds, days, today, previous, now):
    """Append missing dates after primary jobs without spending extra Betapilive quota."""
    selected = set(days)
    for offset in range(3, HORIZON + 1):
        day = today + dt.timedelta(days=offset)
        if day in selected:
            continue
        last = previous.get('dates', {}).get(str(day), {})
        try:
            stamp = dt.datetime.fromisoformat(last.get('checkedAt'))
            if (stamp.tzinfo and stamp <= now and stamp.astimezone(TZ).date() == today
                    and last.get('calendarComplete') is True):
                continue
        except (TypeError, ValueError):
            pass
        selected.add(day)
        jobs.append(('scores24', 'volleyball', None, None, day))
        jobs.extend(('espn', 'volleyball', feed, label, day) for feed, label in feeds)
    return sorted(selected)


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


def _native(row, provider, feed):
    mid, url = row.get('id'), row.get('source')
    start, seen = _instant(row.get('start')), _instant(row.get('checkedAt'))
    if (not start or not seen or row.get('provider') != provider or row.get('sourceConflicts')
            or not isinstance(mid, str) or not isinstance(url, str) or row.get('kickoffConfirmed') is False
            or row.get('date') != str(start.astimezone(TZ).date())
            or row.get('time') and row.get('time') != start.astimezone(TZ).strftime('%H:%M')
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


def prioritize_beta(jobs, today, now, read_day):
    """Reorder only existing non-current volleyball Betapilive slots.

    The Thai board for a given date can include games from the prior UTC
    board. A retained fixture is a hint for scheduling, never a result.
    """
    slots = [i for i, job in enumerate(jobs)
             if job[:2] == ('beta', 'volleyball') and job[4] != today]
    if len(slots) < 2 or not now.tzinfo or now.astimezone(TZ).date() != today:
        return jobs
    available = {jobs[i][4] for i in slots}
    pending = set()
    for n in (0, 1, 2):
        local_day = today - dt.timedelta(days=n)
        try:
            doc = read_day(local_day)
        except (OSError, EOFError, ValueError, ZlibError):
            continue
        if (not isinstance(doc, dict) or doc.get('sport') != 'volleyball'
                or doc.get('date') != str(local_day) or not isinstance(doc.get('matches'), list)):
            continue
        for row in doc['matches']:
            if (not isinstance(row, dict) or row.get('date') != str(local_day)
                    or row.get('status') not in ('scheduled', 'live', 'unconfirmed')
                    or row.get('supplemental') or row.get('periodScoreConflict')):
                continue
            try:
                if not _native(row, 'Betapilive', None) or _instant(row['checkedAt']) > now:
                    continue
                start = _instant(row['start'])
                board = start.astimezone(dt.timezone.utc).date()
            except (ValueError, OverflowError):
                continue
            if start <= now and board < today and board in available:
                pending.add(board)
    if not pending:
        return jobs
    # Cycle through overdue, +1, overdue, +2, overdue. Five hours avoids
    # locking a date to either side of the shared four-sport rotation.
    # The -3 board is eligible only for early Thai kickoffs on day -2.
    phase = int(now.timestamp() // 3600) % 5
    overdue = sorted(pending, reverse=True)
    first = (overdue[(phase // 2) % len(overdue)] if phase % 2 == 0
             else today + dt.timedelta(days=(phase + 1) // 2))
    # Tomorrow stays in the first two non-current slots even on a backlog.
    preference = [first, today + dt.timedelta(days=1), *overdue]
    ordered = list(jobs)
    def priority(job):
        return preference.index(job[4]) if job[4] in preference else len(preference)
    for index, job in zip(slots, sorted((jobs[i] for i in slots), key=priority)):
        ordered[index] = job
    return ordered


def identity(row):
    return [row.get(k) for k in ('date', 'start', 'aId', 'bId', 'source', 'checkedAt',
                                  'status', 'winner')] + [list(row.get('score') or [])]


def capture(rows, report, checked):
    """Take evidence before merging any retained records."""
    provider = report.get('provider')
    if provider not in PROVIDERS or report.get('status') not in ('ok', 'partial'):
        return
    count = report.get('accepted', report.get('matches'))
    if type(count) is not int or count != len(rows):
        report.update(status='invalid_count', vbEvents={})
        return
    if provider == 'Betapilive':
        stamps = {p.get('checkedAt') for p in report.get('pageProofs', [])
                  if p.get('retainedObservation') is False}
    else:
        report['checkedAt'] = checked
        stamps = {checked}
    proof = {}
    for row in rows:
        mid = row.get('id')
        if (not mid or row.get('checkedAt') not in stamps or mid in proof
                or not _native(row, provider, report.get('feed'))):
            report['status'] = 'partial'
            if mid:
                proof[mid] = None
            continue
        proof[mid] = identity(row)
    report['vbEvents'] = proof


def local_reports(reports, days, checked):
    """Bind each kickoff to its original board, including UTC evening games."""
    result = [r for r in reports if r.get('provider') not in PROVIDERS]
    grouped = {}
    for r in reports:
        if r.get('provider') in PROVIDERS:
            grouped.setdefault((r['provider'], r.get('feed')), {}).setdefault(r['date'], []).append(r)
    for group in grouped.values():
        # Keep a reused source ID with different teams, date or start out of both days.
        seen, conflicts = {}, set()
        for listings in group.values():
            for board in listings:
                for mid, entry in board.get('vbEvents',{}).items():
                    if not entry or seen.setdefault(mid,entry[:4]) != entry[:4]:
                        conflicts.add(mid)
        for day in days:
            key = str(day)
            direct = group.get(key, [])
            if len(direct) != 1:
                continue
            base = direct[0]
            events, proofs = {}, {}
            for requested in (str(day - dt.timedelta(days=1)), key):
                boards = group.get(requested, [])
                if len(boards) != 1:
                    continue
                board = boards[0]
                if (board.get('status') not in ('ok', 'partial') or not board.get('source')
                        or board['source'] != _url(board['provider'], board.get('feed'), requested)
                        or board.get('retainedObservation') and board['provider'] != 'Betapilive'):
                    continue
                for mid, entry in board.get('vbEvents', {}).items():
                    if mid in conflicts:
                        events[mid] = []
                        continue
                    if not entry or entry[0] != key:
                        continue
                    if mid in events and events[mid][1:] != entry:
                        events[mid] = []
                        continue
                    events[mid] = [requested, *entry]
                    proofs[requested] = board['source']
            valid = {mid: value for mid, value in events.items() if value}
            record = dict(base, vbEvents=valid, boardSources=proofs, calendarAt=checked,
                          boardStatus=base.get('status'), scope='bangkok_day', accepted=len(valid))
            if valid and base['status'] not in ('ok', 'partial'):
                record.update(status='partial', source=next(iter(proofs.values())))
            if any(not v for v in events.values()) and record['status'] == 'ok':
                record['status'] = 'partial'
            result.append(record)
    return result


def proven(row, reports, stamp):
    for report in reports:
        if (row.get('provider') != report.get('provider') or report.get('calendarAt') != stamp
                or report.get('date') != row.get('date')):
            continue
        evidence = report.get('vbEvents', {}).get(row['id'])
        if not evidence or evidence[1:] != identity(row):
            continue
        original = evidence[0]
        day = dt.date.fromisoformat(row['date'])
        if original not in (row['date'], str(day - dt.timedelta(days=1))):
            continue
        source = report.get('boardSources', {}).get(original)
        expected = _url(row['provider'], report.get('feed'), original)
        if (source and source == expected and _native(row, row['provider'], report.get('feed'))
                and (row['provider'] == 'Betapilive' or row['checkedAt'] == stamp)):
            return True
    return False


def source_zero(report, stamp):
    # A zero means only that this dated provider reported no matches.
    provider = report.get('provider')
    return (provider in ('Scores24','Betapilive') and report.get('calendarAt') == stamp
            and report.get('scope') == 'bangkok_day' and report.get('status') == 'ok'
            and report.get('boardStatus') == 'ok' and not report.get('retainedObservation')
            and report.get('source') == _url(provider,None,report.get('date'))
            and report.get('accepted') == 0 and report.get('vbEvents') == {})


def prior_final(row, prev, target, history):
    """For prior Thai dates only advance known, exactly bound results."""
    if not prev or not target or row.get('status') != 'completed':
        return False
    if history.get('lookup', {}).get(row['id']) != row['id'] or row['id'] in history.get('reversedAliases', []):
        return False
    if any(r.get('periodScoreConflict') or r.get('supplemental') or r.get('sourceConflicts')
           or any(r.get(k) != row.get(k) for k in
                  ('id','date','start','provider','source','aId','bId','a','b','competition','gender','discipline'))
           for r in (row, prev, target)):
        return False
    try:
        a, b = map(int, row['score'])
    except (TypeError, ValueError, KeyError):
        return False
    expected = {'indoor': 3, 'teams': 3, 'beach': 2}.get(row.get('discipline'))
    return max(a, b) == expected and 0 <= min(a, b) < max(a, b)


def public_reports(reports):
    return [{k:v for k,v in r.items() if k != 'vbEvents'} for r in reports]
