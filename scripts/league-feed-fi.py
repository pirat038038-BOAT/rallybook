"""Finland men's Korisliiga. Preserve Eurobasket's published overall order, including ties."""
from datetime import datetime, timedelta, timezone
import gzip
import html
import json
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
FILE = 'data/open-positions/fi.json.gz'
SOURCE = 'https://www.eurobasket.com/Finland/basketball-Korisliiga-Standings.aspx'
# Eurobasket club ID, name in the provider's team URL, exact alternate fixture labels.
# Unknown teams can still match their unshortened team URL name.
CLUBS = {
    '58615': ('Kipina-Aanekoski', 'Kipina Basket', 'Kipina'),
    '678': ('KTP-Basket-Kotka', 'KTP Kotka', 'KTP-Basket'),
    '1593': ('Salon-Vilpas', 'Salon Vilpas Vikings', 'Vilpas'),
    '1864': ('Joensuun-Kataja-Basket', 'Kataja', 'Joensuun Kataja', 'Kataja Basket'),
    '2912': ('Helsinki-Seagulls', 'Seagulls'),
    '1026': ('Korihait-Uusikaupunki', 'UU-Korihait Uusikaupunki', 'Korihait'),
    '3989': ('Karhubasket-Kauhajoki', 'Karhubasket', 'Kauhajoen Karhu'),
    '10242': ('Tapiolan-Honka', 'Honka'),
    '1642': ('Pyrinto-Tampere', 'Pyrinto Tampereen', 'Pyrinto', 'Tampereen Pyrinto'),
    '1022': ('Kouvot-Kouvola', 'Kouvot'),
    '20925': ('Lahti-Basketball', 'Lahti'),
    '12761': ('LoKoKo-Bisons-Loimaa', 'Lokoko Bisons', 'Bisons Loimaa', 'Bisons'),
}


def key(name):
    s = unicodedata.normalize('NFKD', name.casefold().replace('-', ' '))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).split())


def season_start(now):
    return now.year - int(now.month < 7)


def parse(raw, now):
    year = season_start(now)
    page = raw.decode('utf8', errors='replace')
    title = re.search(r'class="PageTitle"[^>]*>\s*Korisliiga Standings \((\d{4})-(\d{4})\)\s*</div>', page)
    if '<div class="menicon">Men</div>' not in page:
        raise ValueError('Expected active men’s table')
    if not title or title.groups() != (str(year), str(year + 1)):
        raise ValueError('Unexpected league or season')
    table = re.search(r'<div id="overall"[^>]*>\s*<table class="FullStandingTable">(.*?)</table>',
                      page[title.end():], re.S)
    if not table:
        raise ValueError('Missing overall standings')

    def clean(text):
        return html.unescape(re.sub(r'<[^>]+>', '', text)).strip()

    headers = re.findall(r'<th\b[^>]*>(.*?)</th>', table[1], re.S)
    if list(map(clean, headers[:5])) != ['#', 'Team', 'Games', 'Won', 'Lost']:
        raise ValueError('Unexpected columns')
    rows = {}
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table[1], re.S):
        cells = re.findall(r'<td\b[^>]*>(.*?)</td>', tr, re.S)
        if not cells:
            continue
        rank, name, played, wins, losses = map(clean, cells[:5])
        [(slug, pid)] = re.findall(r'href="https://basketball\.eurobasket\.com/team/([^/"]+)/(\d+)"', cells[1])
        if (pid in rows or not name or int(rank) != len(rows) + 1 or int(played) <= 0
                or min(int(wins), int(losses)) < 0 or int(wins) + int(losses) != int(played)):
            raise ValueError('Invalid team row')
        rows[pid] = dict(slug=slug, name=name, rank=int(rank), played=int(played),
                         wins=int(wins), losses=int(losses))
    if len(rows) != 12 or sum(r['wins'] - r['losses'] for r in rows.values()) != 0:
        raise ValueError('Incomplete overall standings')
    return dict(source=SOURCE, checkedAt=now.isoformat(timespec='seconds'), season=str(year), rows=rows)


def fetch():
    req = Request(SOURCE, headers={'User-Agent': 'Rallybook/1.0 (daily sports tables)'})
    with urlopen(req, timeout=18) as response:
        body = response.read(2_000_001)
        if response.url != SOURCE or len(body) > 2_000_000:
            raise ValueError('Unexpected response')
        return body


def refresh(read_committed):
    now = datetime.now(timezone.utc)
    try:
        old = json.loads(gzip.decompress(read_committed(FILE)))
        age = now - datetime.fromisoformat(old['checkedAt'])
        if timedelta() <= age < timedelta(hours=6):
            return {}
    except (KeyError, FileNotFoundError, OSError, ValueError, TypeError, EOFError):
        old = {}
    try:
        doc = parse(fetch(), now)
        if old.get('season') == doc['season']:
            for pid, prev in old['rows'].items():
                if doc['rows'][pid]['played'] < prev['played']:
                    raise ValueError('Regressed standings')
        return {FILE: gzip.compress(json.dumps(doc, separators=(',', ':')).encode(), mtime=0)}
    except Exception as exc:
        print('::warning::Retained Korisliiga standings', type(exc).__name__)
        return {}


def resolver(public, code):
    def empty(m, r, side):
        return None
    if code != 'BB' or not (ROOT / FILE).is_file():
        return empty
    doc = json.loads(gzip.decompress((ROOT / FILE).read_bytes()))
    now = datetime.now(timezone.utc)
    if doc['season'] != str(season_start(now)):
        return empty
    age = now - datetime.fromisoformat(doc['checkedAt'])
    if doc['source'] != SOURCE or not timedelta() <= age <= timedelta(days=3):
        return empty
    idx = {}
    for pid, row in doc['rows'].items():
        aliases = CLUBS.get(pid, ())
        if not aliases or key(aliases[0]) != key(row['slug']):
            aliases = (row['slug'],)
        for label in aliases:
            idx.setdefault(key(label), set()).add(pid)

    def position(m, r, side):
        if not m or m.get('country') != 'Finland' or m.get('league') != 'Korisliiga':
            return None
        if (m.get('kind') != 'League' or m.get('gender') != 'Men' or m.get('season') != doc['season']
                or r.get('league') != 'Korisliiga' or r.get('country', 'Finland') != 'Finland'
                or r.get('code', 'BB') != 'BB' or r.get('gender') not in (None, '', 'Men')
                or r.get('edition') != m.get('id') or r.get('division') != m.get('division')):
            return None
        matches = idx.get(key(r.get(side) or ''), ())
        if len(matches) != 1:
            return None
        pid, = matches
        return [doc['rows'][pid]['rank'], 'source', 'Korisliiga · Finland', doc['checkedAt'],
                'Eurobasket', m['season'], m['id'], m['division'], 'eurobasket-' + pid, SOURCE]
    return position
