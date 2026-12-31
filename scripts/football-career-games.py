"""ESPN soccer match evidence. Merge only confirmed, ID-bound final line-ups.

--refresh checks recent matches from the Rallybook archive. --bootstrap ingests
additional team schedules in bounded batches. No synthetic minutes, results
or shirt numbers. Unobserved games make no assertion about player selection.
"""
import argparse
import csv
import datetime as dt
import gzip
import io
import json
from pathlib import Path
import re
import runpy
import time
import urllib.request
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HISTORY = runpy.run_path(str(ROOT/'scripts/football-career-archive.py'))
EVIDENCE = runpy.run_path(str(ROOT/'scripts/football-match-evidence.py'))['evidence']
OUTPUT = ROOT / 'data/football-profiles/games.json.gz'
ARCHIVE = ROOT / 'dist/sports-detail/football/history.json.gz'
ROSTERS = ROOT / 'data/athletes/rosters.json.gz'
FILE = OUTPUT.relative_to(ROOT).as_posix()
CHECKPOINT = 'data/football-profiles/games-checkpoint.json'
CUPS = ('afc.champions','afc.cup','uefa.champions','uefa.europa','uefa.europa.conf','eng.fa','eng.w.fa')
SINGLE_YEAR = frozenset('usa.1 usa.w.1 nor.1 swe.1 fin.1 irl.1 isl.1 bra.1 bra.2 arg.1 arg.2 arg.3 chi.1 col.1 bol.1 par.1 per.1 ecu.1 ven.1 uru.1 chn.1 kor.1 concacaf.central.american.cup'.split())
def calendar(feed,year):
    return feed in SINGLE_YEAR or (feed in ('afc.champions','afc.cup') and year<=2022) or (feed=='jpn.1' and year<=2025)

BASE = 'https://site.api.espn.com/apis/site/v2/sports/soccer/'
REF_SOURCE = 'https://www.football-data.co.uk/mmz4281/2627/E0.csv'
ENGLAND = {'Norwich':'381','Burnley':'379','Southampton':'376','Leicester':'375',
           'Watford':'395','West Brom':'383','West Ham':'371','Wolves':'380','Sheffield United':'398',
           'Hull':'306','Brighton':'331','Brentford':'337','Bournemouth':'349',
           'Leeds':'357','Arsenal':'359','Man United':'360','Newcastle':'361',
           'Aston Villa':'362','Chelsea':'363','Liverpool':'364','Sunderland':'366',
           'Tottenham':'367','Everton':'368','Fulham':'370','Ipswich':'373',
           'Man City':'382','Crystal Palace':'384','Coventry':'388',"Nott'm Forest":'393'}
STATS = {'totalGoals':'goals','goalAssists':'assists','redCards':'red',
         'yellowCards':'yellow','totalShots':'shots','ownGoals':'own',
         'shotsOnTarget':'onTarget','saves':'saves','goalsConceded':'conceded',
         'appearances':'apps','subIns':'inCount'}
EXPECTED_ERRORS = (KeyError, ValueError, IndexError, TypeError, AttributeError, OSError)


def valid(condition):
    if not condition:
        raise ValueError('Unconfirmed soccer data')


def ident(s):
    valid(re.fullmatch('[1-9][0-9]{0,11}', str(s)))
    return str(s)


def stamp(value):
    d = dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    valid(d.tzinfo and d <= dt.datetime.now(dt.timezone.utc))
    return d.astimezone(dt.timezone.utc)


def named(value):
    valid(isinstance(value,str) and value.strip() and len(value)<160)
    return value.strip()


def score(v):
    if isinstance(v,dict):
        v = v['value']
    if isinstance(v,str):
        valid(v.isdigit() and len(v)<=3)
        v = int(v)
    valid(type(v) in (int,float) and 0 <= v <= 100 and v == int(v))
    return int(v)


def clock(play):
    s = (play.get('clock') or {}).get('displayValue','').replace("'","").strip()
    if re.fullmatch(r'(?:[1-9]?[0-9]|1[012][0-9])(?:\+[1-9][0-9]?)?',s):
        return s


