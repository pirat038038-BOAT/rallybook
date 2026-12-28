"""Women’s standings from FilGoal and Malawi’s confirmed inaugural champion."""
import datetime as dt
import re
from urllib.parse import quote, unquote
from zoneinfo import ZoneInfo
from lxml import html
from lxml.etree import LxmlError

TZ = ZoneInfo('Asia/Bangkok')
LEAGUE = 'Egypt Premier League Women'
SLUG = 'الدوري-المصري-سيدات'
HEADERS = 'الترتيب الفريق لعب داخل خارج فوز هزيمة تعادل له عليه نقاط المزيد'.split()
CLUBS = {
    'RA Sporting Club (W)': ('14006','نادي رع'),
    'Palm Hills (W)': ('13754','بالم هيلز'),
    'ENPPI (W)': ('13762','إنبي'),
    'Wadi Degla (W)': ('13750','وادي دجلة'),
    'Pyramids FC (W)': ('13760','بيراميدز'),
    'El Masry (W)': ('13748','المصري'),
}
CURRENT_IDS = set('13746 13756 13750 13749 13747 13754 13745 13758 13748 14006 13762 14468 13760 14086 14467 13753'.split())


def source(ident):
    return 'https://www.filgoal.com/championships/'+ident+'/standings/'+quote(SLUG)


MALAWI = 'https://mwnation.com/silver-start-nbm-womens-league-defence-in-style/'
SILVER = 'Silver Strikers (W)'
CURRENT = source('1684')
PREVIOUS = source('1517')
PRIOR_IDS = (CURRENT_IDS - {'14468','14467'}) | {'13757','13752'}
TABLES = {CURRENT: ('1684',2026,CURRENT_IDS),PREVIOUS: ('1517',2025,PRIOR_IDS)}


def require(ok):
    if not ok:
        raise ValueError('Unverified Egyptian women’s league standings')


def season(now):
    return dt.date(2026,9,11) <= now.astimezone(TZ).date() < dt.date(2027,7,1)


def jobs(row,now):
    if (season(now) and row.get('provider')=='MoviOdds' and row.get('country')=='Malawi'
            and row.get('competition')=='Malawi League Women' and row.get('gender')=='women'
            and {row.get('a'),row.get('b')}=={'Mighty Wanderers (W)',SILVER}
            and row.get('aId') is None and row.get('bId') is None):
        return {MALAWI:True}
    if (not season(now) or row.get('provider')!='MoviOdds' or row.get('competition')!=LEAGUE
            or row.get('country') not in ('','Egypt') or row.get('gender') not in ('','women')
            or row.get('a')==row.get('b')
            or any(row.get(k) not in CLUBS or row.get(k+'Id') is not None for k in ('a','b'))):
        return {}
    return {url:url!=CURRENT for url in TABLES}


def text(node):
    return ' '.join(node.text_content().split())


def number(cell):
    value=text(cell)
    require(re.fullmatch(r'[0-9]{1,3}',value))
    return int(value)


def table(raw,url):
    league,year,ids = TABLES[url]
    doc = html.fromstring(raw,parser=html.HTMLParser(encoding='utf-8',no_network=True))
    require(doc.xpath('//link[@rel="canonical"]/@href')==[unquote(url)])
    title, = doc.xpath('//title')
    require(text(title)==f'FilGoal | ترتيب فرق البطولة الدوري المصري | سيدات - {year+1}/{year}')
    body, = doc.xpath('//div[starts-with(@class,"fg_tbl ")]')
    head,*entries = body.xpath('./div')
    require([text(c) for c in head.xpath('./div')]==HEADERS and len(entries)==len(ids))
    rows={}
    points=999
    for expected,node in enumerate(entries,1):
        cells=node.xpath('./div')
        require(len(cells)==13 and node.get('class')=='fg_rw active')
        link, = cells[1].xpath('./a')
        ident=link.get('data-tmid')
        name=text(link)
        require(ident in ids and ident not in rows and name.endswith(' | سيدات')
                and unquote(link.get('href','')).startswith('/teams/'+ident+'/'))
        detail, = cells[11].xpath('./span')
        require(detail.get('data-team-id')==ident and detail.get('data-championship-id')==league)
        rank=number(cells[0])
        # The Arabic header places losses before draws.
        played,home,away,w,l,d,gf,ga,pts=map(number,cells[2:11])
        require(rank==expected and played==home+away==w+l+d<=2*(len(ids)-1)
                and points>=pts==3*w+d)
        if url==PREVIOUS:
            # The publisher's archived edition shows 29 matches for RA and
            # ENPPI, 30 for everyone else. Do not infer a score or rerank them.
            require(played==(29 if ident in ('14006','13762') else 30))
        points=pts
        rows[ident]=dict(name=name,rank=rank,played=played,wins=w,draws=d,losses=l,
                         goalsFor=gf,goalsAgainst=ga,goalDifference=gf-ga,points=pts)
    require(set(rows)==ids and len({r['name'] for r in rows.values()})==len(ids)
            and sum(r['wins']-r['losses'] for r in rows.values())==0
            and sum(r['draws'] for r in rows.values())%2==0
            and sum(r['goalDifference'] for r in rows.values())==0)
    for ident,label in CLUBS.values():
        if ident in rows:
            require(rows[ident]['name']==label+' | سيدات')
    return rows


