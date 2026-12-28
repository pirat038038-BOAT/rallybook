"""Build a Rugby Union/League archive from Vig Archive's Kaggle release."""
import argparse
import collections
import csv
import datetime as dt
import gzip
import io
import json
from pathlib import Path
import urllib.request
import zipfile

if __package__:
    from .free_america import LICENSE
    from . import free_rugby_players
else:
    from free_america import LICENSE
    import free_rugby_players

REF = 'archangel0x01/rugby-results-closing-odds-and-match-stats'
API = 'https://www.kaggle.com/api/v1/datasets/'
PROVIDER = 'Vig Archive · Rugby'
MARKETS = {'1x2': '1x2', 'moneyline': 'ml', 'spread': 'ah', 'total': 'ou'}
LABELS = {
    'tries': 'Tries', 'conversion_goals': 'Conversions', 'penalty_goals': 'Penalty goals',
    'tackles': 'Tackles', 'missed_tackles': 'Missed tackles', 'metres': 'Metres',
    'passes': 'Passes', 'possession': 'Possession (%)',
    'pc_possession_first': 'Possession H1 (%)', 'pc_possession_second': 'Possession H2 (%)',
    'yellow_cards': 'Yellow cards', 'red_cards': 'Red cards', 'scrums_won': 'Scrums won',
    'lineouts_won': 'Lineouts won', 'penalties_conceded': 'Penalties conceded'}
NOTE = ('MIT · archangel0x01 · Vig Archive · สกอร์รวมต่อเวลา ราคา 1X2 วัด 80 นาที '
        'จึงงดตัดสินผลราคา ใช้ราคาเส้นที่ยังเปิดอยู่จาก closing_odds สูงสุดสองเจ้าต่อตลาด '
        'ราคาแรกที่พบใช้ลำดับ 0 เทียบกับการเปลี่ยนราคาปิดครั้งสุดท้ายก่อนแข่งที่เส้นเดิม '
        'เหย้าอิงทีมแรกตามต้นทาง ชื่อรายการตามฤดูกาล')


def utc(value):
    try:
        return len(value) == 20 and value.endswith('Z') and dt.datetime.fromisoformat(
            value[:-1]).isoformat() == value[:-1]
    except ValueError:
        return False


def game(row, now):
    start = row['start_time_utc']
    date = dt.date.fromisoformat(row['date']).isoformat()
    if date > now[:10] or start and (not utc(start) or start >= now):
        return
    a, b = row['home_team'].strip(), row['away_team'].strip()
    code = row['sport']
    league = row['competition'].strip()
    if not a or not b or not league or a.casefold() == b.casefold() or code not in ('union', 'league'):
        return
    if not all(row[x].isdigit() for x in ('home_score', 'away_score')):
        return
    score = [int(row[x]) for x in ('home_score', 'away_score')]
    if not sum(score) or max(score) > 10000:
        return
    gender = 'women' if 'women' in league.lower() else 'unknown'
    prefix = 'vig-rugby:' + code + ':' + gender + ':'
    return dict(provider=PROVIDER, id='vig-rugby-' + row['game_id'], date=date,
                start=start, time=start[11:16], league=league, season=row['season'],
                home='a', a=a, b=b, ak=prefix+a.casefold(), bk=prefix+b.casefold(),
                score=score, gender=gender, discipline='teams', category='Rugby ' + code,
                periods=[], quotes=[], stats={})


def team_stats(game_row, sides):
    if set(sides) != {'home', 'away'}:
        return {}
    stats = {}
    for col, label in LABELS.items():
        try:
            pair = [float(sides[key][col]) for key in ('home', 'away')]
        except (ValueError, KeyError):
            continue
        if 'possession' in col:
            if min(pair) > 0 and abs(sum(pair) - 1) < .011:
                stats[label] = [round(v * 100, 2) for v in pair]
        elif all(v.is_integer() and 0 <= v < 10000 for v in pair):
            stats[label] = [int(v) for v in pair]
    scoring = ['Tries', 'Conversions', 'Penalty goals']
    weights = (5, 2, 3) if game_row['category'] == 'Rugby union' else (4, 2, 2)
    if any(sum(stats.get(k, (0, 0))[i] * w for k, w in zip(scoring, weights)) > score
           for i, score in enumerate(game_row['score'])):
        for key in scoring:
            stats.pop(key, None)
    # Earlier feeds expose blocks of zeros even when no play statistics exist.
    detailed = min(stats.get('Passes', [0])) > 0 and min(stats.get('Tackles', [0])) > 0
    scored = any(sum(stats.get(k, [])) for k in scoring)
    return {k: v for k, v in stats.items() if sum(v) or (k in scoring and scored) or
            (detailed and k in ('Red cards', 'Yellow cards', 'Missed tackles'))}


def quote(market, line, values):
    try:
        h, d, a, o, u = values
        if market in ('ou', 'ah'):
            line = float(line)
            if not (line * 4).is_integer() or abs(line) > 10000 or market == 'ou' and line < 0:
                return
        elif line:
            return
        else:
            line = None
        prices = [float(x) for x in ((o, u) if market == 'ou' else
                                     (h, d, a) if market == '1x2' else (h, a))]
        if all(1 < v < 100000 for v in prices):
            return line, prices
    except ValueError:
        return


