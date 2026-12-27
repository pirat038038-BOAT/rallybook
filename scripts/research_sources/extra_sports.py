"""Build five historical sport files. Reads local snapshots and a public input cache.
Use --download to refresh that cache explicitly. No primary archive is changed.
"""
import argparse
import csv
import datetime as dt
import gzip
import html
import io
import json
import re
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

DIST = Path(__file__).resolve().parents[2] / 'dist'
SPORTS = ('beachvolleyball', 'baseball', 'hockey', 'americanfootball', 'tabletennis')
BANGKOK = dt.timezone(dt.timedelta(hours=7))
SEASONS = (2023, 2024, 2025)
HOSTS = {2022:'Italy', 2023:'Mexico', 2024:'France', 2025:'Australia'}
NFL = 'https://github.com/nflverse/nflverse-data/releases/download/'
RETRO = 'https://www.retrosheet.org/'
# Public game schedule revisions captured before kickoff. Never attach the
# undated odds in the retrospective result CSV to a historic price series.
PREMATCH = {
    'nflOldcsv': ('08b2af0b919ee9deb2bf37b6d8b970d4dc164c6f','2025-09-06T22:45:07Z'),
    'nflOld2csv': ('568878459fc6db804b4fbec12babd890acc1112a','2025-11-22T22:45:12Z')
}
MLB = dict(zip('ANA ARI ATH ATL BAL BOS CHA CHN CIN CLE COL DET HOU KCA LAN MIA MIL MIN NYA NYN OAK PHI PIT SDN SEA SFN SLN TBA TEX TOR WAS'.split(),
               ('Los Angeles Angels|Arizona Diamondbacks|Athletics|Atlanta Braves|Baltimore Orioles|Boston Red Sox|'
                'Chicago White Sox|Chicago Cubs|Cincinnati Reds|Cleveland Guardians|Colorado Rockies|Detroit Tigers|'
                'Houston Astros|Kansas City Royals|Los Angeles Dodgers|Miami Marlins|Milwaukee Brewers|Minnesota Twins|'
                'New York Yankees|New York Mets|Oakland Athletics|Philadelphia Phillies|Pittsburgh Pirates|San Diego Padres|'
                'Seattle Mariners|San Francisco Giants|St. Louis Cardinals|Tampa Bay Rays|Texas Rangers|Toronto Blue Jays|'
                'Washington Nationals').split('|'), strict=True))
RETRO_NOTICE = ('The information used here was obtained free of charge from and is copyrighted by Retrosheet. '
                'Interested parties may contact Retrosheet at "www.retrosheet.org".')


def inputs():
    urls = {'nflGamesRelease': NFL+'schedules/games.csv', 'teamMap': NFL+'teams/teams_colors_logos.csv',
            'p2024': RETRO+'parkcode.txt'}
    for year in SEASONS:
        urls[f'pbp{year}'] = NFL+f'pbp/play_by_play_{year}.csv.gz'
        urls[f'retrosheet{year}'] = RETRO+f'gamelogs/gl{year}.zip'
    for year in (2024, 2025, 2026):
        urls[f'del{year}'] = f'https://api.openligadb.de/getmatchdata/del/{year}'
    for year in HOSTS:
        article = ('Beach_volleyball_at_the_2024_Summer_Olympics' if year==2024
                   else f'{year}_Beach_Volleyball_World_Championships')
        for group in ('Men','Women'):
            urls[f'beach{year}{group}'] = f'https://en.wikipedia.org/wiki/{article}_%E2%80%93_{group}%27s_tournament'
    for name,(commit,_) in PREMATCH.items():
        urls[name]='https://raw.githubusercontent.com/nflverse/nfldata/'+commit+'/data/games.csv'
    return urls


