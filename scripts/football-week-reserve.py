"""Isolate daily backup sources from fixture, odds and pre-match pipelines."""
import argparse
from collections import Counter
import datetime as dt
import json
import os
import re
from pathlib import Path
import runpy
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from lxml.etree import LxmlError

ROOT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(str(ROOT/'scripts/football-week-team-records.py'))
WEEK, TZ = BASE['WEEK'], BASE['TZ']
SCRIPT = WEEK['script']
ALT = SCRIPT('football-week-alternative')
DOM = SCRIPT('football-week-domestic')
ROUNDS = BASE['LEAGUE']['ROUNDS']
OVERLAY = BASE['LEAGUE']['OVERLAY']
instant, digest = BASE['instant'], BASE['CACHE']['digest']
INVALID = WEEK['INVALID'] + (LxmlError, StopIteration, UnicodeError)
GROUPS = SCRIPT('football-week-prior-groups')
GROUP_CLUBS = {
    ('India','Indian Football League'):('Samaleswari SC','Samaleswari_SC','Indian_Football_League'),
    ('Syria','Syria. Premier League'):('Qamislo sport','Qamishli_Sport','Syrian_Premier_League'),
}
MAX_CALLS = 48
MAX_SECONDS = 145
LEAGUE = BASE['LEAGUE']
# The article naming (calendar year in Jordan) and league size apply to this season only.
PROMOTED = {
    (524,2026): ('2025–26_Iraqi_Premier_Division_League','Iraqi Premier Division League',20,38,{
        'Al Jolan SC':('2135449','Al-Jolan SC','Al-Jolan_SC'),
        'Ghaz Al-Shamal':('edq09igrmni4qxg','Ghaz Al Shamal','Ghaz_Al-Shamal_SC'),
        'Karbala':('edq09im5yws4qxg',"Karbala'a",'Karbala_SC')}),
    ('jord',2026): ('2025_Jordanian_First_Division_League','Jordanian First Division League',14,13,{
        'Al-Arabi Irbid':('al-arabi-irbid','العربي','Al-Arabi_SC_(Irbid)')}),
}


def promotion_table(raw, code, year, checked, now):
    from lxml import html
    title, _, size, games, _ = PROMOTED[code,year]
    source = LEAGUE['source_url'](title)
    if not (0<len(raw)<=10_000_000 and dt.timedelta()<=now-instant(checked)<=dt.timedelta(days=1)):
        raise ValueError('Stale prior league')
    if code==524:
        table = LEAGUE['parse'](raw,title,checked,now,previous=True)[('League table','')]
        rows = table['rows']
    else:
        doc = html.fromstring(raw,parser=html.HTMLParser(encoding='UTF-8',no_network=True))
        license_url = LEAGUE['LICENSE']
        if (doc.xpath('//link[@rel="canonical"]/@href')!=[source]
                or doc.xpath('//title/text()')!=[title.replace('_',' ')+' - Wikipedia']
                or not any(x in (license_url,license_url+'deed.en') for x in doc.xpath('//link[@rel="license"]/@href'))):
            raise ValueError('Unverified prior league')
        table, = doc.xpath('//table[contains(@class,"wikitable")][.//tr[1]/*[1][normalize-space(.)="Pos"]]')
        data = table.xpath('./tbody/tr|./tr')
        if ([LEAGUE['text'](c) for c in data[0][:10]]!=['Pos','Team','Pld','W','D','L','GF','GA','GD','Pts']
                or LEAGUE['text'](table.xpath('preceding::h2[1]')[0])!='League table'):
            raise ValueError('Not a league table')
        rows = LEAGUE['parse_rows'](data[1:],title)
    if len(rows)!=size or any(s['played']!=games for s in rows):
        raise ValueError('Incomplete prior league')
    return dict(source=source,provider='Wikipedia',attribution=LEAGUE['ATTRIBUTION'],license=LEAGUE['LICENSE'],
                rows=rows,checkedAt=checked,previous=True,seasonYear=year-1,leagueId=('tier2-'+str(code)),
                season=f'{year-1}/{year}',asOf=None,scope='')


def promoted_prior(row, code, entry, tables):
    year = entry['standings'][0]['seasonYear']
    if (code,year) not in PROMOTED or adapter(code)['urls'](code,year)[1] not in tables:
        return
    title, league, _, _, teams = PROMOTED[code,year]
    old = tables.get(LEAGUE['source_url'](title))
    if not old or old['leagueId']!='tier2-'+str(code):
        return
    for i, side in enumerate(('a','b')):
        current = entry['standings'][i]
        if row[side] not in teams:
            continue
        ident, name, article = teams[row[side]]
        if (current['teamId']==ident and current['name']==name
                and not entry['previous'][i]):
            match, = [r for r in old['rows'] if r['teamId']==article]
            entry['previous'][i] = dict(LEAGUE['attributes'](old),name=match['name'],teamId=ident,
                sourceTeamId=ident,article=article,rank=match['rank'],country=row['country'],league=league,
                currentLeague=row['competition'],currentTier=1,priorTier=2,basis='closed_adjacent_league_verified_team')



