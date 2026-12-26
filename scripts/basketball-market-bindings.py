"""Reviewed league and team identities for the basketball odds importer.

Names are scoped to a competition and native club ID. They never change a
fixture or identify a game alone. A unique two-team match and an exact UTC
tipoff must agree, including for replay of the stored market archive.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import re
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
SOURCE = 'https://moviodds.com/odds?sport=basketball'
# (fixture provider, country, exact competition) -> market competition
LEAGUES = {
    ('Betapilive', 'Asia', 'East Asia Super League'): 'East Asia Super League',
    ('Betapilive', 'Australia', 'Australia. NBL'): 'NBL',
    ('Betapilive', 'China', 'China Championship'): 'China CBA',
    ('Betapilive', 'Europe', 'ABA League'): 'Adriatic League',
    ('Betapilive', 'Europe', 'Latvian-Estonian League'): 'Latvia-Estonia BL',
    ('Betapilive', 'Germany', 'Germany. BBL'): 'Germany Bundesliga',
    ('Betapilive', 'Japan', 'Japan. B League One'): 'Japan B League One',
    ('Betapilive', 'Japan', 'Japan. B League Premier'): 'Japan B League Premier',
    ('Betapilive', 'Poland', 'Poland. Energa Basket Liga'): 'Poland PLK',
    ('Betapilive', 'Serbia', 'Serbia. BLS'): 'Serbia KLS',
    ('Betapilive', 'South Korea', 'South Korea. KBL'): 'Korea KBL',
    ('Betapilive', 'Taiwan', 'Taiwan Championship. TPBL'): 'Taiwan TPBL',
    ('Betapilive', 'Turkey', 'Turkey. Second League'): 'Türkiye TB2L',
    ('Betapilive', 'Turkey', 'Turkey. Super League'): 'Türkiye BSL',
    ('Betapilive', 'Turkey', 'Turkey. TBL'): 'Türkiye TBL',
    ('ESPN', 'Australia', 'National Basketball League'): 'NBL',
    ('Scores24', 'England', 'SLB'): 'Great Britain SLB',
    ('Scores24', 'Spain', 'Liga ACB'): 'Spain Liga ACB',
}
# (market competition, provider club ID, native display name) -> full market spelling
CLUBS = {
    ('Adriatic League', '5ab6a11a494765f3ca67b08a', 'KK Partizan'): 'Partizan',
    ('China CBA', '5ab12850494765f3ca244e5f', 'Beijing Shougang Ducks'): 'Beijing Ducks',
    ('East Asia Super League', '6362c62494fca712b49f7787', 'Taoyuan Pauian Pilots'): 'Taoyuan Pilots',
    ('Germany Bundesliga', '5ab1fcfe494765f3ca2cf9ce', 'Loewen Braunschweig'): 'Braunschweig',
    ('Great Britain SLB', 'ts_8yomovt2zexq0j6', 'Liverpool'): 'Liverpool Basketball',
    ('Japan B League One', '5b4d949db3cf6d8f7f3e4d96', 'Rizing Fukuoka'): 'Rising Zephyr Fukuoka',
    ('Japan B League Premier', '5ab5eb3e494765f3ca5bd084', 'Ryukyu Golden Kings Okinawa'): 'Ryukyu Golden Kings',
    ('Japan B League Premier', '5ab5eb41494765f3ca5bd132', 'Toshiba Kawasaki Brave Thunders'): 'Kawasaki Brave Thunders',
    ('Japan B League Premier', '5ab5eb44494765f3ca5bd1f7', 'Shiga Lakestars'): 'Shiga Lakes',
    ('Korea KBL', '5ab12f7a494765f3ca24fa1c', 'Red Boosters Anyang'): 'Anyang Red Boosters',
    ('Korea KBL', '5ab37f3c494765f3ca3ef1c9', 'Suwon KT Sonicboom'): 'Suwon Sonicboom',
    ('Korea KBL', '5ab4d0cc494765f3ca4e5904', 'Wonju Dongbu Promy'): 'Wonju Promy',
    ('NBL', '5d318a0adc49007c512f9583', 'South East Melbourne Phoenix'): 'SE Melbourne Phoenix',
    ('Poland PLK', '5ab12675494765f3ca240f95', 'Zastal Zielona Gora'): 'Zielona Gora',
    ('Serbia KLS', '5ab276ad494765f3ca348d2f', 'Metalac Valjevo'): 'Metalac',
    ('Spain Liga ACB', '124540', 'CB Coruna'): 'Leyma Coruna',
    ('Spain Liga ACB', '25134', 'Casademont Zaragoza'): 'Zaragoza',
    ('Spain Liga ACB', '3544', 'Joventut Badalona'): 'Joventut',
    ('Spain Liga ACB', '3545', 'Valencia Basket'): 'Valencia',
    ('Spain Liga ACB', '3547', 'Rio Breogan'): 'Breogan',
    ('Spain Liga ACB', '3553', 'Kosner Baskonia'): 'Baskonia',
    ('Spain Liga ACB', '3560', 'Basquet Manresa'): 'Manresa',
    ('Spain Liga ACB', '37171', 'Monbus Obradoiro'): 'Obradoiro',
    ('Spain Liga ACB', '554962', 'Basquet Girona'): 'Girona',
    ('Spain Liga ACB', '5615', 'Surne Bilbao'): 'Bilbao',
    ('Spain Liga ACB', '78043', 'La Laguna Tenerife'): 'Tenerife',
    ('Taiwan TPBL', '650bd84c94fca712b4b44ca9', 'Taipei Mars'): 'Taipei Taishin Mars',
    ('Türkiye TB2L', '616ede7ff75a663f69301e00', 'Tesvikiye SK'): 'Tesvikiye',
    ('Türkiye TBL', '5ab265c1494765f3ca334de6', 'TED Ankara Kolejliler'): 'TED Ankara',
}


def instant(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return parsed if parsed.tzinfo else None
    except (ValueError, TypeError, AttributeError):
        return None


def eligible(row):
    if (row.get('supplemental') or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False
            or row.get('genderConflict') or row.get('ageGroup') or row.get('gender') not in ('', 'men')
            or row.get('discipline') != 'teams' or row.get('sport', 'basketball') != 'basketball'
            or not isinstance(row.get('alsoReportedBy', []), list)
            or any(not isinstance(p, dict) or p.get('mappingConflict') for p in row.get('alsoReportedBy', []))):
        return
    if not all(isinstance(row.get(k), str) and row[k].strip() for k in
               ('aId','bId','a','b','country','competition','provider','id','start','source')):
        return
    league = LEAGUES.get((row['provider'], row['country'], row['competition']))
    start = instant(row['start'])
    if not league or not start or row['aId'] == row['bId'] or row['a'] == row['b']:
        return
    local = start.astimezone(TZ)
    if (row.get('date') != str(local.date()) or row.get('time') != local.strftime('%H:%M')
            or any(re.search(r'\b(?:women|female|ladies|youth|u[ -]?\d\d|junior|reserves?|3x3|virtual|esports?)\b|\(W\)',
                             row[side], re.I) for side in 'ab')):
        return
    ids = [row['aId'], row['bId']]
    mid, url = row['id'], row['source']
    if row['provider'] == 'Betapilive':
        match = re.fullmatch('betapilive-basketball-([a-f0-9]{24})', mid)
        if (not match or not all(re.fullmatch('[a-f0-9]{24}', team) for team in ids)
                or not re.fullmatch(r'https://stats\.betapilive\.com/basketball/match/[a-z0-9-]+-'+match[1], url)):
            return
    else:
        contexts = [c for c in row.get('sourceContexts') or [] if isinstance(c, dict)
                    and c.get('provider') == row['provider']]
        if len(contexts) != 1:
            return
        c = contexts[0]
        if c.get('source') != url or c.get('teamIds') != ids or c.get('leagueName') != row['competition']:
            return
        if row['provider'] == 'ESPN':
            match = re.fullmatch('espn-basketball-([1-9][0-9]*)', mid)
            if (not match or c.get('feed') != 'basketball/nbl' or c.get('leagueSlug') != 'nbl'
                    or row.get('kickoffConfirmed') is not True
                    or not re.fullmatch(r'https://www\.espn\.com/nbl/game/_/gameId/'+match[1]+'(?:/[a-z0-9-]+)?', url)):
                return
        elif (c.get('leagueSlug') != {'Spain':'spain-spagnola-acb','England':'slb'}.get(row['country'])
              or c.get('sourceTeamIds') != ids or not c.get('providerMatchId')
              or not url.startswith('https://scores24.live/en/basketball/m-')
              or mid != 'scores24-basketball-' + str(c['providerMatchId'])):
            return
    return league, start


def index(rows, key):
    by_pair = defaultdict(list)
    for row in rows:
        scope = eligible(row)
        if not scope:
            continue
        league, start = scope
        names = [{key(row[k]), key(CLUBS.get((league, row[k+'Id'], row[k]), row[k]))} for k in 'ab']
        if names[0] & names[1]:
            continue
        for a in names[0]:
            for b in names[1]:
                if a and b:
                    by_pair[(league, tuple(sorted((a,b))))].append((start, a, row))
    return by_pair


def bind(m, lookup, key, compatible):
    start = instant(m.get('kickoff_utc'))
    if (not start or m.get('kickoffConfirmed') is False or m.get('sourceConflicts')
            or m.get('gender') not in (None, '', 'men') or m.get('discipline') not in (None,'','teams')
            or m.get('ageGroup') or not all(isinstance(m.get(k), str) for k in ('home','away','league'))):
        return
    h, a = key(m['home']), key(m['away'])
    candidates = [c for c in lookup.get((m['league'], tuple(sorted((h,a)))), [])
                  if abs(c[0]-start) <= timedelta(hours=1)]
    if len(candidates) > 1:
        # An exact spelling must not override an ambiguous club alias.
        return False
    if not candidates:
        return
    kickoff, first, row = candidates[0]
    if kickoff == start and compatible(m, row):
        return dict(row, _movioddsReversed=h != first, _movioddsMappingMode='verified_basketball_league_and_clubs')


def binding(row):
    return {k: row[k] for k in ('id', 'provider', 'aId', 'bId', 'start')}


def source_context(raw):
    fields = ('country','gender','ageGroup','discipline','kickoffConfirmed','identityVerified')
    context = {k:raw[k] for k in fields if k in raw and isinstance(raw[k], (str, bool))}
    if raw.get('sourceConflicts') or raw.get('conflict'):
        context['sourceConflicts'] = True
    return context


def _links(rows, catalog, now, mo):
    """Recheck the provider catalogue on the same fixture window, without a new API call."""
    if not isinstance(catalog, dict) or catalog.get('sport') != 'basketball':
        return {}
    at = instant(catalog.get('checkedAt'))
    source = catalog.get('sourceCatalog')
    if not at or not timedelta(0) <= now-at <= timedelta(days=1) or not isinstance(source, list):
        return {}
    matches = []
    for s in source:
        if not isinstance(s,dict) or not all(isinstance(s.get(k),str) and s[k].strip() for k in
                                              ('sourceMatchId','home','away','league','kickoffUtc')):
            return {}
        matches.append(dict(id=s['sourceMatchId'], home=s['home'], away=s['away'],
                            league=s['league'], kickoff_utc=s['kickoffUtc'], **source_context(s)))
    _, links, _ = mo['resolve_board'](matches, rows, 'basketball', {})
    out = {}
    for m, s in zip(matches, source):
        row = links.get(m['id'])
        if not row or not eligible(row) or instant(row['start']) != instant(m['kickoff_utc']):
            continue
        if (m.get('identityVerified') is False or m.get('gender') not in (None,'','men')
                or m.get('ageGroup') or not mo['compatible_context'](m,row)):
            continue
        if s.get('state') == 'review_only':
            if s.get('reason') not in ('participant_or_kickoff_mismatch','league_or_ambiguous') or s.get('matchId'):
                continue
        elif s.get('state') != 'matched' or s.get('matchId') != row['id']:
            continue
        mid = mo['supplemental_id']('basketball', m)
        if mid:
            out[m['id']] = (m, mid, row)
    return out


def _pair(legs, row, now, live):
    # A source_display observation is prematch only under the MoviOdds
    # adapter's complete match + timestamp contract. Never retime a quote.
    if len(legs) != 2 or {q.get('selection') for q in legs} != {'A','B'}:
        return False
    if len({q.get('sourceSelectionId') for q in legs}) != 2:
        return False
    if any(legs[0].get(k) != legs[1].get(k) for k in
           ('sourceMarketGroupId','checkedAt','downloadedAt','phase','stage','sourceMatchId','matchId')):
        return False
    start = instant(row['start'])
    for q in legs:
        quoted, checked, downloaded = (instant(q.get(k)) for k in ('quotedAt','checkedAt','downloadedAt'))
        if (not quoted or not checked or not downloaded or not quoted <= checked <= downloaded <= now
                or q.get('bookmaker') != 'bet365' or q.get('line') not in ('',None)
                or q.get('provider') != 'MoviOdds' or q.get('source') != SOURCE
                or q.get('market') != 'moneyline' or q.get('unit') != 'winner'
                or q.get('observationBasis') != 'market_polled_at' or q.get('suspended')
                or q.get('sourceConflicts') or q.get('conflict') or q.get('identityVerified') is False
                or q.get('sameBookmaker') is False or q.get('inPlay', live) is not live
                or q.get('in_play', live) is not live or q.get('dailyBinding', binding(row)) != binding(row)
                or not isinstance(q.get('sourceSelectionId'),str) or not re.fullmatch(r'[1-9]\d*',q['sourceSelectionId'])
                or type(q.get('price')) not in (float,int) or not 1 < q['price'] < 100000):
            return False
        if live:
            if (q.get('phase') != 'live' or q.get('period') != 'match-inplay'
                    or q.get('stage') not in (None, 'inplay') or quoted < start
                    or now-checked > timedelta(hours=1) or now-start > timedelta(hours=4)):
                return False
        elif (q.get('phase') != 'source_display' or q.get('period') != 'match'
              or q.get('stage') not in (None,'prematch') or downloaded >= start or now >= start
              or now-checked > timedelta(days=1)):
            return False
    return True


def replay(rows, archive, catalog, now, mo):
    """Derive only missing links from exact archive identities, in memory.

    Keep the original archive, the two observations and their timestamps intact.
    The existing daily bridge handles the final choice among pregame quotes.
    """
    links = _links(rows, catalog, now, mo)
    groups = defaultdict(list)
    conflicts = set()
    for q in archive.get('records', []):
        if not isinstance(q, dict) or q.get('provider') != 'MoviOdds' or q.get('market') != 'moneyline':
            continue
        sid = q.get('sourceMatchId')
        if not isinstance(sid, str) or sid not in links:
            continue
        m, mid, row = links[sid]
        if q.get('matchId') != mid:
            if q.get('matchId') != row['id']:
                conflicts.add(sid)
            continue
        groups[sid, q.get('checkedAt')].append(q)
    extra = []
    for (sid, _), legs in groups.items():
        m, mid, row = links[sid]
        if (sid in conflicts or row.get('status') not in ('scheduled','live')
                or any((q.get('a'),q.get('b')) != (m['home'],m['away']) for q in legs)
                or not _pair(legs, row, now, row['status']=='live')):
            continue
        for q in mo['bridge_supplemental_history'](legs, sid, mid, row):
            extra.append(dict(q, dailyBinding=binding(row), stage='inplay' if row['status']=='live' else 'prematch'))
    return dict(archive, records=archive['records']+extra) if extra else archive


def live_pairs(rows, archive, now, context):
    """Only a recently confirmed live fixture can acquire a live quote."""
    counts = Counter(r.get('id') for r in rows)
    targets = {}
    for row in rows:
        seen, start = instant(row.get('checkedAt')), instant(row.get('start'))
        if (row.get('status') != 'live' or row.get('winner') is not None
                or not seen or not timedelta(0) <= now-seen <= timedelta(hours=1)
                or not start or not start <= seen or str(start.astimezone(TZ).date()) != row.get('date')
                or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False
                or row.get('discipline') != 'teams' or counts[row.get('id')] != 1
                or not all(row.get(k) for k in ('id','aId','bId','provider')) or row['aId']==row['bId']):
            continue
        targets[row['id']] = row
    if not targets:
        return 0
    groups = defaultdict(list)
    for q in archive['records']:
        if (isinstance(q,dict) and q.get('matchId') in targets and q.get('provider')=='MoviOdds'
                and q.get('market')=='moneyline' and q.get('period')=='match-inplay'):
            groups[q['matchId'],q.get('checkedAt')].append(q)
    offers = defaultdict(list)
    for (mid, checked), legs in groups.items():
        row = targets[mid]
        if not _pair(legs, row, now, True):
            continue
        if any(q.get('dailyBinding') != binding(row) or not q.get('sourceMatchId')
               or (q.get('a'),q.get('b')) != (row['a'],row['b']) for q in legs):
            continue
        pair = sorted(legs, key=lambda x:x['selection'])
        offers[mid].append(dict(market='match_winner', provider='MoviOdds', dailyArchiveBridge=True,
                                source=SOURCE, sourceMatchId=pair[0]['sourceMatchId'], rowBinding=binding(row),
                                observationBasis='market_polled_at', checkedAt=checked, phase='live',
                                stage='inplay', period='match-inplay', identityVerified=True, sameBookmaker=True,
                                sides=[dict(bookmaker=q['bookmaker'],price=q['price']) for q in pair]))
    changed = 0
    for mid, choices in offers.items():
        row = targets[mid]
        best = max(choices, key=lambda q:instant(q['checkedAt']))
        old = row.get('priceInfo') or {}
        if old and (not instant(old.get('checkedAt')) or instant(old['checkedAt']) >= instant(best['checkedAt'])):
            continue
        kept = [q for q in row.get('priceQuotes') or [] if isinstance(q,dict) and not
                (q.get('provider')=='MoviOdds' and q.get('dailyArchiveBridge') and q.get('stage')=='inplay')]
        selected = context['basketball_select_active'](dict(row,priceQuotes=kept+[best]),now)
        if selected.get('priceInfo') == best:
            row.update({k:selected[k] for k in ('prices','priceInfo','priceQuotes')})
            row['priceCheck'] = dict(status='ok',source=SOURCE,checkedAt=best['checkedAt'])
            changed += 1
    return changed
