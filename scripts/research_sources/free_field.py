"""Build dated, independent football and limited-overs cricket archives (Python stdlib)."""
import argparse
import collections
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import re
import urllib.request
import zipfile

if __package__:
    from . import world_archive as world
    from .free_america import LICENSE
else:
    import world_archive as world
    from free_america import LICENSE

BASE = 'https://www.kaggle.com/datasets/'
KAGGLE = {'5': 'archangel0x01/football-odds-movements-2018-2026',
          '3': 'adamgbor/club-football-match-data-2000-2025',
          '16': 'archangel0x01/football-odds-africa-sample'}
API = 'https://www.kaggle.com/api/v1/datasets/'
URLS = {'foot': 'https://codeload.github.com/openfootball/football.json/zip/refs/heads/master',
        'all': 'https://cricsheet.org/downloads/all_json.zip',
        **{k: API+'download/'+slug for k, slug in KAGGLE.items()}}
TH = dt.timezone(dt.timedelta(hours=7))
TODAY = dt.datetime.now(TH).date().isoformat()
VIG = {'free':'อังกฤษ สกอตแลนด์ และถ้วยยุโรป', 'europe':'ลีกยุโรปอื่น',
       'americas':'อเมริกา', 'asia':'เอเชีย ออสเตรเลีย และทีมชาติ'}
LEAGUES = {
    'E0':'Premier League','E1':'Championship','E2':'League One','E3':'League Two','EC':'National League',
    'SC0':'Premiership','SC1':'Championship','SC2':'League One','SC3':'League Two',
    'SP1':'La Liga','SP2':'Segunda División','I1':'Serie A','I2':'Serie B','D1':'Bundesliga',
    'D2':'2. Bundesliga','F1':'Ligue 1','F2':'Ligue 2','B1':'Pro League','T1':'Süper Lig',
    'P1':'Primeira Liga','N1':'Eredivisie','G1':'Super League'}
COUNTRY = dict(E='England',SC='Scotland',SP='Spain',I='Italy',D='Germany',F='France',
               B='Belgium',T='Türkiye',P='Portugal',N='Netherlands',G='Greece')
CUPS = set('CON-LIB UEFA-CL UEFA-EL UEFA-ECL UEFA-NL ENG-FAC ENG-EFL ITA-CI GER-DFB ESP-CDR JPN-LC'.split())
BOOKS = {'Pinnacle','Singbet','SBOBET','Bet365'}


def download(url, path, limit):
    tmp = path.with_suffix('.tmp')
    req = urllib.request.Request(url, headers={'User-Agent':'RallybookResearch/2.0'})
    with urllib.request.urlopen(req, timeout=120) as incoming, tmp.open('wb') as out:
        while data := incoming.read(1024*1024):
            if out.tell()+len(data)>limit:
                raise ValueError('Oversize archive')
            out.write(data)
    if path.suffix == '.zip' and not zipfile.is_zipfile(tmp):
        raise ValueError('Unexpected archive')
    tmp.replace(path)


def readzip(z, name):
    if z.getinfo(name).file_size > 180_000_000:
        raise ValueError('CSV exceeds limit')
    with io.TextIOWrapper(z.open(name), encoding='utf-8-sig', newline='') as fh:
        yield from csv.DictReader(fh)


def integer(raw):
    if not re.fullmatch(r'\d{1,4}(\.0+)?', str(raw)):
        raise ValueError('Invalid score')
    return int(float(raw))


def number(raw):
    try:
        n = float(raw)
        return n if math.isfinite(n) else None
    except (TypeError,ValueError):
        return None


def game(day, a, b, score, ak, bk, league, season, ident, provider, half=None, **kwargs):
    if dt.date.fromisoformat(day).isoformat()!=day or day>=TODAY or day<'1900-01-01' or not a or not b or not ak or not bk or ak==bk or a==b:
        raise ValueError('Invalid match')
    pair = [integer(v) for v in score]
    if max(pair)>60:
        raise ValueError('Invalid result')
    periods = []
    if half and all(x not in ('',None) for x in half):
        h = [integer(v) for v in half]
        if all(x<=y for x,y in zip(h,pair)):
            periods = [h,[y-x for x,y in zip(h,pair)]]
    return dict(id=ident,provider=provider,date=day,a=a,b=b,ak=ak,bk=bk,league=league,season=season,
                score=pair,periods=periods,quotes=[],gender='men',discipline='teams',**kwargs)


