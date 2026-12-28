"""Additional, explicitly keyed national records. Reads local caches at release.
Country archive pages credit each RSSSF author. Wikipedia-derived data retain
the article URL and attribution under CC BY-SA 4.0. A finals-only table is
never turned into scored fixtures or a full season.
"""
import calendar, gzip, html, json, re, runpy, time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

HERE=Path(__file__).resolve().parent
fb=runpy.run_path(str(HERE/'archive-fb.py'))
vb=runpy.run_path(str(HERE/'archive-vb.py'))
TH=timezone(timedelta(hours=7))
PATH='data/season-gaps/bonus'
WIKI='Wikipedia contributors · CC BY-SA 4.0'
RSS={
 'arme':82,'azer':80,'bah':158,'benin':340,'bots':344,'burkf':338,'cambod':168,
 'kam':318,'zaire':324,'cuba':220,'domrep':216,'ecua':246,'egy':294,'ethi':328,'far':102,
 'fiji':281,'gha':306,'haiti':218,'hk':142,'iran':150,'ivo':322,'jam':212,'kosovo':90,
 'kyrg':180,'laos':172,'lito':72,'mali':336,'malt':100,'mong':178,'monteg':94,'maro':296,
 'moz':342,'nami':348,'panama':208,'rwan':330,'sene':320,'solom':285,'taji':182,
 'tahiti':291,'tanz':308,'oeg':312,'uae':148,'oez':152,'venez':253,'zimb':316}
COUNTRIES={**{k+'-wom':v for k,v in RSS.items()},'vanuatu':286,'png':282,'solom':284}
def text(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s))
def clean(s):
    return ' '.join(text(s).split())
def header(s):
    return re.split(r'\[edit\]|\[sửa\]',clean(s))[0].strip()
def rss_url(k,y):
    return f'https://www.rsssf.org/tables{k[0]}/{k}{y}.html'
def wiki(title,lang='en'):
    return 'https://'+lang+'.wikipedia.org/wiki/'+quote(title.replace(' ','_'),safe='(),')
def meta(ref,season,url,provider=WIKI):
    return dict(ref=ref,season=str(season),source=url,provider=provider)

def sections(k,raw):
    if raw.startswith((b'\xff\xfe',b'\xfe\xff')):s=raw.decode('utf16')
    else:
        try:s=raw.decode('utf8')
        except UnicodeError:s=raw.decode('cp1252','replace')
    title=re.search(r'(?si)<title>(.*?)</title>',s)
    author=re.search(r'(?i)Authors?:\s*([^<\n]+)',s)
    if not title or not author:return
    title=clean(title[1])
    if ('-wom' in k)!=('women' in title.lower()):return
    season=re.search(r'20\d\d(?:/\d\d)?',title)
    if not season:return
    # Take the first league section only. Stop before other tiers and cups.
    if '<h4' in s.lower():
        parts=re.split('(?i)<h4[^>]*>',s)[1:]
        if k=='vanuatu':parts=[p for p in parts if 'pvfapremier' in p[:90]]
        if k=='bots-wom':parts=[p for p in parts if 'Top 4 Tournament' in p[:110]]
        if not parts:return
        body=re.split(r'(?i)<hr\b',parts[0])[0]
    elif k in ('vanuatu','bots-wom'):return
    else:
        body=re.split(r'(?i)<pre\b[^>]*>',s,maxsplit=1)[-1]
        body=re.split(r'(?i)</pre>|<hr\b',body)[0]
    body=text(body).replace('\r','')
    # Some years' national histories record only a cup or a regional tier.
    check={
        'nami-wom':'Women Super League','lito-wom':'A Lyga','zimb-wom':'Zimbabwe Women',
        'zaire-wom':'Championnat National','laos-wom':'Lao Women League','iran-wom':'Kowsar',
        'gha-wom':"Women's League|Women's Premier League",'benin-wom':'Championnat Féminin',
        'arme-wom':'Premier Division','ethi-wom':"Premier League",'tahiti-wom':'Division 1',
        'panama-wom':'Liga de Fútbol Femenino','cambod-wom':"Women's Football Championship|Women's League",
        'moz-wom':'Campeonato Nacional','tanz-wom':'Women','sene-wom':'de D1',
        'rwan-wom':'First Division','uae-wom':'Championship',
    }
    if k in check and not re.search(check[k],body[:110],re.I):return
    end={'arme-wom':r'^First (?:Division|League)','sene-wom':'de D2','oeg-wom':'Elite League',
         'nami-wom':'Swakopmund Women','moz-wom':'Regional stage','panama-wom':'Liga Indígena',
         'tanz-wom':'First Division|Regional|Daraja','zimb-wom':'Division One|Indlovukazi|First Division|Super Premium',
         'ivo-wom':'Bouaké','benin-wom':'Division 2|Elite Cup'}
    lines=[]
    for line in body.splitlines():
        t=line.strip()
        if k in end and re.search(end[k],t,re.I):break
        if re.search(r'(?i)^(?:.{0,50}(?:\bCup\b|Coupe |Division [23]|Ligue 2|\bTrophy\b)|Promotion/Relegation|Regional League|Second Division|Heart Cup|Super Copa|Liga 2|Women.s IDC|U-?1[579]|Supercup|Top Four Cup)',t):break
        lines.append(t)
    if not lines:return
    if k=='moz-wom' and 'Campeonato Nacional' not in body[:230]:return
    if k=='png' and 'Premier Soccer League' not in body[:200]:return
    if k=='solom' and 'S-League' not in body[:200]:return
    if k=='hk-wom' and 'First Division' not in body[:130]:return
    if k=='kam-wom' and 'Super League' not in body[:180]:return
    if k=='oeg-wom' and 'Super League' not in body[:180]:return
    if k=='vanuatu' and 'PVFA' not in body[:100]:return
    tag=season[0]
    if k=='vanuatu':
        # The domestic season can differ from the country-year index.
        m=re.search(r'PVFA Lik - Premia Divisen (20\d\d(?:/\d\d)?)',' '.join(lines)[:120])
        if not m:return
        tag=m[1]
    return tag,'RSSSF · '+clean(author[1]),lines

