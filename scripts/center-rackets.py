"""Keyless public match boards for beach volleyball and table tennis.

python3 scripts/center-rackets.py --refresh
python3 scripts/center-rackets.py --backfill [--sport BV|TT] [--days 14]

Only the public HTML schedule data and linked schedules in Volleyball World's
public sitemap are read. No third-party JavaScript, access tokens or VIS API.
Dates in output are Bangkok dates. All source timestamps require a timezone.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
import json
from pathlib import Path
import re
import runpy
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
UTC = timezone.utc
THAI = timezone(timedelta(hours=7))
VW = 'https://www.volleyballworld.com'
BEACH = VW + '/beachvolleyball/competitions/'
TABLE = 'https://scores24.live/en/table-tennis/'
SITEMAP = VW + '/sitemap/pages-en.xml'
SCORES = runpy.run_path(str(ROOT / 'scripts/scores24-sports.py'))
SCORES['SLUG']['tabletennis'] = 'table-tennis'
REJECT = (KeyError, ValueError, TypeError, AttributeError, IndexError, OverflowError)

def now():
    return datetime.now(UTC)

def iso(t):
    return t.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')

def instant(s):
    t = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if not t.tzinfo:
        raise ValueError('Missing timezone')
    return t.astimezone(UTC)

def clean(v):
    if isinstance(v, str) and len(v) <= 160 and not re.search(r'[<>\x00-\x1f]|https?://', v):
        return v.strip()
    return ''

def identity(v):
    v = str(v or '')
    if not re.fullmatch(r'[0-9a-zA-Z_-]{1,64}', v):
        raise ValueError('Missing identity')
    return v

def read(p):
    if not p.exists():
        return {}
    raw = p.read_bytes()
    return json.loads(gzip.decompress(raw) if p.suffix == '.gz' else raw)

def save(p, obj):
    raw = json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    tmp.replace(p)

def backoff(exc):
    stamp = now() + timedelta(hours=1)
    retry = exc.headers.get('Retry-After', '') if exc.headers else ''
    try:
        if re.fullmatch(r'[0-9]{1,9}', retry):
            stamp = max(stamp, now() + timedelta(seconds=int(retry)))
        elif retry:
            stamp = max(stamp, parsedate_to_datetime(retry))
    except (ValueError, TypeError, OverflowError):
        pass
    return iso(stamp)

def blocked(sport, packet):
    states = [packet]
    if sport == 'TT':
        states.append(read(ROOT / 'dist/sports-extra/index.json'))
        primary = read(ROOT / 'dist/sports-daily/index.json')
        # Respect the same one-hour throttle as the other public collectors.
        # Archived failures may stay in the index long after that window.
        if any(r.get('provider') == 'Scores24' and r.get('status') == 'failed'
               and instant(r.get('checkedAt') or x.get('lastAttemptAt') or primary['updatedAt'])
               > now() - timedelta(hours=1)
               and re.search(r'\b(?:403|429)\b', str(r.get('error', '')))
               for x in primary.get('sports', {}).values() for r in x.get('sources', [])):
            return True
    return any(state.get('retryAfter') and instant(state['retryAfter']) > now() for state in states)

def fetch(url):
    req = Request(url, headers={'User-Agent': 'Rallybook/1.0'})
    with urlopen(req, timeout=16) as response:
        if response.geturl().rstrip('/') != url.rstrip('/'):
            raise ValueError('Unexpected page')
        raw = response.read(12_000_001)
    if len(raw) > 12_000_000:
        raise ValueError('Oversized page')
    return raw.decode('utf-8'), now()

def results(sport, score, games, winner, final):
    """Check each finished game, its order, aggregate wins and declared winner."""
    limit = 2 if sport == 'BV' else 4
    if len(score) != 2 or not all(type(n) is int and 0 <= n <= limit for n in score):
        return False
    if len(games) > limit * 2 - 1:
        return False
    if final and (max(score) < 2 or score[0] == score[1] or winner not in (1, 2)
                  or score[winner-1] != max(score) or sum(score) != len(games)):
        return False
    wins = [0, 0]
    for i, (a, b) in enumerate(games):
        if not all(type(n) is int and 0 <= n <= 99 for n in (a, b)):
            return False
        goal = 11 if sport == 'TT' else 15 if i == 2 else 21
        if max(a, b) == max(goal, min(a, b)+2):
            wins[int(b > a)] += 1
        elif final or i != len(games)-1 or max(a, b) > max(goal, min(a, b)+2):
            return False
        if i < len(games)-1 and max(wins) >= (max(score) if final else limit):
            return False
    return wins == score

def fixture(sport, key, at, start, status, score, games, winner, teams, **fields):
    if (not fields['competition'] or not all(t['fullName'] for t in teams)
            or teams[0]['id'] == teams[1]['id'] or teams[0]['fullName'] == teams[1]['fullName']):
        raise ValueError('Incomplete fixture')
    if status == 'scheduled' and start < at - timedelta(minutes=20):
        raise ValueError('Outdated schedule')
    if status == 'live' and not start-timedelta(minutes=30) <= at <= start+timedelta(hours=4):
        raise ValueError('Outdated live status')
    if status == 'completed' and start > at:
        raise ValueError('Future result')
    home, away = teams
    local = start.astimezone(THAI)
    row = dict(id=key, checkedAt=iso(at), start=iso(start), date=local.date().isoformat(),
               time=local.strftime('%H:%M'), status=status, homeAwayVerified=False, score=None,
               a=home['fullName'], b=away['fullName'], aId=home['id'], bId=away['id'], **fields)
    if status != 'scheduled':
        if not results(sport, score, games, winner, status == 'completed'):
            raise ValueError('Inconsistent score')
        row.update(score=score, periods=games)
    return row, teams

def pair(s):
    if not re.fullmatch(r'\d{1,2}:\d{1,2}', s or ''):
        raise ValueError('Bad game score')
    return list(map(int, s.split(':')))

def table_match(m, league, day, at):
    start = instant(m['matchDate'])
    if (m['sportSlug'] != 'table-tennis' or league['sportSlug'] != 'table-tennis'
            or m['leagueSlug'] != league['slug'] or start.date().isoformat() != day
            or len(m['teams']) != 2):
        raise ValueError('Wrong sport, date or league')
    title = clean(league.get('name') or m.get('uniqueTournamentName'))
    teams = [dict(id=identity(t['id']), fullName=clean(t['name']),
                  country=clean((t.get('country') or {}).get('name') or (t.get('country') or {}).get('iso')))
             for t in m['teams']]
    code = str(m['status']['code'])
    state = clean(m['status'].get('name')).lower()
    if code == '100' and state in ('', 'finished', 'ended', 'ft') and m['isFinished'] is True and not m['isLive']:
        status = 'completed'
    elif m['isLive'] is True and m['isFinished'] is False and code not in ('0', '70', '100'):
        status = 'live'
    elif code == '0' and state in ('', 'not_started', 'scheduled') and not m['isFinished'] and not m['isLive']:
        status = 'scheduled'
    else:
        raise ValueError('Unconfirmed status')
    score, games = [], []
    if status != 'scheduled':
        score = pair(m['resultScore'])
        by_game = {}
        for p in m['resultScores']:
            kind = str(p['type'])
            if kind == 'FT' or kind.isdigit():
                value = pair(p['value'])
                if by_game.setdefault(kind, value) != value:
                    raise ValueError('Conflicting periods')
        if by_game.pop('FT', None) != score:
            raise ValueError('Score conflict')
        games = [by_game[str(i+1)] for i in range(len(by_game))]
    tags = {'men':'Men', 'male':'Men', 'women':'Women', 'female':'Women', 'mixed':'Mixed'}
    genders = {tags[k] for k in re.findall(r'\b(men|women|male|female|mixed)\b', title.lower())}
    explicit = [tags.get(clean(t.get('gender')).lower()) for t in m['teams']]
    if explicit[0] and explicit[0] == explicit[1]:
        genders.add(explicit[0])
    slug = clean(m.get('slug'))
    return fixture('TT', 'scores24-tabletennis-'+identity(m['id']), at, start, status,
                   score, games, m.get('winner'), teams, provider='Scores24',
                   competition=title, country=clean((league.get('country') or {}).get('name')),
                   gender=next(iter(genders)) if len(genders) == 1 else '',
                   discipline=m.get('type') if m.get('type') in ('singles','doubles','teams') else '',
                   season=str(start.year), source=TABLE+('m-'+slug if re.fullmatch(r'[a-z0-9-]+',slug) else day))

def beach_urls(body, full, today, calendar):
    routes = set(re.findall(r'<loc>'+re.escape(BEACH)+r'([a-z0-9-]+(?:/[a-z0-9-]+)?)/schedule</loc>',body))
    if not routes:
        raise ValueError('Missing competition schedules')
    def priority(path):
        return (0 if path.startswith('beach-elite/') else
                1 if 'beach-volleyball-olympic-games' in path else
                2 if '/'+str(today.year) in path or '-'+str(today.year) in path else
                3 if 'beach-volleyball-world-championships' in path else 4)
    out = []
    for path in sorted(routes, key=lambda p: (priority(p), p)):
        # Tour season overviews have no fixture list. Individual stops do.
        if path.startswith(('beach-pro-tour-', 'beach-elite', 'beach-challenge')) and ('/' not in path or path.split('/')[-1].isdigit()):
            continue
        if not full:
            bounds = calendar.get(path)
            if bounds and bounds.get('start') and bounds.get('end'):
                if bounds['end'] < str(today-timedelta(days=3)):
                    # Permanent championship URLs may roll over to a new season.
                    if '/' in path or bounds.get('checkedDay') == str(today):
                        continue
                if bounds['start'] > str(today+timedelta(days=14)) and bounds.get('checkedDay') == str(today):
                    continue
            elif bounds and bounds.get('checkedDay') == str(today):
                continue
            elif re.search(r'(19|20)\d\d$', path) and int(path[-4:]) < today.year-1:
                continue
        out.append(BEACH+path+'/schedule')
    return out

def beach_board(url, body):
    # The schedule is pre-rendered. Decode only the two public JSON values.
    stream = ''.join(json.loads(v)[1] for v in re.findall(r'self\.__next_f\.push\((\[1,.*?\])\)</script>', body))
    def extract(key, prefix):
        token = '"'+key+'":'
        return json.JSONDecoder().raw_decode(stream, stream.index(token+prefix)+len(token))[0]
    c = extract('competition', '{')
    matches = extract('initialMatches', '[')
    path = url[len(BEACH):-len('/schedule')]
    season = str(c['season']['label'])
    if (c['disciplineSlug'] != 'beachvolleyball' or c['slug'] != path.split('/')[0]
            or not re.fullmatch(r'20\d\d|19\d\d', season) or not isinstance(matches, list)
            or ('/' in path and path.split('/')[1] != ((c.get('event') or {}).get('slug') or season))):
        raise ValueError('Wrong competition')
    return path, c, matches

def beach_team(side):
    if side['kind'] != 'team':
        raise ValueError('Undecided participant')
    t = side['team']
    players = []
    for p in t.get('players') or []:
        name = ' '.join(filter(None, [clean(p.get('firstName')), clean(p.get('lastName'))]))
        if name:
            players.append(dict(name=name))
    return dict(id=identity(t['no']), fullName=clean(t['name']), country=clean(t.get('code')), roster=players)

def beach_match(m, c, url, at):
    key = identity(m['matchNo'])
    if not key.isdigit():
        raise ValueError('Invalid match number')
    start = instant(m['startsAt'])
    if not c['startsAt'] <= m['date'] <= c['endsAt'] or abs((start.date()-datetime.fromisoformat(m['date']).date()).days)>1:
        raise ValueError('Wrong competition date')
    teams = [beach_team(m['teamA']), beach_team(m['teamB'])]
    status = {'finished':'completed', 'scheduled':'scheduled', 'live':'live'}[m['status']]
    venue = m.get('venue') or {}
    name = re.sub(r'\s+(19|20)\d\d$', '', clean(c['name']))
    if c['slug'] == 'beach-elite' and not name.startswith('Beach Elite'):
        name = 'Beach Elite · '+name
    score = [m.get('scoreA'), m.get('scoreB')]
    games = [[s['a'], s['b']] for s in m.get('sets') or []]
    winner = {'a':1, 'b':2}.get(m.get('winner'))
    row, teams = fixture('BV', 'volleyballworld-beachvolleyball-'+key, at, start, status,
                         score, games, winner, teams, provider='Volleyball World',
                         competition=name, country=clean(venue.get('country')), discipline='doubles',
                         gender={'men':'Men','women':'Women','mixed':'Mixed'}[m['gender']],
                         stage=clean(m.get('stage') or m.get('pool')), stadium=clean(venue.get('name')),
                         venueAddress=clean(venue.get('city')), season=str(c['season']['label']),
                         source=url[:-len('/schedule')]+'/matches/'+key)
    if all(len(t['roster']) == 2 for t in teams):
        row['lineups'] = [[dict(name=p['name'], starter=True) for p in t['roster']] for t in teams]
    return row, teams

def collect(sport, full, days):
    path = OUT / (sport+'.json.gz')
    packet = read(path)
    if blocked(sport, packet):
        print(sport, 'provider backoff')
        return
    start = now()
    today = start.astimezone(THAI).date()
    previous = {m['id']:m for m in packet.get('matches', [])}
    profiles = packet.get('teams', {})
    calendar = packet.get('calendar', {})
    errors, accepted, skipped, conflicts, successful = [], 0, 0, 0, 0
    packet.pop('retryAfter', None)
    if sport == 'TT':
        # Each Scores24 board spans one UTC date. Keep the same four
        # requests, rotating the older recovery board with future dates.
        slot = int(start.timestamp()//3600)
        offsets = [0, -1, 1]
        if full:
            offsets += [2] + list(range(-2, -days-1, -1))
        else:
            offsets.append(-2 if slot%3 == 0 else 2+(slot-slot//3-1)%13)
        urls = [TABLE+str(today+timedelta(days=i)) for i in offsets]
    else:
        urls = [SITEMAP]
    deadline = time.monotonic() + (480 if full else 88)
    for url in urls:
        if time.monotonic() > deadline:
            errors.append('Time budget')
            break
        try:
            body, at = fetch(url)
            if url == SITEMAP:
                schedules = beach_urls(body, full, today, calendar)
                if not full:
                    def proximity(url):
                        bounds = calendar.get(url[len(BEACH):-len('/schedule')], {})
                        begins = bounds.get('start') or ''
                        ends = bounds.get('end') or ''
                        if begins and begins <= str(today) <= ends:return 0, begins
                        if begins and str(today) < begins <= str(today+timedelta(days=14)):return 1, begins
                        if not begins:return 2, ''
                        return 3, begins
                    schedules.sort(key=proximity)
                urls += schedules
                successful += 1
                continue
            if sport == 'BV':
                route, c, items = beach_board(url, body)
                calendar[route] = dict(name=clean(c.get('name')), start=c['startsAt'], end=c['endsAt'], checkedDay=str(today))
                sources = ((beach_match, (m, c, url, at)) for m in items)
            else:
                day = url.split('/')[-1]
                groups = SCORES['extract'](body, 'tabletennis', day)
                sources = ((table_match, (m,g['league'],day,at)) for g in groups for m in g['matches'])
            count, bad = 0, 0
            for parse, args in sources:
                try:
                    row, teams = parse(*args)
                except REJECT:
                    bad += 1
                    continue
                old = previous.get(row['id'])
                if old and (any(old[k] != row[k] for k in ('aId', 'bId','provider')) or
                            (old['status']=='completed' and (row['status']!='completed' or old.get('score') != row.get('score')))):
                    conflicts += 1
                    continue
                previous[row['id']] = row
                for t in teams:
                    profiles[t['fullName']] = t
                count += 1
            successful += 1
            accepted += count
            skipped += bad
            print(sport, url.split('/competitions/')[-1], count, 'skipped', bad, flush=True)
        except (OSError, *REJECT) as exc:
            errors.append([url, str(exc)[:100]])
            print(sport, 'failed', errors[-1], flush=True)
            if isinstance(exc, HTTPError) and exc.code in (401, 403, 429):
                packet['retryAfter'] = backoff(exc)
                break
        finally:
            time.sleep(0.45)
    end = now()
    retained, ids = [], {}
    for m in previous.values():
        if ((m['status'] == 'scheduled' and instant(m['start']) < end-timedelta(minutes=20)) or
                (m['status'] == 'live' and instant(m['checkedAt']) < end-timedelta(minutes=15))):
            m.update(status='unconfirmed', score=None)
            m.pop('periods', None)
        retained.append(m)
        for side in ('a', 'b'):
            ids.setdefault(m[side], set()).add(m[side+'Id'])
    if successful:
        packet.update(sport=sport, checkedAt=iso(end),
                      matches=sorted(retained, key=lambda m: (m['start'],m['id'])),
                      teams={k:v for k,v in profiles.items() if ids.get(k)=={v['id']}})
        if calendar:
            packet['calendar'] = calendar
    if not packet.get('matches'):
        raise RuntimeError(sport+' has no available verified fixtures')
    packet['lastRun'] = dict(at=iso(end), successful=successful, accepted=accepted,
                             skipped=skipped, conflicts=conflicts, errors=errors)
    save(path, packet)
    print(sport, len(retained), Counter(m['status'] for m in retained), len(errors), 'errors', flush=True)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh', action='store_true')
    mode.add_argument('--backfill', action='store_true')
    p.add_argument('--sport', choices=('TT','BV'))
    p.add_argument('--days', type=int, default=14, help='TT source days to backfill (3–60)')
    args = p.parse_args()
    if not 3 <= args.days <= 60:
        p.error('--days must be 3–60')
    failures = []
    for s in [args.sport] if args.sport else ['TT','BV']:
        try:
            collect(s, args.backfill, args.days)
        except (OSError, RuntimeError, *REJECT) as exc:
            # A missing/corrupted seed must not prevent the other sport's run.
            failures.append(s+' '+str(exc)[:130])
    if failures:
        raise SystemExit(' | '.join(failures))