def witnessed_substitutions(roster, events, tid):
    """Require the in/out pair on the same team and matching minutes on both individual logs."""
    people = {str(p['athlete']['id']):p for p in roster}
    entries, exits, duplicates = {}, set(), set()
    for event in events or []:
        if not isinstance(event,dict) or (event.get('type') or {}).get('type')!='substitution':continue
        if str((event.get('team') or {}).get('id'))!=tid or event.get('shootout'):continue
        pair = [str((row.get('athlete') or {}).get('id')) for row in event.get('participants') or []]
        if len(pair)!=2 or len(set(pair))!=2 or not all(k in people for k in pair):continue
        incoming,outgoing=pair
        if incoming in entries or outgoing in exits:
            duplicates.add(incoming)
            duplicates.update(k for k,v in entries.items() if v==outgoing)
            continue
        sub,off=people[incoming],people[outgoing]
        if sub.get('subbedIn') is not True or sub.get('starter') is not False or off.get('subbedOut') is not True:continue
        if off.get('starter') is not True and off.get('subbedIn') is not True:continue
        when=clock(event)
        if not when or any(not any(e.get('substitution') is True and clock(e)==when for e in p.get('plays') or []) for p in (sub,off)):continue
        entries[incoming]=outgoing
        exits.add(outgoing)
    return set(entries)-duplicates


def player(p, tid, witnessed=()):
    athlete = p['athlete']
    row = dict(id=ident(athlete['id']),name=named(athlete['displayName']),teamId=tid)
    started, entered, left = (p.get(k) for k in ('starter','subbedIn','subbedOut'))
    valid(all(type(v) is bool for v in (started,entered,left)) and not (started and entered))
    row['role'] = 'starter' if started else 'sub' if entered else 'unused'
    used = started or entered
    valid(used or not left)
    pos = (p.get('position') or {}).get('abbreviation')
    if pos and pos != 'SUB':
        row['position'] = named(pos)
    if re.fullmatch('[0-9]{1,3}',str(p.get('jersey'))):
        row['jersey'] = str(p['jersey'])
    for stat in p.get('stats') or []:
        key = STATS.get(stat.get('name'))
        if not key or stat.get('value') is None:
            continue
        n = score(stat['value'])
        if key in ('apps','inCount') and n==0 and entered and row['id'] in witnessed:
            # A zero-filled appearance summary can contradict a verified event.
            row['subEvidence']='event'
        elif key in ('apps','inCount') and n==1 and not used and not left:
            # Some rosters count all substitutes. A disputed unused player
            # is only listed. Never add an appearance or confirmed absence.
            valid(not any(e.get('substitution') or e.get('didScore') for e in p.get('plays') or []))
            row['role']='bench'
        elif key == 'apps':
            valid(n == int(used))
        elif key == 'inCount':
            valid(n == int(entered))
        elif key not in ('conceded','saves') or pos in ('GK','G'):
            valid(row.get(key,n) == n)
            row[key] = n
    changes = []
    events = []
    for e in p.get('plays') or []:
        if e.get('substitution') is True:
            changes.append(clock(e))
        if e.get('didScore') is not True or e.get('scoringPlay') is not True or e.get('shootout'):
            continue
        valid(used)
        minute = clock(e)
        if minute is not None:
            kind = 'own' if e.get('ownGoal') else 'penalty' if e.get('penaltyKick') else 'goal'
            events.append({'type':kind,'minute':minute})
    if len(changes) == int(entered)+int(left) and all(changes):
        if entered:
            row['enter'] = changes[0]
        if left:
            row['exit'] = changes[-1]
    own = sum(e['type']=='own' for e in events)
    if 'own' in row:
        valid(own <= row['own'])
    if 'goals' in row:
        valid(len(events)-own <= row['goals'])
    if events:
        row['events'] = events
    if not used:
        valid(not (row.get('goals') or row.get('own') or row.get('assists') or row.get('shots')))
    return row


def binding(c):
    t = c['status']['type']
    valid(t['name']=='STATUS_FULL_TIME' and t.get('completed') is True)
    sides = {v['homeAway']:v for v in c['competitors']}
    valid(len(c['competitors'])==2 and len(sides)==2)
    home, away = sides['home'],sides['away']
    for side in (home,away):
        valid(ident(side['id']) == ident(side['team']['id']))
    valid(home['id'] != away['id'])
    return [c['date'],str(home['id']),score(home['score']),str(away['id']),score(away['score'])]


def season_label(feed,year):
    # Both men's Asian club competitions changed calendar in 2023/24.
    if calendar(feed,year):
        return str(year)
    return f'{year}/{(year+1)%100:02d}'


