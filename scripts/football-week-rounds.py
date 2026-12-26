"""Bind explicit LiveScore matchdays to existing football fixtures. No I/O."""
from collections import Counter, defaultdict
import datetime as dt
import re
import unicodedata
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
BASIS = 'exact_livescore_league_teams_kickoff_ErnInf'
BINDING = ('provider', 'id', 'source', 'aId', 'bId', 'a', 'b', 'start', 'country', 'competition')
# Exact daily country and league -> LiveScore stage name and competition ID.
# No cup stages or venue-country exceptions.
LEAGUES = {
    ('England', 'English Premier League'): ('Premier League', '65'),
    ('England', 'Premier League'): ('Premier League', '65'),
    ('England', 'England. Premier League'): ('Premier League', '65'),
    ('England', 'EFL Championship'): ('Championship', '70'),
    ('England', 'EFL League One'): ('League 1', '71'),
    ('England', 'EFL League Two'): ('League 2', '72'),
    ('England', 'National League'): ('National League', '123'),
    ('England', 'England. National League'): ('National League', '123'),
    ('England', 'England. National League North'): ('National League: North', '568'),
    ('England', 'England. National League South'): ('National League: South', '569'),
    ('England', 'England. Northern Premier League'): ('Northern Premier League', '571'),
    ('England', 'England. Southern Premier League. Central'): ('Southern League Premier: Central', '574'),
    ('England', 'England. Southern Premier League. South'): ('Southern League Premier: South', '573'),
    ('Scotland', 'SPFL Premiership'): ('Premiership', '69'),
    ('Scotland', 'SPFL Championship'): ('Championship', '769'),
    ('Scotland', 'SPFL League One'): ('League 1', '770'),
    ('Scotland', 'SPFL League Two'): ('League 2', None),
    ('Wales', 'Wales. Premier League'): ('JD Cymru Premier', '130'),
    ('Italy', 'Italian Serie B'): ('Serie B', '110'),
    ('Italy', 'Serie A'): ('Serie A', '77'),
    ('Spain', 'LALIGA'): ('LaLiga', '75'),
    ('Spain', 'LALIGA 2'): ('LaLiga 2', '406'),
    ('France', 'Ligue 1'): ('Ligue 1', '68'),
    ('Belgium', 'Belgian Pro League'): ('Belgian Pro League', '73'),
    ('Belgium', 'Belgium. Jupiler League'): ('Belgian Pro League', '73'),
    ('Portugal', 'Liga Portugal'): ('Primeira Liga', '79'),
    ('Australia', 'A-League Men'): ('A-League', '128'),
    ('Australia', 'A-League Women'): ('A-League Women', '566'),
    ('Saudi Arabia', 'Saudi Pro League'): ('Saudi Professional League', '403'),
    ('Thailand', 'Thailand. Thai Premier League'): ('Thai League', None),
    ('Indonesia', 'Indonesia. Super League'): ('Super League', '1034'),
    ('India', 'Indian Football League'): ('Indian Football League', None),
}
# Reviewed senior club spellings from the 2026/27 boards. A variant
# requires both provider IDs and both names within this exact competition.
# Never strip FC, Town, reserve designations or accents across the feed.
TEAM_VARIANTS = {
    ('Betapilive', 'Belgium. Jupiler League', '5ab13270494765f3ca25709c', 'R. Charleroi'): ('Sporting Charleroi', '4417'),
    ('Betapilive', 'England. National League', '5ab28884494765f3ca35c508', 'Fylde'): ('AFC Fylde', '3389'),
    ('Betapilive', 'England. National League', '5ae00f72494765f3ca28debd', 'Halifax Town'): ('FC Halifax Town', '3348'),
    ('Betapilive', 'England. National League North', '5ab126da494765f3ca24160f', 'Macclesfield'): ('Macclesfield FC', '2897'),
    ('Betapilive', 'England. National League North', '5ab12813494765f3ca244524', 'Hednesford Town'): ('Hednesford', '3255'),
    ('Betapilive', 'England. National League North', '5abf522d494765f3ca19af1a', 'Harborough Town'): ('Harborough Town FC', '225555'),
    ('Betapilive', 'England. National League North', '5ae00fd7494765f3ca2d2f48', 'Hereford'): ('Hereford FC', '3117'),
    ('Betapilive', 'England. National League South', '5ab20ba7494765f3ca2dd64b', 'Hemel Hempstead Town'): ('Hemel Hempstead', '3135'),
    ('Betapilive', 'England. National League South', '5abc9d3c494765f3caca543b', 'Totton'): ('AFC Totton', '9727'),
    ('Betapilive', 'England. National League South', '5ae0122a494765f3ca3eac3b', 'Farnham'): ('Farnham Town', '260590'),
    ('Betapilive', 'England. Northern Premier League', '5ab12739494765f3ca241cf7', 'Gainsborough Trinity'): ('Gainsborough', '2959'),
    ('Betapilive', 'England. Northern Premier League', '5ab20ba9494765f3ca2dd887', 'Whitby Town'): ('Whitby', '3110'),
    ('Betapilive', 'England. Northern Premier League', '5ae00f6c494765f3ca289353', 'United of Manchester'): ('FC United of Manchester', '3003'),
    ('Betapilive', 'England. Northern Premier League', '5f607a10b1b47b36c07dd1a9', 'Rylands'): ('Warrington Rylands', '101157'),
    ('Betapilive', 'England. Northern Premier League', '62ea50e2f75a663f6963fa3f', 'Ilkeston'): ('Ilkeston Town', '10853'),
    ('Betapilive', 'England. Premier League', '5ab132b5494765f3ca259d70', 'Bournemouth'): ('AFC Bournemouth', '3928'),
    ('Betapilive', 'England. Southern Premier League. Central', '5abc9d3d494765f3caca6650', 'Stamford'): ('Stamford AFC', '9895'),
    ('Betapilive', 'England. Southern Premier League. Central', '5abf522d494765f3ca19b561', 'Bromsgrove'): ('Bromsgrove Sporting', '3278'),
    ('Betapilive', 'England. Southern Premier League. South', '5ab127c4494765f3ca243472', 'Basingstoke Town'): ('Basingstoke', '10346'),
    ('Betapilive', 'Indonesia. Super League', '6a8094867762417de82f7f55', 'Garuda Yaksa'): ('Garudayaksa FC', '4989'),
    ('Betapilive', 'Thailand. Thai Premier League', '5ab78da0494765f3ca6f99b2', 'Prachuap'): ('Prachuap FC', '10430'),
    ('Betapilive', 'Thailand. Thai Premier League', '5ab79fb8494765f3ca70c03b', 'Port'): ('Port FC', '4878'),
    ('Betapilive', 'Thailand. Thai Premier League', '5abf4ee6494765f3ca08f970', 'Rayong'): ('Rayong FC', '10266'),
    ('Betapilive', 'Thailand. Thai Premier League', '5b110574494765f3ca644aca', 'Ayutthaya United'): ('Ayutthaya United FC', '10274'),
    ('Betapilive', 'Thailand. Thai Premier League', '5e25f9e7b1b47b36c06d3a9e', 'Uthai Thani'): ('Uthai Thani FC', '12778'),
    ('Betapilive', 'Wales. Premier League', '5ab1fcff494765f3ca2cfa6f', 'Pen-y-Bont'): ('Penybont', '3024'),
    ('Betapilive', 'Wales. Premier League', '5ab20c14494765f3ca2de8a3', "Connah's Quay Nomads"): ("Connah's Quay", '2831'),
    ('Betapilive', 'Wales. Premier League', '5ab26c92494765f3ca33df4a', 'Caernarfon Town'): ('Caernarfon', '229'),
    ('Betapilive', 'Wales. Premier League', '5ab27d91494765f3ca34fb91', 'Llandudno'): ('Llandudno FC', '2903'),
    ('Betapilive', 'Wales. Premier League', '5ab3c12b494765f3ca43240d', 'The New Saints'): ('TNS', '278'),
    ('Betapilive', 'Wales. Premier League', '5ab6ac6c494765f3ca684f96', 'Haverfordwest County'): ('Haverfordwest', '288'),
    ('Betapilive', 'Wales. Premier League', '5abf51e6494765f3ca17c03b', 'Trefelin'): ('Trefelin BGC', '175552'),
    ('Betapilive', 'Wales. Premier League', '5abf51e6494765f3ca17c229', 'Ammanford AFC'): ('Ammanford', '2915'),
    ('ESPN', 'A-League Men', '5321', 'Adelaide United FC'): ('Adelaide United', '410'),
    ('ESPN', 'A-League Men', '5322', 'Perth Glory FC'): ('Perth Glory', '409'),
    ('ESPN', 'A-League Men', '5325', 'Central Coast Mariners FC'): ('Central Coast Mariners', '3627'),
    ('ESPN', 'A-League Women', '20280', 'Melbourne City'): ('Melbourne City FC W', '3629'),
    ('ESPN', 'A-League Women', '20281', 'Brisbane Roar'): ('Brisbane Roar FC W', '3644'),
    ('ESPN', 'A-League Women', '20282', 'Perth Glory'): ('Perth Glory W', '4613'),
    ('ESPN', 'A-League Women', '20283', 'Western Sydney'): ('Western Sydney Wanderers FC W', '3643'),
    ('ESPN', 'A-League Women', '20284', 'Melbourne Victory'): ('Melbourne Victory W', '4522'),
    ('ESPN', 'A-League Women', '20285', 'Sydney FC'): ('Sydney FC W', '4302'),
    ('ESPN', 'A-League Women', '20286', 'Adelaide United'): ('Adelaide United W', '4606'),
    ('ESPN', 'A-League Women', '20287', 'Newcastle Jets'): ('Newcastle Jets W', '4523'),
    ('ESPN', 'A-League Women', '20288', 'Canberra United'): ('Canberra United FC W', '3630'),
    ('ESPN', 'A-League Women', '21133', 'Wellington Phoenix'): ('Wellington Phoenix W', '191433'),
    ('ESPN', 'A-League Women', '21991', 'Central Coast Mariners'): ('Central Coast Mariners W', '269705'),
    ('ESPN', 'Belgian Pro League', '131235', 'RAAL La Louvière'): ('Raal La Louviere', '101587'),
    ('ESPN', 'Belgian Pro League', '17544', 'Antwerp'): ('Royal Antwerp', '333'),
    ('ESPN', 'Belgian Pro League', '22269', 'Lommel SK'): ('Lommel', '3239'),
    ('ESPN', 'Belgian Pro League', '3610', 'Cercle Brugge KSV'): ('Cercle Brugge', '319'),
    ('ESPN', 'Belgian Pro League', '3611', 'KAA Gent'): ('Gent', '390'),
    ('ESPN', 'Belgian Pro League', '3616', 'Royal Charleroi SC'): ('Sporting Charleroi', '4417'),
    ('ESPN', 'Belgian Pro League', '4691', 'Zulte-Waregem'): ('Zulte Waregem', '441'),
    ('ESPN', 'Belgian Pro League', '5579', 'OH Leuven'): ('Oud-Heverlee Leuven', '3469'),
    ('ESPN', 'Belgian Pro League', '5786', 'KV Kortrijk'): ('Kortrijk', '440'),
    ('ESPN', 'Belgian Pro League', '5807', 'Union St.-Gilloise'): ('Union St.Gilloise', '3468'),
    ('ESPN', 'Belgian Pro League', '606', 'KVC Westerlo'): ('Westerlo', '3238'),
    ('ESPN', 'Belgian Pro League', '936', 'Sint-Truidense'): ('St.Truiden', '4387'),
    ('ESPN', 'Belgian Pro League', '938', 'Racing Genk'): ('Genk', '286'),
    ('ESPN', 'EFL Championship', '334', 'Queens Park Rangers'): ('QPR', '2866'),
    ('ESPN', 'EFL Championship', '380', 'Wolverhampton Wanderers'): ('Wolves', '2985'),
    ('ESPN', 'EFL League One', '390', 'Milton Keynes Dons'): ('MK Dons', '3040'),
    ('ESPN', 'English Premier League', '331', 'Brighton & Hove Albion'): ('Brighton', '2918'),
    ('ESPN', 'Italian Serie B', '3337', 'Cesena'): ('Cesena FC', '4218'),
    ('ESPN', 'Italian Serie B', '3952', 'Padova'): ('Calcio Padova', '4098'),
    ('ESPN', 'Italian Serie B', '4055', 'US Avellino'): ('Avellino', '3904'),
    ('ESPN', 'LALIGA', '1068', 'Atlético Madrid'): ('Atletico Madrid', '2912'),
    ('ESPN', 'LALIGA 2', '11487', 'CD Sabadell'): ('Sabadell', '3731'),
    ('ESPN', 'Liga Portugal', '12698', 'FC Famalicao'): ('Famalicao', '3324'),
    ('ESPN', 'Liga Portugal', '21581', 'Casa Pia'): ('Casa Pia AC', '3130'),
    ('ESPN', 'Liga Portugal', '21610', 'Estrela'): ('CF Estrela da Amadora', '100980'),
    ('ESPN', 'Liga Portugal', '2994', 'Braga'): ('SC Braga', '4270'),
    ('ESPN', 'Liga Portugal', '3472', 'C.D. Nacional'): ('Nacional', '4063'),
    ('ESPN', 'National League', '10167', 'AFC Hornchurch'): ('Hornchurch', '3235'),
    ('ESPN', 'National League', '3138', 'Gateshead'): ('Gateshead FC', '2952'),
    ('ESPN', 'SPFL Championship', '253', 'Inverness Caledonian Thistle'): ('Inverness CT', '3141'),
    ('ESPN', 'SPFL Premiership', '250', 'St Mirren'): ('St. Mirren', '4689'),
    ('ESPN', 'SPFL Premiership', '261', 'Dundee'): ('Dundee FC', '3077'),
    ('ESPN', 'SPFL Premiership', '262', 'Heart of Midlothian'): ('Hearts', '4669'),
    ('ESPN', 'SPFL Premiership', '267', 'St Johnstone'): ('St. Johnstone', '4679'),
    ('ESPN', 'Saudi Pro League', '21827', 'Al Fayha'): ('Al Feiha', '3420'),
    ('ESPN', 'Saudi Pro League', '21964', 'Al Hazem'): ('Al Hazm', '444'),
}
CONFLICTS = ('conflict', 'sourceConflicts', 'roundConflict', 'genderConflict', 'countryConflict',
             'competitionConflict', 'kickoffConflict', 'timeConflict', 'mappingConflict',
             'supplemental', 'virtual', 'simulated', 'isVirtual', 'isSimulated')