def tables(lines):
    # Preserve the published rank order. Never infer goals from goal difference.
    group='';rows=[];label=''
    def flush():
        if len(rows)<3 or len({r[1] for r in rows})!=len(rows):return
        if any(i!=r[0] or r[2]!=sum(r[3:6]) or not r[2] for i,r in enumerate(rows,1)):return
        if sum(r[3] for r in rows)!=sum(r[5] for r in rows) or sum(r[4] for r in rows)%2:return
        if all(r[6]!=None for r in rows) and sum(r[6] for r in rows)!=sum(r[7] for r in rows):return
        yield dict(title=' · '.join(v for v in [label,group] if v),rows=rows)
    for t in lines+['']:
        if re.fullmatch('[ .+-]+',t):continue
        m=re.match(r'(\d+)\.\s*(.*?)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(?:(\d+)\s*[-:]\s*(\d+)|[+−-]\s*\d+)\s+(-?\d+)\b',t)
        if label and m:
            row=[int(m[1]),m[2],*[int(x) if x else None for x in m.groups()[2:]],None]
            rows.append(row)
        else:
            if rows:
                yield from flush()
                rows=[];group=''
            if re.match(r'(?i)^(?:Final Tables?|Table \(after .{1,26}\)|Final Standing[s]?)\s*:',t):label=t.rstrip(':')
            elif re.match(r'^(?:Group |Poule |Conferencia |Zona |Northern Zone|Southern Zone|Zona |Zone |Série )',t):group=t
            elif t and not re.match(r'^(?:NB:|\[)',t):label=''
