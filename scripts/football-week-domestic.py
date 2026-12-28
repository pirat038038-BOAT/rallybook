"""Competition-specific joins between public football tables and season archives."""
import datetime as dt
from pathlib import Path
import re
import runpy
from zoneinfo import ZoneInfo

from lxml import html

HERE = Path(__file__).parent
TZ = ZoneInfo('Asia/Bangkok')
AI = runpy.run_path(str(HERE/'aiscore-context.py'))
LEAGUES = {
    ('Libya','Libya. Premier League'): 'lib',
    ('Sudan','Sudan. Premier League'): 'soed',
    ('Antigua and Barbuda','Antigua and Barbuda. Premier League'): 'antig',
    ('Iraq','Iraq. Stars League'): 'iraq',
    ('Jordan','Jordan League'): 'jord',
    ('Gambia','Gambian Championship. 1st Division'): 'gamb',
    ('Gambia','Gambia GFA League'): 'gamb',
    ('Uganda','Uganda. Premier League'): 'ugan',
    ('Rwanda','Rwanda. National League'): 'rwan',
    ('Tanzania','Tanzania. Premier League'): 'tanz',
    ('Mali','Mali. Premiere Division'): 'mali',
    ('Ivory Coast','Ivory Coast Championship'): 'ivo',
    ('Ethiopia','Ethiopia. Premier League'): 'ethi',
    ('Senegal','Senegal Premier League'): 'sene',
    ('Jamaica','Jamaica Premier League'): 'jam',
    ('Jamaica','Jamaica. National Premier League'): 'jam',
    ('Trinidad and Tobago','Trinidad & Tobago Premier League'): 'trin',
    ('Trinidad and Tobago','Trinidad & Tobago Pro League. Premier League'): 'trin',
    ('Israel','Israel Liga Alef North'): 'north',
    ('Israel','Israel Liga Alef South'): 'south',
    ('Israel','Israel. Liga Alef. South'): 'south',
    ('United Arab Emirates','UAE Pro League'): 'uae',
    ('United Arab Emirates','UAE. Pro League'): 'uae',
}
FOOT = {
    'mali': ('mali/premiere-division','Mali Première Division','Première Division',14),
    'ivo': ('ivory-coast/ivory-coast-ligue-1','Ivory Coast Ligue 1','Ivory Coast Ligue 1',16),
    'ethi': ('ethiopia/ethiopia-premier-league','Ethiopia Premier League','Ethiopia Premier League',18),
    'trin': ('trinidad-and-tobago/tt-pro-league','TT Pro League','TT Pro League',13),
    'north': ('israel/liga-alef-north','Israel Liga Alef North','Liga Alef North',18),
    'south': ('israel/liga-alef-south','Israel Liga Alef South','Liga Alef South',18),
}
AISCORE = {
    'lib': ('libyan-premier-league','0ndkz6izrltgq3z','Libyan Premier League',28),
    'soed': ('sudanese-premier-league','w34kgminn9s1ko9','Sudanese Premier League',10),
    'iraq': ('iraq-stars-league','1edq09im0ofyqxg','Iraq Stars League',20),
    'jam': ('jamaica-premier-league','w34kgmiy96h1ko9','Jamaica Premier League',14),
    'sene': ('senegal-premier-league','w34kgmiyrob1ko9','Senegal Premier League',16),
}
OFFICIAL = {
    'jord': ('Jordan Football Association','https://www.jfa.jo/ranking_tourn.php?id=1&title=%D8%A7%D9%84%D8%AA%D8%B1%D8%AA%D9%8A%D8%A8',10),
    'gamb': ('Gambia Football Federation','https://gambiaff.org/gff-division-one-men/',16),
    'ugan': ('Uganda Premier League','https://upl.co.ug/table/{short}-table-standings/',18),
    'rwan': ('Rwanda Premier League','https://rwandapremierleague.rw/table',18),
    'tanz': ('SoccerSTATS.com','https://www.soccerstats.com/en-gb/leagues/tanzania/premier-league/tanzania',16),
}
# Exact native fixture names -> current table name -> archived name, per league.
CLUBS = {
    'antig': [('Garden Stars','Garden Stars','Garden Stars'),('Grenades','Grenades','Grenades')],
    'lib': [('Olympic Azzaweya','Olympic Azzaweya','Al-Olympique SC (Azzaweya)'),
            ('Al-Madina','Al-Madina SC','Al-Madina SC (Tripoli)'),
            ('Al-Ittihad Misurata','Al Ittihad Misurata','Al-Ittihad SC (Misrata)'),
            ('Al-Ahly Tripoli','Al-Ahli tripoli','Al-Ahli (Tripoli)')],
    'soed': [('Al Mirghani','Al Mirghani Club Kassala','Al-Merghani (Kassala)'),
             ('Al-Gash Kassala','Al Gash SC Kassala',None)],
    'jord': [('Al-Arabi Irbid','العربي',None),('Al-Hussein SC','الحسين','Al-Hussein'),
             ('Al-Wehdat','الوحدات','Al-Wahdat'),('Al-Jazeera','الجزيرة','Al-Jazeera'),
             ("Al-Baqa'a",'البقعة',"Al-Buq'aa"),('Shabab Al Ordon','شباب الأردن','Shabab Al-Ordon Al-Qadisiya'),
             ('Al Faisaly Amman','الفيصلي','Al-Faysali'),('Al Salt','السلط','Al-Salt')],
    'jam': [
        ('Montego Bay United','Montego Bay Utd','Montego Bay United'),
        ('Racing United','Racing United','Racing United FC'),
        ('Portmore United','Portmore United','Portmore United FC'),
        ('Mount Pleasant FA','Mount Pleasant FA','Mount Pleasant FA'),
        ('Dunbeholden FC','Dunbeholden FC','Dunbeholden FC'),
        ('Arnett Gardens','Arnett Gardens','Arnett Gardens FC'),
        ('Chapelton Maroons FC','Chapelton','Chapelton Maroons FC'),
        ('Tivoli Gardens','Tivoli Gardens','Tivoli Gardens FC'),
        ('Cavalier','Cavalier FC','Cavalier FC'),
        ('Molynes United','Molynes United','Molynes United FC'),
        ('Tru Juice','Tru-Juice FC','Tru Juice SC'), ('Humble Lions','Humble Lions','Humble Lion FC')],
    'gamb': [
        ('Gambia Ports Authority','GAMBIA PORTS AUTHORITY FC','Gambia Ports Authority'),
        ('TMT','TMT FC','Today Makes Tomorrow FC'), ('Bombada','BOMBADA FC','Bombada (Brikama)'),
        ('Bombada FC','BOMBADA FC','Bombada (Brikama)'), ('Banjul Hawks','HAWKS FC','Hawks'),
        ('Hawks FC','HAWKS FC','Hawks'), ('Hart Academy','HART FC','Hart Academy FC (Soma)'),
        ('Gambian Dutch Lions','GAMBIAN DUTCH LIONS FC','The Gambian Dutch Lions (Faraba)')],
    'mali': [
        ('Stade Malien','Stade Malien Bamako','Stade Malien (Bamako)'),
        ('Djoliba AC Bamako','Djoliba','Djoliba Athlétic Club (Bamako)'),
        ('AS Bakaridjan','Bakaridjan','AS Bakaridjan de Barouéli (Ségou)'),
        ('Afrique Football Elite','Afrique Football Élite','Afrique Football Elite (Bamako)'),
        ('CS Bamako','Centre Sportif Bamako','Centre Sportif de Bamako'), ('AS Kayes','AS Kayes','AS Kayes')],
    'ivo': [('AFAD Djekanou','AFAD','Acad. F. Amadou Diallo (Djékanou)'),('Mouna','Mouna','Mouna FC (Agbaou)')],
    'ethi': [('Ethiopian Insurance','Ethiopian Medhin','Ethiopia Medhin FC')],
    'sene': [('ASC Jaraaf','ASC Jaraaf','ASC Jaraaf'),('Generation Foot','Generation Foot','Génération Foot')],
    'trin': [
        ('Defence Force FC','Defence Force','Defence Force'),
        ('Defence Force','Defence Force','Defence Force'),
        ('Police Saint James','Police','Miscellaneous Police FC'),('Police FC TT','Police','Miscellaneous Police FC'),
        ('Central FC','Central','Central FC'), ('La Horquetta Rangers FC','La Horquetta Rangers','La Horquetta Rangers'),
        ('San Juan Jabloteh','San Juan Jabloteh','San Juan Jabloteh'), ('1976 Phoenix','Phoenix','1976 FC Phoenix'),
        ('Carnbee Mt Pleasant SC','Carnbee/Mt. Pleasant',None),
        ('Morvant Caledonia Utd','Morvant Caledonia United','Caledonia AIA')],
    'ugan': [('NEC Bugolobi','NEC FC','NEC FC'),('Vipers','Vipers SC','Vipers SC'),
             ('Kampala Capital City Authority','KCCA FC','KCCA FC'),('Kitara','Kitara FC','Kitara FC')],
    'rwan': [('Musanze','MUSANZE FC','Musanze FC'),('Bugesera','BUGESERA FC','Bugesera FC')],
    'tanz': [('Namungo','Namungo','Namungo FC'),('Singida Black Stars','Singida Black Stars','Singida Black Stars'),
             ('Kagera Sugar','Kagera Sugar','Kagera Sugar FC'),('Pamba Jiji','Pamba','Pamba Jiji FC')],
    'north': [('Hapoel Beit Shean Mesilot','Hapoel Beit Shean','Hapoel Beit Shean Mesilot'),
              ('Ironi Nesher','Ironi Nesher','Ironi Nesher')],
    'south': [('Hapoel Mahane Yehuda','Hapoel Mahane Yehuda FC','Hapoel Mahane Yehuda'),
              ('Maccabi Kiryat Malakhi','Maccabi Ironi Kiryat Malachi','Macabi Qiryat Malakhei Irony'),
              ('Maccabi Yavne','Maccabi Yavne','Maccabi Yavne'),
              ('Hapoel Azor','Hapoel Azor','Hapoel Azur'),
              ('Maccabi Ashdod','Maccabi Ashdod','Football Club Maccabi Ironi Ashdod'),
              ('Tzeirey Tira','Tzeirey Tira','Football Club Tzeirey Tira')],
}
# Club records only. The calendar and kickoff continue to come from the daily board.
# Betapilive name -> Betapilive ID, AiScore ID, exact table name, RSSSF archive name.
IRAQ = {
    'Al-Gharraf': ('68bd064a9930a40b3c30c431','vmqy9irddwt4k9r','Al Gharraf','Al-Gharraf (Dhi Qar)'),
    'Al-Karma': ('66eaca7d0d8c0bfbf1ca782b','o17pji1wevc27jw','Al Karma','Al-Karmah'),
    'Al-Karkh SC': ('5abf4ed6494765f3ca08a70f','ndqmlix0rlbgkve','Al Karkh','Al-Karkh (Baghdad)'),
    'Zakho': ('5aba5519494765f3ca915708','j374oi1z22frqo6','Zakho SC','Zakho (Zakho)'),
    'Naft Maysan': ('5ab9f5df494765f3ca899b72','wv78xipln4fnkrj','Naft Missan','Nafit Maysan (Amara)'),
    'Karbala': ('5abcf3f9494765f3cadee7d5','edq09im5yws4qxg',"Karbala'a",None),
    'Ghaz Al-Shamal': ('676f17300d8c0bfbf16a1c54','edq09igrmni4qxg','Ghaz Al Shamal',None),
    'Diyala': ('5ae00ff4494765f3ca2e5db8','ezk96in8r1uwkn5','Diyala','Diyala (Baquba)'),
    'Duhok': ('5abf4ed1494765f3ca088701','o07dnid1v0t9knx','Duhok SC','Duhok (Duhok)'),
    'Al-Kahrabaa': ('5abb9523494765f3caa4b7b5','jr7owil6l6c3q0e','Al-Kahraba Club','Kahrabaa (Baghdad)'),
}
CLUBS['iraq'] = [(a,b,c) for a,(_,_,b,c) in IRAQ.items()]
GROUP_IDS = {
    'lib': {
        'Al-Ahly Tripoli': ('5ab13149494765f3ca253063','ezk96inzgxuwkn5'),
        'Al-Madina': ('6765a4b50d8c0bfbf1c47fe8','ndkz6izxr4aeq3z'),
        'Olympic Azzaweya': ('5ab51508494765f3ca52d89c','o17pjiro29c27jw'),
        'Al-Ittihad Misurata': ('653794fa94fca712b4051c3b','vmqy9ipj5mt4k9r')},
    'soed': {
        'Al Mirghani': ('5abc9ce8494765f3cac89ce5','34kgmixr5ou8ko9'),
        'Al-Gash Kassala': ('6b082d6dcdd963bcfc3c03b1','vmqy9ir216h4k9r')},
    'antig': {
        'Garden Stars': ('655e187c94fca712b4bc9e46','Garden Stars'),
        'Grenades': ('5ae01118494765f3ca3678d1','Grenades')},
}
METRICS = ('rank','played','wins','draws','losses','goalsFor','goalsAgainst','goalDifference','points')

