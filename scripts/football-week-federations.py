"""Current league tables from Uganda UPL, Rwanda RPL, Jordan FA and Tanzania SoccerSTATS."""
import datetime as dt
import json
import re

TANZ_PATH = '/en-gb/leagues/tanzania/premier-league/tanzania'
URLS = {
    'jord': 'https://www.jfa.jo/ranking_tourn.php?id=1&title=%D8%A7%D9%84%D8%AA%D8%B1%D8%AA%D9%8A%D8%A8',
    'ugan': 'https://upl.co.ug/table/2026-27-table-standings/',
    'rwan': 'https://rwandapremierleague.rw/table',
    'tanz': 'https://www.soccerstats.com'+TANZ_PATH,
}
TITLES = {
    'jord': 'الاتحاد الأردني لكرة القدم - الدوري الأردني للمحترفين - CFI - جدول ترتيب الأندية',
    'ugan': '2026/27 Table Standings - Uganda Premier League - Official Website',
    'rwan': 'Rwanda Premier League Table 2026-2027 – Standings & Results',
    'tanz': 'TANZANIA - Premier League - League table, stats, results and team performance analysis',
}

# JFA publishes club names in Arabic without team hyperlinks. Local keys are
# scoped to this league and verified against its 2026–27 entries.
JORDAN = {
    'الفيصلي': 'al-faisaly', 'الحسين': 'al-hussein', 'الرمثا': 'al-ramtha',
    'الوحدات': 'al-wehdat', 'العربي': 'al-arabi-irbid', 'الجزيرة': 'al-jazeera',
    'السلط': 'al-salt', 'البقعة': 'al-baqaa', 'شباب الأردن': 'shabab-al-ordon',
    'دوقرة': 'doqara',
}


def require(condition):
    if not condition:
        raise ValueError('Unverified football standings')


def text(element):
    return ' '.join(element.text_content().split())


def one(nodes):
    require(len(nodes)==1)
    return nodes[0]


def slug(name):
    require(re.fullmatch(r"[A-Za-z0-9]+(?:[ '-][A-Za-z0-9]+)*", name))
    return re.sub("[ ']", '-', name.lower())


def values(cells):
    numbers = [text(cell).replace('−','-') for cell in cells]
    require(len(numbers)==9 and all(re.fullmatch(r'[+-]?[0-9]{1,3}', v) for v in numbers))
    return [int(v) for v in numbers]


def jordan(root):
    # JFA has no canonical link. Require federation and competition metadata,
    # its current season selector and the standings tab (not top scorers).
    require(root.xpath('//meta[@name="Copyright"]/@content')==['Jordan Football Association'])
    season = one(root.xpath('//select[@id="idseasons" and @name="idseasons"]'))
    options = season.xpath('./option')
    require([(o.get('value'),text(o)) for o in options[:2]]==[('94','2026'),('74','2025')]
            and season.xpath('./option[@selected]') in ([],options[:1]))
    selected = one(root.xpath('//select[@id="tart" and @name="tart"]/option[@selected]'))
    require(selected.get('value')=='0' and text(selected)=='الترتيب')
    table = one(root.xpath('//table[@class="tabletart"]'))
    require(table.xpath('ancestor::div[@id="navagetor"]'))
    rows = table.xpath('./tbody/tr|./tr')
    require(rows and [text(c) for c in rows[0].xpath('./td')]==
            ['', 'الفريق','لعب','فوز','تعادل','خسارة','له','عليه','الفارق','النقاط',''])
    result, seen = [], set()
    for row in rows[1:]:
        cells = row.xpath('./td')
        require([c.get('class') for c in cells]==['tdnum1','tdteam1']+['tdplayed1']*7+['tdplayed2','tdsp1'])
        name = text(one(cells[1].xpath('./span[@class="textgsr"]')))
        logo = one(cells[1].xpath('./img[@class="tdimg"]/@src'))
        require(name==text(cells[1]) and name in JORDAN and not text(cells[-1]) and logo not in seen
                and re.fullmatch(r'https://www\.jfa\.jo/images/team1/[a-f0-9]+\.png',logo))
        seen.add(logo)
        result.append((JORDAN[name], name, values(cells[:1]+cells[2:10])))
    return result


def uganda(root):
    table = one(root.xpath('//table[contains(concat(" ", normalize-space(@class), " "), " sp-league-table ")'
                           ' and ./thead/tr/th[10]]'))
    require([text(c) for c in table.xpath('./thead/tr/th')]=='Pos Club P W D L F A GD Pts'.split())
    result = []
    for row in table.xpath('./tbody/tr'):
        cells = row.xpath('./td')
        require(len(cells)==10 and [c.get('data-label') for c in cells]=='Pos Club P W D L F A GD Pts'.split())
        a = one(cells[1].xpath('./a'))
        name = text(a)
        key = slug(name)
        require(text(cells[1])==name and a.get('href')=='https://upl.co.ug/team/'+key+'/')
        result.append((key,name,values(cells[:1]+cells[2:])))
    return result