def rss(k,y,raw,today):
    part=sections(k,raw)
    if not part:return [],[]
    season,provider,lines=part
    if int(season[:4])+(1 if '/' in season else 0)!=y:return [],[]
    common=meta(f'FB{COUNTRIES[k]:04d}',season,rss_url(k,y),provider)
    gs=[];groups=list(tables(lines))
    current=None;stage=''
    for line in lines:
        if re.fullmatch(r'Round \d+(?: [A-Z])?|Semifinals?|Quarterfinals?|Final|Championship Final|Playoff Stage|Group Stage',line):stage=line
        m=re.fullmatch(r'(?:(Round \d+|Final|Semifinals?|First Legs?|Second Legs?|Quarterfinals?)\s+)?\[([A-Z][a-z]{2}) (\d\d?)(?:, (20\d\d))?\]',line)
        if m:
            current=None
            if m[1]:stage=m[1]
            try:
                month=list(calendar.month_abbr).index(m[2])
                year=int(m[4]) if m[4] else y-int('/' in season and month>=8)
                if month==7 and '/' in season and not m[4]:continue
                if int(season[:4])<=year<=y:current=date(year,month,int(m[3]))
            except ValueError:pass
            continue
        game=re.fullmatch(r'([^][<>]{2,65}?)\s+(\d{1,2})-(\d{1,2})\s+([^][<>]{2,65}?)(?:\s+\[aet\])?',line)
        if not game:
            if not line or not re.search(r'\s(?:\d+-\d+|ppd|abd|awd)\s',line):current=None
            continue
        if not current or current>=today:continue
        a,x,bscore,b=game.groups()
        a,b=(re.sub(r'\s+\*+$','',name) for name in (a,b))
        if any(not any(c.isalpha() for c in name) or re.match(r'^\d+\.',name) or re.search(r'  +\d| \d+-\d+|;\s*| vs ',name) for name in [a,b]) or a==b:continue
        gs.append(dict(common,date=str(current),stage=stage,a=a,b=b,x=int(x),y=int(bscore)))
    return gs,[dict(common,groups=groups)] if groups else []


# Keep verified identity by country, gender and level. Keys with year ranges
# label the actual competition editions, never an adjacent cup or reserve draw.
ANNUAL={
 'p0':('FB0358','Segunda Federación'),
 'p1':('FB0265','Football West season'),
 'p6':('FB0275',"New Zealand Women's National League"),
 'p7':('VB0168',"NCAA men's volleyball tournament"),
 'p10':('VB0177',"U Sports Men's Volleyball Championship"),
 'p11':('VB0178',"U Sports Women's Volleyball Championship"),
}
def annual_page(key,y):
    if key=='vi':
        title='Giải bóng chuyền vô địch quốc gia Việt Nam '+str(y)
        return title,wiki(title,'vi')
    if key=='ncaa':
        title=f'NCAA Season {y} volleyball tournaments'
        return title,wiki(title)
    title=str(y)+(f'–{(y+1)%100:02d}' if key=='p0' else '')+' '+ANNUAL[key][1]
    return title,wiki(title)
def tidy(raw):
    return re.sub(r'(?is)<(style|sup|script)\b[^>]*>.*?</\1>','',raw.decode('utf8'))
def cells(tr):
    return [clean(x) for x in re.findall(r'(?s)<t[dh]\b[^>]*>(.*?)</t[dh]>',tr)]
def rows_of(body):
    heads={}
    for tag,b in re.findall(r'(?s)<(tr|h[2-5])\b[^>]*>(.*?)</\1>',body):
        if tag!='tr':
            heads={k:v for k,v in heads.items() if k<tag}
            heads[tag]=header(b)
        else:
            row=cells(b)
            if row and heads:yield heads,row
