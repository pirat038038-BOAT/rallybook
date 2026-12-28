"""Prior league ranks from RSSSF and Israel Football Association season archives."""
import datetime as dt
import html
import re


ARCHIVE = {
    'lib':'l/lib', 'soed':'s/soed', 'antig':'a/antig',
    'gamb':'g/gamb', 'sene':'s/sene', 'jam':'j/jam', 'trin':'t/trin',
    'ethi':'e/ethi', 'mali':'m/mali', 'ivo':'i/ivo', 'ugan':'o/oeg',
    'rwan':'r/rwan', 'uae':'u/uae', 'tanz':'t/tanz', 'jord':'j/jord',
}
# Country, section anchor, heading, clubs, matches per club.
LEAGUES = {
    'lib': ('Libya', 'div1', 'Premier League', 6, 5),
    'soed': ('Sudan', 'sfcl', 'Sudan Premier League', 6, 10),
    'antig': ('Antigua and Barbuda', 'premier', 'Premier Division', 12, 22),
    'gamb': ('Gambia', 'first', 'GFA League First Division {}', 16, 30),
    'sene': ('Senegal', 'ligue1', 'Ligue 1', 16, 30),
    'jam': ('Jamaica', '1st', 'Jamaica Premier League', 14, 39),
    'trin': ('Trinidad and Tobago', 'prof', 'Professional League', 12, 22),
    'ethi': ('Ethiopia', 'epl', 'Ethiopia Premier League', 20, 38),
    'mali': ('Mali', 'premiere', 'Ligue 1', 14, 26),
    'ivo': ('Ivory Coast', 'ligue1', 'Ligue 1 MTN', 16, 30),
    'ugan': ('Uganda', 'fsl', 'StarTimes Uganda Premier League', 16, 30),
    'rwan': ('Rwanda', 'premiere', 'Rwanda Premier League', 18, 34),
    'uae': ('United Arab Emirates', 'second', 'Division 1', 15, 28),
    'tanz': ('Tanzania (Mainland)', 'kuubara', 'Premier League {} (Ligi Kuu Tanzania Bara)', 16, 30),
    'jord': ('Jordan', 'jpl', 'Jordan Professional League {}', 10, 27),
}
# The archive has a few isolated misprints. Count those clubs towards the totals,
# but never publish a guessed rank or points correction for the affected row.
MISPRINTS = {
    # (section, row number, name): (printed rank, unexplained points difference)
    ('ugan',16,'Buhimba United Saints'): (14, 0),
    ('tanz',13,'Tanzania Prisons FC'): (15, 0),
    ('sene',11,'Stade de Mbour'): (11, -2),
    ('uae',9,'Al-Hamriyah'): (9, -10),
    ('tanz2',13,'Stand United FC'): (13, -3),
}
ROW = re.compile(r' *(\d+)\. *(.+?) +(\d+) +(\d+) +(\d+) +(\d+) +(\d+)- *(\d+) +(\d+)(.*)')


def check(valid):
    if not valid:
        raise ValueError('Unverified archive edition or standings')


def section(text, anchor, heading):
    marker = f'<h4><a name="{anchor}">{heading}</a></h4>'
    check(text.count(marker) == 1)
    block = text.split(marker)[1].strip()
    check(block.startswith('<pre>') and '</pre>' in block)
    return block.split('</pre>', 1)[0]


def between(text, begin, end=None):
    check(text.count(begin) == 1)
    tail = text.split(begin)[1]
    if end is None:
        return tail
    check(tail.count(end) == 1)
    return tail.split(end)[0]


def final_table(block, key, year, size, played, division=None, promoted_only=False):
    """Compare repeated final tables and read only the named phase's last copy."""
    text = re.sub(r'<[^>]+>', '', block)
    finals = re.split(r'(?m)^Final Table: *$', text)[1:]
    copies = [re.split(r'\n[ \t]*\n', part.strip(), 1)[0] for part in finals]
    check(copies and all(c.split() == copies[-1].split() for c in copies))
    ranks, clubs = {}, set()
    balance = goals = 0
    ceiling = 3*played
    for line in copies[-1].splitlines():
        if not line.strip(' -'):
            continue
        match = ROW.fullmatch(line)
        check(match)
        rank, name, games, w, d, l, gf, ga, pts, note = match.groups()
        rank, games, w, d, l, gf, ga, pts = map(int, (rank, games, w, d, l, gf, ga, pts))
        check(name not in clubs and name.strip() == name and games == w+d+l == played and pts <= ceiling)
        clubs.add(name)
        balance += w-l
        goals += gf-ga
        ceiling = pts
        sanctions = re.findall(r'\[([+-]\d+)\]', note)
        check(len(sanctions) <= 1)
        delta = pts - (3*w+d+int(sanctions[0] if sanctions else 0))
        if (rank, delta) != (len(clubs), 0):
            check(year == 2026 and MISPRINTS.get((key,len(clubs),name)) == (rank,delta))
            continue
        if not promoted_only or re.fullmatch(r' *(?:\[[^]]+\] +)*Promoted *', note):
            ranks[name] = dict(rank=rank)
            if division:
                ranks[name]['division'] = division
    # Uganda explicitly records a three-goal disciplinary deduction.
    check(len(clubs) == size and balance == 0 and
          (goals == 0 or (key == 'ugan' and year == 2026 and goals == -3 and
                          '3 points and 3 goals deducted' in text)))
    return ranks


