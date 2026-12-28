"""Dated club, women's and youth tables for exact Asian fixture identities."""
from collections import defaultdict
import datetime as dt
from pathlib import Path
import re
import runpy
from urllib.parse import unquote

L = runpy.run_path(str(Path(__file__).with_name('football-week-league-source.py')))
A = runpy.run_path(str(Path(__file__).with_name('aiscore-context.py')))
text, number = L['text'], L['integer']


def wiki(year, league):
    return L['source_url'](L['season_title'](league.replace(' ', '_'), year))


BD = wiki(2026, 'Bangladesh Football League')
BD1 = wiki(2025, 'Bangladesh Football League')
BD2 = wiki(2025, 'Bangladesh Championship League')
IQ = wiki(2026, 'Iraqi Premier Division League')
IQ1 = wiki(2025, 'Iraq Stars League')
IQ2 = wiki(2025, 'Iraqi Premier Division League')
MM = wiki(2026, "Myanmar Women's League")
MM1 = wiki(2025, "Myanmar Women's League")
MB1 = wiki(2025, 'Mumbai Premier League')
MB = 'https://theawayend.co/mfa-elite-division/'
DL1 = wiki(2025, 'Indian State Leagues')
DL = 'https://theawayend.co/delhi-dsa-senior-division-league/'
RF = 'https://footballin.in/rfdl-reliance-foundation-development-league/'
RF1 = RF + 'rfdl-reliance-foundation-development-league-2025-26/'
HK = 'https://www.aiscore.com/tournament-hk-u22l/2ezk96ixxgb2kn5/standings'
HK1 = HK+'/zrkn6imr4yfgqle'
PREVIOUS = {HK1, BD1, BD2, IQ1, IQ2, MM1, MB1, RF1, DL1}
STANDARD = {BD: 13, BD1: 10, BD2: 10, IQ: 20, IQ1: 20, IQ2: 20}
BETA = {
    'City Club Dhaka': '6aaaa17b7762417de85524f3',
    'Dhaka Wanderers': '658e385594fca712b4dc0009',
    'Bashundhara Kings': '5c40b4a4b3cf6d8f7f173ea1',
    'PWD SC': '68cd89619930a40b3cc06f1a',
}
# Competition, country, gender and both native team labels are mandatory.
# A blank country here means the MoviOdds competition label contains it.
# Map each side to its own reviewed current/prior (URL, club ID) pair.
BOARDS = {
    ('Betapilive', 'Bangladesh', '', 'Bangladesh. Federation Cup'): {
        'City Club Dhaka': ((BD, 'City_Club_(football)'), (BD2, 'City_Club_(football)')),
        'Dhaka Wanderers': ((BD, 'Dhaka_Wanderers_Club'), (BD2, 'Dhaka_Wanderers_Club')),
        'Bashundhara Kings': ((BD, 'Bashundhara_Kings'), (BD1, 'Bashundhara_Kings')),
        'PWD SC': ((BD, 'PWD_Sports_Club'), (BD1, 'PWD_Sports_Club')),
    },
    ('MoviOdds', '', '', 'Iraq Premier League'): {
        'Al-Hashd Al-Shaabi SC': ((IQ, 'Al-Hashd_Al-Shaabi_SC'), (IQ2, 'Al-Hashd_Al-Shaabi_SC')),
        'Al Ramadi SC': ((IQ, 'Al-Ramadi_SC'), (IQ2, 'Al-Ramadi_SC')),
        'Kadhimiya SC': ((IQ, 'Al-Kadhimiya_SC'), (IQ2, 'Al-Kadhimiya_SC')),
        'Al-Jaish SC': ((IQ, 'Al-Jaish_SC_(Iraq)'), (IQ2, 'Al-Jaish_SC_(Iraq)')),
        'Amanat Baghdad': ((IQ, 'Amanat_Baghdad_SC'), (IQ1, 'Amanat_Baghdad_SC')),
        'Al Qasim SC': ((IQ, 'Al-Qasim_SC'), (IQ1, 'Al-Qasim_SC')),
    },
    ('MoviOdds', 'Myanmar', 'women', 'Myanmar League Women'): {
        'Yangon City (W)': ((MM, 'Yangon City'), (MM1, 'Yangon City')),
        'Yangon United FC (W)': ((MM, 'Yangon United'), (MM1, 'Yangon United')),
    },
    ('MoviOdds', 'Hong Kong', '', 'Hong Kong U22 League'): {
        'Shatin U22': ((HK, '63kv9i0yy2up7ez'), None),
        'Eastern Football Team U22': ((HK, '69759i8804cnk23'), (HK1, '69759i8804cnk23')),
        'North District U22': ((HK, 'm2q15i99n2im76x'), (HK1, 'm2q15i99n2im76x')),
        'Tai Po U22': ((HK, 'vrqwni660vhdqn2'), (HK1, 'vrqwni660vhdqn2')),
    },
    ('MoviOdds', '', '', 'India U21 Development League'): {
        'United SC U21': ((RF, 'United Sports Club'), (RF1, 'United Sports Club')),
        'Punjab FC U21': ((RF, 'Punjab FC'), (RF1, 'Punjab FC')),
        'Adamas United SA U21': ((RF, 'Adamas United'), None),
        'Bidhannagar MSA U21': ((RF, 'Bidhannagar SA'), (RF1, 'Bidhannagar SA')),
        'Sports Odisha U21': ((RF, 'Sports Odisha'), (RF1, 'Sports Odisha')),
        'The Diamond Rock FA U21': ((RF, 'BLG Diamond Rock'), None),
    },
    ('MoviOdds', '', '', 'India Mumbai Elite League'): {
        'Bank of India': ((MB, 'Bank of India'), (MB, 'Bank of India')),
        'Iron Born FC': ((MB, 'Iron Born FC'), (MB1, 'Iron Born')),
        'Reserve Bank of India': ((MB, 'Reserve Bank of India (RBI)'), (MB, 'Reserve Bank of India')),
        'Kalina Rangers': ((MB, 'Kalina Rangers CFF'), (MB1, 'Kalina Rangers')),
    },
    ('MoviOdds', '', '', 'India Delhi Premier League'): {
        'National United SC': ((DL, 'National United SC'), None),
        'Hindustan FC': ((DL, 'Hindustan FC'), None),
        'Shastri FC': ((DL, 'Shastri FC'), None),
        'CISF': ((DL, 'CISF Protectors'), (DL1, 'CISF_Protectors_football_team')),
    },
}


