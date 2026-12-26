"""Fill empty basketball prices with ESPN Core's historical closing moneyline."""
from collections import Counter
import datetime as dt
from http.client import HTTPException
import json
from pathlib import Path
import re
import runpy
import time
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
ESPN = runpy.run_path(str(HERE / 'basketball-espn-moneyline.py'))
RESULTS = runpy.run_path(str(HERE / 'basketball-field-recovery.py'))
instant, TZ = ESPN['instant'], ESPN['TZ']
MAX_REQUESTS = 8
MAX_SECONDS = 12
CACHE_SECONDS = 3600
INVALID = (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)


def _target(row, now):
    if (row.get('status') != 'completed' or row.get('date') != str(now.astimezone(TZ).date())
            or row.get('discipline') != 'teams' or row.get('sport', 'basketball') != 'basketball'
            or row.get('prices') not in (None, [], [None, None]) or row.get('priceInfo')
            or not isinstance(row.get('priceQuotes', []), list)
            or any(row.get(k) for k in ('periodScoreConflict', 'halfScoreConflict', 'sourceFinalScoreMissing',
                                        'genderConflict', 'mappingConflict'))
            or any(p.get('mappingConflict') for p in row.get('alsoReportedBy', []))
            or row.get('timeValid') is False or not re.fullmatch(r'Final(?:/\d*OT)?', row.get('statusDetail', ''))):
        return
    ctx = ESPN['RECORDS']['context'](row)
    score = RESULTS['final'](row)
    if not ctx or not score or not RESULTS['periods'](row, score):
        return
    start, checked = instant(row['start']), instant(row['checkedAt'])
    if (not start < checked <= now or row.get('time') != start.astimezone(TZ).strftime('%H:%M')
            or row.get('endTime') and not start < instant(row['endTime']) <= checked):
        return
    sid = row['id'].rsplit('-', 1)[1]
    league = ESPN['BASE'] + ctx['leagueSlug']
    return ctx, sid, league, league + f'/events/{sid}/competitions/{sid}/odds'


def _historical(obj):
    return (obj.get('phase') in (None, 'close', 'closing') and obj.get('stage') in (None, 'prematch', 'historical')
            and obj.get('period') in (None, 'match') and obj.get('inPlay', False) is False
            and obj.get('live', False) is False and not obj.get('conflict') and not obj.get('sourceConflicts'))


def _close(row, target, doc, stamp):
    ctx, sid, league, url = target
    items = doc['items']
    if (not isinstance(items, list) or type(doc.get('count')) is not int or doc['count'] != len(items)
            or doc.get('pageCount') != 1 or doc.get('pageIndex') != 1):
        return
    # Provider 200 is Draft Kings - Live Odds, even when both legs have a
    # close field. Only the separately identified pregame book is eligible.
    book, = (item for item in items if item['provider']['id'] == '100')
    provider = book['provider']
    name = provider['name']
    ref = ESPN['_ref']
    if (name not in ('Draft Kings', 'DraftKings') or not ref(provider, league + '/providers/100')
            or not ref(book, url + '/100') or not _historical(book) or book.get('drawTeamOdds')):
        return
    sides = []
    for role, team in zip(('home', 'away'), ctx['teamIds']):
        obj = book[role+'TeamOdds']
        close = obj['close']
        leg = close['moneyLine']
        if (not ref(obj['team'], f"{league}/seasons/{ctx['seasonYear']}/teams/{team}")
                or obj.get('teamId', team) != team or not all(_historical(x) for x in (obj, close, leg))):
            return
        price, us = leg['decimal'], leg['american']
        if (type(price) not in (int, float) or not 1 < price < 100000 or leg.get('value', price) != price
                or not re.fullmatch(r'[+-][1-9][0-9]{2,5}', us)
                or obj.get('moneyLine', int(us)) != int(us)):
            return
        expected = 1 + (int(us) / 100 if int(us) > 0 else 100 / -int(us))
        if abs(price - expected) >= .01:
            return
        sides.append(dict(price=price, american=us, bookmaker=name))
    return dict(provider='ESPN', source=url, sourceMatchId=sid, teamIds=list(ctx['teamIds']),
                rowBinding={k: row[k] for k in ('id', 'provider', 'aId', 'bId', 'start')},
                market='match_winner', period='match', phase='close', stage='historical',
                observationBasis='espn_core_final_close', identityVerified=True,
                sameBookmaker=True, bookmakerStatus='confirmed', sides=sides, checkedAt=stamp)


def apply(rows, now, context=None, deadline=None):
    """Fill both sides only on today's verified finals. Offline unless given the public fetcher."""
    if not context or not callable(context.get('fetch')):
        return 0
    began = time.monotonic()
    stop = min(began + MAX_SECONDS, deadline) if deadline is not None else began + MAX_SECONDS
    ids = Counter(r['id'] for r in rows if isinstance(r, dict) and isinstance(r.get('id'), str))
    attempted = changed = 0
    for row in rows:
        if attempted >= MAX_REQUESTS or time.monotonic() >= stop:
            break
        try:
            if ids[row['id']] != 1:
                continue
            target = _target(row, now)
            if not target:
                continue
            attempted += 1
            # Exclude snapshots cached before this observation of the final.
            age = (now - instant(row['checkedAt'])).total_seconds()
            body, stamp = context['fetch'](target[-1], min(CACHE_SECONDS, int(age)))
            clock = now + dt.timedelta(seconds=time.monotonic() - began)
            at = instant(stamp)
            # A cached pregame observation labelled "close" cannot prove a final closing line.
            if not at or not instant(row['checkedAt']) <= at <= clock or (clock-at).total_seconds() > CACHE_SECONDS:
                continue
            q = _close(row, target, json.loads(body), stamp)
            if not q:
                continue
            old = row.get('priceQuotes', [])
            if any(p.get('source') == q['source'] and p.get('phase') == 'close'
                   and p.get('market') == 'match_winner' and p.get('sides') != q['sides'] for p in old):
                continue
            row.update(prices=[s['price'] for s in q['sides']], priceInfo=q,
                       priceQuotes=old if q in old else old + [q])
            changed += 1
        except HTTPError as exc:
            if exc.code in (401, 403, 429):
                break
        except TimeoutError:
            break
        except (OSError, HTTPException, *INVALID):
            continue
    return changed
