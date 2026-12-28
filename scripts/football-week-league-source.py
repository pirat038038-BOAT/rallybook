"""Missing-only league standings from dated CC BY-SA 4.0 season articles.

Only numeric statistics and verified club links are selected. Do not copy an
article, a rendered table or unreviewed team aliases to a published fixture.
"""
from collections import Counter, defaultdict
import datetime as dt
from http.client import HTTPException
from pathlib import Path
import re
import runpy
import time
from urllib.parse import quote, unquote
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
OVERLAY = runpy.run_path(str(Path(__file__).with_name('football-week-overlay.py')))
ROUNDS = runpy.run_path(str(Path(__file__).with_name('football-week-rounds.py')))
ADDITIONS = runpy.run_path(str(Path(__file__).with_name('football-week-additions.py')))
SPLITS = runpy.run_path(str(Path(__file__).with_name('football-week-splits.py')))
ADJACENT = runpy.run_path(str(Path(__file__).with_name('football-week-adjacent.py')))
LICENSE = 'https://creativecommons.org/licenses/by-sa/4.0/'
ATTRIBUTION = 'Wikipedia contributors · extracted standings · CC BY-SA 4.0'
DOMAIN = 'https://en.wikipedia.org/wiki/'
# Each key names the exact competition on a reviewed native board. A single
# article can cover several tiers. The two section headings are mandatory.
NORTH = ('National_League', 'National League North', 'League table',
         {'Telford United': 'AFC Telford United', 'Brackley': 'Brackley Town'})
SOUTH = ('National_League', 'National League South', 'League table',
         {'Farnham': 'Farnham Town', 'Totton': 'AFC Totton', 'Dag & Red': 'Dagenham & Redbridge',
          'Maidstone Utd': 'Maidstone United', 'Billericay': 'Billericay Town',
          'Chesham': 'Chesham United', 'Slough': 'Slough Town', 'Dover': 'Dover Athletic',
          'Hampton & Richmond': 'Hampton & Richmond Borough', 'Hemel Hempstead': 'Hemel Hempstead Town'})
LEAGUES = {
    ('England', 'England. National League North'): NORTH,
    ('England', 'England National League North'): NORTH,
    ('England', 'England. National League South'): SOUTH,
    ('England', 'England National League South'): SOUTH,
    ('England', 'England Northern Premier League'): ('Northern_Premier_League', 'Premier Division', 'Premier Division table', {}),
    ('England', 'England. Northern Premier League'): (
        'Northern_Premier_League', 'Premier Division', 'Premier Division table',
        {'Rylands': 'Warrington Rylands 1906', 'United of Manchester': 'FC United of Manchester',
         'Ilkeston': 'Ilkeston Town'}),
    ('England', 'England. Southern Premier League. Central'): (
        'Southern_Football_League', 'Premier Division Central', 'Premier Division Central table',
        {'Bromsgrove': 'Bromsgrove Sporting'}),
    ('England', 'England. Southern Premier League. South'): (
        'Southern_Football_League', 'Premier Division South', 'Premier Division South table', {}),
    ('England', 'England. Isthmian League'): (
        'Isthmian_League', 'Premier Division', 'Premier Division table', {'Whyteleafe': 'AFC Whyteleafe'}),
    ('England', 'England Isthmian Division One North'): (
        'Isthmian_League', 'North Division', 'North Division table',
        {'Felixstowe & Walton Utd': 'Felixstowe & Walton United'}),
    ('England', 'England Isthmian Division One South'): (
        'Isthmian_League', 'South Central Division', 'South Central Division table', {}),
    ('England', 'England Isthmian Premier Division'): (
        'Isthmian_League', 'Premier Division', 'Premier Division table',
        {'Dulwich': 'Dulwich Hamlet', 'Welling': 'Welling United', 'St Albans': 'St Albans City',
         'Carshalton Ath': 'Carshalton Athletic'}),
    ('Wales', 'Wales. Premier League'): (
        'Cymru_Premier', 'Regular season', 'League table',
        {'Barry Town': 'Barry Town United', 'Pen-y-Bont': 'Penybont', 'Trefelin': 'Trefelin BGC',
         'Briton Ferry': 'Briton Ferry Llansawel', 'Cardiff Metropolitan University': 'Cardiff Met',
         'Ammanford AFC': 'Ammanford'}),
}


