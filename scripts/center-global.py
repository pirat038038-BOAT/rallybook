"""Keyless ESPN NCAA, professional and international Sports Center feeds."""
import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import gzip
import json
from pathlib import Path
import re
import runpy
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
A = runpy.run_path(str(ROOT / 'scripts/center-americas.py'))
now, iso = A['now'], A['iso']
LEAGUES = {
    'college-football': ('AF', 'NCAA FBS', 'USA', 'Men'),
    'ufl': ('AF', 'UFL', 'USA', 'Men'),
    'cfl': ('AF', 'CFL', 'Canada', 'Men'),
    'college-baseball': ('BS', 'NCAA Baseball', 'USA', 'Men'),
    'olympics-baseball': ('BS', 'Olympic Baseball', 'World', 'Men'),
    'pwhl': ('IH', 'PWHL', 'USA / Canada', 'Women'),
    'mens-college-hockey': ('IH', "NCAA Men's Ice Hockey", 'USA', 'Men'),
    'womens-college-hockey': ('IH', "NCAA Women's Ice Hockey", 'USA', 'Women'),
    'olympics-mens-ice-hockey': ('IH', "Olympic Men's Ice Hockey", 'World', 'Men'),
    'olympics-womens-ice-hockey': ('IH', "Olympic Women's Ice Hockey", 'World', 'Women'),
    'hockey-world-cup': ('IH', 'World Cup of Hockey', 'World', 'Men'),
}
SEASONAL = ('mens-college-hockey','womens-college-hockey','pwhl')


def api(lt):
    sport = LEAGUES[lt][0]
    return 'https://site.api.espn.com/apis/site/v2/sports/'+A['SPORTS'][sport][0]+'/'+lt+'/'


def board(lt, day):
    groups = '&groups=80' if lt == 'college-football' else ''
    return api(lt)+'scoreboard?dates='+day.strftime('%Y%m%d')+groups+'&limit=250'


def plan(sports, full, reader):
    priority_days = A['priority_days'](now())
    today = priority_days[0]
    jobs = []
    if full:
        if 'AF' in sports:
            for year in (A['target']('AF',today), A['target']('AF',today)-1):
                for slug, weeks, post in [('college-football',16,1),('ufl',10,2)]:
                    q = '&groups=80' if slug == 'college-football' else ''
                    for kind, count in ((2,weeks),(3,post)):
                        jobs.extend(api(slug)+f'scoreboard?dates={year}&seasontype={kind}&week={i}'+q+'&limit=250'
                                    for i in range(1,count+1))
            jobs.extend(u.replace('groups=80', 'groups=81') for u in list(jobs) if 'groups=80' in u)
            # The last populated ESPN CFL schedule is an archive, not a current board.
            for kind, weeks in ((2,21),(3,3)):
                jobs.extend(api('cfl')+f'scoreboard?dates=2022&seasontype={kind}&week={i}'
                            for i in range(1,weeks+1))
        if 'IH' in sports:
            year = A['target']('IH',today)
            for slug in SEASONAL:
                answer = reader.get(api(slug)+'teams?limit=200')
                if not answer:
                    continue
                league = answer[0]['sports'][0]['leagues'][0]
                if league['slug'] != slug:
                    continue
                for row in league['teams']:
                    team = row['team']
                    if not team.get('isActive',True) or not str(team.get('id','')).isdigit():
                        continue
                    jobs.append(api(slug)+f"teams/{team['id']}/schedule?season={year}&seasontype=2")
            for slug, start, days in (('olympics-mens-ice-hockey',date(2026,2,11),12),
                                    ('olympics-womens-ice-hockey',date(2026,2,5),15),
                                    ('hockey-world-cup',date(2016,9,17),14)):
                jobs.extend(board(slug,start+timedelta(days=i)) for i in range(days))
        if 'BS' in sports:
            jobs.extend(board('olympics-baseball',date(2021,7,28)+timedelta(days=i)) for i in range(11))
            for year in (today.year,today.year+1):
                season = reader.get(board('college-baseball',date(year,4,4)))
                if season:
                    events = season[0]['leagues'][0]
                    if events['slug']=='college-baseball':
                        for entry in events.get('calendar',[]):
                            if isinstance(entry,str) and entry.startswith(str(year)):
                                jobs.append(board('college-baseball',date.fromisoformat(entry[:10])))
    for day in priority_days:
        for slug, (sport,_,_,_) in LEAGUES.items():
            if sport not in sports or slug.startswith('olympics') or slug=='hockey-world-cup':
                continue
            if sport=='BS' and today.month not in range(2,8):
                continue
            if slug in ('ufl','cfl') and today.month not in (range(3,7) if slug=='ufl' else range(6,12)):
                continue
            url = board(slug,day)
            jobs.append(url)
            if slug=='college-football':
                jobs.append(url.replace('groups=80','groups=81'))
    return list(dict.fromkeys(jobs))