EXCLUDED = re.compile(r'\b(?:tbd|tba|unknown|none|null|undefined|to be determined|to be announced|'
                      r'virtual|simulated|esports?|efootball|srl|u[- ]?\d{2}|under[- ]?\d{2}|youth|women)\b', re.I)


def source_url(day):
    return 'https://prod-public-api.livescore.com/v1/api/app/date/soccer/'+day.replace('-', '')+'/7?MD=1'


def number(value):
    return isinstance(value, str) and bool(re.fullmatch('[1-9][0-9]{0,18}', value))


def names(home, away):
    if not all(isinstance(n, str) and any(c.isalpha() for c in n) and not EXCLUDED.search(n)
               for n in (home, away)):
        return None
    pair = tuple(unicodedata.normalize('NFC', n.strip()).casefold() for n in (home, away))
    return pair if pair[0] != pair[1] else None


def instant(value):
    try:
        stamp = dt.datetime.fromisoformat(value)
        return stamp if stamp.tzinfo else None
    except (TypeError, ValueError):
        return None


def daily_key(row):
    country, league = row.get('country'), row.get('competition')
    if not isinstance(country, str) or not isinstance(league, str):
        return None
    mapping = LEAGUES.get((country, league))
    sides = names(row.get('a'), row.get('b'))
    start = instant(row.get('start'))
    if not mapping or not sides or not start or start.second or start.microsecond:
        return None
    try:
        local = start.astimezone(TZ)
    except OverflowError:
        return None
    if row.get('date') == local.date().isoformat() and row.get('time') == local.strftime('%H:%M'):
        return country, mapping[0], int(local.strftime('%Y%m%d%H%M%S')), sides