def require(ok):
    if not ok:
        raise ValueError('Unverified football standings')


def validate(data, size):
    rows = []
    for ident, name, values in data:
        require(isinstance(ident,str) and ident and isinstance(name,str) and name and len(values)==9)
        require(all(type(x) in (int,float) and int(x)==x for x in values))
        rank, played, wins, draws, losses, gf, ga, gd, pts = values
        require(rank==len(rows)+1 and played==wins+draws+losses and min(wins,draws,losses,gf,ga)>=0
                and gd==gf-ga and pts==3*wins+draws)
        rows.append(dict(zip(METRICS,map(int,values)),teamId=ident,name=name))
    require(len(rows)==size==len({r['teamId'] for r in rows})==len({r['name'] for r in rows})
            and sum(r['wins']-r['losses'] for r in rows)==sum(r['goalDifference'] for r in rows)==0
            and sum(r['draws'] for r in rows)%2==0)
    return rows


def text(node):
    return ' '.join(node.text_content().split())


def current_table(raw, key, year, source, checked):
    if key in AISCORE:
        _, lid, title, size = AISCORE[key]
        table = AI['standings_page'](raw,'football',{'leagueId':lid},source,checked)
        require(table['leagueName']==title)
        data = []
        for item in table['rows']:
            require(item['season']==f'{year%100:02d}-{(year+1)%100:02d}' and item['scope']==('East' if key=='soed' else 'League'))
            values = item['views']['overall']
            data.append((item['teamId'],item['name'],[values[k] for k in
                         ('rank','played','wins','draws','losses','for','against','difference','points')]))
        return 'AiScore', validate(data,size)
    if key in OFFICIAL and key!='gamb':
        parser = runpy.run_path(str(HERE/'football-week-federations.py'))['parse']
        return OFFICIAL[key][0],validate(parser(raw,key,year),OFFICIAL[key][2])
    root = html.fromstring(raw,parser=html.HTMLParser(encoding='UTF-8',no_network=True))
    require(root.xpath('//link[@rel="canonical"]/@href')==[source])
    data = []
    if key=='gamb':
        require(root.xpath('//option[@selected]/@value')==[f'{year}-{year+1}']
                and root.xpath('//title/text()')==['GFF Division One League (Men) - THE GFF | Official Website'])
        table, = root.xpath('//table[.//tr[@class="fm-standing-row"]]')
        require(text(table.xpath('.//tr')[0])=='#TeamPWDLGFGAGDPtsForm')
        for tr in table.xpath('.//tr[@class="fm-standing-row"]'):
            cells = tr.xpath('./td')
            url, = cells[1].xpath('a/@href')
            require(re.fullmatch(r'https://gambiaff\.org/team/\?team_id=[A-Za-z0-9-]{36}',url))
            data.append((url.split('=')[1],text(cells[1]),[int(text(c)) for c in cells[:1]+cells[2:10]]))
        return OFFICIAL[key][0],validate(data,16)
    _, title, label, size = FOOT[key]
    require(root.xpath('//title/text()')==[f'{title} {year}/{(year+1)%100:02d} Stats | FootyStats'])
    table, = root.xpath('//div[@data-lgo-tbl and @role="table"]')
    require(table.get('aria-label')==label+' table'
            and [text(c) for c in table[0][:11]]==['#','','Team','MP','W','D','L','GF','GA','GD','Pts'])
    for row in table.xpath('./div[@data-lgo-rows]/div[@role="row"]'):
        href, = row[2].xpath('.//a/@href')
        require(re.fullmatch(r'/clubs/[^/?#]+-[0-9]+',href))
        data.append((href.rsplit('-',1)[1],text(row[2]),[int(text(c)) for c in row[:1]+row[3:11]]))
    return 'FootyStats',validate(data,size)

