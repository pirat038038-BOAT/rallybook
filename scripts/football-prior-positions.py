"""Football rank provenance. Only dated ESPN observations and official FIFA releases populate 'rank'.

'priorRank' is a separate previous-round series. A league must have complete
round boundaries preceding the match. Never read positions from the match's
own round, even for a team that already played earlier on that date.
Player Scores 679 supplies archived end-of-round positions. OpenFootball
supplies regular-season scores for a derived 3/1/0, GD and goals-for table,
without disciplinary adjustments, assumed tie breaks or playoff results.
Whitelisted complete double round-robin archives also support a separate
prior-day calculation across all earlier Thai dates when no round exists.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse, urlencode
from urllib.request import Request, urlopen
import gzip
import json
import re
import runpy
import time
import unicodedata

ROOT=Path(__file__).resolve().parents[1]
DIST=ROOT/'dist/sports-detail/football'
DIR='data/football-profiles/'
SEASONS=DIR+'prior-open.json.gz'
ARCHIVE=DIR+'prior-round.json.gz'
CHECK=DIR+'prior-check.json'
SOURCE='https://raw.githubusercontent.com/openfootball/football.json/master/'
TM=runpy.run_path(str(ROOT/'scripts/football-career-transfers.py'))
OPEN=runpy.run_path(str(ROOT/'scripts/football-career-open.py'))
CODES={'en.1':'eng.1','en.2':'eng.2','en.3':'eng.3','en.4':'eng.4','es.1':'esp.1','es.2':'esp.2',
       'it.1':'ita.1','it.2':'ita.2','de.1':'ger.1','de.2':'ger.2','fr.1':'fra.1','fr.2':'fra.2',
       'pt.1':'por.1','nl.1':'ned.1','tr.1':'tur.1','be.1':'bel.1','at.1':'aut.1','gr.1':'gre.1',
       'sco.1':'sco.1'}
LOCAL={'E0':'eng.1','E1':'eng.2','E2':'eng.3','E3':'eng.4','SP1':'esp.1','SP2':'esp.2',
       'F1':'fra.1','F2':'fra.2','D1':'ger.1','D2':'ger.2','I1':'ita.1','I2':'ita.2',
       'N1':'ned.1','P1':'por.1','T1':'tur.1','SC0':'sco.1','B1':'bel.1','G1':'gre.1'}


def load(path):
    return json.loads(gzip.decompress(path.read_bytes())) if path.is_file() else {}


def pack(blob):
    return gzip.compress(json.dumps(blob,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode(),mtime=0)


def stamp(value):
    try:
        value=datetime.fromisoformat(value.replace('Z','+00:00'))
        return value if value.tzinfo else None
    except (ValueError,TypeError,AttributeError):
        return None


def source_ok(url,feed,year):
    src=urlparse(url or '')
    return (src.scheme=='https' and src.netloc=='site.api.espn.com'
            and src.path==f'/apis/v2/sports/soccer/{feed}/standings'
            and parse_qs(src.query).get('season')==[year])


def observations(tables):
    prior=defaultdict(list)
    for t in tables:
        match=re.fullmatch(r'ESPN\|soccer/([\w.]+)\|(\d{4})',t.get('key',''))
        ts=stamp(t.get('checkedAt'))
        if t.get('provider')!='ESPN' or not match or not ts:continue
        feed,year=match.groups()
        if not source_ok(t.get('source'),feed,year):continue
        valid={}
        for r in t.get('rows',[]):
            team=str(r.get('teamId',''))
            n=r.get('rank')
            if not team.isdigit() or not int(team):continue
            if team in valid or type(n)is not int or n<1 or not r.get('season'):
                valid[team]=None
            else:
                valid[team]=(n,r['season'],r.get('scope'))
        prior[feed,year].append((ts,t['checkedAt'],t['source'],valid))
    return prior


def apply_observed(g,prior):
    if g.get('rank') or g.get('sourceConflicts') or not g.get('id','').isdigit():return
    kick=stamp(g.get('start'))
    if not kick or g['aId']==g['bId']:return
    options=defaultdict(set)
    for at,check,url,mapping in prior.get((g.get('feed'),str(g.get('season',''))[:4]),[]):
        if not timedelta(0)<kick-at<=timedelta(days=7):continue
        a,b=mapping.get(g['aId']),mapping.get(g['bId'])
        if a and b and a[1:]==b[1:] and a[0]!=b[0]:
            options[at].add((a[0],b[0],check,url))
    if options and len(options[max(options)])==1:
        a,b,check,url=next(iter(options[max(options)]))
        g.update(rank=[a,b],rankChecked=check,rankSource=url)


def boundaries(rounds):
    """Require the same full roster once per round. Skip interleaved rounds.
    All previous rounds must have ended before the round in question begins.
    Any later round already underway invalidates the snapshot for this round.
    """
    roster=None
    last=None
    if not rounds:return
    for i in range(1,max(rounds)+1):
        if i not in rounds:return
        matches=rounds[i]
        seen=[x for row in matches for x in row[1:3]]
        if roster is None:roster=set(seen)
        if len(seen)!=len(roster) or set(seen)!=roster:return
        first=min(row[0] for row in matches)
        end=max(row[0] for row in matches)
        if last and last<first and all(row[0]>last for j in rounds if j>i for row in rounds[j]):
            yield i,last
        last=max(last or end,end)


def archived(rounds):
    for i,last in boundaries(rounds):
        # A postponed match in an older round can invalidate an intervening table.
        if max(r[0] for r in rounds[i-1])!=last:continue
        ranking={}
        for _,a,b,_,pa,pb in rounds[i-1]:
            ranking[a],ranking[b]=pa,pb
        if sorted(ranking.values())!=list(range(1,len(ranking)+1)):continue
        for day,a,b,k,*_ in rounds[i]:
            yield k,[ranking[a],ranking[b],i-1,last]


def build_archive(path):
    complete=defaultdict(lambda:defaultdict(list))
    for r in TM['fetch']('games',path):
        m=re.fullmatch(r'(\d+)\. Matchday',r['round'])
        if r['competition_type']!='domestic_league' or not m or r['competition_id'] not in OPEN['FEEDS']:continue
        positions=[int(r[k]) if r[k].isdigit() else 0 for k in ['home_club_position','away_club_position']]
        complete[r['competition_id'],r['season']][int(m[1])].append(
            (r['date'],r['home_club_id'],r['away_club_id'],r['game_id'],*positions))
    known={str(g[0]) for g in load(ROOT/DIR/'open.json.gz')['games']}
    out={k:v for rounds in complete.values() for k,v in archived(rounds) if k in known}
    if not out:raise ValueError('Missing archived rounds')
    (ROOT/ARCHIVE).write_bytes(pack(out))
    print('Previous round records',len(out))


def aliases(name):
    simple=unicodedata.normalize('NFKD',name).casefold()
    words=re.sub(r'\b(?:fc|cf|afc|ac|sc|sv|rc|cd|us|as|ud|ssc|rcd|vfb|fk|tsg|fsv|vfl|sbv|1)\b',' ',simple)
    key=''.join(c for c in words if c.isalnum())
    return NAMES.get(key,key)


NAMES={'manutd':'manchesterunited','manunited':'manchesterunited','mancity':'manchestercity',
       'westham':'westhamunited','wolves':'wolverhamptonwanderers','brighton':'brightonhovealbion',
       'leeds':'leedsunited','tottenham':'tottenhamhotspur','newcastle':'newcastleunited','hull':'hullcity',
       'norwich':'norwichcity','nottmforest':'nottinghamforest','leicester':'leicestercity','westbrom':'westbromwichalbion',
       'einfrankfurt':'eintrachtfrankfurt','parissg':'parissaintgermain','intermilan':'inter',
       'athmadrid':'atleticomadrid','atleticodemadrid':'atleticomadrid','internazionale':'inter'}


def ranking(points):
    return {t:1+sum(other>val for other in points.values()) for t,val in points.items()
            if sum(other==val for other in points.values())==1}


def apply_score(points,a,b,x,y):
    for team,gf,ga in [(a,x,y),(b,y,x)]:
        values=points[team]
        values[0]+=3 if gf>ga else int(gf==ga)
        values[1]+=gf-ga
        values[2]+=gf


def calculated(groups):
    # Derive from prior score rows only. Exact ties remain unranked for both clubs.
    valid=dict(boundaries(groups))
    points=defaultdict(lambda:[0,0,0])
    for i,rows in sorted(groups.items()):
        if i in valid:
            rank=ranking(points)
            for day,a,b,x,y in rows:
                if a in rank and b in rank:
                    yield [day,a,b,x,y,rank[a],rank[b],i-1,valid[i]]
        for day,a,b,x,y in rows:
            if x is None or y is None:return
            apply_score(points,a,b,x,y)


def open_records(doc,year):
    groups=defaultdict(list)
    names={}
    seen=set()
    if str(year) not in str(doc['name']):raise ValueError('Season changed')
    for row in doc['matches']:
        label=row.get('round') or ''
        match=re.fullmatch(r'(?:Regular, )?(?:Matchday (\d+)|(\d+)\. Round)',label)
        if not match:continue
        n=int(match[1] or match[2])
        d=date.fromisoformat(row['date'])
        if d.year not in (year,year+1):raise ValueError('Wrong year')
        a,b=[aliases(row[k]) for k in ('team1','team2')]
        if not a or not b or a==b or (a,b) in seen:raise ValueError('Repeated fixture')
        seen.add((a,b))
        for key,raw in [(a,row['team1']),(b,row['team2'])]:
            if names.setdefault(key,raw)!=raw:raise ValueError('Club name collision')
        raw=row.get('score')
        # The OpenFootball exporter writes some 0-0 results as a pair.
        ft=raw.get('ft') if isinstance(raw,dict) else raw
        if ft==[]:ft=None
        if ft is not None and (len(ft)!=2 or not all(type(x)is int and 0<=x<=50 for x in ft)):
            raise ValueError('Invalid score')
        groups[n].append((d.isoformat(),a,b,*(ft if ft else (None,None))))
    if len(names)<10 or len(names)>26 or len(names)%2 or len(seen)!=len(names)*(len(names)-1):
        raise ValueError('Not a full double round-robin')
    return [r for r in calculated(groups) if r[3] is not None]


# Senior competitions only. Olympic men's teams and all age-restricted events are excluded.
NATIONAL={**dict.fromkeys(('WC','EURO','G0509','G0511','G0513','G0515','G0517','G0518','G0522','G0530',
                           'fifa.friendly','fifa.world','uefa.euro','uefa.nations'),'FB-men'),
          **dict.fromkeys(('WWC','G0506','G0510','G0512','G0514','G0516','G0519','G0531',
                           'fifa.friendly.w','fifa.wworldq.uefa','fifa.wworld'),'FB-women')}
COUNTRIES={'unitedstates':'usa','unitedstatesofamerica':'usa','korearepublic':'southkorea',
           'koreadpr':'northkorea','iriran':'iran','uae':'unitedarabemirates','turkiye':'turkey',
           'czechrepublic':'czechia','china':'chinapr','cotedivoire':'ivorycoast',
           'capeverde':'caboverde','bosniaherzegovina':'bosniaandherzegovina','congodr':'drcongo'}


def country(raw):
    k=TM['normal'](raw)
    return COUNTRIES.get(k,k)


def national_releases(books):
    candidates=defaultdict(dict)
    for d in books:
        for key,releases in d.items():
            if key not in ('FB-men','FB-women'):continue
            for day,r in releases.items():
                if r.get('mode')!='official' or r.get('date')!=day or r.get('key')!=key:continue
                url=r.get('source','')
                if not url.startswith('https://inside.fifa.com/api/'):continue
                names={}
                for n,team,*_ in r.get('rows',[]):
                    if type(n)is not int or n<=0:continue
                    norm=country(team)
                    names[norm]=None if norm in names else n
                entry=(url,names)
                stamp=date.fromisoformat(day)
                if stamp in candidates[key] and candidates[key][stamp]!=entry:
                    candidates[key][stamp]=None
                else:candidates[key][stamp]=entry
    return {k:sorted(v.items(),reverse=True) for k,v in candidates.items()}


def apply_national(g,dates):
    code=g.get('feed') or g['id'].split('/')[0]
    key=NATIONAL.get(code)
    if not key or g.get('rank') or g.get('sourceConflicts'):return
    dt=stamp(g.get('start'))
    today=dt.astimezone(timezone.utc).date() if dt else date.fromisoformat(g['day'])
    candidate=next(((when,snapshot) for when,snapshot in dates.get(key,[]) if when<=today),None)
    if not candidate or not candidate[1]:return
    when,(source,names)=candidate
    # Publication time is not given. Date-only Thai fixtures could be the day before in UTC.
    if not (1 if dt else 2)<=(today-when).days<=120:return
    a,b=country(g['a']),country(g['b'])
    if a!=b and names.get(a) and names.get(b):
        g.update(rank=[names[a],names[b]],rankKind='FIFA',rankChecked=when.isoformat(),rankSource=source)


def season_path(year,code):
    return f'{year}-{(year+1)%100:02d}/{code}.json'


def save_snapshots(read,now):
    """Retain observed ESPN ranks across mid-week table replacement.
    Never invent a new checkedAt or overwrite contradictory observations.
    """
    try:tables=read('dist/sports-detail/football/tables.json.gz').get('tables',[])
    except (OSError,TypeError,ValueError,AttributeError):return {}
    stamp_now=datetime.fromtimestamp(now,timezone.utc)
    groups=defaultdict(list)
    for table in tables:
        if not observations([table]):continue
        at=stamp(table['checkedAt'])
        if not timedelta()<=stamp_now-at<=timedelta(days=7):continue
        item={k:table[k] for k in ('checkedAt','key','source','provider')}
        item['rows']=[{k:row.get(k) for k in ('teamId','rank','scope','season')} for row in table['rows']]
        groups[at.strftime('%Y-%m')].append(item)
    changes={}
    for month,rows in groups.items():
        key=DIR+'prior-espn-'+month+'.json.gz'
        old=read(key).get('tables',[])
        seen={json.dumps(t,sort_keys=True) for t in old}
        new=[]
        for t in rows:
            signature=json.dumps(t,sort_keys=True)
            if signature not in seen:
                seen.add(signature)
                new.append(t)
        if new:changes[key]=pack(dict(tables=old+new))
    return changes


def refresh(read_committed,now=None,fetch=None):
    """Rotate up to two season files every six hours. Failure preserves the archive."""
    def read(key):
        try:raw=read_committed(key)
        except (FileNotFoundError,KeyError):return {}
        return json.loads(gzip.decompress(raw) if key.endswith('.gz') else raw) if raw else {}
    now=int(time.time() if now is None else now)
    state=read(CHECK)
    if now<state.get('next',0):return {}
    season=datetime.fromtimestamp(now,timezone.utc)
    start=season.year-int(season.month<7)
    queue=[(start,code) for code in CODES]+[(start-1,code) for code in CODES]
    data=read(SEASONS)
    cursor=state.get('cursor',0)
    changed=False
    for _ in range(2):
        year,code=queue[cursor%len(queue)]
        cursor+=1
        rel=season_path(year,code)
        try:
            if fetch:doc=fetch(SOURCE+rel)
            else:
                req=Request(SOURCE+rel,headers={'User-Agent':'Rallybook/1 football tables'})
                with urlopen(req,timeout=9) as f:
                    if f.geturl()!=req.full_url:continue
                    doc=json.loads(f.read(900000))
            rows=open_records(doc,year)
            if rows and len(rows)>=len(data.get(rel,[])) and data.get(rel)!=rows:
                data[rel]=rows
                changed=True
        except HTTPError as exc:
            if exc.code in (401,403,429,503):break
        except (OSError,ValueError,TypeError,AttributeError,IndexError,KeyError):
            continue
    result={CHECK:json.dumps(dict(cursor=cursor%len(queue),next=now+21600)).encode()}
    result.update(save_snapshots(read,now))
    if changed:result[SEASONS]=pack(data)
    return result


def computed_index(groups):
    index=defaultdict(list)
    for path,rows in groups.items():
        year=path[:4]
        code=path.split('/')[-1].removesuffix('.json')
        if code not in CODES or not year.isdigit() or path!=season_path(int(year),code):continue
        for d,a,b,x,y,pa,pb,i,when in rows:
            if when<d:
                index[CODES[code],year,a,b,x,y].append((d,pa,pb,i,when,SOURCE+path))
    return index


def apply_previous(g,rounds,computed):
    if g.get('rank') or g.get('priorRank') or g.get('sourceConflicts'):return
    # staffEvidence is assigned only after ordered club IDs, score, date,
    # competition and season have been matched to the same CC0 game ID.
    key=str(g.get('staffEvidence',''))
    if key in rounds:
        pa,pb,i,when=rounds[key]
        if when<g['day']:
            g.update(priorRank=[pa,pb],priorRound=i,priorDate=when,priorBasis='round',priorSource=TM['SOURCE'])
            return
    feed=g.get('feed') or LOCAL.get(g['id'].split('/')[0])
    if feed not in CODES.values():return
    y=str(g.get('season',''))[:4]
    a,b=aliases(g['a']),aliases(g['b'])
    hits=computed.get((feed,y,a,b,*g['score']),[])
    candidates=[v for v in hits if 0<=(date.fromisoformat(g['day'])-date.fromisoformat(v[0])).days<=1]
    if len(candidates)==1:
        _,pa,pb,i,when,url=candidates[0]
        g.update(priorRank=[pa,pb],priorRound=i,priorDate=when,priorBasis='computed',priorSource=url)


# Use only enumerated league formats and full double round-robin calendars.
# Do not mix source-local dates with Thai match days in a single season.
DOMESTIC={'E0','E1','E2','E3','EC','G0004','G0021','G0029','G0031','G0103','G0112','G0116','G0221',
          'G0223','G0237','G0297','G0371','eng.w.1','eng.1','eng.2','eng.3','eng.4','eng.5','esp.1',
          'esp.2','ita.1','ita.2','fra.1','fra.2','ger.1','ger.2','ned.1','ned.2','por.1','tur.1',
          'bra.1','jpn.1','nor.1','ksa.1','rsa.1'}


def complete_seasons(games):
    seasons=defaultdict(list)
    for g in games:
        key=g.get('feed') or g['id'].split('/')[0]
        if key in DOMESTIC and g.get('season'):
            seasons[key,g['season']].append(g)
    for (feed,season),rows in seasons.items():
        clubs={r[k] for r in rows for k in ('aId','bId')}
        if not 10<=len(clubs)<=26 or len(rows)!=len(clubs)*(len(clubs)-1):continue
        if {(r['aId'],r['bId']) for r in rows}!={(a,b) for a in clubs for b in clubs if a!=b}:continue
        if any(r.get('sourceConflicts') or r.get('sourceDay') or r['id'].startswith('tm-') or not r.get('day')
               or len(r['score'])!=2 or not all(type(x)is int and x>=0 for x in r['score']) for r in rows):continue
        grouped=defaultdict(list)
        for r in rows:grouped[r['day']].append(r)
        points=defaultdict(lambda:[0,0,0])
        last=None
        for day,fixtures in sorted(grouped.items()):
            if len(points)==len(clubs):
                rank=ranking(points)
                for g in fixtures:
                    if g.get('rank') or g.get('priorRank'):continue
                    a,b=g['aId'],g['bId']
                    if a not in rank or b not in rank:continue
                    # Link the supporting season log, not a current league table.
                    source='/sports-center.html?hub=athletes&sport=FB&fcView=fixtures&'+urlencode(dict(fcClub=a,fcYear=season))
                    g.update(priorRank=[rank[a],rank[b]],priorBasis='computed',priorDate=last,priorSource=source)
            for g in fixtures:
                apply_score(points,g['aId'],g['bId'],*g['score'])
            last=day


def enrich(games):
    old=sum(bool(g.get('rank')) for g in games)
    tables=[t for p in [DIST/'tables.json.gz',*sorted(DIST.glob('weekly-standings/2*.json.gz'))]
            for t in load(p).get('tables',[])]
    for path in sorted((ROOT/DIR).glob('prior-espn-????-??.json.gz')):
        tables.extend(load(path).get('tables',[]))
    prior=observations(tables)
    dates=national_releases([load(ROOT/'data/world-rank/FB.json.gz'),load(ROOT/'data/history-fifa/FB.json.gz')])
    computed=computed_index(load(ROOT/SEASONS))
    rounds=load(ROOT/ARCHIVE)
    for g in games:
        apply_observed(g,prior)
        apply_national(g,dates)
        apply_previous(g,rounds,computed)
    complete_seasons(games)
    totals=Counter(g.get('priorBasis') or g.get('rankKind') or 'ESPN' for g in games if g.get('rank') or g.get('priorRank'))
    print('Football verified before',old,'after by source and prior rounds',dict(totals),flush=True)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive-dir',type=Path,help='Local Player Scores 679 games.csv[.gz] folder')
    parser.add_argument('--open-dir',type=Path,help='Local OpenFootball files, e.g. 2025-26_en.1.json.gz')
    args=parser.parse_args()
    if args.archive_dir:build_archive(args.archive_dir)
    if args.open_dir:
        data=load(ROOT/SEASONS)
        for p in sorted(args.open_dir.glob('????-??_*.json.gz')):
            year,code=p.name.removesuffix('.json.gz').split('_')
            if code not in CODES or not year[:4].isdigit():continue
            k=season_path(int(year[:4]),code)
            try:rows=open_records(load(p),int(year[:4]))
            except (TypeError,ValueError,KeyError) as exc:
                print('Skip',p.name,exc)
                continue
            if rows and len(rows)>=len(data.get(k,[])):data[k]=rows
        (ROOT/SEASONS).write_bytes(pack(data))
        print('OpenFootball seasons',len(data),'records',sum(map(len,data.values())))
