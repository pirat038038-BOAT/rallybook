"""Verified MS/WS final results from the public BWF World Tour year tables.

Use --download with an explicit cache directory for a network refresh.
The host-local tournament end date is a finals date reference, not an
observed kickoff. Never attach a price, home side, or inferred kickoff.
"""
import argparse
import datetime as dt
import gzip
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen


YEARS = range(2018, 2027)
WIKI = 'https://en.wikipedia.org'
PROVIDER = 'Wikipedia · BWF World Tour'
TARGET = Path(__file__).resolve().parents[2]/'dist/research-data/player-badminton.json.gz'
LEVELS = {'Super 100', 'Super 300', 'Super 500', 'Super 750', 'Super 1000', 'World Tour Finals'}


def text(node):
    return ' '.join(node.text_content().split())


def article(a):
    url = urlparse(urljoin(WIKI+'/', a.get('href','')))
    if url.netloc==urlparse(WIKI).netloc and not url.query and not url.fragment and url.path.startswith('/wiki/'):
        return unquote(url.path[6:])
    return ''


def player(cell):
    links = [(article(a),text(a)) for a in cell.xpath('.//a[@href]') if text(a)]
    if len(links)!=1 or not links[0][0] or links[0][1]!=text(cell):
        return None
    # Both article URLs declare /wiki/Michelle_Li as their canonical URL.
    if links[0]==('Michelle_Li_(badminton)','Michelle Li'):
        return 'Michelle_Li','Michelle Li'
    return links[0]


def scores(value):
    match = re.fullmatch(r'Score:\s*(\d{1,2}[–-]\d{1,2}(?:,\s*\d{1,2}[–-]\d{1,2}){1,2})',value)
    if not match:
        return None
    games = [[int(a),int(b)] for a,b in re.findall(r'(\d+)[–-](\d+)',match[1])]
    for a,b in games:
        hi,lo = max(a,b),min(a,b)
        if not (hi==21 and lo<=19 or 22<=hi<=30 and hi-lo==2 or hi==30 and lo==29):
            return None
    if sum(a>b for a,b in games)!=2 or games[-1][0]<games[-1][1]:
        return None
    return games


def closing(value, year):
    m = re.fullmatch(r'(\d{1,2})(?: ([A-Z][a-z]+))?\s*[–-]\s*(\d{1,2}) ([A-Z][a-z]+)(?: (20\d\d))?',value)
    if not m:
        return None
    try:
        def month(name):
            names='January February March April May June July August September October November December'.split()
            return next((i for i,x in enumerate(names,1) if name in (x, x[:3])),0)
        end = dt.date(int(m[5] or year),month(m[4]),int(m[3]))
        start = dt.date(end.year,month(m[2] or m[4]),int(m[1]))
        if end.year in (year, year+1) and 3<=(end-start).days<=8:
            return end.isoformat()
    except ValueError:
        return None


def winners(table):
    # Expand row spans where consecutive champions share the same cell.
    carry,level = {},''
    for tr in table.xpath('.//tr'):
        headers=tr.xpath('./th')
        if headers:
            level=text(headers[0])
            carry={}
            continue
        row={}
        for col,(node,left) in list(carry.items()):
            row[col]=node
            if left>1:
                carry[col]=node,left-1
            else:
                del carry[col]
        col=0
        for td in tr.xpath('./td'):
            while col in row:
                col+=1
            span=int(td.get('rowspan',1))
            row[col]=td
            if span>1:
                carry[col]=td,span-1
            col+=int(td.get('colspan',1))
        if level not in LEVELS or not all(k in row for k in (1,2,3)):
            continue
        links=row[1].xpath('.//a[@href]')
        if len(links)!=1 or not article(links[0]):
            continue
        for i,gender in enumerate(('men','women')):
            winner=player(row[2+i])
            if winner:
                yield article(links[0]),level,gender,winner[0]


