"""League context for cups and friendlies. Never imply cup rankings or results."""
import html as html_text
import json
import re
import runpy
from pathlib import Path
from lxml import html

HERE = Path(__file__).resolve().parent
WIKI = runpy.run_path(str(HERE/'football-week-league-source.py'))
ARCH = runpy.run_path(str(HERE/'football-week-archive.py'))
FOT = runpy.run_path(str(HERE/'football-week-alternative.py'))
ESPN = {
    'por.1': ('14','Portuguese Primeira Liga',18),
    'mex.1': ('22','Mexican Liga BBVA MX',18),
    'mex.2': ('2306','Mexican Liga de Expansión MX',16),
    'ger.1': ('10','German Bundesliga',18),
    'aut.1': ('5','Austrian Bundesliga',12),
}
ARTICLES = {
    'por2': ('Liga_Portugal_2',('Standings','League table'),18,'Liga Portugal 2'),
    'por3': ('Liga_3_(Portugal)',('Second stage','Promotion stage'),8,'Liga 3 Portugal'),
    'esp4': ('Segunda_Federación',('Group 1','League table'),18,'Segunda Federación'),
    'esp5': ('Tercera_Federación',('Groups','Group 3 – Cantabria'),18,'Tercera Federación'),
    'alb': ('Kategoria_Superiore',('League table',''),10,'Kategoria Superiore'),
}
QSL = {'qat1':('doha-bank-stars-league','Qatar Stars League'),'qat2':('qsl2','Qatar Second Division')}
NSL = 'https://en.wikipedia.org/wiki/2025_Nagaland_Super_League'
BALL = 'https://ballerleague.uk/en/table'
BALL_PRIOR = 'https://ballerleague.uk/en/ajax/table/6'

