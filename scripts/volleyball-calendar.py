"""Daily public volleyball fixtures. Source dates can differ from Thai dates."""
import datetime as dt
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
HORIZON = 7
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


def identity(row):
    return [row.get(k) for k in ('date', 'start', 'aId', 'bId', 'source', 'checkedAt')]


def capture(rows, report, checked):
    """Take evidence before merging any retained records."""
    provider = report.get('provider')
    if provider not in PROVIDERS or report.get('status') not in ('ok', 'partial'):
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
        if mid and row.get('provider') == provider and row.get('checkedAt') in stamps:
            entry = identity(row)
            proof[mid] = entry if mid not in proof or proof[mid] == entry else None
    report['vbEvents'] = proof


def local_reports(reports, days, checked):
    """Bind each kickoff to its original board, including UTC evening games."""
    result = [r for r in reports if r.get('provider') not in PROVIDERS]
    grouped = {}
    for r in reports:
        if r.get('provider') in PROVIDERS:
            grouped.setdefault((r['provider'], r.get('feed')), {}).setdefault(r['date'], []).append(r)
    for group in grouped.values():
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
                if board.get('status') not in ('ok', 'partial') or not board.get('source'):
                    continue
                for mid, entry in board.get('vbEvents', {}).items():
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
        if row['provider'] == 'Scores24':
            expected = 'https://scores24.live/en/volleyball/' + original
        elif row['provider'] == 'Betapilive':
            expected = 'https://stats.betapilive.com/volleyball/' + original
        elif row['provider'] == 'ESPN' and report.get('feed') in (
                'volleyball/mens-college-volleyball', 'volleyball/womens-college-volleyball'):
            expected = ('https://site.api.espn.com/apis/site/v2/sports/' + report['feed']
                        + '/scoreboard?dates=' + original.replace('-', '') + '&limit=1000')
        else:
            continue
        if source == expected:
            return True
    return False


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