def check_edition(feed,year,date):
    kickoff = stamp(date)
    valid(year in (kickoff.year, kickoff.year-1))
    # ESPN reuses the 2026/27 J1 key for the spring transition tournament.
    valid(feed!='jpn.1' or year!=2026 or (kickoff.year,kickoff.month)>=(2026,7))


def normalize(d, mid, expected):
    feed,start,a,sa,b,sb = expected
    valid(re.fullmatch('[a-z0-9._-]+',feed))
    h = d['header']
    valid(ident(h['id'])==ident(mid) and h['league']['slug']==feed)
    c, = h['competitions']
    valid(ident(c['id'])==mid)
    date, *participants = binding(c)
    valid(stamp(date)==stamp(start) and participants == [a,sa,b,sb])
    y = int(h['season']['year'])
    check_edition(feed,y,date)
    season = season_label(feed,y)
    names = {str(t['id']):named(t['team']['displayName']) for t in c['competitors']}
    valid(len(names)==2)
    result = dict(id=mid, start=date, season=season, feed=feed, league=named(h['league']['name']),
                  a=names[a],aId=a,b=names[b],bId=b,score=[sa,sb],
                  source='https://www.espn.com/soccer/match/_/gameId/'+mid,
                  players=[])
    if c.get('neutralSite') is True:
        result['neutral'] = True
    g = d.get('gameInfo') or {}
    venue = g.get('venue') or {}
    for label,value in [('venue',venue.get('fullName')),('city',(venue.get('address') or {}).get('city'))]:
        if value:
            result[label] = named(value)
    if type(g.get('attendance')) is int and 0 < g['attendance'] < 300000:
        result['attendance'] = g['attendance']
    refs = [v.get('fullName') or v.get('displayName') for v in g.get('officials') or []
            if str(v.get('order'))=='1']
    if len(refs)==1 and refs[0]:
        result['referee'] = named(refs[0])
    groups = d['rosters']
    valid(len(groups)==2 and {z.get('homeAway') for z in groups}=={'home','away'})
    for z in groups:
        tid = ident(z['team']['id'])
        valid(tid==(a if z['homeAway']=='home' else b))
        witnessed = witnessed_substitutions(z['roster'],d.get('keyEvents'),tid)
        people = [player(p,tid,witnessed) for p in z['roster']]
        valid(sum(p['role']=='starter' for p in people)==11)
        result['players'].extend(people)
    lineup = result['players']
    valid(len(lineup)==len(set(p['id'] for p in lineup)))
    for tid,n in ((a,sa),(b,sb)):
        stats = [p.get('goals' if p['teamId']==tid else 'own') for p in lineup]
        valid(sum(v or 0 for v in stats)<=n)
        if None not in stats:
            valid(sum(stats)==n)
    try:
        result.update(EVIDENCE(d,result))
    except (TypeError,ValueError,AttributeError,KeyError,IndexError):
        pass  # Optional media must never disqualify a confirmed match sheet.
    return result


def read_refs(raw):
    out = {}
    for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        try:
            valid(r['Div']=='E0')
            start = dt.datetime.strptime(r['Date']+' '+r['Time'],'%d/%m/%Y %H:%M')
            date = start.replace(tzinfo=ZoneInfo('Europe/London')).astimezone(dt.timezone.utc)
            key = date, ENGLAND[r['HomeTeam']], ENGLAND[r['AwayTeam']], score(r['FTHG']), score(r['FTAG'])
            ref = named(r['Referee'])
            valid(re.fullmatch(r"[A-Za-z .’'-]+",ref))
            out[key] = ref if key not in out else None
        except EXPECTED_ERRORS:
            pass
    return out


def referee_source(season):
    return REF_SOURCE.replace('2627',season[2:4]+season[-2:])


def augment(row, refs):
    if row['feed']=='eng.1' and not row.get('referee'):
        ref = refs.get((stamp(row['start']),row['aId'],row['bId'],*row['score']))
        if ref:
            row.update(referee=ref,refereeSource=referee_source(row['season']))


def fetch(url):
    time.sleep(.17)
    request = urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0 sports archive','Accept-Encoding':'gzip'})
    with urllib.request.urlopen(request,timeout=12) as f:
        buf = f.read(3_000_000)
    return gzip.decompress(buf) if buf.startswith(b'\x1f\x8b') else buf