# Exact feed, competition and (club name, native id) -> league & source id;
# a different previous league or id must be reviewed explicitly.
RULES = {
    ('Betapilive', 'Qatar. Stars Cup', 'Qatar'): {
        ('Al-Arabi Doha', '5abc9cc1494765f3cac76598'): ('qat1', 'al-arabi', 'qat1', 'Al-Arabi'),
        ('Lusail', '6a5b9f745e99bd05c65072b1'): ('qat1', 'lusail-sc', 'qat2', 'Lusail City'),
        ('Al Kharaitiyat', '5abc9cc1494765f3cac765cf'): ('qat2', 'al-kharaitiyat', 'qat2', 'Al-Khritiyat'),
        ('Al Bidda SC', '5bd1d663b3cf6d8f7f95a879'): ('qat2', 'al-bidda-sc', 'qat2', 'Al-Bidda'),
        ('Al-Shahaniya', '5abc9cc3494765f3cac772ab'): ('qat1', 'al-shahania', 'qat1', 'Shahaniya'),
        ('Al-Mesaimeer', '5abc9cc1494765f3cac765d9'): ('qat2', 'mesaimeer', 'qat2', 'Mseimeer'),
    },
    ('MoviOdds', 'America Friendlies', ''): {
        ('Necaxa', None): ('mex.1', '229'),
        ('Atletico Morelia', None): ('mex.2', '221'),
    },
    ('MoviOdds', 'Israel Cup', 'Israel'): {
        ('Hapoel Tel Aviv', None): ('isr', '10181'),
        ('Maccabi Tel Aviv', None): ('isr', '7855'),
    },
    ('MoviOdds', 'Albania Super Cup', 'Albania'): {
        ('KF Egnatia', None): ('alb', 'KF_Egnatia'),
        ('FC Dinamo City', None): ('alb', 'FC_Dinamo_City'),
    },
    ('Betapilive', 'Campeonato de Portugal', 'Portugal'): {
        ('Porto', '5abc9d45494765f3cacab584'): ('por.1', '437'),
        ('Nacional da Madeira', '5ab1fce9494765f3ca2ce88f'): ('por.1', '3472'),
    },
    ('Betapilive', 'Club Friendlies', 'World'): {
        ('Club Necaxa', '5ab5cd0c494765f3ca5b041f'): ('mex.1', '229'),
        ('Atletico Morelia', '5ab5b7f8494765f3ca5aa618'): ('mex.2', '221'),
    },
    ('MoviOdds', 'Baller League UK - 30 mins play', ''): {
        ('SDS FC (VI)', None): ('ball', 'sds-fc'),
        ('Prime FC (VI)', None): ('ball', 'prime-fc'),
        ('Wembley Rangers (VI)', None): ('ball', 'wembley-rangers-afc'),
        ('NDL FC (VI)', None): ('ball', 'ndl-fc'),
    },
    ('ESPN', 'Club Friendly', ''): {
        ('Tropezón', '131462'): ('esp5', 'CD_Tropezón'),
        ('Rayo Cantabria', '133049'): ('esp4', 'Rayo_Cantabria'),
    },
    ('ESPN', 'Taca de Portugal, 5th Round', 'Portugal'): {
        ('Felgueiras 1932', '21625'): ('por2', 'F.C._Felgueiras_(2006)'),
        ('Estrela', '21610'): ('por.1', '21610'),
        ('SC Farense', '20740'): ('por2', 'S.C._Farense'),
        ('Académica de Coimbra', '3698'): ('por2', 'Académica_de_Coimbra_(football)', 'por3', 'Académica_de_Coimbra_(football)'),
        ('Gil Vicente', '3699'): ('por.1', '3699'),
        ('Braga', '2994'): ('por.1', '2994'),
    },
    ('ESPN', 'Club Friendly', 'Mexico'): {
        ('Tijuana', '10125'): ('mex.1', '10125'),
        ('FC Juárez', '17851'): ('mex.1', '17851'),
        ('Tigres UANL', '232'): ('mex.1', '232'),
        ('Correcaminos UAT', '8931'): ('mex.2', '8931'),
        ('Club Atlético Morelia', '221'): ('mex.2', '221'),
        ('América', '227'): ('mex.1', '227'),
        ('Club Jaiba Brava', '10131'): ('mex.2', '10131'),
        ('Cruz Azul', '218'): ('mex.1', '218'),
    },
    ('ESPN', 'Club Friendly', 'Germany'): {
        ('VfB Stuttgart', '134'): ('ger.1', '134'),
        ('Austria Lustenau', '21540'): ('aut.1', '21540', 'aut2', 'SC Austria Lustenau'),
    },
}


def require(ok):
    if not ok:
        raise ValueError('Unverified league identity or incomplete table')


def season(now):
    return now.year-int(now.month<7)


def identities(row, now):
    clubs = RULES.get((row.get('provider'),row.get('competition'),row.get('country') or ''))
    if not clubs or row.get('gender') not in ('men','',None):
        return
    pair = [clubs.get((row[k],row.get(k+'Id') or None)) for k in ('a','b')]
    if not all(pair) or pair[0]==pair[1]:
        return
    if season(now)!=2026 and any(len(v)>2 or v[0]=='ball' for v in pair):
        return  # Review promotion and short-season mappings for new editions.
    return pair


def url(code, prior, year):
    y = year-int(prior)
    if code in ESPN:
        stage='&seasontype=1' if code.startswith('mex.') else ''
        return f'https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings?season={y}{stage}&groups=50&limit=1000'
    if code in ARTICLES:
        return WIKI['source_url'](WIKI['season_title'](ARTICLES[code][0],y))
    if code in QSL:
        return f'https://www.rsssf.org/tablesq/qat{year}.html' if prior else f'https://www.qsl.qa/en/{QSL[code][0]}-standings'
    if code=='aut2':
        return f'https://www.rsssf.org/tableso/oost{year}.html'
    if code=='isr':
        return FOT['urls'](127,year)[int(prior)]
    if code=='ball':
        return BALL_PRIOR if prior else BALL
    raise ValueError('Unexpected league')


