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
}
# (article, section, subsection) -> (country, tier, prior size, display name).
# The archived 2025-26 National League article uses "Table" as its subsection.
DIVISIONS = {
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
        expected = 'eng.5' if row['country']=='England' else 'sco.2'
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
        if len(prior['rows']) != size or item['teamId'] != club['teamId'] or not item['played']:
            continue
        result[i] = dict(**league['attributes'](prior), rank=item['rank'], name=item['name'],
                         teamId=club['teamId'], sourceTeamId=club['teamId'], league=label,
                         currentLeague=row['competition'], country=country, priorTier=tier,
                         currentTier=system[1], basis='closed_adjacent_wikipedia_division')
    return result
