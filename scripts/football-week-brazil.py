"""Closed Brazilian state/national league records for reviewed domestic clubs.

A cup or friendly has no league standings of its own. Keep the competition,
stage and year of each club's published league position on each side. Never
synthesize a 2027 result before the opening round or transfer a namesake.
"""
import datetime as dt
import re
from urllib.parse import quote, unquote
from zoneinfo import ZoneInfo

from lxml import html
from lxml.etree import LxmlError

TZ = ZoneInfo('Asia/Bangkok')
LICENSE = 'https://creativecommons.org/licenses/by-sa/4.0/'
CREDIT = 'Wikipedia contributors · extracted standings · CC BY-SA 4.0'
RSS_CREDIT = 'Gerson R. Magalhães / foothistory.com / futebolnacional.com.br / RSSSF Brazil'
RSS_ROOT = 'https://www.rsssfbrasil.com/'
# Native ESPN ID, reviewed club article, latest and preceding competition keys.
# None means that there is no unambiguous published placement for this edition.
ESPN = {
    'Londrina': ('17333','Londrina_Esporte_Clube','PR','PR'),
    'Operário MS': ('19400','Operário_Futebol_Clube','MS','MS'),
    'Juventude': ('6270','Esporte_Clube_Juventude','RS','RS'),
    'HERCÍLIO LUZ': ('134330','Hercílio_Luz_Futebol_Clube','SC2','SC'),
    'CSA': ('7531','Centro_Sportivo_Alagoano','D','C'),
    'América SE': ('131677','América_Futebol_Clube_(Sergipe)','SE','SE'),
    'ABC': ('9965','ABC_Futebol_Clube','RN','C'),
    'Campinense PB': ('7509','Campinense_Clube','PB','PB'),
    'América Mineiro': ('6154','América_Futebol_Clube_(Belo_Horizonte)','MG','MG'),
    'Democrata SL': ('21776','Democrata_Futebol_Clube','MG2','MG2'),
    'Botafogo PB': ('17317','Botafogo_Futebol_Clube_(João_Pessoa)','PB','PB'),
    'Santa Cruz de Natal': ('19961','Santa_Cruz_Futebol_Clube_(Natal)','RN','D'),
    'Sampaio Corrêa': ('4873','Sampaio_Corrêa_Futebol_Clube','MA','MA'),
    'Maranhao': ('9303','Maranhão_Atlético_Clube','MA','MA'),
    'Ypiranga': ('4935','Ypiranga_Futebol_Clube_(Erechim)','RS','RS'),
    'São Luiz-RS': ('7391','Esporte_Clube_São_Luiz','RS','RS'),
    'Treze': ('4902','Treze_Futebol_Clube','PB','PB'),
    'Palmeira': ('134266',None,None,None),
    'North EC': ('131565','North_Esporte_Clube','MG','MG2'),
    'URT': ('18399','União_Recreativa_dos_Trabalhadores','MG','MG2'),
}
# Non-identical source labels, in addition to the club's linked ID above.
WIKI_NAMES = {
    'Operário MS':'Operário-MS', 'HERCÍLIO LUZ':'Hercílio Luz',
    'América SE':'América de Propriá', 'Campinense PB':'Campinense',
    'Botafogo PB':'Botafogo-PB', 'Maranhao':'Maranhão',
    'Ypiranga':'Ypiranga de Erechim', 'São Luiz-RS':'São Luiz', 'North EC':'North',
}
MA = {
    'IAPE': (None,'Instituto_de_Administração_de_Projetos_Educacionais_Futebol_Clube','MA','MA'),
    'Araioses MA': (None,'Araioses Futebol Club (Araioses)','MA2',None),
}
LEAGUES = {
    'PR':'Paranaense','MS':'Sul-Mato-Grossense','RS':'Gaúcho Série A','SC':'Catarinense Série A',
    'SC2':'Catarinense Série B','SE':'Sergipano','RN':'Potiguar','PB':'Paraibano',
    'MG':'Mineiro Módulo I','MG2':'Mineiro Módulo II','MA':'Maranhense','MA2':'Maranhense Série B',
    'C':'Brasileiro Série C','D':'Brasileiro Série D',
}
# Reviewed first-stage format: ordered groups, clubs/group and matches/club.
FORMATS = {
    ('PR',2025): (('',),12,11), ('PR',2026): (('A','B'),6,6),
    ('RS',2025): (('A','B','C'),4,8), ('RS',2026): (('A','B'),6,6),
    ('MS',2025): (('',),10,9), ('SC2',2026): (('',),10,18),
    ('C',2025): (('A',),20,19), ('D',2025): (('A3',),8,14), ('D',2026): (('A10',),6,10),
}
for _year in (2025,2026):
    FORMATS.update({('PB',_year):(('',),10,9),('SE',_year):(('',),10,9),
                    ('MG',_year):(('A','B','C'),4,8),('MG2',_year):(('A','B'),6,10)})