def state_league(row,now):
    if (season(now)==2026 and row.get('provider')=='ESPN' and row.get('country')=='India'
            and row.get('competition')=='Indian Football League' and row.get('gender') in ('','men')):
        for i,key in enumerate(('a','b')):
            if row[key]=='Nagaland United SC' and row.get(key+'Id')=='134034':
                return i


def nagaland(raw,checked):
    root=html.fromstring(raw,parser=html.HTMLParser(encoding='utf-8',no_network=True))
    require(root.xpath('//title/text()')==['2025 Nagaland Super League - Wikipedia']
            and WIKI['LICENSE']+'deed.en' in root.xpath('//link[@rel="license"]/@href'))
    table,=root.xpath('//table[.//th[normalize-space()="Pos"]]')
    require(table.xpath('preceding::h2[1]/text()')==['League table'] and
            table.xpath('following-sibling::*[1]//a/@href')==['https://www.nagalandfootball.com/standings'])
    header,*rows=table.xpath('.//tr')
    cell=WIKI['text']
    require([cell(c) for c in header][:10]=='Pos Team Pld W D L GF GA GD Pts'.split() and len(rows)==7)
    all_rows=[]
    for row in rows:
        rank,played,w,d,l,gf,ga,gd,points=[int(cell(c).replace('−','-')) for c in row[:1]+row[2:10]]
        require(rank==len(all_rows)+1 and played==w+d+l==12 and min(w,d,l,gf,ga)>=0 and gd==gf-ga
                and points==3*w+d and (not all_rows or points<=all_rows[-1]['points']))
        name=cell(row[1])
        all_rows.append(dict(name=name,teamId=name,rank=rank,wins=w,draws=d,losses=l,points=points,goalDifference=gd))
    balanced(all_rows)
    item,=[t for t in all_rows if t['name']=='Nagaland United']
    club='Nagaland_United_SC'
    require(rows[item['rank']-1][1].xpath('.//a/@href')==[WIKI['DOMAIN']+club])
    return dict(checkedAt=checked,source=NSL,name=item['name'],teamId=club,rank=item['rank'],seasonYear=2025,
                league='Nagaland Super League',scope='ลีกระดับรัฐ · รอบลีกก่อนเพลย์ออฟ',season='2025',
                provider='Wikipedia',attribution=WIKI['ATTRIBUTION'],license=WIKI['LICENSE'])


def jobs(row,now):
    if state_league(row,now) is not None:
        return {NSL:True}
    result={}
    for item in identities(row,now) or []:
        for prior in (False,True):
            code = item[2] if prior and len(item)==4 else item[0]
            result[url(code,prior,season(now))]=prior
    return result


def balanced(rows):
    require(rows and len({r['teamId'] for r in rows})==len({r['name'] for r in rows})==len(rows)
            and sum(r['goalDifference'] for r in rows)==sum(r['wins']-r['losses'] for r in rows)==0
            and sum(r['draws'] for r in rows)%2==0)


def espn(raw,code,y,prior):
    data=json.loads(raw)
    league_id, name, size = ESPN[code]
    if code=='mex.2' and y==2025:
        size=15
    require(data['id']==league_id and data['name']==name and data['season']['year']==y)
    group, = data['children']
    table=group['standings']
    require(table['season']==y and table['seasonType']==1 and table['name']=='overall'
            and len(table['entries'])==size and table['seasonDisplayName']==data['season']['displayName'])
    scope='ตารางลีก'
    if code.startswith('mex.'):
        require(group['name'] in (f'{y} Torneo Apertura',f'Torneo Apertura {y}'))
        scope=f'Apertura {y}'
    out=[]
    for e in table['entries']:
        v={item['name']:item.get('value') for item in e['stats']}
        require(len(v)==len(e['stats']))
        keys=('rank','gamesPlayed','wins','ties','losses','pointsFor','pointsAgainst','pointDifferential','points')
        require(all(type(v[k]) in (int,float) and v[k]==int(v[k]) for k in keys))
        rank,played,w,d,l,gf,ga,gd,points=(int(v[k]) for k in keys)
        require(rank==len(out)+1 and played==w+d+l and min(w,d,l,gf,ga)>=0
                and gd==gf-ga and points==3*w+d and re.fullmatch('[1-9][0-9]*',e['team']['id']))
        if prior:
            require(played==(size-1)*(1 if code.startswith('mex.') else 2))
        out.append(dict(teamId=e['team']['id'],name=e['team']['displayName'],rank=rank,played=played,
                        wins=w,draws=d,losses=l,points=points,goalDifference=gd))
    balanced(out)
    return name,scope,out


