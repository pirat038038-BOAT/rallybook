"""Published African league and group results including domestic league results for cup fixtures."""
import datetime as dt
import html
from pathlib import Path
import re
import runpy
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ARCHIVE = runpy.run_path(str(HERE/'football-week-archive.py'))
AI = runpy.run_path(str(HERE/'aiscore-context.py'))
TZ = ZoneInfo('Asia/Bangkok')
GHANA_ID = '2ezk96i5e6c2kn5'
GHANA = 'https://www.aiscore.com/tournament-ghana-division-1/'+GHANA_ID+'/standings'
NIGER = 'https://www.livescores.com/football/niger/super-league/'
CURRENT = {'gha':GHANA, 'niger':NIGER}
COMPETITIONS = {
    ('Ghana','Ghana. Division 1'):'gha',
    ('Niger','Niger Cup'):'niger',
    ('Senegal','Senegal Ligue 2'):'sene',
    ('Ivory Coast','Ivory Coast Ligue 2'):'ivo',
}
COUNTRIES = {code:name for (name,_),code in COMPETITIONS.items()}
LEAGUES = {'gha':'Ghana Division One League', 'niger':'Niger Super Ligue',
           'sene':'Senegal Ligue 2', 'ivo':'Ivory Coast Ligue 2'}
ARCHIVES = {code:f'https://www.rsssf.org/tables{code[0]}/{code}2026.html' for code in COUNTRIES}
# Fixture name -> native team ID, current source team ID, exact current name,
# source group, archive name. Names are local to the reviewed competition.
# Ghana's native IDs are from the fixture feed. A missing archive name means the
# previous division, new name or promotion status has not been established.
GHANA_TEAMS = {
    'Cape Coast Ebusua Dwarfs': ('5ab3cec4494765f3ca440104', 'edq09ig9oyc4qxg', 'Cape Coast Ebusua Dwarfs', 'A', 'Cape Coast Mysterious Dwarfs'),
    'Nations': ('64c7f86e94fca712b43ef89f', 'g6763ie0wpsp7ry', 'Nations FC', 'A', 'Nations FC'),
    'Elmina Sharks': ('5ab276b5494765f3ca348d9d', 'vrqwni8gx5hdqn2', 'Elmina Sharks', 'A', 'Elmina Sharks FC'),
    'Kumasi Ebony': ('68ccfc019930a40b3c3df53d', 'o07dniew29f9knx', 'Ebony FC', 'A', 'Ebony FC'),
    'Nsuopun Fidelity': ('68ccfc019930a40b3c3df324', 'jek33iyv9whdko2', 'Nsuopun Fidelity FC', 'A', 'Nsuopun Fidelity FC'),
    'Skyy': ('63e28f5294fca712b417ac67', '34kgmin9zzu8ko9', 'Skyy FC', 'A', 'Skyy FC Daboase'),
    'Kwamo Future Stars': ('6524295394fca712b413b6c2', 'o17pji1ejra27jw', 'Future Stars FC', 'A', 'Future Stars FC'),
    'Pac Academy': ('6524295394fca712b413b6bd', 'vmqy9i6dxdu4k9r', 'Pac Academy', 'A', 'PAC Academy FC'),
    'Pro-Sports Academy': ('6aa4a5017762417de8524bdc', 'ezk96io8pncwkn5', 'Pro-Sports Academy', 'A', None),
    'Fettehman United': ('6aa4a5017762417de8524bdd', 'j374oivj3pfrqo6', 'Fettehman United', 'A', None),
    'Soccer Intellectuals': ('6524295394fca712b413b677', 'vmqy9i6rljt4k9r', 'Soccer Intellectuals FC', 'A', 'Soccer Intellectuals FC'),
    'Ebiemo': ('6aa4a5017762417de8524be0', 'g6763i4xlnip7ry', 'Ebiemo FC', 'A', None),
    'Ebiemo Nzema': ('6aa4a5017762417de8524be0', 'g6763i4xlnip7ry', 'Ebiemo FC', 'A', None),
    'King Faisal Babes': ('5abc9b93494765f3cabf0657', '2j374oi25psrqo6', 'King Faisal', 'A', 'Kumasi King Faisal FC'),
    'Rospak': ('6524295394fca712b413b7eb', 'ezk96ilr2muwkn5', 'Rospak FC', 'A', 'Sekondi Rospak FC'),
    'Koforidua Semper': ('64e4624594fca712b4c58f59', '34kgmix656u8ko9', 'Semper', 'B', 'Koforidua Semper Fi FC'),
    'Attram De Visser': ('642e3aa994fca712b449d5b3', 'jek33iodxgcdko2', 'Attram De Visser', 'B', 'Attram de Visser SC'),
    'International Allies': ('5ab3cec4494765f3ca44010c', '9gklziyrxdf17xd', 'Inter Allies', 'B', 'Inter Allies FC'),
    'Home Stars': ('6524295394fca712b413b904', 'o17pji1dyeb27jw', 'Home Stars', 'B', 'Home Stars FC'),
    'True Democracy': ('66ee621d0d8c0bfbf1162c60', '34kgmimm20t8ko9', 'True Democracy FC', 'B', 'True Democracy FC'),
    'Nania': ('5abf4f7c494765f3ca0bc8c4', 'jek33ij900cdko2', 'Nania FC', 'B', 'FC Nania'),
    'Golden Kick': ('6524295394fca712b413b7aa', '63kv9i8zmnfp7ez', 'Golden Kick SC', 'B', 'Golden Kick FC'),
    'Hakla': ('68ccfc019930a40b3c3df3ec', 'ndqmlid2olhgkve', 'Hakla SC', 'B', 'Hakla SC'),
    'WAFA': ('5ab3cec4494765f3ca4400ff', 'jek33ijyz8sdko2', 'WAFA', 'B', 'West Africa Football Academy'),
    'Okwawu United': ('6524295394fca712b413b857', 'o17pjiro6ps27jw', 'Okwawu United', 'B', 'Okwahu United SC'),
    'Accra Lions': ('6152e973f75a663f699b3165', 'l6kegip864bg75d', 'Accra Lions', 'B', 'Accra Lions FC'),
    'Accra Great Olympics': ('5ab66bcc494765f3ca64192f', '527r3ie093h87ev', 'Great Olympics', 'B', 'Great Olympics FC'),
    '7th Wave': ('6aa4a5017762417de8524bd5', 'xvkjoid4zoix793', '7th Wave', 'B', None),
    'Nukunu': ('6aa4a5017762417de8524bec', 'l6kegigomxcg75d', 'Nukunu', 'B', None),
    'Golden Warriors': ('68ccfc019930a40b3c3df554', 'j374oivoe2crqo6', 'Golden Warriors', 'B', 'Golden Warriors FC'),
    'Kotoku Royals': ('6304c7aaf75a663f6913fe33', 'jek33iex64bdko2', 'Kotoku Royals FC', 'B', None),
    'Sankara Nationals': ('68ccfc019930a40b3c3df44c', 'g6763i46wgip7ry', 'Sankara Nationals', 'C', 'Sankara Nationals FC'),
    'Real Tamale United': ('5ae00fcf494765f3ca2cbc40', 'zrkn6i9mgdcnqle', 'Real Tamale United', 'C', 'Real Tamale United'),
    'Steadfast': ('637ebfd094fca712b4280efa', 'o07dni6jv0t9knx', 'Steadfast FC', 'C', None),
    'Northern City Tamale': ('6524295394fca712b413b5f1', 'wv78xiwrglunkrj', 'Northern City', 'C', 'Northern City FC'),
    'WA Power SC': ('6524295394fca712b413b605', 'j374oiz96murqo6', 'Power FC', 'C', 'Wa Power SC'),
    'Tamale City': ('6304c7aaf75a663f6913fe36', 'o07dni0mymi9knx', 'Tamale City', 'C', 'Tamale City FC'),
    'Berekum City': ('6524295394fca712b413b5fb', 'jek33ienx0idko2', 'Berekum City', 'C', None),
    'Kalibi SC': ('6aa4a5017762417de8524bd4', 'm2q15i9vrnhm76x', 'Kalibi SC', 'C', None),
    'Victory Club Warriors': ('6524295394fca712b413b858', '34kgmix659b8ko9', 'VC Warriors', 'D', 'Victory Club Warriors FC'),
    'Yapei United': ('66ee621d0d8c0bfbf1162beb', '34kgmim009s8ko9', 'Yapei United', 'D', 'Yapei United FC'),
    'Wamanafo Mighty Royals': ('6524295394fca712b413b894', '34kgmixd3yh8ko9', 'Wamanafo Mighty Royals FC', 'D', 'Wamanafo Mighty Royals FC'),
    'Dormaa Unity': ('66ee621d0d8c0bfbf1162d0b', 'edq09i99m9i4qxg', 'Dormaa Unity SC', 'D', 'Dormaa Unity SC'),
    'Techiman Liberty Youth': ('6524295394fca712b413b660', '8lk2di8lpgf3736', 'Techiman Liberty', 'D', 'Techiman Liberty Youth'),
    'Bectero Sasana': ('6aa4a5017762417de8524bd6', 'zrkn6idx5ounqle', 'Bectero Sasana', 'D', None),
    'Eleven Wonders': ('5ab3cec4494765f3ca440102', 'ndkz6i8n0pbeq3z', 'Eleven Wonders', 'D', 'Techiman Eleven Wonders FC'),
}
CLUBS = {
    'gha': {key:(native,ident,name,'League · Group '+group,old)
            for key,(native,ident,name,group,old) in GHANA_TEAMS.items()},
    'niger': {
        'AS ZAM': (None,'AS ZAM','AS ZAM','Super Ligue','AS ZAM de Goudel (Niamey)'),
        'AS Police Niger': (None,'As Police','As Police','Super Ligue','AS Police (Niamey)'),
    },
    'sene': {
        'SONACOS': (None,None,None,None,'Sonacos BFP (Diourbel)'),
        'AS Douanes Dakar': (None,None,None,None,'AS des Douanes'),
    },
    'ivo': {
        'Africa Sports': (None,None,None,None,'Africa Sports (Abidjan)'),
        'Lanfiara FC': (None,None,None,None,'Lanfiara Sport FC (Attécoubé)'),
    },
}