def read(page,year):
    from lxml import html  # Only the optional archive rebuild needs the HTML parser.
    revision=re.search(rb'"wgRevisionId":([1-9]\d+)',page)
    doc=html.fromstring(page,parser=html.HTMLParser(encoding='utf-8'))
    if not revision or not doc.xpath('//title') or not text(doc.xpath('//title')[0]).startswith(f'{year} BWF World Tour'):
        raise ValueError('Wrong edition or missing source revision')
    for extra in doc.xpath('//sup|//style'):
        extra.drop_tree()
    tables=doc.xpath('//table[contains(@class,"wikitable")]')
    tour=[t for t in tables if text(t).startswith("Tour Report Men's singles Women's singles")]
    if len(tour)!=1:
        raise ValueError('Missing independent champions table')
    confirmed=Counter(winners(tour[0]))
    out=[]
    for t in tables:
        if not text(t).startswith('Date Tournament Champions Runners-up'):
            continue
        rows=[r.xpath('./td') for r in t.xpath('.//tr')]
        day=None
        last_row=-1
        for i,cells in enumerate(rows):
            if len(cells)==4:
                day=closing(text(cells[0]),year)
                last_row=i+int(cells[0].get('rowspan',1))-1
            if not day or i>last_row or len(cells) not in (3,4) or cells[-3].get('rowspan')!='10' or i+3>=len(rows):
                continue
            event=cells[-3]
            header=text(event)
            if re.search(r'cancelled|postponed',header,re.I):
                continue
            level=re.search(r'Level: (Super \d+|World Tour Finals)\b',header)
            host=re.search(r'Host: (.+?) Venue:',header)
            links=[a for a in event.xpath('.//a[@href]') if text(a) in ('Draw','Report')]
            if len(links)!=1 or not level or level[1] not in LEVELS:
                continue
            key=article(links[0])
            if not key.startswith(str(year)+'_'):
                continue
            name=re.split(r'\s*\((?:Draw|Report)\)',header)[0].strip()
            if name=='HSBC BWF World Tour Finals':
                name='BWF World Tour Finals'
            country=host[1].split(',')[-1].strip() if host and ',' in host[1] else ''
            for offset,gender in [(0,'men'),(2,'women')]:
                pair,s=rows[i+offset][-2:],rows[i+offset+1]
                if len(pair)!=2 or len(s)!=1:
                    continue
                a,b=map(player,pair)
                games=scores(text(s[0]))
                if not a or not b or a[0]==b[0] or a[1].casefold()==b[1].casefold() or not games:
                    continue
                if confirmed[key,level[1],gender,a[0]]!=1:
                    continue
                out.append(dict(id='bwf-'+key+'-'+gender,date=day,time='',provider=PROVIDER,
                    league=name,level=level[1],country=country,round='F',season=str(year),kind='tournament',
                    gender=gender,discipline='singles',surface='',a=a[1],b=b[1],
                    ak='enwiki|badminton|'+gender+'|'+a[0],bk='enwiki|badminton|'+gender+'|'+b[0],
                    score=[2,len(games)-2],periods=games,home='unknown',quotes=[],dateBasis='eventEndLocal'))
    return revision[1].decode(),out


def build(cache,download=False):
    sources,rows=[],[]
    for year in YEARS:
        f=cache/f'{year}.html'
        if download:
            request=Request(f'{WIKI}/wiki/{year}_BWF_World_Tour',
                            headers={'User-Agent':'RallybookResearch/1.0 (historical sports results)'})
            with urlopen(request,timeout=30) as response:
                raw=response.read(6_000_001)
                if len(raw)>6_000_000:
                    raise ValueError('Oversize page')
            read(raw,year)
            cache.mkdir(parents=True,exist_ok=True)
            f.write_bytes(raw)
        rev,result=read(f.read_bytes(),year)
        if not result:
            raise ValueError(f'No verified finals for {year}')
        rows.extend(result)
        sources.append(dict(name=f'Wikipedia · {year} BWF World Tour',url=f'{WIKI}/w/index.php?oldid={rev}',
            note='Wikipedia contributors · CC BY-SA 4.0 · จัดรูปแบบใหม่เฉพาะรอบชิงชนะเลิศเดี่ยวที่ตรวจสอบได้ '
                 'ใช้วันสิ้นสุดรายการตามเวลาท้องถิ่น ไม่มีเวลาเริ่มแข่งหรือราคา '
                 'https://creativecommons.org/licenses/by-sa/4.0/'))
    ids=Counter(r['id'] for r in rows)
    pairs=Counter((r['date'],*sorted([r['ak'],r['bk']])) for r in rows)
    rows=[r for r in rows if ids[r['id']]==1 and pairs[(r['date'],*sorted([r['ak'],r['bk']]))]==1]
    return dict(schema=1,sport='badminton',generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
                sources=sources,rows=sorted(rows,key=lambda x:x['date'],reverse=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',required=True,type=Path)
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--output',type=Path,default=TARGET)
    args=parser.parse_args()
    data=build(args.cache,args.download)
    print(len(data['rows']),Counter(r['level'] for r in data['rows']))
    args.output.write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