def annual(key,y,raw,today):
    title,url=annual_page(key,y)
    body=tidy(raw)
    name=clean(re.search('<title>(.*?)</title>',body)[1])
    if not name.startswith(title+' '):return [],[]
    gs=[];ts=[]
    if key in ('p0','p1','p6'):
        common=meta(ANNUAL[key][0],title.split(' ')[0].replace('–','/'),url)
        groups=[]
        for g in fb['wikigroups'](body):
            if key=='p0' and g['title']=='League table':g['title']='League table · '+g['rows'][0][1]
            elif key=='p1' and 'NPL Women' in g['title']:pass
            elif key=='p6' and 'NRFL Premiership table' in g['title']:pass
            else:continue
            groups.append(g)
        if groups:ts.append(dict(common,groups=groups))
        if key=='p0':gs=list(fb['games'](body,358,common['season'],url,today))
        return gs,ts
    current=None;stage='';tables_by_key={}
    for heads,c in rows_of(body):
        part=heads.get('h2','')
        section=' · '.join(heads.values())
        if key=='vi':
            sex=re.findall(r'\b(Nam|Nữ)\b',section)
            if not sex or len(set(sex))!=1:continue
            cup='Cúp Hùng Vương' in section
            ref=('VB0399' if sex[0]=='Nam' else 'VB0400') if cup else ('VB0111' if sex[0]=='Nam' else 'VB0112')
            common=meta(ref,y,url)
            if len(c)==11 and c[0].isdigit() and all(x.isdigit() for x in c[2:7]):
                w,l,pts,sw,sl=map(int,c[2:7])
                if w+l and sw>=w*3 and sl>=l*3 and vb['valid_name'](c[1]):
                    tables_by_key.setdefault((ref,str(y),section),[]).append([int(c[0]),c[1],w+l,w,None,l,sw,sl,pts,None])
            day=re.fullmatch(r'(\d{1,2}) tháng (\d{1,2})',c[0])
            if not day or not 1<=int(day[2])<=12:continue
            rec=vb['fixture']([day[1]+' '+calendar.month_abbr[int(day[2])],*c[1:]],111,str(y),420)
            if rec:gs.append(dict(rec,**common,stage=section))
        elif key=='p7':
            if not re.search('schedule and results',part,re.I):continue
            if len(c)==1:
                current=None
                m=re.search(r'([A-Z][a-z]+ \d{1,2})$',c[0])
                if not m:continue
                try:current=datetime.strptime(m[1]+f' {y}','%B %d %Y').date()
                except ValueError:continue
                stage=c[0].split('–')[0].strip()
            if not current or current>=today or len(c)<4:continue
            names=re.split(r'\s+vs\.\s*',c[2])
            score=vb['line'](c[3].split('(')[0].strip())
            if len(names)==2 and score and max(score)==3 and min(score)<3:
                gs.append(dict(meta('VB0168',y,url),date=str(current),stage=stage,a=names[0],b=names[1],x=score[0],y=score[1]))
        else:
            if key=='ncaa':
                if part not in ("Men's tournament","Women's tournament"):continue
                ref='VB0123' if part.startswith("Men") else 'VB0124'
                season='NCAA Season '+str(y)
                if section.endswith('Team standings') and len(c)>=8 and c[0].isdigit() and all(v.isdigit() for v in c[2:8]):
                    p,w,l,pts,sw,sl=map(int,c[2:8])
                    if p==w+l and p and sw>=3*w and sl>=3*l:
                        tables_by_key.setdefault((ref,season,section),[]).append([int(c[0]),re.sub(r'\s*\([CQ]\)$','',c[1]),p,w,None,l,sw,sl,pts,None])
            else:ref=ANNUAL[key][0];season=str(y)
            if len(c)!=5:continue
            d=re.search(r'\b(20\d\d-\d\d-\d\d)\b',c[0])
            score=vb['line'](c[2])
            if not d or not score or max(score)!=3 or min(score)>2:continue
            day=date.fromisoformat(d[1])
            if day>=today or (key!='ncaa' and day.year!=y):continue
            a,b=[re.sub(r'^\(\d\)\s*','',v) for v in (c[1],c[3])]
            if not all(map(vb['valid_name'],(a,b))):continue
            gs.append(dict(meta(ref,season,url),date=d[1],stage=section,a=a,b=b,x=score[0],y=score[1]))
    for (ref,s,title),rs in tables_by_key.items():
        if len(rs)<3 or len(set(r[1] for r in rs))!=len(rs) or any(r[0]!=i for i,r in enumerate(rs,1)):continue
        if sum(r[3] for r in rs)!=sum(r[5] for r in rs) or sum(r[6] for r in rs)!=sum(r[7] for r in rs):continue
        ts.append(dict(meta(ref,s,url),groups=[dict(title=title,rows=rs)]))
    return gs,ts