def rwanda(root):
    require(root.xpath('//select[@name="season"]/option[@selected]/@value')==['ongoing']
            and root.xpath('//select[@name="round"]/option[@selected]/@value')==['all']
            and root.xpath('//select[@name="season"]/option[normalize-space()="2026-2027"]'))
    board = one(root.xpath('//div[@class="tvt-board"]'))
    header = one(board.xpath('./div[@class="tvt-row tvt-head"]'))
    require(text(one(header.xpath('.//span[@class="tvt-league"]')))=='Rwanda Premier League'
            and [text(c) for c in header.xpath('./span')]==['','P','W','D','L','GF','GA','GD','PTS','Last 5','Next 3'])
    result = []
    for row in board.xpath('./div[not(@class="tvt-row tvt-head")]'):
        cells = row.xpath('./span')
        require(len(cells)==13 and cells[0].get('class')=='tvt-pos' and cells[1].get('class')=='tvt-name'
                and cells[2].get('class')=='tvt-seam' and cells[10].get('class')=='tvt-pts')
        name = text(one(cells[1].xpath('./b[@class="tvt-nm"]')))
        require(name==text(cells[1])==cells[1].get('title')
                and row.xpath('./img[@class="tvt-crest"]/@alt')==[name+' logo'])
        # The public RPL board has no club codes. This local key is only
        # unique within the league. The caller also matches the exact name.
        result.append((slug(name),name,values(cells[:1]+cells[3:11])))
    return result


def verify_schedule(root, standings, year):
    """The Tanzania page has no year in its title. Verify its entire dated season."""
    data = one([line for script in root.xpath('//script[contains(.,"const rawMatches = ")]')
                for line in script.text_content().splitlines() if line.strip().startswith('const rawMatches = ')])
    matches = json.loads(data.strip().removeprefix('const rawMatches = ').removesuffix(';'))
    require(isinstance(matches,list) and len(matches)==16*15)
    names = {int(i):n for i,n,_ in standings}
    stats = {i:[0]*5 for i in names}
    seen, years, stages = set(), set(), set()
    for m in matches:
        require(isinstance(m,dict) and m['StageName']=='Regular Season' and m['lge_match_isawarded']==0)
        stages.add(m['StageID'])
        kickoff = dt.datetime.strptime(m['lge_match_kickoffdatetime'], '%Y-%m-%d %H:%M:%S')
        require(dt.datetime(year,7,1)<=kickoff<dt.datetime(year+1,7,1))
        years.add(kickoff.year)
        a, b = m['lge_match_team1id'], m['lge_match_team2id']
        require(a!=b and (a,b) not in seen and names[a]==m['Team1Name'] and names[b]==m['Team2Name'])
        seen.add((a,b))
        x,y = m['lge_match_t1_goals'],m['lge_match_t2_goals']
        if m['lge_match_statusid'] in (1,2):
            require(x is None and y is None)
            continue
        require(m['lge_match_statusid']==3 and type(x) is int and type(y) is int and min(x,y)>=0)
        for club, gf, ga in ((a,x,y),(b,y,x)):
            record = stats[club]
            record[0 if gf>ga else 1 if gf==ga else 2] += 1
            record[3] += gf
            record[4] += ga
    require(years=={year,year+1} and len(stages)==1)
    require(all(stats[int(ident)]==data[2:7] for ident,_,data in standings))


def tanzania(root, year):
    table = one(root.xpath('//table[@id="leagueTable"]'))
    require([text(c) for c in table.xpath('./thead/tr/th')][:11]=='# Team GP Pts W D L GF GA GD Pts'.split())
    result = []
    for row in table.xpath('./tbody/tr'):
        if row.get('class')=='standings-bar-row' and not text(row):
            continue
        if row.get('class')=='standings-avg-row' and not row.get('data-team-id') and text(row).startswith('Average '):
            continue
        cells = row.xpath('./td')
        ident = row.get('data-team-id','')
        require(len(cells)>=11 and re.fullmatch(r'[1-9][0-9]{0,8}',ident) and text(cells[3])==text(cells[10]))
        a = one(cells[1].xpath('./a'))
        name = text(a)
        require(name==text(cells[1]) and a.get('href')==TANZ_PATH+'/teams/'+slug(name)+'/'+ident)
        result.append((ident,name,values(cells[:1]+cells[2:3]+cells[4:11])))
    verify_schedule(root,result,year)
    return result


def parse(raw, key, year):
    """Return (league-scoped id, exact name, [rank, P, W, D, L, GF, GA, GD, points])."""
    from lxml import etree, html
    require(isinstance(raw,(bytes,str)) and 0<len(raw)<=4_000_000 and key in URLS and year==2026)
    try:
        root = html.fromstring(raw, parser=html.HTMLParser(encoding='UTF-8', no_network=True))
        canonical = root.xpath('//link[@rel="canonical"]/@href')
        require((canonical==[URLS[key]] or (key=='jord' and not canonical))
                and text(one(root.xpath('//title')))==TITLES[key])
        readers = {'jord':jordan,'ugan':uganda,'rwan':rwanda}
        rows = tanzania(root,year) if key=='tanz' else readers[key](root)
    except (KeyError, IndexError, TypeError, RecursionError, etree.ParserError) as exc:
        raise ValueError('Invalid football source') from exc
    size = {'tanz':16,'jord':10,'ugan':18,'rwan':18}[key]
    require(len(rows)==len({i for i,_,_ in rows})==len({n.casefold() for _,n,_ in rows})==size)
    for pos, (_,_,record) in enumerate(rows, 1):
        rank,p,w,d,l,gf,ga,gd,pts = record
        require(rank==pos and 0<p<=2*(size-1) and min(w,d,l,gf,ga)>=0
                and p==w+d+l and gf-ga==gd and pts==3*w+d and (pos==1 or rows[pos-2][2][-1]>=pts))
    require(sum(r[2]-r[4] for _,_,r in rows)==0 and sum(r[3] for _,_,r in rows)%2==0
            and sum(r[7] for _,_,r in rows)==0)
    return rows
