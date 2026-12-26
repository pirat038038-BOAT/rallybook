"""Bind current AiScore tables to reviewed Betapilive competitions."""
from collections import Counter, defaultdict
import datetime as dt
from http.client import HTTPException
from pathlib import Path
import re
import runpy
import time
from urllib.error import HTTPError

ARCHIVE = runpy.run_path(str(Path(__file__).with_name('basketball-archive-form.py')))
C = runpy.run_path(str(Path(__file__).with_name('sports-context.py')))
stamp = ARCHIVE['instant']
TZ = ARCHIVE['TZ']
# Exact fixture country/competition and official table ID, name, slug and category.
LEAGUES = {
    ('Japan', 'Japan. B League One'): ('yzrknxs9whjqle4', 'B.League One', 'tournament-b-league-one', 'men'),
    ('Japan', 'Japan. B League Premier'): ('5wv784spdbjqrjn', 'B.League Premier', 'tournament-b-league-premier', 'men'),
    ('Japan', 'Japan. Premier Division. Women'): ('eg676jsw5f4kryv', "Japan Women's Basketball League", "tournament-japan-women's-basketball-league", 'women'),
    ('Germany', 'Germany. BBL'): ('48vrqw9s3ij7n2o', 'Basketball Bundesliga', 'tournament-basketball-bundesliga', 'men'),
    ('Turkey', 'Turkey. TBL'): ('0ndkzysnjag73z1', 'Turkish Basketball First League', 'tournament-turkish-basketball-first-league', 'men'),
    ('Israel', 'Israel. Superleague'): ('w2j374wsou4ko6d', 'Ligat HaAl', 'tournament-ligat-haal', 'men'),
}


def _url(league):
    return f'https://www.aiscore.com/basketball/{league[2]}/{league[0]}/standings'


def _league(row, now):
    if (not isinstance(row, dict) or row.get('status') not in ('scheduled', 'live', 'completed')
            or not ARCHIVE['identity'](row, now, LEAGUES)
            or not 0 <= (dt.date.fromisoformat(row['date']) - now.astimezone(TZ).date()).days <= 7):
        return
    league = LEAGUES[(row['country'], row['competition'])]
    if row.get('gender') in (('men', '') if league[3] == 'men' else ('women',)):
        return league


def refresh(rows, now, context):
    """One public page per observed league across the entire window."""
    from lxml.etree import LxmlError
    wanted = Counter(league for row in rows if (league := _league(row, now)))
    result = {}
    stop = time.monotonic() + 15
    for league, _ in wanted.most_common():
        if time.monotonic() >= stop:
            break
        url = _url(league)
        try:
            body, checked = context['fetch'](url, 900)
            meta = dict(leagueId=league[0], gender=league[3])
            result[league] = context['A']['standings_page'](body, 'basketball', meta, url, checked)
        except HTTPError as error:
            if error.code in (401, 403, 429):
                break
        except TimeoutError:
            break
        except (OSError, HTTPException, LxmlError, TypeError, ValueError, KeyError, IndexError, AttributeError):
            continue
    return result


def _index(league, table, now):
    checked = stamp(table.get('checkedAt'))
    if (not checked or not dt.timedelta(0) <= now - checked <= dt.timedelta(hours=1)
            or table.get('source') != _url(league) or table.get('provider') != 'AiScore'
            or table.get('sport') != 'basketball' or table.get('leagueName') != league[1]
            or table.get('gender') != league[3] or table.get('notApplicable')):
        return {}
    names = defaultdict(list)
    ids, seasons = set(), set()
    for item in table['rows']:
        team = item.get('teamId')
        if (not team or team in ids or not item.get('seasonId') or not item.get('scope')
                or item.get('basis') != 'latest_verified_table' or item.get('league') != league[1]
                or any(item.get(k) != table[k] for k in ('gender', 'provider', 'source', 'checkedAt'))):
            return {}
        ids.add(team)
        seasons.add((item.get('season'), item['seasonId']))
        names[C['identity'](item.get('name'))].append(item)
    if len(seasons) != 1:
        return {}
    return {key: items[0] for key, items in names.items() if key and len(items) == 1}


def _valid(item, year):
    if not item or not C['basketball_verified_record'](item):
        return False
    view = item.get('views', {}).get('overall', {})
    season = re.fullmatch(r'(?:20)?(\d{2})[-/](?:20)?(\d{2})', str(item.get('season')))
    return (season and (int(season[1])+1) % 100 == int(season[2]) and year[2:] in season.groups()
            and type(item.get('rank')) is int and item['rank'] > 0 and item.get('basketballStanding') is True
            and view.get('draws') == 0 and all(view.get(k) == item.get(k) for k in ('rank', 'wins', 'losses'))
            and view.get('played') == view['wins'] + view['losses'])


def apply(rows, tables, now):
    """Both names must resolve uniquely. Keep stronger existing observations intact."""
    indexes, changed = {}, 0
    for row in rows:
        league = _league(row, now)
        if not league or league not in tables:
            continue
        if league not in indexes:
            indexes[league] = _index(league, tables[league], now)
        names = indexes[league]
        pair = [names.get(C['identity'](row[k])) for k in 'ab']
        if not all(_valid(item, row['date'][:4]) for item in pair) or pair[0] is pair[1]:
            continue
        binding = dict(basis='exact_league_and_two_team_names', leagueId=league[0],
                       fixture=row['id'], start=row['start'], teamIds=[row['aId'], row['bId']],
                       names=[row['a'], row['b']], tableTeamIds=[r['teamId'] for r in pair])
        previous = row.get('standings')
        if previous is None:
            previous = [None, None]
        if not isinstance(previous, list) or len(previous) != 2:
            continue
        if any(old is not None and (not isinstance(old, dict) or old.get('fixtureBinding') != binding
                or any(old.get(k) != item[k] for k in ('provider','source','teamId','seasonId','scope'))
                or not stamp(old.get('checkedAt')) or stamp(old['checkedAt']) >= stamp(item['checkedAt']))
                for old, item in zip(previous, pair)):
            continue
        row['standings'] = [dict(item, fixtureBinding=binding) for item in pair]
        changed += 2
    return changed
