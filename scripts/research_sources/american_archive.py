"""Project completed games from the existing center archives and public schedules.

python scripts/research_sources/american_archive.py --cache /tmp/rallybook-us --download
Omit --download for offline rebuilds. No key is required. Snapshot prices are
kept separate from time-stamped quotes in deep-*. Only two-sided decimal prices,
scores, and competition metadata are published. Historical open / close fields
are provider labels, never inferred observation times.
"""
import argparse
import ast
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2] / 'dist'
OUT = ROOT / 'research-data'
BANGKOK = dt.timezone(dt.timedelta(hours=7))
SD = 'https://github.com/sportsdataverse/sportsdataverse-data/releases/'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/'
COVERAGE = {
    'basketball': ('nba', 'wnba'),
    'americanfootball': ('AF-history', 'AF', 'AF-global'),
    'baseball': ('BS', 'BS-minors', 'BS-global'),
    'hockey': ('IH', 'IH-intl', 'IH-global'),
}
SEASONS = range(2023, 2027)
# Each provider is independent. Never append untimed archive odds to a live feed.
FEEDS = {
    'nba': ('SportsDataverse · NBA', SD+'tag/espn_nba_schedules'),
    'wnba': ('SportsDataverse · WNBA', SD+'tag/espn_wnba_schedules'),
    'AF-history': ('nflverse · NFL archive', 'https://github.com/nflverse/nflverse-data/releases/tag/schedules'),
    'AF': ('ESPN · NFL archive', 'https://www.espn.com/nfl/scoreboard'),
    'AF-global': ('ESPN · Gridiron archive', 'https://www.espn.com/college-football/scoreboard'),
    'BS': ('ESPN · MLB archive', 'https://www.espn.com/mlb/scoreboard'),
    'BS-minors': ('MLB Stats · International & Minors', 'https://www.milb.com/scores'),
    'BS-global': ('ESPN · Baseball archive', 'https://www.espn.com/college-baseball/scoreboard'),
    'IH': ('ESPN · NHL archive', 'https://www.espn.com/nhl/scoreboard'),
    'IH-intl': ('AiScore · Hockey archive', 'https://www.aiscore.com/ice-hockey'),
    'IH-global': ('ESPN · Ice hockey archive', 'https://www.espn.com/college-sports/hockey/scoreboard'),
}
MARKETS = (('ml', None, 0, 2), ('ah', 3, 4, 5), ('ou', 8, 6, 7))
LEAGUES = {'nba': 'nba', 'wnba': 'wnba', 'BS': 'mlb', 'IH': 'nhl'}


def note(code):
    if code == 'AF-history':
        return ('Lee Sharpe & nflverse · CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/ '
                'แปลงราคาสหรัฐเป็นทศนิยม ไม่ระบุเจ้ามือหรือเวลาราคา '
                'ควอเตอร์เฉพาะนัดที่จับคู่กับคลัง nflverse รายเพลย์ได้')
    if code == 'BS-minors':
        return 'MLB Stats API · ใช้เฉพาะผลจบที่มีรหัสทีมและเวลาแข่ง ตรวจอินนิงรวมกับผลจบ ไม่มีราคา'
    if code == 'IH-intl':
        return 'AiScore · ข้อมูลฮอกกี้นานาชาติจากคลังศูนย์กีฬา เฉพาะผลที่ตรวจได้ ไม่มีราคา'
    base = (('Data: SportsDataverse (sportsdataverse.org), CC BY 4.0 · '
             'https://creativecommons.org/licenses/by/4.0/ · ตาราง ESPN ปีสิ้นฤดูกาล 2023–26 '
             'ใบอนุญาตของผู้รวบรวมไม่ครอบคลุมราคาและสิทธิ์ต้นทาง · ')
            if code in ('nba', 'wnba') else 'ESPN · ผลจบจากคลังศูนย์กีฬา · ')
    if code == 'BS':
        base += ('อินนิงเพิ่มจาก Retrosheet ปี 2025 เฉพาะคู่ตรงวันและสกอร์ตรงกัน · '
                 'The information used here was obtained free of charge from and is copyrighted by Retrosheet. '
                 'Interested parties may contact Retrosheet at "www.retrosheet.org". ')
    return base + ('ราคาเปิดและปิดเฉพาะที่ระบุใน ESPN ไม่มีเวลาเก็บราคา '
                   'ตัวอย่างปี 2025–26 เน้นรอบหลังฤดูกาลปกติ ราคาอาจมีเพียงบางนัด')


