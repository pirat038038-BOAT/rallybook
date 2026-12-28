"""Re-use fresh standings on provider fixtures only after matching BOTH sides."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import gzip
import json
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
TZ = timezone(timedelta(hours=7))
SPORTS = {'FB': 'football', 'BB': 'basketball', 'VB': 'volleyball', 'AF': 'american-football'}
# Equivalent names within one competition only, never join by city or surname.
ALIASES = {
    'B1': {'kaa gent': 'gent', 'kv mechelen': 'mechelen', 'zulte-waregem': 'waregem'},
    'I2': {'hellas verona': 'verona'},
    'EC': {'aldershot town': 'aldershot', 'yeovil town': 'yeovil',
           'kidderminster harriers': 'kidderminster', 'sutton united': 'sutton',
           'southend united': 'southend', 'fc halifax town': 'halifax',
           'scunthorpe united': 'scunthorpe', 'carlisle united': 'carlisle',
           'hartlepool united': 'hartlepool', 'afc fylde': 'fylde',
           'afc hornchurch': 'hornchurch'},
    'VBM': {'power volley milano': 'allianz milano', 'monza': 'vero volley monza'},
    'VBW': {'chieri torino (w)': "chieri '76", 'cuneo (w)': 'granda cuneo'},
}
COMPETITIONS = {
    'FB-B1': ('Belgian Pro League', 'soccer/bel.1'),
    'FB-I2': ('Italian Serie B', 'soccer/ita.2'),
    'FB-E0': ('English Premier League', 'soccer/eng.1'),
    'FB-E1': ('EFL Championship', 'soccer/eng.2'),
    'FB-E2': ('EFL League One', 'soccer/eng.3'),
    'FB-E3': ('EFL League Two', 'soccer/eng.4'),
    'FB-WSL': ("Women's Super League", 'soccer/eng.w.1'),
    'FB-SP1': ('LALIGA', 'soccer/esp.1'),
    'FB-SP2': ('LALIGA 2', 'soccer/esp.2'),
    'FB-SC0': ('SPFL Premiership', 'soccer/sco.1'),
    'FB-SC1': ('SPFL Championship', 'soccer/sco.2'),
    'FB-D1': ('Bundesliga', 'soccer/ger.1'),
    'FB-D2': ('2. Bundesliga', 'soccer/ger.2'),
    'FB-I1': ('Serie A', 'soccer/ita.1'),
    'FB-T1': ('Turkish Super Lig', 'soccer/tur.1'),
    'FB-N1': ('Eredivisie', 'soccer/ned.1'),
    'FB-P1': ('Liga Portugal', 'soccer/por.1'),
    'FB-G1': ('Greek Super League', 'soccer/gre.1'),
    'FB-EC': ('National League', 'soccer/eng.5'),
    'FB-G0254': ('A-League Men', 'soccer/aus.1'),
    'FB-G0255': ('A-League Women', 'soccer/aus.w.1'),
    'AF-AFNFL': ('NFL', 'american-football/l-usa-nfl'),
    'BB-NBA': ('National Basketball Association', 'basketball/nba'),
    'BB-BX0005': ('NBA G League', 'basketball/nba-development'),
    'BB-XBB0003': ("NCAA Men's Basketball", 'basketball/mens-college-basketball'),
    'BB-XBB0004': ("NCAA Women's Basketball", 'basketball/womens-college-basketball'),
    'BB-XBB0037': ('Liga ACB', 'basketball/l-spain-spagnola-acb'),
    'VB-VBM': ('SuperLega', 'volleyball/l-italy-superlega'),
    'VB-VBW': ('Serie A1, women', 'volleyball/l-italy-serie-a1-women'),
    'VB-XVB0007': ('Liga Siatkowki', 'volleyball/l-poland-liga-siatkowki'),
    'VB-XVB0016': ('Superliga, women', 'volleyball/l-russia-superliga-women'),
}
PROVIDERS = {'ESPN': 'https://site.api.espn.com/apis/v2/sports/',
             'Scores24': 'https://scores24.live/en/'}


def key(value):
    return ' '.join(unicodedata.normalize('NFKC', value or '').casefold().split())


def stamp(value):
    try:
        d = datetime.fromisoformat((value or '').replace('Z', '+00:00'))
        if d.tzinfo:
            return d.astimezone(TZ)
    except (ValueError, TypeError, AttributeError):
        pass


def season_matches(label, season):
    match = re.fullmatch(r'(20\d\d)(?:[/\-](\d{2}|20\d\d))?', season)
    if not match:
        return False
    first, second = match.groups()
    if not second:
        return bool(re.search(r'(?<![\d/\-])' + first + r'(?![\d/\-])', label))
    return bool(re.search(r'\b(?:20)?' + first[-2:] + r'[/\-](?:20)?' + second[-2:] + r'\b', label))


def position(code, meta, fixture, side, now, table=None):
    ix = 'ab'.index(side)
    records = fixture.get('standings') or []
    entry = records[ix] if len(records) == 2 and isinstance(records[ix], dict) else {}
    if table and fixture.get('provider') == 'Scores24':
        # The refresh is independent of the event snapshot. Never copy a
        # timestamp onto an old value: bind the new row by source ID and name.
        tid = str(fixture.get(side+'Id') or '')
        rec = table['rows'].get(tid)
        newer = stamp(table.get('checkedAt'))
        old = stamp(entry.get('checkedAt'))
        if rec and newer and (not old or newer > old):
            entry = dict(rec, teamId=tid, provider='Scores24', basis='latest_verified_table',
                         checkedAt=table['checkedAt'], source=table['source'], scope=rec['scope'],
                         season=table['season'], views={'overall': rec})
    provider = entry.get('provider')
    rank, team_id = entry.get('rank'), str(entry.get('teamId') or '')
    if (provider not in PROVIDERS or provider != fixture.get('provider')
            or entry.get('basis') != 'latest_verified_table'
            or type(rank) is not int or rank < 1 or not team_id
            or team_id != str(fixture.get(side+'Id') or '')
            or not key(entry.get('name')) or key(entry['name']) != key(fixture[side])):
        return
    overall = (entry.get('views') or {}).get('overall') or {}
    if overall.get('rank') != rank or (overall.get('played') or 0) <= 0:
        return
    checked = stamp(entry.get('checkedAt'))
    if not checked or not timedelta(0) <= now - checked <= timedelta(hours=72):
        return
    checks = fixture.get('rankChecks') or []
    if ix < len(checks) and checks[ix]:
        failed = stamp(checks[ix].get('checkedAt'))
        if not failed or failed >= checked:
            return
    if not season_matches(entry.get('season') or '', meta.get('season') or ''):
        return
    if entry.get('gender') and key(entry['gender']) != key(meta.get('gender')):
        return
    source = entry.get('source') or ''
    expected = COMPETITIONS[meta['division']]
    if provider == 'ESPN':
        year = int(meta['season'][:4]) + int(code == 'BB' and '/' in meta['season'])
        if source.partition('?')[2] not in (f'season={year}', f'season={year}&groups=50&limit=1000'):
            return
    elif '?' in source:
        return
    if (key(fixture.get('competition')) != key(expected[0])
            or source.split('?')[0] != PROVIDERS[provider] + expected[1] + '/standings'):
        return
    kind = 'seed' if provider == 'ESPN' and code == 'BB' else 'source'
    if kind == 'seed' and not entry.get('scope'):
        return
    return [rank, kind, entry.get('scope') or '', entry['checkedAt'], provider,
            meta['season'], meta['id'], meta['division'], team_id, source]


def resolver(public, code, *, now=None, archive=None, tables=None):
    if code not in SPORTS:
        return lambda m, r, side: None
    now = now or datetime.now(TZ)
    # Lean builds stage only center assets. Reuse existing hourly snapshots.
    if archive is None:
        archive = Path(public) / 'sports-daily'
        if not (archive / SPORTS[code]).is_dir():
            archive = ROOT / 'dist/sports-daily'
    if code in ('BB','VB','AF') and tables is None and (ROOT/CACHE).is_file():
        with gzip.open(ROOT/CACHE) as stream:
            tables = json.load(stream)
    tables = tables or {}
    by_start = {}
    for offset in (range(-2, 8) if code != 'AF' else ()):
        day = str(now.date() + timedelta(days=offset))
        path = archive / SPORTS[code] / (day + '.json.gz')
        if not path.is_file():
            continue
        with gzip.open(path) as stream:
            fixtures = json.load(stream)['matches']
        for fixture in fixtures:
            kickoff = stamp(fixture.get('start'))
            if (not kickoff or str(kickoff.date()) != day or fixture.get('date') != day
                    or fixture.get('sourceConflicts') or fixture.get('status') not in ('scheduled','live','completed')
                    or not fixture.get('aId') or not fixture.get('bId') or fixture['aId'] == fixture['bId']
                    or (code != 'VB' and not any(fixture.get('standings') or []))):
                continue
            by_start.setdefault(kickoff, []).append(fixture)

    def get(meta, row, side):
        if (not meta or meta.get('code') != code or meta.get('kind') != 'League'
                or meta.get('division') not in COMPETITIONS
                or meta.get('division') != row.get('division') or meta.get('id') != row.get('edition')
                or meta.get('partial') or meta.get('tableOnly') or row.get('code') != code
                # An unconfirmed local result doesn't invalidate a provider's confirmed fixture.
                or row.get('status') not in ('scheduled','live','completed','unconfirmed')):
            return
        kickoff = stamp(row.get('start'))
        if not kickoff or row.get('date') != str(kickoff.date()):
            return
        if (meta['division'] in ('BB-NBA', 'AF-AFNFL') and tables.get(meta['division'])
                and -2 <= (kickoff.date() - now.date()).days <= 7):
            values = league_positions(tables[meta['division']], meta, row, now)
            if values:
                return values[side]
        if kickoff not in by_start:
            return
        aliases = ALIASES.get(meta.get('competition'), {})
        def names(game):
            return tuple(aliases.get(key(game[s]), key(game[s])) for s in 'ab')
        pair = names(row)
        if not all(pair) or pair[0] == pair[1]:
            return
        matches = []
        for fixture in by_start[kickoff]:
            country = key(fixture.get('country'))
            if country == 'united states':
                country = 'usa'
            if not country or country not in key(meta.get('country')).split(' / ') or names(fixture) != pair:
                continue
            rank = position(code, meta, fixture, side, now, tables.get(meta['division']))
            if rank:
                matches.append(rank)
        if matches and all(v == matches[0] for v in matches):
            return matches[0]
    return get


CACHE = 'data/open-positions/other.json.gz'


def published_table(body, sport, slug, source, now):
    # Hydrated public table only. Validate its current season, group scope,
    # unique participants and unbroken positions before replacing good data.
    parsed = re.search(rb'window\.__REACT_QUERY_STATE__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)', body)
    if not parsed:
        raise ValueError('Missing standings')
    data = {}
    for query in json.loads(json.loads(parsed[1].decode()))['queries']:
        k = query['queryKey'][0]
        if k.get('path') != {'sportSlug': sport, 'leagueSlug': slug}:
            continue
        kind = k.get('_id')
        if kind in ('leaguesSeasons', 'leaguesStandings'):
            if kind in data:
                raise ValueError('Multiple league tables')
            data[kind] = query['state']['data']['data']
    season, = (s for s in data['leaguesSeasons'] if s.get('current') is True)
    board = data['leaguesStandings']
    if (not season.get('id') or not season.get('name') or not season.get('year')
            or board['uniqueTournament'] != slug or board['season'] != season['year']):
        raise ValueError('Foreign season')
    nba = sport == 'basketball' and slug == 'usa-nba'
    nfl = sport == 'american-football' and slug == 'usa-nfl'
    selected = board['tables']
    if nfl:
        # Overall rank is explicitly published separately from the conference,
        # division and ESPN playoff seed. Require all 32 teams in that table.
        selected = [g for g in selected if g['leagueTableName'] == season['name']]
        if len(selected) != 1 or len(selected[0]['items']) != 32:
            raise ValueError('Incomplete NFL overall table')
    elif nba:
        groups = {'Regular season Eastern Conference','Regular season Western Conference'}
        if len(board['tables']) != 2 or {g['leagueTableName'] for g in board['tables']} != groups:
            raise ValueError('Expected NBA conferences')
    elif len(board['tables']) != 1:
        raise ValueError('Multiple groups')
    rows = {}
    for group in selected:
        places = []
        for entry in group['items']:
            if (entry['leagueSlug'] != slug or entry['sportSlug'] != sport
                    or entry['seasonId'] != season['id'] or entry['seasonName'] != season['name']
                    or entry['seasonYear'] != season['year']):
                raise ValueError('Mixed season')
            team = entry['team']
            team_id = str(team['id'])
            name = team['name']
            rank = entry['position'] if nba or nfl else entry['positionTotal']
            played = entry['matchesTotal']
            if (not team_id.isdigit() or int(team_id) <= 0 or team_id in rows or not key(name)
                    or type(rank) is not int or type(played) is not int or played < 1):
                raise ValueError('Incomplete or duplicate entry')
            places.append(rank)
            rows[team_id] = dict(name=name, rank=rank, played=played, scope=group['leagueTableName'],
                                 gender={'male':'men','female':'women'}.get(team.get('gender')))
        if (len(places) < 6 or (nba and len(places) != 15)
                or sorted(places) != list(range(1, len(places)+1))):
            raise ValueError('Partial table')
    return dict(source=source, season=season['name'], checkedAt=now.isoformat(), rows=rows)


def league_positions(table, meta, row, now):
    # Team IDs differ across providers. Require an exact, unambiguous team
    # name on a complete roster for this league and season.
    checked = stamp(table.get('checkedAt'))
    if not checked or not timedelta(0) <= now-checked <= timedelta(hours=72) or key(meta.get('gender'))!='men':
        return
    if meta['division'] == 'AF-AFNFL':
        year = meta.get('season','')
        if (not re.fullmatch(r'20[0-9]{2}',year) or meta.get('ref') != year
                or table['season'] != f'NFL {year[-2:]}/{(int(year)+1)%100:02d}'
                or table['source'] != PROVIDERS['Scores24']+'american-football/l-usa-nfl/standings'
                or meta.get('country') != 'USA' or meta.get('league') != 'NFL' or len(table['rows']) != 32):
            return
    elif (not season_matches(table['season'], meta['season'])
            or table['source'] != PROVIDERS['Scores24']+'basketball/l-usa-nba/standings'
            or meta.get('country') != 'USA / Canada' or meta.get('league') != 'NBA' or len(table['rows']) != 30):
        return
    values = {}
    for side in 'ab':
        team = key(row[side])
        if team == 'la clippers':
            team = 'los angeles clippers'
        found = [(tid, v) for tid,v in table['rows'].items() if key(v['name']) == team]
        if len(found) != 1:
            return
        tid, rec = found[0]
        if rec['gender'] != 'men':
            return
        values[side] = [rec['rank'], 'source', rec['scope'], table['checkedAt'], 'Scores24',
                        meta['season'], meta['id'], meta['division'], tid, table['source']]
    if values['a'][8] != values['b'][8]:
        return values


def refresh(read_committed):
    import runpy
    io = runpy.run_path(str(ROOT/'scripts/open-positions.py'))
    try:
        doc = io['read'](read_committed(CACHE))
    except (FileNotFoundError, KeyError, TypeError, ValueError, EOFError, OSError):
        doc = {}
    now = datetime.now(TZ)
    last = stamp(doc.get('attempt'))
    if last and timedelta(0) <= now-last < timedelta(hours=12):
        return {}
    doc['attempt'] = now.isoformat()
    for division, (_, path) in COMPETITIONS.items():
        if division == 'BB-NBA':
            path = 'basketball/l-usa-nba'
        elif division != 'AF-AFNFL' and not division.startswith('VB-'):
            continue
        source = PROVIDERS['Scores24'] + path + '/standings'
        try:
            sport, slug = path.split('/l-')
            table = published_table(io['fetch'](source, 2_000_000), sport, slug, source, now)
            prior = doc.get(division, {})
            if prior.get('season') == table['season'] and len(prior['rows']) > len(table['rows']):
                raise ValueError('Short table')
            doc[division] = table
        except Exception as exc:
            print('::warning::Retained Scores24 standings', division, type(exc).__name__)
    return {CACHE: io['encode'](doc)}