def fixture(lt, event, url, stamp):
    sport, name, country, gender = LEAGUES[lt]
    if lt == 'college-football' and 'groups=81' in url:
        name = 'NCAA FCS'
    sides = {}
    for side in event['competitions'][0]['competitors']:
        raw = side['team']
        if not str(raw.get('id','')).isdigit() or int(raw['id']) <= 0:
            return
        profile = A['team_fields'](raw)
        logo = raw.get('logo') or ''
        if re.fullmatch(r'https://a\.espncdn\.com/guid/[a-f0-9-]{36}/logos/default\.png', logo):
            profile['logo'] = logo
        title = profile['fullName']
        if title.upper() in ('TBD','TBA','TBD TBD','UNKNOWN') or title.startswith(('Winner of ', 'Loser of ')):
            return
        # Keep the women’s and men’s teams separate even when ESPN shares a university ID.
        if sport == 'IH' and gender == 'Women' and lt != 'pwhl':
            profile['fullName'] = title+' (Women)'
        if country == 'World':
            profile.pop('country', None)
            profile.pop('city', None)
        elif country != 'USA / Canada':
            profile['country'] = country
            profile.pop('city', None)
        else:
            profile.pop('country', None)
        profile.update(leagueSlug=lt, source=url, checkedAt=stamp)
        sides[profile['id']] = profile
    row = A['parse'](sport,event,sides,url,stamp)
    if not row or row['a'] == row['b']:
        return
    row.update(id='espn-'+lt+'-'+str(event['id']), competition=name, country=country,
               gender=gender, leagueSlug=lt)
    if sport == 'IH' and lt not in SEASONAL:
        row['season'] = str(event['season']['year'])
    if sport == 'AF' and event['competitions'][0].get('dateValid') is False:
        row['timeValid'] = False
    return row, sides


def supplement(reader, rows, teams, full, deadline):
    done = defaultdict(list)
    for m in rows.values():
        if m['status']=='completed' and not m.get('detailSource'):
            done[m['leagueSlug']].append(m)
    jobs = {}
    for lt, games in done.items():
        recent = sorted(games,key=lambda g:g['start'],reverse=True)
        for m in recent[:10 if full else 1]:
            jobs[api(lt)+'summary?event='+m['id'].split('-')[-1]] = m
    if not full:
        jobs = dict(list(jobs.items())[:3])
    for u, data, stamp in reader.batch(list(jobs)):
        if time.monotonic() > deadline:
            return
        m = jobs[u]
        try:
            A['enrich'](m,data,u,stamp)
        except (ValueError,KeyError,TypeError,AttributeError,IndexError):
            continue


def rosters(reader, rows, teams, full, deadline):
    # Current team rosters are seasonal profiles, not evidence of an appearance.
    candidates = {}
    today = now().astimezone(A['THAI']).date()
    def priority(game):
        delta = (date.fromisoformat(game['date'])-today).days
        return abs(delta), delta<0
    recent = sorted((g for g in rows.values() if g['leagueSlug']=='college-football'), key=priority)
    for g in recent:
        for side in ('a','b'):
            member = teams.get(g[side])
            if member and member['id']==g[side+'Id'] and not member.get('roster'):
                candidates[api('college-football')+'teams/'+member['id']+'/roster'] = member
    if not candidates or time.monotonic() > deadline:
        return
    for u, data, stamp in reader.batch(list(candidates)[:28 if full else 1]):
        if time.monotonic() > deadline:
            break
        try:
            A['profile']('AF', data, u, stamp, candidates[u])
        except (ValueError,KeyError,TypeError,AttributeError,IndexError):
            continue


