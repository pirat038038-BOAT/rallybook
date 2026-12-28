"""Reviewed 2025–26 final standings. A first-stage place is never a final rank."""
import re
from urllib.parse import unquote


EGYPT = 'Egyptian_Premier_League'
INDIA = 'Indian_Football_League'
LOWER = 'I-League_2'
SLUGS = {EGYPT, INDIA, LOWER}
EGYPT_KEY = ('Regular season', '')
INDIA_KEY = ('Regular season', 'League table')
DOMAIN = 'https://en.wikipedia.org/wiki/'
FIELDS = ('played', 'wins', 'draws', 'losses', 'goalsFor', 'goalsAgainst', 'goalDifference', 'points')
IFL = 'https://indianfootballleague.in/points-table/i-league/'


def check(ok):
    if not ok:
        raise ValueError('Unverified split season')


def text(node):
    return ' '.join(node.text_content().split())


def article(link):
    href = unquote(link.get('href', ''))
    if href.startswith('/wiki/'):
        href = 'https://en.wikipedia.org' + href
    check(href.startswith(DOMAIN))
    return href[len(DOMAIN):]


def section(root, heading, size, note, source, *, separator=False):
    tables = []
    for table in root.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," wikitable ")]'):
        parent = table.xpath('preceding::h2[1]')
        last = table.xpath('preceding::*[self::h2 or self::h3][1]')
        if parent and (text(parent[0]), text(last[0]) if last[0].tag=='h3' else '') == heading:
            tables.append(table)
    check(len(tables) == 1)
    rows = tables[0].xpath('./tbody/tr|./tr')
    notes = tables[0].xpath('following-sibling::*[1]')
    check(rows and [text(c) for c in rows[0].xpath('./th')][:10] == 'Pos Team Pld W D L GF GA GD Pts'.split())
    check(notes and text(notes[0]).startswith(note) and 'citation needed' not in text(notes[0]).lower()
          and notes[0].xpath('.//a/@href')[:1] == [source])
    rows = rows[1:]
    # India's published overall table has one visual divider after the top six.
    if separator and len(rows) == size+1:
        check(not text(rows[6]) and len(rows[6].xpath('./td')) == 11 and not rows[6].xpath('.//*/*'))
        rows.pop(6)
    check(len(rows)==size)
    return rows


def integer(cell):
    value = re.sub(r'\[[a-z]\]$', '', text(cell)).replace('−', '-')
    check(re.fullmatch(r'[+-]?[0-9]{1,3}', value))
    return int(value)


def balanced(rows):
    check(sum(t['wins']-t['losses'] for t in rows)==0 and sum(t['draws'] for t in rows)%2==0
          and sum(t['goalsFor']-t['goalsAgainst'] for t in rows)==0)
    check(all(t['points']==3*t['wins']+t['draws'] and t['played']==t['wins']+t['draws']+t['losses']
              and t['goalsFor']-t['goalsAgainst']==t['goalDifference']
              and all(t[k]>=0 for k in FIELDS[:6]) for t in rows))


def ordered(rows):
    check(all(a['points']>=b['points'] for a,b in zip(rows,rows[1:])))


def group(rows, regular, offset, egypt):
    """Check local ranks and carry-forward arithmetic before assigning overall places."""
    clubs = {t['teamId']: t for t in regular[offset:offset+len(rows)]}
    finals, played = [], []
    for rank, row in enumerate(rows, 1):
        cells = row.xpath('./th|./td')
        check(len(cells)>=10 and integer(cells[0])==rank)
        links = cells[1].xpath('.//a[@href and not(ancestor::sup)]')
        check(len(links)==1)
        old = clubs.pop(article(links[0]), None)
        check(old and old['name']==text(links[0]))
        values = dict(zip(FIELDS, map(integer, cells[2:10])))
        check(values['goalsFor']-values['goalsAgainst']==values['goalDifference'])
        if egypt:
            # Both play-off groups carry points. Only the relegation table
            # already includes first-stage goals in its GF/GA/GD columns.
            for field in FIELDS[:4] if offset else FIELDS[:7]:
                values[field] += old[field]
        delta = {k: values[k]-old[k] for k in FIELDS}
        check(delta['played']==len(rows)-1)
        played.append(delta)
        finals.append(dict(old, **values, rank=offset+rank))
    check(not clubs)
    balanced(played)
    ordered(finals)
    return finals


def egypt_rows(root, parse_rows):
    regular = parse_rows(section(root, EGYPT_KEY, 21, 'Source: Soccerway (regular season)',
                                 'https://www.soccerway.com/egypt/premier-league-2025-2026/standings/'))
    check(all(t['played']==20 for t in regular))
    balanced(regular)
    ordered(regular)
    first = section(root, ('Championship play-offs',''), 7, 'Updated to match(es) played on 20 May 2026. Source: Soccerway',
                    'https://int.soccerway.com/national/egypt/premier-league/20252026/championship-round/r84773/')
    second = section(root, ('Relegation play-offs',''), 14, 'Updated to match(es) played on 29 May 2026. Source: Soccerway',
                     'https://www.soccerway.com/egypt/premier-league/standings/jaw9aQQF/standings/overall/')
    final = group(first, regular, 0, True) + group(second, regular, 7, True)
    balanced(final)
    # The 2025–26 link is a verified redirect to the current club article.
    for club in final:
        if club['teamId']=='Wadi_Degla' and club['name']=='Wadi Degla':
            club['teamId'] = 'Wadi_Degla_SC'
    check(len({t['teamId'] for t in final})==21)
    return final


