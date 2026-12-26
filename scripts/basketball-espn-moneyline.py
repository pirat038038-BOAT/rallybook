"""Collect explicitly current ESPN pregame moneylines for the Bangkok daily board."""
import datetime as dt
import json
import re
import runpy
import time
from collections import Counter
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError

RECORDS = runpy.run_path(str(Path(__file__).with_name('basketball-scoreboard-records.py')))
instant = RECORDS['instant']
TZ = RECORDS['TZ']
BASE = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/'
MAX_REQUESTS = 16
MAX_SECONDS = 15
CACHE_SECONDS = 900


def _scheduled(item):
    status = item['status']['type']
    return (status['state'] == 'pre' and status['name'] == 'STATUS_SCHEDULED'
            and status['completed'] is False)


def _candidate(row, event, now):
    ctx = RECORDS['context'](row)
    if (not ctx or row.get('status') != 'scheduled' or row.get('discipline') != 'teams'
            or row.get('winner') is not None or row.get('score') != [None, None]
            or row.get('timeValid') is False or row.get('periodScoreConflict')
            or row.get('halfScoreConflict') or not isinstance(event, dict)):
        return
    start = instant(row['start'])
    day = start.astimezone(TZ)
    if (start <= now or not 0 <= (day.date() - now.astimezone(TZ).date()).days <= 7
            or row.get('time') != day.strftime('%H:%M')
            or not dt.timedelta(0) <= now - instant(row['checkedAt']) <= dt.timedelta(hours=1)):
        return
    sid = event['id']
    comp, = event['competitions']
    if (row['id'] != 'espn-basketball-' + sid or comp['id'] != sid or comp.get('timeValid') is not True
            or event['season']['year'] != ctx['seasonYear'] or not _scheduled(event) or not _scheduled(comp)
            or instant(event['date']) != start or instant(comp['date']) != start
            or not any(link.get('href') == row['source'] for link in event['links'])):
        return
    people = comp['competitors']
    if len(people) != 2:
        return
    for i, role in enumerate(('home', 'away')):
        person, = (p for p in people if p['homeAway'] == role)
        team = person['team']
        if (team['id'] != ctx['teamIds'][i] or person['id'] != team['id']
                or team['displayName'] != row['ab'[i]] or person.get('winner') is True):
            return

    # The scoreboard advertises a market. Its open/close prices are never
    # used to construct a current quote, even if they happen to be identical.
    books = {}
    for b in comp.get('odds') or []:
        market = b.get('moneyline')
        if not market or not market.get('home') or not market.get('away') or market.get('draw'):
            continue
        if [b[k+'TeamOdds']['team']['id'] for k in ('home', 'away')] != ctx['teamIds']:
            return
        provider = b['provider']
        pid, name = provider['id'], provider['name']
        if (not re.fullmatch(r'[1-9][0-9]*', pid) or pid in books
                or not isinstance(name, str) or not name.strip()):
            return
        books[pid] = name
    if books:
        return start, sid, ctx, books


def _ref(obj, url):
    # ESPN uses http within its canonical identity references. Never follow them.
    return obj['$ref'].split('?', 1)[0] in (url, url.replace('https://', 'http://', 1))


def _pregame(obj):
    return (obj.get('inPlay', False) is False and obj.get('live', False) is False
            and obj.get('phase') in (None, 'prematch', 'current') and obj.get('stage') in (None, 'prematch')
            and obj.get('period') in (None, 'match') and not obj.get('conflict')
            and not obj.get('sourceConflicts') and obj.get('observationBasis') in (None, 'market_polled_at'))


