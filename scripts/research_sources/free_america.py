"""Team results + box scores, explicitly labelled opening/closing markets.

Use --download once to backfill with --cache PATH, then --refresh against an
existing --out directory. Refresh only downloads current-season schedules and
a small batch of verified event odds. A missing optional feed never erases
saved prices; any invalid mandatory archive aborts the backfill.
"""
import argparse
import collections
import concurrent.futures
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import time
import zipfile

if __package__:
    from . import american_archive as us, extra_sports as extra
else:
    import american_archive as us
    import extra_sports as extra

SPORTS = {'basketball': ('nba', 'wnba'), 'hockey': ('nhl',),
          'americanfootball': ('nfl',), 'baseball': ('mlb',)}
NAMES = {'nba': 'NBA', 'wnba': 'WNBA', 'nhl': 'NHL', 'nfl': 'NFL', 'mlb': 'MLB'}
FIRST = {'nba': 2007, 'wnba': 2007, 'nhl': 2010, 'nfl': 1999, 'mlb': 2000}
CODES = {k: k.upper() + ' · ' + v for k, v in {
    'nba': 'SportsDataverse team splits', 'wnba': 'SportsDataverse team splits',
    'nhl': 'SportsDataverse team box', 'mlb': 'Retrosheet team logs',
    'nfl': 'nflverse team stats'}.items()}
KAGGLE = 'https://www.kaggle.com/'
PUBLIC = {
    'nfl': ('nflMIT', 'archangel0x01/nfl-sportsbook-odds-and-results'),
    'mlb': ('mlbMIT', 'archangel0x01/mlb-sportsbook-odds-and-results'),
    'nba': ('2nba', 'archangel0x01/nba-nhl-and-college-basketball-results-and-odds')}
PINNED = {
    'nflMIT': (5, 'accff634fff01acef92d8d92144d47a0373e7624cd15f146c17e17f3c20c9e93'),
    'mlbMIT': (4, '6c6f6fd684348286aa36bdcac5f3b09c809fa6f6fa8be055dfbf59c5ccd12057'),
    '2nba': (3, '761b3c5605fdb2d8e508936870c0f4739731c163fb54ef52a35285f1a5743789')}
BY = ' · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · '
LICENSE = ('MIT · Copyright (c) archangel0x01. Permission is hereby granted, free of charge, to any person obtaining '
           'a copy of this software and associated documentation files (the "Software"), to deal in the Software '
           'without restriction, including without limitation the rights to use, copy, modify, merge, publish, '
           'distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software '
           'is furnished to do so, subject to the following conditions: The above copyright notice and this '
           'permission notice shall be included in all copies or substantial portions of the Software. '
           'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT '
           'NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. '
           'IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, '
           'WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE '
           'SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.')
NFL = dict(zip('ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ OAK PHI PIT SD SEA SF STL TB TEN WAS'.split(),
               ('Arizona Cardinals|Atlanta Falcons|Baltimore Ravens|Buffalo Bills|Carolina Panthers|Chicago Bears|'
                'Cincinnati Bengals|Cleveland Browns|Dallas Cowboys|Denver Broncos|Detroit Lions|Green Bay Packers|'
                'Houston Texans|Indianapolis Colts|Jacksonville Jaguars|Kansas City Chiefs|Los Angeles Rams|'
                'Los Angeles Chargers|Las Vegas Raiders|Miami Dolphins|Minnesota Vikings|New England Patriots|'
                'New Orleans Saints|New York Giants|New York Jets|Oakland Raiders|Philadelphia Eagles|'
                'Pittsburgh Steelers|San Diego Chargers|Seattle Seahawks|San Francisco 49ers|St. Louis Rams|'
                'Tampa Bay Buccaneers|Tennessee Titans|Washington Commanders').split('|'), strict=True))
MLB = dict(extra.MLB, FLO='Florida Marlins', MON='Montreal Expos')
SIDES = ('home', 'away')
TEAMS = dict(nba={'LA Clippers': 'Los Angeles Clippers'},
             nhl={'Montréal Canadiens': 'Montreal Canadiens'},
             nfl={'Washington': 'Washington Commanders', 'Washington Redskins': 'Washington Commanders'},
             mlb={'Cleveland Indians': 'Cleveland Guardians'})