def download(cache):
    cache.mkdir(parents=True,exist_ok=True)
    for key,url in inputs().items():
        request=urllib.request.Request(url,headers={'User-Agent':'RallybookResearch/1.0 (historical sports results)'})
        with urllib.request.urlopen(request,timeout=45) as response:
            raw=response.read(32_000_001)
        if not raw or len(raw)>32_000_000:
            raise ValueError(key)
        (cache/key).write_bytes(raw)


def pair(values):
    if not isinstance(values,(list,tuple)) or len(values)!=2:
        return None
    if not all(type(x) in (int,str) and re.fullmatch(r'[0-9]{1,3}',str(x)) for x in values):
        return None
    return list(map(int,values))


def increments(totals):
    prior=[0,0]
    out=[]
    for current in totals:
        if not current or any(x<y for x,y in zip(current,prior)):
            return []
        out.append([x-y for x,y in zip(current,prior)])
        prior=current
    return out


def valid_sets(sport,score,periods):
    beach=sport=='beachvolleyball'
    target=max(score)
    if target not in ((2,) if beach else (2,3,4)) or len(periods)!=sum(score):
        return False
    wins=[0,0]
    for i,p in enumerate(periods):
        if target in wins or not pair(p):
            return False
        hi,lo=max(p),min(p)
        limit=(15 if i==2 else 21) if beach else 11
        if not ((hi==limit and lo<=limit-2) or (hi>limit and hi==lo+2)):
            return False
        wins[int(p[1]>p[0])]+=1
    return wins==score


def valid_periods(sport,score,periods):
    if not periods or not all(pair(p)==p for p in periods):
        return False
    if sport in ('tabletennis','beachvolleyball'):
        return valid_sets(sport,score,periods)
    if [sum(side) for side in zip(*periods)]!=score:
        return False
    if sport=='baseball':
        return 5<=len(periods)<=30
    regulation=3 if sport=='hockey' else 4
    return len(periods) in (regulation,regulation+1) and (len(periods)==regulation or
            len(set(map(sum,zip(*periods[:regulation]))))==1)


def game(provider,sport,key,day,league,country,season,stage,kind,names,ids,score,
         periods,home='unknown',**extra):
    key_a,key_b=(f'{provider}|{sport}|{x}' for x in ids)
    return dict(id=key,date=day,provider=provider,league=league,country=country,season=str(season),
                round=stage,kind=kind,a=names[0],b=names[1],ak=key_a,bk=key_b,score=score,
                periods=periods if valid_periods(sport,score,periods) else [],home=home,quotes=[],**extra)


def local_rows(sport,root):
    # In these archives side A is not proof of a home designation.
    for path in sorted((root/'sports-extra'/sport).glob('*.json.gz')):
        with gzip.open(path) as f:
            doc=json.load(f)
        if doc.get('sport')!=sport or doc.get('date')!=path.name[:10]:
            raise ValueError(path)
        for r in doc['matches']:
            if (r.get('status')!='completed' or r.get('statusDetail') not in ('ended','finished','ft')
                    or r.get('provider')!='Scores24' or r.get('sourceConflicts') or r.get('periodScoreConflict')
                    or r.get('date')!=doc['date'] or not r.get('id','').startswith(f'scores24-{sport}-')
                    or not r.get('source','').startswith('https://scores24.live/')):
                continue
            stamp=dt.datetime.fromisoformat(r['start'])
            checked=dt.datetime.fromisoformat(r['checkedAt'])
            if not stamp.tzinfo or not checked.tzinfo or checked<stamp or stamp.astimezone(BANGKOK).date().isoformat()!=r['date']:
                continue
            score=pair(r.get('score'))
            if not score or type(r.get('winner')) is bool or r.get('winner')!=(1 if score[0]>score[1] else 2 if score[1]>score[0] else 'draw'):
                continue
            ids=[r.get('aId'),r.get('bId')]
            if not all(ids) or not any(c.get('provider')=='Scores24' and c.get('sourceTeamIds')==ids
                    and c.get('providerMatchId')==r['id'][len('scores24-'+sport+'-'):]
                    for c in r.get('sourceContexts',[])):
                continue
            sides=r.get('periodScores') or []
            periods=[pair(p) for p in zip(*sides)] if (len(sides)==2 and len(sides[0])==len(sides[1])) else []
            if sport=='tabletennis' and not valid_periods(sport,score,periods):
                continue
            league=r['competition']
            if 'Cup' in league:
                kind='cup'
            elif league in ('NHL','KHL','Elite League','NFL','NCAA','ABL','LIDOM','LBPRC','Liga Mexicana del Pacifico','Serie Nacional','Czech Liga Pro'):
                kind='league'
            elif 'Finals' in league or league in ('WBSC Premier12','Euro Hockey Tour'):
                kind='tournament'
            else:
                kind='unknown'
            yield game('Scores24',sport,r['id'],r['date'],league,r.get('country',''),'','',kind,
                       [r['a'],r['b']],ids,score,periods,source=r['source'],time=r['time'])


