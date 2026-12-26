"""Fetch missing, finished ESPN basketball seasons for the independent daily board."""
import datetime as dt
from http.client import HTTPException
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
WINDOW = runpy.run_path(str(HERE / 'basketball-daily-window.py'))
RECORDS = runpy.run_path(str(HERE / 'basketball-scoreboard-records.py'))
STANDINGS = runpy.run_path(str(HERE / 'sports-context.py'))['espn_standings']
UNIQUE = runpy.run_path(str(HERE / 'team-match-form.py'))['basketball_unique_previous_rank']
MAX_REQUESTS = 2


def native_key(row):
    """Share the scoreboard's source URL, season, time and ordered team checks."""
    context = RECORDS['context'](row)
    if context and context['feed'] in WINDOW['LEAGUES']:
        return context['tableKey']
    return None


def valid_table(key, table, now):
    """The key names the fixture season. The URL, label and end name its predecessor."""
    parts = str(key).split('|')
    if (len(parts) != 3 or parts[0] != 'ESPN' or parts[1] not in WINDOW['LEAGUES']
            or not re.fullmatch('20[0-9]{2}', parts[2]) or not isinstance(table, dict)
            or table.get('currentSeason')):
        return False
    feed, year = parts[1], int(parts[2]) - 1
    label = str(year) if feed == 'basketball/wnba' else f'{year-1}-{year%100:02d}'
    end, checked = (RECORDS['instant'](table.get(k)) for k in ('end', 'checkedAt'))
    teams = table.get('teams')
    if (table.get('source') != WINDOW['standings_url'](feed, year) or table.get('season') != label
            or not end or end.year != year or not checked or not end < checked <= now
            or not isinstance(teams, dict) or len(teams) < 2):
        return False
    return all(isinstance(team, str) and re.fullmatch('[1-9][0-9]*', team) and UNIQUE(ranks)
               for team, ranks in teams.items())


def check_groups(node, league, year):
    """Reject mismatched child tables before the shared parser flattens the groups."""
    if not node['uid'].startswith(league + '~g:'):
        raise ValueError('wrong group')
    if 'standings' in node:
        table = node['standings']
        if table['season'] != year or table['seasonType'] != 2:
            raise ValueError('wrong season or stage')
        for entry in table['entries']:
            team = entry['team']
            if team['uid'] != league + '~t:' + str(team['id']):
                raise ValueError('wrong team')
            seen = set()
            for stat in entry['stats']:
                kind = stat.get('type', '').lower()
                if kind in ('rank', 'playoffseed'):
                    if kind in seen or isinstance(stat.get('value'), bool):
                        raise ValueError('invalid rank')
                    seen.add(kind)
    for child in node.get('children', []):
        check_groups(child, league, year)


def update(previous, rows, now, fetch):
    """Return additions only. Share each request across all fixtures and Thai dates."""
    today = now.astimezone(WINDOW['TZ']).date()
    last = today + dt.timedelta(days=WINDOW['HORIZON'])
    wanted = {}
    for row in rows:
        key = native_key(row)
        if (key and key not in previous and str(today) <= row['date'] <= str(last)
                and RECORDS['instant'](row['checkedAt']) <= now):
            wanted.setdefault(key, set()).update((row['aId'], row['bId']))
    keys = sorted(wanted)
    if len(keys) > MAX_REQUESTS:
        # An unavailable league must not starve other missing seasons on each hourly retry.
        offset = int(now.timestamp() // 3600) % len(keys)
        keys = keys[offset:] + keys[:offset]
    additions = {}
    for key in keys[:MAX_REQUESTS]:
        _, feed, current = key.split('|')
        year = int(current) - 1
        url = WINDOW['standings_url'](feed, year)
        try:
            doc = fetch(url)
            season = doc['season']
            if season['year'] != year:
                continue
            check_groups(doc, 's:40~l:' + WINDOW['LEAGUES'][feed], year)
            teams = {}
            stamp = now.isoformat()
            for entry in STANDINGS(doc, 'basketball', url, stamp):
                if entry['rank']:
                    teams.setdefault(entry['teamId'], []).append([entry['rank'], entry['scope']])
            table = dict(source=url, season=season['displayName'], end=season['endDate'],
                         checkedAt=stamp, teams=teams)
            if wanted[key].intersection(teams) and valid_table(key, table, now):
                additions[key] = table
        except (OSError, HTTPException, AttributeError, KeyError, IndexError, TypeError, ValueError, OverflowError):
            # Leave the missing key eligible for the next run, keeping the other leagues.
            continue
    return additions