def bindings(row, now):
    key = tuple(row.get(k) for k in ('provider', 'country', 'gender', 'competition'))
    clubs = BOARDS.get(key)
    if (not clubs or row.get('a') == row.get('b')
            or not '2026-07-01' <= str(row.get('date')) < '2027-07-01'
            or not dt.date(2026, 7, 1) <= now.date() < dt.date(2027, 7, 1)):
        return ()
    pair = []
    for side in ('a', 'b'):
        team = row.get(side)
        if team not in clubs or (row.get(side+'Id') or None) != BETA.get(team):
            return ()
        pair.append(clubs[team])
    return pair


def jobs(row, now):
    return {ref[0]: ref[0] in PREVIOUS for side in bindings(row, now) for ref in side if ref}


def lookup(row, tables, now):
    pair = bindings(row, now)
    if not pair:
        return

    def get(ref, year):
        if ref:
            url, club = ref
            found = [r for r in tables.get(url, {}).get('rows', [])
                     if r.get('teamId') == club and r.get('seasonYear') == year and r.get('source') == url]
            if len(found) == 1:
                return dict(found[0])

    return {key: [get(side[i], 2026-i) for side in pair]
            for i, key in enumerate(('standings', 'previous'))}


def require(ok):
    if not ok:
        raise ValueError('Unverified Asian league table')


def one(items):
    require(len(items) == 1)
    return items[0]