def instant(value):
    t = dt.datetime.fromisoformat(value)
    if not t.tzinfo:
        raise ValueError('Unzoned date')
    return t.astimezone(dt.timezone.utc)


def integer(s):
    return int(s) if type(s) in (str, int) and re.fullmatch(r'[0-9]{1,3}', str(s)) else None


def valid_pair(v):
    return isinstance(v, list) and len(v) == 2 and all(type(n) is int and 0 <= n < 1000 for n in v)


def periods(parts, score, sport):
    minimum = {'basketball':4, 'hockey':3, 'baseball':5, 'americanfootball':4}[sport]
    if (not isinstance(parts, list) or not minimum <= len(parts) <= 40 or
            not all(valid_pair(p) for p in parts) or list(map(sum, zip(*parts))) != score):
        return []
    # Beyond the scheduled length, an additional period requires a tied score.
    regulation = 9 if sport == 'baseball' else minimum
    if len(parts) > regulation:
        if any(sum(p[0]-p[1] for p in parts[:i]) != 0 for i in range(regulation, len(parts))):
            return []
    return parts


def decimal(us):
    if us in ('EVEN', 'EV', 'EVENS'):
        return 2.0
    if not re.fullmatch(r'[+-]?[0-9]{3,5}', str(us)) or abs(int(us)) < 100:
        return None
    n = int(us)
    return round(1 + (n/100 if n > 0 else -100/n), 5)


def market(m, book, phase, x, y, line=None):
    if (not book or not all(type(v) in (float, int) and math.isfinite(v) and 1 < v <= 1001 for v in (x,y)) or
            (m != 'ml' and (type(line) not in (int,float) or not math.isfinite(line)
                            or not float(line*4).is_integer() or abs(line) > 500 or m == 'ou' and line <= 0))):
        return None
    return dict(market=m, period='ft', unit=None, line=line, prices=[x,y], phase=phase, book=book, at=None)


def book_name(name):
    if not isinstance(name, str) or not re.fullmatch(r'[\w .-]{2,48}', name):
        return ''
    return 'DraftKings' if name in ('DK','Draft Kings') else name


def center_odds(sheets, nfl=False):
    if not isinstance(sheets, list) or len(sheets) != 2:
        return []
    quotes = []
    for index, sheet in enumerate(sheets):
        if not isinstance(sheet, dict):
            continue
        for book, v in sheet.items():
            if not isinstance(v, list) or len(v) != 9 or v[1] is not None:
                continue
            if nfl and (index or book != 'nflverse'):
                continue
            phase = 'archiveSnapshot' if nfl else ('archiveOpen','archiveClose')[index]
            for m, k, a, b in MARKETS:
                q = market(m, book_name(book), phase, v[a], v[b], None if k is None else v[k])
                if q:
                    quotes.append(q)
    return quotes


