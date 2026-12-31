"""Supplement verified ESPN + Transfermarkt profiles. Offline builds use only committed packets."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
TM = runpy.run_path(str(ROOT/'scripts/football-career-transfers.py'))
BASE = TM['BASE']
RAW = BASE/'bio.json.gz'
STATUS = 'data/football-profiles/bio-status.json.gz'
PLAYERS = 'davidcariboo/player-scores'
INJURY = 'xfkzujqjvx97n/football-datasets'
TROPHY = 'marwanmahmoud42/more-football-data'
SOURCES = {
    'players': (PLAYERS, 679, TM['CHECKS']['players']),
    'player_valuations': (PLAYERS, 679, '9caf4ff707905f71463a04253c5ac640b3ff9575e07912fd7c50365697efa47d'),
    'player_profiles': (INJURY, 2, '7ef9afbacf97577d099f21a0ef0ea0d46381bd4806a119f095b9562762a20096'),
    'player_injuries': (INJURY, 2, 'fab7edd70cd4be43c682172a3d7ac8c63dc8e119cd2c90ec2acd8a8f801bf192'),
    'player_national_performances': (INJURY, 2, '6eebe909cb0ddca868f510aafaf704d4945311ed10d66204473843fcc74c20a3'),
    'trophies': (TROPHY, 7, '3fd595270af1cc0bfe0fa1b928408540e76fe6606d1215a0f6a555d2c7388767'),
    'national_teams': (TROPHY, 7, '300fa8f6fc0417f69b1fbf8f612182f785c307d037ff6424c8d5e89de7ebf09b'),
}
FPL = 'https://fantasy.premierleague.com/api/bootstrap-static/'
ARCHIVE_DATE = '2025-09-15'
WIKIDATA = '''SELECT DISTINCT ?person ?id ?dob ?award ?name ?date WHERE {
 ?person wdt:P2446 ?id ; wdt:P569 ?dob ; p:P166 ?claim .
 ?claim ps:P166 ?award . OPTIONAL { ?claim pq:P585 ?date } .
 ?award rdfs:label ?name . FILTER(lang(?name)="en")
} LIMIT 60000'''
normal = TM['normal']
read = TM['read']


def packed(doc):
    return gzip.compress(json.dumps(doc, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode(), mtime=0, compresslevel=6)


def get(url, limit=48_000_000):
    req = Request(url, headers={'User-Agent': 'Rallybook/1.0 (football profiles)'})
    with urlopen(req, timeout=55) as resp:
        raw = resp.read(limit+1)
    if not raw or len(raw)>limit:
        raise ValueError('Unexpected data size')
    return raw


def table(key, folder):
    dataset, version, digest = SOURCES[key]
    path = folder/(key+'.csv') if folder else None
    filename = quote((key+'/' if dataset==INJURY else '')+key+'.csv',safe='')
    url = f'https://www.kaggle.com/api/v1/datasets/download/{dataset}/{filename}?datasetVersionNumber={version}'
    raw = path.read_bytes() if path and path.is_file() else get(url)
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError('Unverified CSV '+key)
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(raw),encoding='utf-8-sig'))


def valid(day, first, last):
    try:
        return first < day <= last and date.fromisoformat(day).isoformat()==day
    except (TypeError, ValueError):
        return False


def clean(value):
    return ' '.join((value or '').split())[:130]


def valuations(profiles, rows):
    dates = defaultdict(dict)
    for r in rows:
        pid, day = r['player_id'], r['date']
        if pid not in profiles or not valid(day, profiles[pid]['dob'], TM['AS_OF']):
            continue
        value = TM['euro'](r['market_value_in_eur'])
        # Treat null/zero as unpublished. Reject conflicting quotes for the same day.
        if value and dates[pid].setdefault(day,value)!=value:
            dates[pid][day] = None
    for pid, calendar in dates.items():
        profiles[pid]['values'] = sorted((d,v) for d,v in calendar.items() if v)


def absences(profiles, matched, rows):
    history = defaultdict(set)
    for r in rows:
        pid = r['player_id']
        if pid not in matched:
            continue
        start, end = r['from_date'], r['end_date']
        if not valid(start, profiles[pid]['dob'], ARCHIVE_DATE) or not valid(end, profiles[pid]['dob'], ARCHIVE_DATE) or end < start:
            continue
        reason = clean(r['injury_reason'])
        missed = TM['integer'](r['games_missed'])
        if reason:
            history[pid].add((start,end,reason,missed))
    for pid, records in history.items():
        # Different reasons may overlap. Do not add their missed games together.
        profiles[pid]['absence'] = sorted(records,key=lambda a:(a[:3],a[3] or 0),reverse=True)


def national(profiles, matched, teams, rows):
    names = {r['national_team_id']:clean(r['name']) for r in teams if r['name']}
    data = defaultdict(list)
    for r in rows:
        pid, name = r['player_id'], names.get(r['team_id'])
        if pid not in matched or not name:
            continue
        n,g = TM['integer'](r['matches']),TM['integer'](r['goals'])
        if n and n<=300 and (g is None or g<=300):
            data[pid].append([name,n,g])
    for pid,records in data.items():
        profiles[pid]['national'] = sorted(records, key=lambda x:-x[1])


def champions(profiles, archive, rows):
    by_event = {}
    for r in rows:
        yr = r['season']
        if not re.fullmatch(r'\d\d/\d\d',yr):
            continue
        year = 2000+int(yr[:2])
        if year>2025 or int(yr[-2:])!=(year+1)%100:
            continue
        key = (r['competition_id'], year)
        info = (r['club_id'],clean(r['club_name']),clean(r['competition_name']).replace('-',' '))
        if by_event.setdefault(key,info)!=info:
            by_event[key]=None
    wins = defaultdict(Counter)
    for g in archive['games']:
        title = by_event.get((g[2],g[3]))
        if not title or title[0] not in (g[4],g[5]):
            continue
        for uid, side, _, minutes, *_ in g[-1]:
            if g[4+side]!=title[0] or minutes<=0:
                continue
            tm, dob = archive['ids'][str(uid)]
            if tm in profiles and dob==profiles[tm]['dob']:
                wins[tm][(g[3],title[1],title[2])]+=1
    for tm, counts in wins.items():
        profiles[tm]['champions'] = [[*key,n] for key,n in sorted(counts.items(),reverse=True)]


def awards(profiles, rows, today):
    people = defaultdict(set)
    awards_by_id = defaultdict(set)
    for item in rows:
        r={k:v['value'] for k,v in item.items()}
        tm=r['id']
        if tm not in profiles or profiles[tm]['dob']!=r['dob'][:10]:
            continue
        person, award = [r[k].split('/')[-1] for k in ('person','award')]
        if not all(re.fullmatch(r'Q[1-9]\d*',v) for v in (person,award)):
            continue
        people[tm].add(person)
        name = clean(r['name'])
        if name.lower().endswith(' football league'):
            continue
        if not re.search(r'football|player of|soccer|golden (shoe|boot|boy|glove|ball)|best (young |male |female )?player|goalkeeper|striker|ballon d|FIFA|UEFA|Pichichi|goalscorer|top scorer|Guldbollen|premier league|PFA |La Liga|serie a|trophy',name,re.I):
            continue
        year = r.get('date','')[:4]
        if year and not profiles[tm]['dob'][:4]<year<=today[:4]:
            continue
        awards_by_id[tm].add((year,name,award,person))
    for tm, items in awards_by_id.items():
        if len(people[tm])==1:
            profiles[tm]['awards']=sorted(items,reverse=True)


def build(folder=None):
    roster=read(BASE/'transfers.json.gz')['players']
    ids = {p['tmId']:uid for uid,p in roster.items()}
    if len(ids)!=len(roster):
        raise ValueError('Ambiguous TM identity')
    profiles={}
    for r in table('players',folder):
        tm = r['player_id']
        if tm not in ids:
            continue
        profile = roster[ids[tm]]
        dob = r['date_of_birth'][:10]
        if dob!=profile['dob'] or r['name']!=profile['name'] or tm in profiles:
            raise ValueError('Player identity changed')
        p=profiles[tm]=dict(tm=tm,dob=dob)
        expiry=r['contract_expiration_date'][:10]
        if valid(expiry,dob,'2050-12-31') and r['current_club_name']:
            p['contract']=[clean(r['current_club_name']),expiry]
    if len(profiles)!=len(ids):
        raise ValueError('Incomplete roster crosswalk')
    valuations(profiles,table('player_valuations',folder))
    matched=set()
    for r in table('player_profiles',folder):
        tm=r['player_id']
        if tm in profiles and r['date_of_birth']==profiles[tm]['dob']:
            matched.add(tm)
    absences(profiles,matched,table('player_injuries',folder))
    national(profiles,matched,table('national_teams',folder),table('player_national_performances',folder))
    champions(profiles,read(BASE/'open.json.gz'),table('trophies',folder))
    day=datetime.now(timezone.utc).date().isoformat()
    rows = json.loads(get('https://query.wikidata.org/sparql?query='+quote(WIKIDATA)+'&format=json',
                          56_000_000))['results']['bindings']
    if not 10<len(rows)<60000:
        raise ValueError('Incomplete award data')
    awards(profiles,rows,day)
    return dict(schema=1,awardsAsOf=day,players={ids[k]:v for k,v in profiles.items() if len(v)>2})


EPL_NAMES = {'Spurs':'Tottenham Hotspur','Man Utd':'Manchester United','Man City':'Manchester City',
             'Brighton':'Brighton & Hove Albion','Leeds':'Leeds United','Bournemouth':'AFC Bournemouth',
             "Nott'm Forest":'Nottingham Forest','Newcastle':'Newcastle United','Wolves':'Wolverhampton Wanderers',
             'West Ham':'West Ham United','Burnley':'Burnley','Leicester':'Leicester City','Sheffield Utd':'Sheffield United'}


def availability(doc, clubs, previous, today):
    # Match only against the same season in the EPL by exact date of birth, name
    # and club. "d" means doubtful and is not itself proof of injury.
    year = min(str(r['deadline_time'])[:4] for r in doc['events'])
    if not year.isdigit() or int(year) not in (int(today[:4]),int(today[:4])-1):
        raise ValueError('Unexpected season')
    teams={t['id']:EPL_NAMES.get(t['name'],t['name']) for t in doc['teams']}
    if len(teams)!=20 or len(set(teams.values()))!=20 or len(doc['elements'])<300:
        raise ValueError('Incomplete FPL feed')
    roster=defaultdict(set)
    for key,item in clubs.items():
        if not re.fullmatch('eng\\.1/[1-9][0-9]*/'+year,key):
            continue
        for uid,p in item['players'].items():
            if normal(p[0]) and p[1]:
                roster[normal(item['name']),p[1],normal(p[0])].add(uid)
    records = previous.get('players',{})
    if previous and previous.get('schema')!=1:
        raise ValueError('Invalid prior FPL schema')
    matches, observations = set(),{}
    for player in doc['elements']:
        dob, club=player.get('birth_date'),teams.get(player['team'])
        if not club or not valid(dob,'1900-01-01',today):
            continue
        names=[player['first_name']+' '+player['second_name'],player.get('known_name')]
        ids=set().union(*(roster[normal(club),dob,normal(n)] for n in names if n))
        if len(ids)!=1:
            continue
        uid=next(iter(ids))
        matches.add(uid)
        status=player['status']
        if status not in ('s','d','i'):
            continue
        announced=(player.get('news_added') or '')[:10]
        if not valid(announced,dob,today):
            continue
        if uid in observations:
            raise ValueError('Duplicate FPL record')
        observations[uid]=[dob,club,status,announced]
    if len(matches)<200:
        raise ValueError('Insufficient club-season ID matches')
    for uid,(dob,club,status,announced) in observations.items():
        p=records.setdefault(uid,dict(dob=dob,reports=[]))
        if p['dob']!=dob:
            continue
        key=[club,status,announced]
        if p['reports'] and p['reports'][0][:3]==key:
            p['reports'][0][3]=today
        else:
            p['reports'].insert(0,[*key,today])
    return dict(schema=1,checked=today,matched=len(matches),players=records)


def refresh(read_committed):
    try:
        raw=read_committed(STATUS)
    except (FileNotFoundError,KeyError):
        raw=None
    old=json.loads(gzip.decompress(raw)) if raw else {}
    today=datetime.now(timezone.utc).date().isoformat()
    if old.get('checked','')>=today:
        return {}
    try:
        clubs=json.loads(gzip.decompress(read_committed('data/football-profiles/rosters.json.gz')))
        doc=json.loads(get(FPL,10_000_000))
        packet=availability(doc,clubs,old,today)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print('Keeping previous FPL observations',type(exc).__name__)
        return {}
    return {STATUS:packed(packet)}


def attach_absences(parts,profiles,folder):
    # Recheck ESPN identity in the just-built directory. Players outside the transfer
    # crosswalk can have independent availability evidence.
    index=folder/'football-index.json.gz'
    if not index.is_file():return
    people=read(index)['people']
    for filename,field in [('absences','intervals'),('absences-live','reports')]:
        path=ROOT/'data/football-profiles'/(filename+'.json.gz')
        if not path.exists():continue
        src=read(path)
        if src['schema']!=1:raise ValueError('Unknown absence schema')
        for uid,record in src['players'].items():
            person=people.get(uid)
            if not person or record['dob']!=person.get('dob'):continue
            if field=='intervals':
                transfer=profiles['players'].get(uid)
                if transfer:
                    if (record['tm'],record['dob'])!=(transfer['tmId'],transfer['dob']):continue
                elif normal(record['name'])!=normal(person['name']):continue
            row=parts[int(uid)%len(parts)]['players'].setdefault(uid,dict(dob=record['dob']))
            if row['dob']!=record['dob']:continue
            if field=='reports':
                row['bulletins']=sorted(record['reports'],key=lambda x:x[-1],reverse=True)
            else:
                # Preserve the original interval on any overlap, even after an archive refresh.
                prior=row.get('absence',[])
                added=[x for x in record['intervals'] if not any(x[0]<=b and x[1]>=a for a,b,*_ in prior)]
                if added:row['absence']=sorted(prior+added,key=lambda x:x[:2],reverse=True)


def stage(folder, profiles):
    if not RAW.exists():
        return
    doc=read(RAW)
    live=read(ROOT/STATUS) if (ROOT/STATUS).exists() else {}
    if doc['schema']!=1 or live.get('schema',1)!=1:
        raise ValueError('Unsupported football evidence')
    parts=[dict(schema=1,players={},checked=live.get('checked'),awardsAsOf=doc['awardsAsOf']) for _ in range(16)]
    for uid,row in doc['players'].items():
        person=profiles['players'].get(uid)
        if person and row['tm']==person['tmId'] and row['dob']==person['dob']:
            parts[int(uid)%16]['players'][uid]=row
    for uid,item in live.get('players',{}).items():
        # Roster-bound FPL IDs need not appear in the transfer archive.
        row=parts[int(uid)%16]['players'].setdefault(uid,{'dob':item['dob']})
        if row['dob']==item['dob']:
            row['reports']=item['reports']
    attach_absences(parts,profiles,folder)
    for i,packet in enumerate(parts):
        body=packed(packet)
        if len(body)>1_000_000:
            raise ValueError('Oversize profile evidence part')
        (folder/f'football-bio-{i}.json.gz').write_bytes(body)
    print('Football profile evidence',sum(len(p['players']) for p in parts),'FPL date',live.get('checked'))


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--historical',action='store_true')
    args.add_argument('--csv-dir',type=Path)
    args.add_argument('--availability',action='store_true')
    opts=args.parse_args()
    if opts.historical:
        result=build(opts.csv_dir)
        body=packed(result)
        if len(body)>8_000_000 or len(result['players'])<1000:
            raise ValueError('Unexpected roster size')
        if RAW.exists() and not read(RAW)['players'].keys()<=result['players'].keys():
            raise ValueError('Older player IDs would be lost')
        RAW.write_bytes(body)
    if opts.availability:
        for filename,body in refresh(lambda path: (ROOT/path).read_bytes()).items():
            (ROOT/filename).write_bytes(body)
            print('Updated',filename,len(body))