# Only tables explicitly identifying champions and runners-up. No reconstruction
# of matches, full league standings, scores or dates from playoff series.
PODIUM={
 'BB0191':"Angolan Women's Basketball League",
 'BB0210':'Algerian Basketball Championship',
 'VB0175':"NAIA men's volleyball championship",
 'VB0176':"NAIA women's volleyball championship",
 'BB0130':'Thailand Basketball League',
 'BB0126':'Women\'s National Basketball League (Philippines)',
 'BB0140':'The League (Mongolia)',
 'BB0142':'Indian National Basketball League',
 'BB0156':'Kuwaiti Division I Basketball League',
 'BB0162':'Syrian Basketball League',
 'BB0188':'Egyptian Basketball Super League',
 'BB0190':'Angolan Basketball League',
 'BB0196':'Rwanda Basketball League',
 'BB0198':'Nigerian Premier League (basketball)',
 'BB0200':'Nationale 1 (Senegal)',
 'BB0202':'Basketball National League',
 'BB0206':'National Basketball League (Uganda)',
 'BB0208':'Mozambican Basketball League',
 'BB0212':'Libyan Division I Basketball League',
 'BB0026':'Liga Femenina de Básquetbol',
 'BB0250':'European Women\'s Basketball League',
 'VB0183':'Liga de Voleibol Superior Masculino',
 'VB0184':'Liga de Voleibol Superior Femenino',
 'VB0173':"NCAA Division III men's volleyball tournament",
 'VB0307':'BVA Cup','VB0414':"Girls' U16 European Volleyball Championship",
}
def medals(ref,raw,today):
    body=tidy(raw)
    section=''
    out=[]
    for tag,b in re.findall(r'(?s)<(table|h[2-5])\b[^>]*>(.*?)</\1>',body):
        if tag!='table':section=header(b);continue
        rs=[cells(tr) for tr in re.findall(r'(?s)<tr\b[^>]*>(.*?)</tr>',b)]
        if ref in ('VB0175','VB0176') and len(rs)>2 and rs[2][:3]==['Champion','Games','Runner-up']:rs=rs[1:]
        if not rs or not rs[0] or rs[0][0] not in ('Season','Year'):continue
        cols=rs[0]
        pick=ref
        if ref=='BB0130':
            if not section.startswith('Tier-1:') or cols[2:4]!=['Champions','Runners-up']:continue
            a,c=1,2
        elif ref in ('VB0175','VB0176'):
            if len(rs)<2 or rs[1][:3]!=['Champion','Games','Runner-up']:continue
            a,c=1,3
        elif ref in ('BB0191','BB0210'):
            if 'Champion' not in cols or 'Runner-up' not in cols or 'Champion Coach' not in cols:continue
            a,c=cols.index('Champion'),-2
        elif ref=='BB0250':
            if len(rs)<2 or rs[1][:3]!=['Winner','Score','Runner-up']:continue
            a,c=1,3
        elif ref=='VB0414':
            if len(rs)<2 or rs[1][:3]!=['Champions','Score','Runners-up']:continue
            a,c=2,4
        else:
            if ref=='VB0183' and section!='League champions':continue
            if ref=='VB0307':
                if section not in ('Winners (men)','Winners (women)'):continue
                if section.endswith('(women)'):pick='VB0308'
            if ref=='BB0206' and section!='Past champions':continue
            if len(cols)<3 or cols[1].lower() not in ('champion','champions','winners','winner','national champion'):continue
            a=1
            c=next((j for j in (2,3) if j<len(cols) and cols[j].lower() in ('runner-up','runners-up','finalist')),None)
            if not c:continue
        for row in rs[1:]:
            if not row:continue
            if ref=='BB0130' and row[0]=='BTL':break
            m=re.fullmatch(r'((?:19|20)\d{2})(?:[–-](\d\d))?(?:\s*Details)?',row[0])
            if not m or (ref not in ('VB0175','VB0176') and len(row)<=max(c,a)):continue
            if ref in ('BB0191','BB0210') and len(row)<a+4:continue
            if ref in ('VB0175','VB0176'):
                score=next((i for i,v in enumerate(row) if re.match('3[–-][012]',v)),None)
                if not score or score<2 or score+1>=len(row):continue
                a,c=score-1,score+1
            y=int(m[1])
            if y+(1 if m[2] else 0)>today.year:continue
            if m[2] and int(m[2])!=(y+1)%100:continue
            if ref=='BB0130' and not 2015<=y<=2024:continue
            if ref=='VB0414' and y<2025:continue
            if ref in ('BB0202','BB0198') and y<2013:continue
            if ref=='VB0173' and not re.fullmatch(r'3[–-][012]',row[2]):continue
            ab=[re.sub(r'\s*\(\d+(?:[–-]\d+)?\)$','',row[j]).strip() for j in (a,c)]
            if len(set(ab))!=2 or any(not vb['valid_name'](name) or re.search(r'(?i)COVID|not held|cancel|unknown|suspend|not played|vacated|no final|postpon|not awarded',name) for name in ab):continue
            season=m[1]+('/'+m[2] if m[2] else '')
            podium=[[i,name,*([None]*8)] for i,name in enumerate(ab,1)]
            out.append(dict(meta(pick,season,wiki(PODIUM[ref])),partial='podium',
                groups=[dict(title='เฉพาะแชมป์และรองแชมป์ · ไม่มีตารางคะแนนครบทุกทีม',rows=podium)]))
    return [],out


