"""Build dated, source-isolated history. Run manually with --cache DIR, optionally --download.
No live fixtures, inferred kickoff timestamps or reconstructed betting prices.
"""
import argparse
import csv
import datetime as dt
import gzip
import html
import json
import re
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

DIST = Path(__file__).resolve().parents[2] / 'dist'
SPORTS = ('cricket', 'volleyball', 'beachvolleyball', 'handball', 'futsal', 'rugby', 'muaythai')
ODC = 'https://opendatacommons.org/licenses/by/1-0/'
CC = 'https://creativecommons.org/licenses/by-sa/4.0/'
CRICKET = 'Cricsheet · ODI / T20I'
WIKI = 'Wikipedia · World archive'
ONE = 'CitoAPI · ONE Muay Thai'
ONE_DATASET = 'https://huggingface.co/datasets/aidancoit9203/mma-betting-odds-multi-promotion'
ONE_REV = '22a216cce9cb8cf6127cde4dca27752554b789d8'
VALID_TO = dt.date.today().isoformat()


def text(value):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', value)).split())


def date_ok(day):
    return dt.date.fromisoformat(day).isoformat() == day and '1960-01-01' <= day < VALID_TO


def match(sport, day, names, league, season, gender, score, url, **extra):
    if not date_ok(day) or not league or not all(names) or names[0].casefold() == names[1].casefold():
        raise ValueError('unverified fixture')
    keys = ['|'.join(('world', sport, gender, n.casefold())) for n in names]
    game_id = '|'.join((day, *sorted(keys)))
    provider = CRICKET if sport == 'cricket' else WIKI
    return dict(id=game_id, provider=provider, date=day, start='', time='', source=url,
                a=names[0], b=names[1], ak=keys[0], bk=keys[1], league=league, season=str(season),
                gender=gender, score=score, quotes=[], round=extra.pop('round', ''), surface='',
                discipline={'muaythai': 'singles', 'beachvolleyball': 'doubles'}.get(sport, 'teams'),
                home=extra.pop('home', 'unknown'), country=extra.pop('country', 'World'),
                kind=extra.pop('kind', 'tournament'), periods=extra.pop('periods', []), **extra)


def innings_stats(innings):
    runs = sum(innings.get('penalty_runs', {}).get(k, 0) for k in ['pre', 'post'])
    wickets = fours = sixes = balls = 0
    for over in innings['overs']:
        for ball in over['deliveries']:
            r = ball['runs']
            if any(type(r[k]) is not int or r[k] < 0 for k in ['total', 'extras', 'batter']):
                raise ValueError
            if r['total'] != r['batter'] + r['extras']:
                raise ValueError
            balls += 1
            runs += r['total']
            wickets += sum(w['kind'] not in ('retired hurt', 'absent hurt') for w in ball.get('wickets', []))
            if not r.get('non_boundary'):
                fours += r['batter'] == 4
                sixes += r['batter'] == 6
    if not balls or not 0 <= runs <= 1000 or not 0 <= wickets <= 10:
        raise ValueError
    return runs, wickets, fours, sixes


def cricket_game(doc, url, key):
    info = doc['info']
    fmt = info['match_type']
    if fmt not in ('T20', 'ODI') or info['team_type'] != 'international':
        raise ValueError
    gender = {'male': 'men', 'female': 'women'}[info['gender']]
    teams = info['teams']
    innings = [i for i in doc['innings'] if not i.get('super_over')]
    if len(teams) != 2 or len(innings) != 2 or {i['team'] for i in innings} != set(teams):
        raise ValueError
    outcome = info['outcome']
    champion = outcome.get('winner') or outcome.get('eliminator') or outcome.get('bowl_out')
    if champion is None and outcome.get('result') != 'tie':
        raise ValueError
    result = ('w', 'l')[teams.index(champion)] if champion else 'd'
    stats = {i['team']: innings_stats(i) for i in innings}
    score, wickets, fours, sixes = map(list, zip(*(stats[t] for t in teams)))
    method = outcome.get('method') or ('Super Over' if outcome.get('eliminator') else
                                       'Bowl-out' if outcome.get('bowl_out') else '')
    # A shortened innings can legitimately win with a lower run total.
    if not method and result != ('w' if score[0] > score[1] else 'l' if score[1] > score[0] else 'd'):
        raise ValueError
    if outcome.get('by'):
        margin = ' '.join(f'{n} {k}' for k, n in outcome['by'].items())
        method = ' · '.join(filter(None, (method, margin)))
    event = info.get('event', {})
    row = match('cricket', info['dates'][0], teams, event.get('name') or fmt, info['season'],
                gender, score, url, category=fmt, outcome=result, method=method,
                round=str(event.get('match_number', '')), level=event.get('stage', ''),
                stats={'Fours': fours, 'Sixes': sixes, 'Wickets lost': wickets},
                detail=' – '.join(f'{r}/{w}' for r, w in zip(score, wickets)))
    row['id'] = 'cricsheet-' + key
    return row


