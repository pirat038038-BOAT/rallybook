"""Full seasons for the nine validated EX feeds. No cutoff or odds requirement.

The collectors also store calendar years in their season fields. Distinguish
those from declared editions and from years inferred from a season schedule.
Dates and sides always come from the original fixture, never the standings.
"""
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import gzip
import json
import re
import runpy

_SERIES = runpy.run_path(str(Path(__file__).with_name('stage-series.py')))
CODES = _SERIES['EXTRA']
_instant = _SERIES['instant']
_state = _SERIES['state']
# Accept short editions (26/27), but do not interpret rankings, scorelines,
# team names like U19 or historical names like English 1895 Cup as years.
_SPAN = re.compile(r'(?<!\w)((?:19|20)?\d\d)\s*[/–—-]\s*((?:19|20)?\d\d)(?!\w)')
_YEAR = re.compile(r'(?<!\w)(?:19|20)\d\d(?!\w)')


def _label(first):
    return f'{first}/{(first+1)%100:02}'


def _span(match, year):
    a, b = match.groups()
    first = int(a)
    if len(a) == 2:
        first = year + (first-year+50) % 100 - 50
    if int(b) == (first+1) % (10**len(b)):
        return _label(first)


@lru_cache(maxsize=8192)
def _title(name, year):
    """Keep section names (Rapid, Blitz, Women, Open, etc.) separate."""
    for regex in (_SPAN, _YEAR):
        for match in regex.finditer(name):
            season = _span(match, year) if regex is _SPAN else match[0]
            if not season or abs(int(season[:4])-year) > 1:
                continue
            rest = name[:match.start()] + name[match.end():]
            rest = re.sub(r'\(\s*\)|\[\s*\]', '', rest)
            rest = ' '.join(rest.split()).strip(' /·|,-–—')
            if rest:
                return rest, season
    return name, None


def _key(m):
    return m['provider'], m['competition'], m.get('country'), str(m.get('season') or '')


def _catalog(doc):
    # A single-season page can cross January. Use that page's actual years,
    # never the range of every event with the same name across all seasons.
    years = defaultdict(set)
    tables = defaultdict(list)
    for m in doc['matches']:
        if m['provider'] in ('RugbyPass', 'Futsal Ekstraklasa', 'Snooker.org') or (
                m['provider'] == 'AiScore' and '/tournament' in m['source']):
            years[_key(m)].add(int(m['date'][:4]))
    for t in doc.get('tables', ()):
        if t.get('provider') != 'Scores24':
            continue
        ids = {str(r['id']) for g in t['groups'] for r in g['rows'] if r.get('id')}
        tables[t['competition'], t.get('country')].append((t, ids))
    return years, tables


def _season(m, edition, catalog):
    year = int(m['date'][:4])
    provider, title, country, raw = _key(m)
    years, tables = catalog
    label = str(m.get('seasonLabel') or raw).strip()
    pair = _SPAN.fullmatch(label)
    if pair and _span(pair, year):
        return _span(pair, year), 'source'
    if edition:
        return edition, 'source'
    if _YEAR.fullmatch(label):
        if provider in ('Cricsheet', 'UEFA', 'FIDE', 'Rugby League Project') or (
                provider == 'Wikipedia' and m['id'].startswith('wiki-hb-')) or m.get('seasonLabel'):
            return label, 'source'
        if provider in ('Snooker.org', 'Futsal Ekstraklasa'):
            return _label(int(label)), 'catalog'
        if provider == 'RugbyPass' or (provider == 'AiScore' and '/tournament' in m['source']):
            days = years[_key(m)]
            if len(days) == 2 and max(days) == min(days)+1:
                return _label(min(days)), 'catalog'
            return label, 'catalog' if provider == 'RugbyPass' else 'source'
    if provider == 'Scores24':
        # Coverage gaps in the Polish calendar and pro snooker are filled
        # from the daily archive. Require the matching catalog edition.
        for owner, boundary in (('Snooker.org', 6), ('Futsal Ekstraklasa', 7)):
            first = year - int(int(m['date'][5:7]) < boundary)
            if ((owner, title, country, str(first)) in years or
                    (owner == 'Snooker.org' and (owner, title+' Qual', country, str(first)) in years)):
                return _label(first), 'catalog'
        for t, ids in tables.get((title, country), ()):
            match = _SPAN.fullmatch(str(t.get('season', '')))
            season = _span(match, year) if match else None
            if (season and int(season[:4]) == year-int(int(m['date'][5:7]) < 7)
                    and str(m.get('aId')) in ids and str(m.get('bId')) in ids
                    and m.get('leagueSlug') and '/l-'+m['leagueSlug']+'/' in t['source']):
                return season, 'catalog'
    return str(year), 'year'