def merge(games,tables_in,new_games,new_tables):
    """Keep all verified seasons, rejecting conflicting scores from a feed."""
    def fixture(r):
        return (r['ref'],r['date'],*sorted((r['a'].casefold(),r['b'].casefold())))
    gs={fixture(r):r for r in games}
    candidates={}
    for g in new_games:
        k=fixture(g)
        if not all(vb['valid_name'](g[i]) for i in ('a','b')) or k[2]==k[3]:continue
        if k in candidates and candidates[k]!=g:
            candidates[k]=None
        else:candidates[k]=g
    for key,r in candidates.items():
        if not r:continue
        if key in gs and (gs[key]['source']!=r['source'] or gs[key]['season']!=r['season']):continue
        gs[key]=r
    ts={(v['ref'],v['season']):dict(v,groups=list(v['groups'])) for v in tables_in}
    for t in new_tables:
        k=(t['ref'],t['season'])
        if k not in ts:ts[k]=dict(t,groups=[])
        if ts[k]['source']!=t['source']:continue
        for g in t['groups']:
            if g in ts[k]['groups']:continue
            if t.get('partial') and ts[k]['groups']:continue
            # Several stages in one edition can share the title “Final Table”.
            # Refresh only an unambiguous group with the same members.
            def identity(group):
                return group['title'],frozenset(row[1] for row in group['rows'])
            matches=[i for i,v in enumerate(ts[k]['groups']) if identity(g)==identity(v)]
            if len(matches)==1:ts[k]['groups'][matches[0]]=g
            elif not matches:ts[k]['groups'].append(g)
    return [gs[k] for k in sorted(gs)],[ts[k] for k in sorted(ts)]

def pack(rows):
    return gzip.compress(json.dumps(rows,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8'),mtime=0)
def save(read_committed,results,standings):
    out={}
    for c in ('FB','BB','VB'):
        paths=[PATH+'-'+kind+'-'+c+'.json.gz' for kind in ('games','tables')]
        def old(path):
            try:raw=read_committed(path)
            except (KeyError,FileNotFoundError):return []
            return json.loads(gzip.decompress(raw)) if raw else []
        before=list(map(old,paths))
        after=merge(*before,*[[r for r in items if r['ref'].startswith(c)] for items in (results,standings)])
        for path,prior,data in zip(paths,before,after):
            if prior!=data:out[path]=pack(data)
    return out

def collect(url):
    request=Request(url,headers={'User-Agent':'Rallybook/1.0 (+https://rallybook-sports.pirat038038.workers.dev/)'})
    with urlopen(request,timeout=7) as f:
        dst=urlsplit(f.geturl())
        if dst.scheme!='https' or dst.netloc!=urlsplit(url).netloc:raise ValueError('unexpected redirect')
        raw=f.read(5_000_001)
        if len(raw)>5_000_000:raise ValueError('unexpected size')
        return raw

def refresh(read_committed):
    """Daily rotation. Bound traffic and retain snapshots on any source error."""
    now=int(time.time())
    today=datetime.now(TH).date()
    state=PATH+'-state.json'
    try:s=json.loads(read_committed(state) or b'{}')
    except (KeyError,FileNotFoundError):s={}
    if s.get('next',0)>now:return {}
    turn=s.get('turn',0)
    countries=sorted(COUNTRIES)
    pages=[]
    for j in range(3):
        idx=3*turn+j
        k=countries[idx%len(countries)]
        y=today.year-((idx//len(countries))%5)
        pages.append((rss_url(k,y),rss,[k,y]))
    year=today.year
    k=(*ANNUAL,'vi','ncaa')[turn%(len(ANNUAL)+2)]
    y=year-(turn//(len(ANNUAL)+2))%3
    if k=='ncaa':y-=1925
    pages.append((annual_page(k,y)[1],annual,[k,y]))
    ref=sorted(PODIUM)[turn%len(PODIUM)]
    pages.append((wiki(PODIUM[ref]),medals,[ref]))
    gs=[];ts=[];blocked=set()
    for url,parse,args in pages:
        host=urlsplit(url).hostname
        if host in blocked:continue
        try:
            raw=collect(url)
            games,boards=parse(*args,raw,today)
            gs.extend(games);ts.extend(boards)
        except Exception as exc:
            if getattr(exc,'code',None) in (401,403,429):blocked.add(host)
            print('archive-bonus',host,type(exc).__name__)
        time.sleep(.4)
    out=save(read_committed,gs,ts)
    out[state]=json.dumps(dict(next=now+86400,turn=turn+1)).encode()
    return out
