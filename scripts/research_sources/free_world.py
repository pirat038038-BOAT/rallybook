"""Additional international results, kept apart from existing event feeds."""
import argparse
import datetime as dt
import gzip
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

if __package__:
    from . import world_archive as team, individual_archive as solo
else:
    import world_archive as team, individual_archive as solo

SPORTS = ('badminton', 'tabletennis', 'snooker', 'volleyball', 'beachvolleyball',
          'handball', 'futsal', 'rugby', 'chess')
WIKI = 'Wikipedia · Historical tournaments'
CHESS = 'Lichess · Broadcast history'
DATA = Path(__file__).resolve().parents[2] / 'dist' / 'research-data'


def recent_editions(year):
    for gender in ('men', 'women'):
        g = gender.title() + "'s"
        name = "Women's_Six_Nations" if gender == 'women' else 'Six_Nations'
        yield 'rugby', year, gender, name.replace('_', ' '), 'Europe', f'{year}_{name}_Championship'
        if year % 2 == 0:
            name = 'ASEAN_Futsal_Championship' if gender == 'men' else "ASEAN_Women's_Futsal_Championship"
            yield 'futsal', year, gender, name.replace('_', ' '), 'Asia', f'{year}_{name}'
            name = f"{g}_European_Volleyball_Championship"
            yield 'volleyball', year, gender, name.replace('_', ' '), 'Europe', f'{year}_{name}'
            name = f"Asian_{g}_Volleyball_Championship"
            yield 'volleyball', year, gender, f"AVC {g} Volleyball Continental Championship", 'Asia', f'{year}_{name}'


def editions():
    yield from recent_editions(2026)
    for year in (2018, 2019, 2020):
        yield 'tabletennis', year, '', 'ITTF World Tour', '', f'{year}_ITTF_World_Tour'
    for year in (2021, 2022):
        yield 'tabletennis', year, '', 'WTT Series', '', f'{year}_WTT_Series'
    for year in range(2007, 2018):
        yield 'badminton', year, '', 'BWF Super Series', '', f'{year}_BWF_Super_Series'
    for year in range(1999, 1991, -1):
        yield 'snooker', year, '', 'World Snooker Tour', '', f'{year}–{(year+1)%100:02}_snooker_season'
    for gender in ('men', 'women'):
        g = gender.title() + "'s"
        for y in (2004, 2000, 1996):
            host = {1996: 'United States', 2000: 'Australia', 2004: 'Greece'}[y]
            for sport, title in [('beachvolleyball', 'Beach_volleyball'), ('volleyball', 'Volleyball'),
                                 ('handball', 'Handball')]:
                if sport == 'beachvolleyball' and y != 2004 or sport == 'volleyball' and y == 1996:
                    continue
                yield sport, y, gender, 'Summer Olympics', host, f'{title}_at_the_{y}_Summer_Olympics_–_{g}_tournament'
        for y in (2007,):
            name = 'Beach_Volleyball_World_Championships'
            yield 'beachvolleyball', y, gender, name.replace('_', ' '), 'World', f'{y}_{name}_–_{g}_tournament'
        for y in range(1994, 2004, 2):
            name = f'European_{g}_Handball_Championship'
            yield 'handball', y, gender, name.replace('_', ' '), 'Europe', f'{y}_{name}'
        for y in range(1997, 2006, 2):
            name = f'World_{g}_Handball_Championship'
            yield 'handball', y, gender, name.replace('_', ' '), 'World', f'{y}_{name}'
        for y in range(2002, 2023, 4):
            name = f'FIVB_Volleyball_{g}_World_Championship'
            yield 'volleyball', y, gender, name.replace('_', ' '), 'World', f'{y}_{name}'
        for y in range(2003, 2024, 2):
            name = f'Asian_{g}_Volleyball_Championship'
            yield 'volleyball', y, gender, name.replace('_', ' '), 'Asia', f'{y}_{name}'
        for y in range(2009 if gender == 'men' else 2003, 2024, 2):
            name = f'{g}_European_Volleyball_Championship'
            yield 'volleyball', y, gender, name.replace('_', ' '), 'Europe', f'{y}_{name}'
        for y in range(2002 if gender == 'women' else 2000, 2019 if gender == 'women' else 2009):
            name = "Women's_Six_Nations" if gender == 'women' else 'Six_Nations'
            yield 'rugby', y, gender, name.replace('_', ' '), 'Europe', f'{y}_{name}_Championship'
    for y in range(2012, 2026):
        yield 'rugby', y, 'men', 'The Rugby Championship', 'World', f'{y}_Rugby_Championship'
    for y in range(1996, 2012):
        yield 'rugby', y, 'men', 'Tri Nations Series', 'World', f'{y}_Tri_Nations_Series'
    for y in (1999, 2003, 2007):
        for p in ('Pool_A', 'Pool_B', 'Pool_C', 'Pool_D', 'knockout_stage'):
            if y == 1999 and p != 'Pool_B':
                continue
            yield 'rugby', y, 'men', 'Rugby World Cup', 'World', f'{y}_Rugby_World_Cup_{p}'
    for y in (1999, 2000, 2001, 2002, 2003, 2004, 2005, 2006, 2007, 2008, 2010):
        yield 'futsal', y, 'men', 'AFC Futsal Championship', 'Asia', f'{y}_AFC_Futsal_Championship'
    for y in (1996, 2000, 2004, 2008, 2016):
        yield 'futsal', y, 'men', 'FIFA Futsal World Cup', 'World', f'{y}_FIFA_Futsal_World_Cup'
    for y in (1996, 1999, 2001, 2003, 2005, 2007, 2010):
        yield 'futsal', y, 'men', 'UEFA Futsal Championship', 'Europe', f'{y}_UEFA_Futsal_Championship'
    for y in (2001, 2003, 2005, 2006, 2007, 2008, 2009, 2010, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2022):
        yield 'futsal', y, 'men', 'AFF Futsal Championship', 'Asia', f'{y}_AFF_Futsal_Championship'
    for gender in ('men', 'women'):
        name = 'ASEAN_Futsal_Championship' if gender == 'men' else "ASEAN_Women's_Futsal_Championship"
        yield 'futsal', 2024, gender, name.replace('_', ' '), 'Asia', f'2024_{name}'
    for y in (2011, 2015, 2017, 2022, 2024):
        yield 'futsal', y, 'men', 'Copa América de Futsal', 'South America', f'{y}_Copa_América_de_Futsal'


