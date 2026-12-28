"""Trace a club across reviewed football divisions by its exact encyclopedia article.

Use only a complete, closed edition. A tier change can also be a lateral
move between regional divisions, so make no claim of promotion or relegation.
"""
from collections import Counter
import datetime as dt
from pathlib import Path
import runpy
from urllib.error import HTTPError

P = runpy.run_path(str(Path(__file__).with_name('football-week-previous.py')))
NATIONAL = ('National_League', 'National League', 'League table',
            {'AFC Hornchurch': 'Hornchurch', 'Fylde': 'AFC Fylde', 'Halifax Town': 'FC Halifax Town'})
LEAGUES = {
    ('England', 'National League'): NATIONAL,
    ('England', 'England. National League'): NATIONAL,
    ('Scotland', 'SPFL Championship'): ('Scottish_Championship', 'League table', '', {}),
    ('France', 'Ligue 2'): ('Ligue_2', 'Standings', 'League table',
                            {'AS Nancy Lorraine': 'Nancy', 'Dijon FCO': 'Dijon'}),
    ('Spain', 'LALIGA 2'): ('Segunda_División', 'League table', '', {'CD Sabadell': 'Sabadell'}),
    ('Portugal', 'Liga Portugal'): ('Primeira_Liga', 'Standings', 'League table', {'Maritimo': 'Marítimo'}),
    ('Saudi Arabia', 'Saudi Pro League'): ('Saudi_Pro_League', 'Standings', '',
        {'Al Fateh': 'Al-Fateh', 'Al Faisaly': 'Al-Faisaly', 'Al Riyadh': 'Al-Riyadh',
         'Al Diriyah': 'Al-Diriyah', 'Al Shabab': 'Al-Shabab'}),
}
NATIVE = {'England': 'eng.5', 'Scotland': 'sco.2', 'France': 'fra.2', 'Spain': 'esp.2',
          'Saudi Arabia': 'ksa.1', 'Portugal': 'por.1'}
PRIOR_ONLY = {'Ligue_1', 'Championnat_National', 'Primera_Federación', 'Liga_3_(Portugal)',
              'Saudi_Second_Division_League', 'I-League_2', 'Essex_Senior_Football_League',
              'Wessex_Football_League'}


def prior_key(slug, year, heading):
    if slug == 'Saudi_Pro_League' and year == 2025 and heading == ('Standings', ''):
        return 'League table', ''
    return heading


def closed_groups(title, table, key, info, text):
    """Recognize only the reviewed final matchday of each completed group.

    A date by itself never proves closure. Require a full double round robin,
    then let the common parser verify every rank, point, goal and game balance.
    """
    if title == '2025–26_Primera_Federación' and key == ('Group 1 (North West)', 'Managerial changes'):
        heading = table.xpath('preceding::*[self::h2 or self::h3 or self::h4][1]')
        if heading and heading[0].tag == 'h4' and text(heading[0]) == 'League table':
            key = (key[0], 'League table')
    dated = {
        ('2025–26_Primera_Federación', 'Group 2 (South East)'): ('24 May 2026', 'RFEF', 20),
        ('2025–26_Saudi_Second_Division_League', 'Group A'): ('10 April 2026', 'saff.com.sa', 16),
        ('2025–26_Saudi_Second_Division_League', 'Group B'): ('9 April 2026', 'saff.com.sa', 16),
    }.get((title, key[0]))
    if dated and key[1] == 'League table':
        date, source, size = dated
        prefix = f'Updated to match(es) played on {date}. '
        rows = table.xpath('./tbody/tr|./tr')[1:]
        if (info.startswith(prefix+'Source: '+source+'Rules for classification:')
                and len(rows) == size and all(
                    row.xpath('./th|./td')[2:3] and text(row.xpath('./th|./td')[2]) == str(2*(size-1))
                    for row in rows)):
            info = info[len(prefix):]
    return key, info