def schedules(year):
    valid(1990 <= year <= dt.datetime.now(dt.timezone.utc).year)
    out = {}
    teams = set()
    for group in json.load(gzip.open(ROSTERS)):
        m = re.fullmatch(r'soccer/([a-z0-9._-]+)/teams/([1-9][0-9]*)',group)
        if m and HISTORY['valid_slug'](m[1]):
            teams.add(m.groups())
    # Current domestic league members alone miss clubs in earlier seasons.
    if OUTPUT.is_file():
        for row in json.load(gzip.open(OUTPUT))['games']:
            if HISTORY['valid_slug'](row['feed']) and abs(year-int(row['season'][:4]))<=1:
                for side in ('aId','bId'):
                    teams.add((row['feed'],ident(row[side])))
    for feed,tid in sorted(teams):
        try:
            out.update(team_season(feed,tid,year))
        except HTTPError as ex:
            if ex.code in (401,403,429):
                break
        except EXPECTED_ERRORS:
            continue
    return out


def current(matches):
    out = {}
    conflicts = set()
    for r in matches:
        if not isinstance(r,dict):
            continue
        try:
            if r.get('provider')!='ESPN' or r.get('status')!='completed' or r.get('sourceConflicts'):
                continue
            mid = re.fullmatch('espn-football-([1-9][0-9]*)',r['id'])
            feeds = {z[1] for t in r.get('tableKeys') or [] if len(z:=t.split('|'))==3
                     and z[0]=='ESPN' and z[1].startswith('soccer/')}
            if not mid or len(feeds)!=1:
                continue
            feed = feeds.pop()[7:]
            if not HISTORY['valid_slug'](feed):
                continue
            sa,sb = map(score,r['score'])
            stamp(r['start'])
            job = [feed,r['start'],ident(r['aId']),sa,ident(r['bId']),sb]
            if mid[1] in out and out[mid[1]]!=job:
                conflicts.add(mid[1])
            out[mid[1]] = job
        except EXPECTED_ERRORS:
            continue
    return {k:v for k,v in out.items() if k not in conflicts}


def packed(games):
    doc = {'schema':1,'games':sorted(games.values(),key=lambda g:(g['start'],g['id']),reverse=True)}
    buf = json.dumps(doc,separators=(',',':'),ensure_ascii=False).encode()
    return gzip.compress(buf,compresslevel=7,mtime=0)


def save(games):
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    tmp = OUTPUT.with_suffix('.tmp')
    tmp.write_bytes(packed(games))
    tmp.replace(OUTPUT)


def read(reader, path):
    try:
        raw = reader(path)
    except (FileNotFoundError, KeyError):
        return {}
    if not raw:
        return {}
    return json.loads(gzip.decompress(raw) if path.endswith('.gz') else raw)


def scheduled(feed, tid, now):
    year = now.year - int(not calendar(feed,now.year) and now.month<7)
    return team_season(feed,tid,year)


def team_season(feed,tid,year):
    valid(HISTORY['valid_slug'](feed) and type(year) is int and 1990<=year<=dt.datetime.now(dt.timezone.utc).year)
    doc = json.loads(fetch(f'{BASE}{feed}/teams/{ident(tid)}/schedule?season={year}'))
    valid(ident(doc['team']['id'])==tid)
    for event in doc.get('events') or []:
        try:
            c, = event['competitions']
            valid(event['season']['year']==year and event['league']['slug']==feed)
            data = binding(c)
            check_edition(feed,year,data[0])
            valid(tid in (data[1],data[3]) and str(c['id'])==ident(event['id']))
            yield ident(c['id']), [feed,*data]
        except EXPECTED_ERRORS:
            continue


def backoff(error, now):
    pause = now+21600
    retry = error.headers.get('Retry-After','') if error.headers else ''
    if retry:
        try:
            until = now+int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp()
            pause = max(pause,int(until))
        except (TypeError,ValueError,OverflowError):
            pass
    return pause