def clean(text):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>',' ',text)).split())


def beach_rows(text,year,group):
    # Parse the match summaries only. The group standings include aggregates.
    competition='Summer Olympics' if year==2024 else 'Beach Volleyball World Championships'
    if f"{group}'s tournament" not in html.unescape(text) or str(year) not in text:
        raise ValueError('wrong beach volleyball edition')
    stage=''
    for section in re.finditer(r'<h[234]\b[^>]*>(.*?)</h[234]>|<table\b[^>]*class="vevent"[^>]*>(.*?)</table>',text,re.S):
        if section[1]:
            stage=clean(section[1])
            continue
        cells=re.findall(r'<td\b[^>]*>(.*?)</td>',section[2],re.S)
        if len(cells)!=6:
            continue
        date,_,total,_,venue,sets=map(clean,cells)
        if not re.fullmatch(r'[0-2]–[0-2]',total) or re.search('retir|walkover|w/o|forfeit',sets,re.I):
            continue
        stamp=dt.datetime.strptime(date,'%d %B %Y %H:%M')
        score=pair(total.split('–'))
        periods=[pair(p) for p in re.findall(r'(\d+)–(\d+)',sets)]
        if stamp.year!=year or not valid_sets('beachvolleyball',score,periods):
            continue
        names=[]
        for cell in (cells[1],cells[3]):
            titles=re.findall(r'<a [^>]*?title="([^"]+)"[^>]*>[^<]+</a>',cell)
            players=[html.unescape(t).removesuffix(' (page does not exist)').strip() for t in titles]
            if len(players)==2 and len(set(players))==2:
                names.append(' / '.join(sorted(players)))
        if len(names)!=2:
            continue
        day=stamp.date().isoformat()
        ids=[group+'|'+n for n in names]
        key=f'wiki-beach-{group}-{day}-{stamp:%H%M}-'+'-'.join(names)
        yield game('Wikipedia','beachvolleyball',key,day,competition+' · '+group,HOSTS[year],
                   year,stage,'tournament',names,ids,score,periods,
                   venue=re.split(r'Attendance:|Referees?:',venue)[0].strip(),gender=group.lower(),discipline='doubles')


def hockey_rows(raw,year):
    for r in json.loads(raw):
        if r.get('matchIsFinished') is not True or r['leagueShortcut']!='del' or r['leagueSeason']!=year:
            continue
        results=sorted(r['matchResults'],key=lambda x:x['resultOrderID'])
        labels=[q['resultName'] for q in results]
        if labels[:3]!=['1.Drittel','2.Drittel','3.Drittel'] or labels[3:] not in ([],['Overtime'],['Penalty'],['Overtime','Penalty']):
            continue
        totals=[pair([g['pointsTeam1'],g['pointsTeam2']]) for g in results]
        if not all(totals) or totals[-1][0]==totals[-1][1]:
            continue
        periods=increments(totals)
        if year==2024 or not periods or any(q[0]!=q[1] for q in totals[2:-1]):
            periods=[]
        # A shootout awards one goal to the winner, not an extra period.
        if labels[-1]=='Penalty':
            periods=[]
        sides=[r['team1'],r['team2']]
        start=dt.datetime.fromisoformat(r['matchDateTimeUTC'])
        if not start.tzinfo:
            continue
        yield game('OpenLigaDB','hockey','del-'+str(r['matchID']),start.astimezone(BANGKOK).date().isoformat(),
                   'DEL','Germany',f'{year}/{year+1}',r['group']['groupName'],'league',
                   [t['teamName'] for t in sides],[t['teamId'] for t in sides],totals[-1],periods,'a',
                   finish=labels[-1],time=start.astimezone(BANGKOK).strftime('%H:%M'))


