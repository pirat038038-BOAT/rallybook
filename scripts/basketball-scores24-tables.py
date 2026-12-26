"""Refresh native Scores24 basketball season tables for the daily window."""
import datetime as dt
import re
import time
from copy import deepcopy
from http.client import HTTPException
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
MAX_TABLES = 4
BASE = 'https://scores24.live/en/basketball/'


def _stamp(value):
    try:
        stamp = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return stamp if stamp.tzinfo else None
    except (AttributeError, ValueError, TypeError):
        return None


def _native_slug(row, now):
    if (not isinstance(row, dict) or row.get('provider') != 'Scores24' or row.get('supplemental')
            or row.get('sourceConflicts') or row.get('status') not in ('scheduled', 'live', 'completed')):
        return None
    start = _stamp(row.get('start'))
    if not start:
        return None
    day = start.astimezone(TZ).date()
    if str(day) != row.get('date') or not 0 <= (day - now.astimezone(TZ).date()).days <= 7:
        return None
    contexts = row.get('sourceContexts')
    if not isinstance(contexts, list) or len(contexts) != 1 or not isinstance(contexts[0], dict):
        return None
    c = contexts[0]
    slug, ids = c.get('leagueSlug'), [row.get('aId'), row.get('bId')]
    if (not isinstance(slug, str) or not re.fullmatch('[a-z0-9-]+', slug)
            or c.get('provider') != 'Scores24' or c.get('tableEligible') is False
            or c.get('tableKey') != 'Scores24|basketball|' + slug
            or not row.get('competition') or row['competition'] != c.get('leagueName')
            or c.get('source') != row.get('source')
            or not re.fullmatch(re.escape(BASE) + 'm-[a-zA-Z0-9-]+', str(row.get('source')))
            or not c.get('providerMatchId') or row.get('id') != 'scores24-basketball-' + str(c['providerMatchId'])
            or c.get('sourceTeamIds') != ids or c.get('teamIds') != ids or ids[0] == ids[1]
            or not all(isinstance(v, str) and re.fullmatch('[1-9][0-9]*|ts_[a-z0-9]+', v) for v in ids)):
        return None
    return slug


def _read(slug, context):
    url = BASE + 'l-' + slug + '/standings'
    body, checked = context['fetch'](url, 900)
    path = {'sportSlug': 'basketball', 'leagueSlug': slug}
    payloads = {}
    for query in context['queries'](body):
        key = query['queryKey'][0]
        kind = key.get('_id')
        if kind not in ('leaguesSeasons', 'leaguesStandings') or key.get('path') != path:
            continue
        if kind in payloads:
            raise ValueError('ambiguous table')
        payloads[kind] = query['state']['data']['data']
    season, = (s for s in payloads['leaguesSeasons'] if s.get('current') is True)
    board = payloads['leaguesStandings']
    if (not season.get('id') or not season.get('name') or not season.get('year')
            or board['season'] != season['year'] or board['uniqueTournament'] != slug):
        raise ValueError('season mismatch')
    for table in board['tables']:
        for item in table['items']:
            if (item['seasonId'] != season['id'] or item['seasonYear'] != season['year']
                    or item['seasonName'] != season['name'] or item['sportSlug'] != 'basketball'
                    or item['leagueSlug'] != slug):
                raise ValueError('standings contain other scopes')
    entries = context['C']['score24_standings'](board, 'basketball', slug, url, checked)
    by_team = {}
    for entry in entries:
        by_team.setdefault(entry['teamId'], []).append(entry)
    return {team: items[0] for team, items in by_team.items() if len(items) == 1
            and context['C']['basketball_verified_record'](items[0])}


def refresh(rows, now, context):
    """One bounded request per observed competition, using the shared host backoff."""
    tables = {}
    slugs = sorted({slug for row in rows if (slug := _native_slug(row, now))})
    if len(slugs) > MAX_TABLES:
        offset = (int(now.timestamp() // 3600) * MAX_TABLES) % len(slugs)
        slugs = slugs[offset:] + slugs[:offset]
    deadline = time.monotonic() + 12
    for slug in slugs[:MAX_TABLES]:
        if time.monotonic() >= deadline:
            break
        try:
            table = _read(slug, context)
            if table:
                tables[slug] = table
        except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError, AttributeError):
            # A failed or ambiguous table leaves the previous observation untouched.
            continue
    return tables


def _usable(item, slug, row, side, now):
    if not isinstance(item, dict):
        return False
    stamp = _stamp(item.get('checkedAt'))
    if not stamp or not dt.timedelta(0) <= now - stamp <= dt.timedelta(hours=1):
        return False
    # Require the season label on the source to include the fixture's year.
    if (item.get('provider') != 'Scores24' or item.get('basis') != 'latest_verified_table'
            or item.get('source') != BASE + 'l-' + slug + '/standings'
            or item.get('teamId') != row[side+'Id'] or not item.get('name') or item['name'] != row.get(side)
            or not item.get('scope') or item.get('gender') not in ('men', 'women')
            or row.get('gender') and row['gender'] != item['gender']
            or row['date'][:4] not in re.findall(r'\b20[0-9]{2}\b', str(item.get('season')))
            or type(item.get('rank')) is not int or item['rank'] <= 0):
        return False
    views = item.get('views')
    if not isinstance(views, dict) or not isinstance(views.get('overall'), dict):
        return False
    overall = views['overall']
    wins, losses = item.get('wins'), item.get('losses')
    return (type(wins) is int and type(losses) is int and min(wins, losses) >= 0 and wins + losses > 0
            and overall.get('played') == wins + losses and overall.get('draws') == 0
            and all(overall.get(k) == item[k] for k in ('rank', 'wins', 'losses')))


def apply(rows, tables, now):
    """Update whole team observations only and count the sides changed."""
    count = 0
    for row in rows:
        slug = _native_slug(row, now)
        if not slug or slug not in tables:
            continue
        old = row.get('standings')
        if old is None:
            old = [None, None]
        if not isinstance(old, list) or len(old) != 2:
            continue
        saved = list(old)
        for i, side in enumerate('ab'):
            item = tables[slug].get(row[side+'Id'])
            if not _usable(item, slug, row, side, now):
                continue
            previous = old[i]
            if previous is not None:
                scope = ('teamId', 'season', 'scope', 'gender', 'source', 'provider', 'basis')
                if not isinstance(previous, dict) or any(previous.get(k) != item[k] for k in scope):
                    continue
                stamp = _stamp(previous.get('checkedAt'))
                if not stamp or stamp >= _stamp(item['checkedAt']):
                    continue
            saved[i] = deepcopy(item)
            count += 1
        if saved != old:
            row['standings'] = saved
    return count