def refresh(read_committed):
    """Propose bytes for the shared collector. The caller owns all writes."""
    now = dt.datetime.now(dt.timezone.utc)
    clock = int(now.timestamp())
    prior = read(read_committed,CHECKPOINT)
    policy = read(read_committed,'data/sports-source-backoff.json')
    if clock < max(prior.get('next',0),policy.get('site.api.espn.com',{}).get('retryAfter',0)):
        return {}
    # A missing baseline must never replace the verified archive with one batch.
    archive = read(read_committed,FILE)
    if archive.get('schema')!=1 or not archive.get('games'):
        return {}
    saved = archive['games']
    games = {ident(g['id']):g for g in saved}
    valid(len(games)==len(saved))
    jobs = current(read(read_committed,ARCHIVE.relative_to(ROOT).as_posix()).get('matches',[]))
    index = HISTORY['checked_index'](read(read_committed,HISTORY['INDEX']))
    valid(set(games).isdisjoint(index['ids']))
    existing = set(games).union(index['ids'])
    known,active = HISTORY['targets'](read(read_committed,HISTORY['CLUB_SEASONS']),
                                     read(read_committed,HISTORY['CLUB_INDEX']),now,calendar)
    clubs = []
    for group in sorted(read(read_committed,ROSTERS.relative_to(ROOT).as_posix())):
        match = re.fullmatch(r'soccer/([a-z0-9._-]+)/teams/([1-9][0-9]*)',group)
        if match and HISTORY['valid_slug'](match[1]):
            clubs.append(match.groups())
    # The domestic roster index lacks continental competitions, especially
    # Thai clubs. Rotate teams attested on actual continental match sheets.
    since = now - dt.timedelta(days=365)
    cup_teams = {(g['feed'],ident(g[side])) for g in saved
                 if g['feed'] in CUPS and stamp(g['start'])>=since
                 for side in ('aId','bId')}
    # The daily board includes divisions and national teams beyond the roster feed.
    # Only accept provider-bound, completed, conflict-free fixtures as discovery seeds.
    if known:
        fresh={(ev[0],ev[side]) for ev in jobs.values() for side in (2,4)}
        historical={(g['feed'],ident(g[side]),int(g['season'][:4]))
                    for g in saved if g.get('season') and HISTORY['valid_slug'](g['feed'])
                    for side in ('aId','bId')}
        active=sorted(set(active)|cup_teams|fresh|set(clubs)|{(f,t) for f,t,_ in historical})
        known=sorted(set(known)|historical|{(f,t,now.year-int(not calendar(f,now.year) and now.month<7))
                                 for f,t in active},key=lambda x:(-x[2],x[0],int(x[1])))
    clubs.extend(sorted((cup_teams|set(active))-set(clubs)))
    cursor = prior.get('cursor',0)
    failed = {k:v for k,v in prior.get('failed',{}).items() if v>clock}
    checkpoint = {**prior,'next':clock+3600,'cursor':cursor,'failed':failed}
    proposals = {}
    additions = {}
    # Reserve a history budget even while new fixtures are arriving. Calls are sequential.
    deadline = time.monotonic()+95
    fetched = 0
    def poll_season(feed,tid,year):
        if time.monotonic()>=deadline:
            return None
        return team_season(feed,tid,year)

    def fetch_game(mid,evidence,year=None):
        nonlocal fetched
        try:
            fetched+=1
            doc = json.loads(fetch(f'{BASE}{evidence[0]}/summary?event={mid}'))
            if year is not None:
                valid(doc['header']['season']['year']==year)
            game = normalize(doc,mid,evidence)
            additions[mid] = game
        except HTTPError as exc:
            if exc.code not in (400,404):
                raise
            failed[mid] = clock+7*86400
        except EXPECTED_ERRORS as exc:
            failed[mid] = clock+(6*3600 if isinstance(exc,OSError) else 86400)

    try:
        # The shared archive may lag the current season. Cycle through clubs so
        # that each team is polled even if the same league keeps returning gaps.
        conflicts = set()
        for i in range(min(3,len(clubs))):
            pos = (cursor+i)%len(clubs)
            checkpoint['cursor'] = (pos+1)%len(clubs)
            try:
                for mid,evidence in scheduled(*clubs[pos],now):
                    if mid in jobs and jobs[mid]!=evidence:
                        conflicts.add(mid)
                    else:
                        jobs[mid] = evidence
            except HTTPError as exc:
                if exc.code not in (400,404):
                    raise
            except EXPECTED_ERRORS:
                continue
        priority=read(read_committed,'data/football-profiles/appearance-priorities.json.gz')
        plan={**prior,'priorityRows':priority if isinstance(priority,list) else []}
        pending=HISTORY['history_jobs'](known,active,plan,checkpoint,poll_season,
                     existing|set(failed)|conflicts,jobs,clock,EXPECTED_ERRORS,HTTPError)
        missing = jobs.keys()-existing-failed.keys()-conflicts-checkpoint['conflicts'].keys()
        for mid in sorted(missing,key=lambda k:(jobs[k][1],k),reverse=True)[:10]:
            if time.monotonic()>=deadline:
                break
            fetch_game(mid,jobs[mid],pending.get(mid,[None,None])[1])
            pending.pop(mid,None)
        # Checkpoints are serialized with sorted keys. Use kickoff and ID to
        # preserve deterministic oldest-first draining of the bounded backlog.
        for mid in sorted(pending,key=lambda k:(pending[k][0][1],k))[:24]:
            if time.monotonic()>=deadline:
                break
            fetch_game(mid,*pending[mid])
            pending.pop(mid,None)
        if additions and clock>=policy.get('www.football-data.co.uk',{}).get('retryAfter',0):
            missing_refs = [g for g in additions.values() if g['feed']=='eng.1' and not g.get('referee')]
            if missing_refs:
                season = max(g['season'] for g in missing_refs)
                try:
                    refs = read_refs(fetch(referee_source(season)))
                    for row in missing_refs:
                        if row['season']==season:
                            augment(row,refs)
                except HTTPError:
                    raise
                except EXPECTED_ERRORS:
                    pass
    except HTTPError as exc:
        checkpoint['next'] = backoff(exc,clock)
    if additions:
        if len(games)<6000 and not index['parts']:
            # Small initial installations retain their single-file layout.
            proposals[FILE] = packed({**games,**additions})
        else:
            proposals.update(HISTORY['append'](read_committed,index,additions,packed))
    checkpoint['last']={'time':clock,'requests':fetched,'added':len(additions),
                        'registered':len(known),'queued':len(checkpoint.get('pending',{}))}
    proposals[CHECKPOINT] = json.dumps(checkpoint,sort_keys=True,separators=(',',':')).encode()
    return proposals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    jobs = parser.add_mutually_exclusive_group(required=True)
    jobs.add_argument('--refresh',action='store_true')
    jobs.add_argument('--bootstrap',type=int,metavar='YEAR')
    parser.add_argument('--limit',type=int,default=16)
    args = parser.parse_args()
    saved = json.load(gzip.open(OUTPUT))['games'] if OUTPUT.exists() else []
    games = {g['id']:g for g in saved}
    # Appended archive IDs are part of the same namespace as the bootstrap.
    extra_path=ROOT/HISTORY['INDEX']
    extra = HISTORY['checked_index'](json.load(gzip.open(extra_path)) if extra_path.exists() else {})
    candidates = current(json.load(gzip.open(ARCHIVE))['matches']) if args.refresh else schedules(args.bootstrap)
    missing = list(candidates.keys()-games.keys()-set(extra['ids']))
    order = sorted(missing,key=lambda k:candidates[k][1],reverse=True)
    limit = max(0,min(args.limit,32 if args.refresh else 1200))
    # Retain recent priority but rotate the rest so a few incomplete feeds
    # cannot permanently block older fixtures. Keep retries bounded per run.
    if args.refresh and len(order)>limit>1:
        front = limit//2
        tail = order[front:]
        offset = (dt.datetime.now(dt.timezone.utc).toordinal() * (limit-front)) % len(tail)
        order = order[:front]+tail[offset:]+tail[:offset]
    for mid in order[:limit]:
        try:
            feed = candidates[mid][0]
            doc = json.loads(fetch(f'{BASE}{feed}/summary?event={mid}'))
            games[mid] = normalize(doc,mid,candidates[mid])
        except EXPECTED_ERRORS:
            continue
    if len(games)>len(saved):
        seasons = {g['season'] for g in games.values() if g['feed']=='eng.1' and not g.get('referee')}
        for year in sorted(seasons,reverse=True)[:4]:
            try:
                refs = read_refs(fetch(referee_source(year)))
                for game in games.values():
                    if game['season']==year:
                        augment(game,refs)
            except EXPECTED_ERRORS:
                pass
        save(games)
    print('Matches',len(games),'added',len(games)-len(saved))


if __name__=='__main__':
    main()
