"""Closed Ethiopian league tables for teams that changed divisions."""
import datetime as dt
import re
from zoneinfo import ZoneInfo

from lxml import html
from lxml.etree import LxmlError

TZ = ZoneInfo('Asia/Bangkok')
MEN = 'https://soccer.et/table/ethiopian-higher-league-2025-26-group-b/'
WOMEN = 'https://soccer.et/table/ethiopian-womens-premier-league-2025-26/'
SOURCE = 'Soccer Ethiopia'
# Published table id, heading, size, club id, canonical club path and label.
TABLES = {
    MEN: ('101897','Ethiopian Higher League-2025/26 – Group B',11,
          '924','halaba-ketema','Halaba Ketema'),
    WOMEN: ('101244','Ethiopian Women’s Premier League 2025/26',14,
            '400','addis-ababa-ketema','Addis Ababa Ketema [W]'),
}
MEN_IDS = {'Halaba Ketema':'6abfc5c47762417de871128a',
           'Ethiopian Insurance':'68a77e2f9930a40b3c771a27'}
COLUMNS = 'rank club played won drawn lost gf ga gd points'.split()


def jobs(row,now):
    if (row.get('country')!='Ethiopia' or row.get('sport','football')!='football'
            or not '2026-07-01'<=str(row.get('date'))<'2027-07-01'
            or not dt.date(2026,7,1)<=now.astimezone(TZ).date()<dt.date(2027,7,1)):
        return {}
    names = {row.get('a'),row.get('b')}
    if (row.get('provider')=='Betapilive' and row.get('gender') in ('','men',None)
            and row.get('competition')=='Ethiopia. Premier League' and names==set(MEN_IDS)
            and all(row.get(k+'Id')==MEN_IDS[row[k]] for k in ('a','b'))):
        return {MEN:True}
    if (row.get('provider')=='MoviOdds' and row.get('gender')=='women'
            and row.get('competition')=='Ethiopia Higher League Women'
            and not row.get('aId') and not row.get('bId')
            and names=={'Lemi Kura (W)','Addis Ababa Ketema (W)'}):
        return {WOMEN:True}
    return {}


def require(ok):
    if not ok:
        raise ValueError('Unverified Ethiopian league archive')


def text(node):
    return ' '.join(node.text_content().split())


def fresh(checked,now):
    try:
        stamp = dt.datetime.fromisoformat(checked)
    except (ValueError,TypeError):
        return False
    return stamp.tzinfo and stamp<=now and now-stamp<dt.timedelta(days=7)


def parse(raw,url,checked,now):
    require(url in TABLES and fresh(checked,now) and isinstance(raw,bytes))
    table_id,heading,size,club_id,slug,name = TABLES[url]
    try:
        root = html.fromstring(raw,parser=html.HTMLParser(encoding='utf-8',no_network=True))
    except LxmlError as exc:
        raise ValueError('Malformed archive') from exc
    require(root.xpath('//link[@rel="canonical"]/@href')==[url] and
            [text(h) for h in root.xpath('//h1')]==[heading])
    table, = root.xpath(f'//div[contains(concat(" ",@class," ")," standing-{table_id} ")]'
                        '/div[contains(concat(" ",@class," ")," standing-table ")]')
    cells = table.xpath('./div')
    require(len(cells)==10*(size+1) and [text(c) for c in cells[:10]]=='# Club P W D L GF GA GD Pt'.split())
    previous_points = 3*(size-1)*2
    wins = losses = draws = difference = 0
    names,slugs,ranks = set(),set(),{}
    for rank in range(1,size+1):
        row = cells[rank*10:(rank+1)*10]
        link, = row[1].xpath('.//a[@href]')
        path = re.fullmatch(r'https://soccer\.et/club/([a-z0-9-]+)/',link.get('href'))
        team = text(link)
        played, = row[2].xpath('./a[@data-club]')
        ident = played.get('data-club')
        require(path and path[1] not in slugs and team and team not in names
                and team.endswith(' [W]')==(url==WOMEN) and ident not in ranks
                and re.fullmatch('[1-9][0-9]*',ident) and played.get('data-standing')==table_id)
        require((row[0].text or '').strip()==str(rank) and
                all({'standing-table__'+field,'club-'+ident,'place-'+str(rank)}<=set(cell.classes)
                    for field,cell in zip(COLUMNS,row)))
        games,w,d,l,gf,ga,gd,points = (int(text(c)) for c in row[2:])
        require(games==2*(size-1)==w+d+l and min(w,d,l,gf,ga)>=0 and gf-ga==gd
                and points==3*w+d and points<=previous_points)
        previous_points = points
        wins += w
        losses += l
        draws += d
        difference += gd
        names.add(team)
        slugs.add(path[1])
        ranks[ident] = (team,path[1],rank)
    require(wins==losses and draws%2==0 and difference==0 and club_id in ranks
            and ranks[club_id][:2]==(name,slug))
    return dict(source=url,checkedAt=checked,name=name,teamId=club_id,rank=ranks[club_id][2])


def lookup(row,tables,now):
    urls = jobs(row,now)
    if not urls:
        return
    url, = urls
    entry = tables.get(url)
    _,_,size,club_id,_,name = TABLES[url]
    if (not entry or entry.get('source')!=url or not fresh(entry.get('checkedAt'),now)
            or entry.get('teamId')!=club_id or entry.get('name')!=name
            or type(entry.get('rank'))!=int or not 1<=entry['rank']<=size):
        return
    side = 'Halaba Ketema' if url==MEN else 'Addis Ababa Ketema (W)'
    previous = [None,None]
    previous[[row['a'],row['b']].index(side)] = dict(
        teamId=club_id,name=name,rank=entry['rank'],checkedAt=entry['checkedAt'],
        provider=SOURCE,attribution=SOURCE,source=url,season='2025/2026',seasonYear=2025,
        league='Ethiopian Higher League' if url==MEN else "Ethiopian Women's Premier League",
        scope='กลุ่ม B' if url==MEN else 'ตารางลีกหญิง')
    return dict(standings=[None,None],previous=previous)