def cricket(path, url, existing):
    with zipfile.ZipFile(path) as z:
        if len(z.infolist()) > 30000 or b'ODC-By' not in z.read('LICENSE.txt'):
            raise ValueError('unknown source or licence')
        for f in z.infolist():
            if not re.fullmatch(r'\d+\.json', f.filename) or f.file_size > 1_500_000:
                continue
            key = f.filename[:-5]
            if 'cricsheet-' + key in existing:
                continue
            try:
                yield cricket_game(json.loads(z.read(f)), url, key)
            except (KeyError, TypeError, ValueError, IndexError):
                continue


# Keep distinct national delegations and the original date of each event.
NATIONS = dict(code.split(':') for code in """AFG:Afghanistan ALG:Algeria ANG:Angola ARG:Argentina AUS:Australia AUT:Austria
BAN:Bangladesh BEL:Belgium BHR:Bahrain BIH:Bosnia_and_Herzegovina BLR:Belarus BRA:Brazil BUL:Bulgaria CAN:Canada
CHI:Chile CHN:China CMR:Cameroon COL:Colombia CRC:Costa_Rica CRO:Croatia CUB:Cuba CZE:Czechia DEN:Denmark
DOM:Dominican_Republic EGY:Egypt ENG:England ESP:Spain FIJ:Fiji FRA:France FRO:Faroe_Islands GBR:Great_Britain
GEO:Georgia GER:Germany GRE:Greece GUA:Guatemala HKG:Hong_Kong HUN:Hungary IDN:Indonesia INA:Indonesia
IRE:Ireland IRI:Iran IRN:Iran IRQ:Iraq ISL:Iceland ITA:Italy JOR:Jordan JPN:Japan KAZ:Kazakhstan KEN:Kenya
KGZ:Kyrgyzstan KOR:South_Korea KSA:Saudi_Arabia KUW:Kuwait LAT:Latvia LBN:Lebanon LBY:Libya LIB:Lebanon
LTU:Lithuania MAC:Macau MAR:Morocco MAS:Malaysia MEX:Mexico MKD:North_Macedonia MNE:Montenegro MYA:Myanmar
NAM:Namibia NED:Netherlands NOR:Norway NZL:New_Zealand OMA:Oman PAN:Panama PAR:Paraguay PHI:Philippines
POL:Poland POR:Portugal PUR:Puerto_Rico QAT:Qatar ROM:Romania ROU:Romania RSA:South_Africa RUS:Russia
SAM:Samoa SCO:Scotland SER:Serbia SLO:Slovenia SOL:Solomon_Islands SRB:Serbia SUI:Switzerland SVK:Slovakia
SVN:Slovenia SWE:Sweden TAN:Tanzania TGA:Tonga THA:Thailand TJK:Tajikistan TKM:Turkmenistan TON:Tonga
TPE:Chinese_Taipei TUN:Tunisia TUR:Türkiye UAE:United_Arab_Emirates UKR:Ukraine URU:Uruguay USA:United_States
UZB:Uzbekistan VEN:Venezuela VIE:Vietnam WAL:Wales ROC:ROC FRG:West_Germany SCG:Serbia_and_Montenegro
GRL:Greenland COD:DR_Congo CGO:Congo
CIV:Ivory_Coast""".split())
MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
DASH = r'\s*[-–:−]\s*'


