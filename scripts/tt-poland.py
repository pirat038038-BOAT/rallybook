"""Polska Superliga rankings. TT Elite Series is a separate competition.
The publisher's cache date is an observation date, never a release date.
"""
import gzip, html, json, re, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
FILE = 'data/tt-positions/poland.json.gz'
SOURCES = {'players': 'https://superliga.com.pl/ranking-zawodnikow/',
           'teams': 'https://superliga.com.pl/tabela/'}
ZONE = ZoneInfo('Europe/Warsaw')


def _get(url):
    req = Request(url, headers={'User-Agent':'Rallybook/1.0 (+https://rallybook-sports.pirat038038.workers.dev/)'})
    with urlopen(req, timeout=9) as res:
        raw = res.read(1_000_001)
        if res.url != url or len(raw) > 1_000_000:
            raise ValueError('Unexpected source')
        return raw.decode()


def _parse(kind, src):
    served = re.search(r'Served from: superliga\.com\.pl @ (20\d\d-\d\d-\d\d \d\d:\d\d:\d\d)', src)
    if not served or '</html>' not in src or 'Polska Superliga Tenisa Stołowego' not in src:
        raise ValueError('Missing snapshot metadata')
    stamp = datetime.fromisoformat(served[1]).replace(tzinfo=ZONE)
    if stamp > datetime.now(ZONE) + timedelta(minutes=10):
        raise ValueError('Future source timestamp')
    parts = re.findall(r'(?is)<tr\b[^>]*>(.*?)</tr>', re.sub(r'(?s)<!--.*?-->', '', src))
    players = kind == 'players'
    if ('Ranking zawodników' if players else 'Runda') not in parts[0]:
        raise ValueError('Wrong ranking type')
    records = []
    for part in parts[1:]:
        cols = [' '.join(html.unescape(re.sub(r'(?s)<[^>]+>', ' ', c)).split())
                for c in re.findall(r'(?is)<td\b[^>]*>(.*?)</td>', part)]
        if (len(cols) != 7 or cols[0] != f'{len(records)+1}.' or not cols[1]
                or ('/zawodnik/?' if players else '/druzyna/?') not in part):
            raise ValueError('Unexpected ranking layout')
        if int(cols[2]) <= 0:
            raise ValueError('Unranked participant')
        records.append([int(cols[0][:-1]), cols[1]])
    if len(records) < (15 if players else 8) or len(set(row[1] for row in records)) != len(records):
        raise ValueError('Incomplete or ambiguous standings')
    return dict(source=SOURCES[kind], date=stamp.date().isoformat(), observedAt=stamp.isoformat(),
                retrievedAt=datetime.now(timezone.utc).isoformat(), dateBasis='page-cache', rows=records)


def refresh(read_committed):
    try:
        raw = read_committed(FILE)
    except (FileNotFoundError, KeyError):
        raw = None
    docs = json.loads(gzip.decompress(raw)) if raw else {}
    today = str(datetime.now(timezone.utc).date())
    if docs.get('checked') == today:
        return {}
    for kind, url in SOURCES.items():
        try:
            doc = _parse(kind, _get(url))
            old = docs.get(kind, {})
            if doc['date'] < old.get('date', '') or len(doc['rows']) < .8 * len(old.get('rows', [])):
                raise ValueError('Ranking regression')
            docs[kind] = doc
        except Exception as exc:
            print('::warning::Retained Polska Superliga', kind, type(exc).__name__, str(exc)[:70])
    docs['checked'] = today
    return {FILE:gzip.compress(json.dumps(docs, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0)}


def _key(name):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', name.casefold().replace('ł', 'l'))
                            if not unicodedata.combining(c)).split())


def resolver(public, code):
    path = ROOT / FILE
    if code != 'TT' or not path.is_file():
        return lambda r, side: None
    docs = json.loads(gzip.decompress(path.read_bytes()))
    idx = {}
    for kind in SOURCES:
        doc = docs.get(kind, {})
        if doc.get('date', '') < str(datetime.now(ZONE).date() - timedelta(days=7)):
            continue
        for rank, name in doc['rows']:
            forms = {_key(name)}
            if kind == 'players' and len(name.split()) == 2:
                forms.add(_key(' '.join(name.split()[::-1])))
            for token in forms:
                k = (kind, token)
                idx[k] = rank if k not in idx else None

    def resolve(r, side):
        league = r.get('league') or r.get('competition')
        reference = league == 'TT Elite Series'
        if r.get('country') != 'Poland' or league not in ('TT Elite Series', 'Polska Superliga', 'Superliga'):
            return
        if r.get('gender') not in (None, '', 'men') or r.get('discipline') in ('doubles', 'mixed'):
            return
        kind = 'teams' if r.get('discipline') == 'teams' else 'players'
        if reference and kind == 'teams':
            return
        rank = idx.get((kind, _key(r.get(side) or '')))
        if rank:
            doc = docs[kind]
            return [rank, 'reference' if reference else 'source', 'Polska Superliga', doc['date'],
                    'Polska Superliga · ตรวจเมื่อ', '', None, None, None, doc['source']]
    return resolve