def unique(rows, baseline):
    # Future doubleheaders may have two event IDs, but only one placeholder
    # time. Keep one until ESPN confirms distinct start times. Never drop a
    # previously published ID or collapse two different confirmed games.
    seen = set()
    games = []
    for game in sorted(rows, key=lambda m:(m['id'] not in baseline,m['id'])):
        if not game.get('timeValid',True) and game['status']=='scheduled':
            key = (game['competition'],game['start'],game['aId'],game['bId'])
            if key in seen and game['id'] not in baseline:
                continue
            seen.add(key)
        games.append(game)
    return sorted(games,key=lambda m:(m['start'],m['id']))


def run(reader,sports,full):
    policy = ROOT / 'data/sports-source-backoff.json'
    if policy.is_file() and json.loads(policy.read_bytes()).get('site.api.espn.com',{}).get('retryAfter',0)>time.time():
        print('ESPN shared backoff')
        return
    deadline = time.monotonic() + (480 if full else 55)
    rows,teams,changed = {},{},Counter()
    for s in sports:
        path = OUT/(s+'-global.json.gz')
        doc = json.loads(gzip.decompress(path.read_bytes())) if path.exists() else {'sport':s}
        if doc['sport'] != s:
            raise ValueError('Incorrect sport')
        rows[s] = {m['id']:m for m in doc.get('matches',[])}
        teams[s] = doc.get('teams',{})
    baseline = {s:set(games) for s,games in rows.items()}
    for url,doc,stamp in reader.batch(plan(sports,full,reader)):
        if time.monotonic() > deadline:
            break
        lt = url.split('/sports/')[1].split('/')[1]
        if '/scoreboard?' in url:
            if not doc.get('leagues') or doc['leagues'][0]['slug'] != lt:
                continue
        else:
            if str((doc.get('team') or {}).get('id')) != url.split('/teams/')[1].split('/')[0]:
                continue
        s = LEAGUES[lt][0]
        for e in doc.get('events') or []:
            try:
                pair = fixture(lt,e,url,stamp)
                if pair is None:
                    continue
                row, profiles = pair
                if 'groups=81' in url and rows[s].get(row['id'],{}).get('competition')=='NCAA FBS':
                    continue
                prior = rows[s].get(row['id'])
                rows[s][row['id']] = A['merge'](prior,row)
                for v in profiles.values():
                    k = v['fullName']
                    if k not in teams[s] or teams[s][k]['id'] == v['id']:
                        teams[s][k] = {**teams[s].get(k,{}), **v}
                changed[s] += 1
            except (ValueError,KeyError,TypeError,AttributeError,IndexError):
                continue
    for s in sports:
        if not changed[s]:
            print(s,'no new global observations, retaining archive',flush=True)
            continue
        supplement(reader,rows[s],teams[s],full,deadline)
        if s=='AF':
            rosters(reader,rows[s],teams[s],full,deadline)
        matches = unique(rows[s].values(),baseline[s])
        doc = dict(sport=s, checkedAt=iso(now()), matches=matches, teams=teams[s])
        size = A['save'](OUT/(s+'-global.json.gz'),doc)
        print(s,len(matches),size,Counter(m['competition'] for m in matches),flush=True)
    if reader.errors:
        print('ESPN unavailable responses:',len(reader.errors),reader.errors[:2],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh',action='store_true')
    mode.add_argument('--backfill',action='store_true')
    parser.add_argument('--sport',choices=('AF','BS','IH'))
    args=parser.parse_args()
    run(A['Reader'](),[args.sport] if args.sport else ('AF','BS','IH'),args.backfill)
