"""Offline historical evidence plus dated public reports from the Premier League and MLS."""
import argparse
from collections import defaultdict
import csv
from datetime import date,datetime,timezone,timedelta
import gzip
import hashlib
import html
import io
import json
from pathlib import Path
import re
import runpy
import time
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parents[1]
DIR='data/football-profiles/'
ARCHIVE=DIR+'absences.json.gz'
LIVE=DIR+'absences-live.json.gz'
ROSTERS=DIR+'rosters.json.gz'
FPL='https://fantasy.premierleague.com/api/bootstrap-static/'
PREMIER='https://www.premierleague.com/en/latest-player-injuries'
CMS='https://api.premierleague.com/content/premierleague/playlist/EN/'
MLS='https://www.mlssoccer.com/league-reports/player-availability-report/'
TM=runpy.run_path(str(ROOT/'scripts/football-career-transfers.py'))
normal=TM['normal']
TBL={
    'player_profiles':('xfkzujqjvx97n/football-datasets','player_profiles%2F',2,'7ef9afbacf97577d099f21a0ef0ea0d46381bd4806a119f095b9562762a20096'),
    'player_injuries':('xfkzujqjvx97n/football-datasets','player_injuries%2F',2,'fab7edd70cd4be43c682172a3d7ac8c63dc8e119cd2c90ec2acd8a8f801bf192'),
    'transfermarkt':('irrazional/transfermarkt-injuries','',1,'3ba5e011cdeb79190d8fc14f694c64a5810ba51efc437c997b120fa8668f3174'),
}


def packed(doc):
    return gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode(),mtime=0)


def get(url,limit=1_800_000):
    request=Request(url,headers={'User-Agent':'Rallybook/1.0 (football availability)'})
    with urlopen(request,timeout=15) as resp:
        data=resp.read(limit+1)
    if not data or len(data)>limit:raise ValueError('Unexpected report size')
    return data


def table(key,folder):
    dataset,prefix,version,digest=TBL[key]
    if folder:
        data=gzip.decompress((folder/(key+'.csv.gz')).read_bytes())
    else:
        url=f'https://www.kaggle.com/api/v1/datasets/download/{dataset}/{prefix}{key}.csv?datasetVersionNumber={version}'
        data=get(url,30_000_000)
    if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Unverified injury file '+key)
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(data),encoding='utf-8-sig'))


def identities(rosters,players,profiles):
    """Retain existing ID bindings and require unique full name + DOB + citizenship otherwise."""
    result={p['tmId']:(uid,p['dob'],p['name'])for uid,p in players.items()}
    if len(result)!=len(players):raise ValueError('Ambiguous transfer IDs')
    by_id=defaultdict(set)
    for uid,name,birth,nation in rosters:
        if str(uid).isdigit() and birth and name:
            by_id[str(uid)].add((normal(name),birth,normal(nation)))
    lookup=defaultdict(set)
    for uid,names in by_id.items():
        for name,birth,_ in names:lookup[name,birth].add(uid)
    candidates=defaultdict(set)
    for r in profiles:
        tm,dob=r['player_id'],r['date_of_birth']
        name=r['player_name'].removesuffix(' ('+tm+')')
        key=normal(name)
        if not tm.isdigit() or tm in result or len(name.split())<2 or not TM['valid_day'](dob):continue
        ids=lookup.get((key,dob),set())
        if len(ids)!=1:continue
        uid=next(iter(ids))
        if uid in players or len(by_id[uid])!=1:continue
        nation=next(iter(by_id[uid]))[-1]
        if nation and nation in {normal(n) for n in r['citizenship'].split('  ')}:
            candidates[uid].add((tm,dob,name))
    for uid,rows in candidates.items():
        if len(rows)==1:
            tm,dob,name=next(iter(rows))
            result[tm]=(uid,dob,name)
    return result