def jamaica_final(text):
    """The two finalists were promoted. Their zonal ranks do not decide the title."""
    lower = section(text, '2nd', 'Tier II')
    final = between(lower, '<b>Final Stage</b>')
    for club in ('Tru Juice SC', 'Humble Lion FC'):
        check(len(re.findall(rf'(?m)^ *\d+\.{club} +16 .*Final Stage *$', lower)) == 1)
    score = re.fullmatch(r'\s+Tru Juice +(\d+)-(\d+) +Humble Lion\s+NB: both finalists promoted\s*',
                         between(final, 'Final [May 31]'))
    check(score and int(score[1]) > int(score[2]))
    return {club:dict(rank=i, division='Tier II') for i,club in enumerate(('Tru Juice SC','Humble Lion FC'),1)}


def other_divisions(text, key, year, edition):
    if key == 'jam' and year == 2026:
        yield jamaica_final(text)
    elif key == 'tanz':
        title = f'Championship League {edition}'
        yield final_table(section(text, 'first', title), 'tanz2', year, 16, 30, 'Championship League', True)
    elif key == 'mali':
        stage = between(section(text, 'deux', 'Second Level'), '<a name="2mont">Tournoi de Montée</a>')
        a, b = 'Poule A (Bamako)', 'Poule B (Bougouni)'
        for label, size, group in [(a,5,between(stage,a,b)), (b,4,between(stage,b))]:
            yield final_table(group, 'mali2', year, size, size-1, 'Tournoi de Montée - '+label, True)
    elif key == 'sene':
        yield final_table(section(text,'ligue2','Ligue 2'), 'sene2', year, 16, 30, 'Ligue 2')
    elif key == 'ivo':
        lower = section(text,'ligue2','Ligue 2 MTN')
        for group in ('A', 'B'):
            anchor = f'<a name="2{group.lower()}">Poule {group}</a>'
            end = '<a name="2b">Poule B</a>' if group == 'A' else '<a name="2fin">Final</a>'
            yield final_table(between(lower,anchor,end), 'ivo2', year, 14, 26, 'Ligue 2 MTN - Poule '+group)


def archive_table(raw, key, year):
    """year denotes the closing year, e.g. 2026 for 2025/26. No live observations."""
    check(key in ARCHIVE and type(year) is int and isinstance(raw, bytes))
    text = html.unescape(raw.decode('latin-1')).replace('\r\n','\n')
    country, anchor, heading, size, played = LEAGUES[key]
    edition = f'{year-1}/{year%100:02d}'
    if key=='soed':
        check(year==2026)
        edition = str(year)
    title = f'{country} {edition}'
    check(re.findall(r'<TITLE>(.*?)</TITLE>', text, re.S) == [title] and text.count(f'<H2>{title}</H2>') == 1)
    credits = between(text, 'About this document')
    authors = re.findall(r'(?m)^Authors?: ([^<\n]+)', credits)
    author = ('Hans Schöggl and Karel Stokkermans' if key in ('ivo','ugan','rwan','uae')
              else 'Karel Stokkermans')
    check(len(authors) == 1 and authors[0].strip() == author and 'and RSSSF' in credits)
    stamps = re.findall(r'Last updated: (\d{1,2} [A-Z][a-z]{2} \d{4})<BR>', credits)
    check(len(stamps) == 1)
    updated = dt.datetime.strptime(stamps[0], '%d %b %Y').date()
    check(updated.year == year)
    block = section(text, anchor, heading.format(edition))
    if key == 'antig':
        block, _ = block.split('<a name="prorel">Promotion/Relegation Playoff</a>')
    if key == 'lib':
        check(year==2026)
        block = between(block, '<a name="fin">Final Stage</a>')
        block = between(block, '<a name="qgp1">Group 1</a>', '<a name="qgp2">Group 2</a>')
    if key == 'soed':
        block = between(block, '<a name="gp1">Group 1 (East)</a>', '<a name="gp2">Group 2 (Nile River)</a>')
    if key == 'jam':
        block = between(block, '<a name="reg">Regular Stage</a>', '<a name="play">Playoff Stage</a>')
    if key == 'uae':
        ranks = final_table(block, key, year, size, played, 'Division 1', True)
        check({v['rank'] for v in ranks.values()} == {1,2})
    else:
        ranks = final_table(block, key, year, size, played)
    try:
        for group in other_divisions(text,key,year,edition):
            check(not ranks.keys() & group.keys())
            ranks.update(group)
    except ValueError:
        # Optional promotion tables cannot invalidate a separately verified tier.
        pass
    check(ranks)
    return author+' / RSSSF', ranks