@lru_cache(maxsize=8192)
def _competition(code, country, title, division):
    # A provider's own tournament id is not available on all historical
    # packets. Key the same title consistently across archives and providers.
    key = '\x1f'.join((code, country, title, division)).casefold()
    return code + '-' + sha256(key.encode()).hexdigest()[:20]


def _offer(m, now):
    order = (('close','archive','pre','open','live') if m['status'] == 'completed'
             else ('live','pre','open','archive','close'))
    offers = []
    for q in m.get('quotes', ()):
        if q.get('market') not in ('ha', '1x2') or q.get('phase') not in order:
            continue
        observed = _instant(q.get('checkedAt'))
        tick = _instant(q.get('at') or q.get('tickAt')) or observed
        if observed and tick <= observed <= now:
            offers.append((order.index(q['phase']), -tick.timestamp(), q))
    if offers:
        return min(offers, key=lambda item: item[:2])[2]


def records(public: Path, code: str, now: datetime):
    """Yield every archived match once, including unpriced and cancelled ones."""
    if code not in CODES or now.utcoffset() is None:
        raise ValueError('Expected supplementary sport and timezone-aware clock')
    with gzip.open(public / 'center-feeds' / ('EX-'+CODES[code]+'.json.gz')) as stream:
        doc = json.load(stream)
    if doc['sport'] != CODES[code]:
        raise ValueError('Wrong season archive for '+code)
    catalog = _catalog(doc)
    for m in doc['matches']:
        day = m['date']
        league, edition = _title(m['competition'], int(day[:4]))
        season, basis = _season(m, edition, catalog)
        # The season stage runs series.compact on this reduced row. Avoid
        # copying lineups, price history and player detail into the index.
        out = {k: m[k] for k in ('id','date','a','b','country','source','provider','status',
                                  'start','timeBasis','venue','referee','stage') if m.get(k)}
        division = (m.get('division') or '') if code == 'RG' else ''
        out.update(league=league, season=season, basis=basis, matchCheckedAt=m['checkedAt'],
                   competitionId=_competition(code, m.get('country') or '', league, division),
                   gender=(m.get('gender') or 'Unknown').capitalize(),
                   kind=m.get('kind') or division or 'Unknown',
                   url='/sports-center.html?'+urlencode(dict(sport=code, day=day, game=m['id'])))
        if m.get('homeAwayVerified'):out['court']='home'
        if code == 'CH':_SERIES['add_chess'](out,m)
        else:
            for side in ('aId','bId'):
                v=m.get(side)
                if isinstance(v,(int,str)) and v and len(str(v))<=150:out[side]=str(v)
        if code == 'CH' and m.get('start'):
            out['timeBasis'] = 'round'
        if m.get('round'):
            out['round'] = str(m['round'])
        if m['status'] != 'cancelled':
            out['status'] = _state(out, now)
            if out['status'] == 'completed' and m.get('winner') in ('a','draw','b'):
                out['winner'] = m['winner']
            if (out['status'] in ('completed', 'live') and m.get('score') and
                    all(type(v) in (float, int, str) for v in m['score'])):
                out['score'] = ' - '.join(map(str, m['score']))
            offer = _offer(m, now) if m.get('quotes') else None
            if offer:
                out['matchProvider'] = m['provider']
                out.update({k: offer[k] for k in ('prices','book','provider','phase','at','tickAt',
                                                  'checkedAt','source') if offer.get(k)})
        yield out
