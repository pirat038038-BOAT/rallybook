"""Refresh mapped WTA rankings within the existing hourly commit transaction."""
import datetime as dt
import gzip
import json
import time
import unicodedata
import urllib.error
import urllib.request
from collections import defaultdict
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
INDEX = 'dist/ranking-history.json'
BIOS = 'dist/ranking-bios.json.gz'
MAPPING = 'dist/doubles-data/official-rankings.json'
STATE = 'data/tennis-weekly-wta.json'
API = 'https://api.wtatennis.com/tennis/players/ranked'
DISCIPLINES = ('singles', 'doubles')


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def endpoint(kind, page):
    if kind not in DISCIPLINES:
        raise ValueError('Unsupported discipline')
    return f'{API}?page={page}&pageSize=100&type=rank{kind.title()}&sort=asc&metric={kind.upper()}'


def fetch(kind, page):
    url = endpoint(kind, page)
    with urllib.request.urlopen(url, timeout=8) as response:
        if response.url != url or response.status != 200:
            raise ValueError('Unexpected source')
        return json.loads(response.read(1_000_000))


def key(name):
    return ' '.join(unicodedata.normalize('NFC', name or '').casefold().split())


def identities(bios, known):
    links = defaultdict(set)
    for url, bio in bios.items():
        if bio.get('tour') != 'women':
            continue
        for pid in (bio.get('nativeId'), known.get(url, {}).get('officialId')):
            if str(pid).isdigit() and int(pid) > 0:
                links[int(pid)].add(url)
    return links


def snapshot(kind, now, bios, links, request, pause=time.sleep):
    countries = json.loads((Path(__file__).parent / "data/country-codes.json").read_text())
    seen, players, publication = set(), {}, None
    today = now.astimezone(TZ).date()
    monday = today - dt.timedelta(days=today.weekday())
    last, previous, repeats = 0, {}, 0
    for page in range(31):
        if page:
            pause(0.4)
        rows = request(kind, page)
        if not isinstance(rows, list) or len(rows) > 100:
            raise ValueError('Unexpected page')
        current = {}
        for row in rows:
            player, rank, points = row['player'], row['ranking'], row['points']
            pid = player['id']
            stamp = dt.datetime.fromisoformat(row['rankedAt'])
            if (stamp.tzinfo is None or stamp > now or not monday <= stamp.date() <= today
                    or publication and stamp != publication):
                raise ValueError('Stale, mixed or future release')
            publication = stamp
            if (type(pid) is not int or pid <= 0 or pid in current or type(rank) is not int
                    or rank <= 0 or rank < last or type(points) is not int or points < 0):
                raise ValueError('Invalid or duplicate ranking')
            current[pid] = row
            if pid in seen:
                # Tie order may change between adjacent WTA pages. Only an
                # identical row at the boundary can be retained once. The
                # publication is positive-only, so no absence is inferred.
                if rank != last or previous.get(pid) != row or not any(
                        other != pid and entry['ranking'] == rank for other, entry in previous.items()):
                    raise ValueError('Conflicting or repeated ranking')
                repeats += 1
                continue
            last = rank
            seen.add(pid)
            urls = links.get(pid, set())
            if len(urls) != 1:
                continue
            url = next(iter(urls))
            bio = bios[url]
            names = {key(player.get('fullName'))}
            if player.get('firstName') and player.get('lastName'):
                names.add(key(player['lastName']+' '+player['firstName']))
            country = (bio.get('country') or '').lower()
            official = (player.get('countryCode') or '').lower()
            if (not key(bio.get('name')) or key(bio['name']) not in names
                    or not bio.get('birthDate') or bio['birthDate'] != player.get('dateOfBirth')
                    or country and countries.get(country, country) != countries.get(official, official)):
                continue
            if url in players:
                raise ValueError('Conflicting player binding')
            movement = row.get('movement')
            players[url] = dict(rank=rank, name=bio['name'], points=points, country=player.get('countryCode'),
                                officialId=pid, movement=movement if type(movement) is int and abs(movement)<10000 else None)
        if current and current.keys() <= previous.keys():
            raise ValueError('Repeated page')
        previous = current
        if len(rows) < 100:
            break
    else:
        raise ValueError('Pagination incomplete')
    if not publication or len(players) < 50 or len(seen) < 100:
        raise ValueError('Insufficient mapped sample')
    return dict(date=publication.date().isoformat(), gender='women', discipline=kind,
                source=endpoint(kind, 0), provider='WTA Official', positiveOnly=True, complete=False,
                checkedAt=now.isoformat(), totalOfficialPlayers=len(seen), repeatedBoundaryRows=repeats, players=players)