def baseball_rows(path,year,parks):
    with zipfile.ZipFile(path) as z:
        raw=z.read(f'gl{year}.txt').decode('latin1')
    for row in csv.reader(io.StringIO(raw)):
        if len(row)<21 or row[14] or row[15] or not row[0].startswith(str(year)):
            continue
        visitor,home=row[3],row[6]
        score=pair([row[10],row[9]])
        if not score:
            continue
        sides=[]
        for line in (row[20],row[19]):
            # x means the home side did not bat. Do not invent its half-inning.
            if re.fullmatch(r'(?:[0-9]|\([0-9]{2}\))+',line):
                sides.append([int(p.strip('()')) for p in re.findall(r'\([0-9]{2}\)|[0-9]',line)])
        periods=[list(p) for p in zip(*sides)] if len(sides)==2 and len(sides[0])==len(sides[1]) else []
        day=dt.datetime.strptime(row[0],'%Y%m%d').date().isoformat()
        key='retro-'+home+row[0]+row[1]
        # The log designates a batting home side even for international and
        # special-site series. Don't infer venue advantage for those games.
        designation='unknown' if row[16] in {'LON01','MEX02','WIL02','TOK01','SEO01','BST01','BIR01'} else 'a'
        yield game('Retrosheet','baseball',key,day,'MLB','USA / Canada',year,'Regular season','league',
                   [MLB[home],MLB[visitor]],[home,visitor],score,periods,designation,parkId=row[16],
                   venue=parks.get(row[16],''),inningLines=[row[20],row[19]])


def decimal_odds(value):
    if not re.fullmatch('[+-]?[0-9]{3,5}',value or '') or abs(int(value))<100:
        return None
    price=int(value)
    return round(1+(price/100 if price>0 else 100/-price),6)


def nfl_quotes(row,at):
    out=[]
    for market,line,keys in [('ml',None,('home_moneyline','away_moneyline')),
                             ('ah','spread_line',('home_spread_odds','away_spread_odds')),
                             ('ou','total_line',('over_odds','under_odds'))]:
        prices=[decimal_odds(row.get(k)) for k in keys]
        if None in prices:
            continue
        if line:
            if not re.fullmatch(r'-?\d+(?:\.5|\.0)?',row.get(line,'') or ''):
                continue
            # nflverse: a positive spread_line means home is favored.
            line=float(row[line])*(-1 if market=='ah' else 1)
        out.append(dict(market=market,period='ft',book='nflverse (archive)',at=at,
                        phase='snapshot',line=line,prices=prices))
    return out


def quarter_totals(path):
    # Use explicit quarter boundaries only. Do not infer a period from missing plays.
    totals=defaultdict(dict)
    with gzip.open(path,'rt',encoding='utf-8-sig') as stream:
        reader=csv.reader(stream)
        header=next(reader)
        idx=[header.index(k) for k in ('game_id','home_team','away_team','game_date','qtr',
                                       'total_home_score','total_away_score','home_score','away_score')]
        end=header.index('quarter_end')
        for row in reader:
            if row[end]!='1':
                continue
            key,a,b,date,quarter,x,y,h,v=(row[i] for i in idx)
            group=totals[key,a,b,date,h,v]
            group[quarter]=pair([x,y]) if quarter not in group else None
    return totals


