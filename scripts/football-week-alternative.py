"""Published FotMob league pages and attributed RSSSF final tables.

The caller checks fixture provenance. Independently require an exact competition,
home and away identities, and kickoff in the league's own fixture list.
"""
import datetime as dt
import json
import re
from collections import Counter
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
LEAGUES = {
    ('Israel', 'Israel Premier League'): 127,
    ('Iraq', 'Iraq. Stars League'): 524, ('Iraq', 'Iraq Stars League'): 524,
    ('Nigeria', 'Nigeria. Premier League'): 533, ('Nigeria', 'Nigeria Premier League'): 533,
    ('Morocco', 'Morocco GNF 1'): 530,
}
RULES = {
    127: ('ISR', "Ligat ha'Al", 'ligat-haal', 14),
    128: ('ISR', 'Leumit League', 'leumit-league', 16),
    524: ('IRQ', 'Stars League', 'stars-league', 20),
    533: ('NGA', 'Professional Football League', 'professional-football-league', 20),
    530: ('MAR', 'Botola Pro', 'botola-pro', 16),
}
ALIASES = {
    127: {'Maccabi Petah Tikva':'Maccabi Petach Tikva', 'Hapoel Jerusalem':'Hapoel Jerusalem FC'},
    524: {'Mosul FC':'Al-Mosul', 'Al Shorta SC':'Al Shorta', 'Al Naft SC':'Al Naft',
          "Al Zawra'a":'Al Zawraa', 'Newroz SC':'Newroz', 'Erbil SC':'Erbil',
          'Al Jolan SC':'Al-Jolan SC', 'Al-Karkh SC':'Al Karkh', 'Karbala':'Karbalaa',
          'Ghaz Al-Shamal':'Ghaz Al-Shamal SC', 'Al-Kahrabaa':'Al Kahrabaa'},
    530: {'Difaa El Jadida':'Difaâ El Jadida', 'RSB Berkane':'RS Berkane',
          'WAC Casablanca':'Wydad Casablanca', 'HUSA Agadir':'Hassania Agadir'},
}
ARCHIVES = {
    530: ('tablesm/maro', 'Morocco', 'GNF I'),
    524: ('tablesi/iraq', 'Iraq', 'Iraqi Stars League'),
    533: ('tablesn/nig', 'Nigeria', 'NPFL'),
}
# RSSSF has no club identifiers. Only join previously reviewed club spellings.
CLUB_IDS = {
    530: {'MAS Fès':102043, 'RS Berkane':316652, 'Raja Casablanca':102049, 'FAR Rabat':102035,
          'WAC Casablanca':102050, 'DH El Jadida':102033, 'IR Tanger':316657, 'FUS Rabat':102036,
          'KAC Marrakech':102042, 'COD Meknès':102032, 'RCA Zemamra':950070, 'HUS Agadir':102037,
          'Union Touarga Sport':320835, 'Olympique Dcheira':570487, 'US Yaacub Mansour':1786714,
          'OC Safi':102047},
    524: {'Al-Quwa Al-Jawiya (Baghdad)':101656, 'Al-Shurta (Baghdad)':101655,
          'Arbil (Arbil)':101649, "Al-Zawra'a (Baghdad)":101659, 'Al-Karmah':1680577,
          'Al-Talaba (Baghdad)':101660, 'Al-Karkh (Baghdad)':191818, 'Newroz SC (Sulimaniya)':1298364,
          'Zakho (Zakho)':191814, 'Duhok (Duhok)':101650, 'Al-Nafit (Baghdad)':101661,
          'Diyala (Baquba)':165214, 'Mosul':1811191, 'Al-Gharraf (Dhi Qar)':1811195,
          "Al-Mina'a (Basra)":101644, 'Nafit Maysan (Amara)':191820, 'Kahrabaa (Baghdad)':101662},
    533: {'Rangers International FC (Enugu)':102054, 'Rivers United (Port Harcourt)':184466,
          '3SC Shooting Stars (Ibadan)':184465, 'Ikorodu City FC (Lagos)':1661097,
          'Bendel Insurance FC (Benin City)':102053, 'Nasarawa United FC (Lafia)':102062,
          'Abia Warriors FC (Umuahia)':520679, 'Barau FC (Kano)':1791636, 'Katsina United FC':818870,
          'Plateau United FC (Jos)':213295, 'Enyimba FC (Aba)':6623, 'Kun Khalifat FC (Owerri)':1791630,
          'Warri Wolves FC':154580, 'Niger Tornadoes FC (Minna)':102063, 'Kano Pillars FC':102059,
          'Kwara United FC (Ilorin)':102060},
}


