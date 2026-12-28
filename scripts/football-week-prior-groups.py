"""Verified 2025–26 group standings for Samaleswari and Qamishli Sport."""
import datetime as dt
from pathlib import Path
import re
import runpy

L = runpy.run_path(str(Path(__file__).with_name('football-week-league-source.py')))
text = L['text']
TITLES = {'India':'2025–26_I-League_3', 'Syria':'Qamishli_Sport'}
INDIAN_IDS = {'TRAU_FC', 'Samaleswari_SC', 'Zinc_Football', 'Clube_de_Salgaocar', 'Mumbay_FC'}
IFL = 'https://indianfootballleague.in/points-table/3rd-division-league/'


def urls(year):
    if year != 2026:
        return {}
    return {country:L['source_url'](title) for country,title in TITLES.items()}


def check(condition):
    if not condition:
        raise ValueError('Unverified prior group')


def one(elements):
    check(len(elements)==1)
    return elements[0]


def india(root):
    """Use the club's Group B position, never the cross-group runners-up table."""
    table = one(root.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," wikitable ")'
                           ' and preceding::h2[1][@id="Group_stage"] and preceding::h3[1][@id="Group_B"]]'))
    notes = one(table.xpath('following-sibling::*[1]'))
    check(text(notes).startswith('Source: IFL') and notes.xpath('.//a/@href')[:1]==[IFL])
    rows = table.xpath('./tr|./tbody/tr')
    check(len(rows)==6 and [text(c) for c in rows[0].xpath('./th')][:10] ==
          'Pos Team Pld W D L GF GA GD Pts'.split())
    teams = L['parse_rows'](rows[1:])
    ids = [t['teamId'] for t in teams]
    check(set(ids)==INDIAN_IDS and all(t['played']==4 for t in teams))
    check(all(a['points']>b['points'] for a,b in zip(teams,teams[1:])))
    # Each of the ten matches appears once in this table's results grid.
    # Reconstruct the five records and require agreement with the published ranks.
    check(rows[0].xpath('./th//a/@href')==[L['source_url'](i) for i in ids])
    stats = [[0]*5 for _ in teams]
    games = set()
    for home,row in enumerate(rows[1:]):
        cells = row.xpath('./td|./th')
        check(len(cells) in (16,17))
        for away,cell in enumerate(cells[-5:]):
            value = text(cell)
            if not value:
                continue
            score = re.fullmatch(r'([0-9]{1,2})–([0-9]{1,2})',value)
            key = tuple(sorted((home,away)))
            check(score and home!=away and key not in games)
            games.add(key)
            a,b = map(int,score.groups())
            for i,gf,ga in ((home,a,b),(away,b,a)):
                stats[i][0 if gf>ga else 1 if gf==ga else 2] += 1
                stats[i][3] += gf
                stats[i][4] += ga
    check(len(games)==10)
    for row,team in zip(stats,teams):
        check(row==[team[k] for k in ('wins','draws','losses','goalsFor','goalsAgainst')]
              and team['points']==team['wins']*3+team['draws'])
    club = one([t for t in teams if t['teamId']=='Samaleswari_SC' and t['name']=='Samaleswari'])
    return dict(teamId=club['teamId'],name=club['name'],rank=club['rank'],scope='Group B',
                league='I-League 3',priorTier=4,currentTier=2)


def references(root, prefix, expected):
    paragraph = one([p for p in root.xpath('//p') if text(p).startswith(prefix)])
    links = set()
    for ref in paragraph.xpath('.//sup/a/@href'):
        if re.fullmatch(r'#cite_note-[0-9]+',ref):
            note = one(root.xpath('//li[@id=$ref]',ref=ref[1:]))
            links.update(note.xpath('.//a/@href'))
    check(expected <= links)


def syria(root):
    """The season entry is on the club article, with the former name and promotion documented."""
    box = one(root.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," infobox ")]'))
    row = one(box.xpath('.//tr[th[normalize-space(.)="2025–26"]]'))
    division = one(row.xpath('./td'))
    check(division.xpath('./a/@href')==[L['source_url']('Syrian_First_Division')])
    place = re.fullmatch(r'Syrian First Division – Group 2, (1)st of 5 \(promoted\)',text(division))
    check(place and box.xpath('.//tr[th[normalize-space(.)="League"]]/td/a/@href')==
          [L['source_url']('Syrian_Premier_League')])
    references(root, 'On 11 June 2026, Al-Hilal achieved promotion to the Syrian Premier League',
               {'https://hawarnews.com/ar/142763','https://www.kurdistan24.net/ar/story/919679'})
    references(root, 'On 14 August 2026, Al-Hilal officially rebranded to Qamishli Sport,',
               {'https://ronahi.tv/ar/archives/349047',
                'https://english.kurd-online.com/al-hilal-sports-officially-changes-name-to-qamishli-sport/'})
    return dict(teamId='Qamishli_Sport',name='Qamishli Sport',rank=int(place[1]),scope='Group 2',
                league='Syrian First Division',priorTier=2,currentTier=1)


def parse(raw,country,year,checked,now):
    from lxml import html
    stamp = L['ROUNDS']['instant'](checked)
    check(country in urls(year) and isinstance(raw,(bytes,str)) and 0<len(raw)<=4_000_000
          and stamp and dt.timedelta()<=now-stamp<=dt.timedelta(days=1))
    source = urls(year)[country]
    root = html.fromstring(raw,parser=html.HTMLParser(encoding='UTF-8',no_network=True))
    check(root.xpath('//link[@rel="canonical"]/@href')==[source]
          and root.xpath('//title/text()')==[TITLES[country].replace('_',' ')+' - Wikipedia']
          and any(href in (L['LICENSE'],L['LICENSE']+'deed.en')
                  for href in root.xpath('//link[@rel="license"]/@href')))
    club = india(root) if country=='India' else syria(root)
    return dict(provider='Wikipedia',source=source,license=L['LICENSE'],attribution=L['ATTRIBUTION'],
                season='2025/2026',seasonYear=year-1,previous=True,checkedAt=checked,asOf=None,
                leagueId=country,rows=[club])
