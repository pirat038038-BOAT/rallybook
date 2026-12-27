"""Create isolated archive packs from a pinned public CSV and local Center evidence.
Download the archive from API below and pass its path as the sole argument.
No scheduled fixtures, post-match price timestamps or guessed opening prices.
"""
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import sys
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

DIST = Path(__file__).resolve().parents[2] / 'dist'
SLUG = 'nazarini/2026-global-multi-sport-results-odds-and-tv-rights'
API = 'https://www.kaggle.com/api/v1/datasets/download/' + SLUG
SITE = 'https://www.kaggle.com/datasets/' + SLUG
DIGEST = 'd3aaa8e561eb61e5538b50f8f4b3c1c9b7cd99110341ecffd4db9b46ea01e920'
SPORTS = {'tennis', 'basketball', 'volleyball', 'tabletennis', 'badminton',
          'hockey', 'baseball', 'americanfootball', 'mma', 'boxing'}
RACKET = {'tennis', 'badminton', 'tabletennis'}
SETS = RACKET | {'volleyball', 'beachvolleyball'}
FIGHTS = {'mma', 'boxing'}
THAI = dt.timezone(dt.timedelta(hours=7))
PROVIDER = 'TVEvents · 2026'
NOTE = ('TVEvents.org / Live2Sport LLC · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · '
        'คัดผลและแปลงเวลาเป็นวันไทย แยกปีปฏิทิน ราคาปิดรวมของตลาด ไม่มีเวลาบันทึก '
        'ใช้ชื่อผู้แข่งขันตามแหล่ง ชื่อสะกดต่างกันอาจแยกกัน ชื่อซ้ำอาจรวมกัน')


def slug(v):
    return ' '.join(unicodedata.normalize('NFC', v).casefold().split())


def short(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s).casefold() if c.isalnum())


def winner(title, a, b):
    """Require unique surname plus first initial, never infer winner from order."""
    m = re.fullmatch(r"(.+?) ([^\W\d_])\.\s*(?:win|-\s*(.+))", title, re.I)
    if not m:
        return
    sides = [k for k, name in [('w', a), ('l', b)] if len(name.split()) > 1 and
             short(m[1]) == short(' '.join(name.split()[1:])) and short(m[2]) == short(name[:1])]
    if len(sides) != 1:
        return
    detail = m[3] or ''
    if detail and not re.search(r'\b(KO|TKO|Submission|Decision|points|DQ)\b', detail, re.I):
        return
    if re.search('draw|cancel|contest|dispute|retired|overturn', detail, re.I):
        return
    rd = re.search(r'\b(\d+)(?:st|nd|rd|th) Round', detail, re.I)
    method = re.sub(r'^\d+(?:st|nd|rd|th) Round\s*', '', detail)
    return sides[0], method, rd[1] if rd else ''


def periods(s, text, score):
    clean = re.sub(r'<sup>[0-9]+</sup>', '', text)
    if not re.fullmatch(r'\(\d+:\d+(?:, \d+:\d+){1,39}\)', clean):
        return []
    p = [[int(x) for x in t.split(':')] for t in clean[1:-1].split(', ')]
    if s in SETS:
        if any(x == y for x, y in p) or (p[-1][0] > p[-1][1]) != (score[0] > score[1]):
            return []
        x = sum(a > b for a, b in p)
        return p if [x, len(p)-x] == score else []
    if len(p) < {'basketball': 2, 'americanfootball': 4, 'hockey': 3, 'baseball': 5}.get(s, 2):
        return []
    if s == 'basketball' and len(p) == 3:
        return []
    return p if [sum(v) for v in zip(*p)] == score else []


def prices(r, s):
    keys = ['odds_home', 'odds_away']
    if r['odds_draw']:
        if s != 'hockey':
            return []
        keys.insert(1, 'odds_draw')
    try:
        v = [float(r[k]) for k in keys]
    except (KeyError, ValueError, TypeError):
        return []
    if not all(1 < x < 10000 for x in v) or not .95 <= sum(1/x for x in v) <= 1.4:
        return []
    return [dict(book='TVEvents · รวม', phase='archiveClose', market='1x2' if len(v) == 3 else 'ml',
                 prices=v, period='ft', unit=None, line=None, at=None)]