ARCHIVE = runpy.run_path(str(HERE/'football-week-archive.py'))


def urls(key, year):
    current = recent = None
    if key=='antig':
        current = f'https://www.rsssf.org/tablesa/antig{year+1}.html'
    elif key in FOOT:
        current = 'https://footystats.org/'+FOOT[key][0]
    elif key in AISCORE:
        slug, lid, _, _ = AISCORE[key]
        current = f'https://www.aiscore.com/tournament-{slug}/{lid}/standings'
    elif key in OFFICIAL:
        current = OFFICIAL[key][1].format(short=f'{year}-{(year+1)%100:02d}')
    if key in ARCHIVE['ARCHIVE']:
        recent = f"https://www.rsssf.org/tables{ARCHIVE['ARCHIVE'][key]}{year}.html"
    elif key in ARCHIVE['IFA']:
        recent = ARCHIVE['israel_url'](key,year)
    return current, recent


def antigua(raw,year,checked):
    text = raw.decode('latin-1').replace('\r\n','\n')
    title = f'Antigua and Barbuda {year}/{(year+1)%100:02d}'
    require(text.count('<TITLE>'+title+'</TITLE>')==text.count('<H2>'+title+'</H2>')==1)
    section = ARCHIVE['section'](text,'premier','Premier Division')
    credit = ARCHIVE['between'](text,'About this document')
    require(re.findall(r'(?m)^Authors?: ([^<\n]+)',credit)==['Karel Stokkermans'] and 'and RSSSF' in credit)
    stamp, = re.findall(r'Last updated: (\d{1,2} [A-Z][a-z]{2} \d{4})<BR>',credit)
    updated = dt.datetime.strptime(stamp,'%d %b %Y').date()
    require(dt.timedelta()<=checked.date()-updated<=dt.timedelta(days=14))
    copies = [part.strip().split('\n\n',1)[0] for part in re.split('(?m)^Table: *$',section)[1:]]
    require(len(copies)==2 and copies[0].split()==copies[1].split())
    data = []
    for line in copies[-1].splitlines():
        match = ARCHIVE['ROW'].fullmatch(line)
        require(match)
        rank, name, games, w, d, l, gf, ga, pts, _ = match.groups()
        data.append((name,name,list(map(int,(rank,games,w,d,l,gf,ga,int(gf)-int(ga),pts)))))
    return updated.isoformat(),validate(data,10)