def season_files(slug, year):
    if slug == 'mlb':
        start = year // 10 * 10
        return {{2000: 'rgl0', 2010: 'rgl18', 2020: 'rgl'}.get(start, f'rgl{start}'):
                f'{extra.RETRO}gamelogs/gl{start}_{str(start+9)[-2:]}.zip'}
    if slug == 'nfl':
        return {'nfl': extra.NFL+'schedules/games.csv',
                f'stats-{year}.csv': extra.NFL+f'stats_team/stats_team_week_{year}.csv'}
    if slug == 'nhl':
        keys = {'nhl_schedules': 'nhl_schedule', 'nhl_team_boxscores': 'team_box', 'nhl_scoring': 'scoring'}
    else:
        keys = {f'espn_{slug}_schedules': slug+'_schedule'}
        if slug != 'nba' or year != 2016:
            keys[f'espn_{slug}_game_team_splits'] = 'game_team_splits'
    return {f'{tag}-{year}.csv': us.SD+f'download/{tag}/{name}_{year}.csv' for tag, name in keys.items()}


def download(cache, files):
    cache.mkdir(parents=True, exist_ok=True)
    def get(item):
        name, url = item
        buf = us.fetch(url, 45_000_000)
        if name.endswith('.csv') or name == 'nfl':
            if b'game_id' not in buf.split(b'\n', 1)[0]:
                raise ValueError('missing schedule header')
        elif not zipfile.is_zipfile(io.BytesIO(buf)):
            raise ValueError('expected a ZIP from '+url)
        (cache/name).write_bytes(buf)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(get, files.items()))