def reviewed_pair(row):
    result = []
    for side in ('a', 'b'):
        team = tuple(row.get(k) for k in ('provider', 'competition', side+'Id', side))
        if not all(isinstance(v, str) for v in team):
            return None
        result.append(TEAM_VARIANTS.get((*team[:3], team[3].strip()), (row[side], None)))
    return result if any(team_id for _, team_id in result) else None


def candidate_keys(row):
    """Count both spellings, including rows with an existing round, before joining."""
    key = daily_key(row)
    if not key:
        return ()
    pair = reviewed_pair(row)
    if pair:
        sides = names(pair[0][0], pair[1][0])
        if sides and sides != key[-1]:
            return key, (*key[:3], sides)
    return (key,)


def daily_slots(row, key):
    return [(*key[:3], row.get('provider'), row.get(side)) for side in ('aId', 'bId')
            if isinstance(row.get('provider'), str) and isinstance(row.get(side), str)]


def matched_sides(row, teams, ids, basis):
    source = names(*teams)
    if basis is None:
        return row['competition'] != 'A-League Women' and source == names(row['a'], row['b'])
    pair = reviewed_pair(row)
    return bool(basis == 'reviewed_provider_team_ids' and pair and source == names(pair[0][0], pair[1][0])
                and all(expected is None or expected == actual for (_, expected), actual in zip(pair, ids)))