def game_identity(row):
    return tuple(row[k] for k in ('game_id','home_team','away_team','gameday','gametime'))


def kickoff(row):
    local=dt.datetime.fromisoformat(row['gameday']+'T'+row['gametime']).replace(tzinfo=ZoneInfo('America/New_York'))
    return local.astimezone(dt.timezone.utc)


def archived_prices(cache):
    prices=defaultdict(list)
    for name,(_,at) in PREMATCH.items():
        with (cache/name).open(encoding='utf-8-sig') as f:
            rows=[r for r in csv.DictReader(f) if r['season']=='2025']
        counts=Counter(r['game_id'] for r in rows)
        for row in rows:
            if (counts[row['game_id']]==1 and not row['home_score'] and not row['away_score']
                    and row['gametime'] and dt.datetime.fromisoformat(at)<kickoff(row)):
                prices[game_identity(row)].extend(nfl_quotes(row,at))
    return prices


def nfl_rows(cache):
    prices=archived_prices(cache)
    with (cache/'teamMap').open(encoding='utf-8-sig') as f:
        names={r['team_abbr']:r['team_name'] for r in csv.DictReader(f)}
    with (cache/'nflGamesRelease').open(encoding='utf-8-sig') as f:
        years=set(map(str,SEASONS))
        games=[r for r in csv.DictReader(f) if r['season'] in years]
    for year in SEASONS:
        boundaries=quarter_totals(cache/f'pbp{year}')
        for r in games:
            if r['season']!=str(year):
                continue
            key,a,b,date=r['game_id'],r['home_team'],r['away_team'],r['gameday']
            home,away=r['home_score'],r['away_score']
            score=pair([home,away])
            if (not score or key!=f"{year}_{int(r['week']):02d}_{b}_{a}" or a==b
                    or int(r['total'])!=sum(score) or int(r['result'])!=score[0]-score[1]):
                continue
            q=boundaries.get((key,a,b,date,home,away),{})
            periods=increments([q.get(str(i)) for i in range(1,5 if r['overtime']=='1' else 4)]+[score])
            result=game('nflverse','americanfootball',key,date,'NFL','USA',year,
                        r['game_type']+' · Week '+r['week'],'league' if r['game_type']=='REG' else 'cup',
                        [names[a],names[b]],[a,b],score,periods,
                        {'Home':'a','Neutral':'neutral'}.get(r['location'],'unknown'),venue=r['stadium'])
            result['quotes']=prices.get(game_identity(r),[])
            result['start']=kickoff(r).isoformat()
            yield result


def source(name,url,note):
    return dict(name=name,url=url,note=note)