def day_from_template(raw, year):
    s = text(raw).replace('[[', '').replace(']]', '').strip()
    s = re.sub(r'^\{\{nowrap\|(.+?)\}\}$', r'\1', s, flags=re.I)
    s = re.sub(r'^\{\{dts\|format=dmy\|', '{{start date|', s, flags=re.I)
    stamp = re.fullmatch(r'\{\{start date\|(\d{4})\|(\d{1,2})\|(\d{1,2})(?:\|df=y(?:es)?)?\}\}', s, re.I)
    if stamp:
        result = dt.date(*map(int, stamp.groups()))
    else:
        s = re.sub(r'^([A-Za-z]+) (\d{1,2}), ', r'\2 \1 ', s)
        parts = re.fullmatch(r'(\d{1,2}) ([A-Za-z]+)(?: (\d{4}))?', s)
        if not parts:
            raise ValueError('unverified date')
        day, month, y = parts.groups()
        result = dt.date(int(y or year), MONTHS.index(month[:3].lower()) + 1, int(day))
    if result.year != year:
        raise ValueError('date not in event')
    return result.isoformat()


def nation(raw, sport):
    tag = {'rugby': 'ruw?', 'futsal': '(?:futsalw?|fsw)', 'handball': 'hbw?', 'volleyball': 'vbw?'}[sport]
    token = re.search(r'\{\{\s*' + tag + r'(?:-rt)?\s*\|\s*([^|}]+)', raw, re.I)
    if 'roc-olympics' in raw.lower() and ('Russia' in raw or 'RUS' in raw):
        return 'RFU' if sport == 'futsal' else 'ROC'
    if not token:
        raise ValueError
    code = token[1].strip()
    if code == 'Turkey':
        return NATIONS['TUR']
    if code.replace(' ', '_') in NATIONS.values():
        return code
    return NATIONS[code].replace('_', ' ')


def beach_pair(value):
    people = sorted(p.replace('_', ' ').strip() for p in re.findall(r'\[\[([^|\]]+)(?:\|[^\]]*)?\]\]', value))
    if len(people) != 2 or not all(people) or len(set(people)) != 2:
        raise ValueError
    return ' / '.join(people)


def pair(raw):
    m = re.fullmatch(r'(\d{1,3})' + DASH + r'(\d{1,3})', text(raw).strip("' "))
    if not m:
        raise ValueError
    return list(map(int, m.groups()))


def set_scores(total, scores, beach):
    target = 2 if beach else 3
    if max(total) != target or min(total) >= target or len(scores) != sum(total):
        raise ValueError
    wins = [0, 0]
    for i, p in enumerate(scores):
        hi, lo = max(p), min(p)
        goal = 15 if i == 2 * target - 2 else (21 if beach else 25)
        if hi != max(goal, lo + 2) or target in wins:
            raise ValueError
        wins[p.index(hi)] += 1
    if wins != total:
        raise ValueError
    return scores


def template_rows(body):
    stage = ''
    for item in re.finditer(r"""<h[234]\b[^>]*>(.*?)</h[234]>|data-mw=(["'])(.*?)\2""", body, re.S):
        if item[1]:
            stage = text(item[1]).replace('[edit]', '').strip()
            continue
        if not re.search(r'vb res |rugby ?box|volleyballbox|handballbox|football ?box', item[3], re.I):
            continue
        doc = json.loads(html.unescape(item[3]))
        for part in doc.get('parts', []):
            if not isinstance(part, dict) or 'template' not in part:
                continue
            template = part['template']
            name = template['target']['wt'].strip().lower()
            values = {k.strip().lower(): v.get('wt', '').strip() for k, v in template['params'].items()}
            if name == '#invoke:rugby box':
                name = 'rugbybox'
                values = {k.strip().lower(): v.strip() for item in values.values() if '=' in item
                          for k, v in [item.split('=', 1)]}
            yield name, values, stage


def futsal_periods(values, score):
    """Count goals only with complete minute lists and no extra time."""
    if any(values.get(k) for k in ('ot', 'et', 'aet')):
        return []
    first = []
    for name, total in zip(('goals1', 'goals2'), score):
        goals = []
        for tag, params in re.findall(r'\{\{(goal(?:fs)?)\|([^{}]+)\}\}', values.get(name, ''), re.I):
            for minute in params.split('|')[::2]:
                minute = minute.strip()
                if tag.lower() == 'goal' and re.fullmatch(r'\d{1,2}', minute) and 1 <= int(minute) <= 40:
                    goals.append(int(minute) <= 20)
                    continue
                clock = re.fullmatch(r"(\d{1,2})'([0-5]\d)\"", minute)
                if tag.lower() != 'goalfs' or not clock or int(clock[1]) >= 40 or clock.groups() == ('20', '00'):
                    return []
                goals.append(int(clock[1]) < 20)
        if len(goals) != total:
            return []
        first.append(sum(goals))
    return [first, [t - h for h, t in zip(first, score)]]


