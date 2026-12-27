"""Rebuild independent historical feeds. Requires Python 3.11, lxml, zstandard.

Run with CACHE [--download]. A network refresh fetches only public releases.
Feed and participant IDs are segregated by provider; dates are source-local.
"""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import time
import zipfile
from collections import Counter
from pathlib import Path
from urllib.request import Request, urlopen

if __package__:
    from . import player_badminton as bwf
else:
    import player_badminton as bwf

DIST = Path(__file__).resolve().parents[2] / 'dist/research-data'
TODAY = dt.date.today().isoformat()
WIKI = 'https://en.wikipedia.org/wiki/'
CC = 'https://creativecommons.org/'
KAGGLE = 'https://www.kaggle.com/'
TOURS = {
    'tK': ('dissfya/atp-tennis-2000-2023daily-pull', 'atp_tennis.csv', 'men'),
    'wta.zip': ('dissfya/wta-tennis-2007-2023-daily-update', 'wta.csv', 'women'),
    'cito.zip': ('citoapi/atp-wta-itf-tennis-matches-stats-odds-dataset', 'tennis-matches-sample-30d.csv', '')
}
PGN = 'https://database.lichess.org/broadcast/lichess_db_broadcast_2024-12.pgn.zst'
WEIGHTS = {'Men':'51 57 63.5 71 80 92 +92', 'Women':'50 54 57 60 66 75'}
SN = range(2000, 2027)
TT = (2025, 2026)


def inventory():
    for year in bwf.YEARS:
        yield f'{year}.html', WIKI+f'{year}_BWF_World_Tour'
    for year in SN:
        yield f'snooker{year}', WIKI+f'{year}%E2%80%93{(year+1)%100:02}_snooker_season'
    for year in TT:
        yield f'tt{year}', WIKI+f'{year}_WTT_Series'
    for sex, weights in WEIGHTS.items():
        for w in weights.split():
            k = w.replace('+','%2B')
            yield 'box24'+sex+k, WIKI+'Boxing_at_the_2024_Summer_Olympics_%E2%80%93_'+sex+'%27s_'+k+'_kg'
    for file,(slug,_,_) in TOURS.items():
        yield file,KAGGLE+'api/v1/datasets/download/'+slug
        yield file+'.meta',KAGGLE+'api/v1/datasets/view/'+slug
    yield 'chess202412.zst',PGN


def digest(*values):
    return hashlib.sha256(json.dumps(values,ensure_ascii=False).encode()).hexdigest()[:22]


def row(provider,day,league,a,b,ak,bk,score,**meta):
    return dict(dict(provider=provider,date=day,time='',start='',home='unknown',country='',
                     league=league,season=day[:4],kind='tournament',gender='unknown',discipline='singles',
                     round='',level='',surface='',score=score,periods=[],quotes=[],a=a,b=b,ak=ak,bk=bk,
                     id='ext-'+digest(provider,day,league,meta.get('round',''),*sorted((ak,bk)))),**meta)


def ml(a,b,phase,book):
    try:
        prices = [float(a),float(b)]
    except (TypeError,ValueError):
        return []
    if not all(1 < x < 10000 for x in prices):
        return []
    return [dict(market='ml',period='ft',unit=None,line=None,prices=prices,phase=phase,book=book,at=None)]


def tennis_score(value,maximum,winner):
    if maximum not in ('3','5') or not re.fullmatch(r'\d{1,2}-\d{1,2}(?: \d{1,2}-\d{1,2}){1,4}',value):
        return
    target=int(maximum)//2+1
    periods=[]
    score=[0,0]
    for pair in value.split():
        a,b=map(int,pair.split('-'))
        hi,lo=max(a,b),min(a,b)
        # Skip retirements, unknown match tie-breaks and extended advantage sets.
        if max(score)>=target or not (hi==6 and lo<=4 or hi==7 and lo in (5,6)):
            return
        score[int(b>a)]+=1
        periods.append([a,b])
    if score[winner]==target:
        return score,periods