# (article, section, subsection) -> (country, tier, prior size, display name).
# The archived 2025-26 National League article uses "Table" as its subsection.
DIVISIONS = {
    ('Wessex_Football_League', 'Premier Division', 'League table'): ('England', 9, 20, 'Wessex League Premier Division'),
    ('Essex_Senior_Football_League', 'League table', ''): ('England', 9, 20, 'Essex Senior League'),
    ('National_League', 'National League', 'League table'): ('England', 5, 24, 'National League'),
    ('National_League', 'National League North', 'League table'): ('England', 6, 24, 'National League North'),
    ('National_League', 'National League South', 'League table'): ('England', 6, 24, 'National League South'),
    ('Northern_Premier_League', 'Premier Division', 'Premier Division table'):
        ('England', 7, 22, 'Northern Premier League Premier Division'),
    ('Southern_Football_League', 'Premier Division Central', 'Premier Division Central table'):
        ('England', 7, 22, 'Southern League Premier Division Central'),
    ('Southern_Football_League', 'Premier Division South', 'Premier Division South table'):
        ('England', 7, 22, 'Southern League Premier Division South'),
    ('Isthmian_League', 'Premier Division', 'Premier Division table'):
        ('England', 7, 22, 'Isthmian League Premier Division'),
    ('Scottish_Championship', 'League table', ''): ('Scotland', 2, 10, 'Scottish Championship'),
    ('Scottish_League_One', 'League table', ''): ('Scotland', 3, 10, 'Scottish League One'),
    ('Scottish_League_Two', 'League table', ''): ('Scotland', 4, 10, 'Scottish League Two'),
    ('NIFL_Premiership', 'Regular season', 'League table'): ('Northern Ireland', 1, 12, 'NIFL Premiership'),
    ('NIFL_Championship', 'Regular season', 'League table'): ('Northern Ireland', 2, 12, 'NIFL Championship'),
    ('Thai_League_1', 'League table', ''): ('Thailand', 1, 16, 'Thai League 1'),
    ('Thai_League_2', 'Standings', 'League table'): ('Thailand', 2, 18, 'Thai League 2'),
    ('Indian_Football_League', 'Regular season', 'League table'): ('India', 2, 10, 'Indian Football League'),
    ('I-League_2', 'League table', ''): ('India', 3, 10, 'I-League 2'),
    ('Ligue_1', 'League table', ''): ('France', 1, 18, 'Ligue 1'),
    ('Ligue_2', 'Standings', 'League table'): ('France', 2, 18, 'Ligue 2'),
    ('Championnat_National', 'Standings', 'League table'): ('France', 3, 18, 'Championnat National'),
    ('Segunda_División', 'League table', ''): ('Spain', 2, 22, 'Segunda División'),
    ('Primera_Federación', 'Group 1 (North West)', 'League table'): ('Spain', 3, 20, 'Primera Federación Group 1'),
    ('Primera_Federación', 'Group 2 (South East)', 'League table'): ('Spain', 3, 20, 'Primera Federación Group 2'),
    ('Primeira_Liga', 'Standings', 'League table'): ('Portugal', 1, 18, 'Primeira Liga'),
    ('Liga_Portugal_2', 'Standings', 'League table'): ('Portugal', 2, 18, 'Liga Portugal 2'),
    ('Liga_3_(Portugal)', 'Second stage', 'Promotion stage'): ('Portugal', 3, 8, 'Liga 3 Promotion stage'),
    ('Saudi_Pro_League', 'Standings', ''): ('Saudi Arabia', 1, 18, 'Saudi Pro League'),
    ('Saudi_First_Division_League', 'League table', ''): ('Saudi Arabia', 2, 18, 'Saudi First Division League'),
    ('Saudi_Second_Division_League', 'Group A', 'League table'): ('Saudi Arabia', 3, 16, 'Saudi Second Division Group A'),
    ('Saudi_Second_Division_League', 'Group B', 'League table'): ('Saudi Arabia', 3, 16, 'Saudi Second Division Group B'),
}
for article, sections in {
    'Northern_Premier_League': ('Division One East', 'Division One Midlands', 'Division One West'),
    'Southern_Football_League': ('Division One Central', 'Division One South'),
    'Isthmian_League': ('North Division', 'South Central Division', 'South East Division'),
}.items():
    for section in sections:
        DIVISIONS[article, section, section+' table'] = ('England', 8, 22, article.replace('_',' ')+' '+section)


def proposals(rows, day, now):
    """Temporary inputs for the independent lookup. Never modify a native standing."""
    by_id = {r['id']:r for r in rows}
    counts = Counter(r['id'] for r in rows)
    result = []
    for row in rows:
        if (row.get('provider') == 'ESPN' and 'kickoffConfirmed' not in row
                and (row.get('country'), row.get('competition')) in LEAGUES
                and P['TABLE']['espn_clock'](row)):
            row = dict(row, kickoffConfirmed=True)
        result.append(row)
        if ((row.get('country'), row.get('competition')) not in LEAGUES
                or row.get('standings') in (None, [None,None]) or not P['usable'](row, day)):
            continue
        if row['provider'] == 'ESPN':
            native = P['TABLE']['bound_snapshot'](row, day, now, prior_only=True)
        else:
            proof = row.get('standingsEvidence')
            mid = proof.get('sourceMatchId') if isinstance(proof,dict) else None
            native = (isinstance(mid,str) and counts[mid] == 1
                      and P['bridge'](row, by_id[mid], day, now))
        expected = NATIVE[row['country']]
        if native and native['sourceContexts'][0]['leagueSlug'] == expected:
            result[-1] = dict(row, standings=[None,None], standingsEvidence=None)
    return result