def parse_box(sport, season, gender, league, title, values, stage, url, country):
    year = 2021 if season == 2020 and league == 'Summer Olympics' else season
    beach = sport == 'beachvolleyball'
    sets = sport in ('volleyball', 'beachvolleyball')
    if sets and title in ('vb res 51', 'vb res 12', 'vb res 9', 'vb res 2'):
        day = day_from_template(values['1'], year)
        i = 2 if title == 'vb res 2' else 3
        a, result, b = (values[str(x)] for x in range(i, i + 3))
        start = 5 if title == 'vb res 2' else 6
        scores = [pair(values[str(x)]) for x in range(start, start + (3 if beach else 5)) if values.get(str(x))]
    else:
        if title not in {'rugby': ('rugbybox', 'rugbybox collapsible'), 'handball': ('handballbox',),
                         'futsal': ('footballbox', 'football box')}.get(sport, ('volleyballbox',)):
            return None
        day = day_from_template(values['date'], year)
        a = values.get('team1') or values['home']
        b = values.get('team2') or values['away']
        result = values['score']
        if sets:
            scores = [pair(x) for x in text(values['set']).strip('()').split(',')]
    score = pair(result)
    if not sum(score) or any(values.get(k) for k in ['penalties', 'penaltyscore', 'penscore', 'penalties1', 'penalties2']):
        raise ValueError
    names = [beach_pair(n) if beach else nation(n, sport) for n in (a, b)]
    periods = []
    if sets:
        periods = set_scores(score, scores, beach)
    elif sport == 'futsal':
        periods = futsal_periods(values, score)
    elif values.get('ht') and not any(values.get(k) for k in ('ot', 'et', 'aet')):
        half = pair(values['ht'])
        if all(h <= t for h, t in zip(half, score)):
            periods = [half, [t - h for h, t in zip(half, score)]]
    return match(sport, day, names, league, season, gender, score, url, periods=periods, country=country,
                 category='Rugby union' if sport == 'rugby' else '', round=stage,
                 home='a' if values.get('home') and league in ('Six Nations', "Women's Six Nations") else 'unknown')


FIGHTERS = ('Saenchai', 'Superlek_Kiatmuu9', 'Nong-O_Hama', 'Sam-A_Gaiyanghadao', 'Sagat_Petchyindee',
            'Dieselnoi_Chor_Thanasukarn', 'Samart_Payakaroon', 'Namsaknoi_Yudthagarngamtorn',
            'Petchboonchu_FA_Group', 'Kongthoranee_Sor.Sommai', 'Sangtiennoi_Sor.Rungroj',
            'Wangchannoi_Sor.Palangchai', 'Capitan_Petchyindee_Academy', 'Yothin_FA_Group',
            'Petchdam_Petchyindee_Academy', 'Smilla_Sundell', 'Sylvie_von_Duuglas-Ittu')


def fight_method(raw):
    method = text(raw).lower()
    for keyword, label in [('tko', 'TKO'), ('ko', 'KO'), ('unanimous', 'UD'), ('majority', 'MD'),
                           ('split', 'SD'), ('decision', 'Decision'), ('points', 'PTS'), ('dq', 'DQ')]:
        if re.search(r'\b' + keyword + r'\b', method):
            return label
    return ''