def urls(league_id, year):
    current = f'https://www.fotmob.com/leagues/{league_id}/overview/{RULES[league_id][2]}'
    if league_id in ARCHIVES:
        return current, f'https://www.rsssf.org/{ARCHIVES[league_id][0]}{year}.html'
    return current, current + f'?season={year-1}%2F{year}'


def require(condition):
    if not condition:
        raise ValueError('Unverified published football table')


def instant(value):
    stamp = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(stamp.tzinfo)
    return stamp.astimezone(TZ)


def nigeria_championship(text):
    """Only the closed four-club championship, never a regional group rank."""
    marker = '<a name="2champ">Championship Round</a>'
    if text.count(marker) != 1 or '<a name="nnl">Nigeria National League</a>' not in text:
        return []
    section = text.split(marker)[1].split('</pre>')[0]
    if section.count('Final Table:') != 1:
        return []
    ids = {'Sporting Lagos':1533792, 'Inter Lagos FC':2133882,
           'Ranchers Bees (Kaduna)':184464, 'Doma United FC (Gombe)':1428850}
    pattern = r'^ *(\d+)\.(.+?) +3 +(\d+) +(\d+) +(\d+) +\d+- *\d+ +(\d+) *$'
    result = []
    for rank, name, wins, draws, losses, points in re.findall(pattern, section.split('Final Table:')[1], re.M):
        if (name not in ids or int(rank) != len(result)+1 or int(wins)+int(draws)+int(losses) != 3
                or int(wins)*3+int(draws) != int(points)):
            return []
        result.append(dict(teamId=str(ids[name]), name=name, rank=int(rank), tier=2))
    return result if len(result) == 4 and len({r['teamId'] for r in result}) == 4 else []


def archive_rows(raw, lid, year):
    _, country, league = ARCHIVES[lid]
    text = raw.decode('latin-1').replace('\r\n', '\n')
    edition = f'{year-1}/{year%100:02d}'
    require(f'<TITLE>{country} {edition}</TITLE>' in text and 'Author: Karel Stokkermans' in text)
    title = league if lid == 530 else f'{league} {edition}'
    rows = archive_section(text, title, CLUB_IDS[lid], RULES[lid][-1])
    if lid == 530 and year == 2026:
        clubs = {'MA Tétouan':102044, 'WS Temara':570488, 'US Amal Tiznit':1899432}
        try:
            promoted = archive_section(text, 'GNF II', clubs, 16)
        except ValueError:
            promoted = []
        rows.extend(dict(r, tier=2) for r in promoted)
    if lid == 533 and year == 2026:
        rows.extend(nigeria_championship(text))
    return rows


def archive_section(text, league, club_ids, size):
    marker = f'{league}</a></h4>'
    require(text.count(marker) == 1)
    body = text.split(marker)[1].split('</pre>')[0].strip()
    require(re.match(r'<pre>\s*Final Table:', body))
    played = 2*(size-1)
    pattern = (rf'^ *(\d+)\.(.+?)\s+{played}\s+(\d+)\s+(\d+)\s+(\d+)\s+'
               r'(\d+)-(\d+)\s+(\d+)([^\n]*)')
    rows, names, last = [], set(), 3*played
    for rank, name, w, d, l, gf, ga, pts, notes in re.findall(pattern, body, re.M):
        penalty = re.search(r'\[(-\d+)\]', notes)
        require(int(rank) == len(names)+1 and name not in names and int(pts) <= last)
        require(int(w)+int(d)+int(l) == played and
                int(w)*3+int(d)+(int(penalty[1]) if penalty else 0) == int(pts))
        names.add(name)
        last = int(pts)
        if name in club_ids:
            rows.append(dict(name=name, teamId=str(club_ids[name]), rank=int(rank)))
        if len(names) == size:
            break
    require(len(names) == size and rows)
    return rows