def record(url, checked, year, league, scope, club, name, values, stamp=None):
    rank, p, w, d, l, gf, ga, gd, pts = values
    require(all(isinstance(v, (int, float)) and v == int(v) for v in values)
            and name and club and rank > 0 and p > 0 and min(w, d, l, gf, ga) >= 0
            and p == w+d+l and gd == gf-ga and pts == 3*w+d)
    result = dict(teamId=club, name=name, rank=int(rank), played=int(p), wins=int(w),
                  draws=int(d), losses=int(l), league=league, scope=scope, source=url,
                  seasonYear=year, season=f'{year}–{(year+1)%100:02d} {league}', checkedAt=checked)
    if stamp:
        result['asOf'] = stamp.isoformat()
    if url.startswith(L['DOMAIN']):
        result.update(provider='Wikipedia', attribution=L['ATTRIBUTION'], license=L['LICENSE'])
    else:
        provider = 'AiScore' if url in (HK, HK1) else 'Footballin' if url in (RF, RF1) else 'The Away End'
        result.update(provider=provider, attribution=provider+' · '+league)
    return result


def balanced(values, size):
    require(len(values) == size and [v[0] for v in values] == list(range(1, size+1))
            and sum(v[2]-v[4] for v in values) == 0 and sum(v[3] for v in values) % 2 == 0
            and sum(v[7] for v in values) == 0
            and all(a[-1] >= b[-1] for a, b in zip(values, values[1:])))


def standard(raw, url, checked, now):
    # Federation Cup fixtures use domestic league records, explicitly labelled
    # with the league, including clubs promoted from the Championship.
    title = unquote(url[len(L['DOMAIN']):])
    table = L['parse'](raw, title, checked, now, previous=url in PREVIOUS).get(('League table', ''))
    if url == IQ and not table:
        # A valid, untouched preseason publication lists the entrants in
        # alphabetical order. Retry daily but expose no ranks until a dated
        # league table with real matches appears.
        from lxml import html
        root = html.fromstring(raw, parser=html.HTMLParser(encoding='UTF-8', no_network=True))
        require(unquote(one(root.xpath('//link[@rel="canonical"]/@href'))) == unquote(url)
                and root.xpath('//title/text()') == [title.replace('_', ' ')+' - Wikipedia']
                and any(v in (L['LICENSE'], L['LICENSE']+'deed.en') for v in root.xpath('//link[@rel="license"]/@href')))
        grid = one(root.xpath('//table[.//th[normalize-space()="Pos"]]'))
        require(text(one(grid.xpath('preceding::h2[1]'))) == 'League table'
                and text(one(grid.xpath('following-sibling::*[1]'))).startswith('Source: SofaScore'))
        entrants = L['parse_rows'](grid.xpath('./tbody/tr')[1:])
        require(len(entrants) == STANDARD[url] and all(not r['played'] and not r['points']
                                                       and not r['goalsFor'] for r in entrants))
        return []
    require(table and len(table['rows']) == STANDARD[url])
    result = []
    for item in table['rows']:
        require(item['played'] > 0 and (url not in PREVIOUS or item['played'] == 2*(STANDARD[url]-1)))
        result.append({**{k: table[k] for k in ('provider', 'source', 'license', 'attribution', 'season',
                                                'seasonYear', 'scope', 'asOf')},
                       **item, 'league': title.split('_', 1)[1].replace('_', ' '), 'checkedAt': checked})
    return result


HK_NAMES = {'63kv9i0yy2up7ez': 'Sha Tin U22', '69759i8804cnk23': 'Eastern U22',
            'm2q15i99n2im76x': 'North District U22', 'vrqwni660vhdqn2': 'Tai Po U22'}


