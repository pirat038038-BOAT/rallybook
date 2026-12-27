"""Build offline research snapshots from existing local archives only.

Rows always use the verified score order. Quotes are complete observations of
one market by one bookmaker; no forward-filling, consensus or inferred prices.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import datetime as dt
from functools import lru_cache
import gzip
import hashlib
import json
from itertools import chain
from pathlib import Path
import re
import tempfile
import unicodedata

if __package__:
    from . import primary, primary_teams, primary_tennis
else:
    import primary, primary_teams, primary_tennis

ROOT = Path(__file__).resolve().parents[2]
SPORTS = ('tennis', 'football', 'basketball', 'volleyball', 'badminton')
TH = primary_teams.TH
MAX_BYTES = 3_700_000
MARKETS = {'1x2': '1x2', 'moneyline': 'ml', 'doubleChance': 'dc',
           'handicap': 'ah', 'gameHandicap': 'ah', 'setHandicap': 'ah', 'totals': 'ou'}
LEGS = {'1x2': ('A','X','B'), 'ml': ('A','B'), 'dc': ('1X','12','X2'),
        'ah': ('A','B'), 'ou': ('Over','Under')}
UNITS = {'football': {'goals'}, 'basketball': {'points'}, 'tennis': {'games','sets'},
         'badminton': {'points','games'}, 'volleyball': {'points','sets'}}
PHASES = {'opening':'open','open':'open','close':'close','source_display':'snapshot',
          'current':'snapshot','prematch':'snapshot','pre_match':'snapshot'}
instant = lru_cache(maxsize=65536)(primary_teams._time)
text = primary_teams._text


def utc(t):
    return t.astimezone(dt.timezone.utc).isoformat().replace('+00:00', 'Z')


def norm(s):
    return ' '.join(unicodedata.normalize('NFKC', text(s)).casefold().split())


def load(path):
    with gzip.open(path, 'rb') as f:
        return json.load(f)


def kind(league, sport):
    if re.search(r'\b(cup|copa|coupe|coppa|pokal|taça)\b', league, re.I):
        return 'cup'
    if sport in ('tennis','badminton'):
        return 'tournament'
    if re.search(r'\b(champions league|europa league|world championship|olympics|tournament)\b', league, re.I):
        return 'tournament'
    if re.search(r'\b(league|liga|serie [ab]|bundesliga|premiership|division|ligue|nba|national basketball association)\b', league, re.I):
        return 'league'
    return 'unknown'


def periods(detail):
    return [[int(a),int(b)] for a,b in re.findall(r'(\d+)[-:](\d+)(?:\(\d+\))?', detail)]


def team_meta(m, row):
    if (m.get('aKey'), m.get('bKey')) != tuple(row[-2:]):
        return {}
    result = dict(country=text(m.get('country')),round=text(m.get('round') or m.get('sourceStage')),
                  season=text(m.get('season')), home='unknown', start=m.get('start'),
                  prices=m.get('priceQuotes') or [m.get('priceInfo')],
                  confirmed=m.get('kickoffConfirmed') is not False, aId=text(m.get('aId')), bId=text(m.get('bId')))
    if not result['season'] and m.get('provider')=='ESPN':
        # The archive writer stores the declared competition season after the
        # final separator; never substitute the calendar year of the fixture.
        keys = [key for key in m.get('tableKeys',[]) if isinstance(key,str)
                and re.fullmatch(r'ESPN\|(?:soccer|basketball|volleyball)/[^|]+\|\d{4}',key)]
        if len(keys)==1 and abs(int(keys[0][-4:])-int(m['date'][:4]))<=1:
            result['season'] = keys[0][-4:]
    h = m.get('matchMetadata') or {}
    if (h.get('homeAwayVerified') is True and h.get('provider') == m.get('provider') == 'ESPN'
            and h.get('eventId') == m['id'].removeprefix('espn-football-')
            and h.get('teamIds') == [m.get('aId'),m.get('bId')]
            and instant(h.get('start')) == instant(m['start'])):
        result['home'] = 'neutral' if h.get('neutralSite') is True else 'a'
        half = h.get('regulationHalves') or {}
        if not h.get('regulationHalvesConflict') and half.get('periods') == [1,2]:
            result['detail'] = primary_teams._detail('football',half.get('scores'),row[4:6],'teams')
    return result


def metadata(public, sport, rows):
    out = {}
    if sport != 'tennis':
        doc = load(public/'sports-detail'/sport/'history.json.gz')
        lookup = {(r[0],r[7],r[8]):r for r in rows}
        for m in doc['matches']:
            if not isinstance(m,dict):
                continue
            key = m.get('date'),m.get('provider'),text(m.get('id'))
            if key in lookup:
                out[key] = {} if key in out else team_meta(m,lookup[key])
        return out
    for day in sorted({r[0] for r in rows if r[7]!='LiveTennisAPI'}):
        doc = load(public/'daily/dates'/(day+'.json.gz'))
        for m in doc['matches']:
            if not isinstance(m,list) or len(m)<11 or m[5]!='completed':
                continue
            key = day,'Rallybook tennis snapshot',text(m[0])
            event = doc['events'].get(m[2]) or {}
            fields = ((m[16] or {}).get('matchFields') or {}) if len(m)>16 and isinstance(m[16],dict) else {}
            surfaces = {text(v).upper() for v in (event.get('surface'),fields.get('surface')) if text(v)}
            season = re.search(r'/(\d{4})/',text(m[2]))
            out[key] = dict(country=text(event.get('country')),round=text(fields.get('round')),
                            surface=surfaces.pop() if len(surfaces)==1 else '',season=season[1] if season else '')
    return out


def fixtures(public, sport, first, last):
    raw, audit = (primary_tennis.collect(public,first,last) if sport=='tennis'
                  else primary_teams.collect(public,sport,first,last))
    days = {r[0] for r in raw if first<=r[0]<=last}
    accepted = primary.process(sport,raw,audit,days)
    ids = {(r[7],r[8]) for r in accepted['rows']}
    chosen = [r for r in raw if (r[7],r[8]) in ids and primary.valid(r,sport,days)]
    meta = metadata(public,sport,chosen)
    by_day = defaultdict(list)
    bindings = {}
    for r in chosen:
        day,time,a,b,x,y,league,provider,mid,gender,discipline,detail,ak,bk = r
        m = meta.get((day,provider,mid),{})
        start = instant(m.get('start')) if m.get('confirmed') else None
        if sport=='tennis' and time:
            start = instant(day+'T'+time+':00+07:00')
        if start and (start.astimezone(TH).strftime('%Y-%m-%d %H:%M') != day+' '+time):
            start = None
        rec = dict(id=mid,date=day,time=time,provider=provider,league=league,country=m.get('country',''),
                   round=m.get('round',''),season=m.get('season',''),kind=kind(league,sport),
                   gender=gender,discipline=discipline,surface=m.get('surface',''),
                   a=a,b=b,ak=ak,bk=bk,score=[x,y],periods=periods(detail or m.get('detail','')),
                   home=m.get('home','unknown'),quotes=[])
        if start:
            rec['start'] = utc(start)
            bindings[day,mid] = m
        by_day[day].append(rec)
    if not by_day:
        raise ValueError('No verified results for '+sport)
    return by_day,bindings


def period_id(sport, value):
    if value == 'match':
        return 'ft'
    if sport in ('football','basketball') and value in ('half-1','half-2'):
        return 'h'+value[-1]
    prefix = {'tennis':'set','volleyball':'set','basketball':'quarter','badminton':'game'}.get(sport)
    if prefix and re.fullmatch(prefix+r'-[1-5]', text(value)):
        return 'p'+value[-1]
    return None


def quote_terms(sport, q):
    """The archive already expresses handicap signs against A for both legs."""
    raw = q.get('market')
    market = MARKETS.get(raw)
    period = period_id(sport,q.get('period'))
    unit = q.get('unit')
    if not market or not period or q.get('selection') not in LEGS[market]:
        return None
    if market in ('1x2','dc') and sport!='football':
        return None
    if market=='ml' and sport=='football':
        return None
    line = q.get('line')
    if market in ('ah','ou'):
        if unit not in UNITS[sport] or type(line) not in (int,float,str):
            return None
        if sport=='football' and market=='ah' and q.get('sourceMarketName')!='asian handicap':
            return None
        if raw in ('gameHandicap','setHandicap') and unit!=raw.split('Handicap')[0]+'s':
            return None
        if not re.fullmatch(r'[+-]?\d{1,4}(?:\.\d+)?', str(line)):
            return None
        line = float(line)
        if not (line*4).is_integer() or market=='ou' and line<=0:
            return None
        return market,period,line,unit.upper() if sport not in ('basketball','football') else None
    if line not in (None,'') or unit!='winner':
        return None
    return market,period,None,None


@lru_cache(maxsize=32768)
def tennis_side(value):
    # Archived participant proof uses ordered sides of player profile URLs.
    parts = value.split(' / ')
    members = [re.fullmatch(r'https://www\.tennisexplorer\.com/player/([^/]+)/?',p) for p in parts]
    if not all(members):
        return None
    return sorted(m[1] for m in members)


@lru_cache(maxsize=65536)
def same_side(actual, expected, key):
    return norm(actual)==norm(expected) or (
        key.startswith(('player/','doubles-team/')) and tennis_side(actual)==sorted(key.split('/')[1:]))


def bound(row,q,meta):
    if not all(same_side(text(q.get(k)),row[k],row[k+'k']) for k in ('a','b')):
        return False
    binding = q.get('dailyBinding')
    if binding is not None:
        if not isinstance(binding,dict) or binding.get('id')!=row['id']:
            return False
        if binding.get('start') and instant(binding['start'])!=instant(row['start']):
            return False
        for key in ('aId','bId'):
            if binding.get(key) and text(binding[key])!=meta.get(key):
                return False
    return True


def records(path, sport, day):
    # Compact exports can exceed 650 MB uncompressed per day. Split only at
    # the writer's record boundary; each bounded JSON array is parsed in full.
    head = ('{"sport":"'+sport+'","date":"'+day+'","records":[').encode()
    delimiter = b'},{"matchId":'
    with gzip.open(path,'rb') as stream:
        if stream.read(len(head)) != head:
            stream.seek(0)
            doc = json.load(stream)
            if doc.get('sport')!=sport or doc.get('date')!=day or not isinstance(doc.get('records'),list):
                raise ValueError('Wrong archive '+str(path))
            yield from doc['records']
            return
        block = b''
        while part := stream.read(4*1024*1024):
            block += part
            end = block.rfind(delimiter)
            if end>=0:
                yield from json.loads(b'['+block[:end+1]+b']')
                block = block[end+2:]
        if not block.rstrip().endswith(b']}'):
            raise ValueError('Incomplete archive '+str(path))
        yield from json.loads(b'['+block.rstrip()[:-1])


def direct_prices(sport, daily, bindings):
    # Price snapshots embedded in an identified completed fixture may predate
    # the separate quote archive. Do not reconstruct prices from plain arrays.
    for r in daily:
        m = bindings.get((r['date'],r['id']),{})
        for q in m.get('prices',[]):
            if (not isinstance(q,dict) or q.get('market')!='match_winner' or q.get('sameBookmaker') is not True
                    or q.get('dailyArchiveBridge') or q.get('period','match')!='match'
                    or (q.get('provider')!=r['provider'] and q.get('identityVerified') is not True)):
                continue
            sides = q.get('sides')
            if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(v,dict) for v in sides):
                continue
            book = sides[0].get('bookmaker')
            if book!=sides[1].get('bookmaker'):
                continue
            values = [v.get('price') for v in sides]
            market = 'ml'
            if sport=='football':
                if book!=q.get('drawBookmaker'):
                    continue
                values.insert(1,q.get('draw'))
                market = '1x2'
            for k,v in zip(LEGS[market],values):
                yield dict(q,matchId=r['id'],a=r['a'],b=r['b'],market='1x2' if market=='1x2' else 'moneyline',
                           period='match',unit='winner',bookmaker=book,selection=k,price=v)


def tennis_markets(path, day):
    doc = load(path)
    if doc.get('date')!=day or not isinstance(doc.get('matches'),dict):
        raise ValueError('Wrong tennis market date')
    for mid,m in doc['matches'].items():
        proof = m.get('participantProof')
        if (m.get('id')!=mid or not isinstance(proof,list) or len(proof)!=2
                or not all(isinstance(side,list) and side and all(isinstance(p,str) for p in side) for side in proof)):
            continue
        for market,groups in m.get('markets',{}).items():
            if market not in ('moneyline','handicap','totals'):
                continue
            # Failed refreshes do not establish a new observation.
            retained = m.get('retainedMarkets',{}).get(market)
            checked = retained.get('checkedAt') if retained else m.get('checkedAt')
            for g in groups:
                for b in g.get('bookmakers',[]):
                    for selection,value in b['selections'].items():
                        yield dict(matchId=mid,a=' / '.join(proof[0]),b=' / '.join(proof[1]),
                                   market=market,period=g.get('period'),line=g.get('line'),unit=g.get('unit'),
                                   provider=m.get('provider'),bookmaker=b.get('name'),selection=selection,
                                   price=value.get('price'),phase=value.get('phase','source_display'),checkedAt=checked)


def observations(sport, fixtures, raw, bindings):
    counts = Counter(r['id'] for r in fixtures)
    lookup = {r['id']:r for r in fixtures if counts[r['id']]==1 and 'start' in r}
    starts = {k:instant(r['start']) for k,r in lookup.items()}
    groups = {}
    for q in raw:
        if not isinstance(q,dict):
            continue
        mid = q.get('matchId')
        if mid not in lookup or q.get('market') not in MARKETS or q.get('phase') not in PHASES:
            continue
        at = instant(q.get('checkedAt'))
        if not at or at>=starts[mid]:
            continue
        if (q.get('stage') not in (None,'','pre_match','prematch') or q.get('identityVerified') is False
                or q.get('sourceConflicts') or q.get('conflict') or q.get('dailyArchiveBridge')
                or q.get('observationBasis')=='archive_verified_pair' or q.get('sameBookmaker') is False):
            continue
        # quotedAt may be a timezone-less source clock. Only the actual
        # timestamped observation is used as the as-of time, also for openings.
        quoted = instant(q.get('quotedAt'))
        if quoted and quoted > at:
            continue
        if q.get('downloadedAt'):
            downloaded = instant(q['downloadedAt'])
            if not downloaded or not at <= downloaded < starts[mid]:
                continue
        provider,book = text(q.get('provider')),text(q.get('bookmaker'))
        if not provider or not book or book.casefold() in ('ไม่ระบุ bookmaker','unknown','none','-','n/a'):
            continue
        row = lookup[mid]
        if not bound(row,q,bindings.get((row['date'],mid),{})):
            continue
        terms = quote_terms(sport,q)
        if terms is None:
            continue
        phase = PHASES[q['phase']]
        key = (mid,provider,book,*terms,at,phase,text(q.get('sourceMatchId')),text(q.get('sourceMarketGroupId')))
        legs = groups.setdefault(key,{})
        price,selection = q.get('price'),q['selection']
        if (type(price) not in (int,float) or not 1<price<100000 or legs.get(selection,price)!=price):
            legs[selection] = None
        else:
            legs[selection] = price
    history = defaultdict(dict)
    for key,legs in groups.items():
        mid,provider,book,market,period,line,unit,at,phase,_,_ = key
        prices = tuple(legs.get(k) for k in LEGS[market])
        if None in prices:
            continue
        events = history[mid,market,period,unit,provider,book,line]
        # Even different source IDs cannot offer two versions of the same
        # bookmaker/line at the same time without ambiguity.
        ix = at,phase
        events[ix] = prices if events.get(ix,prices)==prices else None
    return history


def attach(sport, fixtures, raw, bindings, limit=6):
    histories = observations(sport,fixtures,raw,bindings)
    samples = defaultdict(list)
    for key,events in histories.items():
        mid,market,period,unit,provider,book,line = key
        usable = sorted((t,p,v) for (t,p),v in events.items() if v)
        if not usable:
            continue
        chosen = {}
        for t,p,v in usable:
            if p=='snapshot':
                chosen.setdefault('first',(t,p,v))
            if p!='open' or p not in chosen:
                chosen[p] = t,p,v
        # Prefer lines with more observed times; no price or result ranking.
        obs = []
        for t,p,v in sorted(set(chosen.values())):
            quote = dict(market=market,period=period,book=book,at=utc(t),phase=p,line=line,
                         prices=list(v),provider=provider)
            if unit:
                quote['unit'] = unit
            obs.append(quote)
        samples[mid,market,period,unit].append((-len(usable),provider,book,line,obs))
    lookup = {r['id']:r for r in fixtures}
    for key in sorted(samples,key=str):
        for *_,obs in sorted(samples[key])[:limit]:
            lookup[key[0]]['quotes'].extend(obs)


def historical(public,last, sources):
    root = public/'research-data'
    registry = json.loads((root/'sources.json').read_bytes())
    seen = set()
    rows = []
    for item in registry['sources']:
        provider = item['provider']
        if provider not in ('OpenFootball','OpenLigaDB') or item['sport']!='football' or item.get('kind')!='scores':
            continue
        source = item['id']
        if not re.fullmatch('[a-z0-9-]+',source):
            raise ValueError(source)
        raw = (root/(source+'.json.gz')).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=item['sha256']:
            raise ValueError('File mismatch: '+source)
        doc = json.loads(gzip.decompress(raw))
        if (doc['id']!=source or doc['provider']!=provider or doc['sport']!='football'
                or len(doc['rows'])!=item['count'] or doc['kind']!='scores'):
            raise ValueError('Dataset mismatch: '+source)
        n = 0
        for day,a,b,x,y,hx,hy,mid,league in doc['rows']:
            if (day>last or any(type(k) is not int or not 0<=k<100 for k in (x,y,hx,hy))
                    or hx>x or hy>y or not mid or not a or not b or norm(a)==norm(b)):
                continue
            uid = source+':'+mid
            if uid in seen:
                raise ValueError('Duplicate '+uid)
            seen.add(uid)
            n += 1
            season = item['source'].split('/')[-2 if provider=='OpenFootball' else -1]
            rows.append(dict(id=uid,date=day,provider=provider,league=league,country='',round='',
                             season=season,kind='tournament' if source=='openligadb-ucl' else 'league',
                             a=a,b=b,ak=source+'|'+norm(a),bk=source+'|'+norm(b),
                             score=[x,y],periods=[[hx,hy],[x-hx,y-hy]],home='a' if provider=='OpenLigaDB' else 'unknown',quotes=[],
                             gender='unknown',discipline='teams',surface=''))
        if n:
            sources.append(dict(name=item['name'],url=item['link'],
                note=f"{doc['attribution']} · {item['license']} {item['terms']} · คัด {n} นัดที่มีผล 90 นาทีและครึ่งแรก คำนวณครึ่งหลังโดยลบครึ่งแรก ยึดลำดับทีมตามแหล่งข้อมูล แยกจากคลังหลัก"))
    return rows


# A roster, a venue country, or a feed's A/B convention alone is not
# evidence of where a fixture was played. Only use named match grounds
# with the explicit neutral flag from the corresponding league detail.
VENUE_CODES = {
    'basketball': {'NBA': ('men', {'nba','national basketball association'}),
                   'WNBA': ('women', {'wnba',"women's national basketball association"})},
    'volleyball': {'VBM': ('men', {'superlega'}), 'VBW': ('women', {'serie a1'})},
}


def venue_key(date, start, a, b):
    if not start or not a or not b or norm(a)==norm(b):
        return None
    return date, start, tuple(sorted((norm(a),norm(b))))


def venue_proof(row, game, detail, code, season):
    basket = code in VENUE_CODES['basketball']
    gender, leagues = VENUE_CODES['basketball' if basket else 'volleyball'][code]
    if (norm(row['league']) not in leagues or row.get('gender','unknown') not in (gender,'unknown')
            or not isinstance(detail,dict) or not isinstance(detail.get('stadium'),str)
            or norm(detail['stadium']) in ('','tbd','unknown','-','n/a')
            or type(detail.get('neutral')) is not bool
            or game.get('neutral',False) is not detail['neutral']
            or not re.fullmatch(code+r':[1-9]\d*',text(game.get('eventRef')))
            or game.get('code')!=code or game.get('season')!=season
            or not text(game.get('id')).startswith(code+'/'+season+'/')
            or any(game.get(k)!=detail.get(k) for k in ('id','code','season','date','home','away','ft','periods'))
            or row['date']!=game.get('date')
            or not instant(row.get('start')) or instant(row['start'])!=instant(game.get('utc'))
            or instant(row['start'])!=instant(detail.get('utc'))):
        return None
    if row['provider']=='ESPN' and (not basket or row['id']!='espn-basketball-'+game['eventRef'].split(':')[-1]):
        return None
    names = (norm(row['a']),norm(row['b']))
    sides = (norm(game['home']),norm(game['away']))
    if names!=sides and names!=sides[::-1]:
        return None
    reverse = names!=sides
    def orient(pair):
        if isinstance(pair,list) and len(pair)==2 and all(type(n) is int and n>=0 for n in pair):
            return pair[::-1] if reverse else pair

    if row['score']!=orient(game.get('ft')):
        return None
    if row['periods'] and (not isinstance(game.get('periods'),list)
                           or row['periods']!=[orient(p) for p in game['periods']]):
        return None
    return 'neutral' if detail['neutral'] else 'b' if reverse else 'a'


def attach_venues(public, sport, rows, sources):
    codes = VENUE_CODES.get(sport)
    if not codes:
        return
    root = public/'center/data'
    candidates = defaultdict(list)
    labels = {}
    for code in codes:
        for path in sorted((root/'league'/code).glob('*.json.gz')):
            season = path.name.split('.')[0]
            detail_path = root/'details'/code/path.name
            if not detail_path.is_file():
                continue
            league = load(path)
            if league.get('code')!=code or league.get('season')!=season:
                continue
            # Some leagues identify the season by start year, while ESPN
            # uses its end year. Copy only the explicit league display label.
            label = text(league.get('label'))
            if re.fullmatch(r'\d{4}(?:[/–-](?:\d{2}|\d{4}))?',label) and label[:4]==season:
                labels[code,season] = label
            details = load(detail_path)['games']
            for game in league['rows']:
                key = venue_key(game.get('date'), instant(game.get('utc')),game.get('home'),game.get('away'))
                if key:
                    candidates[key].append((game,details.get(game.get('id')),code,season))
    keys = [venue_key(r['date'],instant(r.get('start')),r['a'],r['b']) for r in rows]
    counts = Counter(keys)
    used = Counter()
    season_counts = Counter()
    for row,key in zip(rows,keys):
        if row['home']!='unknown' or not key or counts[key]!=1 or len(candidates.get(key,()))!=1:
            continue
        game, detail, code, season = candidates[key][0]
        home = venue_proof(row,game,detail,code,season)
        if home:
            row.update(home=home,venueRef=game['id'])
            if not row.get('season') and (code,season) in labels:
                row['season'] = labels[code,season]
                season_counts[code,season] += 1
            used[code,season] += 1
    for (code,season),n in sorted(used.items()):
        extra = ''
        if season_counts[code,season]:
            extra = f' · เติมฤดูกาล {labels[code,season]} จากป้ายกำกับลีก {season_counts[code,season]} นัด'
        sources.append(dict(name=f'Rallybook · {code} {season}',
            url=f'/api/data/center/data/details/{code}/{season}.json.gz',
            note=f'ยืนยันสนาม {n} นัดจากชื่อสนามและสถานะสนามกลาง ตรวจชื่อทีม เวลาเริ่ม และสกอร์กับผลเดิม ไม่เดาฝั่งจากลำดับทีม'+extra))


def attach_badminton_seasons(public, rows, sources):
    """A confirmed tournament calendar, not a match date or title year, supplies the season."""
    path = public/'badminton-season-calendar.json'
    if not path.is_file():
        return
    doc = json.loads(path.read_bytes())
    if doc.get('schema') != 1 or not isinstance(doc.get('seasons'),dict):
        return
    events = defaultdict(list)
    for season, edition in doc['seasons'].items():
        if not re.fullmatch(r'20[0-9]{2}',season) or not isinstance(edition,dict):
            continue
        for event in edition.get('events',[]):
            if (not isinstance(event,dict) or event.get('provider')!='Badminton API'
                    or event.get('status')!='finished' or event.get('dateStatus')!='confirmed_range'
                    or not text(event.get('id'))):
                continue
            start, end = text(event.get('from')), text(event.get('to'))
            try:
                if any(dt.date.fromisoformat(v).isoformat()!=v for v in (start,end)) or end<start:
                    continue
            except ValueError:
                continue
            name = norm(event.get('name'))
            if not name.startswith(season+' '):
                continue
            events[name[len(season)+1:]].append((start,end,season,norm(event.get('country'))))

    # Keep edition years embedded in provider titles. A stale 2024 label
    # must not match a similarly named 2026 event, even on the right dates.
    suffix = re.compile(r'(?:,? (?:men|women|singles|doubles|mixed|md|ms|wd|ws|xd))+$')
    countries = {'india':'ind','korea':'kor'}
    filled = Counter()
    for row in rows:
        if row.get('season'):
            continue
        name = suffix.sub('',norm(row.get('league')))
        country = norm(row.get('country'))
        hits = [(season,host) for start,end,season,host in events.get(name,())
                if start<=row['date']<=end]
        if len(hits)!=1:
            continue
        season,host = hits[0]
        if country not in ('','world','international') and countries.get(country,country)!=host:
            continue
        row['season'] = season
        filled[season] += 1
    if filled and sources:
        counts = ' · '.join(f'{season} จำนวน {n} นัด' for season,n in sorted(filled.items()))
        sources[0]['note'] += (' · เติมฤดูกาลจาก Badminton API ใน badminton-season-calendar.json '
                               'เฉพาะชื่อรายการและช่วงวันที่ตรงกันเพียงรายการเดียว ' + counts)


def build(public, sport, today, days=90):
    end = dt.date.fromisoformat(today)
    first = (end-dt.timedelta(days=days)).isoformat()
    last = (end-dt.timedelta(days=1)).isoformat()
    by_day,bindings = fixtures(public,sport,first,last)
    url = '/api/data/'+('daily/index.json' if sport=='tennis' else f'sports-detail/{sport}/history.json.gz')
    sources = [dict(name='Rallybook · '+sport,url=url,
        note=f'ผลจบที่ตรวจได้ {first} ถึง {last} ตามเวลาไทย แสดงคะแนนรายช่วงเมื่อเทียบผลรวมได้ ระบุเจ้าบ้านเฉพาะหลักฐานจากต้นทาง')]
    rows = []
    for day in sorted(by_day):
        daily = by_day[day]
        path = public/'odds-history'/sport/(day+'.json.gz')
        market = public/'markets/dates'/(day+'.json.gz')
        extra = tennis_markets(market,day) if sport=='tennis' and market.exists() else direct_prices(sport,daily,bindings)
        history = records(path,sport,day) if path.exists() else ()
        attach(sport,daily,chain(history,extra),bindings)
        rows.extend(daily)
    if any(r['quotes'] for r in rows):
        if sport=='tennis':
            sources.append(dict(name='Rallybook · Tennis Markets',url='/api/data/markets/index.json',
                                note='ตรวจรหัสผู้เล่นตามลำดับทั้งสองฝ่าย ราคาเกมและเซตแยกตามหน่วยของต้นทาง'))
        sources.append(dict(name='Rallybook · Odds History',url='odds-history.html?sport='+sport,
            note='เฉพาะราคาครบทุกฝั่งจากผู้ให้บริการและเจ้ามือเดียวกันที่ตรวจก่อนเริ่มแข่ง เวลาอ้างอิงคือเวลาตรวจจริง เก็บราคาครั้งแรกและล่าสุดตามเส้นที่มีข้อมูลมากสุดไม่เกิน 6 เส้นต่อประเภท ไม่ถือว่าราคาครั้งแรกหรือครั้งสุดท้ายเป็นราคาเปิดหรือปิดโดยอัตโนมัติ'))
    attach_venues(public,sport,rows,sources)
    if sport=='badminton':
        attach_badminton_seasons(public,rows,sources)
    if sport=='football':
        rows.extend(historical(public,last,sources))
    rows.sort(key=lambda r:(r['date'],r['provider'],r['id']),reverse=True)
    return dict(schema=1,sport=sport,generatedAt=utc(dt.datetime.now(dt.timezone.utc)),sources=sources,rows=rows)


def encode(doc):
    data = json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    return gzip.compress(data,compresslevel=6,mtime=0)


def stage(public, sport, today, days, dest):
    doc = build(public,sport,today,days)
    payload = encode(doc)
    rows = doc['rows']
    stats = Counter(q['market'] for r in rows for q in r['quotes'])
    print(sport,len(rows),'periods',sum(bool(r['periods']) for r in rows),
          'priced',sum(bool(r['quotes']) for r in rows),dict(stats),len(payload),'bytes',flush=True)
    if len(payload)>MAX_BYTES:
        raise ValueError('Deep snapshot too large: '+sport)
    (dest/f'deep-{sport}.json.gz').write_bytes(payload)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--public',type=Path,default=ROOT/'dist')
    cli.add_argument('--output',type=Path)
    cli.add_argument('--today',default=dt.datetime.now(TH).date().isoformat())
    cli.add_argument('--days',type=int,default=90)
    cli.add_argument('--sport',choices=SPORTS,action='append')
    args = cli.parse_args()
    if not 1<=args.days<=120:
        cli.error('expected 1–120 days')
    out = args.output or args.public/'research-data'
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as staging:
        target = Path(staging)
        with ProcessPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(stage,args.public,s,args.today,args.days,target)
                    for s in dict.fromkeys(args.sport or SPORTS)]
            for job in jobs:
                job.result()
        for file in target.glob('deep-*.json.gz'):
            file.replace(out/file.name)


if __name__=='__main__':
    main()
