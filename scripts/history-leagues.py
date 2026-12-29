"""Dated regular-season league standings. Use only the preceding US day."""
import argparse
from datetime import date, datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
import re
import runpy
import subprocess
import time
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = 'data/history-leagues/'
world = runpy.run_path(str(ROOT / 'scripts/world-rank.py'))
KEYS = {'BS': 'BS-MLB', 'IH': 'IH-NHL'}
PACIFIC = ZoneInfo('America/Los_Angeles')
DAY = timedelta(days=1)


def source(code, day):
    if code == 'IH':
        return f'https://api-web.nhle.com/v1/standings/{day}'
    if code == 'BS':
        return ('https://statsapi.mlb.com/api/v1/standings?leagueId=103,104'
                f'&season={day.year}&standingsTypes=regularSeason&date={day}&hydrate=team'
                '&fields=records,standingsType,league,sport,id,teamRecords,team,season,name,'
                'abbreviation,sportRank,gamesPlayed')
    raise ValueError('Unknown league')


def fetch(url):
    # Public HTTPS only, no redirects. Avoid any unbounded API response.
    return json.loads(subprocess.check_output(
        ['curl', '--proto', '=https', '--max-time', '9', '--max-filesize', '1500000', '-fsS', url],
        timeout=11))


def parse(code, day, data):
    if code == 'BS':
        season = str(day.year)
        size = 30
        records = data['records']
        if sorted(x['league']['id'] for x in records) != [103] * 3 + [104] * 3:
            raise ValueError('Incomplete MLB divisions')
        rows = []
        for group in records:
            if group['sport']['id'] != 1 or group['standingsType'] != 'regularSeason':
                raise ValueError('Wrong MLB standings')
            for record in group['teamRecords']:
                team = record['team']
                if (str(record['season']) != season or str(team['season']) != season
                        or not re.fullmatch('[1-9][0-9]*', str(team['id']))
                        or not re.fullmatch('[1-9][0-9]*', str(record['sportRank']))):
                    raise ValueError('Invalid MLB rank, team or season')
                rows.append([int(record['sportRank']), 'mlb-' + str(team['id']), team['name'],
                             None, team['abbreviation'], record['gamesPlayed']])
    elif code == 'IH':
        initial = day.year if day.month >= 9 else day.year - 1
        season = f'{initial}{initial + 1}'
        # Expansion seasons, from 1997/98 onwards.
        size = 26 + sum(initial >= y for y in (1998, 1999, 2000, 2000, 2017, 2021))
        rows = []
        for record in data['standings']:
            if (record['date'] != day.isoformat() or str(record['seasonId']) != season
                    or record['gameTypeId'] != 2):
                raise ValueError('Wrong NHL day, season or game type')
            abbr = record['teamAbbrev']['default']
            rows.append([record['leagueSequence'], 'nhl-' + abbr, record['teamName']['default'],
                         record['points'], abbr, record['gamesPlayed']])
    else:
        raise ValueError('Unknown league')
    if (len(rows) != size or sorted(r[0] for r in rows) != list(range(1, size+1))
            or len({r[2] for r in rows}) != size or len({r[4] for r in rows}) != size
            or any(not re.fullmatch('[A-Z]{2,4}', r[4]) or type(r[5]) is not int or r[5] < 0 for r in rows)
            or not any(r[5] for r in rows)):
        raise ValueError('Wrong team count, position, or games')
    item = world['release'](KEYS[code], day.isoformat(), source(code, day), rows)
    item.update(season=season, competition='regularSeason')
    return item


CALENDAR = {
    'BS': ('https://statsapi.mlb.com/api/v1/seasons/all?sportId=1'
           '&fields=seasons,seasonId,regularSeasonStartDate,regularSeasonEndDate'),
    'IH': 'https://api-web.nhle.com/v1/standings-season',
}


def dates(code, latest, rows, cursor, calendar):
    """Use the league calendar, not inferred season dates or postseason tables."""
    pending = set()
    for item in calendar['seasons']:
        if code == 'BS':
            year = int(item['seasonId'])
            if year < 2018:
                continue
            start, end = item['regularSeasonStartDate'], item['regularSeasonEndDate']
        else:
            year = int(item['id']) // 10000
            if year < 1997:
                continue
            start, end = item['standingsStart'], item['standingsEnd']
        day = date.fromisoformat(start)
        until = date.fromisoformat(end)
        if day.year not in (year, year + 1) or not 0 <= (until-day).days <= 300:
            raise ValueError('League calendar mismatch')
        if code == 'BS' and (day.year != year or until.year != year):
            raise ValueError('MLB calendar mismatch')
        while day <= min(latest, until):
            if str(day) not in rows:
                pending.add(day)
            day += DAY
    if not pending:
        return
    # Prioritize latest, then rotate backward. The cursor allows a missing or
    # malformed older release to be retried without blocking other dates.
    if latest in pending:
        yield latest
        pending.remove(latest)
    edge = date.fromisoformat(cursor) if cursor else latest
    yield from sorted(pending, key=lambda d: (d <= edge, d), reverse=True)


def refresh(read_committed, now=None, getter=fetch, budget=4):
    """Daily latest + bounded historical catch-up. Keep successful snapshots immutable."""
    now = now or datetime.now(timezone.utc)
    # Give late West Coast games time to conclude before recording a final table.
    latest = (now.astimezone(PACIFIC) - timedelta(hours=3)).date() - DAY
    statefile = BASE + 'checkpoint.json'
    def read(path):
        try:
            raw = read_committed(path)
        except (KeyError, FileNotFoundError):
            return {}
        return json.loads(gzip.decompress(raw) if path.endswith('.gz') else raw)
    state = read(statefile)
    if state.get('through', '') >= str(latest):
        return {}
    output = {}
    for code, key in KEYS.items():
        path = BASE + code + '.json.gz'
        book = read(path)
        issues = book.setdefault(key, {})
        original = len(issues)
        try:
            queue = list(dates(code, latest, issues, state.get(code), getter(CALENDAR[code])))
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
            print('League calendar retained', key, type(exc).__name__, flush=True)
            continue
        for n, day in enumerate(queue):
            if n >= budget:
                break
            if n:
                time.sleep(.7)
            if day != latest:
                state[code] = str(day-DAY)
            try:
                doc = parse(code, day, getter(source(code, day)))
            except (OSError, subprocess.SubprocessError) as exc:
                print('League source retained', key, day, type(exc).__name__, flush=True)
                break
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                print('League issue skipped', key, day, type(exc).__name__, flush=True)
                continue
            issues[doc['date']] = doc
        if len(issues) > original:
            output[path] = world['packed'](book)
    state['through'] = str(latest)
    output[statefile] = json.dumps(state, sort_keys=True).encode()
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', required=True,
                        help='Refresh local archives from official US league calendars')
    parser.parse_args()
    for filename, body in refresh(lambda p: (ROOT / p).read_bytes()).items():
        path = ROOT / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name+'.new')
        tmp.write_bytes(body)
        tmp.replace(path)
        print('Updated', filename)