def qatar(raw,code,year):
    root=html.fromstring(raw,parser=html.HTMLParser(encoding='utf-8',no_network=True))
    slug, league=QSL[code]
    require(root.xpath('//link[@rel="canonical"]/@href')==[url(code,False,year)] and
            f'{year}-{year+1}' in root.xpath('//a[@href="/en/'+slug+'"]/text()'))
    table,=root.xpath('//table')
    header,*body=table.xpath('.//tr')
    require(len(body)==12 and [c.text_content().strip() for c in header]==
            ['Pos.','Club','Matches','Win','Lose','Draw','GF','GA','GD','Points'])
    out=[]
    for row in body:
        path,=set(row[1].xpath('.//a/@href'))
        rank,played,w,l,d,gf,ga,gd,points=[int(c.text_content().strip())for c in row[:1]+row[2:]]
        require(re.fullmatch('/en/[a-z0-9-]+',path) and rank==len(out)+1 and played==w+d+l
                and min(w,d,l,gf,ga)>=0 and gd==gf-ga and points==3*w+d)
        out.append(dict(teamId=path[4:],name=row[1].text_content().strip(),rank=rank,played=played,
                        wins=w,draws=d,losses=l,points=points,goalDifference=gd))
    balanced(out)
    return league,'ตารางลีก',out


def archive(raw,code,year):
    page=html_text.unescape(raw.decode('latin-1')).replace('\r','')
    nation,author=('Austria','Hans Schöggl') if code=='aut2' else ('Qatar','Karel Stokkermans')
    title=f'{nation} {year-1}/{year%100:02d}'
    require(re.findall(r'<TITLE>(.*?)</TITLE>',page)==[title] and page.count('<H2>'+title+'</H2>')==1
            and re.findall(r'(?m)^Author: ([^\n<]+)',page)==[author] and 'and RSSSF' in page)
    if code=='aut2':
        body=ARCH['section'](page,'1liga','2. Liga (Second Level)')
        before,_,rest=body.partition(' -.SV Stripfing/Weiden')
        require('withdrew in Nov 2025; all results annulled' in rest)
        positions=ARCH['final_table'](before,code,year,15,28)
        leagues={'aut2':('2. Liga Austria',positions)}
    else:
        leagues={}
        for group,anchor,heading,size,games in [('qat1','qsl','Qatar Stars League',12,22),('qat2','q2d','Second Division',8,14)]:
            body=ARCH['section'](page,anchor,heading)
            leagues[group]=(QSL[group][1],ARCH['final_table'](body,group,year,size,games))
    return author+' / RSSSF',leagues