def append_chart(doc, previous, now, read):
    """Extend the published chart in the same transaction as the weekly receipt."""
    draw = doc['discipline']
    day = doc['date']
    path = f'dist/rank-chart-history/women-{draw}.json.gz'
    chart = json.loads(gzip.decompress(read(path)))
    releases = chart['publications']
    if (not releases or any(not isinstance(row, list) or len(row) != 4 for row in releases)
            or [row[0] for row in releases] != sorted({row[0] for row in releases})
            or releases[-1][0] != previous or previous >= day
            or doc['source'] != endpoint(draw, 0) or doc['gender'] != 'women'
            or doc['provider'] != 'WTA Official' or doc['complete'] is not False
            or doc['positiveOnly'] is not True or not doc['players']):
        raise ValueError('Inconsistent ranking chart or edition')
    size = len(releases)
    for points in chart['players'].values():
        last = -1
        for slot, rank in points:
            if type(slot) is not int or not last < slot < size or type(rank) is not int or rank < 1:
                raise ValueError('Invalid historical ranking point')
            last = slot
    # The calendar and prior point offsets must not change for a partial release.
    releases.append([day,doc['source'],False,doc['provider']])
    for url, row in doc['players'].items():
        rank = row['rank']
        if type(rank) is not int or rank < 1:
            raise ValueError('Invalid weekly ranking point')
        chart['players'].setdefault(url, []).append([size,rank])
    chart['today'] = max(chart['today'],now.astimezone(TZ).date().isoformat())
    return {path:gzip.compress(encode(chart), mtime=0)}


def append_release(index, doc, now, read):
    group = index['types']['women-' + doc['discipline']]
    day = doc['date']
    if day <= max(group['publications'], default=''):
        return {}
    path = f"official-ranking-history/{day}-women-{doc['discipline']}.json.gz"
    try:
        read('dist/' + path)
    except FileNotFoundError:
        pass
    else:
        raise ValueError('Existing archive requires review')
    packed = gzip.compress(encode(doc), mtime=0)
    if json.loads(gzip.decompress(packed)) != doc:
        raise ValueError('Archive mismatch')
    charts = append_chart(doc, max(group['publications'], default=''), now, read)
    group['publications'][day] = dict(path=path, count=len(doc['players']), date=day, positiveOnly=True,
                                      provider=doc['provider'], source=doc['source'])
    group['expected'] = sorted(set(group['expected']) | {day})
    group['players'] = list(dict.fromkeys([*group['players'], *doc['players']]))
    index['today'] = max(index['today'], now.astimezone(TZ).date().isoformat())
    index['builtAt'] = now.isoformat()
    week = dt.date.fromisoformat(index['weeks'][-1])
    while (week + dt.timedelta(days=7)).isoformat() <= index['today']:
        week += dt.timedelta(days=7)
        index['weeks'].append(week.isoformat())
    index['months'] = sorted(set(index['months']) | {day[:7]})
    return {'dist/' + path: packed, **charts}


def weekly(read, now, request=fetch):
    local = now.astimezone(TZ)
    today = local.date()
    monday = (today - dt.timedelta(days=today.weekday())).isoformat()
    # The official Monday edition is stamped at 00:00 UTC (07:00 Bangkok).
    # Keep the same 24-hour retry budget and reject unreleased rows in snapshot().
    if now.astimezone(dt.timezone.utc).date().isoformat() < monday:
        return {}
    try:
        prior = json.loads(read(STATE))
    except FileNotFoundError:
        prior = {}
    if prior.get('nextAttempt') and dt.datetime.fromisoformat(prior['nextAttempt']) > now:
        return {}
    index = json.loads(read(INDEX))
    due = [kind for kind in DISCIPLINES if max(index['types']['women-'+kind]['publications'], default='') < monday]
    if not due:
        return {}
    bios = json.loads(gzip.decompress(read(BIOS)))
    links = identities(bios, json.loads(read(MAPPING))['players'])
    state = dict(checkedAt=now.isoformat(), week=monday, results={})
    assets = {}
    delay = now + dt.timedelta(days=1)
    for kind in due:
        try:
            doc = snapshot(kind, now, bios, links, request)
            assets.update(append_release(index, doc, now, read))
            state['results'][kind] = {'date':doc['date'], 'mapped':len(doc['players']), 'sourceRows':doc['totalOfficialPlayers']}
        except urllib.error.HTTPError as exc:
            state['results'][kind] = {'http':exc.code, 'retained':True}
            if exc.code in (401, 403):
                delay = now + dt.timedelta(days=7)
            retry = exc.headers.get('Retry-After') if exc.headers else None
            if retry:
                try:
                    delay = max(delay, now+dt.timedelta(seconds=int(retry)) if retry.isdigit() else parsedate_to_datetime(retry))
                except (ValueError, TypeError, OverflowError):
                    delay = now + dt.timedelta(days=7)
            break
        except (OSError, ValueError, TypeError, AttributeError, KeyError, EOFError) as exc:
            state['results'][kind] = {'retained':True, 'reason':type(exc).__name__}
    state['nextAttempt'] = delay.isoformat()
    if assets:
        assets[INDEX] = encode(index)
    assets[STATE] = encode(state)
    print('WTA weekly:', json.dumps(state))
    return assets
