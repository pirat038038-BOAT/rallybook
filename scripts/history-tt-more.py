"""Supplementary *dated* TT ranks. Never mix club, regional and singles releases."""
from datetime import date, datetime, timezone
from pathlib import Path
import gzip
import html
import json
import re
import runpy
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
FILE = 'data/history-tt-more/TT.json.gz'
CHECK = 'data/history-tt-more/checkpoint.json.gz'
HISTORY = runpy.run_path(str(ROOT/'scripts/history_ittf.py'))
TODAY = HISTORY['TODAY']
get = HISTORY['get']
packed = HISTORY['packed']
CLUBS = {'tischtennis bundesliga', 'deutscher tischtennis-pokal'}
# Only the German men's club competitions in our feeds use club names.
# "Champions League" in the TT feed contains individual singles matches.
GERMAN = {'1. FC Saarbrücken-TT':'1. FC Saarbrücken TT',
          'Post SV Mühlhausen':'Post SV Mühlhausen 1951 e.V.'}


# Each spelling was manually checked against the official score and exact
# opposing player on multiple dates. Comments identify two WTT result IDs
# with distinct opponents in data/history-ittf/matches.json.gz. Resolve only
# within wtt_matches, where the full match and any provider ID must agree.
WTT_ALIASES = {
    ('Manush SHAH', 'ittf-131879'): 'Manush Utpalbhai Shah',  # 13276118, 13287407
    ('Flavien COTON', 'ittf-144528'): 'Flavien Cotton',  # 13162752, 13296138
    ('Manav THAKKAR', 'ittf-123682'): 'Manav Vikash Thakkar',  # 13188303, 13208826
    ('Camille LUTZ', 'ittf-123550'): 'Camile Lutz',  # 13355201, 13366448
    ('Diya CHITALE', 'ittf-131395'): 'Diya Parag Chitale',  # 13275982, 13353127
    ('CHAN Baldwin', 'ittf-133867'): 'Baldwin Ho Wah Chan',  # 13297288, 13664751
    ('YANG Ha Eun', 'ittf-112368'): 'Haeun Yang',  # 13293718, 13631706
    ('PANG Koen', 'ittf-131912'): 'Yew En Koen Pang',  # 13334832, 13361490
    ('Leonardo IIZUKA', 'ittf-144891'): 'Leonardo Kenzo Iizuka',  # 13666752, 15227503
    ('Matteo MUTTI', 'ittf-120287'): 'Mateo Mutti',  # 14051943, 15542827
    ('Youssef ABDELAZIZ', 'ittf-116723'): 'Youssef Abdel-Aziz',  # 13297026, 13698107
    ('LEE Hoi Man', 'ittf-132320'): 'Karen Man Hoi Lee',  # 13334436, 13345158
    ('Arantxa COSSIO', 'ittf-134356'): 'Arantxa Cossio Aceves',  # 13675734, 14045121
    ('Xia Lian NI', 'ittf-106706'): 'Xialian Ni',  # 14990893, 15013003
    ('Tugay YILMAZ', 'ittf-124639'): 'Turgay Yilmaz',  # 14991605, 15004808
    ('Mattias FALCK', 'ittf-112074'): 'Mattias Karlsson',  # 13335746, 13360262
    ('Barbora VARADY', 'ittf-100868'): 'Barbora Balazova',  # 13668447, 15167485
    ('Truls MOREGARDH', 'ittf-122044'): 'Truls Moregard',  # 17167039, 17171743
    ('Mohamed ELBEIALI', 'ittf-102486'): 'Mohamed El-Beiali',  # 13255707, 13672156
    ('Rares SIPOS', 'ittf-120224'): 'Reres Sipos',  # 13277730, 13289880
    ('Bilal AL RASHDI', 'ittf-202900'): 'Bilal Al Rashidi',  # 13341635, 13360054
    ('CHUA Josh', 'ittf-133850'): 'Josh Shao Han Chua',  # 13700846, 14204405
    ('Frane KOJIC', 'ittf-104760'): 'Frane Tomislav Kojic',  # 15092928, 16069538
    ('Ebrahim GUBRAN', 'ittf-135910'): 'Ebrahim Abdulhakim Gubran',  # 15966780, 16221469
    ('Valeriia SHCHERBATYKH', 'ittf-118685'): 'Valeria Shcherbatykh',  # 14048743, 15993097
    ('CHANG Li Sian', 'ittf-132724'): 'Li Sian Alice Chang',  # 14179258, 16409457
}


