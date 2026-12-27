"""Free football result / standings imports. No network during static builds.

The scheduled refresh reads source fixture dates, never reconstructs results
from league tables. Only a declared local UTC offset permits a kickoff clock.
Historical date-only sources remain on the published calendar day.
"""
from datetime import datetime, date, timezone, timedelta
from html import unescape
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen
import csv, gzip, io, json, re

GAMES = 'data/season-gaps/new-FB.json.gz'
TABLES = 'data/season-gaps/tables-FB.json.gz'
TH = timezone(timedelta(hours=7))
MEN = 'https://raw.githubusercontent.com/martj42/international_results/master/results.csv'
WOMEN = 'https://raw.githubusercontent.com/martj42/womens-international-results/master/results.csv'
INTERNATIONAL = {
    MEN: {'FIFA World Cup qualification':503,'EAFF Championship':528,
          'Southeast Asian Games':524,'Oceania Nations Cup':520},
    WOMEN: {'Southeast Asian Games':525,'EAFF Championship':529,'EAFF East Asian Cup':529,
            'EAFF E-1 Championship':529,'OFC Championship':521,'OFC Nations Cup':521},
}
WIKI = {
    'Thai_League_3_National_Championship':124, 'OFC_Champions_League':441,
    "OFC_Women's_Champions_League":442,'OFC_Pro_League':292, 'Liga_1_Putri':129,
    "Indian_Women's_League_2":140, "Women's_Premier_League_(Singapore)":134,
    "PFF_Women's_League":136, "Saudi_Women's_First_Division_League":119,
    "SAFF_Women's_Cup":486, 'USL_W_League_season':190, 'NWFL_Premiership':304,
    "ANFA_Women's_League":176, "Martyr's_Memorial_A-Division_League":175,
    'Namibia_Premiership':347, "Albanian_Women's_National_Championship":88,
    'Frauen-Regionalliga':362, 'Serie_C_(women)':366, 'Division_3_Féminine':370,
    "Bangladesh_Women's_Football_League":174, "Kowsar_Women_Football_League":150,
    "Kenya_Women's_Premier_League":310,"Uganda_Women's_Super_League":312,
    "Womens_National_League_(Singapore)":134, 'Solomon_Islands_S-League':284,
    'Football_NSW_season':259,'Football_South_Australia_season':263,
    'Papua_New_Guinea_National_Soccer_League':282,
}
RSS = {'bulg':52,'cyp':60,'geor':76,'bih':86,'alba':88,'mold':96,'lux':98,'myan':170,'bang':174,'jord':156,'leb':164,'malay':132,'kenya':310,'zamb':314,'tahiti':290}
def ref(n):
    return f'FB{n:04d}'


def international(url, raw, today):
    for m in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        tag=m['tournament']
        n=INTERNATIONAL[url].get(tag)
        if not n or not m['home_score'].isdigit() or not m['away_score'].isdigit():
            continue
        when=date.fromisoformat(m['date'])
        if when>today:
            continue
        yield dict(ref=ref(n), season=str(when.year),basis='year',date=when.isoformat(),
                   a=m['home_team'],b=m['away_team'],x=int(m['home_score']),y=int(m['away_score']),
                   stage=tag,provider='martj42 · International football results',source=url)


def text(s):
    s=re.sub(r'(?is)<sup\b[^>]*>.*?</sup>', '', s)
    return ' '.join(unescape(re.sub('<[^>]+>', '', s)).split())


def heading(s):
    matches=re.findall(r'(?s)<h[2-6]\b[^>]*>(.*?)</h[2-6]>',s)
    return text(matches[-1]).replace('[edit]','').strip() if matches else ''