# State archives do not provide IDs. Require both exact short and full club names.
ARCHIVES = {
    'RN': ('tablesr/rn2026.htm','Rio Grande do Norte 2026',8,'', {
        'ABC':('ABC Futebol Clube (Natal)','ABC'),
        'Santa Cruz':('Santa Cruz Futebol Clube (Natal)','Santa Cruz de Natal')}),
    'MS': ('tablesfq/ms2026.htm','Mato Grosso do Sul 2026',10,'A', {
        'Operário':('Operário Futebol Clube (Campo Grande)','Operário MS')}),
    'MA': ('tablesfq/ma2026.htm','Maranhão 2026',8,'', {
        'IAPE':('Instituto de Administração de Projetos Especiais Futebol Clube (São Luís)','IAPE'),
        'Maranhão':('Maranhão Atlético Clube (São Luís)','Maranhao'),
        'Sampaio Corrêa':('Sampaio Corrêa Futebol Clube (São Luís)','Sampaio Corrêa')}),
    'MA2': ('tablesfq/ma2026l2.htm','Maranhão - Second Level 2026',6,'A', {
        'Araioses':('Araioses Futebol Club (Araioses)','Araioses MA')}),
}


def wiki_title(code,year):
    if code in ('C','D'):
        return 'en',f'{year}_Campeonato_Brasileiro_Série_{code}'
    if code=='MA' and year==2025:
        # The participants list explicitly reports the prior edition's positions.
        return 'pt','Campeonato_Maranhense_de_Futebol_Masculino_de_2026'
    state, _, tier = LEAGUES[code].partition(' ')
    suffix = '_-_'+tier.replace(' ','_') if tier else ''
    return 'pt',f'Campeonato_{state}_de_Futebol_de_{year}'+suffix


def source(code,year):
    if year==2026 and code in ARCHIVES:
        return RSS_ROOT+ARCHIVES[code][0]
    lang,title = wiki_title(code,year)
    return f'https://{lang}.wikipedia.org/wiki/'+quote(title)


SOURCES = {source(code,year):(code,year) for _,_,current,prior in [*ESPN.values(),*MA.values()]
           for code,year in ((current,2026),(prior,2025)) if code}
# Closed editions may supply preseason context through the Mineiro opener
# (3 January in Brazil). After that, require reviewed 2027 results.
PRESEASON_START = dt.date(2026,12,1)
OPENING_DAY = dt.date(2027,1,4)


def identities(row,now):
    if (not isinstance(row,dict) or row.get('gender') not in (None,'','men')
            or row.get('sport','football')!='football' or row.get('country') not in (None,'','Brazil')
            or not all(isinstance(row.get(k),str) for k in ('date','a','b')) or row['a']==row['b']
            or not PRESEASON_START<=now.astimezone(TZ).date()<=OPENING_DAY):
        return
    try:
        if not PRESEASON_START<=dt.date.fromisoformat(row['date'])<=OPENING_DAY:
            return
    except ValueError:
        return
    a,b = row['a'],row['b']
    if (row.get('provider')=='MoviOdds' and row.get('competition')=='Brazil Matches'
            and {a,b}==set(MA) and not row.get('aId') and not row.get('bId')):
        return [MA[a],MA[b]]
    if row.get('provider')!='ESPN' or row.get('competition') not in ('Club Friendly','Brazil Mineiro'):
        return
    if row.get('competition')=='Brazil Mineiro' and {a,b}!={'North EC','URT'}:
        return
    if all(row[k] in ESPN and ESPN[row[k]][0]==row.get(k+'Id') for k in ('a','b')):
        return [ESPN[a],ESPN[b]]


def jobs(row,now):
    return {source(code,year):year==2025 for _,_,latest,previous in identities(row,now) or ()
            for code,year in ((latest,2026),(previous,2025)) if code}


def require(condition):
    if not condition:
        raise ValueError('Unverified Brazilian league table')


def text(node):
    return ' '.join(node.text_content().split())


def article(node,lang):
    links = [a for a in node.xpath('.//a[@href]') if text(a)]
    require(len(links)==1)
    url = unquote(links[0].get('href'))
    prefix = f'https://{lang}.wikipedia.org/wiki/'
    if url.startswith('/wiki/'):
        url = f'https://{lang}.wikipedia.org'+url
    require(url.startswith(prefix))
    club = url[len(prefix):]
    require(club and not re.search(r'[/:#?\s]',club))
    return club,text(links[0])