def game(r, sport):
    mid = r['match_id']
    a, b, league = [r[k].strip() for k in ('home_team', 'away_team', 'league')]
    if not mid.isdigit() or not a or not b or not league or slug(a) == slug(b):
        return
    if any(re.search(r'[<>\x00-\x1f]|^[-=+@]', v) for v in (a, b, league)):
        return
    start = dt.datetime.fromisoformat(r['kickoff_utc'].replace('Z', '+00:00'))
    if not start.tzinfo or not '2026-01-01' <= start.date().isoformat() <= '2026-12-08':
        return
    when = start.astimezone(THAI)
    final = r['final_score']
    detail, outcome, method, rd = '', '', '', ''
    extra = re.fullmatch(r'(\d+):(\d+) (OT|AET|penalties)', final)
    regulation = sport == 'hockey' and bool(r['odds_draw'])
    if extra and sport in {'hockey', 'basketball', 'americanfootball'}:
        score = [int(extra[1]), int(extra[2])]
        breakdown = re.sub(r'^\(\d+:\d+\) ', '', r['score_breakdown'])
        split = periods(sport, breakdown, score)
        length = 3 if sport == 'hockey' else 4
        if len(split) <= length or score[0] == score[1]:
            return
        reg = [sum(x) for x in zip(*split[:length])]
        if reg[0] != reg[1]:
            return
        if regulation:
            score, split = reg, split[:length]
            detail = 'เสมอเมื่อครบ 3 พีเรียด ตัดต่อเวลาและดวลจุดโทษออก'
        else:
            detail = 'รวมช่วงตัดสินตามต้นทาง'
    elif sport in FIGHTS:
        found = winner(final, a, b)
        if not found:
            return
        outcome, method, rd = found
        score, split = None, []
    else:
        if not re.fullmatch(r'\d{1,3}:\d{1,3}', final):
            return
        score = [int(r['home_score']), int(r['away_score'])]
        h, v = score
        if final != f'{h}:{v}' or r['outcome'] != ('H' if h > v else 'A' if h < v else 'D'):
            return
        if sport in SETS and h == v:
            return
        split = periods(sport, r['score_breakdown'], score)
        if sport in SETS and not split:
            return
        if sport == 'hockey' and r['odds_draw'] and len(split) != 3:
            return
    singles = sport in RACKET | FIGHTS
    discipline = 'teams' if not singles else 'doubles' if '/' in a and '/' in b else 'singles'
    gender = 'women' if re.search(r'\b(WTA|WCBA|WNBA|Women|Ladies)\b', league, re.I) else (
        'men' if re.search(r'\b(ATP|Men)\b', league, re.I) else 'unknown')
    # Country fields such as 'Itf' are event groups, not reliable participant nationalities.
    country = r['country'] if not singles else ''
    def identity(name):
        return '|'.join(['tv', sport, gender, discipline, '' if singles else country, slug(name)])
    return dict(id='tv-'+mid, provider=PROVIDER + (' · 3 พีเรียด' if regulation else ''), date=when.date().isoformat(), time=when.strftime('%H:%M'),
                start=r['kickoff_utc'], a=a, b=b, ak=identity(a), bk=identity(b),
                home='unknown' if singles else 'a', country=country, league=league,
                season=str(when.year), gender=gender, discipline=discipline, kind='unknown',
                level='', surface='', round=rd, method=method, detail=detail, outcome=outcome,
                score=score, periods=split, quotes=prices(r, sport),
                source=r['match_url'] if r['match_url'].startswith('https://tvevents.org/') else SITE)