def hk_closed(data, checked, visible):
    meta = data['compDetail']
    comp = meta['competition']
    require(comp['sportId'] == 1 and comp['id'] == '2ezk96ixxgb2kn5' and comp['name'] == 'HK U22L'
            and comp['country']['name'] == 'Hong Kong, China'
            and [s['id'] for s in meta['seasons'] if s['year'] == '25-26'] == ['zrkn6imr4yfgqle'])
    table = one(data['tables']['tables'])
    require(table['sportId'] == 1 and table['season']['id'] == 'zrkn6imr4yfgqle'
            and table['stage'] == {'id':'234303', 'name':'League'})
    names = {t['id']:t['name'] for t in data['teams']}
    require(len(names) == len(data['teams']))
    keys = 'position total won draw loss goals goalsAgainst goalDiff points'.split()
    result, values = [], []
    for row in table['rows']:
        club, stats = row['team']['id'], row['fbDetail']
        name = names[club]
        require(name in visible and HK_NAMES.get(club, name) == name)
        require(all(re.fullmatch(r'-?[0-9]+',stats[k]) for k in keys))
        for k in keys[1:]:
            suffix = k[0].upper()+k[1:]
            require(int(stats['home'+suffix])+int(stats['away'+suffix]) == int(stats[k]))
        require(stats['homeTotal'] == stats['awayTotal'] == '9')
        values.append([int(stats[k]) for k in keys])
        result.append(record(HK1, checked, 2025, 'HK U22L', 'League', club, name, values[-1]))
    balanced(values, 10)
    require(len({v['teamId'] for v in result}) == 10)
    return result


def hong_kong_previous(raw, checked):
    from lxml import html
    root = html.fromstring(raw, parser=html.HTMLParser(encoding='utf-8', no_network=True))
    require(root.xpath('//link[@rel="canonical"]/@href') == [HK1]
            and root.xpath('//title/text()') == ['HK U22L Standings, 25-26 Table - AiScore'])
    script = one(root.xpath('//script[contains(text(),"window.__NUXT__")]'))
    data = A['N']['decode'](script.text)['state']['football']['comp']['data']
    visible = ' '.join(root.xpath('//body//text()[not(parent::script) and not(parent::style)]'))
    return hk_closed(data, checked, visible)


def hong_kong(raw, checked):
    table = A['standings_page'](raw, 'football', {'leagueId': '2ezk96ixxgb2kn5'}, HK, checked)
    require(table and table['leagueName'] == 'HK U22L')
    result, values = [], []
    for row in table['rows']:
        require(row['season'] == '26-27' and row['seasonId'] == '8lk2digg6ytl736'
                and row['scope'] == 'League' and HK_NAMES.get(row['teamId'], row['name']) == row['name'])
        stats = row['views']['overall']
        values.append([stats[k] for k in ('rank', 'played', 'wins', 'draws', 'losses',
                                          'for', 'against', 'difference', 'points')])
        result.append(record(HK, checked, 2026, 'HK U22L', 'League', row['teamId'], row['name'], values[-1]))
    balanced(values, 11)
    return result


# RFDL has regional, zonal and national phases. Prefer the current
# zonal round once published. Otherwise use the completed regional groups.
# Positions are local to the named group.
REGIONAL = {
    RF: {27828: 'North', 27820: 'ROI', 28852: 'Kolkata'},
    RF1: {11005: 'North', 11708: 'North II', 12574: 'Kolkata'},
}


def rfdl_group(root, url, checked, table_id, group, zonal=False):
    year = 2026 if url == RF else 2025
    header = f'RFDL {year}-{(year+1)%100:02d} Standings'
    table = one(root.xpath(f'//table[contains(concat(" ", @class, " "), " sp-league-table-{table_id} ")]'))
    require(text(one(table.xpath('preceding::h2[1]'))) == header
            and str(one(table.xpath('preceding::text()[normalize-space()][1]'))).strip() == group)
    rows = table.xpath('.//tr')
    require([text(c) for c in rows[0]] == 'Pos Club P W D L F A GD Pts'.split())
    require(len(rows) == 7 and all(len(row) == 10 for row in rows[1:]))
    names = [text(row[1]) for row in rows[1:]]
    values = [[number(row[0]), *map(number, row[2:])] for row in rows[1:]]
    if zonal:
        expected = {pair[0][1] for board in BOARDS.values() for pair in board.values()
                    if pair[0] and pair[0][0] == RF}
        require(set(names) == expected)
        if all(not any(v) for v in values):
            return []  # No standings yet. Never publish the placeholder order.
        require(all(1 <= v[1] <= 5 for v in values))
    else:
        require(all(v[1] == 5 for v in values))
    balanced(values, 6)
    return [record(url, checked, year, 'Reliance Foundation Development League', group, name, name, v)
            for name, v in zip(names, values)]