def india_rows(root, parse_rows):
    regular = parse_rows(section(root, ('First stage','First stage league table'), 10, 'Source: IFL', IFL))
    check(all(t['played']==9 for t in regular))
    balanced(regular)
    ordered(regular)
    first = section(root, ('Promotion round','Points table'), 6, 'Source: IFL', IFL)
    second = section(root, ('Relegation round','Points table'), 4, 'Source: IFL', IFL)
    final = parse_rows(section(root, ('Final league table',''), 10, 'Source: IFL', IFL, separator=True))
    check(final == group(first,regular,0,False) + group(second,regular,6,False))
    return final


def india_lower(root, parse_rows):
    rows = section(root, ('League table',''), 10, 'Source: IFL AIFF',
                   'https://indianfootballleague.in/points-table/ileague-2/')
    teams = parse_rows(rows)
    check(teams[-1]['teamId']=='Sports_Academy_Tirur' and not any(teams[-1][k] for k in FIELDS)
          and all(t['played']==8 for t in teams[:-1]))
    balanced(teams)
    ordered(teams)
    return teams


def closed(root, title, parse_rows, metadata):
    """Caller validates canonical title, licence, retrieval time and edition."""
    if (metadata.get('previous') is not True or metadata.get('seasonYear')!=2025
            or metadata.get('asOf') is not None):
        return {}
    rules = {
        '2025–26_'+EGYPT: (EGYPT_KEY, 'Championship play-offs / Relegation play-offs', egypt_rows),
        '2025–26_'+INDIA: (INDIA_KEY, 'Final league table', india_rows),
        '2025–26_'+LOWER: (('League table',''), 'League table', india_lower),
    }
    if title not in rules:
        return {}
    key, scope, reader = rules[title]
    try:
        return {key: dict(metadata, scope=scope, rows=reader(root, parse_rows))}
    except ValueError:
        return {}


# The current Egyptian season names the three arrivals and their previous
# division explicitly. The division's standalone article redirects to a history.
PROMOTED = {'Abou_Qir_Fertilizers_SC':'Abou Qir', 'El_Qanah_FC':'El Qanah',
            'Asyut_Petroleum_SC':'Asyut Petroleum'}
DIVISION = 'Egyptian Second Division A'
PRIOR = '2025–26 '+DIVISION


def promotions(root, sections):
    table = sections.get(EGYPT_KEY)
    if not table or table.get('seasonYear')!=2026 or table.get('previous') is not False:
        return
    candidates = [p for p in root.xpath('//p[preceding::h2[1][normalize-space()="Teams"]]')
                  if PRIOR in text(p)]
    if len(candidates)!=1:
        return
    paragraph = candidates[0]
    links = paragraph.xpath('.//a[@href]')
    try:
        refs = [(article(a),text(a)) for a in links]
    except ValueError:
        return
    if (len(refs)!=5 or refs[0]!=(PRIOR.replace(' ','_'), PRIOR)
            or refs[2]!=('2013–14_Egyptian_Premier_League','2014 Season')):
        return
    # Read the order from the three linked clubs in the article. The allowlist
    # above verifies identity only and never determines a club's place.
    places = [refs[1], refs[3], refs[4]]
    if dict(places)!=PROMOTED or not set(places) <= {(t['teamId'],t['name']) for t in table['rows']}:
        return
    winner, second, third = (re.escape(name) for _,name in places)
    description = text(paragraph)
    if (re.search(r'\b(?:not|never|disputed|provisional|reversed|appeal)\b',description,re.I)
            or not re.fullmatch(r'A total of three teams were promoted to the league from the '+re.escape(PRIOR)+
                                rf'\. The first team was champions {winner}, [^.]+\. They were joined by {second}, '
                                rf'[^.]+by clinching the second promotion spot\. {third} were the last team to earn '
                                r'promotion, [^.]+after coming third\.', description)):
        return
    table['promotedFrom'] = PRIOR
    table['promotionOrder'] = [ident for ident,_ in places]


def promotion(table, row, club):
    ident = club['teamId']
    places = table.get('promotionOrder')
    if (PROMOTED.get(ident)!=club['name'] or table.get('promotedFrom') != PRIOR or row.get('country')!='Egypt'
            or not isinstance(places,list) or sorted(places)!=sorted(PROMOTED)
            or table.get('seasonYear')!=2026 or table.get('previous') is not False
            or unquote(table.get('source','')) != DOMAIN+'2026–27_'+EGYPT):
        return
    evidence = {k:table[k] for k in ('provider','source','checkedAt','license','attribution')}
    return dict(evidence, seasonYear=2025, season=PRIOR, asOf=None, scope='Teams', rank=places.index(ident)+1,
                teamId=ident, sourceTeamId=ident, name=club['name'], country='Egypt', league=DIVISION,
                currentLeague=row['competition'], currentTier=1, priorTier=2, basis='documented_wikipedia_promotion')