def require(ok):
    if not ok:
        raise ValueError('Unverified league or group table')


def edition(stamp):
    day = stamp.astimezone(TZ).date()
    return day.year - int(day.month<7)


def identify(row,now):
    code = COMPETITIONS.get((row.get('country'),row.get('competition')))
    if (not code or edition(now)!=2026 or row.get('gender') not in ('men','',None)
            or row.get('provider')!=('Betapilive' if code=='gha' else 'MoviOdds')
            or row.get('a')==row.get('b')):
        return
    for k in ('a','b'):
        spec = CLUBS[code].get(row.get(k))
        if not spec or spec[0]!=row.get(k+'Id'):
            return
    a,b = (CLUBS[code][row[k]] for k in ('a','b'))
    if a[3]!=b[3] or (a[1] and a[1]==b[1]):
        return
    return code


def jobs(row,now):
    code = identify(row,now)
    if not code:
        return {}
    plan = {}
    if any(CLUBS[code][row[k]][-1] for k in ('a','b')):
        plan[ARCHIVES[code]] = True
    if code in CURRENT:
        plan[CURRENT[code]] = False
    return plan


def closed(raw,code):
    """Require the closed edition and author credit before splitting into groups."""
    text = html.unescape(raw.decode('latin-1')).replace('\r\n','\n')
    title = COUNTRIES[code]+' 2025/26'
    require(re.findall(r'<TITLE>(.*?)</TITLE>',text,re.S)==[title] and text.count('<H2>'+title+'</H2>')==1)
    credit = ARCHIVE['between'](text,'About this document')
    by = ('Hans Schöggl and ' if code in ('gha','ivo') else '')+'Karel Stokkermans'
    require(re.findall(r'(?m)^Authors?: ([^<\n]+)',credit)==[by] and 'and RSSSF' in credit)
    stamp, = re.findall(r'Last updated: (\d{1,2} [A-Z][a-z]{2} 2026)<BR>',credit)
    updated = dt.datetime.strptime(stamp,'%d %b %Y').date()
    section, between = ARCHIVE['section'],ARCHIVE['between']
    ranks = {}
    def add(block,size,games,scope,league=None):
        data = ARCHIVE['final_table'](block,code,2026,size,games)
        require(not ranks.keys() & data.keys())
        for name,values in data.items():
            ranks[name] = dict(league=league or LEAGUES[code],scope=scope,rank=values['rank'])
    if code=='gha':
        body = section(text,'dol','Division One League')
        zone = between(body,'<a name="zone1">Zone 1</a>', '<a name="zone2">Zone 2</a>')
        require(zone.count('Final Tables:')==1)
        for group in ('A','B'):
            rows = between(zone,'Group '+group+'\n').split('\n\n',1)[0]
            add('Final Table:\n\n'+rows,8,28,'Zone 1 · Group '+group)
        add(between(body,'<a name="zone2">Zone 2</a>','<a name="zone3">Zone 3</a>'),16,30,'Zone 2')
        add(between(body,'<a name="zone3">Zone 3</a>'),16,30,'Zone 3')
        add(section(text,'gpl','Ghana Premier League'),18,34,'Premier League','Ghana Premier League')
    elif code=='ivo':
        body = section(text,'ligue2','Ligue 2 MTN')
        for name,begin,end in (('A','2a','<a name="2b">Poule B</a>'),('B','2b','<a name="2fin">Final</a>')):
            add(between(body,f'<a name="{begin}">Poule {name}</a>',end),14,26,'Poule '+name)
    elif code=='sene':
        add(section(text,'ligue1','Ligue 1'),16,30,'Ligue 1','Senegal Ligue 1')
        add(section(text,'ligue2','Ligue 2'),16,30,'Ligue 2')
    elif code=='niger':
        add(section(text,'l1','Superligue'),16,30,'Super Ligue')
    expected = {v[-1] for v in CLUBS[code].values() if v[-1]}
    require(expected.issubset(ranks))
    return by+' / RSSSF',updated,{name:ranks[name] for name in sorted(expected)}


