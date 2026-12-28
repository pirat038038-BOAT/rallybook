"""Link already-published extended research into the season archive offline.

Only named participants and a result with a publisher URL are accepted. These
snapshots have local calendar dates, not verified start times. Keep edition
years (in particular Tokyo 2020) separate from those dates.
"""
from collections import defaultdict
from datetime import date
from pathlib import Path
import gzip
import json
import re
import runpy
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
EXTRA = runpy.run_path(str(ROOT / 'scripts/seasons-extra.py'))
# All extended beach events are already covered by the federation archive.
# Do not try to deduplicate federation abbreviations against full pair names.
CODES = {**EXTRA['CODES'], 'TT': 'tabletennis'}
CODES.pop('MMA')
SOURCES = {
    'CH': 'https://lichess.org/broadcast/',
    'CR': 'https://cricsheet.org/downloads/',
}
WIKI = 'https://en.wikipedia.org/w/index.php?oldid='
UNKNOWN = re.compile(r'(?:unknown|tbd|tba|bye|n/a|\?+|ID [0-9a-f]{8,})', re.I)


def token(name):
    return ''.join(c for c in unicodedata.normalize('NFKD', name.casefold()) if c.isalnum())


def pair(a, b):
    return tuple(sorted((token(a), token(b))))


def result(code, m):
    outcome = {'w':'a', 'l':'b', 'd':'draw'}.get(m.get('outcome'))
    if code == 'BOX':
        # Olympic boxing only. The published values are judges' votes, not
        # round-by-round punch counts. Check both the panel and the verdict.
        vote = re.search(r'คะแนนกรรมการ ([0-5])–([0-5])$', m.get('detail',''))
        if not vote:
            return
        x, y = map(int, vote.groups())
        if x+y != 5 or outcome != ('a' if x > y else 'b'):
            return
        return dict(winner=outcome, score=f'{x} - {y}', stage=m['method']+' · คะแนนกรรมการ')
    if code == 'MT':
        # A result without judges' votes still has a verified W/L/D.
        if outcome:
            return dict(winner=outcome, **({'stage':m['method']} if m.get('method') else {}))
        return
    pts = m.get('score')
    if not isinstance(pts, list) or len(pts) != 2:
        return
    x, y = pts
    if code == 'CH':
        if (x,y) not in ((1,0),(0,1),(.5,.5)):
            return
    elif not all(type(v) is int and 0 <= v <= 1000 for v in pts):
        return
    if code in ('SN','TT') and x == y:
        return
    if code == 'CR':
        # Chase targets may be adjusted. Only use Cricsheet's actual outcome.
        if not outcome:
            return
        winner = outcome
    else:
        winner = 'a' if x > y else 'b' if y > x else 'draw'
    return dict(winner=winner, score=f'{x} - {y}')


def label(code, m):
    league = m['league'].strip()
    season = str(m['season'])
    gender = m['gender'].capitalize()
    country, kind, basis = 'World', 'Tournament', 'source'
    if code == 'CH':
        league, edition = EXTRA['_title'](league, int(m['date'][:4]))
        if edition:
            season = edition
        else:
            basis = 'year'
    elif code == 'HB' and league.startswith('European '):
        country = 'Europe'
    elif code == 'RG':
        kind = 'Rugby Union'
        if league == "Women's Six Nations":
            league = 'Six Nations Women'
        if 'Six Nations' in league:
            country = 'Europe'
    elif code == 'FS' and league.startswith('AFC '):
        country = 'Asia'
        league = {'AFC Futsal Championship':'AFC Asian Cup Futsal',
                  'AFC Futsal Asian Cup':'AFC Asian Cup Futsal',
                  "AFC Women's Futsal Championship":"AFC Women's Futsal Asian Cup"}.get(league, league)
    elif code == 'MT':
        basis = 'year'
    elif code == 'BOX':
        league, country = 'Olympic Boxing · '+m['category'], 'France'
    elif code == 'TT':
        league += ' · '+m['discipline'].capitalize()
    elif code == 'CR':
        # A tour can contain both formats in the same season.
        kind = m['category']
    return dict(league=league,country=country,kind=kind,gender=gender,season=season,basis=basis)