def standings(part, count, games=None, offset=0, deductions=None):
    require(not part.get('ongoing') and len(part['table']['all']) == count)
    result = []
    for rank, team in enumerate(part['table']['all'], 1):
        require(type(team['idx']) is int and team['idx'] == rank and not team.get('ongoing') and
                type(team['id']) is int and team['id'] > 0 and
                isinstance(team['name'], str) and team['name'].strip())
        played, w, d, l, pts = (team[k] for k in ('played','wins','draws','losses','pts'))
        penalty = team.get('deduction')
        if penalty is None:
            penalty = (deductions or {}).get(str(team['id']), 0)
        require(all(type(v) is int for v in (played,w,d,l,pts,penalty)) and
                min(w,d,l) >= 0 and w+d+l == played and (games is None or played == games) and
                penalty <= 0 and w*3+d+penalty == pts and (not result or result[-1]['points'] >= pts))
        score = re.fullmatch(r'(\d+)-(\d+)', team['scoresStr'])
        require(score and int(score[1])-int(score[2]) == team['goalConDiff'])
        result.append(dict(teamId=str(team['id']), name=team['name'], rank=rank+offset,
                           played=played, wins=w, draws=d, losses=l, points=pts, deduction=penalty,
                           goalsFor=int(score[1]), goalsAgainst=int(score[2]), goalDifference=team['goalConDiff']))
    return result


def fotmob(raw, lid, year, checked, previous):
    country, league, slug, size = RULES[lid]
    scripts = re.findall(rb'<script id="__NEXT_DATA__" [^>]*>(.*?)</script>', raw, re.S)
    require(len(scripts) == 1)
    page = json.loads(scripts[0])['props']['pageProps']
    meta = page['details']
    season = year - int(previous)
    require(meta['id'] == lid and meta['type'] == 'league' and meta['gender'] == 'male'
            and meta['country'] == country and meta['name'] == league and meta['seopath'] == slug
            and meta['selectedSeason'] == f'{season}/{season+1}' and meta['latestSeason'] == f'{year}/{year+1}')
    table, = page['table']
    data = table['data']
    require(data['ccode'] == country and data['leagueId'] == lid and data['leagueName'] == league)
    if previous and lid in (127, 128):
        # Final split groups retain the regular-season points and penalties.
        top, bottom, regular = data['tables']
        if lid == 127:
            groups = ('Championship Round', 'Relegation Round', 'Regular Season')
            cut, upper, lower = 6, 36, 33
        else:
            groups = ('Promotion Group', 'Relegation Group', 'Leumit League')
            cut, upper, lower = 8, 37, 37
        require(tuple(t['leagueName'] for t in data['tables']) == groups)
        base = standings(regular, size, 2*(size-1))
        deductions = {t['teamId']:t['deduction'] for t in base}
        rows = standings(top, cut, upper, deductions=deductions)
        rows += standings(bottom, size-cut, lower, cut, deductions)
        for part in (slice(None, cut), slice(cut, None)):
            require({t['teamId'] for t in base[part]} == {t['teamId'] for t in rows[part]})
    else:
        require(not data['composite'] and data['selectedSeason'] == meta['selectedSeason']
                and data['isCurrentSeason'] is (not previous))
        rows = standings(data, size, 2*(size-1) if previous else None)
    ids = {t['teamId'] for t in rows}
    require(len(ids) == len({t['name'] for t in rows}) == size
            and sum(t['wins'] - t['losses'] for t in rows) == 0)
    if previous:
        return rows, [], None
    schedule, completed, games = [], [], Counter()
    for match in page['fixtures']['allMatches']:
        status = match['status']
        require(all(type(status[k]) is bool for k in ('cancelled', 'started', 'finished')))
        if status['cancelled']:
            continue
        start = instant(status['utcTime'])
        home, away = str(match['home']['id']), str(match['away']['id'])
        require(home != away and home in ids and away in ids)
        if status['finished']:
            require(status['started'] and start <= checked)
            completed.append(start)
            games.update([home, away])
        if abs((start.date()-checked.date()).days) <= 9 and status['started'] == status['finished']:
            schedule.append([home, away, start.isoformat(), status['finished']])
    require(completed and checked-max(completed) <= dt.timedelta(days=21)
            and all(games[t['teamId']] == t['played'] for t in rows))
    return rows, schedule, max(completed).date().isoformat()


