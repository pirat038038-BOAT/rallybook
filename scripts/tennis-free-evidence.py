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
        if not 0 <= (end-start).days <= 25 or not group.get('id'):
            continue
        title = group['name'].strip()
        tier = re.match(r'^WTT (W\d+) - ', item['title'])
        if tier:
            title = tier[1] + ' ' + title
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
        url = WTA + f'from={day-dt.timedelta(days=21)}&to={day+dt.timedelta(days=14)}&pageSize=100'
        incoming = list(calendar(request(url), url))
        if not incoming:
            raise ValueError('No events')
        index = {(e['id'], e['startDate']): e for e in doc['events']}
        for event in incoming:
            key = event['id'], event['startDate']
            prior = index.get(key, {})
            if prior and prior['title'] != event['title']:
                raise ValueError('Conflicting tournament')
            index[key] = {**prior, **event}
        doc['events'] = list(index.values())
        checks['WTA'] = dict(checkedAt=now.isoformat(), events=len(incoming), source=url)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        checks.setdefault('WTA', {})['lastFailure'] = now.isoformat()
        print('WTA calendar retained:', type(exc).__name__)
    return {PATH: (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode()}