def supplement(code, meta, records, api):
    if code not in CODES:
        return 0
    path = ROOT / 'dist/research-data' / ('extended-'+CODES[code]+'.json.gz')
    if not path.is_file():
        return 0
    with gzip.open(path) as f:
        doc = json.load(f)
    if doc['sport'] != CODES[code]:
        raise ValueError('Unexpected extended archive '+code)
    existing = defaultdict(dict)
    seasons = {}
    ids, days, occupied = set(), set(), set()
    for uid, info in meta.items():
        div = info['division']
        existing[info['league'],info['gender']][div] = info
        seasons[div, info['season']] = uid
        for row in records[uid]:
            ids.add(row['id'])
            day = date.fromisoformat(row['date']).toordinal()
            days.add(day)
            occupied.add((day, pair(row['a'],row['b'])))
    cutoff = min(days, default=10**8)
    count = 0
    seen = set()
    for m in doc['rows']:
        source = m.get('source')
        if not api['series']['safe'](source) or not source.startswith(SOURCES.get(code,WIKI)):
            continue
        if not all(m.get(k) for k in ('a','b','id','league','season','date','provider','gender')):
            continue
        if m.get('start') or m.get('time') or m['id'] in ids:
            continue
        if not re.fullmatch(r'(?:19|20)\d\d(?:/\d\d)?', str(m['season'])):
            continue
        a,b = m['a'].strip(), m['b'].strip()
        sides = pair(a,b)
        if not sides[0] or sides[0] == sides[1] or UNKNOWN.fullmatch(a) or UNKNOWN.fullmatch(b):
            continue
        day = date.fromisoformat(m['date']).toordinal()
        if code in ('CH','SN') and day >= cutoff-1:
            continue
        if code == 'MT' and re.search(r'\bone\b|inner circle', m['league'], re.I):
            continue
        if any((d,sides) in occupied for d in (day-1,day,day+1)):
            continue
        # Multiple games of blitz can involve the same two players on the
        # same day. Lichess supplies a permanent URL for each distinct game.
        fixture = source if code == 'CH' else (day,sides,m['gender'])
        if fixture in seen:
            continue
        value = result(code,m)
        if not value:
            continue
        comp = label(code,m)
        league,gender,season = comp['league'],comp['gender'],comp['season']
        matches = existing.get((league,gender))
        if (code,league) in (('FS','AFC Asian Cup Futsal'),('RG','Six Nations'),('RG','Rugby World Cup')):
            matches = existing.get((league,'Unknown')) or matches
        if matches and len(matches)==1 and code in ('HB','RG','FS','SN'):
            original = next(iter(matches.values()))
            div = original['division']
            uid = seasons.get((div,season)) or api['key'](div,comp['basis'],season,season)
            info = dict(original,id=uid,season=season,basis=comp['basis'],ref='')
        else:
            extra = comp['kind'] if code in ('RG','CR') else ''
            comp['competitionId'] = EXTRA['_competition'](code,comp['country'],league,extra)
            info = api['identity'](comp,code)
            uid = info['id']
        mid = m['id'] if code == 'CR' else 'research-'+api['key'](code,m['id'])
        if mid in ids:
            continue
        row = dict(id=mid,date=m['date'],dateBasis='source',a=a,b=b,status='completed',
                   provider=m['provider'],source=source,imported=True,**value)
        if code=='CH':api['series']['add_chess'](row,m)
        if m.get('round'):
            row['round'] = str(m['round'])
        if code == 'BOX' and m.get('level'):
            row['round'] = m['level']
        if code == 'CR' and m.get('method'):
            row['stage'] = m['method']
        meta.setdefault(uid,dict(info,imported=True))
        records.setdefault(uid,[]).append(row)
        ids.add(mid)
        seen.add(fixture)
        count += 1
    return count