def event_odds(sheets, ids):
    # Preserve the market, the bookmaker and the named open/close leg together.
    out = []
    if not isinstance(sheets, list):
        return out
    for obj in sheets:
        if not isinstance(obj, dict):
            continue
        if any(str((obj.get(k+'TeamOdds') or {}).get('teamId')) != team
               for k,team in zip(('home','away'), ids)):
            continue
        name = book_name(obj.get('provider',{}).get('name'))
        for m, section, one, two in (('ml','moneyline','home','away'),
                                     ('ah','pointSpread','home','away'),('ou','total','over','under')):
            sides = obj.get(section) or {}
            for phase in ('open', 'close'):
                a, b = [(sides.get(side) or {}).get(phase) or {} for side in (one,two)]
                line = None
                if m != 'ml':
                    first, second = str(a.get('line')), str(b.get('line'))
                    labels = ('o','u') if m == 'ou' else ('','')
                    if not all(re.fullmatch(prefix+r'[+-]?[0-9]{1,3}(?:\.[0-9]{1,2})?', s)
                               for prefix,s in zip(labels, [first,second])):
                        continue
                    line, other = float(first.removeprefix(labels[0])), float(second.removeprefix(labels[1]))
                    if line != (other if m == 'ou' else -other):
                        continue
                q = market(m, name, 'archive'+phase.title(), decimal(a.get('odds')), decimal(b.get('odds')), line)
                if q:
                    out.append(q)
    keys = Counter((q['market'], q['phase'], q['book']) for q in out)
    return [q for q in out if keys[q['market'],q['phase'],q['book']] == 1]


def apply_summary(row, data, sport, slug):
    header = data.get('header') or {}
    mid = row['id'].split('-')[-1]
    if (header.get('id') != mid or (header.get('league') or {}).get('slug') != slug or
            len(header.get('competitions', [])) != 1):
        return False
    game, = header['competitions']
    if (game.get('id') != mid or instant(game['date']) != instant(row['start']) or
            game.get('status',{}).get('type',{}).get('completed') is not True or
            len(game.get('competitors',[])) != 2):
        return False
    sides = {x['homeAway']:x for x in game['competitors']}
    order = [sides['home'],sides['away']]
    ids = [row[k].split('|')[-1] for k in ('ak','bk')]
    if ([str(s['id']) for s in order] != ids or [integer(s['score']) for s in order] != row['score']):
        return False
    if game.get('neutralSite') is True:
        row['home'] = 'neutral'
    lines = [[integer(x.get('displayValue')) for x in s.get('linescores',[])] for s in order]
    # Ignore a missing half-inning instead of converting "X" to a played zero.
    if len(lines[0]) == len(lines[1]):
        candidate = periods([list(x) for x in zip(*lines)], row['score'], sport)
        if candidate:
            row['periods'] = candidate if not row['periods'] or candidate == row['periods'] else []
    fresh = event_odds(data.get('pickcenter'), ids)
    if fresh:
        row['quotes'] = fresh
    return True


def feed_sides(r):
    result = []
    for side in ('home','away'):
        # SportsDataverse serializes an array of numeric period objects, often
        # with whitespace and no commas between them. Do not evaluate it.
        raw = r[side+'_linescores'].strip()
        pieces = re.findall(r'\{[^{}]{1,175}\}', raw)
        if not raw.startswith('[') or not raw.endswith(']') or not 4 <= len(pieces) <= 20:
            return []
        if re.sub(r'\{[^{}]{1,175}\}|[\s,]', '', raw[1:-1]):
            return []
        values = []
        for idx, piece in enumerate(pieces, 1):
            try:
                value = ast.literal_eval(piece)
                n = value['value']
            except (SyntaxError, ValueError, KeyError, TypeError):
                return []
            if (type(n) not in (int,float) or not 0 <= n <= 999 or int(n) != n or
                    value.get('period',idx) != idx or integer(value.get('displayValue',int(n))) != int(n)):
                return []
            values.append(int(n))
        result.append(values)
    return [list(v) for v in zip(*result)] if len(result[0]) == len(result[1]) else []