def historical(ids,existing,first,second):
    """Emit only new, completed, non-overlapping records. Never infer appearances from injuries."""
    seen=defaultdict(list)
    for uid,p in existing.items():
        seen[uid].extend((x,y)for x,y,*_ in p.get('absence',[]))
    out={}
    for src,rows,cutoff in [('fd',first,'2025-09-15'),('ti',second,'2025-05-16')]:
        for row in rows:
            tm=row['player_id']
            if tm not in ids:continue
            uid,birth,name=ids[tm]
            try:
                if src=='ti':
                    if normal(name)!=normal(row['player_name']):continue
                    a,b=[datetime.strptime(row[k],'%b %d, %Y').date().isoformat() for k in ('from','until')]
                    why,count=row['Injury'],row['Games missed']
                else:
                    # Already processed by football-profile-evidence for the original profile set.
                    if existing.get(uid,{}).get('tm'):continue
                    a,b=row['from_date'],row['end_date']
                    why,count=row['injury_reason'],row['games_missed']
                span=(date.fromisoformat(b)-date.fromisoformat(a)).days
                age=(date.fromisoformat(a)-date.fromisoformat(birth)).days
            except (TypeError,ValueError):continue
            if age<15*365 or not 0<=span<=3650 or not birth<a<=b<=cutoff:continue
            if any(a<=y and b>=x for x,y in seen[uid]):continue
            reason=' '.join(why.split())
            if not reason or len(reason)>95 or reason in ('-','N/A'):continue
            missed=TM['integer'](count)
            if missed is not None and missed>span+2:missed=None
            seen[uid].append((a,b))
            p=out.setdefault(uid,dict(tm=tm,dob=birth,name=name,intervals=[]))
            p['intervals'].append([a,b,reason,missed,src])
    for p in out.values():p['intervals'].sort(reverse=True)
    return dict(schema=1,players=out)


def build(folder):
    base=ROOT/DIR
    players=TM['read'](base/'transfers.json.gz')['players']
    ids=identities(TM['espn'](),players,table('player_profiles',folder))
    doc=historical(ids,TM['read'](base/'bio.json.gz')['players'],table('player_injuries',folder),table('transfermarkt',folder))
    if len(doc['players'])<500:raise ValueError('Unexpectedly small archive')
    return doc



def year_match(y,today):
    return y.isdigit() and int(y) in (int(today[:4]),int(today[:4])-1)


def squad(rosters,feed,year):
    people=defaultdict(set)
    for k,r in rosters.items():
        if not re.fullmatch(re.escape(feed)+r'/[1-9]\d*/'+year,k):continue
        for uid,p in r['players'].items():
            if uid.isdigit() and len(p[0].split())>1 and TM['valid_day'](p[1]):
                people[normal(r['name']),normal(p[0])].add((uid,p[1]))
    return people


def pl_players(rosters,fpl,today):
    season=min(e['deadline_time'][:4] for e in fpl['events'])
    if not year_match(season,today):raise ValueError('Invalid Premier League year')
    roster=squad(rosters,'eng.1',season)
    clubs={c['id']:c['name']for c in fpl['teams']}
    aliases={'Spurs':'Tottenham Hotspur','Man Utd':'Manchester United','Man City':'Manchester City',
             'Brighton':'Brighton & Hove Albion','Leeds':'Leeds United','Bournemouth':'AFC Bournemouth',
             "Nott'm Forest":'Nottingham Forest','Newcastle':'Newcastle United','Wolves':'Wolverhampton Wanderers',
             'West Ham':'West Ham United','Leicester':'Leicester City','Sheffield Utd':'Sheffield United',
             'Ipswich':'Ipswich Town','Hull':'Hull City','Coventry':'Coventry City'}
    links=defaultdict(set)
    for player in fpl['elements']:
        team=clubs[player['team']]
        team=normal(aliases.get(team,team))
        names=[player['first_name']+' '+player['second_name'],player.get('known_name'),
               player['second_name']+' '+player['first_name']]
        for name in filter(None,names):
            label=normal(name)
            ids=roster.get((team,label),set())
            if len(ids)==1:
                uid,dob=next(iter(ids))
                if player.get('birth_date')==dob:
                    links[player['code']].add((uid,dob,team,label))
    return {key:next(iter(s)) for key,s in links.items() if len(s)==1}


def playlist(key):
    if type(key)is not int or key<1:raise ValueError('Invalid playlist ID')
    data=json.loads(get(CMS+str(key)+'?detail=DETAILED&showAllTitleTranslations=true&fullObjectResponse=true'))
    if data['id']!=key or data['type']!='playlist' or data['pageInfo']['numEntries']!=len(data['items']):
        raise ValueError('Incomplete playlist')
    return data


def pl_items(linked,doc,today):
    if not doc['title'].startswith('Injury News - '):raise ValueError('Unexpected club report')
    club=doc['title'].split(' - ',1)[1].strip()
    club={'Bournemouth':'AFC Bournemouth'}.get(club,club)
    for item in doc['items']:
        entry=item['response']
        if entry['id']!=item['id'] or entry['type']!='promo':continue
        ids=[ref['id']for ref in entry['references']if ref['type']=='SDP_FOOTBALL_PLAYER']
        if ids:
            # A conflicting player reference must never fall back to name matching.
            if len(ids)!=1 or ids[0] not in linked:continue
            candidates=[linked[ids[0]]]
        else:
            candidates=linked.values()
        matches=[(uid,birth)for uid,birth,team,name in candidates
                 if team==normal(club) and name==normal(entry['title'])]
        if len(matches)!=1:continue
        uid,birth=matches[0]
        reason=' '.join((entry['description'] or '').split())
        modified=datetime.fromtimestamp(entry['lastModified']/1000,timezone.utc).date().isoformat()
        if not birth<modified<=today or not reason or len(reason)>95:continue
        yield uid,birth,['pl',club,'listed',reason,modified,today]


