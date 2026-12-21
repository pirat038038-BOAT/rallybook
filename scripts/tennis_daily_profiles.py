"""Project only routable, retained profiles into the existing Tennis Daily response."""
from collections import defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
import re
import unicodedata
from urllib.parse import parse_qs, urlsplit

PLAYER = re.compile(r'https://www\.tennisexplorer\.com/player/([a-z0-9-]+)/')
TOURS = ('men', 'women')


@lru_cache(maxsize=50000)
def name_key(value):
    # Keep in sync with supplementNameKey. Accept changes in family name order,
    # never a subset of the tokens or an expansion of initials.
    text = ''.join(c for c in unicodedata.normalize('NFD', value or '')
                   if not unicodedata.category(c).startswith('M'))
    words = re.findall(r'[^\W_]+', text.lower().replace("'", '').replace('’', ''))
    if not 2 <= len(words) <= 8 or any(len(w) < 2 or not w.isalpha() for w in words):
        return ''
    return min(' '.join(words[i:] + words[:i]) for i in range(len(words)))


def read(path):
    with gzip.open(path, 'rt', encoding='utf8') as stream:
        return json.load(stream)


def build(public, today):
    tours, names, weeks = defaultdict(set), defaultdict(set), {}
    saved = set()
    wanted = set()
    # Primary records already have source IDs. Send name keys only for names
    # seen on supplemental boards, including the next day's snapshot.
    for folder in ('moviodds-daily', 'live-tennis-daily'):
        for path in (public / folder / 'tennis').glob('????-??-??.json.gz'):
            for row in read(path).get('matches', []):
                for side in ('a', 'b'):
                    for member in (row.get(side) or '').split('/'):
                        wanted.add(name_key(member))
    wanted.discard('')

    def add(url, player, tour, week=None):
        match = PLAYER.fullmatch(url or '')
        if not match or player.get('url', url) != url or not player.get('name'):
            return
        slug = match[1]
        if week:
            weeks[slug] = max(week, weeks.get(slug, ''))
        else:
            saved.add(slug)
        if tour in TOURS:
            tours[slug].add(tour)
        # A birth year disambiguates a stored namesake. Count it as a
        # collision even if the provider omits the year.
        key = name_key(re.sub(r'\s*\(\d{4}\)$', '', player['name']))
        if key in wanted:
            names[key].add(slug)

    # Match the stores and exact URL lookup in players-directory.js.
    for tour in TOURS:
        for p in read(public / f'singles-data/{tour}.json.gz')['players']:
            add(p.get('url'), p, tour)
    for url, p in read(public / 'ranking-bios.json.gz').items():
        add(url, p, p.get('tour'))
    for folder in ('doubles-data', 'careers'):
        for p in read(public / folder / 'index.json.gz')['players'].values():
            add(p.get('url'), p, p.get('gender') or (p.get('native') or {}).get('gender'))

    # Only complete dated archives are valid fallback profile pages. Never
    # project a previous rank onto this week's fixture.
    ranking = public / 'daily/rankings'
    for tour in TOURS:
        for draw in ('singles', 'doubles'):
            for path in sorted(ranking.glob(f'????-??-??-{tour}-{draw}.json.gz'), reverse=True):
                week = path.name[:10]
                if week > today:
                    continue
                doc = read(path)
                source = doc.get('source', '')
                if (doc.get('complete') is True and doc.get('date') == week
                        and doc.get('gender') == tour and doc.get('discipline') == draw
                        and source.startswith('https://www.tennisexplorer.com/ranking/')
                        and parse_qs(urlsplit(source).query).get('date') == [week]):
                    for url, p in doc['players'].items():
                        add(url, p, tour, week)

    # Unknown tours still support a direct source ID. A conflicting tour
    # cannot be resolved by taking the first store's answer.
    by_id = {slug: next(iter(tours[slug]), '') if len(tours[slug]) <= 1 else None
             for slug in sorted(saved | weeks.keys())}
    by_name = {key: next(iter(ids)) if len(ids) == 1 else None for key, ids in names.items()}
    result = dict(byId=by_id, byName=by_name,
                  weeks={k: v for k, v in weeks.items() if k not in saved})
    result['version'] = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return result
