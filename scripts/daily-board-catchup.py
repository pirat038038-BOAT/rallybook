"""Choose an existing Betapilive board to revisit for unfinished results."""
from collections import Counter
import datetime as dt
import re
from zoneinfo import ZoneInfo
from zlib import error as ZlibError


TZ = ZoneInfo('Asia/Bangkok')
SPORTS = ('basketball', 'volleyball')


def _board_day(row, sport, day, now):
    """A retained fixture is only a scheduling hint, never a new observation."""
    if (row.get('provider') != 'Betapilive' or row.get('sport', sport) != sport or row.get('date') != str(day)
            or row.get('status') not in ('scheduled', 'live') or row.get('winner') is not None
            or row.get('kickoffConfirmed') is False or row.get('sourceConflicts')
            or row.get('periodScoreConflict') or row.get('halfScoreConflict') or row.get('supplemental')):
        return None
    mid = re.fullmatch(f'betapilive-{sport}-([a-f0-9]{{24}})', row['id'])
    source = row.get('source')
    if (not mid or not isinstance(source, str) or not re.fullmatch(
            rf'https://stats\.betapilive\.com/{sport}/match/[a-z0-9-]+-{mid[1]}', source)):
        return None
    a, b = row.get('aId'), row.get('bId')
    if (any(type(side) not in (str, int) or not side or not str(side).strip() for side in (a, b))
            or str(a).strip() == str(b).strip()):
        return None
    try:
        start = dt.datetime.fromisoformat(row.get('start'))
        seen = dt.datetime.fromisoformat(row.get('checkedAt'))
        if (not start.tzinfo or not seen.tzinfo or start >= now or seen > now
                or row['status'] == 'live' and start > seen):
            return None
        local = start.astimezone(TZ)
        if local.date() != day or row.get('time') != local.strftime('%H:%M'):
            return None
        return start.astimezone(dt.timezone.utc).date()
    except (ValueError, TypeError, OverflowError):
        return None


def select(jobs, today, now, folder, read):
    """Return one original job or None, without modifying jobs or snapshots."""
    if not now.tzinfo or now.astimezone(TZ).date() != today:
        return None
    # Thai D-2 before 07:00 belongs to UTC D-3.
    candidates = [j for j in jobs if isinstance(j, tuple) and len(j) == 5
                  and j[0] == 'beta' and j[1] in SPORTS and j[2:4] == (None, None)
                  and type(j[4]) is dt.date and 1 <= (today - j[4]).days <= 3]
    occurrences = Counter(candidates)
    gaps = Counter()
    current = Counter()
    for sport in SPORTS:
        if not any(j[1] == sport and occurrences[j] == 1 for j in candidates):
            continue
        rows = []
        for offset in range(3):
            day = today - dt.timedelta(days=offset)
            try:
                doc = read(folder / sport / f'{day}.json.gz')
            except (OSError, ValueError, EOFError, ZlibError):
                continue
            if (isinstance(doc, dict) and doc.get('sport') == sport and doc.get('date') == str(day)
                    and isinstance(doc.get('matches'), list)):
                rows.extend((day, row) for row in doc['matches']
                            if isinstance(row, dict) and isinstance(row.get('id'), str))
        # Exclude reused IDs even if one occurrence is completed or on another day.
        ids = Counter(row['id'] for _, row in rows)
        for day, row in rows:
            if ids[row['id']] == 1:
                board = _board_day(row, sport, day, now)
                if board is not None:
                    gaps[sport, board] += 1
                    if day == today:
                        current[sport, board] += 1
    eligible = [j for j in candidates if occurrences[j] == 1 and gaps[j[1], j[4]]]
    # A Bangkok kickoff before 07:00 is on yesterday's UTC board. Give
    # current-day results precedence over a larger, purely historical queue.
    # Two slots per sport and one for the largest backlog. A five-hour cycle
    # also serves both sports on two-, three-, six- or twelve-hour schedules.
    turn = (None, 'basketball', 'volleyball', 'basketball', 'volleyball')[int(now.timestamp()) // 3600 % 5]
    def priority(job):
        sport, date = job[1], job[4]
        count = current[sport, date]
        return count > 0, sport == turn, count, gaps[sport, date], date
    return max(eligible, default=None, key=priority)