def quote(market, book, phase, prices, line=None, **kwargs):
    p = list(map(number,prices))
    if len(p)!=(3 if market=='1x2' else 2) or not all(x and 1<x<100000 for x in p):
        return None
    if market in ('ah','ou'):
        line=number(line)
        if line is None or abs(line)>50 or not (4*line).is_integer() or market=='ou' and line<0:
            return None
    return dict(book=book,phase=phase,at=None,period='ft',market=market,line=line,prices=p,**kwargs)


def source(key, name, note):
    owner=KAGGLE[key].split('/')[0]
    return dict(name=name,url=BASE+KAGGLE[key],note=owner+' · MIT · '+note,license=LICENSE.replace('archangel0x01',owner))


def save(out,key,sport,rows,sources):
    ids=collections.Counter((r['provider'],r['id']) for r in rows)
    rows=sorted((r for r in rows if ids[r['provider'],r['id']]==1),key=lambda r:(r['date'],r['id']), reverse=True)
    if not 0<len(rows)<=210000:
        raise ValueError('No publishable rows or too many')
    dest=out/(key+'-'+sport+'.json.gz')
    tmp=dest.with_suffix('.tmp')
    with tmp.open('wb') as file, gzip.GzipFile(filename='',fileobj=file,mode='wb',mtime=0,compresslevel=6) as stream:
        dump=lambda data:json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        stream.write(dump({'sport':sport,'sources':sources,'generatedAt':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')})[:-1]+b',"rows":[')
        for i,r in enumerate(rows):
            if i:stream.write(b',')
            stream.write(dump(r))
        stream.write(b']}')
    if tmp.stat().st_size>20_000_000:
        raise ValueError('split archive first')
    tmp.replace(dest)
    print(dest.name,len(rows),sum(bool(r['quotes']) for r in rows),sum(bool(r.get('periods')) for r in rows),dest.stat().st_size,flush=True)


def vigrow(r):
    code=r['comp_key']
    group=code.split('-')[0]
    key=('free' if group in ('ENG','SCO','UEFA') else 'americas' if group in ('ARG','CON','USA','MEX','BRA')
         else 'asia' if group in ('JPN','KOR','INT','WCQ','AUS') else 'europe')
    stamp=dt.datetime.fromisoformat(r['kickoff_utc'])
    if stamp.tzinfo is None or not r['match_id'].isdigit() or r['neutral'] not in ('0','1',''):
        raise ValueError
    kind='cup' if code in CUPS or group in ('WCQ','INT') else 'league'
    actor=lambda k: 'vig:'+r[k+'_team_id'] if r[k+'_team_id'].isdigit() else ''
    g=game(stamp.astimezone(TH).date().isoformat(),r['home_team'],r['away_team'],[r['ft_home'],r['ft_away']],
           actor('home'),actor('away'),r['league_name'],r['season'],'vig:'+r['match_id'],'VigArchive · '+VIG[key],
           [r['ht_home'],r['ht_away']],country=group,kind=kind,round=r['stage'],start=r['kickoff_utc'],
           home={'0':'a','1':'neutral','':'unknown'}[r['neutral']],time=stamp.astimezone(TH).strftime('%H:%M'))
    return key,g


def vigquotes(row, start):
    b=row['bookmaker']
    if b not in BOOKS:return
    for phase, tag in [('open','archiveOpen'),('close','archiveClose')]:
        for m,labels in [('1x2',['home','draw','away']),('ah',['home','away']),('ou',['over','under'])]:
            pre=phase+'_'+m+'_'
            at=row.get(pre+'ts')
            if at:
                t=dt.datetime.fromisoformat(at)
                if t.tzinfo is None or t>=dt.datetime.fromisoformat(start):continue
            q=quote(m,b,tag,[row[pre+l] for l in labels],row.get(pre+'line'),**({'observedAt':at} if at else {}))
            if q:yield q


def vig(cache,out):
    note='คัดผล 90 นาทีและราคาตามช่อง open/close จาก match_closing แยกเจ้ามือและเส้น · วันไทย · ใช้เวลาเฉพาะที่ระบุ'
    with zipfile.ZipFile(cache/'5.zip') as z:
        for key in VIG:
            rows={}
            for r in readzip(z,'matches.csv'):
                try:region,g=vigrow(r)
                except ValueError:continue
                if key==region:
                    if r['match_id'] in rows:raise ValueError('Ambiguous fixture id')
                    rows[r['match_id']]=g
            seen=set()
            for r in readzip(z,'match_closing.csv'):
                g=rows.get(r['match_id'])
                if not g:continue
                marker=(g['id'],r['bookmaker'])
                if marker in seen:raise ValueError('Duplicate market set')
                seen.add(marker)
                g['quotes'].extend(vigquotes(r,g['start']))
            if len(rows)<10000:raise ValueError('Missing match history')
            name='VigArchive · '+VIG[key]
            save(out,key,'football',rows.values(),[source('5',name,note)])
            rows.clear()


def club(r):
    d=r['Division']
    if d not in LEAGUES or not r['HomeShots'] or not r['AwayShots']:raise ValueError
    day=dt.date.fromisoformat(r['MatchDate'])
    start=day.year-int(day.month<7 or (day.year==2020 and (day.month==7 or d=='I1' and day.isoformat()<='2020-08-02')))
    country=COUNTRY[d[:-1] if d!='EC' else 'E']
    name='Club Football · '+('UK' if country in ('England','Scotland') else 'Europe')
    actor=lambda team: 'club|'+country+'|'+r[team+'Team'].casefold().strip()
    ident='club:'+hashlib.sha256('|'.join([d,r['MatchDate'],actor('Home'),actor('Away')]).encode()).hexdigest()[:22]
    row=game(day.isoformat(),r['HomeTeam'],r['AwayTeam'],[r['FTHome'],r['FTAway']],actor('Home'),actor('Away'),
             country+' · '+LEAGUES[d],f'{start}-{str(start+1)[-2:]}',ident,name,[r['HTHome'],r['HTAway']],
             country=country,home='a',kind='league')
    a,b=row['score']
    if r['FTResult']!=('H' if a>b else 'A' if b>a else 'D'):raise ValueError
    stats={}
    for k in ['Shots','Target','Fouls','Corners','Yellow','Red']:
        pair=[r[p+k] for p in ['Home','Away']]
        if all(pair):stats[k]=list(map(integer,pair))
    if 'Target' in stats and any(v>w for v,w in zip(stats['Target'],stats['Shots'])):stats.pop('Target')
    row['stats']=stats
    for m,k,line in [('1x2',['OddHome','OddDraw','OddAway'],None),('ou',['Over25','Under25'],2.5),('ah',['HandiHome','HandiAway'],r['HandiSize'])]:
        q=quote(m,'Bet365','archiveSnapshot',[r[p] for p in k],line)
        if q:row['quotes'].append(q)
    return row


def clubs(cache,out):
    groups=collections.defaultdict(list)
    with zipfile.ZipFile(cache/'3.zip') as z:
        for raw in readzip(z,'Matches.csv'):
            try:r=club(raw)
            except ValueError:continue
            groups[r['provider']].append(r)
    if len(groups)!=2:raise ValueError('Missing club statistics')
    for name,rows in groups.items():
        src=source('3',name,'Adam Gábor · สถิติยิง ฟาวล์ เตะมุม ใบเหลืองและแดง ตามลีกวันที่ต้นทาง · ราคาย้อนหลังไม่ทราบเวลา')
        save(out,'clubuk' if name.endswith('UK') else 'clubeu','football',rows,[src])


def cricket_game(doc, ident):
    info=doc['info']
    fmt=info['match_type']
    gender={'male':'men','female':'women'}[info['gender']]
    if fmt not in ('T20','ODI','ODM','IT20') or info.get('balls_per_over')!=6:raise ValueError
    teams=info['teams']
    innings=[v for v in doc['innings'] if not v.get('super_over')]
    if len(teams)!=2 or len(innings)!=2 or set(teams)!={s['team'] for s in innings}:raise ValueError
    final=info['outcome']
    winner=final.get('winner') or final.get('eliminator') or final.get('bowl_out')
    if not winner and final.get('result')!='tie':raise ValueError
    result=('w','l')[teams.index(winner)] if winner else 'd'
    values={i['team']:world.innings_stats(i) for i in innings}
    score,wickets,fours,sixes=map(list,zip(*(values[t] for t in teams)))
    method=final.get('method') or ('Super Over' if final.get('eliminator') else 'Bowl-out' if final.get('bowl_out') else '')
    if not method and result!=('w' if score[0]>score[1] else 'l' if score[0]<score[1] else 'd'):raise ValueError
    event=info.get('event') or {}
    game=world.match('cricket',info['dates'][0],teams,event.get('name') or fmt,info['season'],gender,score,
         'https://cricsheet.org/downloads/',outcome=result,category=fmt,method=method,
         round=str(event.get('match_number','')),level=event.get('stage',''),
         detail=' – '.join(f'{r}/{w}' for r,w in zip(score,wickets)))
    tag=info['team_type']
    game.update(provider='Cricsheet · รายลูก',id='cs:'+ident,
                ak=f'cs|{tag}|{gender}|{teams[0].casefold()}',bk=f'cs|{tag}|{gender}|{teams[1].casefold()}')
    stats={'Fours':fours,'Sixes':sixes,'Wickets lost':wickets}
    registry=info.get('registry',{}).get('people',{})
    players=[{},{}]
    def player(j,name):
        uid=registry.get(name)
        if not uid:return None
        return players[j].setdefault(uid,[uid,name,0,0,0,0,0,0,0])
    limit=info['overs']
    standard=limit in (20,50) and not method and not any(i.get('target',{}).get('overs',limit)!=limit for i in innings)
    for i in innings:
        j=teams.index(i['team'])
        sums=collections.Counter()
        for over in i['overs']:
            idx=over['over']
            for ball in over['deliveries']:
                extras=ball.get('extras',{})
                legal=int('wides' not in extras and 'noballs' not in extras)
                total=ball['runs']['total']
                runs=ball['runs']['batter']
                outs=[w['kind'] for w in ball.get('wickets',[]) if w['kind'] not in ('retired hurt','absent hurt')]
                batter=player(j,ball['batter'])
                bowler=player(1-j,ball['bowler'])
                if batter:
                    batter[2]+=runs
                    batter[3]+=int('wides' not in extras)
                    batter[4]+=int(runs==4 and not ball.get('non_boundary'))
                    batter[5]+=int(runs==6 and not ball.get('non_boundary'))
                if bowler:
                    bowler[6]+=legal
                    bowler[7]+=runs+extras.get('wides',0)+extras.get('noballs',0)
                    bowler[8]+=sum(w in ('caught','bowled','lbw','caught and bowled','stumped','hit wicket') for w in outs)
                sums['legalBalls']+=legal
                sums['dotBalls']+=int(legal and total==0)
                if standard and idx>=limit-5:
                    sums['deathRuns']+=total
                    sums['deathBalls']+=legal
                    sums['deathWickets']+=len(outs)
                if standard and idx<6:
                    sums['firstSixRuns']+=total
                    sums['firstSixBalls']+=legal
        for k,v in sums.items():stats.setdefault(k,[None,None])[j]=v
    game.update(stats=stats,players=[list(side.values()) for side in players])
    return game


def cricket(cache,out):
    rows=[]
    with zipfile.ZipFile(cache/'all.zip') as z:
        if len(z.infolist())>60000 or b'ODC-By' not in z.read('LICENSE.txt'):raise ValueError('Unknown source')
        for f in z.infolist():
            if not re.fullmatch(r'\d+\.json',f.filename) or f.file_size>1_600_000:continue
            try:rows.append(cricket_game(json.loads(z.read(f)),f.filename[:-5]))
            except (KeyError,ValueError,TypeError,IndexError):continue
    if len(rows)<12000:raise ValueError('Incomplete Cricsheet dump')
    src=dict(name='Cricsheet · รายลูก',url='https://cricsheet.org/downloads/',
             note='Cricsheet · ODC-By 1.0 · https://opendatacommons.org/licenses/by/1-0/ · รวมสถิติผู้เล่นตามรหัสและรายทีมจากลูกที่บันทึก ตัดซูเปอร์โอเวอร์จากสถิติ ใช้ผู้ชนะจากผลประกาศ มีเกมซ้ำกับคลังอื่น')
    save(out,'free','cricket',rows,[src])


def openfootball(cache,out):
    rows=[]
    with zipfile.ZipFile(cache/'foot.zip') as z:
        if len(z.infolist())>1300 or b'public domain' not in z.read('football.json-master/README.md').lower():
            raise ValueError('OpenFootball schema or license')
        for f in z.infolist():
            key=re.fullmatch(r'football.json-master/(\d{4}(?:-\d{2})?)/([a-z0-9.]+)\.json',f.filename)
            if not key or f.file_size>3_000_000:continue
            season,code=key.groups()
            country=code.split('.')[0].upper()
            doc=json.loads(z.read(f))
            title=re.sub(r' 20\d\d([/-]\d{2,4})?$','',doc['name']).strip()
            kind='league' if re.search(r'\.\d$',code) or code=='mls' else 'cup'
            for raw in doc['matches']:
                try:
                    a,b=raw['team1'].strip(),raw['team2'].strip()
                    sc=raw['score']
                    pair=sc['ft'] if isinstance(sc,dict) else sc
                    half=sc.get('ht') if isinstance(sc,dict) else None
                    if not isinstance(pair,list) or len(pair)!=2 or half and len(half)!=2:continue
                    ident='of:'+hashlib.sha256(json.dumps([code,raw['date'],a,b]).encode()).hexdigest()[:24]
                    row=game(raw['date'],a,b,pair,'of:'+country+':'+a.casefold(),'of:'+country+':'+b.casefold(),
                             title,season,ident,'OpenFootball · หลายฤดูกาล',half,home='unknown',
                             country=country,kind=kind,round=raw.get('round',''))
                    rows.append(row)
                except (KeyError,AttributeError,IndexError,ValueError,TypeError):continue
    if len(rows)<30000:raise ValueError('Incomplete league archive')
    save(out,'league','football',rows,[dict(name='OpenFootball · หลายฤดูกาล',
         url='https://github.com/openfootball/football.json',note='OpenFootball · CC0 · คัดเฉพาะผลจบตามวันที่ต้นทาง แยกชื่อทีมตามรหัสประเทศ ไม่สรุปเหย้าเยือนจากลำดับ อาจทับซ้อนคลังหลัก')])


def egypt(cache,out):
    # Only observations are confirmed, not opening or closing prices.
    provider='VigArchive · Egypt'
    with zipfile.ZipFile(cache/'16.zip') as z:
        games={}
        for r in readzip(z,'matches.csv'):
            stamp=dt.datetime.fromisoformat(r['kickoff_utc'])
            if not stamp.tzinfo:continue
            row=game(stamp.astimezone(TH).date().isoformat(),r['home_team'],r['away_team'],[r['home_ft'],r['away_ft']],
                     'eg:'+r['home_team_id'],'eg:'+r['away_team_id'],r['competition'],r['season'],'eg:'+r['match_id'],
                     provider,[r['home_ht'],r['away_ht']],country='Egypt',kind='league',round=r['round'],start=r['kickoff_utc'],
                     home='a',time=stamp.astimezone(TH).strftime('%H:%M'))
            games[r['match_id']]=row
        for table,m,fields in [('1x2','1x2',['home','draw','away']),('handicap','ah',['home','away']),('totals','ou',['over','under'])]:
            series=collections.defaultdict(dict)
            for r in readzip(z,'odds_'+table+'.csv'):
                g=games.get(r['match_id'])
                if not g or r.get('line_slot','1')!='1' or r.get('phase','early') not in ('early','instant'):continue
                ts=dt.datetime.fromisoformat(r['quote_time_utc'])
                if not ts.tzinfo or ts>=dt.datetime.fromisoformat(g['start']):continue
                q=quote(m,r['bookmaker'],'archiveSnapshot',[r[v+'_odds'] for v in fields],r.get('line'),observedAt=r['quote_time_utc'])
                if not q:continue
                seq=series[r['match_id'],q['book'],q['line']]
                ix=(ts,int(r['sequence']))
                seq[ix]=q if seq.get(ix,q)==q else None
            for (ident,_,_),quotes in series.items():
                first,last=min(quotes),max(quotes)
                if None in quotes.values():continue
                if first[0]==last[0]:
                    games[ident]['quotes'].append(quotes[last])
                else:
                    for ix,phase in [(first,'archiveFirst'),(last,'archiveLast')]:
                        games[ident]['quotes'].append(dict(quotes[ix],phase=phase))
    src=source('16',provider,'Egypt · ราคาครั้งแรกและสุดท้ายที่พบก่อนแข่ง แยกเส้นหลักและเจ้ามือ ไม่รับรองว่าเป็นราคาเปิดหรือปิด')
    save(out,'egypt','football',games.values(),[src])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--only',nargs='+',choices=list(URLS))
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    args.cache.mkdir(exist_ok=True,parents=True)
    for k,fn in [('foot',openfootball),('all',cricket),('3',clubs),('5',vig),('16',egypt)]:
        if args.only and k not in args.only:continue
        if args.download:
            if k in KAGGLE:download(API+'view/'+KAGGLE[k],args.cache/(k+'.meta'),1_000_000)
            download(URLS[k],args.cache/(k+'.zip'),680_000_000)
        if k in KAGGLE:
            meta=json.loads((args.cache/(k+'.meta')).read_text())
            if meta['ref']!=KAGGLE[k] or meta['licenseName']!='MIT':raise ValueError('Check licence')
        fn(args.cache,args.out)


if __name__=='__main__':
    main()