# A complete prior season needs both final sections with the original ranks
# 1–6 and 7–12. Regular-season positions can change after the split.
NI_FINAL = (('Matches 34–38','Section A'), ('Matches 34–38','Section B'), 38, 'Matches 34–38 / Sections A & B')
FINALS = {
    'NIFL_Premiership': NI_FINAL,
    'NIFL_Championship': NI_FINAL,
    'Cymru_Premier': (('Championship Conference','League table'), ('Play-Off Conference','League table'),
                      32, 'Championship Conference / Play-Off Conference'),
}


def season_title(slug, year):
    return f'{year}–{(year+1)%100:02d}_{slug}'


def source_url(title):
    return DOMAIN + quote(title, safe='')


def text(element):
    return ' '.join(element.text_content().split())


def integer(element):
    value = re.sub(r'\[[a-z0-9]+\]', '', text(element)).strip().replace('−', '-')
    if not re.fullmatch(r'[+-]?[0-9]{1,4}', value):
        raise ValueError('Non-integer standing')
    return int(value)


# Women's clubs have a separate competition, provider identity and article.
# Map both labels explicitly. Never strip a suffix to search a men's competition.
INDIA_W = "Indian_Women's_League"
JORDAN_W = "Jordan_Women's_Pro_League"
MOROCCO_W = "Moroccan_Women's_Championship_D1"
WOMEN = {
    ('India','India Championship. Women'): (INDIA_W, 'Betapilive',
        {'East Bengal (Women)':'East Bengal', 'Kickstart (Women)':'Kickstart'}),
    ('India','India League Women'): (INDIA_W, 'MoviOdds',
        {'East Bengal Club (W)':'East Bengal', 'Kickstart Karnataka FC (W)':'Kickstart'}),
    ('Jordan','Jordan League Women'): (JORDAN_W, 'MoviOdds',
        {'Al Orthodoxi (W)':'Orthodox', 'Al Naser (W)':'Al-Nasser'}),
    ('Morocco','Morocco League Women'): (MOROCCO_W, 'MoviOdds',
        {'UTS Touarga (W)':'US Touarga', 'FAR Rabat (W)':'AS FAR'}),
}
WOMEN_ARTICLES = {
    INDIA_W: (8, {'East Bengal':'East_Bengal_FC_(women)', 'Kickstart':'Kickstart_FC_(women)'}),
    JORDAN_W: (6, {'Orthodox':"Orthodox_Club_(women's_football)", 'Al-Nasser':'Al-Nasser_SC_(women)'}),
    MOROCCO_W: (12, {'US Touarga':'Union_Touarga_Sportif_(women)', 'AS FAR':'AS_FAR_(women)'}),
}
WOMEN_BETA = {'East Bengal (Women)':'65539adf94fca712b4f95f15', 'Kickstart (Women)':'65539adf94fca712b4f95f70'}
UNLINKED = {
    '2025–26_Syrian_Premier_League': {'Khan_Shaykhun_SC?action=edit&redlink=1': None},
    season_title(MOROCCO_W,2026): {
        'Hilal_Athletic_Nador_FF?action=edit&redlink=1': 'HA Nador',
        'USS_Berkane?action=edit&redlink=1': 'USS Berkane',
    },
}
for label, (slug, _, aliases) in WOMEN.items():
    LEAGUES[label] = (slug, 'League table', '', aliases)


def jordan_champion(root, sections):
    """Require the current edition's explicit statement and both exact linked articles."""
    current = sections.get(('League table',''))
    if not current:
        return
    sentence = ("6 teams contested the 2026–27 Jordan Women's Pro League season. 5 from the previous season "
                "participated, as well as the 2025 Jordan Women's First Division League champions Al-Nasser, "
                "who replace Al-Hussein, who withdrew from the previous season.")
    candidates = [p for p in root.xpath('//p') if text(p)==sentence]
    if len(candidates)!=1:
        return
    links = [(unquote(a.get('href')),text(a)) for a in candidates[0].xpath('.//a[@href]')]
    if links[:2]==[(DOMAIN+"2025_Jordan_Women's_First_Division_League","2025 Jordan Women's First Division League"),
                   (DOMAIN+'Al-Nasser_SC_(women)','Al-Nasser')]:
        current['championFromTierTwo'] = 'Al-Nasser_SC_(women)'