def parse(raw,key,year,checked,now,previous=False):
    stamp = dt.datetime.fromisoformat(checked)
    require(stamp.tzinfo and stamp<=now and 0<len(raw)<=10_000_000)
    source = urls(key,year)[int(previous)]
    require(source)
    if previous and key in ARCHIVE['IFA']:
        provider, rows = ARCHIVE['israel_table'](raw,key,year)
        return dict(source=source,provider=provider,attribution=provider,rows=rows,checkedAt=checked,
                    previous=True,seasonYear=year-1,leagueId=key)
    if previous:
        credit, rows = ARCHIVE['archive_table'](raw,key,year)
        return dict(source=source,provider='RSSSF',attribution=credit,rows=rows,checkedAt=checked,
                    previous=True,seasonYear=year-1,leagueId=key)
    require(stamp.astimezone(TZ).date()==now.astimezone(TZ).date())
    if key=='antig':
        updated, rows = antigua(raw,year,stamp.astimezone(TZ))
        return dict(source=source,provider='RSSSF',attribution='Karel Stokkermans / RSSSF',rows=rows,
                    checkedAt=checked,asOf=updated,previous=False,seasonYear=year,leagueId=key)
    provider, rows = current_table(raw,key,year,source,checked)
    return dict(source=source,provider=provider,attribution=provider,rows=rows,checkedAt=checked,
                previous=False,seasonYear=year,leagueId=key)