def postponed_group(row, code):
    """Only league records for identified clubs. This date is not a new kickoff."""
    event = row['id'].removeprefix('betapilive-football-')
    clubs = DOM['GROUP_IDS'].get(code,{})
    others = row.get('alsoReportedBy',[])
    return (row.get('provider')=='Betapilive' and row.get('statusDetail')=='postponed'
            and row.get('countryBasis')=='league' and row.get('discipline')=='teams'
            and not row.get('supplemental') and event!=row['id'] and re.fullmatch('[0-9a-f]{24}',event)
            and isinstance(row.get('source'),str) and re.fullmatch(
                r'https://stats\.betapilive\.com/football/match/[A-Za-z0-9_-]+-'+event,row['source'])
            and row.get('start')==f"{row['date']}T{row['time']}:00+07:00"
            and all(row[k] in clubs and clubs[row[k]][0]==row.get(k+'Id') for k in ('a','b'))
            and isinstance(others,list) and all(isinstance(o,dict) and not o.get('mappingConflict') for o in others))


def candidate(row, day, now):
    if (not isinstance(row,dict) or row.get('date')!=day or row.get('sport','football')!='football'
            or not all(isinstance(row.get(k), str) and row[k] for k in ('country','competition','id'))
            or row.get('status') not in ('scheduled','live','completed','unconfirmed','postponed')
            or row.get('gender') not in ('men','',None) or row.get('identityVerified') is False
            or row.get('kickoffConfirmed') is False or any(row.get(k) for k in ROUNDS['CONFLICTS'] if k!='supplemental')
            or not ROUNDS['names'](row.get('a'),row.get('b'))):
        return
    key = row.get('country'),row.get('competition')
    code = ALT['LEAGUES'].get(key) or DOM['LEAGUES'].get(key)
    if key in GROUP_CLUBS and GROUP_CLUBS[key][0] in (row['a'],row['b']):
        code = row['country']
    if code is None:
        return
    if (code==524 and row.get('provider')=='Betapilive' and DOM['LEAGUES'].get(key)=='iraq'
            and all(row[k] in DOM['IRAQ'] for k in ('a','b'))):
        code = 'iraq'
    start, stamp = instant(row.get('start')), instant(row.get('checkedAt'))
    if (not start or not stamp or stamp>now or start.second or start.microsecond
            or start.astimezone(TZ).date().isoformat()!=day
            or start.astimezone(TZ).strftime('%H:%M')!=row.get('time')):
        return
    if row.get('status')=='postponed':
        if not postponed_group(row,code):
            return
    elif row.get('provider')=='MoviOdds':
        if (row.get('countryBasis')!='league' or row.get('discipline')!='teams'
                or row.get('aId') or row.get('bId') or OVERLAY['REVIEWED'].get(key[1])!=key[0]
                or not OVERLAY['recover'](dict(row,discipline=None,fieldEvidence={}),day,now)):
            return
    elif (row.get('provider')!='Betapilive' and not (code=='India' and row.get('provider')=='ESPN')
          or not ROUNDS['safe'](row)):
        return
    year = int(day[:4])-int(day[5:7]<'07')
    return code, year


def adapter(code):
    return ALT if isinstance(code,int) else DOM


def plan(boards, now):
    targets, jobs = {}, {}
    today = now.astimezone(TZ).date()
    for day,board in sorted(boards.items()):
        entries = []
        refs = Counter()
        for row in board['matches']:
            key = candidate(row,day,now)
            if not key:
                continue
            code,year = key
            ids = [(row['provider'],code,instant(row['start']),row[k]) for k in ('a','b')]
            if row['provider']=='MoviOdds':
                ids.append(('MoviOdds',row['sourceMatchId']))
            else:
                ids.extend((row['provider'],instant(row['start']),row[k]) for k in ('aId','bId'))
            refs.update(ids)
            entries.append((row,key,ids))
        for row,(code,year),ids in entries:
            if any(refs[x]!=1 for x in ids) or year!=today.year-int(today.month<7):
                continue
            targets[day,row['id']] = (row,code)
            if code in ('India','Syria'):
                if code in GROUPS['urls'](year):
                    jobs[GROUPS['urls'](year)[code]] = (code,year,True)
                continue
            for prior,url in enumerate(adapter(code)['urls'](code,year)):
                if url:
                    jobs[url] = code,year,bool(prior)
            if (code=='south' and 'Hapoel Mahane Yehuda' in (row['a'],row['b'])
                    and (extra:=DOM['urls']('southB',year)[1])):
                jobs[extra] = ('southB',year,True)
            if code=='iraq':
                jobs[ALT['urls'](524,year)[1]] = (524,year,True)
                code = 524
            bridge = PROMOTED.get((code,year))
            if bridge and any(row[k] in bridge[4] for k in ('a','b')):
                jobs[LEAGUE['source_url'](bridge[0])] = ('tier2-'+str(code),year,True)
            if code==127:
                jobs[ALT['urls'](128,year)[1]] = (128,year,True)
    return targets, jobs