def wtt_alias(name, pid):
    return WTT_ALIASES.get((name, pid), '')


# Alternate spellings scoped to individual Scores24 games. Every game was
# checked against https://tabletennis.setkacup.com/api/Tournaments/en?date=2026-12-07
# and the corresponding 2026-12-08 event list. Comments are organizer match
# IDs. Names that differed beyond transcription or a middle initial were
# excluded even if time and score agreed. Shared names must not leak to
# other matches on the same day.
SETKA_MATCHES = {
    ('2026-12-07T00:25:00.000Z', 'Oleksandr V Kovalchuk', 'Oleksandr Dukhovenko', '2 - 3'): ('setka-301', 'Oleksandr Kovalchuk'),  # 859596
    ('2026-12-07T03:25:00.000Z', 'Oleksandr V Kovalchuk', 'Oleksandr Mishchenko', '1 - 3'): ('setka-301', 'Oleksandr Kovalchuk'),  # 859602
    ('2026-12-07T05:25:00.000Z', 'Oleksandr V Kovalchuk', 'Artem Chepurnyi', '1 - 3'): ('setka-301', 'Oleksandr Kovalchuk'),  # 859606
    ('2026-12-07T00:35:00.000Z', 'Dmitriy Kim', 'Yevhenii Sokoltsov', '1 - 3'): ('setka-598', 'Dmytro Kim'),  # 859582
    ('2026-12-07T01:35:00.000Z', 'Dmitriy Kim', 'Vadym Slabyshev', '1 - 3'): ('setka-598', 'Dmytro Kim'),  # 859584
    ('2026-12-07T02:35:00.000Z', 'Dmitriy Kim', 'Andrii Peretiatko', '3 - 2'): ('setka-598', 'Dmytro Kim'),  # 859586
    ('2026-12-07T04:35:00.000Z', 'Dmitriy Kim', 'Serhii Pitsyk', '1 - 3'): ('setka-598', 'Dmytro Kim'),  # 859590
    ('2026-12-07T22:35:00.000Z', 'Dmitriy Kim', 'Andrii Peretiatko', '0 - 3'): ('setka-598', 'Dmytro Kim'),  # 860141
    ('2026-12-07T23:35:00.000Z', 'Dmitriy Kim', 'Mykhailo Skliar', '2 - 3'): ('setka-598', 'Dmytro Kim'),  # 860143
    ('2026-12-07T00:55:00.000Z', 'Viacheslav Kovalenko', 'Oleksandr Mishchenko', '3 - 1'): ('setka-2940', 'Veacheslav Kovalenko'),  # 859597
    ('2026-12-07T01:55:00.000Z', 'Viacheslav Kovalenko', 'Artem Chepurnyi', '1 - 3'): ('setka-2940', 'Veacheslav Kovalenko'),  # 859599
    ('2026-12-07T04:55:00.000Z', 'Viacheslav Kovalenko', 'Oleksandr Dukhovenko', '0 - 3'): ('setka-2940', 'Veacheslav Kovalenko'),  # 859605
    ('2026-12-07T05:35:00.000Z', 'Oleksii Anatoliiovych Kulbach', 'Volodymyr Dunas', '0 - 3'): ('setka-881', 'Oleksii Kulbach'),  # 859850
    ('2026-12-07T10:05:00.000Z', 'Oleksii Anatoliiovych Kulbach', 'Viktor Sydorchuk', '3 - 0'): ('setka-881', 'Oleksii Kulbach'),  # 859859
    ('2026-12-07T06:00:00.000Z', 'Dmitro Kuzmenko', 'Oleksandr Lyman', '2 - 3'): ('setka-1306', 'Dmytro Kuzmenko'),  # 859975
    ('2026-12-07T07:00:00.000Z', 'Dmitro Kuzmenko', 'Oleksandr Ziakun', '0 - 3'): ('setka-1306', 'Dmytro Kuzmenko'),  # 859977
    ('2026-12-07T09:00:00.000Z', 'Dmitro Kuzmenko', 'Oleh Kurylenko', '2 - 3'): ('setka-1306', 'Dmytro Kuzmenko'),  # 859981
    ('2026-12-07T11:00:00.000Z', 'Dmitro Kuzmenko', 'Oleksandr Syksa', '1 - 3'): ('setka-1306', 'Dmytro Kuzmenko'),  # 859985
    ('2026-12-07T12:30:00.000Z', 'Dmitro Kuzmenko', 'Serhii Maliuk', '3 - 0'): ('setka-1306', 'Dmytro Kuzmenko'),  # 859988
    ('2026-12-07T09:55:00.000Z', 'Mykolay Treschetka', 'Mykhailo Vivatenko', '3 - 1'): ('setka-1931', 'Mykola Treshchetka'),  # 859829
    ('2026-12-07T11:25:00.000Z', 'Mykolay Treschetka', 'Hryhoriy Oliynyk', '3 - 1'): ('setka-1931', 'Mykola Treshchetka'),  # 859832
    ('2026-12-07T11:40:00.000Z', 'Volodymir Maksuta', 'Anatolii Nazarov', '3 - 1'): ('setka-132', 'Volodymyr Maksiuta'),  # 859889
    ('2026-12-07T13:10:00.000Z', 'Volodymir Maksuta', 'Oleksandr Zhyrnov', '3 - 1'): ('setka-132', 'Volodymyr Maksiuta'),  # 859892
    ('2026-12-07T14:40:00.000Z', 'Volodymir Maksuta', 'Andrii Derevianko', '1 - 3'): ('setka-132', 'Volodymyr Maksiuta'),  # 859895
    ('2026-12-07T16:10:00.000Z', 'Volodymir Maksuta', 'Evhenii Hrytsenko', '2 - 3'): ('setka-132', 'Volodymyr Maksiuta'),  # 859898
    ('2026-12-07T17:40:00.000Z', 'Volodymir Maksuta', 'Yehor Riadynskyi', '0 - 3'): ('setka-132', 'Volodymyr Maksiuta'),  # 859901
    ('2026-12-07T14:00:00.000Z', 'Maksym Baday', 'Maksym Hubenko', '3 - 1'): ('setka-50', 'Maksym Badai'),  # 860013
    ('2026-12-07T15:00:00.000Z', 'Maksym Baday', 'Andrii Lushchyk', '3 - 0'): ('setka-50', 'Maksym Badai'),  # 860015
    ('2026-12-07T16:30:00.000Z', 'Maksym Baday', 'Ivan Fedoryshyn', '0 - 3'): ('setka-50', 'Maksym Badai'),  # 860018
    ('2026-12-07T17:30:00.000Z', 'Maksym Baday', 'Serhii Chuhai', '3 - 1'): ('setka-50', 'Maksym Badai'),  # 860020
    ('2026-12-07T18:30:00.000Z', 'Maksym Baday', 'Ivan Fedoryshyn', '3 - 0'): ('setka-50', 'Maksym Badai'),  # 860584
    ('2026-12-07T15:25:00.000Z', 'Dmytro Derevynskyi', 'Vitalii Kobets', '3 - 1'): ('setka-666', 'Dmytro Derevinskyi'),  # 859961
    ('2026-12-07T16:25:00.000Z', 'Dmytro Derevynskyi', 'Kostiantyn Hrynenko', '3 - 2'): ('setka-666', 'Dmytro Derevinskyi'),  # 859963
    ('2026-12-07T17:25:00.000Z', 'Dmytro Derevynskyi', 'Danylo Us', '1 - 3'): ('setka-666', 'Dmytro Derevinskyi'),  # 859965
    ('2026-12-07T19:25:00.000Z', 'Dmytro Derevynskyi', 'Oleksandr Melashenko', '3 - 0'): ('setka-666', 'Dmytro Derevinskyi'),  # 859969
    ('2026-12-07T21:25:00.000Z', 'Dmytro Derevynskyi', 'Serhii Khandetskyi', '2 - 3'): ('setka-666', 'Dmytro Derevinskyi'),  # 859973
    ('2026-12-07T15:30:00.000Z', 'Vitalii S Marushchak', 'Vladyslav Mishchenko', '3 - 0'): ('setka-2170', 'Vitalii S. Marushchak'),  # 859924
    ('2026-12-07T16:30:00.000Z', 'Vitalii S Marushchak', 'Oleksandr Strutinskiy', '3 - 2'): ('setka-2170', 'Vitalii S. Marushchak'),  # 860175
    ('2026-12-07T21:00:00.000Z', 'Nazar Kovalchuk', 'Serhii Rak', '1 - 3'): ('setka-258', 'Nazarii Kovalchuk'),  # 860115
    ('2026-12-07T23:00:00.000Z', 'Nazar Kovalchuk', 'Vadym Nechyporuk', '0 - 3'): ('setka-258', 'Nazarii Kovalchuk'),  # 860119
}


