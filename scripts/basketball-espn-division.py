"""Explain NCAA table gaps with ESPN group membership, never an inferred rank or W/L."""
from concurrent.futures import ThreadPoolExecutor, wait
import datetime as dt
from http.client import HTTPException
from pathlib import Path
import re
import runpy
import time

PRIOR = runpy.run_path(str(Path(__file__).with_name('basketball-previous-season.py')))
WINDOW, RECORDS = PRIOR['WINDOW'], PRIOR['RECORDS']
FEEDS = ('basketball/mens-college-basketball', 'basketball/womens-college-basketball')
BASE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/'
GROUP = 'Non-NCAA Division I'
FIELD = 'basketballDivisionEvidence'
MAX_SECONDS = 9
MAX_SEASONS = 4
MAX_PAGES = 2
LIMIT = 1000


def _native(row, now):
    ctx = RECORDS['context'](row, allow_pending=True)
    if not ctx or ctx['feed'] not in FEEDS or RECORDS['instant'](row['checkedAt']) > now:
        return None
    today = now.astimezone(WINDOW['TZ']).date()
    if 0 <= (dt.date.fromisoformat(row['date']) - today).days <= WINDOW['HORIZON']:
        return ctx


def _current_gap(row, ctx, i, now):
    # Some women's teams are listed in both groups. Group 51 alone does not prove a gap.
    tables, checks = row.get('standings'), row.get('rankChecks')
    if (not isinstance(tables, list) or len(tables) != 2 or tables[i] is not None
            or not isinstance(checks, list) or len(checks) != 2 or not isinstance(checks[i], dict)):
        return False
    check = checks[i]
    checked = RECORDS['instant'](check.get('checkedAt'))
    return (check.get('status') == 'team_not_in_table' and checked and checked <= now
            and check.get('source') == WINDOW['standings_url'](ctx['feed'], ctx['seasonYear']))


def _season(feed, year):
    return BASE + feed.split('/')[1] + '/seasons/' + str(year)


def _proof(feed, year, team, page, stamp):
    group = _season(feed, year) + '/types/2/groups/51'
    return dict(provider='ESPN', feed=feed, seasonYear=year, season=f'{year-1}-{year%100:02d}',
                teamId=team, groupId='51', groupName=GROUP, groupSource=group,
                source=f'{group}/teams?limit={LIMIT}&page={page}', checkedAt=stamp)


def _roster(feed, year, wanted, now, fetch, deadline):
    def get(url):
        if time.monotonic() >= deadline:
            raise TimeoutError
        return fetch(url)

    season = _season(feed, year)
    group = season + '/types/2/groups/51'
    meta = get(group)
    # The API emits http reference strings. Never follow URLs supplied in a response.
    def ref(item):
        return item['$ref'].split('?', 1)[0].replace('http://', 'https://', 1)

    if (meta['uid'] != 's:40~l:' + WINDOW['LEAGUES'][feed] + '~g:51' or meta['id'] != '51'
            or meta['name'] != GROUP or meta['isConference'] is not False or ref(meta) != group
            or ref(meta['season']) != season or ref(meta['teams']) != group + '/teams'):
        raise ValueError('wrong ESPN division')
    teams = {}
    for page in range(1, MAX_PAGES + 1):
        doc = get(f'{group}/teams?limit={LIMIT}&page={page}')
        if page == 1:
            count = doc['count']
            if type(count) is not int or not 0 < count <= MAX_PAGES * LIMIT:
                raise ValueError('unsupported roster size')
        if (any(type(doc[k]) is not int for k in ('count', 'pageIndex', 'pageCount', 'pageSize'))
                or doc['pageIndex'] != page or doc['pageSize'] != LIMIT or doc['count'] != count
                or doc['pageCount'] != (count + LIMIT - 1) // LIMIT or not isinstance(doc['items'], list)
                or len(doc['items']) != min(LIMIT, count - len(teams))):
            raise ValueError('incomplete ESPN roster')
        for item in doc['items']:
            path, team = ref(item).rsplit('/', 1)
            if path != season + '/teams' or not re.fullmatch('[1-9][0-9]*', team) or team in teams:
                raise ValueError('ambiguous ESPN team')
            teams[team] = page
        if page == doc['pageCount']:
            break
    return {team: _proof(feed, year, team, teams[team], now.isoformat())
            for team in wanted.intersection(teams)}


def refresh(rows, now, fetch, previous=None):
    """Collect each missing season once for the window. At most four groups and eight pages."""
    wanted, prior, data = {}, {}, {}
    for row in rows:
        ctx = _native(row, now)
        if not ctx:
            continue
        feed, year, key = ctx['feed'], ctx['seasonYear'], ctx['tableKey']
        if key not in prior:
            table = previous.get(key) if isinstance(previous, dict) else None
            prior[key] = table['teams'] if PRIOR['valid_table'](key, table, now) else None
        for i, team in enumerate(ctx['teamIds']):
            if _current_gap(row, ctx, i, now):
                wanted.setdefault((feed, year), set()).add(team)
            if prior[key] is not None and team not in prior[key]:
                wanted.setdefault((feed, year-1), set()).add(team)
            elif prior[key] is not None and row.get(FIELD):
                # Revoke prior evidence if a validated ranking has since arrived.
                data.setdefault((feed, year-1), {})[team] = None
    if not wanted:
        return data
    deadline = time.monotonic() + MAX_SECONDS
    pool = ThreadPoolExecutor(max_workers=MAX_SEASONS)
    tasks = {pool.submit(_roster, *key, teams, now, fetch, deadline): key
             for key, teams in list(wanted.items())[:MAX_SEASONS]}
    done, _ = wait(tasks, timeout=max(0, deadline-time.monotonic()))
    pool.shutdown(wait=False, cancel_futures=True)
    for task in done:
        try:
            data[tasks[task]] = task.result()
        except (OSError, HTTPException, TypeError, ValueError, KeyError, IndexError, AttributeError):
            continue
    return data


def _verified(item, feed, year, team, now):
    stamp = RECORDS['instant'](item.get('checkedAt')) if isinstance(item, dict) else None
    return (stamp and dt.timedelta(0) <= now - stamp <= dt.timedelta(hours=1)
            and any(item == _proof(feed, year, team, page, item['checkedAt'])
                    for page in range(1, MAX_PAGES + 1)))


def apply(rows, data, now):
    """Bind evidence by exact season and native ordered side after fixture reconciliation."""
    if not isinstance(data, dict):
        return 0
    changed = 0
    for row in rows:
        ctx = _native(row, now)
        if not ctx:
            continue
        old = row.get(FIELD)
        if not isinstance(old, list) or len(old) != 2:
            old = [None, None]
        saved = [None, None]
        feed, year = ctx['feed'], ctx['seasonYear']
        for i, team in enumerate(ctx['teamIds']):
            evidence = {}
            for name, season in (('current', year), ('previous', year-1)):
                if name == 'current' and not _current_gap(row, ctx, i, now):
                    continue
                roster = data.get((feed, season))
                candidate = roster.get(team) if isinstance(roster, dict) else None
                if roster is None and isinstance(old[i], dict):
                    # A failed request is not a source correction. Keep recent proof with its own time.
                    candidate = old[i].get(name)
                if _verified(candidate, feed, season, team, now):
                    evidence[name] = candidate.copy()
            saved[i] = evidence or None
        if old != saved:
            changed += sum(a != b for a, b in zip(old, saved))
            if any(saved):
                row[FIELD] = saved
            else:
                row.pop(FIELD, None)
    return changed