def context(league, row, tables, day, now):
    key = league['candidate'](row, day, now)
    if not key:
        return
    division = key[0], *key[2]
    system = DIVISIONS.get(division)
    if not system or system[0] != row['country']:
        return
    current = league['pair'](key, tables, now)
    prior = league['snapshot'](key, tables, now, True)
    if not current or not prior or len(prior['rows']) != system[2]:
        return
    candidates = [d for d, (country, tier, _, _) in DIVISIONS.items()
                  if country==system[0] and abs(tier-system[1]) <= 1 and d!=division]
    missing = [i for i,club in enumerate(current[1]) if not any(
        r['teamId']==club['teamId'] or r['name']==club['name'] for r in prior['rows'])]
    if missing:
        return key, current, system, candidates, missing


def supplement(boards, tables, errors, league, fetch, clock, attempts):
    """Load at most six additional closed pages via the caller's bounded paced fetch."""
    jobs = Counter()
    now = clock()
    for day, board in boards.items():
        for row in board['matches']:
            if row.get('competition') == 'Liga Portugal' and row.get('provider') == 'ESPN':
                key = league['candidate'](row, day, now)
                if key and key[0] == 'Primeira_Liga' and ({row.get('aId'), row.get('bId')} & {'552', '21607'}):
                    jobs[league['season_title']('Liga_Portugal_2', key[1]-1)] += 1
            details = context(league, row, tables, day, now)
            if details:
                key, _, _, candidates, _ = details
                jobs.update({league['season_title'](d[0], key[1]-1) for d in candidates})
    titles = []
    for title in jobs:
        last = league['ROUNDS']['instant'](attempts.get('prior:'+title))
        if (title in tables or title in errors or (last and last <= now
                and now-last < dt.timedelta(hours=6)
                and last.astimezone(league['TZ']).date() == now.astimezone(league['TZ']).date())):
            continue
        titles.append(title)
    for title in sorted(titles, key=lambda t:(-jobs[t], t))[:6]:
        try:
            raw, checked = fetch(league['source_url'](title), 43200)
            sections = league['parse'](raw, title, checked, clock(), previous=True)
            if not sections:
                raise ValueError('Unverified edition')
            tables[title] = sections
        except league['INVALID'] as exc:
            errors[title] = type(exc).__name__
            attempts['prior:'+title] = clock().isoformat()
            if isinstance(exc, TimeoutError) or isinstance(exc, HTTPError) and exc.code in (403,429,503):
                break


def previous_pair(league, row, tables, day, now):
    result = league['previous_pair'](row, tables, day, now)
    details = context(league, row, tables, day, now)
    if not details:
        return result
    key, (current, teams), system, candidates, missing = details
    proof = row.get('standingsEvidence')
    if (not isinstance(proof, dict) or proof.get('basis') != league['BASIS']
            or proof.get('provider') != 'Wikipedia' or proof.get('source') != current['source']
            or proof.get('checkedAt') != current['checkedAt']
            or proof.get('sourceTeamIds') != [t['teamId'] for t in teams]
            or proof.get('sourceNames') != [t['name'] for t in teams]
            or proof.get('dailyBinding') != {k:row.get(k) for k in league['BINDING']}
            or row.get('standings') != [league['standing'](t,current,row) for t in teams]):
        return result
    for i in missing:
        club = teams[i]
        hits = []
        for division in candidates:
            d = (division[0], key[1], division[1:], key[3])
            prior = league['snapshot'](d, tables, now, True)
            if not prior:
                continue
            for item in prior['rows']:
                if item['teamId']==club['teamId'] or item['name']==club['name']:
                    hits.append((division, prior, item))
        if len(hits) != 1 or result[i]:
            continue
        division, prior, item = hits[0]
        country, tier, size, label = DIVISIONS[division]
        # Both article pairs resolve to one canonical club page. Restrict
        # each reviewed move to its exact edition, league and club name.
        moved = (key[1] == 2026 and item['name'] == club['name']
                 and (division[0], item['teamId'], club['teamId'], club['name']) in {
                     ('Saudi_First_Division_League', 'Al-Diriyah_Club', 'Diriyah_Club', 'Al-Diriyah'),
                     ('Championnat_National', 'FC_Sochaux-Montbéliard', 'FC_Sochaux', 'Sochaux')})
        if len(prior['rows']) != size or (item['teamId'] != club['teamId'] and not moved) or not item['played']:
            continue
        result[i] = dict(**league['attributes'](prior), rank=item['rank'], name=item['name'],
                         teamId=club['teamId'], sourceTeamId=club['teamId'], league=label,
                         currentLeague=row['competition'], country=country, priorTier=tier,
                         currentTier=system[1], basis='closed_adjacent_wikipedia_division')
        if moved:
            result[i]['previousArticle'] = item['teamId']
    return result