def setka_entry(r, side, ids):
    if (r.get('matchProvider') or r.get('provider')) != 'Scores24':
        return
    score = re.fullmatch(r'([0-3]) - ([0-3])', r.get('score') or '')
    if not score or r.get('winner') != ('a' if score[1] > score[2] else 'b'):
        return
    other = 'b' if side == 'a' else 'a'
    result = score[0] if side == 'a' else f'{score[2]} - {score[1]}'
    proof = SETKA_MATCHES.get((r.get('start'), r[side], r[other], result))
    if proof:
        entry = ids.get(proof[0])
        if entry and entry[2] == proof[1]:
            return entry


def match_teams(m, r, book):
    if (m.get('country') != 'Germany' or (m.get('league') or '').casefold() not in CLUBS
            or (m.get('gender') or '').casefold() not in ('men', 'male', 'm')):
        return
    day = r['date']
    if r.get('start'):
        try:
            start = datetime.fromisoformat(r['start'].replace('Z','+00:00'))
            if start.tzinfo:
                day = min(day, str(start.astimezone(timezone.utc).date()))
        except (ValueError, AttributeError):
            return
    issues = book.get('TT-ETTUClubM', {})
    stamp = max((d for d in issues if d < day), default=None)
    if not stamp or (date.fromisoformat(day)-date.fromisoformat(stamp)).days > 38:
        return
    doc = issues[stamp]
    if (doc['date'] != stamp or doc['key'] != 'TT-ETTUClubM' or doc['mode'] != 'official'
            or not re.fullmatch(HISTORY['PDF'], doc['source']) or '..' in doc['source']):
        return
    pair = []
    for side in 'ab':
        name = GERMAN.get(r[side], r[side])
        candidates = [row for row in doc['rows'] if row[2] == name and row[4] == 'GER']
        entry = None
        if len(candidates) == 1:
            n, pid = candidates[0][:2]
            entry = [n, doc['key'], 'ETTU · สโมสรชาย', stamp, doc['source'], 'regional', pid]
        pair.append(entry)
    if not all(pair) or pair[0][-1] != pair[1][-1]:
        return pair