def parse(raw, league_id, year, checked, now, previous=False):
    """Read one edition. year is the start year of the current season in both calls."""
    stamp = instant(checked)
    require(stamp <= now and (previous or stamp.date() == now.astimezone(TZ).date()))
    season = year - int(previous)
    provider = attribution = 'FotMob'
    if previous and league_id in ARCHIVES:
        provider, attribution = 'RSSSF', 'Karel Stokkermans / RSSSF'
        rows, schedule, as_of = archive_rows(raw, league_id, year), [], None
    else:
        rows, schedule, as_of = fotmob(raw, league_id, year, stamp, previous)
    return dict(provider=provider, attribution=attribution, source=urls(league_id, year)[int(previous)],
                seasonYear=season, season=f'{season}/{season+1}', previous=previous, leagueId=league_id,
                scope='overall', rows=rows, fixtures=schedule, asOf=as_of, checkedAt=checked)


def attributes(table):
    return {k:table[k] for k in ('provider','attribution','source','checkedAt','asOf','seasonYear','season','scope')}


def previous_team(t, row, tables, lid, year, now):
    hits = []
    for source_lid in ((127, 128) if lid == 127 else (lid,)):
        closed = urls(source_lid, year)[1]
        prior = tables.get(closed)
        if (not prior or prior.get('leagueId') != source_lid or prior.get('source') != closed
                or not prior.get('previous') or prior.get('seasonYear') != year-1
                or instant(prior['checkedAt']) > now):
            if lid == source_lid:
                return
            continue
        hits.extend((prior, v) for v in prior['rows']
                    if v['teamId'] == t['teamId'] or v['name'] == t['name'])
    if len(hits) != 1 or hits[0][1]['teamId'] != t['teamId']:
        return
    prior, team = hits[0]
    result = dict(**attributes(prior), rank=team['rank'], name=team['name'], teamId=t['teamId'],
                  sourceTeamId=t['teamId'], league=row['competition'], basis='closed_same_league_verified_team')
    if prior['leagueId'] == 128 or team.get('tier') == 2:
        label = {127:'Israel Leumit League', 533:'Nigeria National League (Super 4)', 530:'Morocco GNF II'}[lid]
        result.update(league=label, currentLeague=row['competition'], country=row['country'],
                      currentTier=1, sourceTier=2, priorTier=2, basis='closed_adjacent_league_verified_team')
    return result


def lookup(row, day, now, tables):
    lid = LEAGUES.get((row.get('country'), row.get('competition')))
    if lid is None or row.get('gender') not in (None, '', 'men'):
        return
    start = instant(row['start'])
    if (start.date().isoformat() != day or row.get('date') != day or start.second or start.microsecond
            or row.get('time', start.strftime('%H:%M')) != start.strftime('%H:%M')):
        return
    year = start.year - int(start.month < 7)
    current = urls(lid, year)[0]
    table = tables.get(current)
    if (not table or table.get('leagueId') != lid or table.get('source') != current or table.get('previous')
            or table.get('seasonYear') != year or instant(table['checkedAt']) > now
            or instant(table['checkedAt']).date() != now.astimezone(TZ).date()):
        return
    pair = []
    for side in ('a', 'b'):
        name = ALIASES.get(lid, {}).get(row[side], row[side])
        hits = [t for t in table['rows'] if t['name'] == name]
        if len(hits) != 1 or not hits[0]['played']:
            return
        pair.append(hits[0])
    ids = [t['teamId'] for t in pair]
    if len(set(ids)) != 2 or table['fixtures'].count([*ids, start.isoformat(), start <= now]) != 1:
        return
    standings_pair, previous = [], []
    for t in pair:
        values = {k:t[k] for k in ('rank','points','played','wins','draws','losses')}
        values.update({'for':t['goalsFor'], 'against':t['goalsAgainst'], 'difference':t['goalDifference']})
        standings_pair.append(dict(t, **attributes(table), league=row['competition'], gender='men',
                                   basis='published_league_table', unit='points', views={'overall':values}))
        previous.append(previous_team(t, row, tables, lid, year, now))
    return dict(source=current, sourceTeamIds=ids, checkedAt=table['checkedAt'], asOf=table['asOf'],
                standings=standings_pair, previous=previous)