def jordan_promotion(table, club, row):
    if (row.get('gender')!='women' or row.get('competition')!='Jordan League Women'
            or table.get('source')!=source_url(season_title(JORDAN_W,2026))
            or table.get('championFromTierTwo')!='Al-Nasser_SC_(women)'
            or club['teamId']!='Al-Nasser_SC_(women)' or club['name']!='Al-Nasser'):
        return
    division = "Jordan Women's First Division League"
    result = attributes(table)
    result.update(seasonYear=2025,season='2025 '+division,league=division,currentLeague=row['competition'],
                  teamId=club['teamId'],sourceTeamId=club['teamId'],name=club['name'],rank=1,scope='Teams',
                  country='Jordan',asOf=None,priorTier=2,currentTier=1,basis='documented_wikipedia_promotion')
    return result


def parse_rows(rows, title=None):
    teams, missing = [], set()
    unlinked = UNLINKED.get(title,{})
    for row in rows:
        cells = row.xpath('./th|./td')
        if len(cells) < 10:
            raise ValueError('Incomplete standing')
        links = cells[1].xpath('.//a[@href and not(ancestor::sup)]')
        if len(links) != 1:
            raise ValueError('Ambiguous club')
        link = links[0]
        href = link.get('href')
        if href.startswith('/wiki/'):
            href = 'https://en.wikipedia.org'+href
        if not href.startswith(DOMAIN):
            raise ValueError('No club article')
        club = unquote(href[len(DOMAIN):])
        # Keep games of specifically reviewed unlinked clubs in the balance
        # checks. Their missing IDs must never be used to match a fixture.
        if club in unlinked:
            if club in missing or unlinked[club] not in (None, text(link)):
                raise ValueError('Ambiguous unlinked team')
            missing.add(club)
            club = None
        elif not club or re.search(r'[:?#/\\\s]',club) or not text(link):
            raise ValueError('Invalid club article')
        rank = integer(cells[0])
        played, won, drawn, lost, gf, ga, gd, points = map(integer, cells[2:10])
        if (rank != len(teams)+1 or min(won, drawn, lost, gf, ga) < 0 or played != won+drawn+lost
                or gf-ga != gd or points > 3*won+drawn):
            raise ValueError('Inconsistent standing')
        teams.append(dict(teamId=club, name=text(link), rank=rank, played=played, wins=won, draws=drawn,
                          losses=lost, goalsFor=gf, goalsAgainst=ga, goalDifference=gd, points=points))
    linked = [r['teamId'] for r in teams if r['teamId']]
    if (len(teams)<4 or len(set(linked))+len(missing)!=len(teams)
            or len({r['name'].casefold() for r in teams})!=len(teams)
            or sum(r['wins']-r['losses'] for r in teams) or sum(r['goalDifference'] for r in teams) != -ADDITIONS['deducted_goals'](title, rows, teams)
            or sum(r['draws'] for r in teams)%2):
        raise ValueError('Ambiguous or incomplete league')
    return teams