def regional(root, url, checked):
    if url == RF:
        live = rfdl_group(root, url, checked, 31005, 'Kolkata-North Zonal Round', zonal=True)
        if live:
            return live
    return [r for table_id, region in REGIONAL[url].items()
            for r in rfdl_group(root, url, checked, table_id, region+' Regional Qualifiers')]


def totals(games):
    return [len(games), sum(a > b for a, b in games), sum(a == b for a, b in games),
            sum(a < b for a, b in games), sum(a for a, _ in games), sum(b for _, b in games)]


def recent(stamp, day):
    return dt.date(2026, 7, 1) <= stamp < dt.date(2027, 7, 1) and 0 <= (day-stamp).days <= 14


# The two Myanmar articles lack linked IDs for every club. Verify the exact
# order of BOTH axes before comparing every entry with its complete score log.
GRIDS = {
    MM: ('AYW ISP MWD SHU TSA YDB YGU YGC YLF ZKU',
         ['Ayeyawady', 'ISPE', 'Myawady', 'Shan United', 'Thitsar Arman', 'Yadanarbon',
          'Yangon United', 'Yangon City', 'Young Lionesses', 'Zwekapin United']),
    MM1: ('AYE ISPE MWD SHU TSM YC YGU YLF YRE',
          ['Ayeyawady', 'ISPE', 'Myawady', 'Shan United', 'Thitsar Arman', 'Yangon City',
           'Yangon United', 'Young Lionesses', 'YREO']),
}


def wiki_rows(table):
    rows = table.xpath('./tbody/tr|./tr')
    require([text(c) for c in rows[0][:10]] == 'Pos Team Pld W D L GF GA GD Pts'.split())
    for row in rows[1:]:
        require(len(row) >= 10)
        yield text(row[1]).removesuffix(' (C)'), [number(row[0]), *map(number, row[2:10])]


def myanmar(root, url, checked, day):
    header, names = GRIDS[url]
    matrix = one(root.xpath('//table[contains(@class,"wikitable")][.//th[contains(.,"Home") and contains(.,"Away")]]'))
    rows = matrix.xpath('./tbody/tr|./tr')
    require(' '.join(text(c) for c in rows[0][1:]) == header and [text(r[0]) for r in rows[1:]] == names)
    games = defaultdict(list)
    for home, row in zip(names, rows[1:]):
        require(len(row) == len(names)+1)
        for away, cell in zip(names, row[1:]):
            score = text(cell)
            if score in ('', '—'):
                continue
            match = re.fullmatch(r'(\d{1,2})–(\d{1,2})', score)
            require(match and home != away)
            a, b = map(int, match.groups())
            games[home].append((a, b))
            games[away].append((b, a))
    table = one(root.xpath('//table[.//th[normalize-space()="Pos"]]'))
    require(text(one(table.xpath('preceding::h2[1]'))) == 'League table')
    info = text(one(table.xpath('following-sibling::*[1]')))
    date = re.match(r'Updated to match\(es\) played on (\d{1,2} [A-Za-z]+ \d{4})\. Source:', info)
    require(date)
    stamp = dt.datetime.strptime(date[1], '%d %B %Y').date()
    year = 2026 if url == MM else 2025
    require(recent(stamp, day) if url == MM else dt.date(2025, 7, 1) <= stamp < dt.date(2026, 7, 1))
    values, result = [], []
    for name, stats in wiki_rows(table):
        require(name in names and totals(games[name]) == stats[1:7] and (url == MM or stats[1] == 16))
        values.append(stats)
        result.append(record(url, checked, year, "Myanmar Women's League", 'League table / Results',
                             name, name, stats, stamp))
    balanced(values, len(names))
    return result