def fight_rows(body, gender, url):
    fighter = text(re.search('<title>(.*?) - Wikipedia</title>', body)[1])
    for tb in re.findall(r'<table\b[^>]*>.*?</table>', body, re.S):
        heading = text(re.sub(r'<[^>]+>', ' ', tb[:2400]))
        # Do not combine kickboxing, professional boxing, exhibitions or amateur fights.
        if not re.match(r'(?:Professional )?Muay Thai record\b', heading, re.I):
            continue
        if 'Date Result Opponent Event Location Method Round Time' not in heading:
            continue
        for tr in re.findall(r'<tr\b.*?</tr>', tb, re.S):
            cells = re.findall(r'<td\b[^>]*>(.*?)</td>', tr, re.S)
            if len(cells) != 8:
                continue
            day, result, opponent, event, venue, method, rnd, _ = (re.sub(r'\[\d+\]', '', text(c)).strip() for c in cells)
            if not re.fullmatch(r'\d{4}-\d\d-\d\d', day) or result not in ('Win', 'Loss', 'Draw'):
                continue
            if not event or not opponent or '?' in event + opponent or re.search(
                    r'\b(?:ONE|kickboxing|K-1|exhibition|amateur|glory|kick boxing|inner circle)\b',
                    event + ' ' + method, re.I):
                continue
            opp = re.findall(r'<a [^>]*?title="([^"]+)"[^>]*>[^<]+</a>', cells[2])
            if len(opp) > 1 or re.search(r'<br\b', cells[2], re.I) or re.search(r'[+/]', opponent):
                continue
            if len(opp) == 1:
                opponent = html.unescape(opp[0]).removesuffix(' (page does not exist)')
            try:
                outcome = {'Win': 'w', 'Loss': 'l', 'Draw': 'd'}[result]
                yield match('muaythai', day, [fighter, opponent], event, int(day[:4]), gender, None, url,
                            round=rnd if re.fullmatch('[1-9]', rnd) else '',
                            method=fight_method(method), outcome=outcome, detail=venue)
            except ValueError:
                continue


def editions():
    hosts = {2008: 'China', 2012: 'United Kingdom', 2016: 'Brazil', 2020: 'Japan', 2024: 'France'}
    for gender in ('men', 'women'):
        g = gender.title() + "'s"
        for sport, name in [('volleyball', 'Volleyball'), ('beachvolleyball', 'Beach_volleyball'),
                            ('handball', 'Handball')]:
            for year, country in hosts.items():
                if sport != 'beachvolleyball' or year != 2024:
                    yield (sport, year, gender, 'Summer Olympics', country,
                           f'{name}_at_the_{year}_Summer_Olympics_–_{g}_tournament')
        for y in (2018, 2019, 2021, 2022, 2023, 2024, 2025, 2026):
            name = f'Volleyball_{g}' if y < 2025 else f'{g}_Volleyball'
            yield 'volleyball', y, gender, 'FIVB Volleyball Nations League', 'World', f'{y}_FIVB_{name}_Nations_League'
        for y, host in [(2009, 'Norway'), (2013, 'Poland'), (2015, 'Netherlands'),
                        (2017, 'Austria'), (2019, 'Germany')]:
            name = 'Beach_Volleyball_World_Championships'
            yield 'beachvolleyball', y, gender, name.replace('_', ' '), host, f'{y}_{name}_–_{g}_tournament'
        for y in range(2004, 2015, 2):
            name = f'European_{g}_Handball_Championship'
            yield 'handball', y, gender, name.replace('_', ' '), 'Europe', f'{y}_{name}'
        for y in range(2007, 2014, 2):
            name = f'World_{g}_Handball_Championship'
            yield 'handball', y, gender, name.replace('_', ' '), 'World', f'{y}_{name}'
        for y in range(2019 if gender == 'women' else 2009, 2026):
            name = "Women's_Six_Nations" if gender == 'women' else 'Six_Nations'
            yield 'rugby', y, gender, name.replace('_', ' '), 'Europe', f'{y}_{name}_Championship'
    for y, host in [(2011, 'New Zealand'), (2015, 'England'), (2019, 'Japan'), (2023, 'France')]:
        for part in ('Pool_A', 'Pool_B', 'Pool_C', 'Pool_D', 'knockout_stage'):
            yield 'rugby', y, 'men', 'Rugby World Cup', host, f'{y}_Rugby_World_Cup_{part}'
    for y in (2012, 2021):
        yield 'futsal', y, 'men', 'FIFA Futsal World Cup', 'World', f'{y}_FIFA_Futsal_World_Cup'
    yield 'futsal', 2025, 'women', "FIFA Futsal Women's World Cup", 'Philippines', "2025_FIFA_Futsal_Women's_World_Cup"
    # The 2026 men's edition is already in the regular results feed.
    for gender, years in [('men', (2012, 2014, 2016, 2018, 2022, 2024)), ('women', (2015, 2018, 2025))]:
        for y in years:
            title = ('AFC_' + ("Women's_" if gender == 'women' else '') +
                     'Futsal_' + ('Asian_Cup' if y >= 2022 else 'Championship'))
            yield 'futsal', y, gender, title.replace('_', ' '), 'Asia', f'{y}_{title}'
    for fighter in FIGHTERS:
        gender = 'women' if fighter in FIGHTERS[-2:] else 'men'
        yield 'muaythai', None, gender, '', '', fighter


