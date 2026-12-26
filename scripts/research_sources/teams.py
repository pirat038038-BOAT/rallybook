"""Read-only public sports data adapters. Keep provider IDs and calendars separate."""
import csv
import datetime as dt
import io
import json
import math
import re
from collections import Counter
from functools import partial

RAW = 'https://raw.githubusercontent.com/'
FTE = RAW + 'fivethirtyeight/data/master/'
FTE_DOCS = 'https://github.com/fivethirtyeight/data/tree/master/'
BANGKOK = dt.timezone(dt.timedelta(hours=7))
SHORTCUTS_2025 = {'ffb1': 'fbl1', 'pl': 'epl'}
LEAGUES = {'bl1': 'Bundesliga', 'bl2': '2. Bundesliga', 'bl3': '3. Liga',
           'ffb1': 'Frauen-Bundesliga', 'pl': 'Premier League', 'ucl': 'UEFA Champions League'}


def _csv(raw, required):
    rows = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
    if not rows.fieldnames or not set(required.split()) <= set(rows.fieldnames):
        raise ValueError('Unexpected CSV header')
    return rows


def _json_rows(raw):
    rows = json.loads(raw)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError('Expected JSON object array')
    return rows


def _name(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 150 and not re.search(r'[\x00-\x1f<>]', value)


def _id(value):
    return type(value) is int and value > 0


def _openliga_match(row, league, year, day):
    code = SHORTCUTS_2025.get(league, league) if year == 2025 else league
    if (row['matchIsFinished'] is not True or row['leagueShortcut'] != code
            or row['leagueSeason'] != year or not _id(row['matchID'])):
        return None
    start = dt.datetime.fromisoformat(row['matchDateTimeUTC'].replace('Z', '+00:00'))
    if start.utcoffset() != dt.timedelta(0):
        return None
    date = start.astimezone(BANGKOK).date()
    if not dt.date(year, 7, 1) <= date <= min(day, dt.date(year+1, 7, 31)):
        return None
    home, away = row['team1'], row['team2']
    if (any(not _id(t['teamId']) or not _name(t['teamName']) for t in (home, away))
            or home['teamId'] == away['teamId']
            or home['teamName'].strip().casefold() == away['teamName'].strip().casefold()):
        return None
    results = row['matchResults']
    if not isinstance(results, list) or len(results) != 2:
        return None
    scores = {r['resultTypeKind']: (r['pointsTeam1'], r['pointsTeam2']) for r in results}
    if set(scores) != {'HalfTime', 'After90Minutes'}:
        return None
    ht, ft = scores['HalfTime'], scores['After90Minutes']
    if not all(type(n) is int and 0 <= n < 100 for n in ht + ft):
        return None
    if any(a > b for a, b in zip(ht, ft)):
        return None
    # isOvertime is also used for first-half and second-half stoppage goals.
    # Require exactly the two regulation results above, and reject any
    # goal whose running score exceeds the supplied 90-minute score.
    for goal in row.get('goals') or []:
        if goal['scoreTeam1'] > ft[0] or goal['scoreTeam2'] > ft[1]:
            return None
    return [date.isoformat(), home['teamName'].strip(), away['teamName'].strip(),
            *ft, *ht, str(row['matchID']), LEAGUES[league]]


def openliga_records(raw, *, league, year, day):
    rows = _json_rows(raw)
    ids = Counter(r['matchID'] for r in rows if _id(r.get('matchID')))
    output = []
    for row in rows:
        try:
            if ids[row['matchID']] != 1:
                continue
            match = _openliga_match(row, league, year, day)
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            continue
        if match:
            output.append(match)
    return output


def nba_records(raw):
    """Require two corroborating views. Exclude neutral games with no home team."""
    rows = _csv(raw, 'game_id lg_id _iscopy date_game team_id opp_id pts opp_pts game_location game_result')
    views = {}
    for r in rows:
        key = r['game_id']
        if not key or not re.fullmatch(r'[0-9]{9}[A-Z0-9]{3}', key):
            continue
        pair = views.setdefault(key, [])
        if len(pair) < 3:
            pair.append((r['game_location'], r['_iscopy'], r['lg_id'], r['date_game'],
                         r['team_id'], r['opp_id'], r['pts'], r['opp_pts'], r['game_result']))
    output = []
    for key, pair in views.items():
        if len(pair) != 2 or {p[0] for p in pair} != {'H', 'A'}:
            continue
        home, away = pair if pair[0][0] == 'H' else reversed(pair)
        _, copy, league, date, a, b, x, y, result = home
        if (league != 'NBA' or {copy, away[1]} != {'0', '1'} or a == b
                or not all(re.fullmatch(r'[A-Z0-9]{3}', v or '') for v in (a, b))
                or not all(re.fullmatch(r'\d{1,3}', v or '') for v in (x, y))
                or away[2:8] != (league, date, b, a, y, x)):
            continue
        try:
            month, day, year = map(int, date.split('/'))
            stamp = dt.date(year, month, day).isoformat()
        except (ValueError, AttributeError, OverflowError):
            continue
        x, y = int(x), int(y)
        if x == y or (result, away[-1]) != (('W', 'L') if x > y else ('L', 'W')):
            continue
        output.append([stamp, a, b, x, y, None, None, key, 'NBA'])
    return output


def _dates(raw, records):
    return [row[0] for row in records(raw)]


def worldcup_records(raw):
    fields = ('match_id tournament_id tournament_name match_date home_team_id away_team_id '
              'home_team_name away_team_name home_team_score away_team_score extra_time penalty_shootout')
    matches = {}
    for row in _csv(raw, fields):
        key = row['tournament_id'] + '/' + row['match_id']
        stamp = dt.date.fromisoformat(row['match_date']).isoformat()
        a, b, title = row['home_team_name'], row['away_team_name'], row['tournament_name']
        x, y = int(row['home_team_score']), int(row['away_team_score'])
        if not (row['home_team_id'] and row['away_team_id'] and row['home_team_id'] != row['away_team_id']
                and row['match_id'] and row['tournament_id'] and all(map(_name,(a,b,title))) and a!=b
                and 0<=x<100 and 0<=y<100 and row['extra_time'] in ('0','1') and row['penalty_shootout'] in ('0','1')):
            continue
        if row['extra_time']=='1':
            title+=' · ต่อเวลา'
        if row['penalty_shootout']=='1':
            title+=' · ดวลจุดโทษ'
        matches[key]=[stamp,a,b,x,y,None,None,key,title] if key not in matches else None
    return [m for m in matches.values() if m]


def statsbomb(raw):
    matches = {}
    for r in _json_rows(raw):
        try:
            if (_id(r['match_id']) and r['competition']['competition_id'] == 43
                    and r['season']['season_id'] == 106 and r['match_status'] == 'available'
                    and r['home_team']['home_team_id'] != r['away_team']['away_team_id']
                    and all(type(r[k]) is int and r[k] >= 0 for k in ('home_score', 'away_score'))):
                stamp = dt.date.fromisoformat(r['match_date'])
                if not dt.date(2022,11,20) <= stamp <= dt.date(2022,12,18):
                    continue
                values = (stamp.isoformat(), r['home_team']['home_team_id'], r['away_team']['away_team_id'],
                          r['home_score'], r['away_score'])
                if matches.setdefault(r['match_id'],values) != values:
                    matches[r['match_id']] = None
        except (TypeError, KeyError, ValueError):
            continue
    return [row[0] for row in matches.values() if row]


def _undated(raw, fields, identify):
    # Annual records carry a year, not a match date. Never synthesize January 1.
    seen = set()
    for row in _csv(raw, fields):
        try:
            key = identify(row)
            if key and all(key):
                seen.add(key)
        except (ValueError, TypeError):
            continue
    return [None] * len(seen)


def ncaa_women(raw):
    return _undated(raw, 'Year School Seed', lambda r: (r['Year'], r['School'])
                    if 1982 <= int(r['Year']) <= 2018 and r['Seed'] else None)


def ncaa_archive(raw):
    return _undated(raw, 'year round favorite underdog favorite_probability favorite_win_flag',
                    lambda r: (r['year'], r['round'], r['favorite'], r['underdog'])
                    if 2011 <= int(r['year']) <= 2014 and r['favorite'] != r['underdog']
                    and 0 <= float(r['favorite_probability']) <= 1 and r['favorite_win_flag'] in ('0', '1') else None)


def raptor(raw):
    return _undated(raw, 'player_id season raptor_total', lambda r: (r['season'], r['player_id'])
                    if 1977 <= int(r['season']) <= 2023 and math.isfinite(float(r['raptor_total'])) else None)


def sources(day: dt.date):
    year = day.year if day.month >= 7 else day.year - 1
    for league, label in LEAGUES.items():
        # League short codes are season-specific in this community database.
        code = SHORTCUTS_2025.get(league, league) if year == 2025 else league
        records = partial(openliga_records, league=league, year=year, day=day)
        yield dict(id='openligadb-' + league, sport='football', name='OpenLigaDB · ' + label,
                   provider='OpenLigaDB', unit='คู่',
                   url=f'https://api.openligadb.de/getmatchdata/{code}/{year}',
                   link='https://www.openligadb.de/lizenz', parse=partial(_dates, records=records),
                   records=records, note=f'ฤดูกาล {year}/{year+1} เฉพาะคู่ที่มีสกอร์ครึ่งแรกและครบ 90 นาที · วันไทย · ODbL 1.0')

    yield dict(id='fjelstul-worldcup', sport='football', name='Fjelstul · ฟุตบอลโลกชายและหญิง',
               provider='Fjelstul', unit='คู่', url=RAW+'jfjelstul/worldcup/master/data-csv/matches.csv',
               link='https://github.com/jfjelstul/worldcup', parse=partial(_dates, records=worldcup_records), records=worldcup_records,
               note='วันที่ตามต้นทาง รวมประตูต่อเวลา ยกเว้นการดวลจุดโทษ · © 2023 Joshua C. Fjelstul, Ph.D. · CC BY-SA 4.0')
    yield dict(id='statsbomb-wc2022', sport='football', name='StatsBomb · ฟุตบอลโลก 2022',
               provider='StatsBomb', unit='คู่', url=RAW+'statsbomb/open-data/master/data/matches/43/106.json',
               link='https://github.com/statsbomb/open-data', parse=statsbomb,
               note='ดัชนีแมตช์สำหรับงานวิจัย · วันที่ตามต้นทาง · อาจซ้ำกับคลัง Fjelstul')

    for key, title, unit, path, parser, note in [
        ('nba-elo', 'NBA Elo', 'คู่', 'nba-elo/nbaallelo.csv', partial(_dates, records=nba_records),
         '1946–2015 · วันที่ตามต้นทาง ตัดสนามกลางและคู่ที่ตรวจกลับไม่ได้ · ข้อมูลเกมจาก Basketball-Reference'),
        ('nba-raptor', 'NBA RAPTOR', 'ผู้เล่นต่อฤดูกาล', 'nba-raptor/historical_RAPTOR_by_player.csv', raptor,
         'สถิติผู้เล่นแยกฤดูกาล ไม่มีวันที่แข่งรายนัด'),
        ('ncaa-women', 'NCAA หญิง', 'ทีมต่อปี', 'ncaa-womens-basketball-tournament/ncaa-womens-basketball-tournament-history.csv',
         ncaa_women, 'ทีมที่ร่วมทัวร์นาเมนต์ 1982–2018 ไม่มีวันที่แข่งรายนัด'),
        ('ncaa-history', 'NCAA Tournament', 'คู่', 'historical-ncaa-forecasts/historical-538-ncaa-tournament-model-results.csv',
         ncaa_archive, 'ประวัติผลทดสอบโมเดล 2011–2014 ไม่มีวันที่แข่งรายนัด')
    ]:
        source = dict(id=key, sport='basketball', name='FiveThirtyEight · '+title, provider='FiveThirtyEight',
                      unit=unit, url=FTE+path, link=FTE_DOCS+path.split('/')[0],
                      parse=parser, note=note+' · CC BY 4.0')
        if key == 'nba-elo':
            source['records'] = nba_records
        yield source