def parse(raw, title, checked, now, *, previous=False):
    """Return complete snapshots indexed by the precise (h2, h3) section."""
    from lxml import html, etree
    checked = ROUNDS['instant'](checked)
    if (not isinstance(raw, (bytes,str)) or not raw or len(raw)>10_000_000 or not checked
            or not dt.timedelta() <= now-checked <= dt.timedelta(days=1)):
        return {}
    match = re.fullmatch(r'([0-9]{4})–[0-9]{2}_([^/?#]+)', title)
    if not match or title != season_title(match[2], int(match[1])):
        return {}
    if match[2] == ADDITIONS['ISRAEL']:
        return {}
    year = int(match[1])
    day = checked.astimezone(TZ).date()
    if year != day.year - int(day.month < 7) - int(previous):
        return {}
    try:
        root = html.fromstring(raw, parser=html.HTMLParser(encoding='UTF-8', no_network=True))
    except (etree.ParserError, ValueError):
        return {}
    canonical = root.xpath('//link[@rel="canonical"]/@href')
    license_urls = root.xpath('//link[@rel="license"]/@href')
    if (len(canonical)!=1 or unquote(canonical[0])!=DOMAIN+title
            or root.xpath('//title/text()') != [title.replace('_',' ')+' - Wikipedia']
            or not any(v in (LICENSE,LICENSE+'deed.en') for v in license_urls)):
        return {}
    if previous and match[2] in SPLITS['SLUGS']:
        return SPLITS['closed'](root, title, parse_rows, dict(
            provider='Wikipedia', source=source_url(title), checkedAt=checked.isoformat(),
            license=LICENSE, attribution=ATTRIBUTION, asOf=None, seasonYear=year,
            season=title.replace('_',' '), previous=True))
    found = defaultdict(list)
    finals = defaultdict(list)
    split = FINALS.get(match[2]) if previous else None
    for table in root.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," wikitable ")]'):
        rows = table.xpath('./tbody/tr|./tr')
        if not rows:
            continue
        headers = [text(v) for v in rows[0].xpath('./th')]
        if not (len(headers)>=10 and headers[0]=='Pos' and headers[1].startswith('Team')
                and headers[2:10]==['Pld','W','D','L','GF','GA','GD','Pts']):
            continue
        parent = table.xpath('preceding::h2[1]')
        heading = table.xpath('preceding::*[self::h2 or self::h3][1]')
        notes = table.xpath('following-sibling::*[1]')
        if not parent or not heading or not notes:
            continue
        key = text(parent[0]), text(heading[0]) if heading[0].tag=='h3' else ''
        info = text(notes[0])
        if previous:
            key, info = ADJACENT['closed_groups'](title, table, key, info, text)
        found[key].append(None)  # Two tables under the same heading are ambiguous.
        if split and key in split[:2]:
            finals[key].append(rows[1:] if info.startswith('Source:') else [])
        try:
            teams = parse_rows(rows[1:], title)
            if previous:
                # A closed edition has a source-only note and all active clubs
                # have played a full round robin. Withdrawn clubs are excluded.
                played = [t['played'] for t in teams if t['played']]
                if (not info.startswith('Source:') or len(set(played))!=1 or
                        played[0] not in {n*(len(played)-1) for n in (2,3,4)}):
                    continue
                as_of = None
            else:
                stamp = re.match(r'Updated to match\(es\) played on (\d{1,2} [A-Za-z]+ \d{4})\. Source:',info)
                if not stamp:
                    continue
                date = dt.datetime.strptime(stamp[1], '%d %B %Y').date()
                if not (dt.date(year,7,1)<=date<dt.date(year+1,7,1) and 0<=(day-date).days<=14):
                    continue
                as_of = date.isoformat()
        except ValueError:
            continue
        scope = ' / '.join(dict.fromkeys(v for v in key if v))
        found[key][-1] = dict(provider='Wikipedia', source=source_url(title), checkedAt=checked.isoformat(),
                              license=LICENSE, attribution=ATTRIBUTION, asOf=as_of, seasonYear=year,
                              season=title.replace('_',' '), scope=scope, rows=teams, previous=previous)
    result = {k:v[0] for k,v in found.items() if len(v)==1 and v[0]}
    if not previous and title==season_title(JORDAN_W,2026):
        jordan_champion(root,result)
    if not previous and title == '2026–27_Egyptian_Premier_League':
        SPLITS['promotions'](root, result)
    if split:
        first, second, played, scope = split
        regular = result.get(('Regular season','League table'))
        if not regular or year!=2025 or any(len(finals[k])!=1 or len(finals[k][0])!=6
                                          for k in (first,second)):
            return {}
        try:
            teams = parse_rows(finals[first][0]+finals[second][0])
        except ValueError:
            return {}
        if (any(t['played']!=played for t in teams) or
                {t['teamId'] for t in teams}!={t['teamId'] for t in regular['rows']}):
            return {}
        regular.update(rows=teams,scope=scope)
    return result

BINDING = ('id','a','b','aId','bId','date','source','start','competition','country')
BASIS = 'reviewed_league_ordered_club_articles'
# The regular section alone does not establish a final standing in a split league.
SPLIT = {'Belgian_Pro_League','Cambodian_Premier_League','Jamaica_Premier_League'}
INVALID = (HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError,
           IndexError, EOFError, ImportError)