def niger_rows(raw,stamp):
    from lxml import html as parser
    root = parser.fromstring(raw,parser=parser.HTMLParser(encoding='utf-8',no_network=True))
    require(root.xpath('//link[@rel="canonical"]/@href')==[NIGER] and
            root.xpath('//title/text()')==['LiveScore Football - Super Ligue Live Football Scores, Niger'])
    require(root.xpath('//a[contains(@class,"isActiveElement") and text()="Total"]/@href')==
            ['/football/niger/super-league/?table=league-total'])
    # LiveScore lists fixture dates instead of a numeric season selector.
    links = root.xpath('//a[starts-with(@href,"/football/niger/super-league/?date=")]/@href')
    dates = [dt.datetime.strptime(link.split('=')[-1],'%Y%m%d').date() for link in links]
    require(dates and min(dates)==dt.date(2026,9,11) and max(dates)<dt.date(2027,7,1)
            and any(dt.timedelta()<=stamp.date()-d<=dt.timedelta(days=14) for d in dates))
    table, = root.xpath('//table')
    require(table.xpath('./thead/tr/th/@id')==['leagueTable-'+k for k in ('p','w','d','l','f','a','gd','pts')])
    rows = []
    for node in table.xpath('./tbody/tr'):
        cells = node.xpath('./td')
        require(len(cells)==10)
        # A qualification label may follow the rank inside the same cell.
        rank = int(cells[0].xpath('.//text()')[0])
        name = cells[1].text_content().strip()
        rows.append((name,name,[rank]+[int(c.text_content().strip()) for c in cells[2:]],'Super Ligue'))
    return rows