def schedule(row, slug, year):
    if (row['status_type_name'] != 'STATUS_FINAL' or row['status_type_completed'].lower() != 'true'
            or row['season'] != str(year) or row['id'] != row['game_id']
            or row['season_type'] not in ('2','3','5') or row['neutral_site'].lower() not in ('true','false')):
        return None
    scores = [integer(row[k+'_score']) for k in ('home','away')]
    if not valid_pair(scores) or scores[0] == scores[1]:
        return None
    if [row[k+'_winner'].lower() for k in ('home','away')] != [
            str(scores[0]>scores[1]).lower(),str(scores[1]>scores[0]).lower()]:
        return None
    start = instant(row['date'])
    if start != instant(row['start_date']) or start.year not in (year-1,year):
        return None
    return dict(id='espn-'+slug+'-'+row['game_id'], a=row['home_display_name'], b=row['away_display_name'],
                aId=row['home_id'], bId=row['away_id'], competition=slug.upper(), country='USA / Canada',
                start=row['date'], status='completed', gender='Men' if slug=='nba' else 'Women',
                season=f'{year-1}/{year}' if slug=='nba' else str(year), score=scores, periods=feed_sides(row),
                homeAwayVerified=True, neutral=row['neutral_site'].lower()=='true',
                stage={'2':'Regular season','3':'Postseason','5':'Play-In'}[row['season_type']])


def convert(g, code, sport, now):
    if (not isinstance(g,dict) or g.get('status') != 'completed' or g.get('timeValid') is False
            or not valid_pair(g.get('score')) or not g.get('id') or not g.get('competition')):
        return None
    names = [g.get(k) for k in ('a','b')]
    if not all(isinstance(n,str) and n.strip() for n in names) or names[0].strip().casefold()==names[1].strip().casefold():
        return None
    ids = [str(g.get(k) or '') for k in ['aId','bId']]
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+', i) for i in ids) or ids[0] == ids[1]:
        return None
    start = instant(g['start'])
    day = start.astimezone(BANGKOK)
    if (not 2000 <= day.year or start >= now or
            g.get('date', day.date().isoformat()) != day.date().isoformat() or
            ('checkedAt' in g and instant(g['checkedAt']) <= start)):
        return None
    gender = {'Men':'men','Women':'women'}.get(g.get('gender'),'unknown')
    side = 'neutral' if g.get('neutral') is True else 'a' if g.get('homeAwayVerified') is True else 'unknown'
    # ESPN team codes can recur in unrelated sports or competitions.
    scope = g['competition'] if code.endswith('-global') else code
    prefix = f'us|{code}|{gender}|{scope}|'
    return dict(id=g['id'],provider=FEEDS[code][0],date=day.date().isoformat(),time=day.strftime('%H:%M'),
                start=start.isoformat(timespec='seconds').replace('+00:00','Z'), a=names[0], b=names[1],
                ak=prefix+ids[0], bk=prefix+ids[1], home=side, country=g.get('country',''),
                league=g['competition'],season=str(g.get('season') or ''),kind='league',
                gender=gender,discipline='teams',surface='',score=g['score'],
                round=' · '.join(s for s in [g.get('stage'),g.get('round')] if s),
                periods=periods(g.get('periods'),g['score'],sport),
                quotes=center_odds(g.get('odds'), code == 'AF-history'))


def schedule_url(slug, year):
    return f'{SD}download/espn_{slug}_schedules/{slug}_schedule_{year}.csv'


def fetch(url, maximum):
    request = Request(url, headers={'User-Agent':'RallybookResearch/1.0 (historical scores)'})
    with urlopen(request, timeout=45) as response:
        data = response.read(maximum+1)
    if not data or len(data)>maximum:
        raise ValueError('Unexpected archive size')
    return data


def source_rows(code, cache, download, fingerprints):
    if code not in ('nba','wnba'):
        path = ROOT / 'center-feeds' / (code+'.json.gz')
        blob = path.read_bytes()
        fingerprints[path.name] = hashlib.sha256(blob).hexdigest()
        return json.loads(gzip.decompress(blob))['matches']
    rows = []
    for year in SEASONS:
        path = cache / ('sd'+code+str(year)[2:])
        if download:
            path.write_bytes(fetch(schedule_url(code,year), 20_000_000))
        fingerprints[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding='utf-8-sig',newline='') as source:
            for record in csv.DictReader(source):
                item = schedule(record,code,year)
                if item:
                    rows.append(item)
    return rows


