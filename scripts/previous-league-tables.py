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

def volleyball_previous_cache_decision(key,old,new,now):
    from volleyball_daily_recovery_v411 import season_year_pair
    def valid(doc):
        if not isinstance(doc,dict):return False
        try:
            at=dt.datetime.fromisoformat(doc['checkedAt'].replace('Z','+00:00'))
            current=season_year_pair(doc['currentSeason']);prior=season_year_pair(doc['season'])
            url=urllib.parse.urlsplit(doc['source'])
            slug=key.split('|')[2]
            return bool(at.tzinfo and at<=now and current and prior==tuple(v-1 for v in current)
                and url.scheme=='https' and url.netloc=='scores24.live' and url.path=='/en/volleyball/l-'+slug+'/standings'
                and season_year_pair(urllib.parse.parse_qs(url.query).get('season',[''])[0])==prior
                and doc['fixtureYears']==[str(v) for v in (current if current[0]!=current[1] else current[:1])]
                and isinstance(doc['teams'],dict) and doc['teams'])
        except (KeyError,ValueError,TypeError,AttributeError,IndexError):return False
    if not valid(new):return 'invalid_response'
    if old is None:return 'replace'
    if not valid(old):return 'invalid_old_review'
    if old['source']!=new['source'] or old['currentSeason']!=new['currentSeason']:return 'season_review'
    if dt.datetime.fromisoformat(new['checkedAt'].replace('Z','+00:00'))<dt.datetime.fromisoformat(old['checkedAt'].replace('Z','+00:00')):return 'newer_cache_retained'
    if any(new['teams'].get(k)!=v for k,v in old['teams'].items()):return 'partial_or_conflicting_retained'
    if old['teams']==new['teams']:return 'unchanged_retained'
    return 'replace'

def basketball_previous_cache_decision(key,old,new,now):
    """Protect closed-season rank evidence from a partial re-observation.
    A real season rollover is a different scope; never merge old ranks
    into the new season or advance the observation clock on retention."""
    if key.startswith('Scores24|volleyball|'):return volleyball_previous_cache_decision(key,old,new,now)
    if not (key.startswith('ESPN|basketball/') or key.startswith('Scores24|basketball|')):return 'replace'
    def stamp(doc):
        try:
            t=dt.datetime.fromisoformat(doc['checkedAt'].replace('Z','+00:00'))
            return t if t.tzinfo is not None and t<=now else None
        except (KeyError,ValueError,TypeError,AttributeError):return None
    def ranks(doc):
        out={}
        if not isinstance(doc,dict) or not isinstance(doc.get('teams'),dict):return out
        for team,rows in doc['teams'].items():
            if not isinstance(team,str) or not team.strip() or not isinstance(rows,list) or not rows:continue
            if any(not isinstance(r,list) or len(r)!=2 or type(r[0]) is not int or r[0]<1 or not isinstance(r[1],str) or not r[1].strip() for r in rows):continue
            evidence={tuple(r) for r in rows}
            if len(evidence)==1:out[team]=next(iter(evidence))
        return out
    new_at=stamp(new)
    if not new_at or not isinstance(new,dict) or not isinstance(new.get('source'),str) or not isinstance(new.get('season'),str) or not new['season'].strip() or not isinstance(new.get('teams'),dict) or not new['teams']:return 'invalid_response'
    incoming=ranks(new)
    if not incoming:return 'invalid_response'
    old_at=stamp(old)
    if not old_at:return 'replace'
    if new_at<old_at:return 'newer_cache_retained'
    # A corrected end date or season label metadata must not bypass retention
    # for the same explicit season-specific source URL.
    same=old.get('source')==new.get('source')
    if same:
        prior=ranks(old)
        # A previous unique rank must remain independently identifiable.
        # Explicit rank corrections within the same group are permitted.
        if any(team not in incoming or incoming[team][1]!=scope for team,(_,scope) in prior.items()):return 'partial_retained'
    return 'replace'

def basketball_espn_retry_key(keys,cache,now):
    """At most one existing closed-season ESPN basketball table per refresh.
    Retry after seven days, including failed attempts; never advance checkedAt
    simply because a refresh was attempted."""
    candidates=[]
    for key in keys:
        if not re.fullmatch(r'ESPN\|basketball/[a-z0-9.-]+\|\d{4}',key):continue
        doc=cache.get(key)
        if not isinstance(doc,dict):continue
        times=[]
        for field in ('checkedAt','basketballRetryAttemptedAt'):
            try:
                at=dt.datetime.fromisoformat(doc[field].replace('Z','+00:00'))
                if at.tzinfo is not None and at<=now:times.append(at)
            except (KeyError,ValueError,TypeError,AttributeError):pass
        last=max(times) if times else dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        if now-last>=dt.timedelta(days=7):candidates.append((last,key))
    return min(candidates)[1] if candidates else None

def refresh():
    cache = json.loads(gzip.decompress(CACHE.read_bytes())) if CACHE.exists() else {}
    tables = context['C']['read_state']()['tables']
    keys = sorted(k for k in tables if re.fullmatch(r'ESPN\|[a-z0-9.-]+/[a-z0-9.-]+\|\d{4}', k) and k not in cache)
    now=dt.datetime.now(dt.timezone.utc)
    # Do not add a refresh request when new ESPN scopes already need work.
    retry=basketball_espn_retry_key(tables,cache,now) if not keys else None
    if retry:
        keys.append(retry)
        cache[retry]['basketballRetryAttemptedAt']=now.isoformat()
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
                key=tasks[future];incoming=future.result()
                decision=basketball_previous_cache_decision(key,cache.get(key),incoming,dt.datetime.now(dt.timezone.utc))
                if decision=='replace':cache[key]=incoming
                else:print(key,decision,flush=True)
            except (ValueError, OSError, KeyError, TypeError) as error:
                print(tasks[future], str(error)[:100])
    tmp = CACHE.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(cache, separators=(',', ':')).encode(), mtime=0))
    tmp.replace(CACHE)
    print('Previous seasons with confirmed rank tables:', len(cache))
    return cache

if __name__ == '__main__':
    refresh()