def ghana_rows(raw,checked):
    source = AI['standings_page'](raw,'football',{'leagueId':GHANA_ID},GHANA,checked)
    require(source['leagueName']=='Ghana Division 1')
    result = []
    for row in source['rows']:
        require(row['season']=='26-27' and row['seasonId']=='ndkz6izzgefpq3z')
        values = row['views']['overall']
        result.append((row['teamId'],row['name'].strip(),[values[k] for k in
                       ('rank','played','wins','draws','losses','for','against','difference','points')],row['scope']))
    return result


def current(rows,code):
    sizes = ({'League · Group '+name:count for name,count in zip('ABCD',(16,16,8,8))}
             if code=='gha' else {'Super Ligue':16})
    groups = {group:[] for group in sizes}
    require(len(rows)==sum(sizes.values())==len({r[0] for r in rows})==len({r[1] for r in rows}))
    for ident,name,values,group in rows:
        require(group in groups and isinstance(ident,str) and ident and isinstance(name,str) and name)
        require(all(type(n) in (float,int) and n==int(n) for n in values))
        rank,played,w,d,l,gf,ga,gd,pts = map(int,values)
        limit = 28 if sizes[group]==8 else 30
        require(rank==len(groups[group])+1 and min(w,d,l,gf,ga)>=0 and played==w+d+l<=limit
                and pts==3*w+d and gd==gf-ga and (not groups[group] or pts<=groups[group][-1]['points']))
        groups[group].append(dict(teamId=ident,name=name,scope=group,league=LEAGUES[code],rank=rank,
                                  played=played,wins=w,draws=d,losses=l,points=pts,difference=gd))
    approved = {}
    for group,data in groups.items():
        require(len(data)==sizes[group] and sum(r['wins']-r['losses'] for r in data)==0
                and sum(r['draws'] for r in data)%2==0 and sum(r['difference'] for r in data)==0)
        approved.update({r['teamId']:r for r in data})
    return approved


