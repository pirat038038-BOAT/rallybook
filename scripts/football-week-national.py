"""Men's national-team friendlies: latest FIFA edition and that year's results."""
import datetime as dt
import json
import re
from lxml import html

TEAMS = {('Saudi Arabia','655'):('KSA','161'),('Jordan','2917'):('JOR','95')}


def sources(name,code,number,year):
    return (f'https://inside.fifa.com/fifa-world-ranking/{code}?gender=men',
            f'https://www.national-football-teams.com/country/{number}/{year}/{name.replace(" ","_")}.html')


def edition(now):
    # Keep the last published annual edition in January before the next ranking.
    return now.year-(now.month==1)


def jobs(row,now):
    if (row.get('provider')!='ESPN' or row.get('competition')!="Men's International Friendly"
            or row.get('gender')!='men'):
        return {}
    pair=[(row[k],row.get(k+'Id')) for k in ('a','b')]
    if set(pair)!=set(TEAMS):
        return {}
    return {url:False for name,ident in pair for url in sources(name,*TEAMS[name,ident],edition(now))}


def require(ok):
    if not ok:
        raise ValueError('Unverified national team record')


def parse(raw,url,checked,now):
    year=edition(now)
    (name,code,kind),=[(n,c,i) for (n,_),(c,num) in TEAMS.items()
                       for i,u in enumerate(sources(n,c,num,year)) if u==url]
    root=html.fromstring(raw,parser=html.HTMLParser(encoding='utf-8',no_network=True))
    item=dict(name=name,teamId=code,source=url,checkedAt=checked,seasonYear=year)
    if not kind:
        data,=root.xpath('//script[@id="__NEXT_DATA__"]/text()')
        page=json.loads(data)['props']['pageProps']['pageData']
        men=page['ranking']['rankings']['menRanking']
        history=page['historyRanking']['1']
        highlight=history['statistic']['highlightsItems'][0]
        current,previous=history['historyTable']['rows'][:2]
        stamp=dt.datetime.fromisoformat(men['lastUpdateDate'].replace('Z','+00:00'))
        require(page['countryCode']==code and men['gender']==1 and stamp<=now
                and now<dt.datetime.fromisoformat(men['nextUpdateDate'].replace('Z','+00:00'))
                and stamp.year==current['year']==year and previous['year']==year-1
                and highlight['label']=='Current rank'
                and re.fullmatch(str(current['finalRank'])+r'(st|nd|rd|th)',highlight['value']))
        return dict(item,rank=current['finalRank'],previous=previous['finalRank'],asOf=stamp.date().isoformat())
    require(root.xpath('//link[@rel="canonical"]/@href')==[url] and root.xpath('//head/title/text()')==
            [f'{name} national team {year}: results and squad | National Football Teams'])
    text=' '.join(' '.join(root.xpath('//body//text()[not(parent::script) and not(parent::style)]')).split())
    totals,=re.findall(rf'In {year}, {name} played (\d+) matches: (\d+) wins?, (\d+) draws? and (\d+) defeats?, goals (\d+)–(\d+)\.',text)
    stamp,=re.findall(rf'Data as of (\d+ \w+ {year})',text)
    stamp=dt.datetime.strptime(stamp,'%d %B %Y').date()
    games=root.xpath('//body//title/text()')
    scores=[]
    for game in games:
        match=re.fullmatch(rf'(\d+ \w+ {year}) · .+ (\d+)–(\d+) · .+',game)
        require(match and dt.datetime.strptime(match[1].replace('Sept','Sep'),'%d %b %Y').date()<=stamp<=now.date())
        scores.append((int(match[2]),int(match[3])))
    n,w,d,l,gf,ga=map(int,totals)
    shootouts=root.xpath('//span[@class="pm-score"]/small[contains(.,"pens")]')
    victories=0
    for node in shootouts:
        tied,=node.getparent().xpath('./a/span[@aria-hidden="true"]/text()')
        a,b=map(int,tied.split('–'))
        x,y=map(int,node.text.removesuffix(' pens').split('–'))
        require(a==b and x!=y and (a,b) in scores)
        victories+=int(x>y)
    require(n==len(games)==w+d+l and sum(a>b for a,b in scores)+victories==w
            and sum(a==b for a,b in scores)-len(shootouts)==d
            and sum(a for a,b in scores)==gf and sum(b for a,b in scores)==ga)
    return dict(item,played=n,wins=w,draws=d,losses=l,asOf=stamp.isoformat())


def lookup(row,tables,now):
    if not jobs(row,now):
        return
    year=edition(now)
    current,prior=[None,None],[None,None]
    for i,k in enumerate(('a','b')):
        code,num=TEAMS[row[k],row[k+'Id']]
        rank,record=(tables.get(u) for u in sources(row[k],code,num,year))
        if not rank or rank['seasonYear']!=year or rank['teamId']!=code:
            continue
        meta=dict(name=row[k],teamId=code,provider='FIFA',league="FIFA Men's World Ranking",
                  source=rank['source'],checkedAt=rank['checkedAt'],scope='อันดับโลกชาย',attribution='FIFA')
        prior[i]=dict(meta,seasonYear=year-1,season=str(year-1),rank=rank['previous'])
        if record and record['seasonYear']==year and record['teamId']==code:
            current[i]=dict(meta,scope='อันดับโลกชาย · ผลทีมชาติรวมตัดสินจุดโทษ',rank=rank['rank'],seasonYear=year,season=str(year),asOf=rank['asOf'],
                            recordSource=record['source'],recordCheckedAt=record['checkedAt'],recordAsOf=record['asOf'],
                            **{k:record[k] for k in ('played','wins','draws','losses')})
    return dict(standings=current,previous=prior)