def native_beta_clock(row):
    # expanded-sports.beta_normalize uses the native startsAt epoch, without
    # ESPN's timeValid flag. Require its complete native shape AND the matching
    # independent LiveScore Esd. Never accept recovered, null or denied times.
    event_id = row['id'].removeprefix('betapilive-football-')
    evidence = row.get('fieldEvidence', {})
    return (row.get('kickoffConfirmed', True) is True and row.get('countryBasis') == 'league'
            and row.get('discipline') == 'teams' and isinstance(evidence, dict) and 'time' not in evidence
            and row.get('statusDetail') in {'scheduled': ('scheduled',), 'completed': ('finished',),
                                            'live': ('live', 'in_progress')}.get(str(row.get('status')), ())
            and row.get('start') == f"{row.get('date')}T{row.get('time')}:00+07:00"
            and all(isinstance(v, str) and re.fullmatch('[0-9a-f]{24}', v)
                    for v in (event_id, row.get('aId'), row.get('bId')))
            and re.fullmatch(r'https://stats\.betapilive\.com/football/match/[A-Za-z0-9_-]+-'+event_id,
                             row['source']) is not None)


def safe(row):
    provider = row.get('provider')
    others = row.get('alsoReportedBy', [])
    if provider not in ('ESPN', 'Betapilive', 'AiScore', 'Scores24'):
        return False
    source, mid = row.get('source'), row.get('id')
    if not isinstance(source, str) or not source.startswith('https://') or not isinstance(mid, str):
        return False
    if provider == 'ESPN':
        event_id = mid.removeprefix('espn-football-')
        meta = row.get('matchMetadata', {})
        if (not number(event_id) or not re.fullmatch(r'https://www\.espn\.com/soccer/match/_/gameId/'
                +event_id+r'(?:/[^\s]*)?', source) or not isinstance(meta, dict)
                or meta.get('homeAwayVerified') is not True or meta.get('eventId') != event_id
                or meta.get('source') != source or meta.get('teamIds') != [row.get('aId'), row.get('bId')]
                or instant(meta.get('start')) != instant(row.get('start'))):
            return False
    if row.get('competition') == 'A-League Women':
        # Distinct women's league and team IDs. No general suffix stripping.
        pair = reviewed_pair(row)
        if row.get('gender') != 'women' or not pair or not all(i for _, i in pair):
            return False
    elif row.get('gender') not in (None, '', 'men'):
        return False
    confirmed = native_beta_clock(row) if provider == 'Betapilive' else row.get('kickoffConfirmed') is True
    return (re.fullmatch(provider.lower()+'-football-[a-zA-Z0-9_-]+', mid)
            and confirmed and row.get('sport', 'football') == 'football'
            and row.get('discipline') in (None, '', 'teams')
            and row.get('status') in ('scheduled', 'live', 'completed')
            and row.get('identityVerified') is not False and not any(row.get(k) for k in CONFLICTS)
            and all(isinstance(row.get(k), str) and re.fullmatch('[A-Za-z0-9_]+', row[k])
                    and row[k] != '0' and not EXCLUDED.search(row[k]) for k in ('aId', 'bId'))
            and row['aId'] != row['bId'] and isinstance(others, list)
            and all(isinstance(p, dict) and not p.get('mappingConflict') for p in others))