def parse(raw,url,checked,now):
    from lxml.etree import LxmlError
    require(isinstance(raw,bytes) and 0<len(raw)<=10000000 and isinstance(checked,str) and edition(now)==2026)
    at=dt.datetime.fromisoformat(checked)
    require(at.tzinfo and at<=now)
    stamp=at.astimezone(TZ)
    try:
        if url in ARCHIVES.values():
            code, = [k for k,v in ARCHIVES.items() if v==url]
            by,updated,rows=closed(raw,code)
            require(updated<=stamp.date() and now-at<=dt.timedelta(days=7))
            return dict(source=url,checkedAt=checked,provider='RSSSF',attribution=by,rows=rows)
        require(url in CURRENT.values() and stamp.date()==now.astimezone(TZ).date())
        provider='AiScore' if url==GHANA else 'LiveScore'
        rows=current(ghana_rows(raw,checked),'gha') if url==GHANA else current(niger_rows(raw,stamp),'niger')
        return dict(source=url,checkedAt=checked,provider=provider,attribution=provider,rows=rows)
    except (LxmlError,TypeError,KeyError,AttributeError,IndexError,OverflowError) as exc:
        raise ValueError('Malformed league source') from exc


def lookup(row,tables,now):
    code=identify(row,now)
    if not code:
        return
    def get(url,prior):
        page=tables.get(url)
        if not page or page.get('source')!=url:
            return [None,None]
        checked=dt.datetime.fromisoformat(page['checkedAt'])
        if (not checked.tzinfo or checked>now or now-checked>dt.timedelta(days=7)
                or not prior and checked.astimezone(TZ).date()!=now.astimezone(TZ).date()):
            return [None,None]
        result=[]
        for side in ('a','b'):
            _,ident,name,group,old=CLUBS[code][row[side]]
            if prior and not old:
                result.append(None)
                continue
            item=page['rows'].get(old if prior else ident)
            if not item or not prior and (item['name']!=name or item['teamId']!=ident
                                          or item['scope']!=group or not item['played']):
                return [None,None]
            record=dict(item,source=url,checkedAt=page['checkedAt'],provider=page['provider'],
                        attribution=page['attribution'],seasonYear=2025 if prior else 2026,
                        season='2025/2026' if prior else '2026/2027')
            if prior:
                record.update(teamId=old,name=old)
            result.append(record)
        return result
    standings=get(CURRENT.get(code),False)
    previous=get(ARCHIVES[code],True)
    if any(standings) or any(previous):
        return dict(standings=standings,previous=previous)