def tennis_match(r,provider,sex):
    cito=not sex
    if cito:
        if r['outcome']!='COMPLETED' or r['tour'] not in ('ATP','WTA'):
            return
        sex='women' if r['tour']=='WTA' else 'men'
        a,b=r['winner_name'],r['loser_name']
        ka,kb=r['winner_id'],r['loser_id']
        if any(not re.fullmatch(r['tour'].lower()+r'_\d+',x) for x in (ka,kb)):
            return
        day,win,league,level=r['match_date'],a,r['tournament_name'],r['tier']
        sets=tennis_score(r['score_raw'],r['best_of'],0)
        if not sets or list(map(str,sets[0]))!=[r['winner_sets_won'],r['loser_sets_won']]:
            return
        quotes=[]
        for kind in ['open','close']:
            quotes+=ml(r['winner_'+kind+'_odds'],r['loser_'+kind+'_odds'],'archive'+kind.title(),'Cito API')
    else:
        a,b=r['Player_1'].strip(),r['Player_2'].strip()
        ka,kb=a.casefold(),b.casefold()
        day,win,league=r['Date'],r['Winner'].strip(),r['Tournament']
        level=r.get('Series','').replace('ATP250','ATP 250').replace('ATP500','ATP 500')
        sets=tennis_score(r['Score'].strip(),r['Best of'],int(win==b))
        quotes=ml(r['Odd_1'],r['Odd_2'],'archiveSnapshot','dissfya · ไม่ระบุผู้ให้ราคา')
    try:
        date=dt.date.fromisoformat(day)
    except ValueError:
        return
    if not sets or day!=date.isoformat() or not a or not b or ka==kb or not league or win not in (a,b):
        return
    prefix='cito:' if cito else 'dissfya:'+sex+':'
    surface=r['surface' if cito else 'Surface'].upper()
    return row(provider,day,league,a,b,prefix+ka,prefix+kb,sets[0],periods=sets[1],gender=sex,
               round=r['round' if cito else 'Round'],surface=surface,level=level,quotes=quotes)


def tennis(cache):
    for file,(slug,member,sex) in TOURS.items():
        info=json.loads((cache/(file+'.meta')).read_text())
        public=info['licenseName']
        if info['ref']!=slug or not public.startswith('CC0:' if sex else 'Attribution 4.0 International'):
            raise ValueError('Verify licensing and data provider')
        name='dissfya · '+('ATP' if sex=='men' else 'WTA') if sex else 'Cito API · TennisDataset.com'
        note=('dissfya · CC0 · ใช้ชื่อย่อในไฟล์เป็นรหัส อาจมีชื่อซ้ำ วันที่บางนัดเป็นวันเริ่มรายการ ราคาสองฝั่งไม่ระบุเจ้ามือหรือเวลา '+CC+'publicdomain/zero/1.0/'
              if sex else 'Cito API และ TennisDataset.com · CC BY 4.0 · คัดผลและราคาเปิดกับปิดจากตัวอย่าง ไม่ทราบเวลาบันทึก '+CC+'licenses/by/4.0/')
        rows=[]
        with zipfile.ZipFile(cache/file) as z:
            if z.getinfo(member).file_size>25_000_000:
                raise ValueError('Oversized release')
            with z.open(member) as src:
                for r in csv.DictReader(io.TextIOWrapper(src,encoding='utf-8-sig')):
                    m=tennis_match(r,name,sex)
                    if m:
                        rows.append(m)
        yield dict(name=name,url=KAGGLE+'datasets/'+slug,note=note),rows


def tx(cell):
    return ' '.join(cell.text_content().replace('\u200d','').split())


def source(file):
    from lxml import html  # Optional offline rebuild only.
    raw=file.read_bytes()
    revision=re.search(rb'"wgRevisionId":([1-9]\d+)',raw)
    doc=html.fromstring(raw,parser=html.HTMLParser(encoding='utf-8'))
    if not revision:
        raise ValueError('Wikipedia revision missing')
    for e in doc.xpath('//sup|//style'):
        e.drop_tree()
    return doc,'https://en.wikipedia.org/w/index.php?oldid='+revision[1].decode()


def wiki_source(name,file,text):
    return dict(name=name,url=file,note='Wikipedia contributors · CC BY-SA 4.0 · คัดและจัดรูปแบบใหม่ · '+text+' '+CC+'licenses/by-sa/4.0/')