def club_calendar(page):
    links = re.sub(r'<a [^>]*href="([^"]+\.pdf)"[^>]*>', r' \1 ', page)
    lines = ' '.join(html.unescape(re.sub('<[^>]+>', ' ', links)).split())
    for d, month, y, url in re.findall(
            r"(\d{1,2}) (\w+) (20\d\d) ("+HISTORY['PDF']+r") ETTU Clubs Ranking [–-] Men\b", lines):
        dt = datetime.strptime(f'{d} {month[:3]} {y}', '%d %b %Y').date()
        if '..' not in url and date(2024, 8, 1) <= dt <= TODAY:
            yield str(dt), url


def clubs(day, url, text):
    if (not re.search(r"^\s*ETTU MEN'?S CLUBS RANKING\b", text)
            or not re.search(r'POS +CLUB +ASSC +PTS', text[:900])
            or not re.fullmatch(HISTORY['PDF'], url)):
        raise ValueError('Unexpected club document')
    rows = []
    for n, label, country, total in re.findall(
            r'(?m)^ *(\d+) +(.+?) +([A-Z]{3}) +(\d+[.,]\d+) +', text):
        name = ' '.join(label.split())
        rank = int(n)
        if not rank or len(name) > 110 or (rows and rank < rows[-1][0]):
            raise ValueError('Invalid club position')
        rows.append([rank, 'ettu-club-'+country+'-'+name, name, float(total.replace(',', '.')), country])
    if len(rows) < 60 or rows[0][0] != 1 or len({r[1] for r in rows}) != len(rows):
        raise ValueError('Invalid club list')
    # The printed rankings contain ties and gaps. Keep the original POS.
    return dict(key='TT-ETTUClubM', date=day, source=url, mode='official', rows=rows)