def premier(rosters,today):
    page=get(PREMIER).decode()
    playlist_id=re.search(r'data-widget="injury-news/injury-news"\s+data-playlist-id="(\d+)"',page)
    if not playlist_id:raise ValueError('No official injury playlist')
    fpl=json.loads(get(FPL,10_000_000))
    linked=pl_players(rosters,fpl,today)
    if len(linked)<200:raise ValueError('Incomplete FPL identity map')
    index=playlist(int(playlist_id[1]))
    if len(index['items'])!=20 or len({i['id']for i in index['items']})!=20:raise ValueError('Incomplete club list')
    started=time.monotonic()
    for entry in index['items']:
        if time.monotonic()-started>75:raise ValueError('Collect clubs on next cycle')
        time.sleep(.25)
        doc=playlist(entry['id'])
        if doc['title']!=entry['response']['title']:raise ValueError('Club changed')
        yield from pl_items(linked,doc,today)


def mls_items(rosters,page,today):
    # Report labels refer to the published round, not a player's diagnosis or return date.
    caption=re.search(r'UPDATED THROUGH:\s*([^<>]{1,85})',page,re.I)
    if not caption:raise ValueError('Unrecognized availability report')
    label=' '.join(html.unescape(caption[1]).split())
    years=set(re.findall(r'\b20\d\d\b',label))
    if not years:years=set(re.findall(r"v-match', '[a-z]+-\d\d-\d\d-(20\d\d)'",page))
    if len(years)!=1 or not year_match(next(iter(years)),today):raise ValueError('No confirmed MLS season')
    year=next(iter(years))
    if year not in label:label=year+' · '+label
    roster=squad(rosters,'usa.1',year)
    parts=re.split(r'<div class="mls-c-ranking-header__title">\s*([^<>]+?)\s*</div>',page)
    if len(parts)<5:raise ValueError('Incomplete list')
    for name,chunk in zip(parts[1::2],parts[2::2]):
        team=html.unescape(name)
        team={'Vancouver Whitecaps FC':'Vancouver Whitecaps'}.get(team,team)
        for status,full,reason in re.findall(r'<li>\s*<strong>(OUT|QUESTIONABLE):</strong>\s*([^<>()]+?)\s*\(([^<>()]{1,78})\)\s*</li>',chunk):
            ids=roster.get((normal(team),normal(html.unescape(full))),set())
            if len(ids)!=1:continue
            uid,dob=next(iter(ids))
            yield uid,dob,['mls',team,status,html.unescape(reason).strip(),label,today]


def append(doc,key,items,today):
    observations=list(items)
    if not observations or len(observations)!=len({uid for uid,_,_ in observations}):raise ValueError('Invalid availability rows')
    for uid,birth,record in observations:
        p=doc['players'].setdefault(uid,dict(dob=birth,reports=[]))
        if p['dob']!=birth:continue
        existing=next((row for row in p['reports'] if row[:5]==record[:5]),None)
        if existing:existing[-1]=today
        else:p['reports'].insert(0,record)
    doc['days'][key]=today


def refresh(read_committed):
    try:raw=read_committed(LIVE)
    except (KeyError,FileNotFoundError):raw=None
    old=json.loads(gzip.decompress(raw)) if raw else dict(schema=1,days={},players={})
    if old['schema']!=1:raise ValueError('Unknown availability schema')
    today=datetime.now(timezone.utc).date().isoformat()
    rosters=None
    changed=False
    for key,loader in [('mls',lambda:mls_items(rosters,get(MLS).decode(),today)),('pl',lambda:premier(rosters,today))]:
        if old['days'].get(key,'')>=today:continue
        if rosters is None:rosters=json.loads(gzip.decompress(read_committed(ROSTERS)))
        try:
            append(old,key,loader(),today)
            changed=True
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
            print('Retaining previous injury report',key,type(exc).__name__)
    return {LIVE:packed(old)} if changed else {}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--historical',action='store_true')
    parser.add_argument('--csv-dir',type=Path)
    parser.add_argument('--reports',action='store_true')
    options=parser.parse_args()
    if options.historical:(ROOT/ARCHIVE).write_bytes(packed(build(options.csv_dir)))
    if options.reports:
        for path,content in refresh(lambda name:(ROOT/name).read_bytes()).items():
            (ROOT/path).write_bytes(content)
            print('Updated',path,len(content))