def entrant(cell,n=1):
    links=[(bwf.article(a),tx(a)) for a in cell.xpath('.//a[@href]') if tx(a)]
    people=[p for p in links if p[0] and p[1] and not re.fullmatch('[A-Z]{3}',p[1])]
    if len(people)!=n or len(set(x for x,_ in people))!=n:
        return
    if n==2 and not all(s in tx(cell) for _,s in people):
        return
    if n==1 and not tx(cell).startswith(people[0][1]):
        return
    return ' / '.join(s for _,s in sorted(people)),digest(*sorted(k for k,_ in people))


def end_day(value,year):
    m=re.fullmatch(r'\d{1,2}(?: [A-Za-z]+)?\s*[–-]\s*(\d{1,2}) ([A-Za-z]+)',value)
    if not m:
        return
    try:
        return dt.datetime.strptime(f'{m[1]} {m[2]} {year}','%d %B %Y').date().isoformat()
    except ValueError:
        return


def tt_score(value):
    m=re.fullmatch(r'Score: ([34])[–-]([0-3]) \(([\d, –-]+)\)',value)
    if not m:
        return
    games=[[int(a),int(b)] for a,b in re.findall(r'(\d{1,2})[–-](\d{1,2})',m[3])]
    if not re.fullmatch(r'\d{1,2}[–-]\d{1,2}(?:,\s*\d{1,2}[–-]\d{1,2}){2,6}',m[3]):
        return
    target,lost=int(m[1]),int(m[2])
    if lost>=target or len(games)!=target+lost or games[-1][0]<games[-1][1] or sum(a>b for a,b in games)!=target:
        return
    if all(max(a,b)==11 and min(a,b)<=9 or max(a,b)>11 and abs(a-b)==2 for a,b in games):
        return games