def valid_evidence(row, proof):
    """Preserve this one binding without trusting a new fixture provider."""
    key = daily_key(row)
    if not key or not safe(row) or not isinstance(proof, dict):
        return False
    country, league, kickoff, _ = key
    ids, teams = proof.get('sourceTeamIds'), proof.get('sourceTeams')
    n = proof.get('ErnInf')
    return (row.get('roundBasis') == proof.get('basis') == BASIS and proof.get('provider') == 'LiveScore'
            and proof.get('dailyBinding') == {k: row[k] for k in BINDING}
            and proof.get('source') == source_url(row['date']) and instant(proof.get('checkedAt')) is not None
            and proof.get('country') == country and proof.get('league') == league and proof.get('Esd') == kickoff
            and proof.get('competitionId') == LEAGUES[country, row['competition']][1]
            and number(proof.get('sourceMatchId')) and number(proof.get('stageId'))
            and isinstance(ids, list) and len(ids) == 2 and all(map(number, ids)) and ids[0] != ids[1]
            and (row.get('kickoffConfirmed') is True or proof.get('kickoffBasis') == 'native_startsAt_and_livescore_Esd')
            and isinstance(teams, list) and len(teams) == 2 and matched_sides(row, teams, ids, proof.get('teamNameBasis'))
            and number(n) and int(n) <= 46 and row.get('round') == 'Matchweek '+n)


