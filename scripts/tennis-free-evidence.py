"""Small keyless supplements. Reuse the existing hourly transaction, once per Thai day."""
from collections import defaultdict
import datetime as dt
import gzip
import json
from pathlib import Path
import re
import unicodedata
import urllib.request
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Asia/Bangkok')
PATH = 'dist/daily/tennis-free.json'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/tennis/atp/rankings'
WTA = 'https://api.wtatennis.com/tennis/tournaments?'


def fetch(url):
    with urllib.request.urlopen(url, timeout=10) as response:
        if response.url != url or response.status != 200:
            raise ValueError('Unexpected provider')
        return json.loads(response.read(3_000_000))


def name(value):
    raw = unicodedata.normalize('NFD', value).casefold()
    parts = re.findall(r'[^\W\d_]+', ''.join(c for c in raw if not unicodedata.combining(c)))
    return ' '.join(sorted(parts)) if len(parts) > 1 else ''


def atp_singles(payload, directory, now):
    tables = [t for t in payload['rankings'] if t.get('type') == 'atp' and t.get('name') == 'ATP']
    if len(tables) != 1 or len(tables[0]['ranks']) < 50:
        raise ValueError('Partial or mixed rankings')
    table = tables[0]
    stamp = dt.datetime.fromisoformat(table['update'])
    if not stamp.tzinfo or not dt.timedelta(0) <= now - stamp < dt.timedelta(days=15):
        raise ValueError('Outdated ranking')
    codes = json.loads((Path(__file__).parent / 'data/country-codes.json').read_text())
    by_name = defaultdict(list)
    for p in directory['players']:
        by_name[name(p['name'])].append(p)
    output, seen, last = {}, set(), 0
    for item in table['ranks']:
        athlete = item['athlete']
        n = item['current']
        if (athlete['id'] in seen or type(n) is not int or not 1 <= n <= 10000
                or n < last or not seen and n != 1):
            raise ValueError('Invalid ordering or duplicate athlete')
        last = n
        seen.add(athlete['id'])
        key = name(athlete['displayName'])
        country = codes.get(str(athlete.get('citizenshipCountry', '')).lower())
        if not key or not country:
            continue
        found = [p for p in by_name[key] if codes.get(str(p.get('country')).lower()) == country]
        if len(found) != 1:
            continue
        player = found[0]
        slug = player['url'].rstrip('/').split('/')[-1]
        if slug in output:
            raise ValueError('Ambiguous mapping')
        points = item.get('points')
        output[slug] = dict(rank=n, date=stamp.date().isoformat(), source='ESPN', name=player['name'],
                            points=int(points) if type(points) in (int, float) and 0 <= points < 100000
                            and int(points) == points else None)
    if len(output) < 30:
        raise ValueError('Insufficient mapped rankings')
    return output


def calendar(payload, url):
    for item in payload['content']:
        group = item['tournamentGroup']
        start, end = (dt.date.fromisoformat(item[k]) for k in ('startDate', 'endDate'))
        if (not 0 <= (end-start).days <= 25 or type(group.get('id')) is not int
                or group['id'] < 1 or item.get('status') in ('cancelled', 'canceled', 'withdrawn')):
            continue
        # WTA reuses an ITF group across different host cities and edition
        # numbers. Its event title is scoped to the actual dates (e.g.
        # MONASTIR 34 under the MONASTIR 35 group), unlike the group name.
        title = group['name'].strip()
        tier = re.fullmatch(r'WTT\s+(W\d+)\s*-\s*([^,]+),\s*.+', item['title'].strip(), re.I)
        if tier:
            title = tier[1].upper() + ' ' + tier[2].strip()
        elif item.get('level') == 'ITF' or group.get('level') == 'ITF' or not title:
            continue
        currency, prize = item.get('prizeMoneyCurrency'), item.get('prizeMoney')
        event = dict(title=title, gender='women', id=group['id'], startDate=start.isoformat(),
                     endDate=end.isoformat(), date=(start-dt.timedelta(days=start.weekday())).isoformat(),
                     locationBasis='official_calendar', metadataSource=url)
        if re.fullmatch('[A-Z]{3}', item.get('country') or ''):
            event['country'] = item['country']
        if item.get('inOutdoor') in ('I','O'):
            event['venue'] = item['inOutdoor']
        if item.get('surface') in ('Hard','Clay','Grass','Carpet'):
            event['surface'] = item['surface'].upper()
        if type(prize) is int and prize > 0 and re.fullmatch('[A-Z]{3}', currency or ''):
            event.update(prize=prize, currency=currency)
        yield event


def merge_calendar(saved, incoming):
    """Merge individual calendar editions. Preserve reviewed association
    announcements, and isolate contradictory receipts from unrelated events.
    """
    def key(event):
        return event['id'], event['startDate']

    index = {key(e): e for e in saved}
    if len(index) != len(saved):
        raise ValueError('Duplicate stored edition')
    grouped = defaultdict(list)
    for event in incoming:
        grouped[key(event)].append(event)
    conflicts = []
    for edition, rows in grouped.items():
        prior = index.get(edition, {})
        event = rows[0]
        if (any(row != event for row in rows[1:]) or
                any(prior[k] != event[k] for k in prior.keys() & event.keys() if k != 'metadataSource')):
            conflicts.append(dict(id=edition[0], startDate=edition[1]))
            continue
        # A refresh without a prize cannot be cited as the source of a
        # previously confirmed prize. Keep its original source link too.
        merged = {**prior, **event}
        if prior.get('prize') and not event.get('prize'):
            merged['metadataSource'] = prior['metadataSource']
        index[edition] = merged
    return list(index.values()), conflicts


def refresh(read, now, request=fetch):
    day = now.astimezone(ZONE).date()
    try:
        doc = json.loads(read(PATH))
    except FileNotFoundError:
        doc = {'men': {}, 'events': []}
    if doc.get('attemptDate', '') >= day.isoformat():
        return {}
    doc['attemptDate'] = day.isoformat()
    checks = doc.setdefault('providers', {})
    # Never substitute a provider update date for the ATP publication date.
    try:
        roster = json.loads(gzip.decompress(read('dist/singles-data/men.json.gz')))
        batch = atp_singles(request(ESPN), roster, now)
        for slug, value in batch.items():
            if value['date'] >= doc['men'].get(slug, {}).get('date', ''):
                doc['men'][slug] = value
        checks['ESPN'] = dict(checkedAt=now.isoformat(), mapped=len(batch), source=ESPN)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, EOFError) as exc:
        checks.setdefault('ESPN', {})['lastFailure'] = now.isoformat()
        print('ESPN ranking retained:', type(exc).__name__)
    try:
        # The WTA endpoint caps page size at 100 and sorts older weeks
        # first. Prioritize current dates after truncation without issuing
        # another request or dropping the retained older calendar.
        lookback = 7 if checks.get('WTA', {}).get('truncated') else 21
        url = WTA + f'from={day-dt.timedelta(days=lookback)}&to={day+dt.timedelta(days=14)}&pageSize=100'
        payload = request(url)
        incoming = list(calendar(payload, url))
        if not incoming:
            raise ValueError('No events')
        page = payload.get('pageInfo', {})
        truncated = page.get('numEntries', 0) > len(payload['content'])
        doc['events'], conflicts = merge_calendar(doc['events'], incoming)
        checks['WTA'] = dict(checkedAt=now.isoformat(), events=len(incoming), source=url,
                             truncated=truncated, conflictingEditions=conflicts)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        checks.setdefault('WTA', {})['lastFailure'] = now.isoformat()
        print('WTA calendar retained:', type(exc).__name__)
    return {PATH: (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode()}
