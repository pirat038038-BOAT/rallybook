"""Ice hockey leagues from public AiScore tournament HTML, without executing page scripts."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
import gzip
import json
import re
import runpy
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
C = runpy.run_path(str(ROOT / 'scripts/center-international.py'))
decode = runpy.run_path(str(ROOT / 'scripts/nuxt-literal.py'))['decode']
UTC, THAI = C['UTC'], C['THAI']
clean, require, ident = C['clean'], C['require'], C['ident']
now, iso, SKIP = C['now'], C['iso'], C['SKIP']
# Explicit competition IDs. NHL, KHL, Elite League, PWHL, NCAA and international
# events already collected by other feeds are excluded at the source.
LEAGUES = {
    '59gkllbgrri3kxd':'SHL', 'mo07dvbjo4sx7nx':'Extraliga',
    'yzrknrbjeosjqle':'Deutsche Eishockey Liga', '9oj7xwbo0yteqg3':'Tipos Extraliga',
    'r8lk2ebevxu0k36':'Liiga', '63kvwbmxmlbzqez':'Oberliga',
    '0ndkzpb56nsg73z':'Alps Hockey League','8vmqyyb2wdfeq9r':'ICE Hockey League',
    'zjek3mbl3mhvqo2':'Chance Liga', '0ndkzpb5jnbg73z':'DEL 2',
    '0m2q1jbo1nfpq6x':'Slovak 1. Liga', 'mo07dvbjorax7nx':'Erste Liga',
    '9oj7xwboeyceqg3':'MHL', '5wv78nboevij7rj':'Asia League',
    'n527rwb8wnc1qev':'Kazakhstan Hockey Championship', 'wv78nbpj0ouj7rj':"Women's Hockey League",
    '5wv78nbomvaj7rj':'HockeyAllsvenskan', 'r8lk2ebe4ph0k36':'HockeyEttan',
    'el6keeblmxbnk5d':'SDHL, Women', '5xvkjpb6noark93':'Sky Swiss League',
    '8vmqyyb2mdaeq9r':'VHL', '8vrqwwbwrytjqn2':'Spengler Cup',
    'jr7o8b6w3yb1q0e':'FPHL','w34kgvb90ei1ko9':'Southern Professional Hockey League',
    'n527rwb8mmi1qev':'East Coast Hockey League',
}


def page(body):
    raw = re.search(r'<script[^>]*>(window\.__NUXT__=.*?)</script>', body, re.S)
    return decode(raw[1])['data'][0]


def club_name(team):
    # These clubs share a source label even when facing each other.
    title = clean(team['name'])
    if title == 'Hannover' and team['id'] in ('63kvwbxz3xspqez','j374mbo86ear7o6'):
        return title+' ('+team['id'][:5]+')'
    if title == 'Khimik Voskresensk' and team['id']=='o07dvbd133zb97n':
        return title+' (Women)'
    return title


def match(m, teams, stages, meta):
    require(m['competition']['id']==meta['competitionId'] and m['sportId']==8)
    start = datetime.fromtimestamp(m['matchTime'],UTC)
    pair = []
    for side in ('homeTeam','awayTeam'):
        club = teams[m[side]['id']]
        detail = m[side+'Detail']
        require(club['id']==detail['id'] and club['name']==detail['name'] and clean(club['name']))
        pair.append(club)
    a,b = pair
    require(a['id'] != b['id'] and club_name(a) != club_name(b))
    status = (m['matchStatus'],m['statusId'])
    score, extra = None, {}
    if status == (1,1):
        require(start > now()-timedelta(minutes=20))
        state = 'scheduled'
    else:
        require(start <= now() and status in ((3,100),(3,105),(3,110)))
        state = 'completed'
        parts = m['ihScores']
        score = parts['ft']
        require(len(score)==2 and all(type(n) is int and 0<=n<=50 for n in score))
        require(score == [m['homeScoresT'],m['awayScoresT']])
        labels = ['p1','p2','p3'] + {100:[],105:['ot'],110:['ot','ap']}[m['statusId']]
        periods = [parts.get(k) for k in labels]
        if all(isinstance(p,list) and len(p)==2 and all(type(n) is int and 0<=n<=50 for n in p) for p in periods):
            if [sum(z) for z in zip(*periods)]==score:
                extra.update(periods=periods, periodLabels=labels)
        if status[1]!=100:
            extra['decidedBy'] = 'overtime' if status[1]==105 else 'shootout'
    stage = stages.get((m.get('stage') or {}).get('id'))
    if stage:
        extra['stage'] = stage
    # This board has no named bookmakers, market or observation times.
    # Do not interpret or relabel its anonymous arrays of odds.
    local = start.astimezone(THAI)
    return dict(id='aiscore-hockey-'+ident(m['id']),date=str(local.date()),time=local.strftime('%H:%M'),
                start=iso(start),a=club_name(a),b=club_name(b),aId=ident(a['id']),bId=ident(b['id']),
                score=score,status=state,discipline='teams',homeAwayVerified=True,**meta,**extra)


def group(data, teams, season):
    require(data['sportId']==8 and data['season']['id']==season and data['rows'])
    rows = []
    for item in data['rows']:
        tid = ident(item['team']['id'])
        # Public table headers: #, Team, P, W, L, Goals, PTS.
        detail = item['detail']
        rank,points,played,w,l,gf,ga = [int(detail[k]) for k in ('1','7','10','13','19','22','25')]
        require(played==w+l and min(played,w,l,gf,ga)>=0 and rank>0)
        rows.append(dict(team=club_name(teams[tid]),id=tid,seed=rank,played=played,
                         w=w,l=l,scored=gf,allowed=ga,points=points))
    require(len({row['id'] for row in rows})==len(rows))
    require(sorted(row['seed'] for row in rows)==list(range(1,len(rows)+1)))
    return dict(division=clean(data['name']),rows=sorted(rows,key=lambda r:r['seed']))


def ingest(feed, key, url, data):
    detail = data['compTopData']['compDetail']
    comp = detail['competition']
    require(comp['id']==key and comp['sportId']==8 and clean(comp['name'])==LEAGUES[key])
    season = next((s for s in detail['seasons'] if s['id']==comp['curSeasonId']),None)
    require(season and re.fullmatch(r'(?:20\d\d|\d\d-\d\d)',season['year']))
    year = '20'+season['year'][:2] if '-' in season['year'] else season['year']
    country = clean(comp['country']['name'])
    if country=='Czech':country='Czech Republic'
    if LEAGUES[key]=='Asia League':country='Asia'
    meta = dict(provider='AiScore',source=url,competitionId=key,competition=LEAGUES[key],
                season=year,country=country,gender='Women' if 'Women' in LEAGUES[key] else 'Men',checkedAt=iso(now()))
    result = data['resultData']
    teams = {t['id']:t for t in result['teams'] if t.get('sportId')==8}
    stages = {t['id']:clean(t.get('name')) for t in result.get('stages',[]) if t.get('name')}
    count = 0
    seen = set()
    for m in sorted(result['matches'], key=lambda r:('aiscore-hockey-'+str(r.get('id')) not in feed.rows,str(r.get('id')))):
        try:
            row = match(m,teams,stages,meta)
            require(abs(int(row['date'][:4])-int(year))<=1)
            old = feed.rows.get(row['id'])
            if old:
                require(all(old[k]==row[k] for k in ('competitionId','provider','aId','bId')))
                if old['status']=='completed':
                    require(row['status']=='completed' and old['score']==row['score'])
            slot = row['start'],row['aId'],row['bId']
            if slot in seen and not old:
                continue
            seen.add(slot)
            feed.rows[row['id']] = row
            count += 1
            for side in ('a','b'):
                t = teams[row[side+'Id']]
                profile = dict(id=t['id'],fullName=row[side])
                if re.fullmatch(r'https://img[0-9]\.aiscore\.com/v2/team/[a-zA-Z0-9_-]+\.png(?:!w\d+)?',t.get('img') or ''):
                    profile['logo']=t['img']
                feed.teams[row[side]] = profile
        except SKIP:
            feed.counts['skipped'] += 1
    feed.counts['accepted'] += count
    if not count:
        return
    groups = []
    for item in (result.get('tables') or {}).get('tables',[]):
        try:
            groups.append(group(item,teams,season['id']))
        except SKIP:
            continue
    if groups:
        # Prefer an explicit overall table to duplicating the same clubs in
        # simultaneous division and conference tables.
        members = {r['id'] for g in groups for r in g['rows']}
        full = [g for g in groups if len(g['rows'])==len(members)]
        if full:
            groups = full[:1]
        if sum(len(g['rows']) for g in groups)==len(members):
            feed.tables[key,year]=dict(groups=groups,**meta)


def league_plan(rows, at):
    keys = list(LEAGUES)
    offset = ((at.toordinal()*24+at.hour)*8)%len(keys)
    today = at.astimezone(THAI).date()
    ranks = {str(today): 0, str(today+timedelta(days=1)): 1}
    priority = {}
    for row in rows:
        if row['date'] in ranks:
            key = row['competitionId']
            priority[key] = min(priority.get(key, 2), ranks[row['date']])
    # Keep the hourly rotation among leagues of equal priority.
    return sorted(keys[offset:]+keys[:offset], key=lambda key: priority.get(key, 2))


def collect(full):
    feed = C['Feed']('IH',full)
    feed.path = OUT/'IH-intl.json.gz'
    feed.doc = json.loads(gzip.decompress(feed.path.read_bytes())) if feed.path.exists() else {}
    require(feed.doc.get('sport','IH')=='IH')
    feed.rows = {r['id']:r for r in feed.doc.get('matches',[])}
    feed.teams = feed.doc.get('teams',{})
    feed.tables = {(t['competitionId'],t['season']):t for t in feed.doc.get('tables',[])}
    tt = OUT/'TT-international.json.gz'
    for packet in (feed.doc,json.loads(gzip.decompress(tt.read_bytes())) if tt.exists() else {}):
        for host, until in packet.get('providerBackoff',{}).items():
            feed.defer[host] = max(until, feed.defer.get(host,0))
    feed.deadline=time.monotonic()+(170 if full else 50)
    keys = list(LEAGUES) if full else league_plan(feed.rows.values(), now())
    for key in keys:
        url = C['AI']+'ice-hockey/tournament-/'+key
        data = feed.read(url,page)
        if not data:
            continue
        try:
            ingest(feed,key,url,data)
        except SKIP as error:
            feed.errors.append([url,type(error).__name__])
    if not feed.counts['accepted'] and feed.defer==feed.doc.get('providerBackoff',{}):
        print('No fresh hockey observations, retaining existing archive')
        return
    feed.doc['tables']=list(feed.tables.values())
    feed.save()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--backfill',action='store_true')
    mode.add_argument('--refresh',action='store_true')
    collect(cli.parse_args().backfill)