def valid(table, job, url, now):
    code, year, prior = job
    stamp = instant(table.get('checkedAt'))
    return (table.get('leagueId')==code and table.get('source')==url and table.get('rows')
            and stamp and stamp<=now and table.get('seasonYear')==year-int(prior)
            and table.get('previous') is prior and
            (now-stamp<dt.timedelta(days=7) if prior else stamp.astimezone(TZ).date()==now.astimezone(TZ).date()))


def parse_job(raw, url, checked, job, now):
    code, year, prior = job
    if code in ('India','Syria'):
        table = GROUPS['parse'](raw,code,year,checked,now)
    elif str(code).startswith('tier2-'):
        parent, = [k for k,y in PROMOTED if year==y and code=='tier2-'+str(k)]
        table = promotion_table(raw,parent,year,checked,now)
    else:
        table = adapter(code)['parse'](raw,code,year,checked,now,previous=prior)
    return table


def collect(jobs, cache, fetch, clock, delay, *, parse=parse_job, validate=valid, limits=None):
    """Deduplicate URLs and bound requests across hosts, including retries."""
    max_calls, max_seconds = limits or (MAX_CALLS, MAX_SECONDS)
    now = clock()
    saved = cache.get('pages',{}) if isinstance(cache,dict) and cache.get('version')==1 else {}
    tables, attempts, errors = {}, {}, {}
    for url, job in jobs.items():
        try:
            item = saved.get(url,{})
            table = item.get('table')
            if table and item.get('checksum')==digest(table) and validate(table,job,url,now):
                tables[url] = table
            stamp = instant(item.get('attempt'))
            if stamp and stamp<=now:
                attempts[url] = stamp
        except INVALID:
            continue
    start, recent, paused = time.monotonic(), {}, set()
    count, reused = 0, len(tables)
    if fetch:
        for url in sorted(jobs,key=lambda x:attempts[x].timestamp() if x in attempts else 0):
            host = urlsplit(url).hostname
            if host in paused or url in tables:
                continue
            last = attempts.get(url)
            if last and last.astimezone(TZ).date()==now.astimezone(TZ).date() and now-last<dt.timedelta(hours=6):
                continue
            if time.monotonic()-start>=max_seconds or count>=max_calls:
                errors['remaining'] = 'deferred'
                break
            prior = jobs[url][2]
            if host in recent:
                time.sleep(max(0,delay-(time.monotonic()-recent[host])))
            recent[host] = time.monotonic()
            count += 1
            attempts[url] = clock()
            try:
                raw, checked = fetch(url, 43200 if prior else 900)
                table = parse(raw,url,checked,jobs[url],clock())
                if not validate(table,jobs[url],url,clock()):
                    raise ValueError('Rejected mismatched table')
                tables[url] = table
                attempts[url] = instant(table['checkedAt'])
            except INVALID as exc:
                if isinstance(exc,TimeoutError) or isinstance(exc,HTTPError) and exc.code in (403,429,503):
                    paused.add(host)
                errors[url] = type(exc).__name__
    pages = {url:dict(attempt=stamp.isoformat()) for url,stamp in attempts.items()}
    for url,table in tables.items():
        pages.setdefault(url,{}).update(table=table,checksum=digest(table))
    return tables,dict(version=1,pages=pages),dict(reused=reused,requests=count,accepted=len(tables)-reused,errors=errors)

def group_record(row, entry, tables):
    if not entry:
        return
    country = row['country']
    fixture, club, slug = GROUP_CLUBS[country,row['competition']]
    pair = entry['standings']
    year = int(row['date'][:4])-int(row['date'][5:7]<'07')
    source = LEAGUE['source_url'](LEAGUE['season_title'](slug,year))
    prior = tables.get(GROUPS['urls'](year).get(country))
    if (not prior or len(pair)!=2 or entry['source']!=source
            or not all(t['teamId']==entry['sourceTeamIds'][i] and t['provider']=='Wikipedia'
                       and t['basis']==LEAGUE['BASIS'] and t['source']==source and t['seasonYear']==year
                       and t['league']==row['competition'] for i,t in enumerate(pair))):
        return
    i = [row['a'],row['b']].index(fixture)
    if pair[i]['teamId']!=club or entry['previous'][i]:
        return
    hit, = [t for t in prior['rows'] if t['teamId']==club]
    meta = {k:prior[k] for k in ('provider','attribution','license','checkedAt','source','season','seasonYear')}
    ranks = [None,None]
    ranks[i] = dict(hit,**meta,country=country,sourceTeamId=club,currentLeague=row['competition'],
                    basis='closed_prior_group_verified_team')
    return dict(source=source,sourceTeamIds=entry['sourceTeamIds'],standings=pair,checkedAt=entry['checkedAt'],
                previous=ranks,priorOnly=True)