def number(node):
    # Ignore superscript explanatory notes only.
    val = ''.join(node.xpath('.//text()[not(ancestor::sup)]')).strip().replace('−','-')
    require(re.fullmatch('[+-]?[0-9]{1,3}',val))
    return int(val)


def record(rank,club,name,group,played,w,d,l,gf,ga,gd,pts):
    require(min(w,d,l,gf,ga)>=0 and played==w+d+l and pts==3*w+d and gd==gf-ga)
    return dict(teamId=club,name=name,rank=rank,played=played,wins=w,draws=d,losses=l,points=pts,
                goalsFor=gf,goalsAgainst=ga,goalDifference=gd,
                scope='รอบแรก'+(' กลุ่ม '+group if group else ''))


def verify(groups,size,games):
    rows = [t for group in groups for t in group]
    require(len(rows)==len({t['teamId'] for t in rows})==len({t['name'] for t in rows}))
    for group in groups:
        require(len(group)==size and [t['rank'] for t in group]==list(range(1,size+1))
                and all(t['played']==games for t in group)
                and all(a['points']>=b['points'] for a,b in zip(group,group[1:])))
    # Some states play exclusively across groups. Check totals across the entire stage.
    require(sum(t['wins']-t['losses'] for t in rows)==sum(t['goalDifference'] for t in rows)==0
            and sum(t['draws'] for t in rows)%2==0)
    return rows


def table_rows(doc,heading,columns,group=''):
    found = []
    for table in doc.xpath('//table'):
        if table.xpath('preceding::h2[1]/@id') != [heading]:
            continue
        if group and table.xpath('preceding::h3[1]/@id') != [group]:
            continue
        rows = [r.xpath('./th|./td') for r in table.xpath('./tr|./tbody/tr')]
        if rows and [text(c) for c in rows[0][:len(columns)]]==columns:
            require(all(len(row)>=len(columns) for row in rows[1:]))
            found.append(rows[1:])
    require(len(found)==1)
    return found[0]


PT_COLS = 'Pos Equipe Pts J V E D GP GC SG'.split()
EN_COLS = 'Pos Team Pld W D L GF GA GD Pts'.split()


def participant_ranks(doc):
    rows = table_rows(doc,'Participantes',['Escudo','Equipe','Colocação em 2025'])
    require(len(rows)==8)
    teams = []
    seen = set()
    for row in rows:
        club,name = article(row[1],'pt')
        require(club not in seen)
        seen.add(club)
        placement = text(row[2])
        if placement=='-':
            continue
        require(placement=='Campeão' or re.fullmatch('[2-8][º°]',placement))
        rank = 1 if placement=='Campeão' else int(placement[0])
        teams.append(dict(teamId=club,name=name,rank=rank,scope='อันดับจบฤดูกาล'))
    require(len({t['rank'] for t in teams})==len(teams))
    return teams


def catarinense_prior(doc):
    # The final classification uses plain names. Confirm with the linked club in
    # the first round before using a position. No WDL from this prior-only page.
    first = table_rows(doc,'Primeira_fase',PT_COLS)
    final = table_rows(doc,'Fase_final',['Pos','Time'])
    for rows in (first,final):
        require([number(r[0]) for r in rows]==list(range(1,13)))
        require(len({text(r[1]) for r in rows})==12)
    clubs = [article(row[1],'pt') for row in first]
    require(len({club for club,_ in clubs})==12)
    club = ESPN['HERCÍLIO LUZ'][1]
    name = dict(clubs).get(club)
    ranks = [number(row[0]) for row in final if text(row[1])==name]
    require(len(ranks)==1)
    return [dict(teamId=club,name=name,rank=ranks[0],scope='อันดับจบฤดูกาล')]


def wiki_rows(doc,url,code,year):
    lang = wiki_title(code,year)[0]
    require([unquote(x) for x in doc.xpath('//link[@rel="canonical"]/@href')]==[unquote(url)])
    require(doc.xpath('//link[@rel="license"]/@href') in ([LICENSE],[LICENSE+'deed.'+lang]))
    if code=='MA':
        return participant_ranks(doc)
    if code=='SC':
        return catarinense_prior(doc)
    groups,size,games = FORMATS[code,year]
    heading = {'SC2':'Classificação','C':'First_stage','D':'Group_stage'}.get(code,'Primeira_fase')
    if (code,year)==('RS',2026):
        heading = 'Primeira_Fase'
    league = []
    for group in groups:
        label = ('Group_' if lang=='en' else 'Grupo_') + group if group else ''
        rows = table_rows(doc,heading,EN_COLS if lang=='en' else PT_COLS,label)
        teams = []
        for row in rows:
            club,name = article(row[1],lang)
            fields = [number(n) for n in row[2:10]]
            if lang=='pt':
                fields = fields[1:]+fields[:1]
            teams.append(record(number(row[0]),club,name,group,*fields))
        league.append(teams)
    return verify(league,size,games)