# The IFA 2025/26 league pages display round 22 (A) and 23 (B), with no
# subsequent table published. These are the archived positions at those rounds.
# Bind the entire membership because the public table fragment has no league name.
IFA = {
    'north': (61, 22, {1844,5245,1854,1013,5900,2338,5859,6078,7543,5966,6718,7354,2232,7078,6700,6301}),
    'south': (62, 22, {7521,7348,5013,1002,1121,7066,6860,6743,8012,6837,2211,2261,2208,2194,6922,6848}),
    'southB': (73, 23, {2256,7173,1445,2575,3646,5135,2210,3120,3596,6552,1366,5556,4032,4245,5420,7964}),
}
IFA_CLUBS = {
    5859:'Hapoel Beit Shean Mesilot', 5966:'Ironi Nesher',
    1002:'Maccabi Yavne', 1121:'Macabi Qiryat Malakhei Irony',
    7066:'Football Club Tzeirey Tira', 2261:'Hapoel Azur',
    6922:'Football Club Maccabi Ironi Ashdod', 2256:'Hapoel Mahane Yehuda',
}


def israel_url(key, year):
    """IFA league-table component selected by the public season archive."""
    if key not in IFA or year != 2026:
        return None
    league, last, _ = IFA[key]
    return ('https://www.football.org.il/en/Components.asmx/LeagueTable?'
            f'league_id={league}&season_id=27&box=20&round_id={last}&componentTitle=')


def israel_table(raw, key, year):
    """Return only the official published positions, never reconstruct a league ranking."""
    from lxml import etree, html as markup

    if not israel_url(key, year) or not isinstance(raw, bytes) or len(raw) > 500_000:
        raise ValueError('Invalid Israel Football Association archive request')
    _, last, expected = IFA[key]
    try:
        doc = etree.fromstring(raw, parser=etree.XMLParser(resolve_entities=False, no_network=True))
        ns = '{http://tempuri.org/}'
        check(doc.tag == ns+'ResponseData' and len(doc.findall(ns+'HtmlData')) == 1)
        fragment = doc.findtext(ns+'HtmlData')
        check(fragment and doc.findtext(ns+'HaveLink') == 'false')
        table = markup.fromstring(fragment)
    except (etree.XMLSyntaxError, etree.ParserError) as exc:
        raise ValueError('Invalid IFA response') from exc
    check('league-table' in table.classes)
    headings = table.xpath('.//div[contains(@class,"table_header_row")]/div')
    check(len(headings) == 8 and all(label in head.text_content() for label, head in
          zip(('Position','Team','Game','Wins','Tie','Losses','Goal','Points'),headings)))
    penalties = {}
    for text in table.xpath('.//div[@class="comment"]/text()'):
        match = re.fullmatch(r'(One|\d+) points? subtracted to (.+)', text.strip())
        check(match and match[2] not in penalties)
        penalties[match[2]] = 1 if match[1] == 'One' else int(match[1])
    teams, ranks = set(), {}
    balance = goals = games = 0
    ceiling = 3*last
    for row in table.xpath('.//a[contains(@class,"table_row")]'):
        link = re.fullmatch(r'/en/team-details/\?season_id=27&team_id=(\d+)',row.get('href',''))
        check(link and int(link[1]) not in teams)
        team_id = int(link[1])
        teams.add(team_id)
        cells = [t.strip() for t in row.xpath('./div/text()')]
        check(len(cells) == 8)
        rank, name, played, wins, draws, losses, score, points = cells
        rank, played, wins, draws, losses, points = map(int,(rank,played,wins,draws,losses,points))
        check(name and name not in ranks and IFA_CLUBS.get(team_id, name) == name)
        check(rank == len(ranks)+1 and last-1 <= played <= last and min(wins,draws,losses) >= 0)
        deducted = penalties.pop(name, 0)
        check(3*wins+draws-deducted == points <= ceiling)
        # Ashdod has a published 12-point deduction and an inconsistent played
        # count (22 vs 21 results). Only the federation's explicit rank is used.
        check(played == wins+draws+losses or
              (team_id,played,wins,draws,losses,deducted,rank) == (6922,22,7,7,7,12,15))
        check(re.fullmatch(r'\d+-\d+',score))
        gf, ga = map(int,score.split('-'))
        balance += wins-losses
        goals += gf-ga
        games += wins+draws+losses
        ceiling = points
        ranks[name] = dict(rank=rank)
        if key == 'southB':
            ranks[name]['division'] = 'League B - South A'
    check(teams == expected and not penalties and balance == goals == 0 and games == (366 if key=='southB' else 348))
    return 'Israel Football Association', ranks