def point_order(category, year, raw):
    title, path = {'MS':('mužů','muzi'), 'WS':('žen','zeny')}[category]
    source = f'https://registr.ping-pong.cz/htm/bodoveporadi/{path}/{year}/index.php'
    data = raw.decode('cp1250', errors='replace')
    if f'Bodové pořadí pro Základní žebříček {title} za sezónu {year}/{year+1}' not in data:
        raise ValueError('Wrong ČAST order')
    match = re.search(r'Verze:(?:</b>)?\s*(\d+\.\d+\.\d{4})', data)
    if not match:
        return  # No dependable publication date
    stamp = datetime.strptime(match[1], '%d.%m.%Y').date()
    if stamp > TODAY or stamp.year != year+1:
        raise ValueError('Invalid version date')
    # "N" are supplementary entries and have no standalone printed rank.
    rows = [[int(n), 'cast-points-'+category+'-'+href, html.unescape(label), None, 'CZE']
            for n, href, label in re.findall(
                r'(?i)<TD Align="Right">(\d+)</TD><TD Align="Right"><a href="([^"]+)">([^<]+)</a>', data)]
    if (len(rows) < 100 or rows[0][0] != 1 or any(a[0] > b[0] for a,b in zip(rows,rows[1:]))
            or len({r[1] for r in rows}) != len(rows)):
        raise ValueError('Incomplete ČAST issue')
    return dict(key='TT-CZP'+category, date=str(stamp), source=source, mode='official', rows=rows)


def refresh(read_committed):
    def load(path):
        try:
            raw = read_committed(path)
        except (FileNotFoundError,KeyError):
            raw = None
        return json.loads(gzip.decompress(raw)) if raw else {}

    if load(CHECK).get('checked') == str(TODAY):
        return {}
    book = load(FILE)
    deadline = time.monotonic() + 45
    def retain(doc):
        if doc:
            book.setdefault(doc['key'], {})[doc['date']] = doc

    year = TODAY.year-1 if TODAY.month >= 6 else TODAY.year-2
    for category, path in [('MS','muzi'), ('WS','zeny')]:
        try:
            url = f'https://registr.ping-pong.cz/htm/bodoveporadi/{path}/{year}/index.php'
            retain(point_order(category, year, get(url)))
        except Exception as exc:
            print('Keeping ČAST points', category, type(exc).__name__)
    cache = {}
    for page in HISTORY['ETTU']:
        if time.monotonic() >= deadline:
            break
        try:
            for day, url in club_calendar(get(page).decode()):
                if day in book.get('TT-ETTUClubM', {}) or time.monotonic() >= deadline:
                    continue
                # ETTU explicitly re-releases the same PDF for some months.
                if url not in cache:
                    raw = get(url, 8_000_000)
                    if not raw.startswith(b'%PDF-') or b'%%EOF' not in raw[-1024:]:
                        raise ValueError('Invalid PDF')
                    cache[url] = subprocess.check_output(['pdftotext','-layout','-','-'], input=raw, timeout=10).decode()
                retain(clubs(day,url,cache[url]))
        except Exception as exc:
            print('Keeping ETTU clubs', type(exc).__name__)
    updates = {CHECK: packed({'checked':str(TODAY)})}
    if book:
        updates[FILE] = packed(book)
    return updates


if __name__ == '__main__':
    for name, data in refresh(lambda p:(ROOT/p).read_bytes()).items():
        path = ROOT/name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
        print(name,len(data))