def archive_rows(doc,code,stamp):
    _,title,size,group,clubs = ARCHIVES[code]
    require(doc.xpath('//title/text()')==[title] and doc.xpath('//h2/text()')==[title,'About this document'])
    body = doc.text_content().replace('\r','')
    require('Author: Gerson R. Magalhães | foothistory.com | futebolnacional.com.br' in body)
    dates = re.findall(r'Last updated:\s*([A-Za-z]{3} \d{1,2} 2026)\b',body)
    require(len(dates)==1 and dt.datetime.strptime(dates[0],'%b %d %Y').date()<=stamp.date())
    participants,sep,stage = body.partition('\nFirst Stage')
    require(sep and '\nParticipants\n' in participants)
    for short,(full,_) in clubs.items():
        require(participants.splitlines().count(short+' - '+full)==1)
    _,sep,standings = stage.partition('\nStandings\n')
    require(sep)
    lines = re.split(r'\n[ \t]*\n',standings.strip(),maxsplit=1)[0].splitlines()
    if group:
        require(lines.pop(0)=='Group '+group)
    rows = []
    for line in lines:
        if re.fullmatch(r'-+',line.strip()):
            continue
        match = re.fullmatch(r'\s*(\d+)\.(.+?)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)-\s*(\d+)\s+(\d+)\s*',line)
        require(match)
        short = match[2]
        club = short
        if short in clubs:
            alias = clubs[short][1]
            club = (MA.get(alias) or ESPN[alias])[1]
        played,w,d,l,gf,ga,pts = map(int,match.groups()[2:])
        rows.append(record(int(match[1]),club,short,group,played,w,d,l,gf,ga,gf-ga,pts))
    require(set(clubs)<={t['name'] for t in rows})
    return verify([rows],size,size-1)


def fresh(checked,year,now):
    try:
        stamp = dt.datetime.fromisoformat(checked)
    except (ValueError,TypeError):
        return False
    return (stamp.tzinfo and stamp<=now and now-stamp<=dt.timedelta(days=7)
            and (year==2025 or stamp.astimezone(TZ).date()==now.astimezone(TZ).date()))


def parse(raw,url,checked,now):
    require(url in SOURCES and isinstance(raw,bytes) and raw.strip())
    code,year = SOURCES[url]
    require(fresh(checked,year,now))
    stamp = dt.datetime.fromisoformat(checked).astimezone(TZ)
    archive = url.startswith(RSS_ROOT)
    try:
        doc = html.fromstring(raw.decode('utf-8'),parser=html.HTMLParser(no_network=True))
        teams = archive_rows(doc,code,stamp) if archive else wiki_rows(doc,url,code,year)
    except (LxmlError,TypeError,AttributeError,IndexError,OverflowError) as exc:
        raise ValueError('Malformed Brazilian league source') from exc
    index = {t['teamId']:t for t in teams}
    require(len(index)==len(teams))
    wanted = {club:WIKI_NAMES.get(name,name) for name,(_,club,latest,previous) in (ESPN|MA).items()
              if (latest if year==2026 else previous)==code}
    require(wanted.keys()<=index.keys())
    if not archive:
        require(all(index[club]['name']==name for club,name in wanted.items()))
    return dict(source=url,checkedAt=checked,teams={club:index[club] for club in sorted(wanted)})


def lookup(row,tables,now):
    sides = identities(row,now)
    if not sides:
        return None

    def fact(club,code,year):
        if not code:
            return
        url = source(code,year)
        table = tables.get(url)
        if not table or table.get('source')!=url or not fresh(table.get('checkedAt'),year,now):
            return
        team = table['teams'].get(club)
        if not team or team.get('teamId')!=club:
            return
        info = dict(team,league='Campeonato '+LEAGUES[code],season=str(year),seasonYear=year,
                    source=url,checkedAt=table['checkedAt'])
        if url.startswith(RSS_ROOT):
            return dict(info,provider='RSSSF Brazil',attribution=RSS_CREDIT)
        return dict(info,provider='Wikipedia',attribution=CREDIT,license=LICENSE)

    latest = [fact(club,code,2026) for _,club,code,_ in sides]
    prior = [fact(club,code,2025) for _,club,_,code in sides]
    if any(latest+prior):
        return dict(standings=latest,previous=prior)