def add_quotes(rows, history, closes):
    first = {}
    for r in history:
        gid, book, raw, seq, when, line, *values = r
        market = MARKETS[raw]
        if seq != '0' or gid not in rows or not utc(when) or when >= rows[gid]['start']:
            continue
        parsed = quote(market, line, values)
        if parsed:
            key = gid, book, market, parsed[0]
            first[key] = None if key in first else (when, parsed[1])

    choices = collections.defaultdict(dict)
    for r in closes:
        gid, book, raw, line = r[:4]
        when, active = r[9:]
        if active != 'True' or gid not in rows or not book.strip():
            continue
        if when and (when >= rows[gid]['start'] or not utc(when)):
            continue
        market = MARKETS[raw]
        parsed = quote(market, line, r[4:9])
        if not parsed:
            continue
        line, prices = parsed
        observed = first.get((gid, book, market, line))
        if observed and observed[0] >= when:
            observed = None
        rank = (not observed, not when, book.lower() not in ('bet365', 'pinnacle'),
                abs(prices[0] - prices[-1]), book, line)
        best = choices[gid, market]
        if book not in best or rank < best[book][0]:
            best[book] = (rank, when, prices, observed)
            if len(best) > 2:
                del best[max(best, key=lambda k: best[k][0])]

    for (gid, market), books in choices.items():
        for rank, when, prices, observed in sorted(books.values()):
            q = dict(market=market, book=rank[-2], line=rank[-1], at=None,
                     unit=None, period='ft', ungraded=True)
            quotes = rows[gid]['quotes']
            quotes.append(dict(q, phase='archiveClose', prices=prices, observedAt=when or None))
            if observed:
                quotes.append(dict(q, phase='archiveFirst', prices=observed[1], observedAt=observed[0]))
                quotes.append(dict(q, phase='archiveLast', prices=prices, observedAt=when))


def build(z, now):
    def read(table):
        return io.TextIOWrapper(z.open(table + '.csv'), encoding='utf-8-sig', newline='')

    rows = {}
    for r in csv.DictReader(read('games')):
        entry = game(r, now)
        if entry:
            if r['game_id'] in rows:
                raise ValueError('Duplicate game id')
            rows[r['game_id']] = entry

    stats = collections.defaultdict(dict)
    for r in csv.DictReader(read('team_match_stats')):
        if r['side'] in stats[r['game_id']]:
            raise ValueError('Duplicate team statistics')
        stats[r['game_id']][r['side']] = r
    for gid, sides in stats.items():
        if gid in rows:
            rows[gid]['stats'] = team_stats(rows[gid], sides)
    del stats

    history, closes = csv.reader(read('odds_history')), csv.reader(read('closing_odds'))
    base = ['game_id', 'bookmaker', 'market']
    odds = ['line', 'home_odds', 'draw_odds', 'away_odds', 'over_odds', 'under_odds']
    if (next(history) != base + ['sequence', 'quote_time_utc'] + odds or
            next(closes) != base + odds + ['last_update_utc', 'line_active']):
        raise ValueError('Unexpected price schema')
    add_quotes(rows, history, closes)
    return list(rows.values())


def fetch(route):
    with urllib.request.urlopen(API + route + '/' + REF, timeout=120) as stream:
        data = stream.read(100_000_001)
        if len(data) > 100_000_000:
            raise ValueError('Response too large')
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    meta = args.cache / 'rugby-re.meta'
    archive = args.cache / 'rugby-re.zip'
    metadata = fetch('view') if args.download else meta.read_bytes()
    info = json.loads(metadata)
    if info['ref'] != REF or info['licenseName'] != 'MIT':
        raise ValueError('Check current Kaggle dataset or licence')
    if args.download:
        temp = archive.with_suffix('.part')
        temp.write_bytes(fetch('download'))
        with zipfile.ZipFile(temp) as z:
            if z.testzip():
                raise ValueError('Invalid ZIP')
        temp.replace(archive)
        meta.write_bytes(metadata)

    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    with zipfile.ZipFile(archive) as z:
        rows = build(z, now)
    src = dict(name=PROVIDER, url='https://www.kaggle.com/datasets/' + REF,
               note=NOTE, license=LICENSE, version=info['currentVersionNumber'])
    counts = collections.Counter((q['phase'], q['market']) for r in rows for q in r['quotes'])
    print('Results', len(rows), 'with team stats', sum(bool(r['stats']) for r in rows),
          'with odds', sum(bool(r['quotes']) for r in rows), 'with observations',
          sum(any(q['phase'] == 'archiveFirst' for q in r['quotes']) for r in rows), counts)
    doc = dict(sport='rugby', generatedAt=now, sources=[src], rows=rows)
    data = json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    compressed = gzip.compress(data, compresslevel=6, mtime=0)
    if (len(rows) < 28000 or counts['archiveFirst', '1x2'] < 4000 or
            len(data) > 180_000_000 or len(compressed) > 16_000_000):
        raise ValueError('Check archive size and coverage before publishing')
    target = args.out / 'vig-rugby.json.gz'
    print('bytes', len(data), 'gzip', len(compressed))
    temp = target.with_suffix('.part')
    temp.write_bytes(compressed)
    temp.replace(target)
    free_rugby_players.save(archive, args.out)


if __name__ == '__main__':
    main()