def _quote(row, target, url, doc, checked):
    start, sid, ctx, books = target
    league = BASE + ctx['leagueSlug']
    # One bookmaker from one unambiguous response. Never combine legs.
    if doc.get('count') != 1 or doc.get('pageCount') != 1 or doc.get('pageIndex') != 1:
        return
    book, = doc['items']
    provider = book['provider']
    pid, name = provider['id'], provider['name']
    if (pid not in books or books[pid] != name or not _ref(book, url + '/' + pid)
            or not _ref(provider, league + '/providers/' + pid) or not _pregame(book)
            or book.get('moneylineWinner') or book.get('drawTeamOdds')):
        return
    sides = []
    for role, team_id in zip(('home', 'away'), ctx['teamIds']):
        source = book[role+'TeamOdds']
        current = source['current']
        leg = current['moneyLine']
        if (not _ref(source['team'], f"{league}/seasons/{ctx['seasonYear']}/teams/{team_id}")
                or source.get('teamId', team_id) != team_id
                or not all(_pregame(x) for x in (source, current, leg))):
            return
        price, us = leg['decimal'], leg['american']
        if (type(price) not in (int, float) or not 1 < price < 100000
                or not re.fullmatch(r'[+-][1-9][0-9]{2,5}', us)
                or leg.get('value', price) != price or source.get('moneyLine', int(us)) != int(us)):
            return
        # ESPN publishes its decimal field at two places (sometimes truncated).
        expected = 1 + (int(us) / 100 if int(us) > 0 else 100 / -int(us))
        if abs(price - expected) >= .01:
            return
        sides.append(dict(price=price, american=us, bookmaker=name))
    return dict(provider='ESPN', source=url, sourceMatchId=sid, teamIds=list(ctx['teamIds']),
                rowBinding={k: row[k] for k in ('id', 'provider', 'aId', 'bId', 'start')},
                market='match_winner', period='match', phase='current', stage='prematch',
                observationBasis='market_polled_at', identityVerified=True, sameBookmaker=True,
                bookmakerStatus='confirmed', sides=sides, checkedAt=checked)


def refresh(rows, events, now, context, deadline=None):
    """Update only a selected A/B pair and its evidence. Return the number changed."""
    began = time.monotonic()
    stop = min(began + MAX_SECONDS, deadline) if deadline is not None else began + MAX_SECONDS
    ids = Counter(r['id'] for r in rows if isinstance(r, dict) and isinstance(r.get('id'), str))
    jobs = []
    malformed = (TypeError, ValueError, AttributeError, IndexError, KeyError, OverflowError)
    for row in rows:
        try:
            if ids[row['id']] == 1:
                target = _candidate(row, events.get(row['id']), now)
                if target:
                    jobs.append((target, row))
        except malformed:
            continue
    c = context['C']
    updated = 0
    for target, row in sorted(jobs, key=lambda j: j[0][:2])[:MAX_REQUESTS]:
        if time.monotonic() >= stop:
            break
        start, sid, ctx, _ = target
        url = BASE + ctx['leagueSlug'] + f'/events/{sid}/competitions/{sid}/odds'
        try:
            body, checked = context['fetch'](url, CACHE_SECONDS)
            clock = now + dt.timedelta(seconds=time.monotonic() - began)
            at = instant(checked)
            if not at or not dt.timedelta(0) <= clock - at <= dt.timedelta(seconds=CACHE_SECONDS) or clock >= start:
                continue
            q = _quote(row, target, url, json.loads(body), checked)
            if not q or not c['basketball_verified_active_offer'](row, q, clock):
                continue
            existing = row.get('priceQuotes', [])
            if not isinstance(existing, list) or not all(isinstance(o, dict) for o in existing) or q in existing:
                continue
            selected = c['basketball_select_active'](dict(row, priceQuotes=existing + [q]), clock)
            if selected.get('priceInfo') == q:
                for field in ('prices', 'priceInfo', 'priceQuotes'):
                    row[field] = selected[field]
                updated += 1
        except HTTPError as error:
            if error.code in (401, 403, 429):
                break
        except TimeoutError:
            break
        except (OSError, HTTPException, *malformed):
            continue
    return updated