def event_teams(event):
    a, b = event.get('T1'), event.get('T2')
    if all(isinstance(t, list) and len(t) == 1 and isinstance(t[0], dict) for t in (a, b)):
        return a[0], b[0]


def apply(rows, doc, day, now):
    stats = dict(filled=0, eligible=0, ambiguous=0, sourceEvents=0, sourceValid=False)
    if not isinstance(doc, dict) or type(doc.get('Ts')) is not int or not isinstance(doc.get('Stages'), list):
        return stats
    try:
        stamp = dt.datetime.fromtimestamp(doc['Ts'], dt.timezone.utc)
        if not dt.timedelta(0) <= now-stamp <= dt.timedelta(hours=24):
            return stats
    except (OSError, ValueError, TypeError, OverflowError):
        return stats
    stats['sourceValid'] = True
    events = defaultdict(list)
    event_ids = Counter()
    team_slots = Counter()
    for stage in doc['Stages']:
        if not isinstance(stage, dict) or not isinstance(stage.get('Events'), list):
            continue
        for event in stage['Events']:
            if not isinstance(event, dict):
                continue
            stats['sourceEvents'] += 1
            event_ids[str(event.get('Eid'))] += 1
            teams = event_teams(event)
            if not teams or type(event.get('Esd')) is not int:
                continue
            key = (str(stage.get('Cnm')), str(stage.get('Snm')), event['Esd'], names(*(t.get('Nm') for t in teams)))
            events[key].append((stage, event, teams))
            team_slots.update((*key[:3], str(t.get('ID'))) for t in teams)

    # Count duplicates before checking round presence or eligibility on either side.
    rows = [r for r in rows if isinstance(r, dict)]
    ids = Counter(str(r.get('id')) for r in rows)
    indexed = [(row, candidate_keys(row)) for row in rows]
    keys = Counter(key for _, candidates in indexed for key in candidates)
    slots = Counter(slot for r, ks in indexed if ks for slot in daily_slots(r, ks[0]))
    for row, candidates in indexed:
        evidence = row.get('fieldEvidence', {})
        checked = instant(row.get('checkedAt'))
        if (not candidates or row.get('date') != day or not safe(row) or not isinstance(evidence, dict)
                or not checked or checked > now
                or (row.get('kickoffConfirmed') is not True and now-checked > dt.timedelta(hours=24))
                or 'round' in evidence or row.get('round') not in ('', None) or row.get('roundBasis') not in ('', None)):
            continue
        stats['eligible'] += 1
        matched = [key for key in candidates if key in events]
        if not matched:
            continue
        if (ids[row['id']] != 1 or len(matched) != 1 or any(keys[k] != 1 for k in candidates)
                or any(slots[slot] != 1 for slot in daily_slots(row, candidates[0]))
                or len(events[matched[0]]) != 1):
            stats['ambiguous'] += 1
            continue
        key = matched[0]
        stage, event, teams = events[key][0]
        if (event_ids[str(event.get('Eid'))] != 1
                or any(team_slots[(*key[:3], str(t.get('ID')))] != 1 for t in teams)):
            stats['ambiguous'] += 1
            continue
        kickoff = instant(row['start'])
        if (type(event.get('Spid')) is not int or event['Spid'] != 1
                or any(obj.get(k) for obj in (stage, event, *teams) for k in CONFLICTS)
                or (row['status'] == 'scheduled' and (event.get('Eps') != 'NS' or kickoff <= now))
                or (row['status'] != 'scheduled' and kickoff > stamp)
                or (row['status'] == 'completed' and event.get('Eps') not in ('FT', 'AET', 'AP'))
                or (row['status'] == 'live' and not re.fullmatch(r"HT|[0-9]{1,3}(?:\+[0-9]+)?'", str(event.get('Eps'))))
                or event.get('kickoffConfirmed') is False or not number(event.get('ErnInf'))):
            continue
        proof = dict(provider='LiveScore', basis=BASIS, source=source_url(day), checkedAt=stamp.isoformat(),
                     sourceMatchId=event.get('Eid'), sourceTeamIds=[t.get('ID') for t in teams],
                     sourceTeams=[t['Nm'] for t in teams], stageId=stage.get('Sid'), competitionId=stage.get('CompId'),
                     country=key[0], league=key[1], Esd=event['Esd'], ErnInf=event['ErnInf'],
                     dailyBinding={k: row[k] for k in BINDING})
        if key != candidates[0]:
            proof['teamNameBasis'] = 'reviewed_provider_team_ids'
        if row.get('kickoffConfirmed') is not True:
            proof['kickoffBasis'] = 'native_startsAt_and_livescore_Esd'
        patch = dict(round='Matchweek '+event['ErnInf'], roundBasis=BASIS)
        if valid_evidence({**row, **patch}, proof):
            row.update(**patch, fieldEvidence={**evidence, 'round': proof})
            stats['filled'] += 1
    return stats