def csvs(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def zipped(doc, name):
    if doc.getinfo(name).file_size > 100_000_000:
        raise ValueError('unexpected member size')
    with doc.open(name) as raw, io.TextIOWrapper(raw, encoding='utf-8-sig', newline='') as stream:
        yield from csv.DictReader(stream)


def index(rows, fn):
    result = {}
    for row in rows:
        key = fn(row)
        result[key] = None if key in result else row
    return result


def as_int(s):
    return int(s) if re.fullmatch(r'-?[0-9]{1,5}', str(s)) else None


def stat_pairs(pair, columns):
    result = {}
    if not all(pair):
        return result
    for dest, src in columns.items():
        values = [as_int(r.get(src)) for r in pair]
        if all(n is not None and (n >= 0 or dest in ('passingYards', 'rushingYards')) for n in values):
            result[dest] = values
    return result


def record(slug, mid, day, season, a, b, keys, score, stage, home, start=''):
    dt.date.fromisoformat(day)
    if not all(keys) or keys[0] == keys[1] or not a or not b or a == b or not us.valid_pair(score):
        raise ValueError('invalid team or score')
    ak, bk = [f'free|{slug}|{name}' for name in keys]
    return dict(id=f'{slug}-{mid}', provider=CODES[slug], date=day, time='', start=start, a=a, b=b,
                ak=ak, bk=bk, home=home, league=NAMES[slug], season=str(season), kind='league',
                round=stage, gender='women' if slug == 'wnba' else 'men', discipline='teams',
                score=score, periods=[], quotes=[], stats={}, country='USA / Canada')


def basketball(cache, slug, year):
    src = f'espn_{slug}_'
    splits = {}
    if slug != 'nba' or year != 2016:
        splits = index(csvs(cache/f'{src}game_team_splits-{year}.csv'), lambda r: (r['game_id'], r['team_id']))
    for g in csvs(cache/f'{src}schedules-{year}.csv'):
        for side in SIDES:
            g.setdefault(side+'_linescores', '')
        game = us.schedule(g, slug, year)
        if not game:
            continue
        teams = (game['aId'], game['bId'])
        row = record(slug, g['game_id'], g['game_date'], game['season'], game['a'], game['b'],
                     teams, game['score'], game['stage'], 'neutral' if game['neutral'] else 'a', game['start'])
        row['periods'] = us.periods(game['periods'], game['score'], 'basketball')
        pair = [splits.get((g['game_id'], k)) for k in teams]
        if all(pair) and [as_int(t['points']) for t in pair] == game['score'] and all(t['season'] == str(year) for t in pair):
            stats = stat_pairs(pair, {k: k for k in ['possessions', 'fga', 'fgm', 'fg3_fga', 'fg3_fgm', 'tov']})
            for a, b in [('fgm', 'fga'), ('fg3_fgm', 'fg3_fga')]:
                if a in stats and b in stats and any(x > y for x, y in zip(stats[a], stats[b])):
                    del stats[a], stats[b]
            if 'possessions' in stats and not all(20 <= n <= 250 for n in stats['possessions']):
                del stats['possessions']
            row['stats'] = stats
        yield row


def hockey(cache, year):
    boxes = index(csvs(cache/f'nhl_team_boxscores-{year}.csv'), lambda t: (t['game_id'], t['home_away']))
    goals = collections.defaultdict(list)
    for ev in csvs(cache/f'nhl_scoring-{year}.csv'):
        if ev['period_type'] in ('REG', 'OT'):
            goals[ev['game_id']].append((ev['eventId'], as_int(ev['period_number']), ev['teamAbbrev.default']))
    for g in csvs(cache/f'nhl_schedules-{year}.csv'):
        if g['game_type'] not in ('R', 'P') or g['game_state'] not in ('OFF', 'FINAL') or g['season'] != str(year):
            continue
        mid = g['game_id']
        teams = [g[k+'_team_abbr'] for k in SIDES]
        score = [as_int(g[k+'_score']) for k in SIDES]
        if not us.valid_pair(score) or score[0] == score[1]:
            continue
        row = record('nhl', mid, g['game_date'], f'{year-1}/{year}', g['home_team_name'], g['away_team_name'],
                     teams, score, 'Postseason' if g['game_type'] == 'P' else 'Regular season', 'a', g['game_time'])
        pair = [boxes.get((mid, k)) for k in SIDES]
        if all(pair) and [t['team_abbrev'] for t in pair] == teams and all(t['game_date'] == g['game_date'] for t in pair):
            stats = stat_pairs(pair, dict(shotsOnGoal='shots_on_goal', powerGoals='power_play_goals', saves='saves',
                                          hits='hits', blockedShots='blocked_shots'))
            if 'powerGoals' in stats and any(n > m for n, m in zip(stats['powerGoals'], score)):
                del stats['powerGoals']
            row['stats'] = stats
        events = goals[mid]
        if (g['shootout'] == 'false' and events and len({e[0] for e in events}) == len(events)
                and all(t in teams and n and 1 <= n <= 20 for _, n, t in events)):
            parts = [[0, 0] for _ in range(max(3, max(e[1] for e in events)))]
            for _, n, team in events:
                parts[n-1][teams.index(team)] += 1
            row['periods'] = us.periods(parts, score, 'hockey')
        yield row


def nfl(cache, year):
    stats = index(csvs(cache/f'stats-{year}.csv'), lambda t: (t['game_id'], t['team']))
    for g in csvs(cache/'nfl'):
        if g['season'] != str(year) or g['game_type'] not in ('REG', 'WC', 'DIV', 'CON', 'SB'):
            continue
        teams = [g[k+'_team'] for k in SIDES]
        score = [as_int(g[k+'_score']) for k in SIDES]
        if not us.valid_pair(score) or as_int(g['result']) != score[0]-score[1] or as_int(g['total']) != sum(score):
            continue
        names = [NFL[t] for t in teams]
        if year < 2022:
            names = [('Washington Redskins' if year <= 2019 else 'Washington') if t == 'WAS' else v
                     for t, v in zip(teams, names)]
        row = record('nfl', g['game_id'], g['gameday'], year, *names, teams, score, g['game_type'],
                     'neutral' if g['location'] == 'Neutral' else 'a' if g['location'] == 'Home' else 'unknown')
        pair = [stats.get((g['game_id'], team)) for team in teams]
        if all(pair) and all(t['season'] == str(year) for t in pair) and [t['opponent_team'] for t in pair] == teams[::-1]:
            row['stats'] = stat_pairs(pair, dict(passingYards='passing_yards', rushingYards='rushing_yards',
                                                passingTD='passing_tds', rushingTD='rushing_tds', completions='completions',
                                                attempts='attempts', interceptions='passing_interceptions'))
        yield row


def mlb(cache, year):
    with zipfile.ZipFile(cache/next(iter(season_files('mlb', year)))) as z:
        text = z.read(f'gl{year}.txt').decode('latin1')
    for g in csv.reader(io.StringIO(text)):
        if len(g) < 77 or any(g[13:16]) or not g[0].startswith(str(year)):
            continue
        team = [g[6], g[3]]
        names = [('Cleveland Indians' if t == 'CLE' and year < 2022 else MLB[t]) for t in team]
        score = extra.pair([g[10], g[9]])
        if not score:
            continue
        row = record('mlb', g[6]+g[0]+g[1], dt.date.fromisoformat(g[0]).isoformat(), year, *names, team, score,
                     'Regular season', 'unknown' if g[16] in {'LON01','MEX02','WIL02','TOK01','SEO01','BST01','BIR01'} else 'a')
        stats = stat_pairs([dict(enumerate(g[49:77])), dict(enumerate(g[21:49]))],
                           dict(atBats=0, hits=1, homeRuns=4, walks=9, strikeouts=11, earnedRuns=19, outs=22))
        if ('outs' not in stats or sum(stats['outs']) != as_int(g[11]) or
                any(n > m for n, m in zip(stats.get('earnedRuns', []), score[::-1]))):
            stats.pop('outs', None)
            stats.pop('earnedRuns', None)
        row['stats'] = stats
        if all(re.fullmatch(r'(?:[0-9]|\([0-9]{2}\))+', line) for line in (g[20], g[19])):
            lines = [[int(p.strip('()')) for p in re.findall(r'\([0-9]{2}\)|[0-9]', line)] for line in (g[20], g[19])]
            if len(lines[0]) == len(lines[1]):
                row['periods'] = us.periods([list(pair) for pair in zip(*lines)], score, 'baseball')
        yield row


def key(slug, day, a, b, scores):
    aliases = TEAMS.get(slug, {})
    return day, aliases.get(a, a), aliases.get(b, b), tuple(scores)


def identity(slug, row):
    # NBA's VigArchive dates use UTC while the schedule field is US-local.
    day = us.instant(row['start']).date().isoformat() if slug == 'nba' else row['date']
    return key(slug, day, row['a'], row['b'], row['score'])


def valid_odds(o, slug):
    market = {'moneyline': 'ml', 'spread': 'ah', 'total': 'ou'}.get(o['market'])
    phase = {'open': 'archiveOpen', 'close': 'archiveClose'}.get(o['price_type'])
    if not market or not phase or not re.fullmatch(r"[a-zA-Z0-9. &()'/-]{2,65}", o['bookmaker']):
        return None
    line = None
    try:
        if market != 'ml':
            line = float(o['line'])
            # Some old rows contain a US payout in the handicap column.
            if abs(line) > (12 if slug == 'mlb' else 50) and market == 'ah':
                return None
            if market == 'ou' and not 1 <= line <= (35 if slug == 'mlb' else 100):
                return None
        sides = ('over', 'under') if market == 'ou' else SIDES
        for side in sides:
            decimal = us.decimal(o[side+'_american'])
            if decimal is None or abs(float(o[side+'_odds']) - decimal) > .001:
                return None
        odds = [float(o[k+'_odds']) for k in sides]
    except (TypeError, ValueError):
        return None
    return us.market(market, o['bookmaker'], phase, *odds, line)


def odds_key(q):
    return q['book'], q['market'], q['phase'], q['line']


def add_prices(row, offers):
    # Replaying a one-sided response must not duplicate an old price or
    # silently replace the source's earlier observation for the same leg.
    accepted = {odds_key(q) for q in row['quotes']}
    for k, value in index(offers, odds_key).items():
        if value is not None and k not in accepted:
            row['quotes'].append(value)


def read_prices(slug, cache, rows):
    # Closed-form average has no matched bookmaker. Keep it separate.
    if slug not in PUBLIC:
        return
    games = index(rows, lambda r: identity(slug, r))
    candidate = {}
    path = cache/PUBLIC[slug][0]
    if hashlib.sha256(path.read_bytes()).hexdigest() != PINNED[path.name][1]:
        raise ValueError('unexpected sportsbook snapshot, review archive before upgrading')
    with zipfile.ZipFile(path) as doc:
        source = [r for r in zipped(doc, 'games.csv') if r.get('competition', slug.upper()) == slug.upper()
                  and r.get('status', 'Final').startswith('Final')]
        mapping = index(source, lambda g: key(slug, g['date'], g['home_team'], g['away_team'],
                                              [as_int(g[k+'_score']) for k in SIDES]))
        ids = collections.Counter(g['game_id'] for g in source)
        for k, item in mapping.items():
            row = games.get(k)
            if not item or not row or ids[item['game_id']] != 1:
                continue
            if slug == 'nba':
                if item['avg_draw_odds']:
                    continue
                try:
                    offer = us.market('ml', 'VigArchive · average', 'archiveClose',
                                      float(item['avg_home_odds']), float(item['avg_away_odds']))
                except ValueError:
                    continue
                if offer:
                    row['quotes'] = [offer]
                    row['priceId'] = item['game_id']
                continue
            if (row['season'] != item['season'] or
                    (row['round'] in ('REG', 'Regular season')) != (item['season_type'] == 'regular')):
                continue
            candidate[item['game_id']] = row
            if slug == 'nfl':
                parts = [[as_int(item[side+'_q'+str(n)]) for side in SIDES] for n in range(1, 5)]
                if item['status'] == 'Final/OT':
                    parts.append([as_int(item[side+'_ot']) for side in SIDES])
                row['periods'] = us.periods(parts, row['score'], 'americanfootball')
        if slug != 'nba':
            for offer in zipped(doc, 'bookmaker_odds.csv'):
                row = candidate.get(offer['game_id'])
                if not row:
                    continue
                q = valid_odds(offer, slug)
                if q:
                    row['priceId'] = offer['game_id']
                    row['quotes'].append(q)
            for row in candidate.values():
                unique = index(row['quotes'], odds_key)
                row['quotes'] = [q for q in unique.values() if q is not None]


def paired(quotes):
    starts = {(q['book'], q['market'], q['line']) for q in quotes if q['phase'] == 'archiveOpen'}
    return any((q['book'], q['market'], q['line']) in starts for q in quotes if q['phase'] == 'archiveClose')


def summary_matches(sport, rows):
    slug = 'nba' if sport == 'basketball' else 'nhl'
    db = json.loads(gzip.decompress((us.OUT/f'extended-{sport}.json.gz').read_bytes()))
    def bind(r):
        aliases = TEAMS.get(slug, {})
        return us.instant(r['start']), aliases.get(r['a'], r['a']), aliases.get(r['b'], r['b']), tuple(r['score'])
    ours = index((r for r in rows if r['league'] == slug.upper()), bind)
    targets = index((r for r in db['rows'] if r['league'] == slug.upper()
                     and r['round'] == 'Regular season' and not r['quotes']), bind)
    for ident, target in targets.items():
        row = ours.get(ident)
        if not target or not row or paired(row['quotes']):
            continue
        if slug == 'nba' and (row['id'] != target['id'].removeprefix('espn-') or any(
                row[k].split('|')[-1] != target[k].split('|')[-1] for k in ('ak', 'bk'))):
            continue
        mid = target['id'].split('-')[-1]
        if re.fullmatch('[0-9]{9}', mid):
            yield row, target, mid


def summaries(sport, cache, rows, fetch=False, daily=False):
    slug = 'nba' if sport == 'basketball' else 'nhl'
    jobs = list(summary_matches(sport, rows))
    if daily:
        # The current ESPN summary format only includes pregame markets on recent games.
        jobs = [(r, t, i) for r, t, i in jobs if t['date'] >= '2026-01-01']
        if not jobs:
            return
        offset = (dt.date.today().toordinal()*11) % len(jobs)
        jobs = (jobs[offset:]+jobs[:offset])[:10]
    else:
        jobs = [(r, t, i) for r, t, i in jobs if '2026-01-01' <= t['date'] <= '2026-04-12'][:108 if slug == 'nba' else 107]
    failures = 0
    for row, target, mid in jobs:
        f = cache/f'{slug}{mid}.json'
        if fetch and not f.exists():
            try:
                time.sleep(.55)
                raw = json.loads(us.fetch(us.ESPN+sport+'/'+slug+'/summary?event='+mid, 5_000_000))
                f.write_text(json.dumps({k: raw[k] for k in ('header', 'pickcenter') if k in raw}))
            except (OSError, ValueError):
                failures += 1
                if daily and failures >= 2:
                    break
                continue
        if not f.exists():
            continue
        try:
            ok = us.apply_summary(target, json.loads(f.read_bytes()), sport, slug)
        except (KeyError, TypeError, ValueError):
            continue
        if ok and target['quotes']:
            add_prices(row, target['quotes'])
            row['espnId'] = mid
    return failures == 0


def credits(sport):
    result = []
    def add(name, url, note):
        result.append(dict(name=name, url=url, note=note))
    for slug in SPORTS[sport]:
        if slug == 'mlb':
            add(CODES[slug], extra.RETRO+'gamelogs/index.html', extra.RETRO_NOTICE+
                ' · เก็บผลฤดูกาลปกติเท่านั้น นับรันเสียแบบ Earned ของทีมและจำนวนเอาต์จากการเล่นเกมรับ')
        elif slug == 'nfl':
            add(CODES[slug], 'https://github.com/nflverse/nflverse-data/releases/tag/stats_team',
                'Lee Sharpe & nflverse'+BY+'จับคู่สถิติทีมกับตารางด้วยรหัสเกม สโมสรและคู่แข่ง · เรดโซนใช้ nflverse รายเพลย์ 2023–25 เฉพาะชุดบุกที่ยืนยันได้')
        else:
            tag = 'nhl_team_boxscores' if slug == 'nhl' else f'espn_{slug}_game_team_splits'
            add(CODES[slug], us.SD+'tag/'+tag, 'SportsDataverse'+BY+
                ('ตาราง สถิติทีม และเหตุการณ์ประตูจาก NHL ยกเว้นการดวลจุดโทษในสกอร์รายช่วง' if slug == 'nhl' else
                 'จับคู่สถิติการครองบอลกับตาราง ESPN โดยรหัสทั้งสองทีมและผลจบ')+
                ' · ใบอนุญาตของผู้รวบรวมไม่ครอบคลุมสิทธิ์ของเจ้าของข้อมูลต้นทาง')
        if slug in PUBLIC:
            add('VigArchive · '+slug.upper(), KAGGLE+'datasets/'+PUBLIC[slug][1],
                ('ค่าเฉลี่ยราคาปิดตามแหล่ง ไม่มีรายชื่อเจ้ามือ เทียบวันที่เริ่มเกมตาม UTC' if slug == 'nba' else
                 'ราคาเปิดและปิดเฉพาะช่องที่ผู้ให้ข้อมูลระบุ ไม่มีเวลาเก็บราคา ไม่ใช้ราคาล่าสุดแบบไม่ทราบประเภท')+
                ' · จับคู่วันตามต้นทาง ชื่อสองทีมและผลจบครบ · '+LICENSE)
        if slug in ('nba', 'nhl'):
            add('ESPN · '+slug.upper(), 'https://www.espn.com/'+slug+'/scoreboard',
                'เฉพาะช่องราคาเปิดและปิดจากสรุปการแข่งขันที่รหัส เวลา สองทีม และผลจบตรงกัน ไม่มีเวลาเก็บราคา')
    return result


def season_rows(cache, slug, year):
    if slug in ('nba', 'wnba'):
        return basketball(cache, slug, year)
    return {'mlb': mlb, 'nfl': nfl, 'nhl': hockey}[slug](cache, year)


def latest(slug):
    return 2027 if slug in ('nba', 'nhl') else 2026


def red_zone(rows):
    games = {r['id']: r for r in rows}
    events = json.loads(gzip.decompress((us.OUT/'events-americanfootball.json.gz').read_bytes()))
    data = collections.defaultdict(lambda: [[0, 0], [0, 0]])
    seen = set()
    for sport, mid, day, _, subject, opponent, unit, side, result in events['data']:
        row = games.get('nfl-'+mid)
        if not row or row['date'] != day or side not in SIDES or result not in (0, 1):
            continue
        teams = [row[k].split('|')[-1] for k in ('ak', 'bk')]
        i = SIDES.index(side)
        if teams[i] != subject or teams[1-i] != opponent or sport != 'americanfootball' or (mid, unit) in seen:
            continue
        seen.add((mid, unit))
        data[row['id']][0][i] += result
        data[row['id']][1][i] += 1
    for mid, (td, trips) in data.items():
        if min(trips) > 0:
            games[mid]['stats'].update(redZoneTD=td, redZoneTrips=trips)


def archive(cache, slug, online):
    files = {}
    for year in range(FIRST[slug], latest(slug)+1):
        files.update(season_files(slug, year))
    if slug in PUBLIC:
        filename, name = PUBLIC[slug]
        files[filename] = KAGGLE+'api/v1/datasets/download/'+name+'?datasetVersionNumber='+str(PINNED[filename][0])
    if online:
        download(cache, files)
    rows = [r for year in range(FIRST[slug], latest(slug)+1) for r in season_rows(cache, slug, year)]
    read_prices(slug, cache, rows)
    return rows


def refresh(cache, slug, rows):
    today = dt.date.today()
    year = today.year + int(slug in ('nhl', 'nba') and today.month >= 10)
    if slug == 'nfl' and today.month < 4:
        year -= 1
    try:
        download(cache, season_files(slug, year))
        incoming = list(season_rows(cache, slug, year))
    except (OSError, ValueError, KeyError, TypeError, csv.Error, zipfile.BadZipFile) as ex:
        print(slug, 'kept previous results', type(ex).__name__, flush=True)
        return False
    if not incoming:
        return False
    known = {r['id']: r for r in rows}
    by_id = index(incoming, lambda r: r['id'])
    # Existing dates, results, keys and attached prices are immutable. Historical
    # corrections require a full reviewed rebuild against all source archives.
    for mid, row in by_id.items():
        if row and mid not in known and row['date'] < today.isoformat():
            rows.append(row)
        elif row and mid in known and row.get('stats'):
            old = known[mid]
            if all(old[k] == row[k] for k in ('provider', 'ak', 'bk', 'date', 'start', 'score')):
                for field, values in row['stats'].items():
                    old['stats'].setdefault(field, values)
                if not old['periods'] and row['periods']:
                    old['periods'] = row['periods']


def build(sport, cache, out, online=False, daily=False):
    path = out/f'free-{sport}.json.gz'
    complete = True
    if daily:
        prev = json.loads(gzip.decompress(path.read_bytes()))
        if prev['sport'] != sport or not prev['rows']:
            raise ValueError('unusable baseline')
        rows = prev['rows']
        for slug in SPORTS[sport]:
            if refresh(cache, slug, rows) is False:
                complete = False
    else:
        rows = [r for slug in SPORTS[sport] for r in archive(cache, slug, online)]
    if sport == 'americanfootball':
        red_zone(rows)
    if sport in ('basketball', 'hockey'):
        if summaries(sport, cache, rows, online or daily, daily) is False:
            complete = False
    if len({r['id'] for r in rows}) != len(rows) or not rows or any(r['date'] > dt.date.today().isoformat() for r in rows):
        raise ValueError('unexpected date, duplicate or empty archive')
    if not any(paired(r['quotes']) for r in rows) or not any(r['stats'] for r in rows):
        raise ValueError('missing price pairs or team stats')
    rows.sort(key=lambda r: (r['date'], r['id']), reverse=True)
    print(sport, len(rows), 'stats', sum(bool(r['stats']) for r in rows), 'priced', sum(bool(r['quotes']) for r in rows),
          'paired', sum(paired(r['quotes']) for r in rows), 'periods', sum(bool(r['periods']) for r in rows), flush=True)
    if daily and gzip.decompress(path.read_bytes()) == json.dumps(prev, ensure_ascii=False, separators=(',', ':')).encode():
        return complete
    data = dict(schema=1, sport=sport, generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
                sources=credits(sport), rows=rows)
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    tmp.replace(path)
    return complete


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--out', type=Path, default=us.OUT)
    parser.add_argument('--sport', choices=SPORTS)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--download', action='store_true')
    group.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    args.out.mkdir(exist_ok=True, parents=True)
    partial = []
    for sport in ([args.sport] if args.sport else SPORTS):
        if not build(sport, args.cache, args.out, args.download, args.refresh):
            partial.append(sport)
    if partial and args.refresh:
        print('Incomplete upstream reads:', *partial)
        raise SystemExit(3)


if __name__ == '__main__':
    main()