def racket(cache,sport):
    badminton=sport=='badminton'
    name='Wikipedia · BWF Doubles' if badminton else 'Wikipedia · WTT Series'
    out=[]
    for year in (bwf.YEARS if badminton else TT):
        doc,url=source(cache/(str(year)+'.html' if badminton else 'tt'+str(year)))
        title=f'{year} BWF World Tour' if badminton else f'{year} WTT Series'
        if not tx(doc.xpath('//title')[0]).startswith(title):
            continue
        tables=doc.xpath('//table[contains(@class,"wikitable")]')
        confirmed=set()
        for t in tables:
            if not tx(t).startswith("Tour Report Men's singles Women's singles Men's doubles Women's doubles Mixed doubles"):
                continue
            for tr in t.xpath('.//tr'):
                cells=tr.xpath('./td')
                if len(cells)>=6:
                    for j,c in enumerate(cells[-5:]):
                        team=entrant(c,2 if j>=2 else 1)
                        if team:
                            confirmed.add((j,team[1]))
        for table in tables:
            if 'Date Tournament Champions Runners-up' not in tx(table)[:80]:
                continue
            lines=[tr.xpath('./td') for tr in table.xpath('.//tr')]
            day=None
            for i,cells in enumerate(lines):
                if len(cells)==4:
                    day=end_day(tx(cells[0]),year)
                    until=i+int(cells[0].get('rowspan',1))
                if not day or i>=until or len(cells) not in (3,4):
                    continue
                event=cells[-3]
                height=int(event.get('rowspan',1))
                if height not in (4,10) or i+height>len(lines) or i+height>until:
                    continue
                header=tx(event)
                if re.search('cancelled|postponed',header,re.I):
                    continue
                league=re.split(r'\s*\((?:Draw|Report)\)| Host:| Location:',header)[0].strip()
                m=re.search(r'Level: (Super \d+|World Tour Finals)\b',header)
                category=re.search(r'Category: (.+?)(?: Prize| Draw| Surface|$)',header)
                level=(m[1] if m else '') if badminton else (category[1].strip() if category and len(category[1])<=35 else '')
                for j,sex in enumerate(('men','women','men','women','mixed')[:height//2]):
                    if badminton and j<2:
                        continue
                    n=1 if j<2 else 2
                    pair,s=lines[i+2*j][-2:],lines[i+2*j+1]
                    if len(pair)!=2 or len(s)!=1:
                        continue
                    a,b=[entrant(c,n) for c in pair]
                    games=(bwf.scores if badminton else tt_score)(tx(s[0]))
                    if not a or not b or (j,a[1]) not in confirmed or a[1]==b[1] or not games:
                        continue
                    wins=sum(x>y for x,y in games)
                    prefix='wiki:'+sport+':'+sex+':'
                    out.append(row(name,day,league,a[0],b[0],prefix+a[1],prefix+b[1],[wins,len(games)-wins],
                                   level=level,round='F',gender=sex,periods=games,source=url,
                                   discipline='doubles' if n==2 else 'singles'))
    yield wiki_source(name,WIKI+('BWF_World_Tour' if badminton else '2025_WTT_Series'),
                      'เฉพาะรอบชิงที่มีผลรายเกมและยืนยันชื่อแชมป์ได้ ใช้วันจบรายการตามท้องถิ่นเป็นวันอ้างอิง คู่ใช้รหัสรวม'),out


def snooker(cache):
    name='Wikipedia · Snooker Seasons'
    data=[]
    for year in SN:
        doc,url=source(cache/f'snooker{year}')
        if not tx(doc.xpath('//title')[0]).startswith(f'{year}–{(year+1)%100:02} snooker season'):
            continue
        for t in doc.xpath('//table[contains(@class,"wikitable")]'):
            rows=t.xpath('.//tr')
            head=[tx(x) for x in rows[0].xpath('./th')]
            if not {'Finish','Winner','Runner-up','Score'}<=set(head):
                continue
            if 'Tournament name' in head:
                head[head.index('Tournament name')]='Tournament'
            if 'Tournament' not in head:
                continue
            heading=t.xpath('preceding::h3[1]/@id')
            if not heading or heading[0] not in ('World_Snooker_Tour',"World_Women's_Snooker_Tour"):
                continue
            for tr in rows[1:]:
                cells=tr.xpath('./td')
                if len(head)!=len(cells):
                    continue
                m=dict(zip(head,cells))
                league=tx(m['Tournament']).rstrip('‡†* ')
                score=re.fullmatch(r'(\d{1,2})\s*[–-]\s*(\d{1,2})',tx(m['Score']))
                if not score or int(score[1])<=int(score[2]) or 'World Cup' in league or 'Doubles' in league:
                    continue
                a,b=entrant(m['Winner']),entrant(m['Runner-up'])
                if not a or not b or a[1]==b[1]:
                    continue
                # Reject season-year ambiguities using the linked tournament edition.
                years={int(k[:4]) for link in m['Tournament'].xpath('.//a') if re.match(r'\d{4}_',k:=bwf.article(link))}
                if len(years)!=1 or not years<={year,year+1}:
                    continue
                try:
                    date=dt.datetime.strptime(tx(m['Finish'])+' '+str(years.pop()),'%d %b %Y').date()
                except ValueError:
                    continue
                if date<dt.date(year,5,1) or date>dt.date(year+1,6,30):
                    continue
                data.append(row(name,date.isoformat(),league,a[0],b[0],'sn:'+a[1],'sn:'+b[1],
                                [int(score[1]),int(score[2])],source=url,round='F',season=f'{year}/{(year+1)%100:02}',
                                level=heading[0].replace('_',' '),gender='women' if 'Women' in heading[0] else 'unknown'))
    yield wiki_source(name,WIKI+'List_of_snooker_seasons','เฉพาะผลเฟรมรอบชิงเดี่ยวบนตารางฤดูกาลที่มีปีรายการและวันจบยืนยันได้'),data


def brackets(table):
    """Group bracket entries by the actual HTML column, including merged cells."""
    pending={}
    cols={}
    for i,tr in enumerate(table.xpath('.//tr')):
        col=0
        for cell in tr.xpath('./td|./th'):
            while pending.get(col,0)>i:
                col+=1
            span=int(cell.get('colspan','1'))
            for j in range(span):
                pending[col+j]=i+int(cell.get('rowspan','1'))
            if tx(cell):
                cols.setdefault(col,[]).append(cell)
            col+=span
    for col,cells in cols.items():
        stage=tx(cells[0])
        if stage not in ('Round of 32','Round of 16','Quarterfinals','Semifinals','Final'):
            continue
        scores=cols.get(col+1,[])
        # Never shift a participant into a different fight if any score is missing.
        if (len(cells)-1)%3 or len(scores)!=2*(len(cells)-1)//3:
            continue
        for j in range((len(cells)-1)//3):
            day,u,v=cells[1+3*j:4+3*j]
            x,y=scores[2*j:2*j+2]
            if x.getparent()!=u.getparent() or y.getparent()!=v.getparent():
                continue
            a,b=entrant(u),entrant(v)
            if not a or not b or a[1]==b[1] or any(not re.fullmatch('[0-5]',tx(k)) for k in (x,y)):
                continue
            m,n=int(tx(x)),int(tx(y))
            if m+n!=5 or not re.fullmatch(r'\d{1,2} (July|August)',tx(day)):
                continue
            date=dt.datetime.strptime(tx(day)+' 2024','%d %B %Y').date().isoformat()
            if '2024-07-27'<=date<='2024-08-10':
                yield stage,date,a,b,m,n


def boxing(cache):
    name='Wikipedia · Olympic Boxing 2024'
    data=[]
    for group,kgs in WEIGHTS.items():
        for weight in kgs.split():
            doc,url=source(cache/('box24'+group+weight.replace('+','%2B')))
            if not tx(doc.xpath('//title')[0]).startswith(f"Boxing at the 2024 Summer Olympics – {group}'s {weight} kg"):
                continue
            for table in doc.xpath('//table'):
                if not tx(table).startswith('Round of '):
                    continue
                for stage,day,a,b,m,n in brackets(table):
                    data.append(row(name,day,'Paris 2024',a[0],b[0],'box:'+a[1],'box:'+b[1],None,round='',
                                    level=stage,gender=group.lower(),category=weight+' kg',source=url,country='France',
                                    method='Decision - Unanimous' if min(m,n)==0 else 'Decision - Split',
                                    outcome='w' if m>n else 'l',detail=f'{stage} · คะแนนกรรมการ {m}–{n}'))
    yield wiki_source(name,WIKI+'Boxing_at_the_2024_Summer_Olympics',
                      'มวยสากลโอลิมปิก เฉพาะคู่ที่มีผลกรรมการครบห้าคน แยกคะแนนเอกฉันท์กับไม่เอกฉันท์จากจำนวนเสียง ไม่ระบุยกที่จบ'),data


def chess_match(name,h,last):
    result=h.get('Result')
    if h.get('Variant')!='Standard' or last!=result or result not in ('1-0','0-1','1/2-1/2'):
        return
    game=h.get('GameURL','')
    if not re.fullmatch(r'https://lichess\.org/broadcast/[^?#\s]+/[a-zA-Z0-9]{8}/[a-zA-Z0-9]{8}',game):
        return
    try:
        white,black=h['White'],h['Black']
        wa,ba=h['WhiteFideId'],h['BlackFideId']
        elo=[int(h['WhiteElo']),int(h['BlackElo'])]
        date=dt.datetime.strptime(h['Date'].replace('-','.'),'%Y.%m.%d').date().isoformat()
        league=h['BroadcastName']
    except (ValueError,KeyError):
        return
    if not ('2024-11-01'<=date<='2025-01-05') or not all(100<=n<=4000 for n in elo):
        return
    if wa==ba or not all(re.fullmatch(r'[1-9]\d{2,10}',fid) for fid in (wa,ba)):
        return
    score={'1-0':[1,0],'0-1':[0,1],'1/2-1/2':[0.5,0.5]}[result]
    eco=h.get('ECO','')
    return row(name,date,league,white,black,'lichess:fide:'+wa,'lichess:fide:'+ba,score,source=game,
               sideA='white',sideB='black',round=h.get('Round',''),stats={'Elo':elo},
               category=eco if re.fullmatch('[A-E][0-9]{2}',eco) else '',
               method=h.get('TimeControl','') if h.get('TimeControl') not in ('?','-') else '',
               detail=h.get('Opening',''))


def chess(cache):
    import zstandard
    name='Lichess · Broadcast Dec 2024'
    out=[]
    with (cache/'chess202412.zst').open('rb') as f, zstandard.ZstdDecompressor().stream_reader(f) as stream:
        fields={}
        for raw in io.TextIOWrapper(stream):
            if not raw.strip():
                continue
            if raw.startswith('['):
                if raw.startswith('[Event '):
                    fields={}
                tag=re.fullmatch(r'\[(\w+) "([^"]*)"\]',raw.strip())
                if tag:
                    fields[tag[1]]=tag[2]
            elif fields:
                game=chess_match(name,fields,raw.strip().rsplit(None,1)[-1])
                if game:
                    out.append(game)
                fields={}
    yield dict(name=name,url='https://database.lichess.org/#broadcasts',
               note='Lichess broadcasts · CC BY-SA 4.0 · คัดและจัดรูปแบบผลจากคลังเดือนธันวาคม 2024 ใช้วันที่ใน PGN และเฉพาะคู่ที่มีรหัส FIDE และ Elo ครบ กลุ่มเป็นรหัสเปิดเกม ECO '+CC+'licenses/by-sa/4.0/'),out


TT_SLUG='lathise2025/table-tennis-elo-dataset'
TT_CSV='https://raw.githubusercontent.com/'+TT_SLUG+'/main/data/tt_ratings_sample_2000.csv'


def anonymous(cache):
    name='TT Elo · รหัสนิรนาม'
    data=[]
    with (cache/'tdatas').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            league=r['league']
            if league not in ('TT Elite Series','Setka Cup','Czech Liga Pro','TT Cup','Setka Cup Women','Challenger Series TT'):
                continue
            a,b=r['player_a'],r['player_b']
            if a==b or not all(re.fullmatch('[0-9a-f]{12}',x) for x in (a,b)):
                continue
            x,y=int(r['sets_a']),int(r['sets_b'])
            if max(x,y)!=3 or not 0<=min(x,y)<3 or r['winner']!=('A' if x>y else 'B'):
                continue
            data.append(row(name,r['date'],league,'ID '+a,'ID '+b,'tt:'+a,'tt:'+b,[x,y],kind='league',
                            detail='Elo ก่อนแข่ง '+r['elo_a_pre']+' / '+r['elo_b_pre'],
                            gender='women' if 'Women' in league else 'unknown'))
    yield dict(name=name,url='https://github.com/'+TT_SLUG,
               note='lathise2025 · Table Tennis Pre-Match Elo Ratings · CC BY 4.0 · คัดและแปลงผลเดี่ยวจากตัวอย่าง 2,000 แถว รหัสผู้เล่นเป็นนิรนาม ไม่เชื่อมกับชื่อจริง '+CC+'licenses/by/4.0/'),data


def build(cache,sport):
    feeds={'chess':chess,'tennis':tennis,'snooker':snooker,'boxing':boxing}
    groups=list(feeds[sport](cache)) if sport in feeds else list(racket(cache,sport))
    if sport=='tabletennis':
        groups.extend(anonymous(cache))
    rows=[]
    sources=[]
    for src,games in groups:
        counts=Counter(r['id'] for r in games)
        valid=[r for r in games if counts[r['id']]==1 and r['date']<=TODAY and r['a'] and r['b'] and r['a']!=r['b']]
        if not valid:
            raise ValueError('No valid data for '+src['name'])
        for r in valid:
            dt.date.fromisoformat(r['date'])
        print(src['name'],len(valid),sum(bool(r['quotes']) for r in valid),flush=True)
        rows.extend(valid)
        sources.append(src)
    rows.sort(key=lambda r:(r['date'],r['id']),reverse=True)
    return dict(sport=sport,rows=rows,sources=sources,generatedAt=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('--download',action='store_true')
    p.add_argument('--sport')
    args=p.parse_args()
    if args.download:
        args.cache.mkdir(parents=True,exist_ok=True)
        for key,url in [*inventory(),('tdatas',TT_CSV)]:
            with urlopen(Request(url,headers={'User-Agent':'Rallybook research'}),timeout=50) as res:
                data=res.read(30_000_001)
                if len(data)>30_000_000:
                    raise ValueError('Oversize response')
            (args.cache/key).write_bytes(data)
            time.sleep(.7)
    for sport in ([args.sport] if args.sport else ['boxing','tabletennis','snooker','badminton','chess','tennis']):
        doc=build(args.cache,sport)
        blob=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),compresslevel=6,mtime=0)
        if len(blob)>14_000_000:
            raise ValueError('Archive exceeds expected size')
        (DIST/('extended-'+sport+'.json.gz')).write_bytes(blob)


if __name__=='__main__':
    main()