def core_history(row, data, sport, slug):
    """2025 Core labels contain separate pregame and explicitly live books."""
    mid = row['id'].split('-')[-1]
    base = f'https?://sports[.]core[.]api[.]espn[.]com/v2/sports/{sport}/leagues/{slug}/'
    quotes = []
    items = data.get('items',[])
    if (not isinstance(items,list) or len(items) != data.get('count') or
            data.get('pageIndex',1) != 1 or data.get('pageCount',1) != 1):
        return False
    for obj in items:
        book = obj.get('provider') or {}
        pair = (book.get('id'),book.get('name'))
        if pair not in {('58','ESPN BET'),('100','DraftKings'),('100','Draft Kings')}:
            continue
        name = book_name(book['name'])
        path = f"events/{mid}/competitions/{mid}/odds/{book['id']}"
        # For MLB the event reference can be on the nested link instead of the book.
        # Read that URL only as an identity check. No prop prices are collected.
        if '$ref' in obj:
            if not re.fullmatch(base+path, obj['$ref'].split('?')[0]):
                continue
        elif not re.fullmatch(base+path+'/propBets', (obj.get('propBets') or {}).get('$ref','').split('?')[0]):
            continue
        legs = [obj.get(k+'TeamOdds') or {} for k in ('home','away')]
        if any(not re.fullmatch(base+'seasons/2025/teams/'+row[key].split('|')[-1],
                                side.get('team',{}).get('$ref','').split('?')[0])
               for key, side in zip(('ak','bk'),legs)):
            continue
        for phase in ('open','close'):
            a,b,total = [i.get(phase) or {} for i in [*legs,obj]]
            def us(item,k):
                return (item.get(k) or {}).get('american')
            def handicap(value):
                return float(value) if re.fullmatch(r'[+-]?[0-9]{1,3}(?:[.][0-9]{1,2})?',str(value)) else None
            h,v = handicap(us(a,'pointSpread')),handicap(us(b,'pointSpread'))
            for m,x,y,line in [('ml',us(a,'moneyLine'),us(b,'moneyLine'),None),
                               ('ah',us(a,'spread'),us(b,'spread'),h if v is not None and h == -v else None),
                               ('ou',us(total,'over'),us(total,'under'),handicap(us(total,'total')))]:
                q = market(m,name,'archive'+phase.title(),decimal(x),decimal(y),line)
                if q:
                    quotes.append(q)
    counts = Counter((q['book'],q['market'],q['phase']) for q in quotes)
    unique_quotes = [q for q in quotes if counts[q['book'],q['market'],q['phase']] == 1]
    if unique_quotes:
        row['quotes'] = unique_quotes
    return bool(unique_quotes)


