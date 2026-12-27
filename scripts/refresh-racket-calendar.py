"""Once-weekly, network-only-at-refresh update for the public racket calendar.

The hourly workflow calls refresh(read_committed). Monday's 01 UTC slot
(08:00 in Bangkok) collects official WTA and BWF announcements. Never write
the checkout here. The publisher receives only a changed, validated calendar.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PATH = 'data/racket-winner/calendar.json'
TH = timezone(timedelta(hours=7))
PROVIDERS = {'TN': 'WTA', 'BD': 'BWF'}
MONTHS = 'JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER'.split()
OMIT = re.compile(r'\b(?:cancelled|canceled|postponed|withdrawn|test)\b|qatest', re.I)


def source(code, year):
    if code == 'TN':
        return f'https://api.wtatennis.com/tennis/tournaments/?from={year}-01-01&to={year}-12-31&pageSize=100'
    return f'https://corporate.bwfbadminton.com/events/calendar/{year}/all/0/-1/'


def get(url):
    req = Request(url, headers={'User-Agent': 'Rallybook/1.0 (public event calendar)'})
    with urlopen(req, timeout=7) as res:
        if res.status != 200 or res.geturl() != url:
            raise ValueError('unexpected response or redirect')
        body = res.read(8_000_001)
        if not body or len(body) > 8_000_000:
            raise ValueError('invalid body length')
        return body


def item(code, start, end, title, country, url):
    label = unescape(title).strip()
    if not label or len(label) > 250 or any(x in label for x in '<>'):
        raise ValueError('invalid event name')
    if not 0 <= (end-start).days <= 45:
        raise ValueError('invalid date range')
    page = ('/tennis-league-center.html' if code == 'TN'
            else '/badminton-league-center.html?year='+str(start.year))
    return dict(date=start.isoformat(), end=end.isoformat(), league=label,
                country=(country or '').strip(), provider=PROVIDERS[code], source=url, url=page)


def wta(year, fetch):
    """The WTA page counter can be zero even for several pages. Verify totals."""
    base = source('TN', year)
    total = None
    events = []
    for page in range(16):
        payload = json.loads(fetch(base+('&page='+str(page) if page else '')))
        meta, records = payload['pageInfo'], payload['content']
        if total is None:
            total = meta['numEntries']
        if (meta['page'] != page or meta['numEntries'] != total or
                not isinstance(records, list) or len(records) != min(100, total-100*page)):
            raise ValueError('incomplete WTA listing')
        for event in records:
            title = event.get('title')
            group = event.get('tournamentGroup') or {}
            if not title or OMIT.search(' '.join((title, group.get('name') or '', event.get('status') or ''))):
                continue
            if not event.get('startDate') or not event.get('endDate'):
                continue
            start, end = (date.fromisoformat(event[k]) for k in ('startDate', 'endDate'))
            if start.year != year:
                # Year-filtered pages may also contain events crossing January.
                if end.year == year and start.year == year-1:
                    continue
                raise ValueError('wrong WTA year')
            events.append(item('TN', start, end, title, event.get('country'), base))
        if (page+1)*100 >= total:
            return events
    raise ValueError('WTA calendar too large')


def bwf(year, fetch):
    """Join the summary and details by BWF event ID, never by position."""
    base = source('BD', year)
    html = fetch(base).decode('utf-8')
    if not re.search(r'<title>\s*Calendar\s*\|\s*'+str(year)+r'\s+TOURNAMENTS', html, re.I):
        raise ValueError('wrong BWF year')
    countries = {}
    for row in re.findall(r'<tr\b[^>]*>.*?</tr>', html, re.S | re.I):
        target = re.search(r'data-target="#(\d+)"', row)
        if not target:
            continue
        code = re.search(r'class="country_code">\s*([A-Z]{3})?\s*</div>', row)
        if not code or target[1] in countries:
            raise ValueError('ambiguous BWF country')
        countries[target[1]] = code[1] or ''
    events = []
    for uid, detail in re.findall(r'<tr class="tr-tournament-detail" id="(\d+)">(.*?)</tr>', html, re.S):
        country = countries.pop(uid)
        title = re.search(r'<h2 class="fw700">([^<]+)</h2>', detail)
        if not title or OMIT.search(title[1]):
            continue
        dates = re.search(r'<p class="text-description">\s*(\d{1,2})\s*([A-Z]+)?\s*[-–]\s*'
                          r'(\d{1,2})\s+([A-Z]+)\s*</p>', detail)
        if not dates:
            continue
        first = MONTHS.index(dates[2] or dates[4])+1
        last = MONTHS.index(dates[4])+1
        start = date(year, first, int(dates[1]))
        end = date(year+int(first == 12 and last == 1), last, int(dates[3]))
        events.append(item('BD', start, end, title[1], country, base+'#'+uid))
    if countries:
        raise ValueError('truncated BWF listing')
    return events


def updated(code, old, today, fetch):
    provider = PROVIDERS[code]
    out = list(old)
    # Replace complete annual snapshots independently. Preserve historical
    # records, unrelated sources and any season that fails validation.
    for year in (today.year, today.year+1):
        try:
            observed = (wta if code == 'TN' else bwf)(year, fetch)
            incoming = [v for v in observed if v['end'] >= today.isoformat()]
            prior = [v for v in out if v['provider'] == provider and v['date'][:4] == str(year)
                     and v['end'] >= today.isoformat()]
            keys = [(v['date'], v['league'], v['country']) for v in incoming]
            if (not incoming or len(keys) != len(set(keys)) or
                    len(incoming)*5 < len(prior)*4):
                continue
            if incoming == prior:
                continue
            out = [r for r in out if r not in prior] + incoming
        except (HTTPError, OSError, TimeoutError) as error:
            # Do not make another call to a failing or rate-limited host.
            print('::warning::Retaining racket calendar', provider, year, type(error).__name__)
            break
        except (ValueError, TypeError, AttributeError, KeyError, IndexError) as error:
            print('::warning::Retaining racket calendar', provider, year, type(error).__name__)
    if out == old:
        return old
    return sorted(out, key=lambda row: row['date'])


def lane(code, old, today, policy):
    host = urlsplit(source(code, today.year)).hostname
    if policy.get(host, {}).get('retryAfter', 0) > time.time():
        return old
    deadline = time.monotonic()+45
    last = 0
    def fetch(url):
        nonlocal last
        time.sleep(max(0.0, last+0.65-time.monotonic()))
        if time.monotonic() > deadline:
            raise TimeoutError('calendar deadline')
        result = get(url)
        last = time.monotonic()
        return result
    return updated(code, old, today, fetch)


def refresh(read_committed):
    now = datetime.now(timezone.utc)
    if now.weekday() != 0 or now.hour != 1:
        return {}
    try:
        previous = json.loads(read_committed(PATH))
    except FileNotFoundError:
        previous = {'TN': [], 'BD': []}
    if not isinstance(previous, dict) or not all(isinstance(previous.get(k), list) for k in PROVIDERS):
        raise ValueError('unexpected calendar schema')
    policy_file = ROOT/'data/sports-source-backoff.json'
    policy = json.loads(policy_file.read_bytes()) if policy_file.exists() else {}
    today = now.astimezone(TH).date()
    current = dict(previous)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {k: pool.submit(lane, k, previous[k], today, policy) for k in PROVIDERS}
        for k, job in jobs.items():
            try:
                current[k] = job.result()
            except Exception as error:
                print('::warning::Retaining racket calendar', PROVIDERS[k], type(error).__name__)
    if current == previous:
        return {}
    return {PATH: json.dumps(current, ensure_ascii=False, separators=(',', ':')).encode()}