def fetch(path, url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Rallybook/1.0 (sports results research; github.com/pirat038038-BOAT/rallybook)'})
    with urllib.request.urlopen(req, timeout=60) as res:
        body = res.read(70000001)
        if not body or len(body) > 70000000:
            raise ValueError('bad response size')
    path.write_bytes(body)
    time.sleep(1)


def one_games(games, observations):
    """Cross-check both fighters, date, event and rule set with ONE's completed results."""
    def key(day, a, b):
        return (day, *sorted((a, b)))

    fixtures = {}
    for r in games:
        if (r.get('provider') != 'ONE Championship' or r.get('status') != 'completed'
                or r.get('winner') not in ('a', 'b') or 'Muay Thai' not in r.get('division', '')
                or not r.get('source', '').startswith('https://www.onefc.com/events/')):
            continue
        k = key(r['date'], r['a'], r['b'])
        fixtures[k] = None if k in fixtures else r
    prices = {}
    for item in observations:
        if item['promotion'] != 'ONE' or item['market_type'] != 'moneyline':
            continue
        k = key(item['bout_date'], item['fighter1'], item['fighter2'])
        r = fixtures.get(k)
        if not r or item['event'].casefold() != r['stage'].split(' & ')[0].casefold():
            continue
        book = item['bookmaker'].strip()
        try:
            pair_prices = [float(item[f'fighter{i}_odds']) for i in (1, 2)]
            dt.datetime.fromisoformat(item['updated_at'].replace('Z', '+00:00'))
        except ValueError:
            continue
        if not re.fullmatch('[A-Za-z0-9 .-]{1,60}', book) or not all(1 < p < 100000 for p in pair_prices):
            continue
        if item['fighter1'] != r['a']:
            pair_prices.reverse()
        bank = prices.setdefault(k, {})
        if book in bank and bank[book] != pair_prices:
            bank[book] = None
        else:
            bank[book] = pair_prices
    for k, bank in prices.items():
        r = fixtures[k]
        # updated_at can be after the event. Never treat this archive as a pre-fight sample.
        quotes = [dict(market='ml', period='ft', unit=None, line=None, prices=p, phase='archiveSnapshot',
                       book=book, at=None) for book, p in sorted(bank.items()) if p]
        if not quotes:
            continue
        row = match('muaythai', r['date'], [r['a'], r['b']], r['competition'], r['season'], 'unknown',
                    None, r['source'], country=r['country'], outcome='w' if r['winner'] == 'a' else 'l',
                    round=r.get('round', ''), method=r['method'], category=r['division'], detail=r['stage'])
        row.update(provider=ONE, id='cito-' + r['id'], quotes=quotes,
                   ak='cito-one-' + r['aId'], bk='cito-one-' + r['bId'])
        yield row


def archive_pages(sport, cache, download):
    if sport == 'cricket':
        current = json.loads(gzip.decompress((DIST / 'center-feeds' / 'EX-cricket.json.gz').read_bytes()))
        existing = {r['id'] for r in current['matches'] if r.get('provider') == 'Cricsheet'}
        for code in ('odis', 't20s'):
            url = f'https://cricsheet.org/downloads/{code}_json.zip'
            path = cache / (code + '.zip')
            if download and not path.exists():
                fetch(path, url)
            note = f'Cricsheet · {code} · ODC-By 1.0 · รวมคะแนนรายลูกและวิกเก็ต ใช้ผู้ชนะตามประกาศ ตัดรหัสเดิมออก {ODC}'
            yield CRICKET, url, note, list(cricket(path, url, existing))
        return
    if sport == 'muaythai':
        current = json.loads(gzip.decompress((DIST / 'center-feeds' / 'EX-muaythai.json.gz').read_bytes()))
        path = cache / 'mma_multi_promotion_odds_30d.csv'
        url = ONE_DATASET + '/resolve/' + ONE_REV + '/' + path.name
        if download and not path.exists():
            fetch(path, url)
        with path.open(encoding='utf-8-sig', newline='') as f:
            games = list(one_games(current['matches'], csv.DictReader(f)))
        if games:
            note = ('ราคา CitoAPI · CC0 1.0 · ตรวจรายการ วันที่และชื่อนักชกทั้งสองกับ ONE '
                    'บางราคาบันทึกหลังแข่ง ห้ามใช้เป็นราคาก่อนแข่ง ผลซ้ำกับ ONE ให้ดูแยกแหล่ง')
            yield ONE, ONE_DATASET + '/tree/' + ONE_REV, note, games
            for source in sorted({r['source'] for r in games}):
                yield ONE, source, 'ผลทางการ ONE Championship · เฉพาะคู่มวยไทยที่มีราคาในชุด CitoAPI', []
    for name, year, gender, league, country, slug in editions():
        if sport != name:
            continue
        path = cache / (slug + '.html')
        if download and not path.exists():
            fetch(path, 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(slug, safe='_,()'))
        body = path.read_text(encoding='utf-8')
        rev = re.search(r'oldid=(\d+)" title="Permanent link to this revision', body)
        if not rev:
            raise ValueError('unknown revision ' + slug)
        url = 'https://en.wikipedia.org/w/index.php?oldid=' + rev[1]
        title = text(re.search('<title>(.*?) - Wikipedia</title>', body)[1])
        note = f'Wikipedia contributors · {title} · CC BY-SA 4.0 · คัดผลและแปลงรูปแบบ วันที่ตามต้นทาง {CC}'
        if sport == 'futsal':
            note += ' แยกครึ่งจากเวลายิงประตูเมื่อตรวจสอบได้ครบและไม่มีต่อเวลา'
        if sport == 'muaythai':
            note += ' เฉพาะตารางมวยไทยที่มีวันที่ครบ ตัด ONE ออก ประวัตินักชกอาจไม่ครบ'
            rows = list(fight_rows(body, gender, url))
        else:
            if str(year) not in title or (sport not in title.replace(' ', '').lower() and not (sport == 'rugby' and 'Six Nations' in title)):
                raise ValueError('unexpected page ' + title)
            rows = []
            for k, values, stage in template_rows(body):
                try:
                    row = parse_box(sport, year, gender, league, k, values, stage, url, country)
                    if row:
                        rows.append(row)
                except (KeyError, ValueError, AttributeError):
                    continue
        if rows:
            yield WIKI, url, note, rows


def unique(rows):
    seen = {}
    for row in rows:
        k = row['id']
        if k not in seen:
            seen[k] = row
            continue
        other = seen[k]
        if not other:
            continue
        def winner(game):
            if not game.get('outcome'):
                return game['score']
            return {'w': game['ak'], 'l': game['bk'], 'd': 'draw'}[game['outcome']]
        if winner(other) != winner(row) or other['periods'] != row['periods']:
            seen[k] = None
    return sorted((r for r in seen.values() if r), key=lambda r: (r['date'], r['id']), reverse=True)


def build(sport, cache, download=False):
    sources, rows = [], []
    for provider, url, note, games in archive_pages(sport, cache, download):
        sources.append(dict(name=provider, url=url, note=note))
        rows.extend(games)
    rows = unique(rows)
    if not rows:
        raise ValueError('empty archive ' + sport)
    return dict(sport=sport, generatedAt=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                sources=sources, rows=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache', required=True, type=Path)
    parser.add_argument('--sport', choices=SPORTS)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    for sport in [args.sport] if args.sport else SPORTS:
        doc = build(sport, args.cache, args.download)
        out = DIST / 'research-data' / f'extended-{sport}.json.gz'
        raw = json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
        out.write_bytes(gzip.compress(raw, mtime=0))
        print(sport, len(doc['rows']), 'matches', len(doc['sources']), 'sources', flush=True)


if __name__ == '__main__':
    main()