def retro_key(row):
    # Only exact names, ordered sides and the same local baseball day.
    day = instant(row['start']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
    return day, row['a'], row['b']


def retro_periods():
    data = json.loads(gzip.decompress((OUT/'deep-baseball.json.gz').read_bytes()))
    rows = [r for r in data['rows'] if r['provider']=='Retrosheet' and r['season']=='2025']
    by_day = Counter((r['date'],r['a'],r['b']) for r in rows)
    return {(r['date'],r['a'],r['b']):r for r in rows
            if by_day[r['date'],r['a'],r['b']] == 1 and r['periods']}



def postseason(cache, row, sport, slug, download):
    if not (row['date'].startswith(('2025-','2026-')) and row['round'] in ('Postseason','Play-In')):
        return False
    mid = row['id'].split('-')[-1]
    if not re.fullmatch(r'[0-9]{9}',mid):
        return False
    if row['date'].startswith('2025-'):
        target = cache / ('core-'+slug+'-'+mid+'.json')
        if not target.is_file() and download:
            url = (f'https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{slug}/'
                   f'events/{mid}/competitions/{mid}/odds')
            time.sleep(0.5)
            target.write_bytes(fetch(url,1_000_000))
        return target.is_file() and core_history(row,json.loads(target.read_bytes()),sport,slug)
    target = cache / (slug+'-'+mid+'.json')
    if not target.is_file() and download:
        url = ESPN+sport+'/'+slug+'/summary?event='+mid
        time.sleep(0.5)
        doc = json.loads(fetch(url, 5_000_000))
        reduced = {k:doc[k] for k in ('header','pickcenter') if k in doc}
        target.write_text(json.dumps(reduced),encoding='utf-8')
    if not target.is_file():
        return False
    return apply_summary(row, json.loads(target.read_bytes()), sport, slug)


def nfl_periods():
    # Same nflverse game identity, kickoff, final and both team codes. The
    # original fixture's timed prices remain in the primary archive only.
    rows = json.loads(gzip.decompress((OUT/'deep-americanfootball.json.gz').read_bytes()))['rows']
    return {(r['id'], instant(r['start']), r['ak'].split('|')[-1], r['bk'].split('|')[-1],
             tuple(r['score'])): r['periods'] for r in rows
            if r['provider']=='nflverse' and r.get('start') and r.get('periods')}


def identity(r):
    return r['start'], *sorted([r['ak'],r['bk']])


def unique(rows):
    ids = Counter(r['id'] for r in rows)
    pairs = Counter(identity(r) for r in rows)
    return [r for r in rows if ids[r['id']] == 1 and pairs[identity(r)] == 1]


def build(sport, cache, download=False, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    rows, sources = [], []
    if download:
        cache.mkdir(parents=True, exist_ok=True)
    for code in COVERAGE[sport]:
        hashes, candidates = {}, []
        inputs = source_rows(code,cache,download,hashes)
        quarters = nfl_periods() if code=='AF-history' else {}
        matched = 0
        for game in inputs:
            row = convert(game,code,sport,now)
            if not row:
                continue
            if quarters:
                key = (game['id'].removeprefix('nflverse-'), instant(game['start']),
                       game['aId'],game['bId'],tuple(game['score']))
                row['periods'] = periods(quarters.get(key),row['score'],sport)
            if code in LEAGUES:
                matched += postseason(cache,row,sport,LEAGUES[code],download)
            candidates.append(row)
        if code == 'BS':
            other = retro_periods()
            days = Counter(map(retro_key,candidates))
            for r in candidates:
                day = retro_key(r)
                source = other.get(day)
                if (source and days[day] == 1 and source['score'] == r['score'] and
                        not r['periods'] and r['round'] == 'Regular season'):
                    r['periods'] = periods(source['periods'],r['score'],sport)
        selected = unique(candidates)
        if not selected or (code in LEAGUES and not matched):
            raise ValueError('Missing results or verified postseason cache for '+code)
        name,url = FEEDS[code]
        counts = dict(accepted=len(selected), duplicateRows=len(candidates)-len(selected),
                      priced=sum(bool(r['quotes']) for r in selected),
                      withPeriods=sum(bool(r['periods']) for r in selected),
                      completeSummaries=matched)
        sources.append(dict(name=name,url=url,note=note(code),stats=counts,inputSHA256=hashes))
        rows.extend(selected)
    rows.sort(key=lambda r:(r['start'],r['provider'],r['id']),reverse=True)
    return dict(schema=1,sport=sport,generatedAt=now.isoformat(timespec='seconds'),
                sources=sources,rows=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--sport',choices=list(COVERAGE))
    parser.add_argument('--output',type=Path,default=OUT)
    args = parser.parse_args()
    for name in ([args.sport] if args.sport else COVERAGE):
        doc = build(name,args.cache,args.download)
        for source in doc['sources']:
            print(source['name'],source['stats'],flush=True)
        blob = json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode('utf-8')
        (args.output/f'extended-{name}.json.gz').write_bytes(gzip.compress(blob,compresslevel=9,mtime=0))