def recent(checked,now,url):
    at=dt.datetime.fromisoformat(checked)
    return bool(at.tzinfo and at<=now and now-at<=dt.timedelta(days=7)
                and (url!=CURRENT or at.astimezone(TZ).date()==now.astimezone(TZ).date()))


def malawi_title(raw,checked):
    # An explicit championship report verifies first place only. It cannot
    # establish any of the other entrants’ positions or the current record.
    doc=html.fromstring(raw,parser=html.HTMLParser(encoding='utf-8',no_network=True))
    require(doc.xpath('//link[@rel="canonical"]/@href')==[MALAWI])
    published,=doc.xpath('//meta[@property="article:published_time"]/@content')
    require(published=='2026-09-21T07:54:37+00:00' and
            dt.datetime.fromisoformat(published)<=dt.datetime.fromisoformat(checked))
    article,=doc.xpath('//article[@id="the-post"]//div[contains(@class,"entry-content")]')
    paragraphs=[text(p) for p in article.xpath('./p')]
    require(paragraphs and paragraphs[0].startswith('Silver Strikers Ladies on Saturday started their '
            'National Bank of Malawi (NBM) Women’s Premiership title defence campaign with a 3-1 comeback victory')
            and sum(p.startswith('Silver Ladies interim head coach Shadreck Chikhosi, whose side won the '
                'inaugural title last season with 48 points from 18 games,') for p in paragraphs)==1)
    return dict(source=MALAWI,checkedAt=checked,rows={SILVER:dict(rank=1)})


def parse(raw,url,checked,now):
    require(isinstance(raw,bytes) and 0<len(raw)<=10000000 and (url in TABLES or url==MALAWI)
            and season(now) and isinstance(checked,str) and recent(checked,now,url))
    try:
        if url==MALAWI:
            return malawi_title(raw,checked)
        return dict(source=url,checkedAt=checked,rows=table(raw,url))
    except (LxmlError,IndexError,KeyError,TypeError,AttributeError) as exc:
        raise ValueError('Malformed FilGoal page') from exc


def lookup(row,tables,now):
    result=dict(standings=[None,None],previous=[None,None])
    for url,prior in jobs(row,now).items():
        page=tables.get(url)
        if not page or page.get('source')!=url or not recent(page['checkedAt'],now,url):
            continue
        if url==MALAWI:
            if page['rows'].get(SILVER)=={'rank':1}:
                result['previous'][0 if row['a']==SILVER else 1]=dict(
                    teamId='Silver Strikers Ladies',name='Silver Strikers Ladies',rank=1,seasonYear=2025,
                    league='Malawi NBM Women’s Premiership',season='2025/2026',scope='Inaugural champions',
                    provider='Nation Online',attribution='Nation Online',source=url,checkedAt=page['checkedAt'])
            continue
        year=TABLES[url][1]
        for i,k in enumerate(('a','b')):
            ident,label=CLUBS[row[k]]
            values=page['rows'].get(ident)
            if not values or values['name']!=label+' | سيدات' or not values['played']:
                continue
            item=dict(values,teamId=ident,name=row[k],provider='FilGoal',source=url,attribution='FilGoal',
                      checkedAt=page['checkedAt'],league=LEAGUE,seasonYear=year,
                      scope=(f"Archived standings · {values['played']} matches" if prior else LEAGUE),
                      season=f'{year}/{year+1}')
            result['previous' if prior else 'standings'][i]=item
    if any(result['standings']) or any(result['previous']):
        return result