# Exact FootyStats club IDs mapped to the reviewed IFA league and team IDs.
IFA_IDENTITIES = {
    '672915':('north',5859), '2415':('north',5966),
    '2419':('south',1002), '672918':('south',1121), '673964':('south',7066),
    '673517':('south',2261), '673525':('south',6922), '672940':('southB',2256),
}


def israel_previous(standing, name, key, year, tables, now):
    ident = standing['teamId']
    league, club = IFA_IDENTITIES.get(ident,(None,None))
    if (not club or ARCHIVE['IFA_CLUBS'][club]!=name or standing['provider']!='FootyStats'
            or (league!=key and (key,league)!=('south','southB'))):
        return
    url = ARCHIVE['israel_url'](league,year)
    table = tables.get(url) if url else None
    if (not table or table.get('source')!=url or table.get('leagueId')!=league
            or table.get('provider')!='Israel Football Association' or table.get('previous') is not True
            or table.get('seasonYear')!=year-1 or dt.datetime.fromisoformat(table['checkedAt'])>now):
        return
    prior = table['rows'].get(name)
    if not prior or not 1<=prior['rank']<=16:
        return
    round_no = ARCHIVE['IFA'][league][1]
    result = dict(provider=table['provider'],source=url,attribution=table['attribution'],
                  checkedAt=table['checkedAt'],seasonYear=year-1,season=f'{year-1}/{year}',
                  league=standing['league'],rank=prior['rank'],scope=f'ตารางรอบที่ {round_no}',
                  teamId=ident,sourceTeamId=ident,name=name,basis='closed_same_league_verified_team')
    if league=='southB':
        result.update(league=prior['division'],currentLeague=standing['league'],priorTier=4,currentTier=3,
                      country='Israel',basis='closed_adjacent_league_verified_team')
    return result