def build(cache,sport,root=DIST):
    sources=[]
    rows=[]
    if sport!='beachvolleyball':
        rows.extend(local_rows(sport,root))
        slug={'tabletennis':'table-tennis','hockey':'ice-hockey','americanfootball':'american-football',
              'baseball':'baseball'}[sport]
        sources.append(source('Scores24','https://scores24.live/en/'+slug,
                              'คลังรายวัน Rallybook ตามวันไทย เฉพาะผลยืนยัน ไม่อนุมานเจ้าบ้านจากลำดับชื่อ'))
    if sport=='beachvolleyball':
        for year in HOSTS:
            for group in ('Men','Women'):
                text=(cache/f'beach{year}{group}').read_text(encoding='utf-8')
                revision=re.search(r'oldid=(\d+)',text)[1]
                sources.append(source(f'Wikipedia · {year} {group}',f'https://en.wikipedia.org/w/index.php?oldid={revision}',
                    'Wikipedia contributors · CC BY-SA 4.0 · คัดผลจบและจัดรูปแบบใหม่ตามวันที่ท้องถิ่น '
                    'https://creativecommons.org/licenses/by-sa/4.0/'))
                matches=list(beach_rows(text,year,group))
                if not matches:
                    raise ValueError('empty beach tournament')
                rows.extend(matches)
    if sport=='baseball':
        with (cache/'p2024').open(encoding='latin1') as f:
            parks={r['PARKID']:r['NAME'] for r in csv.DictReader(f)}
        sources.append(source('Retrosheet',RETRO+'gamelogs/index.html',RETRO_NOTICE+
            ' MLB 2023–25 ตามวันเริ่มในบันทึก ใช้รหัสสโมสรและทีมเหย้าตามช่องทางการ สนามกลางอาจมีทีมเหย้าที่กำหนด '
            'x หมายถึงไม่ได้ตี จึงเว้นคะแนนรายอินนิงในกรณีนั้น'))
        for year in SEASONS:
            rows.extend(baseball_rows(cache/f'retrosheet{year}',year,parks))
    if sport=='hockey':
        sources.append(source('OpenLigaDB','https://www.openligadb.de/lizenz',
            'Daten von OpenLigaDB · ODbL 1.0 · DEL ตามวันไทย แปลงคะแนนสะสมเป็นรายช่วง '
            'ไม่ใช้คะแนนแยกช่วงฤดูกาล 2024/25 ที่ต้นทางมีค่าศูนย์ไม่ชัดเจน และไม่นับการยิงตัดสินเป็นช่วง'))
        for year in (2024,2025,2026):
            rows.extend(hockey_rows((cache/f'del{year}').read_bytes(),year))
    if sport=='americanfootball':
        sources.append(source('nflverse','https://github.com/nflverse/nflverse-data/releases/tag/schedules',
            'Lee Sharpe & nflverse · CC BY 4.0 · NFL 2023–25 วันตามตารางต้นทาง '
            'แปลงราคาอเมริกันเป็นทศนิยม เฉพาะภาพบันทึกก่อนแข่ง เวลาอ้างอิงการบันทึกไฟล์ ไม่ระบุเจ้ามือหรือราคาเปิดปิด'))
        sources.append(source('nflverse · play by play','https://github.com/nflverse/nflverse-data/releases/tag/pbp',
            'nflverse · CC BY 4.0 · คำนวณผลควอเตอร์จากคะแนนสะสมเมื่อจบช่วงที่ตรวจตรงกับตาราง'))
        for commit,at in PREMATCH.values():
            sources.append(source('Lee Sharpe · nfldata '+at[:10],
                'https://github.com/nflverse/nfldata/commit/'+commit,
                'สำเนาตาราง NFL ก่อนแข่งขันที่มีวันและเวลาแข่งตรงกับผลจบ ใช้ nflverse เป็นชื่อคลังราคา'))
        rows.extend(nfl_rows(cache))
    ids=Counter(r['id'] for r in rows)
    rows=[r for r in rows if ids[r['id']]==1 and r['ak']!=r['bk'] and r['a'].casefold()!=r['b'].casefold()]
    if not rows:
        raise ValueError('No verified results: '+sport)
    rows.sort(key=lambda r:(r['date'],r.get('time',''),r['id']),reverse=True)
    return dict(schema=1,sport=sport,sources=sources,rows=rows,
                generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'))


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--cache',type=Path,required=True)
    cli.add_argument('--download',action='store_true')
    cli.add_argument('--output',type=Path,default=DIST/'research-data')
    args=cli.parse_args()
    if args.download:
        download(args.cache)
    files={}
    for sport in SPORTS:
        result=build(args.cache,sport)
        raw=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        blob=gzip.compress(raw,mtime=0)
        if len(blob)>3_700_000:
            raise ValueError('oversize '+sport)
        files[sport]=blob
        print(sport,len(result['rows']),len(blob))
    args.output.mkdir(exist_ok=True,parents=True)
    for sport,blob in files.items():
        (args.output/f'deep-{sport}.json.gz').write_bytes(blob)


if __name__=='__main__':
    main()