def delhi_previous(root, checked):
    table = one(root.xpath('//table[./caption[normalize-space()="Super 5 stage"]]'))
    require(text(one(table.xpath('preceding::h2[1]'))) == 'Northern leagues'
            and text(one(table.xpath('preceding::h3[1]'))) == 'Delhi'
            and table.xpath('following-sibling::*[1]//a/@href') == [DL])
    records = list(wiki_rows(table))
    balanced([v for name, v in records], 5)
    require(all(v[1] == 4 for name, v in records))
    club = 'CISF_Protectors_football_team'
    href = L['DOMAIN']+club
    require(table.xpath('.//tr/*[2]//a[@href=$url]/text()', url=href) == ['CISF Protectors'])
    return [record(DL1, checked, 2025, 'Delhi Premier League', 'Super 5 stage', club, name, v)
            for name, v in records if name == 'CISF Protectors']


def mumbai_previous(root, checked):
    tables = [table for table in root.xpath('//table[.//th[normalize-space()="Pos"]]')
              if text(one(table.xpath('preceding::h2[1]'))) == 'League table']
    require(len(tables) == 2)
    result = []
    for group, table in zip(('Group A', 'Group B'), tables):
        require(text(one(table.xpath('preceding::*[self::h3 or self::h4][1]'))) == group
                and text(one(table.xpath('following-sibling::*[1]'))).startswith('Source:'))
        values = []
        for name, stats in wiki_rows(table):
            # A few clubs did not play all nine games. Only publish a
            # position for a side with its full group schedule complete.
            require(stats[1] in (8, 9) and (name not in ('Iron Born', 'Kalina Rangers') or stats[1] == 9))
            values.append(stats)
            result.append(record(MB1, checked, 2025, 'Mumbai Premier League', group, name, name, stats))
        balanced(values, 10)
    return result


# These publications have both a results log and a standings table.
# Validate each target's P/W/D/L/GF/GA against played fixtures. Where
# non-target cells are stale, a rank is usable only when both the published
# points and points from the log independently agree with that position.
AWAY_END = {
    MB: ((2026, 'MFA (Mumbai) Premier League', 9632, 9431, 11, {
             'GROUP B': {'Bank of India', 'Iron Born FC'},
             'GROUP C': {'Reserve Bank of India (RBI)', 'Kalina Rangers CFF'}}),
         (2025, 'Mumbai Corporate League', 10768, 10850, 15, {
             'League': {'Bank of India', 'Reserve Bank of India'}})),
    DL: ((2026, 'Delhi Premier League', 24338, 24335, 14, {
             'League': {'National United SC', 'Hindustan FC', 'Shastri FC', 'CISF Protectors'}}),),
}
LOG_LABELS = {
    'Mumbai Ultras': 'Mumbai Ultras FC', 'Millat FC (KFA)': 'Millat FC',
    'Reserve Bank of India (RBI)': 'RBI', 'Mumbay FC (Protrack)': 'Mumbay FC',
    'Indian on Track FC': 'India on Track FC', 'Indian Air Force (IAF)': 'IAF(ND)',
}


def indian_table(root, table_id, heading, year, headers):
    table = one(root.xpath(f'//table[@id="footable_{table_id}"]'))
    require(text(one(table.xpath('preceding::*[self::h2 or self::h3 or self::h4][1]'))) == heading
            and text(one(table.xpath('./caption'))) == f'{year}-{(year+1)%100:02d}')
    rows = table.xpath('.//tr')
    require([text(c) for c in rows[0][:len(headers)]] == headers)
    return rows[1:]


def logged_results(rows, stage, year, day):
    games = defaultdict(list)
    last = None
    playoff = False
    for row in rows:
        date, phase, home, score, away = [text(c) for c in row[:5]]
        if phase != stage:
            playoff |= phase == '2nd Place Playoff' and bool(re.fullmatch(r'\d+-\d+', score))
            continue
        match = re.fullmatch(r'(\d{1,2})-(\d{1,2})(?: \(walkover\))?', score)
        if not match:
            continue
        stamp = dt.datetime.strptime(date.replace(',', ''), '%B %d %Y').date()
        require(dt.date(year, 7, 1) <= stamp < dt.date(year+1, 7, 1) and stamp <= day and home != away)
        last = max(stamp, last or stamp)
        a, b = map(int, match.groups())
        games[home].append((a, b))
        games[away].append((b, a))
    require(last and (recent(last, day) if year == 2026 else playoff))
    return games, last