def baller(raw,prior):
    fragment = json.loads(raw)['html'] if prior else raw
    root=html.fromstring(fragment,parser=html.HTMLParser(encoding='utf-8',no_network=True))
    if not prior:
        selector,=root.xpath('//select[@id="bls-home-stats-season-selector"]')
        require(root.xpath('//link[@rel="canonical"]/@href')==[BALL]
                and selector.get('data-endpoint')=='https://ballerleague.uk/en/ajax/table/SEASON_ID'
                and selector.xpath('option[@selected]/@value')==['7']
                and selector.xpath('normalize-space(option[@value="7"]/text())')=='Season 4'
                and selector.xpath('normalize-space(option[@value="6"]/text())')=='Season 3')
    table,=root.xpath('//table')
    header,*rows=table.xpath('.//tr')
    require([c.text_content().strip()for c in header]==['#','CLUB','PLD','W','D','L','GD','EP','PTS'] and len(rows)==12)
    out=[]
    for row in rows:
        href,=set(row.xpath('.//a/@href'))
        team=re.fullmatch(r'https://ballerleague\.uk/en/teams/([a-z0-9-]+)'+(r'\?season=6' if prior else ''),href)
        rank,played,w,d,l,gd,extra,pts=[int(c.text_content().strip()) for c in row[:1]+row[3:]]
        require(team and rank==len(out)+1 and played==w+d+l==11 and min(w,d,l,extra)>=0 and pts==3*w+d+extra)
        out.append(dict(teamId=team[1],name=row[2].xpath('.//a/text()')[0].strip(),rank=rank,played=played,
                        wins=w,draws=d,losses=l,points=pts,goalDifference=gd))
    balanced(out)
    return 'Baller League UK','ตารางรอบลีก',out


def parse(raw,source,checked,now):
    if source==NSL:
        return nagaland(raw,checked)
    year=season(now)
    choices={url(c,p,year):(c,p) for c in (*ESPN,*ARTICLES,*QSL,'isr','ball','aut2') for p in (False,True)}
    code,prior=choices[source]
    y=year-int(prior)
    meta=dict(source=source,checkedAt=checked,seasonYear=y,season=f'{y}/{y+1}')
    if source.startswith('https://www.rsssf.org/'):
        credit,groups=archive(raw,code,year)
        records={k:[dict(teamId=name,name=name,rank=t['rank'],league=league,scope='ตารางลีก')
                    for name,t in values.items()] for k,(league,values) in groups.items()}
        return dict(meta,provider='RSSSF',attribution=credit,groups=records)
    if code in ESPN:
        provider='ESPN'
        league,scope,records=espn(raw,code,y,prior)
    elif code in ARTICLES:
        provider='Wikipedia'
        slug,group,size,league=ARTICLES[code]
        title=WIKI['season_title'](slug,y)
        table=WIKI['parse'](raw,title,checked,now,previous=prior)[group]
        records=table['rows']
        require(len(records)==size)
        scope=' / '.join(n for n in group if n and n not in ('League table','Groups','Second stage')) or 'ตารางลีก'
        meta.update(license=table['license'],asOf=table['asOf'],attribution=table['attribution'])
    elif code in QSL:
        provider='Qatar Stars League'
        league,scope,records=qatar(raw,code,year)
    elif code=='isr':
        provider='FotMob'
        t=FOT['parse'](raw,127,year,checked,now,previous=prior)
        records=t['rows']
        league,scope='Israel Premier League',t['scope']
        meta.update(asOf=t['asOf'],attribution=t['attribution'])
    else:
        provider='Baller League UK'
        league,scope,records=baller(raw,prior)
        meta['season']='Season 3' if prior else 'Season 4'
    meta.setdefault('attribution',provider)
    return dict(meta,provider=provider,groups={code:[dict(r,league=league,scope=scope) for r in records]})


def lookup(row,tables,now):
    side=state_league(row,now)
    if side is not None:
        prior=[None,None]
        if NSL in tables:
            prior[side]={k:v for k,v in tables[NSL].items() if k not in ('adapter','year','prior')}
        return dict(standings=[None,None],previous=prior)
    clubs=identities(row,now)
    if not clubs:
        return
    result={'standings':[None,None],'previous':[None,None]}
    for i,club in enumerate(clubs):
        for key in result:
            prior=key=='previous'
            code,ident=club[2:] if prior and len(club)==4 else club[:2]
            source=url(code,prior,season(now))
            table=tables.get(source)
            if not table:
                continue
            matches=[r for r in table['groups'][code] if r['teamId']==ident]
            if len(matches)!=1:
                continue
            facts={k:v for k,v in table.items() if k!='groups'}
            result[key][i]=dict(matches[0],**facts)
    return result