def lookup(row,day,now,tables,existing=None):
    key = LEAGUES.get((row.get('country'),row.get('competition')))
    year = int(day[:4])-int(int(day[5:7])<7)
    url, prior_url = urls(key,year)
    table, closed = tables.get(url), tables.get(prior_url)
    if key=='iraq':
        prior_url = f'https://www.rsssf.org/tablesi/iraq{year}.html'
        closed = tables.get(prior_url)
        if closed:
            closed = dict(closed,rows={r['name']:r for r in closed['rows']})
    if key=='uae':
        if not closed or not existing:
            return
        pair=existing['standings']
        table=pair[0]
        url=table['source']
        if not all(s['provider']=='Wikipedia' and s['seasonYear']==year and s['source']==url
                   and s['league']==row['competition'] for s in pair):
            return
        archives={'Hatta_Club':'Hatta','United_FC_(Dubai)':'Dubai United'}
    else:
        if not table:
            return
        pair=[]
        archives={}
        names = {a:(b,c) for a,b,c in CLUBS.get(key,[])}
        for side in ('a','b'):
            club, prior_name = names.get(row[side],(row[side],None))
            hits = [v for v in table['rows'] if v['name']==club]
            if len(hits)!=1 or not hits[0]['played']:
                return
            t = hits[0]
            if key=='iraq' and (row.get('provider')!='Betapilive'
                    or IRAQ.get(row[side],())[:2]!=(row.get(side+'Id'),t['teamId'])):
                return
            if key in GROUP_IDS and (row.get('provider')!='Betapilive'
                    or GROUP_IDS[key].get(row[side])!=(row.get(side+'Id'),t['teamId'])):
                return
            archives[t['teamId']] = prior_name
            values = {k:t[k] for k in ('rank','played','wins','draws','losses','points')}
            values.update({'for':t['goalsFor'],'against':t['goalsAgainst'],'difference':t['goalDifference']})
            pair.append(dict(t,provider=table['provider'],source=url,attribution=table['attribution'],
                             seasonYear=year,season=f'{year}/{year+1}',league=row['competition'],scope=row['competition'],
                             checkedAt=table['checkedAt'],basis='published_league_table',views={'overall':values}))
    for team in pair:
        if key=='lib':
            team['scope']='อันดับรวม 28 ทีมตาม AiScore'
        elif key=='soed':
            team['scope']='กลุ่มตะวันออก'
        elif key=='antig':
            team.update(scope='Premier Division · ข้อมูลถึง '+table['asOf'],asOf=table['asOf'])
    ids = [s['teamId'] for s in pair]
    if len(set(ids))!=2:
        return
    previous = []
    for s in pair:
        name=archives.get(s['teamId'])
        if key in ARCHIVE['IFA']:
            previous.append(israel_previous(s,name,key,year,tables,now))
            continue
        old = closed['rows'].get(name) if closed and name else None
        if not old:
            previous.append(None)
            continue
        target = dict(provider='RSSSF',source=prior_url,attribution=closed['attribution'],checkedAt=closed['checkedAt'],
                      seasonYear=year-1,season=f'{year-1}/{year}',league=row['competition'],rank=old['rank'],
                      scope='ตารางลีกก่อนเพลย์ออฟ' if key=='jam' else '',teamId=s['teamId'],sourceTeamId=s['teamId'],
                      name=name,basis='closed_same_league_verified_team')
        if key=='lib':
            target.update(scope='รอบสุดท้าย กลุ่ม 1')
        elif key=='soed':
            target.update(scope='ฤดูกาล 2026 กลุ่มตะวันออก',season='2026')
        if old.get('division'):
            target.update(league=old['division'],currentLeague=row['competition'],priorTier=2,currentTier=1,
                          country=row['country'],scope='',basis='closed_adjacent_league_verified_team')
        previous.append(target)
    if key=='uae' and not any(previous):
        return
    return dict(source=url,sourceTeamIds=ids,checkedAt=table['checkedAt'],standings=pair,previous=previous,
                priorOnly=key=='uae')