def candidate(row, day, now):
    if not isinstance(row, dict) or not all(isinstance(row.get(k),str) for k in ('country','competition','id')):
        return
    rule = LEAGUES.get((row['country'],row['competition']))
    women = WOMEN.get((row['country'],row['competition']))
    home, away = row.get('a'), row.get('b')
    if women:
        if (row.get('gender')!='women' or row.get('provider')!=women[1]
                or not all(isinstance(n,str) and n in women[2] for n in (home,away))):
            return
        home,away = women[2][home],women[2][away]
    elif row.get('gender') not in ('','men',None):
        return
    if (not rule or row.get('status') != 'scheduled' or row.get('date') != day
            or row.get('sport','football') != 'football'
            or row.get('identityVerified') is False or not isinstance(row.get('fieldEvidence', {}), dict)
            or not ROUNDS['names'](home,away)
            or any(row.get(k) for k in ROUNDS['CONFLICTS'] if k != 'supplemental')):
        return
    start, checked = (ROUNDS['instant'](row.get(k)) for k in ('start','checkedAt'))
    if (not start or not checked or not checked <= now < start or (start.second and row.get('provider')!='MoviOdds') or start.microsecond
            or start.astimezone(TZ).date().isoformat() != day
            or start.astimezone(TZ).strftime('%H:%M') != row.get('time')):
        return
    if row.get('provider') == 'MoviOdds':
        # Re-run the overlay's source-signature validation on a private copy.
        if (row.get('discipline') != 'teams' or row.get('countryBasis') != 'league'
                or row.get('aId') or row.get('bId') or OVERLAY['REVIEWED'].get(row['competition']) != row['country']
                or not OVERLAY['recover'](dict(row, discipline=None, fieldEvidence={}), day, now)):
            return
    elif women:
        if (not isinstance(row.get('source'),str) or not row['id'].startswith('betapilive-football-')
                or not ROUNDS['native_beta_clock'](row) or row.get('supplemental')
                or any(row.get(k+'Id')!=WOMEN_BETA[row[k]] for k in ('a','b'))
                or not isinstance(row.get('alsoReportedBy',[]),list)
                or any(not isinstance(r,dict) or r.get('mappingConflict') for r in row.get('alsoReportedBy',[]))):
            return
    elif row.get('provider') not in ('Betapilive','ESPN') or not ROUNDS['safe'](row):
        return
    slug, h2, h3, aliases = rule
    names = tuple(aliases.get(row[k],row[k]) for k in ('a','b'))
    if names[0]!=names[1]:
        date = start.astimezone(TZ).date()
        return slug, date.year - int(date.month<7), (h2,h3), names


def fetch_tables(boards, fetch, clock, rounds=None, *, previous=True, limit=10, slugs=None, cached=None):
    """At most ten reviewed article pairs, ordered by unmet fixture demand."""
    now = clock()
    jobs = Counter()
    requested = defaultdict(set)
    for day,board in boards.items():
        for row in board['matches']:
            key = candidate(row,day,now)
            if not key or (slugs is not None and key[0] not in slugs):
                continue
            if row.get('standings') in (None,[None,None]) or (previous and
                    isinstance(row.get('standingsEvidence'),dict) and row['standingsEvidence'].get('basis')==BASIS):
                jobs[key[:2]] += 1
                requested[key[:2]].add(key[:3])
    tables, errors = {}, {}
    started = time.monotonic()
    for (slug,year), _ in jobs.most_common(max(0,min(10,limit))):
        for prior in ([False, True] if previous and slug not in SPLIT else [False]):
            if time.monotonic()-started >= 60:
                errors['leagueTables'] = 'deferred'
                return tables, errors
            if cached and all(snapshot((*key, ()), cached, now, prior) for key in requested[slug,year]):
                continue
            title = season_title(slug,year-int(prior))
            try:
                raw, checked = fetch(source_url(title), 43200 if prior else 3600)
                sections = parse(raw,title,checked,clock(),previous=prior)
                if not sections:
                    raise ValueError('No validated table')
                tables[title] = sections
            except INVALID as exc:
                errors[title] = type(exc).__name__
                break
    return tables, errors


def snapshot(key,tables,now,prior=False):
    slug,year,heading,_ = key
    if prior and slug in SPLIT:
        return
    year -= int(prior)
    if prior:
        heading = ADJACENT['prior_key'](slug,year,heading)
    if prior and slug=='National_League' and year==2025:
        heading = heading[0], 'Table'
    title = season_title(slug,year)
    sections = tables.get(title) if isinstance(tables,dict) else None
    table = sections.get(heading) if isinstance(sections,dict) else None
    if (not table or table.get('source') != source_url(title) or table.get('seasonYear') != year
            or table.get('previous') is not prior):
        return
    checked = ROUNDS['instant'](table.get('checkedAt'))
    if checked and dt.timedelta() <= now-checked <= dt.timedelta(days=1):
        return table