def games(s, n, season, url, today):
    for mark in re.finditer(r'class="footballbox(?: [^"]*)?"',s):
        # First row alone carries the score; penalties are a different row.
        start=mark.end()
        block=s[start:start+10000].split('</tr>',1)[0]
        def field(c):
            v=re.search(r'(?s)<(th|td|div) class="'+c+r'"[^>]*>(.*?)</\1>',block)
            return text(v[2]) if v else ''
        day=re.search(r'>(20\d\d-\d\d-\d\d)<',block)
        if day:
            local=day[1]
        else:
            local=None
            for fmt in ('%d %B %Y','%B %d, %Y'):
                try:local=datetime.strptime(field('fdate'),fmt).date().isoformat()
                except ValueError:pass
        result=re.fullmatch(r'(\d+)\s*[-–−]\s*(\d+)(?:\s*\(a\.e\.t\.\))?',field('fscore'))
        a,b=field('fhome'),field('faway')
        if not local or not result or not a or not b or a==b or len(a)>100 or len(b)>100:
            continue
        if not int(season[:4])<=int(local[:4])<=int(season[:4])+1:
            continue
        out=dict(ref=ref(n),season=season,date=local,a=a,b=b,x=int(result[1]),y=int(result[2]),
                 stage=field('frnd') or heading(s[:mark.start()]),provider='Wikipedia · contributors',source=url)
        if n==124:
            out['stage']='National Championship · '+out['stage']
        t=re.search(r'\b(\d\d?):(\d\d)\s*\(?UTC\s*([+−-])(\d{1,2})(?::(\d{2}))?',field('ftime'))
        if t:
            delta=timedelta(hours=int(t[4]),minutes=int(t[5] or 0))*(1 if t[3]=='+' else -1)
            d=datetime.fromisoformat(local).replace(hour=int(t[1]),minute=int(t[2]),tzinfo=timezone(delta))
            out.update(date=str(d.astimezone(TH).date()),start=d.astimezone(timezone.utc).isoformat())
        if out['date']<=today.isoformat():
            yield out


def checked(rows):
    if len(rows)<2 or len(set(r[1] for r in rows))!=len(rows):
        return False
    for i,(rank,team,p,w,d,l,gf,ga,pts,rate) in enumerate(rows,1):
        if rank!=i or not team or p!=w+d+l or not p or max(gf,ga)>1000:
            return False
    return True


def group(title, rows):
    return dict(title=title,rows=rows)


def wikigroups(s):
    for match in re.finditer(r'(?s)<table\b[^>]*>(.*?)</table>',s):
        raw=match[1]
        if not re.search(r'Pts|Points',raw[:4200],re.I):
            continue
        headings=[]
        rows=[]
        title=heading(s[:match.start()])
        for tr in re.findall(r'(?s)<tr\b[^>]*>(.*?)</tr>',raw):
            vals=[text(x) for x in re.findall(r'(?s)<t[dh]\b[^>]*>(.*?)</t[dh]>',tr)]
            if not headings:
                if len(vals)>=10 and vals[0]=='Pos' and vals[1].startswith('Team') and vals[3:8]==['W','D','L','GF','GA'] and vals[9]=='Pts':
                    headings=vals
                continue
            if len(vals)<10 or not vals[0].isdigit():continue
            name=re.sub(r'\s+\([CPQRDEOT]{1,3}\)$','',vals[1])
            try:
                line=[int(vals[0]),name,*[int(vals[i]) for i in (2,3,4,5,6,7,9)],None]
            except ValueError:
                rows=[]
                break
            rows.append(line)
        if checked(rows):
            yield group(title or 'Standings',rows)


def clean_wiki(title):
    return 'https://en.wikipedia.org/wiki/'+quote(title,safe="()'")


def wiki(title, raw, today):
    label,name=title.split('_',1)
    if re.fullmatch(r'OFC_Champions_League_(?:group|knockout|qualifying)_stage', name):
        name='OFC_Champions_League'
    region=re.fullmatch(r'Thai_League_3_([A-Za-z_]+)_Region',name)
    n=124 if region else WIKI.get(name)
    if not n:return [],[]
    s=raw.decode('utf-8')
    season=label.replace('–','/')
    url=clean_wiki(title)
    if name=='Football_NSW_season':
        s=s.partition("National Premier Leagues NSW Women's</h")[2]
    if name=='Football_South_Australia_season':
        s=s.partition("Women's National Premier Leagues South Australia</h")[2].partition("Women's State League South Australia</h")[0]
    if name=='NWFL_Premiership':
        # In 2025/26 the second division and lower-level playoff matches
        # share this page. Only the verified premiership tables are used.
        s=s.split('id="NWFL_Championship"')[0]
    groups=list(wikigroups(s))
    if region:
        groups=groups[:1]
        if groups:groups[0]['title']=region[1].replace('_',' ')+' Region'
    if name=='OFC_Pro_League':
        for block in groups:
            if block['rows'][0][1] in s:
                block['title']='Play-off group · '+block['rows'][0][1]
    if any(g['title'].lower()=='table' for g in groups):
        for ix,g in enumerate(groups):
            if g['title'].lower()=='table':
                g['title']='Group · '+g['rows'][0][1]
    results=[] if name=='NWFL_Premiership' else list(games(s,n,season,url,today))
    return results,[(n,season,groups)] if groups else []