def consistent_rank(points, i):
    return (all(p >= points[i] for p in points[:i])
            and all(p <= points[i] for p in points[i+1:]))


def indian_groups(rows):
    groups = defaultdict(list)
    key = 'League'
    for row in rows:
        require(len(row) == 10)
        if not text(row[0]):
            key = text(row[1])
            require(key in ('GROUP A', 'GROUP B', 'GROUP C') and key not in groups)
            continue
        groups[key].append(row)
    return groups


def domestic(root, url, checked, day):
    result = []
    for year, league, table_id, log_id, size, targets in AWAY_END[url]:
        table = indian_table(root, table_id, league+' Table', year, 'pos team p w d l pts gf ga gd'.split())
        log = indian_table(root, log_id, league+' Fixtures & Results', year, 'date stage home result away'.split())
        games, stamp = logged_results(log, 'group' if table_id == 9632 else 'league', year, day)
        for group, rows in indian_groups(table).items():
            if group not in targets:
                continue
            names = [text(row[1]) for row in rows]
            require(len(names) == len(set(names)) == size and targets[group] <= set(names)
                    and [number(row[0]) for row in rows] == list(range(1, size+1)))
            published = [number(r[6]) if text(r[6]) else 0 for r in rows]
            results = [totals(games[LOG_LABELS.get(n, n)]) for n in names]
            points = [3*v[1]+v[2] for v in results]
            for i, name in enumerate(names):
                if name not in targets[group] or not results[i][0]:
                    continue
                if not (consistent_rank(published, i) and consistent_rank(points, i)):
                    continue
                row = rows[i]
                stats = [i+1, *map(number, row[2:6]), *map(number, row[7:10]), published[i]]
                if stats[1:7] == results[i]:
                    result.append(record(url, checked, year, league, group, name, name, stats, stamp))
    return result


def parse(raw, url, checked, now):
    from lxml import html, etree
    instant = L['ROUNDS']['instant'](checked)
    require(isinstance(raw, bytes) and 0 < len(raw) <= 10_000_000
            and instant and dt.timedelta() <= now-instant <= dt.timedelta(days=1))
    day = instant.astimezone(L['TZ']).date()
    require(dt.date(2026, 7, 1) <= day < dt.date(2027, 7, 1))
    try:
        if url in STANDARD:
            items = standard(raw, url, checked, now)
            if url == IQ and not items:
                return dict(checkedAt=checked, rows=[])
        elif url == HK1:
            items = hong_kong_previous(raw, checked)
        elif url == HK:
            items = hong_kong(raw, checked)
        else:
            root = html.fromstring(raw, parser=html.HTMLParser(encoding='UTF-8', no_network=True))
            require(unquote(one(root.xpath('//link[@rel="canonical"]/@href'))) == unquote(url))
            if url in REGIONAL:
                items = regional(root, url, checked)
            elif url in AWAY_END:
                items = domestic(root, url, checked, day)
            else:
                require(url in (MM, MM1, MB1, DL1)
                        and root.xpath('//title/text()') == [unquote(url[len(L['DOMAIN']):]).replace('_', ' ')+' - Wikipedia']
                        and any(v in (L['LICENSE'], L['LICENSE']+'deed.en') for v in root.xpath('//link[@rel="license"]/@href')))
                if url in GRIDS:
                    items = myanmar(root, url, checked, day)
                else:
                    items = mumbai_previous(root, checked) if url == MB1 else delhi_previous(root, checked)
        require(items and len({(r['seasonYear'], r['teamId']) for r in items}) == len(items))
        # Store only the reviewed club facts used by a native fixture.
        allowed = {(2026-i, ref[1]) for board in BOARDS.values() for sides in board.values()
                   for i, ref in enumerate(sides) if ref and ref[0] == url}
        rows = [r for r in items if (r['seasonYear'], r['teamId']) in allowed]
        require(rows)
        return dict(checkedAt=checked, rows=rows)
    except (etree.ParserError, IndexError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError('Unusable Asian league source') from exc