def resolve(row, code, form, tables, now):
    mid, day = row['id'], row['date']
    link = BASE['binding'](row)
    if isinstance(code,int):
        entry = ALT['lookup'](row,day,now,tables)
    else:
        current = form.get('footballTeamSeasons',{}).get(mid,{})
        if current.get('binding') != link:
            current = None
        if code in ('India','Syria'):
            entry = group_record(row,current,tables)
        else:
            entry = DOM['lookup'](row,day,now,tables,current)
    if not entry:
        return
    promoted_prior(row,524 if code=='iraq' else code,entry,tables)
    start, observed = instant(row['start']), instant(entry['checkedAt'])
    if observed>now or any(s and instant(s['checkedAt'])>now for s in entry['previous']):
        return
    if row.get('status')=='postponed':
        entry.update(postponed=True,predictionEligible=False)
    entry.update(binding=link,afterKickoff=observed>=start and not entry.get('postponed'))
    old = form.get('footballReserve',{}).get(mid,{})
    if old.get('binding')==link and old.get('postponed')==entry.get('postponed'):
        # Keep the original pre-match observation once the fixture has started.
        if (old.get('sourceTeamIds')!=entry['sourceTeamIds'] or old.get('source')!=entry['source']
                or instant(old['checkedAt'])>observed or (entry['afterKickoff'] and not old.get('afterKickoff'))
                or any(a['played']>b['played'] for a,b in zip(old['standings'],entry['standings']))):
            return
        for i, prior in enumerate(old['previous']):
            if (prior and prior.get('teamId')==entry['sourceTeamIds'][i]
                    and prior.get('seasonYear')==entry['standings'][i]['seasonYear']-1):
                entry['previous'][i] = entry['previous'][i] or prior
    return entry


def run(root, *, write=False, online=False, fetch=None, clock=lambda:dt.datetime.now(TZ), delay=2.5):
    boards, failures = {}, {}
    window = WEEK['ODDS']['scope'](clock(),'football')
    for day in window:
        try:
            doc = BASE['load_day'](root/'dist',day)
            if doc:
                boards[day] = doc
        except INVALID as error:
            failures[day] = type(error).__name__
    path = root/'data/football-week-reserve.json.gz'
    try:
        saved = BASE['load'](path)
    except INVALID:
        saved = None
    targets, jobs = plan(boards,clock())
    if online and fetch is None:
        fetch = SCRIPT('refresh-sports-context')['fetch']
    tables, cache, report = collect(jobs,saved,fetch if online else None,clock,delay)
    now = clock()
    if window!=WEEK['ODDS']['scope'](now,'football'):
        raise ValueError('Bangkok day changed')
    report['errors'].update(failures)
    report['candidates'] = len(targets)
    changed, counts = set(), Counter()
    for (day,mid),(row,code) in targets.items():
        form = boards[day]['form']
        try:
            result = resolve(row,code,form,tables,now)
            if not result:
                continue
            if form.get('footballReserve',{}).get(mid)!=result:
                changed.add(day)
                form.setdefault('footballReserve',{})[mid] = result
                counts['updated'] += 1
            counts['previousSides'] += sum(map(bool,result['previous']))
            counts['currentPairs'] += int(not result.get('priorOnly'))
            counts['afterKickoff'] += int(result['afterKickoff'])
        except INVALID as exc:
            report['errors'][mid] = type(exc).__name__
    if write:
        for day in sorted(changed):
            doc = boards[day]
            doc['path'].parent.mkdir(exist_ok=True,parents=True)
            BASE['save'](doc['path'], doc['form'])
        if online and saved!=cache and cache['pages']:
            path.parent.mkdir(exist_ok=True,parents=True)
            BASE['save'](path,cache)
    return dict(report,**counts)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch',action='store_true')
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    stats = run(ROOT,online=args.fetch,write=args.write)
    print(json.dumps(stats,ensure_ascii=False))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as out:
            print("### ตารางฟุตบอลจากแหล่งสำรอง",file=out)
            print(f"ตรวจสอบ {stats['candidates']} รายการ ใช้ตารางเดิม {stats['reused']} ชุด "
                  f"รับเพิ่ม {stats['accepted']} ชุด พบอันดับฤดูกาลก่อน {stats.get('previousSides',0)} ทีม "
                  f"และพบปัญหา {len(stats['errors'])} แห่ง", file=out)