def rss_groups(s):
    s=unescape(re.sub(r'<[^>]+>','',s)).replace('\r','')
    for part in re.split(r'(?im)^\s*Final Table[s]?:[ \t]*\n',s)[1:]:
        rows=[]
        for line in part.splitlines():
            if not line.strip() or re.fullmatch('[ .-]+',line):
                if rows and not line.strip():break
                continue
            m=re.match(r'^\s*(\d+)[.]\s*(.*?)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*[-:]\s*(\d+)\s+(-?\d+)\b',line)
            if not m:
                if re.match(r'^\s*\d+\.',line):rows=[]
                break
            rows.append([int(m[1]),m[2],*map(int,m.groups()[2:]),None])
        if checked(rows):
            yield rows


def rss(name,raw):
    try:s=raw.decode('utf-8')
    except UnicodeError:s=raw.decode('cp1252')
    title=text(re.search(r'(?is)<title>(.*?)</title>',s)[1])
    season=re.search(r'20\d\d(?:/\d\d)?',title)
    if not season:return
    season=season[0]
    def emit(n,t,part):
        rows=next(rss_groups(part),None)
        if rows:yield n,season,[group(t,rows)]
    if name.startswith('thai-wom'):
        for n,t in ((121,"Thai Women's League"),(123,"Thai Women's League 2")):
            if t+'</b>' in s:
                yield from emit(n,t,s.split(t+'</b>',1)[1].split('<b>')[0])
    elif re.fullmatch(r'nz20\d\d',name):
        for n,t in ((274,'Northern'),(276,'Central'),(278,'Southern')):
            key=t+' League</a></u>'
            if key in s:
                yield from emit(n,t+' League',s.split(key,1)[1].split('<u>')[0])
    else:
        n=RSS.get(name.split('-')[0])
        if n:
            yield from emit(n,'Final table',re.split('(?i)<h4>',s)[1].split('<hr>')[0] if '<h4>' in s and name.split('-')[0] in ('zamb','kenya') else s)


# Only first-tier sections in these dated pages. Never parse cups or adjacent divisions.
SECTIONS={'nepal2023':(175,'A Division League'), 'haiti2024':(217,'Championnat Spécial Division 1'),
 'cuba2024':(219,'Campeonato Nacional de Liga'), 'bol-wom2024':(251,'Liga Nacional'),
 'newcal2024':(288,'Super Ligue'), 'kenya-wom2024':(310,"FKF Women's Premier League"),
 'zamb-wom2024':(314,'FAZ Super Division Women'),'nig-wom2024':(304,'NWFL Premiership'),
 'tahiti2024':(290,'Division 1')}


def rss_games(name,raw,url,today):
    if name not in SECTIONS:return
    n,heading_text=SECTIONS[name]
    src=raw.decode('cp1252')
    if '<h4>' not in src:return
    body=unescape(re.sub('<[^>]+>', '', re.split('(?i)<hr>',src.split('<h4>',1)[1])[0]))
    if heading_text not in body[:120]:return
    season=re.search(r'20\d\d(?:/\d\d)?',text(re.search('(?i)<title>(.*?)</title>',src)[1]))[0]
    current=None
    for line in body.splitlines():
        if 'Promotion/Relegation Playoff' in line:break
        line=line.strip()
        clock=re.fullmatch(r'(?:Round \d+ )?\[([A-Z][a-z]{2}) (\d{1,2})\]',line)
        if clock:
            month=datetime.strptime(clock[1],'%b').month
            year=int(season[:4])+int('/' in season and month<=6)
            current=date(year,month,int(clock[2]))
            continue
        score=re.fullmatch(r'([^\[\]]+?)\s+(\d{1,2})-(\d{1,2})\s+([^\[\]]+)',line)
        if not score:
            if not line or line.startswith('[') or not re.search(r'\s[\d-]+-\d+\s',line):
                current=None
            continue
        if not current or current>today:continue
        a,x,y,b=score.groups()
        if len(a)>65 or len(b)>65 or a==b:continue
        yield dict(ref=ref(n),season=season,date=str(current),a=a.strip(),b=b.strip(),x=int(x),y=int(y),
                   provider=rss_credit(raw),source=url)