def pair(key, tables, now):
    table = snapshot(key,tables,now)
    if not table:
        return
    teams = []
    for name in key[-1]:
        hits = [s for s in table['rows'] if s['name']==name]
        if len(hits)!=1 or not hits[0]['played'] or not hits[0]['teamId']:
            return
        if key[0] in WOMEN_ARTICLES:
            size, clubs = WOMEN_ARTICLES[key[0]]
            if len(table['rows'])!=size or clubs.get(name)!=hits[0]['teamId']:
                return
        teams.append(hits[0])
    if teams[0]['teamId']!=teams[1]['teamId']:
        return table, teams


def attributes(table):
    return {k:table[k] for k in ('provider','source','checkedAt','asOf','season','scope','seasonYear',
                                 'license','attribution')}


def standing(team,table,row):
    overall = {k:team[k] for k in ('rank','points','played','wins','draws','losses')}
    overall.update({'for':team['goalsFor'],'against':team['goalsAgainst'],'difference':team['goalDifference']})
    return dict(team,**attributes(table),league=row['competition'],unit='points',basis=BASIS,
                gender='women' if row.get('gender')=='women' else 'men',views={'overall':overall})


def previous_pair(row,tables,day,now):
    """Bind each prior place to a unique current club article, never a bare name."""
    empty = [None,None]
    key = candidate(row,day,now)
    current = key and pair(key,tables,now)
    prior = current and snapshot(key,tables,now,True)
    if not prior or (key[0] in WOMEN_ARTICLES and len(prior['rows'])!=WOMEN_ARTICLES[key[0]][0]):
        return empty
    teams = current[1]
    proof = row.get('standingsEvidence')
    # Only use a pair that passed the board-level uniqueness checks in apply.
    stored = row.get('standings')
    if (not isinstance(proof,dict) or proof.get('basis')!=BASIS or proof.get('provider')!='Wikipedia'
            or proof.get('dailyBinding')!={k:row.get(k) for k in BINDING}
            or proof.get('source')!=current[0]['source']
            or proof.get('sourceTeamIds')!=[t['teamId'] for t in teams]
            or proof.get('sourceNames')!=[t['name'] for t in teams]
            or not isinstance(stored,list) or len(stored)!=2
            or any(not isinstance(s,dict) or s.get('source')!=proof['source']
                   or s.get('provider')!='Wikipedia' or s.get('name')!=t['name']
                   or s.get('teamId')!=t['teamId'] for s,t in zip(stored,teams))):
        return empty
    result = []
    for club in teams:
        hits = [s for s in prior['rows'] if s['teamId']==club['teamId'] or s['name']==club['name']]
        if len(hits)==1 and hits[0]['teamId']==club['teamId'] and hits[0]['played']:
            result.append(dict(**attributes(prior),rank=hits[0]['rank'],name=hits[0]['name'],
                               teamId=club['teamId'],sourceTeamId=club['teamId'],league=row['competition'],
                               basis='closed_same_league_verified_club_article'))
        elif hits:
            result.append(None)
        elif key[0]==JORDAN_W:
            result.append(jordan_promotion(current[0],club,row))
        else:
            result.append(SPLITS['promotion'](current[0],row,club))
    return result


def apply(rows,tables,day,now):
    """Publish complete missing pairs only. A native team's slot must be unique."""
    ids = Counter(r['id'] for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    slots, counts, eligible = Counter(), Counter(), []
    for row in rows:
        key = candidate(row,day,now)
        if not key:
            continue
        start = ROUNDS['instant'](row['start'])
        native = [(row['provider'],start,*key[:3],name) for name in key[3]]
        if row['provider']=='MoviOdds':
            native.append(('MoviOdds', row['sourceMatchId']))
        else:
            native.extend((row['provider'],start,row[k]) for k in ('aId','bId'))
        slots.update(native)
        eligible.append((row,key,native))
    for row,key,native in eligible:
        if (ids[row['id']]!=1 or any(slots[s]!=1 for s in native)
                or row.get('standings') not in (None,[None,None]) or row.get('standingsEvidence')):
            continue
        current = pair(key,tables,now)
        if not current:
            continue
        table,teams = current
        row['standings'] = [standing(t,table,row) for t in teams]
        row['standingsEvidence'] = dict(**attributes(table),basis=BASIS,
            sourceTeamIds=[t['teamId'] for t in teams],sourceNames=[t['name'] for t in teams],
            dailyBinding={k:row.get(k) for k in BINDING})
        counts[row['competition']] += 1
    n = sum(counts.values())
    return dict(fixtures=n,teamSides=2*n,byLeague=dict(counts))
