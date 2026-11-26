"""Cache verified ESPN tables for the immediately preceding season of each feed."""
import concurrent.futures
import datetime as dt
import urllib.parse
import json
import gzip
import pathlib
import re
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT / 'data/previous-league-tables.json.gz'
context = runpy.run_path(str(ROOT / 'scripts/refresh-sports-context.py'))

def fetch_previous(key):
    _, feed, current = key.split('|')
    year = int(current) - 1
    url = f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'
    raw, checked = context['fetch'](url)
    doc = json.loads(raw)
    season = doc.get('season', {})
    if str(season.get('year')) != str(year):
        raise ValueError('Response season does not match request')
    rows = context['C']['espn_standings'](doc, 'football' if feed.startswith('soccer/') else feed.split('/')[0], url, checked)
    teams = {}
    for row in rows:
        if row['rank']:
            teams.setdefault(row['teamId'], []).append([row['rank'], row['scope']])
    if not teams:
        raise ValueError('No published ranks')
    return dict(source=url, season=season.get('displayName') or str(year), end=season.get('endDate'), checkedAt=checked, teams=teams)

def season_years(label):
    parts = re.fullmatch(r'(\d{2}|\d{4})(?:[/-](\d{2}|\d{4}))?', str(label))
    if not parts:
        return []
    return [str(2000 + int(p) if len(p) == 2 else int(p)) for p in parts.groups() if p]

def scores_previous(key, table):
    _, sport, slug = key.split('|')
    path_sport = 'soccer' if sport == 'football' else sport
    url = table['source']
    if not url.startswith('https://scores24.live/en/'+path_sport+'/'):
        raise ValueError('Unverified league URL')
    raw, checked = context['fetch'](url)
    queries = context['queries'](raw)
    seasons = next((q['state']['data']['data'] for q in queries if q['queryKey'][0]['_id']=='leaguesSeasons' and q['queryKey'][0].get('path')=={'sportSlug':path_sport,'leagueSlug':slug}), [])
    current = [s for s in seasons if s.get('current') and season_years(s.get('year'))]
    if len(current) != 1:
        raise ValueError('Current season not identified')
    years = season_years(current[0]['year'])
    prior = [s for s in seasons if season_years(s.get('year'))==[str(int(v)-1) for v in years]]
    if len(prior)!=1:
        raise ValueError('Previous season not identified')
    prior = prior[0]
    url = url.split('?')[0]+'?'+urllib.parse.urlencode({'season':prior['year']})
    raw, checked = context['fetch'](url)
    teams = {}
    for query in context['queries'](raw):
        args = query['queryKey'][0]
        if args['_id'] != 'leaguesStandings' or args.get('path') != {'leagueSlug':slug,'sportSlug':path_sport}:
            continue
        payload = (query.get('state',{}).get('data') or {}).get('data',{})
        if not isinstance(payload, dict) or payload.get('uniqueTournament') != slug or str(payload.get('season')) != str(prior['year']):
            continue
        for group in payload.get('tables',[]):
            for item in group['items']:
                if str(item.get('seasonId')) != str(prior['id']) or item.get('leagueSlug') != slug or item.get('sportSlug')!=path_sport:
                    continue
                rank = item.get('positionTotal') or item.get('position')
                team = item.get('team') or {}
                if str(rank).isdigit() and int(rank)>0 and team.get('id'):
                    teams.setdefault(str(team['id']),[]).append([int(rank), group.get('leagueTableName')])
    if not teams:
        raise ValueError('No confirmed ranks for previous season')
    return dict(source=url, season=prior['name'], currentSeason=current[0]['year'], fixtureYears=years, teams=teams, checkedAt=checked)

def refresh():
    cache = json.loads(gzip.decompress(CACHE.read_bytes())) if CACHE.exists() else {}
    tables = context['C']['read_state']()['tables']
    keys = sorted(k for k in tables if re.fullmatch(r'ESPN\|[a-z0-9.-]+/[a-z0-9.-]+\|\d{4}', k) and k not in cache)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {pool.submit(fetch_previous, k): k for k in keys}
        for key, table in tables.items():
            if key.startswith('Scores24|') and table.get('sport') in ('football','basketball','volleyball') and table.get('rows'):
                checked = cache.get(key, {}).get('checkedAt')
                if checked and (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(checked)).days < 7:
                    continue
                tasks[pool.submit(scores_previous,key,table)] = key
        for future in concurrent.futures.as_completed(tasks):
            try:
                cache[tasks[future]] = future.result()
            except (ValueError, OSError, KeyError, TypeError) as error:
                print(tasks[future], str(error)[:100])
    tmp = CACHE.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(cache, separators=(',', ':')).encode(), mtime=0))
    tmp.replace(CACHE)
    print('Previous seasons with confirmed rank tables:', len(cache))
    return cache

if __name__ == '__main__':
    refresh()