def wiki_url(slug):
    return solo.WIKI + urllib.parse.quote(slug, safe='_,()')


def retrieve(path, url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Rallybook/1.0 (sports results research; github.com/pirat038038-BOAT/rallybook)'})
    with urllib.request.urlopen(req, timeout=30) as response:
        data = response.read(50_000_001)
        if not 0 < len(data) <= 50_000_000:
            raise ValueError('bad size')
        if path.suffix == '.html' and b'wgRevisionId' not in data:
            raise ValueError('no wiki revision')
    path.write_bytes(data)



MONTHS = ('2024-09', '2024-10', '2024-11', '2025-01', '2025-02', '2025-03', '2025-04', '2026-11')
MOVE = re.compile(r'(?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)[+#?!]{0,4}')


def moves(raw):
    """Count the recorded SAN moves per side, ignoring PGN comments, never variations."""
    tokens = re.sub(r'\{[^{}]*\}', ' ', raw).split()[:-1]
    if not tokens or len(tokens) > 2000:
        return
    count = 0
    for i, token in enumerate(tokens):
        if token.endswith('.'):
            if token != f'{count//2+1}'+('...' if count % 2 else '.') or not i+1 < len(tokens) or tokens[i+1].endswith('.'):
                return
        elif MOVE.fullmatch(token):
            if count % 2 == 0 and (not i or not tokens[i-1].endswith('.')):
                return
            count += 1
        else:
            return
    if count >= 2:
        return [(count+1)//2, count//2]


def chess_match(h, raw, month):
    result = h.get('Result')
    if (h.get('Variant') != 'Standard' or raw.strip().rsplit(None, 1)[-1] != result or
            result not in ('1-0', '0-1', '1/2-1/2') or h.get('SetUp') == '1' or h.get('FEN')):
        return
    game = h.get('GameURL', '')
    if not re.fullmatch(r'https://lichess\.org/broadcast/[^?#\s]+/[a-zA-Z0-9]{8}/[a-zA-Z0-9]{8}', game):
        return
    try:
        white, black = h['White'], h['Black']
        wa, ba = h['WhiteFideId'], h['BlackFideId']
        elo = [int(h['WhiteElo']), int(h['BlackElo'])]
        date = dt.date.fromisoformat(h['Date'].replace('.', '-')).isoformat()
        league = h['BroadcastName']
    except (ValueError, KeyError):
        return
    if (not date.startswith(month) or '2025-04-24' <= date < '2026-11-01'
            or '2024-11-29' <= date <= '2025-01-05' or not all(100 <= n <= 4000 for n in elo)):
        return
    if wa == ba or not all(re.fullmatch(r'[1-9]\d{2,10}', fid) for fid in (wa, ba)):
        return
    if white == black or not all(0 < len(s.strip()) < 300 and s != '?' for s in (white, black, league)):
        return
    score = {'1-0': [1, 0], '0-1': [0, 1], '1/2-1/2': [0.5, 0.5]}[result]
    eco = h.get('ECO', '')
    count = moves(raw)
    if not count:
        return
    return solo.row(CHESS, date, league, white, black, 'lichess:fide:'+wa, 'lichess:fide:'+ba, score, source=game,
                    sideA='white', sideB='black', round=h.get('Round', ''), stats={'Elo': elo, 'Moves': count},
                    category=eco if re.fullmatch('[A-E][0-9]{2}', eco) else '',
                    method=h.get('TimeControl', '') if h.get('TimeControl') not in ('?', '-') else '',
                    detail=h.get('Opening', ''))


def existing_chess():
    existing = set()
    for path in (DATA.parent/'center-feeds/EX-chess.json.gz', DATA/'player-chess.json.gz'):
        for r in json.loads(gzip.decompress(path.read_bytes()))['matches']:
            a, b = [str(r.get(key, '')) for key in ('aId', 'bId')]
            if a.startswith('fide-') and b.startswith('fide-'):
                existing.add((r['date'], *sorted([a[5:], b[5:]])))
    return existing


def chess_rows(path, month):
    import zstandard
    old = existing_chess() if month >= '2026-11' else set()
    with path.open('rb') as source, zstandard.ZstdDecompressor(max_window_size=134217728).stream_reader(source) as stream:
        fields = {}
        size = 0
        for raw in io.TextIOWrapper(stream):
            size += len(raw)
            if size > 500_000_000:
                raise ValueError('PGN archive too large')
            if not raw.strip():
                continue
            if raw.startswith('['):
                if raw.startswith('[Event '):
                    fields = {}
                tag = re.fullmatch(r'\[(\w+) "([^"]*)"\]', raw.strip())
                if tag:
                    fields[tag[1]] = tag[2]
            elif fields:
                game = chess_match(fields, raw, month)
                if game and (game['date'], *sorted([fields['WhiteFideId'], fields['BlackFideId']])) not in old:
                    yield game
                fields = {}



def lookup(path, url, download):
    if download and not path.exists():
        retrieve(path, url)
        time.sleep(1)
    return path


def dated(path, slug):
    doc, url = solo.source(path)
    title = solo.tx(doc.xpath('//title')[0]).removesuffix(' - Wikipedia')
    if len(title) > 200 or not title:
        raise ValueError('missing article title '+slug)
    return doc, url, title


def beach_games(doc, year, gender, league, url, region):
    if year not in (2004, 2007):
        return
    for table in doc.xpath('//table'):
        heading = table.xpath('preceding::*[self::h3 or self::h4][1]')
        if not heading:
            continue
        stage = solo.tx(heading[0])
        day = ''
        if year == 2004:
            preceding = table.xpath('preceding-sibling::*[1][self::p]')
            if not preceding:
                continue
            raw = solo.tx(preceding[0])
            if not re.fullmatch(r'August [1-3]?\d', raw):
                continue
            day = dt.datetime.strptime(raw+' 2004', '%B %d %Y').date().isoformat()
        for tr in table.xpath('.//tr'):
            cells = tr.xpath('./td')
            values = list(map(solo.tx, cells))
            try:
                if year == 2004 and len(cells) == 4:
                    names = [values[j] for j in (0, 2)]
                    if any(len(name.split(' & ')) != 2 for name in names):
                        continue
                    total = team.pair(values[1])
                    sets = [team.pair(x) for x in values[3].split(',')]
                elif year == 2007 and len(cells) == 7:
                    names = []
                    for i in (1, 3):
                        players = sorted(a.get('title', '').removesuffix(' (page does not exist)')
                                         for a in cells[i].xpath('.//a') if solo.tx(a))
                        if len(set(players)) != 2 or len(players) != 2 or not all(players):
                            raise ValueError
                        names.append(' / '.join(players))
                    day = team.day_from_template(values[0], year)
                    total = team.pair(values[2])
                    sets = [team.pair(x) for x in values[4:] if x]
                else:
                    continue
                team.set_scores(total, sets, True)
                yield team.match('beachvolleyball', day, names, league, year, gender, total,
                                 url, periods=sets, country=region, round=stage)
            except (KeyError, ValueError):
                continue


def rugby_stats(values, score):
    """Only count logged events if the point totals reconcile for both teams."""
    points = [('try', 'Tries', 5), ('con', 'Conversions', 2),
              ('pen', 'Penalty goals', 3), ('drop', 'Drop goals', 3)]
    stats = {}
    total = [0, 0]
    if values.get('aet'):
        return {}
    for key, label, weight in points:
        counts = []
        for side in range(2):
            raw = values.get(key+str(side+1), '')
            if re.search('penalty try|<ref|missed', raw, re.I):
                return {}
            marks = re.findall(r"(?<!\d)\d{1,2}(?:\+\d{1,2})?['′](?!')", raw)
            if raw and not marks:
                return {}
            counts.append(len(marks))
            total[side] += len(marks)*weight
        stats[label] = counts
    return stats if total == score and all(a <= b for a, b in zip(stats['Conversions'], stats['Tries'])) else {}



def fixture_key(row):
    return row['date'], *sorted(' '.join(row[k].casefold().split()) for k in ('a', 'b'))


def covered(sport):
    """Remove date-and-team overlaps even if an existing feed omits the division."""
    if sport not in ('volleyball', 'rugby', 'futsal'):
        return set()
    path = (DATA/'consensus-volleyball.json.gz' if sport == 'volleyball'
            else DATA.parent/f'center-feeds/EX-{sport}.json.gz')
    doc = json.loads(gzip.decompress(path.read_bytes()))
    return {(fixture_key(row), (row.get('gender') or 'unknown').casefold())
            for row in doc.get('rows', doc.get('matches', []))}


def already_known(row, old):
    key = fixture_key(row)
    return (key, 'unknown') in old or (key, row['gender']) in old


def team_rows(path, edition):
    sport, year, gender, league, region, slug = edition
    doc, url, title = dated(path, slug)
    if str(year) not in title or (sport not in title.replace(' ', '').lower() and not
            (sport == 'rugby' and 'Nations' in title)):
        return
    if gender == 'women' and 'women' not in title.lower():
        return
    if sport == 'beachvolleyball':
        yield from beach_games(doc, year, gender, league, url, region)
        return
    for k, v, stage in team.template_rows(path.read_text('utf-8')):
        if sport == 'volleyball':
            if k in ('vb res 4', 'vb res 5'):
                k = 'vb res 51'
            elif k == 'vb res 7':
                k = 'vb res 51'
                v = {str(i): v.get(str(i + int(i >= 3)), '') for i in range(1, 11)}
        try:
            event = team.parse_box(sport, year, gender, league, k, v, stage, url, region)
        except (ValueError, KeyError, AttributeError):
            continue
        if not event:
            continue
        stats = {}
        if sport == 'handball':
            for field, label in [('twomin', '2min penalties'), ('yellow', 'Yellow cards'), ('red', 'Red cards')]:
                pair = [v.get(field+str(i), '') for i in (1, 2)]
                if all(re.fullmatch(r'\d{1,2}', s) for s in pair):
                    stats[label] = list(map(int, pair))
        if sport == 'rugby':
            stats = rugby_stats(v, event['score'])
        if stats:
            event['stats'] = stats
        if sport == 'rugby' and league in ('The Rugby Championship', 'Tri Nations Series'):
            event['home'] = 'unknown'
        yield event


def snooker(doc, year, url):
    for t in doc.xpath('//table[contains(@class,"wikitable")]'):
        heading = t.xpath('preceding::*[self::h3 or self::h2][1]')
        if not heading or solo.tx(heading[0]) not in ('Calendar', 'Main tour', 'World Snooker Tour'):
            continue
        rows = t.xpath('.//tr')
        head = [solo.tx(x).replace('Tournament name', 'Tournament') for x in rows[0].xpath('./th')]
        if not {'Finish', 'Tournament', 'Winner', 'Runner-up', 'Score'} <= set(head):
            continue
        for tr in rows[1:]:
            cells = tr.xpath('./td')
            if len(head) != len(cells):
                continue
            m = dict(zip(head, cells))
            league = solo.tx(m['Tournament']).rstrip('‡†* ')
            score = re.fullmatch(r'(\d{1,2})\s*[–-]\s*(\d{1,2})', solo.tx(m['Score']))
            if not score or int(score[1]) <= int(score[2]) or re.search('Doubles|World Cup|Teams|Pairs', league, re.I):
                continue
            a, b = solo.entrant(m['Winner']), solo.entrant(m['Runner-up'])
            if not a or not b or a[1] == b[1]:
                continue
            years = {int(k[:4]) for link in m['Tournament'].xpath('.//a')
                     if re.match(r'\d{4}_', k := solo.bwf.article(link))}
            if len(years) != 1 or not years <= {year, year+1}:
                continue
            try:
                date = dt.datetime.strptime(solo.tx(m['Finish'])+' '+str(years.pop()), '%d %b %Y').date()
            except ValueError:
                continue
            if dt.date(year, 5, 1) <= date <= dt.date(year+1, 6, 30):
                yield solo.row(WIKI, date.isoformat(), league, a[0], b[0], 'sn:'+a[1], 'sn:'+b[1],
                               [int(score[1]), int(score[2])], source=url, round='F',
                               season=f'{year}/{(year+1)%100:02}', level='Main tour')


def tabletennis(doc, year, url):
    for t in doc.xpath('//table[contains(@class,"wikitable")]'):
        if not solo.tx(t).startswith('Date Tournament Champions Runners-up'):
            continue
        lines = [tr.xpath('./td') for tr in t.xpath('.//tr')]
        day = ''
        for i, cells in enumerate(lines):
            if len(cells) == 4:
                day = solo.end_day(solo.tx(cells[0]), year)
                until = i+int(cells[0].get('rowspan', 1))
            if not day or i >= until or len(cells) not in (3, 4):
                continue
            event = cells[-3]
            height = int(event.get('rowspan', 1))
            if height not in (4, 8, 10) or i+height > len(lines) or i+height > until:
                continue
            header = solo.tx(event)
            league = re.split(r'\s*\((?:Draw|Report)\)| Host:| Location:', header)[0].strip()
            category = re.search(r'Category: (.+?)(?: Prize| Draw| Surface|$)', header)
            level = category[1] if category and len(category[1]) < 50 else ''
            for j, sex in enumerate(('men', 'women', 'men', 'women', 'mixed')[:height//2]):
                pair, s = lines[i+2*j][-2:], lines[i+2*j+1]
                if len(pair) != 2 or len(s) != 1:
                    continue
                a, b = [solo.entrant(c, 1 if j < 2 else 2) for c in pair]
                games = solo.tt_score(solo.tx(s[0]))
                if not a or not b or a[1] == b[1] or not games:
                    continue
                wins = sum(x > y for x, y in games)
                prefix = 'wiki:tabletennis:'+sex+':'
                yield solo.row(WIKI, day, league, a[0], b[0], prefix+a[1], prefix+b[1],
                               [wins, len(games)-wins], level=level, round='F', gender=sex, periods=games,
                               source=url, discipline='singles' if j < 2 else 'doubles')



def badminton_events(doc, year):
    for table in doc.xpath('//table[contains(@class,"wikitable")]'):
        if not solo.tx(table).startswith('Tour Official title'):
            continue
        for tr in table.xpath('.//tr'):
            cells = tr.xpath('./td')
            if len(cells) != 8:
                continue
            links = [solo.bwf.article(a) for a in cells[7].xpath('./a')]
            if len(links) != 1 or not re.fullmatch(str(year)+r'_[\w()–-]*Series[\w()–-]*', links[0]):
                continue
            try:
                day = dt.datetime.strptime(solo.tx(cells[5])+' '+str(year), '%B %d %Y').date().isoformat()
            except ValueError:
                continue
            yield links[0], solo.tx(cells[1]), day


def badminton(doc, league, day, url):
    for table in doc.xpath('//table[@data-mw]'):
        h = table.xpath('preceding::h2[1]')
        if not h:
            continue
        heading = solo.tx(h[0]).lower()
        m = re.fullmatch(r"(men's|women's|mixed) (singles|doubles)", heading)
        if not m:
            continue
        sex, discipline = m[1].removesuffix("'s"), m[2]
        n = 1 if discipline == 'singles' else 2
        for part in json.loads(table.get('data-mw')).get('parts', []):
            if not isinstance(part, dict) or 'template' not in part:
                continue
            params = part['template']['params']
            v = {k.lower(): data.get('wt', '').strip().strip("'") for k, data in params.items()}
            if v.get('rd2', '').lower() not in ('final', 'finals'):
                continue
            sides = []
            for j in (1, 2):
                raw = v.get(f'rd2-team{j}', '')
                players = sorted(x.strip().replace('_', ' ') for x in re.findall(r'\[\[([^|\]]+)(?:\|[^\]]*)?\]\]', raw))
                if len(players) != n or len(set(players)) != n or any(not p or ':' in p for p in players):
                    break
                sides.append(' / '.join(players))
            if len(sides) != 2 or sides[0] == sides[1]:
                continue
            games = [[v.get(f'rd2-score{j}-{i}', '') for j in (1, 2)] for i in (1, 2, 3)]
            if games[2] == ['', '']:
                games.pop()
            score = 'Score: '+', '.join('-'.join(g) for g in games)
            if not solo.bwf.scores(score):
                games = [g[::-1] for g in games]
                sides.reverse()
            parsed = solo.bwf.scores('Score: '+', '.join('-'.join(g) for g in games))
            if not parsed:
                continue
            prefix = f'wiki:badminton:{sex}:{discipline}:'
            keys = [prefix+solo.digest(name) for name in sides]
            level = 'Super Series Premier' if 'Premier' in league else 'Super Series Finals' if 'Finals' in league else 'Super Series'
            yield solo.row(WIKI, day, league, *sides, *keys, [2, len(parsed)-2], level=level,
                           round='F', gender=sex, discipline=discipline, periods=parsed, source=url)


def source(name, url, title):
    if name == WIKI:
        return solo.wiki_source(name, url, title+' · ผลรอบชิงใช้วันสิ้นสุดตามตารางเมื่อไม่มีเวลาเริ่ม')
    return dict(name=name, url=url, note='Lichess broadcasts · '+title+' · CC BY-SA 4.0 · คัดรายการที่มีรหัส FIDE และ Elo ทั้งคู่ '
                'นับจำนวนตาที่บันทึกเฉพาะบรรทัดหลักใน PGN ไม่รวมคำอธิบาย '+team.CC)


def pages(cache, sport, download):
    if sport == 'chess':
        for month in MONTHS:
            url = f'https://database.lichess.org/broadcast/lichess_db_broadcast_{month}.pgn.zst'
            path = lookup(cache/(month+'.zst'), url, download)
            games = list(chess_rows(path, month))
            if not games:
                raise ValueError('empty PGN '+month)
            yield source(CHESS, url, month), games
        return
    for item in editions():
        name, year, gender, league, region, slug = item
        if sport != name:
            continue
        path = lookup(cache/(slug+'.html'), wiki_url(slug), download)
        doc, url, title = dated(path, slug)
        if sport == 'badminton':
            if title != f'{year} BWF Super Series':
                raise ValueError('invalid season '+slug)
            yield source(WIKI, url, title), []
            for event, competition, day in badminton_events(doc, year):
                file = lookup(cache/(event+'.html'), wiki_url(event), download)
                detail, ref, event_title = dated(file, event)
                if not event_title.startswith(f'{year} '):
                    continue
                games = list(badminton(detail, competition, day, ref))
                if games:
                    yield source(WIKI, ref, event_title), games
            continue
        if sport in ('tabletennis', 'snooker'):
            if not title.startswith(f'{year}'):
                continue
            games = list((tabletennis if sport == 'tabletennis' else snooker)(doc, year, url))
        else:
            games = list(team_rows(path, item))
        if games:
            yield source(WIKI, url, title), games


def build(cache, sport, download):
    games, sources = {}, []
    old = covered(sport)
    for src, entries in pages(cache, sport, download):
        sources.append(src)
        for r in entries:
            if old and already_known(r, old):
                continue
            r['provider'] = src['name']
            if r['date'] >= team.VALID_TO or any(not r[k].strip() or len(r[k]) > 500 for k in ('a', 'b', 'id', 'ak', 'bk', 'league')):
                continue
            identity = r['id']
            if identity in games:
                prior = games[identity]
                if not prior or any(r.get(k) != prior.get(k) for k in ('ak', 'bk', 'score', 'periods', 'stats')):
                    games[identity] = None
            else:
                games[identity] = r
    rows = sorted((r for r in games.values() if r), key=lambda r: (r['date'], r['id']), reverse=True)
    if not 1 <= len(rows) <= 210000:
        raise ValueError('bad row count '+sport)
    return dict(sport=sport, sources=sources, rows=rows)


def previous_month(today):
    return (today.replace(day=1) - dt.timedelta(days=1)).strftime('%Y-%m')


def recent(cache, out, sport, download, today):
    """Update a historical pack without refetching its old editions or discarding evidence."""
    old_path = out/f'free-{sport}.json.gz'
    if not old_path.exists():
        old_path = DATA/old_path.name
    doc = json.loads(gzip.decompress(old_path.read_bytes()))
    if doc.get('sport') != sport or not doc.get('rows'):
        raise ValueError('missing verified history '+sport)
    rows = {r['id']: r for r in doc['rows']}
    if len(rows) != len(doc['rows']):
        raise ValueError('ambiguous previous archive')
    known = {entry['url'] for entry in doc['sources']}

    old = covered(sport)

    def append(src, games):
        for row in games:
            if row['date'] >= today.isoformat() or (old and already_known(row, old)):
                continue
            row['provider'] = src['name']
            prior = rows.get(row['id'])
            if prior:
                if any(prior.get(k) != row.get(k) for k in ('ak', 'bk', 'score', 'periods')):
                    raise ValueError('conflicting historical result '+sport)
                continue
            rows[row['id']] = row
            if src['url'] not in known:
                doc['sources'].append(src)
                known.add(src['url'])

    if sport == 'chess':
        month = previous_month(today)
        url = f'https://database.lichess.org/broadcast/lichess_db_broadcast_{month}.pgn.zst'
        if month > MONTHS[-1] and url not in known:
            path = lookup(cache/(month+'.zst'), url, download)
            batch = list(chess_rows(path, month))
            if not batch:
                raise ValueError('no verified games '+month)
            append(source(CHESS, url, month), batch)
    else:
        for item in recent_editions(today.year):
            if sport != item[0]:
                continue
            slug = item[-1]
            path = cache/(slug+'.html')
            if download:
                try:
                    retrieve(path, wiki_url(slug))
                except urllib.error.HTTPError as exc:
                    if exc.code != 404:
                        raise
                    continue
                finally:
                    time.sleep(1)
            if not path.exists():
                continue
            _, url, title = dated(path, slug)
            append(source(WIKI, url, title), team_rows(path, item))
    if len(rows) > 210000:
        raise ValueError('split archive before adding more rows')
    if len(rows) == len(doc['rows']):
        # Copy the exact previous release when staging in a new directory, including its timestamp.
        if old_path.parent != out:
            temp = out/(old_path.name+'.tmp')
            temp.write_bytes(old_path.read_bytes())
            temp.replace(out/old_path.name)
    else:
        doc['rows'] = sorted(rows.values(), key=lambda r: (r['date'], r['id']), reverse=True)
    return doc


def write(out, doc):
    doc = {k: v for k, v in doc.items() if k != 'generatedAt'}
    path = out/f"free-{doc['sport']}.json.gz"
    if path.exists():
        old = json.loads(gzip.decompress(path.read_bytes()))
        old.pop('generatedAt', None)
        if doc == old:
            return
        if len(doc['rows']) < len(old['rows'])*.95:
            raise ValueError('suspicious archive regression '+doc['sport'])
    doc['generatedAt'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    blob = gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode(), mtime=0)
    if len(blob) > 16_000_000:
        raise ValueError('oversized pack '+doc['sport']+' '+str(len(blob)))
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(blob)
    tmp.replace(path)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--cache', required=True, type=Path)
    cli.add_argument('--out', type=Path, default=DATA)
    cli.add_argument('--download', action='store_true')
    cli.add_argument('--sport', choices=SPORTS)
    cli.add_argument('--recent', action='store_true')
    args = cli.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    for sport in [args.sport] if args.sport else SPORTS:
        if args.recent and sport not in ('volleyball', 'rugby', 'futsal', 'chess'):
            continue
        doc = recent(args.cache, args.out, sport, args.download, dt.date.today()) if args.recent else build(args.cache, sport, args.download)
        write(args.out, doc)
        print(sport, len(doc['rows']), len(doc['sources']), flush=True)


if __name__ == '__main__':
    main()