def save(prefix, s, rows, sources):
    ids = Counter((r['provider'], r['id']) for r in rows)
    def key(r):
        return (r['provider'], r['date'], r['time'], tuple(sorted([r['ak'], r['bk']])))
    slots = Counter(map(key, rows))
    good = [r for r in rows if ids[r['provider'], r['id']] == slots[key(r)] == 1]
    good.sort(key=lambda r: (r['date'], r['time'], r['id']), reverse=True)
    if not good:
        raise ValueError(s)
    doc = dict(sport=s, generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
               rows=good, sources=sources)
    target = DIST / 'research-data' / (prefix + '-' + s + '.json.gz')
    target.write_bytes(gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode(), 7, mtime=0))
    print(prefix, s, len(good), sum(bool(r['quotes']) for r in good), sum(bool(r['periods']) for r in good), flush=True)


def tv(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError('Unreviewed dataset')
    groups = defaultdict(list)
    with zipfile.ZipFile(path) as z:
        with io.TextIOWrapper(z.open('tvevents_global_sports_matches_2026.csv'), encoding='utf-8-sig', newline='') as fp:
            for r in csv.DictReader(fp):
                sport = r['sport'].replace(' ', '')
                if sport not in SPORTS:
                    continue
                row = game(r, sport)
                if row:
                    groups[sport].append(row)
    for sport in sorted(SPORTS):
        note = NOTE
        if sport not in FIGHTS | RACKET:
            note += ' · เหย้าและเยือนตามคอลัมน์ทีมของต้นทาง ไม่ยืนยันสนามจริงหรือสนามกลาง'
        if sport == 'hockey':
            note += ' · 1X2 ใช้ผลเมื่อจบ 3 พีเรียดก่อนต่อเวลา แยกจากราคาสองทางที่อิงผลจบ'
        if sport in FIGHTS:
            note += ' · คัดชื่อย่อและนามสกุลผู้ชนะที่ระบุฝ่ายได้เพียงคนเดียว'
        save('consensus', sport, groups[sport], [dict(name=n, url=SITE, note=note) for n in sorted({r['provider'] for r in groups[sport]})])


def center():
    for sport, files in [('tabletennis', ['TT', 'TT-international']), ('beachvolleyball', ['BV', 'BV-international'])]:
        rows, sources = [], {}
        for filename in files:
            doc = json.loads(gzip.decompress((DIST / 'center-feeds' / (filename + '.json.gz')).read_bytes()))
            for m in doc['matches']:
                if m.get('status') != 'completed' or not m.get('score') or m['score'][0] == m['score'][1]:
                    continue
                if not all(m.get(k) for k in ('aId', 'bId', 'source', 'competition', 'a', 'b', 'id')):
                    continue
                if m['aId'] == m['bId'] or slug(m['a']) == slug(m['b']):
                    continue
                provider = m['provider'] + ' · Sports Center'
                if m['provider'] == 'Wikipedia':
                    continue  # Already covered in the primary archive.
                p = m.get('periods') or []
                if p:
                    text = '('+', '.join(f'{x}:{y}' for x,y in p)+')'
                    p = periods(sport, text, m['score'])
                gender = (m.get('gender') or 'unknown').lower()
                discipline = m.get('discipline') or ('doubles' if sport == 'beachvolleyball' else 'unknown')
                prefix = provider+'|'+discipline+'|'+gender+'|'
                rows.append(dict(provider=provider, id=m['id'], a=m['a'], b=m['b'], date=m['date'],
                                 time=m.get('time',''), start=m.get('start',''), ak=prefix+str(m['aId']),
                                 bk=prefix+str(m['bId']), home='a' if m.get('homeAwayVerified') else 'unknown',
                                 country=m.get('country',''),league=m['competition'], season=str(m.get('season','')),
                                 kind='unknown', gender=gender, discipline=discipline, round=m.get('stage',''),
                                 surface='', score=m['score'], periods=p, quotes=[], source=m['source']))
                sources[provider] = dict(name=provider, url='https://'+m['source'].split('/')[2]+'/',
                    note='ผลจบจากคลัง Sports Center แยกรหัสตามแหล่ง เพศ และประเภทการแข่งขัน ตรวจจำนวนเซตหรือเกมก่อนใช้ผลรายช่วง')
        save('center',sport,rows,list(sources.values()))


if __name__ == '__main__':
    center()
    tv(Path(sys.argv[1]))