def rss_credit(raw):
    m=re.search(r'(?i)Authors?:\s*([^<\n]+)',raw.decode('cp1252'))
    return 'RSSSF'+(' · '+text(m[1]) if m else '')


def parse(url,raw,now):
    today=now.astimezone(TH).date()
    if url in INTERNATIONAL:return list(international(url,raw,today)),[]
    page=unquote(url.split('/')[-1])
    if url.startswith('https://www.rsssf.org/'):
        key=page.removesuffix('.html')
        games_out=list(rss_games(key,raw,url,today))
        info=list(rss(key,raw))
        who=rss_credit(raw)
    elif url.startswith('https://en.wikipedia.org/wiki/'):
        games_out,info=wiki(page,raw,today)
        who='Wikipedia · contributors'
    else:
        raise ValueError('unexpected source')
    tables=[dict(ref=ref(n),season=season,provider=who,source=url,checkedAt=now.isoformat(),groups=groups)
            for n,season,groups in info if groups]
    return games_out,tables


def merge(old_games, old_tables, games_in, tables_in):
    def key(m):
        return (m['ref'],m['date'],*sorted([m['a'].casefold(),m['b'].casefold()]))
    gs={key(m):m for m in old_games}
    for m in games_in:
        gs.setdefault(key(m),m)
    ts={(t['ref'],t['season']):t for t in old_tables}
    for t in tables_in:
        k=t['ref'],t['season']
        if k==('FB0304','2025/26'):
            t['groups']=t['groups'][:2]
        if k[0]=='FB0304' and not any(g['title']=='Championship round' for g in t['groups']):
            continue
        if k not in ts:
            ts[k]=t
            continue
        old=ts[k]
        if old['source']==t['source']:
            if old['groups']!=t['groups'] and len(t['groups'])>=len(old['groups']):
                ts[k]=t
        elif k[0]=='FB0124':
            by_title={g['title']:g for g in old['groups']}
            for g in t['groups']:
                g['source']=t['source']
                by_title[g['title']]=g
            old['groups']=list(by_title.values())
    return [gs[k] for k in sorted(gs)],[ts[k] for k in sorted(ts)]


def pack(data):
    return gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=6,mtime=0)


def refresh(read_committed):
    """Weekly archive delta. Partial source failure retains all past scores."""
    now=datetime.now(timezone.utc)
    prior={f:read_committed(f) for f in (GAMES,TABLES)}
    gs,ts=[json.loads(gzip.decompress(prior[f])) for f in (GAMES,TABLES)]
    add,standings=[],[]
    year=now.year
    year_start=year-1 if now.month<=6 else year
    season=f'{year_start}–{str(year_start+1)[-2:]}'
    # One additional season page per provider and week. Restrict this
    # rotation to proven page families, never feed arbitrary URLs to HTTP.
    week=now.date().toordinal()//7
    selected=['OFC_Champions_League',"Women's_Premier_League_(Singapore)",
              "PFF_Women's_League",'USL_W_League_season']
    allowed=sorted(set(RSS)-{'tahiti'})
    rss_key=allowed[week%len(allowed)]
    rss_name=f'{rss_key}-wom{year}'
    rss_url=f'https://www.rsssf.org/tables{rss_key[0]}/{rss_name}.html'
    urls=[MEN,WOMEN,clean_wiki(season+'_Thai_League_3_National_Championship'),
          clean_wiki(str(year)+"_OFC_Women's_Champions_League"),
          clean_wiki(str(year)+'_'+selected[week%len(selected)]),rss_url]
    blocked=set()
    for url in urls:
        host=urlsplit(url).hostname
        if host in blocked:continue
        try:
            req=Request(url,headers={'User-Agent':'Rallybook/1.0 (+https://rallybook-sports.pirat038038.workers.dev/)'})
            with urlopen(req,timeout=8) as page:
                raw=page.read(12_000_001)
            if len(raw)>12_000_000:continue
            matches,groups=parse(url,raw,now)
            add.extend(matches)
            standings.extend(groups)
        except Exception as exc:
            if getattr(exc,'code',None) in (401,403,429):blocked.add(host)
            print('archive-fb',host,type(exc).__name__)
    out={}
    for path,rows in zip((GAMES,TABLES),merge(gs,ts,add,standings)):
        if rows!=json.loads(gzip.decompress(prior[path])):out[path]=pack(rows)
    return out
