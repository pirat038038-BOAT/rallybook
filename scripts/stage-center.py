"""Join public daily observations at release time. Only writes to the staging copy."""
from datetime import datetime
import gzip, hashlib, json, pathlib, re, runpy, subprocess, sys, tempfile
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPORTS = {'FB':'football','BB':'basketball','VB':'volleyball'}


join_daily = runpy.run_path(str(ROOT/'scripts/center-daily.py'))['join']
canonicalize = runpy.run_path(str(ROOT/'scripts/center-canonical.py'))['canonicalize']


def read(path):
    with gzip.open(path, 'rt') as f:
        return json.load(f)


def write(path, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(',',':'), allow_nan=False).encode()
    packed = gzip.compress(raw, compresslevel=6, mtime=0)
    if len(packed) >= 25_000_000:
        raise ValueError('Oversize sports packet ' + path.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(packed)


def provider_id(sport, row, prices):
    if row.get('nativeId'):
        return row['nativeId']
    if row['id'] in prices.get('byGame', {}):
        return prices['byGame'][row['id']]
    ref = row.get('eventRef','')
    if sport != 'VB' and ref.startswith(row['code'] + ':') and ref.split(':',1)[1].isdigit():
        return 'espn-' + SPORTS[sport] + '-' + ref.split(':',1)[1]


def attach(sport, row, games, prices, used):
    native = provider_id(sport, row, prices)
    record = prices['rows'].get(native)
    if not record or record['date'] != row['date'] or not record.get('quotes'):
        return 0
    key = row['id']
    if native in used and used[native] != key:
        return 0
    game = games.get(key)
    if game is not None and any(game.get(k) != row[k] for k in ('home','away','date')):
        return 0
    used[native] = key
    if game is None:
        game = games[key] = {k:row[k] for k in ('date','home','away','id','code','season','ft')}
    trail = game.setdefault('priceTrail', [])
    before = len(trail)
    def identity(item):
        return json.dumps(item, sort_keys=True, separators=(',',':'))
    seen = set(map(identity, trail))
    for quote in record['quotes']:
        if not quote.get('at') or not quote.get('quotes') or identity(quote) in seen:
            continue
        seen.add(identity(quote))
        trail.append(quote)
    def instant(x):
        try:
            return datetime.fromisoformat(x['at'].replace('Z','+00:00')).timestamp()
        except (TypeError,KeyError,AttributeError,ValueError):
            return 0
    trail.sort(key=instant)
    return len(trail)-before


VB_DETAILS = {'VBM','VBW','VX0003','VX0004','VX0005','VX0355','VX0356','VX0357','VX0358'}


def instant(value):
    try:
        stamp = datetime.fromisoformat(value.replace('Z','+00:00'))
        if stamp.tzinfo:
            return stamp
    except (ValueError,TypeError,AttributeError,OverflowError):
        pass


def rank_index(dest, sport, prices, candidates):
    # Confirm that each provider ID belongs to a single existing month row.
    # No approximate match, reverse pairing or date-only match is sufficient.
    index = {}
    for month in sorted({x['date'][:7] for x in candidates.values()}):
        if not re.fullmatch(r'(?:19|20)\d\d-\d\d',month):
            continue
        path = dest/'months'/(month+'.json.gz')
        if not path.exists():
            continue
        for day, board in read(path).items():
            for m in board.get(sport,{}).get('rows',[]):
                key = provider_id(sport,m,prices)
                if key in candidates:
                    index[key] = m if key not in index and day==m.get('date') else None
    return index


def propagate_rank(sport, match, detail, prices, candidates, index, patches):
    key = provider_id(sport,match,prices)
    src, daily = candidates.get(key), index.get(key)
    if not src or not daily or any(daily.get(k)!=match.get(k) for k in ('id','code','season','eventRef','ft')):
        return False
    kick = instant(src.get('utc'))
    if not kick or src.get('ft')!=match.get('ft'):
        return False
    for row in (match, daily, detail):
        if not row and row is detail:
            continue
        if row.get('sourceConflicts') or row.get('conflict') or any(row.get('rankSource') or []):
            return False
        if row.get('ft') is not None and row['ft']!=match.get('ft'):
            return False
        if any(row.get(k) is not None and row[k]!=match[k] for k in ('id','code','season')):
            return False
        if any(row.get(k)!=src[k] for k in ('home','away','date')):
            return False
        if (row is not detail or row.get('utc')) and instant(row.get('utc'))!=kick:
            return False
    ranks = list(match.get('rank') or [None,None])
    proofs = list(match.get('rankSource') or [None,None])
    dirty = False
    for side, proof in enumerate(src['rankSource']):
        n = src['rank'][side]
        if not isinstance(proof,dict) or not proof.get('provider') or not proof.get('scope') or type(n) is not int or not 0<n<10000:
            continue
        at = instant(proof.get('checkedAt'))
        if not at or at>=kick:
            continue
        ranks[side],proofs[side] = src['rank'][side],proof
        dirty = True
    if dirty:
        match.update(rank=ranks,rankSource=proofs)
        if detail:
            detail.update(rank=ranks,rankSource=proofs)
        patches[match['id']] = (ranks,proofs)
    return dirty


def stage_packets(public, additions, odds, capacity):
    dest = public/'center/data'
    days = defaultdict(lambda:defaultdict(list))
    patches, locators, moved, review = {}, {}, {}, {}
    catalogs, summary = {}, {}
    initial = len(list(dest.rglob('*.json.gz')))
    samples = []
    for sport in SPORTS:
        name = sport + '.json.gz'
        new = read(additions/name)
        prices = read(odds/name)
        if prices.get('sport') != sport:
            raise ValueError('Wrong odds feed ' + sport)
        cat = catalogs[sport] = read(dest/'catalog'/name)
        candidates = new.get('rankCandidates',{})
        index = rank_index(dest,sport,prices,candidates)
        detail_days = set()
        registry = {r['id']:r for r in cat['registry']}
        base_count = len(registry)
        known = set(cat['leagues'])
        seen, used = set(), {}
        packets = defaultdict(dict)
        finished_index,dates = [],{}
        stats = dict(originalRegistry=base_count,newLeagues=0,newMatches=0,matches=0,finished=0,
                     seasons=0,linkedQuotes=0,linkedMatches=0,timedMatches=0,verifiedRanks=0,verifiedRankMatches=0,primaryRankUpdates=0)
        original_countries = {code:l['country'] for code,l in cat['leagues'].items()}
        canonicalize(cat,new,prices,stats)
        supplemental,locators[sport],moved[sport],review[sport] = join_daily(public,sport,cat,new,prices,provider_id,stats)
        for date in locators[sport].keys()|moved[sport].keys()|review[sport].keys():
            days[date[:7]].setdefault((date,sport),[])
        for row in new['registry']:
            previous = registry.get(row['id'])
            if row['sport'] != sport or row['code'] not in new['leagues'] or (previous and previous.get('code')):
                raise ValueError('Overlapping competition '+row['id'])
            registry[row['id']] = row
        for code, meta in new['leagues'].items():
            if code in known or not re.fullmatch('[A-Z0-9]{1,12}',code) or meta['sport'] != sport:
                raise ValueError('Invalid source league '+code)
            shard = sport + hashlib.sha256(code.encode()).hexdigest()[0]
            cat['leagues'][code] = {**meta,'pack':shard,'partial':True}
            stats['newLeagues'] += 1
        cat['registry'] = list(registry.values())

        for code, meta in cat['leagues'].items():
            extra = code not in known
            for y, season in meta['seasons'].items():
                if not re.fullmatch(r'\d{4}',y):
                    raise ValueError('Invalid year')
                key = code+'/'+y
                path = dest/'league'/(key+'.json.gz')
                fixture = new['seasons'][key] if extra else read(path) if path.exists() else dict(
                    code=code,season=y,asOf=cat['asOf'],label=season['label'],rows=[],clubs={},checked=None,partial=True)
                if key in supplemental:
                    fixture['rows'].extend(supplemental[key])
                    fixture['rows'].sort(key=lambda m:(m['date'],m['utc'] or '~',m['id']))
                details_file = dest/'details'/(key+'.json.gz')
                details = {'games':{},'books':{}} if extra or not details_file.exists() else read(details_file)
                season_new = 0
                dirty = key in supplemental
                ranked = False
                season.update(timed=0, rosters=0, stats=0, ranked=0, priced=0, timelines=0)
                season['profiles'] = len(fixture.get('clubs') or {})
                stats['seasons'] += 1
                for match in fixture['rows']:
                    if match['id'] in seen or match['code'] != code or match['season'] != y:
                        raise ValueError('Ambiguous match '+match['id'])
                    seen.add(match['id'])
                    stats['matches'] += 1
                    stats['finished'] += int(bool(match.get('ft')))
                    if match.get('ft'):
                        comp = meta['country']+' / '+meta['name']
                        if meta.get('gender')=='Women':comp+=' · หญิง'
                        finished_index.append([match['date'],match['home'],match['away'],*match['ft'],
                            *(match.get('ht') or [None,None]),match['id'],comp,match.get('provider') or 'Rallybook'])
                    dates[match['id']]=match['date']
                    if not extra and meta['country']!=original_countries[code]:
                        days[match['date'][:7]].setdefault((match['date'],sport),[])
                    if extra or match.get('dailyOnly'):
                        days[match['date'][:7]][(match['date'],sport)].append(match)
                        stats['newMatches'] += 1
                    added = attach(sport,match,details['games'],prices,used)
                    season_new += added
                    stats['linkedMatches'] += int(added > 0)
                    detail = details['games'].get(match['id']) or {}
                    if not extra:
                        if (match.get('ft') and (sport!='VB' or code in VB_DETAILS)
                                and re.fullmatch(re.escape(code)+r':[0-9]+',match.get('eventRef') or '')):
                            detail_days.add(match['date'])
                        if detail.get('teamInfo') and all(detail.get(k)==match[k] for k in ('home','away','date')):
                            match['teamInfo'] = detail['teamInfo']
                            dirty = True
                        if propagate_rank(sport,match,detail,prices,candidates,index,patches):
                            dirty = ranked = True
                            stats['primaryRankUpdates'] += 1
                            days[match['date'][:7]].setdefault((match['date'],sport),[])
                    count = sum(bool(p) for p in match.get('rankSource') or [])
                    stats['verifiedRanks'] += count
                    stats['verifiedRankMatches'] += int(count>0)
                    season['rosters'] += int(any(detail.get('lineups') or []))
                    season['stats'] += int(bool(detail.get('stats')))
                    season['ranked'] += int(all(match.get('rank') or [None]))
                    season['priced'] += int(bool(detail.get('priceTrail') or detail.get('odds') or detail.get('prices')))
                    season['timelines'] += int(bool(detail.get('events')))
                    if any(x.get('at') for x in detail.get('priceTrail',[])) or any((detail.get('priceTimes') or {}).values()):
                        stats['timedMatches'] += 1
                        season['timed'] += 1
                stats['linkedQuotes'] += season_new
                if extra:
                    packets[meta['pack']][key] = {'league':fixture,'details':details}
                else:
                    if dirty:
                        write(dest/'league'/(key+'.json.gz'),fixture)
                    if ranked or season_new or not details_file.exists():
                        write(details_file,details)
            if extra:
                meta['seen'] = sum(len(packets[meta['pack']][code+'/'+y]['league']['rows']) for y in meta['seasons'])
        stats['registeredConnected'] = sum(bool(r.get('code')) for r in cat['registry'][:base_count])
        stats['leagues'] = len(cat['leagues'])
        stats['registry'] = len(cat['registry'])
        cat['detailDays'] = sorted(detail_days,reverse=True)
        cat['coverage'] = summary[sport] = stats
        # Derived from the same records as the daily and seasonal boards.
        refs={source:[date,key] for date,lut in locators[sport].items() for source,key in lut.items()}
        for date,lut in moved[sport].items():
            for old,ref in lut.items():refs.setdefault(old,ref)
        for date,lut in review[sport].items():
            for old in lut:refs.setdefault(old,[date,old])
        for old,key in cat['matchAliases'].items():
            if key in dates:refs[old]=[dates[key],key]
        write(dest/'refs'/name,refs)
        write(dest/'history'/name,{'sport':sport,'rows':finished_index,'asOf':cat['asOf']})
        write(dest/'catalog'/name,cat)
        for pack, contents in sorted(packets.items()):
            write(dest/'pack'/(pack+'.json.gz'),contents)
        if packets:
            samples.append('center/data/pack/'+sorted(packets)[0]+'.json.gz')
    for month, additions_by_day in days.items():
        if not re.fullmatch(r'(?:19|20)\d\d-\d\d',month):
            raise ValueError('Invalid month')
        path = dest/'months'/(month+'.json.gz')
        data = read(path) if path.exists() else {}
        for (date,sport), events in additions_by_day.items():
            cat = catalogs[sport]
            board = data.setdefault(date,{}).setdefault(sport,{'asOf':cat['asOf'],'checked':None,'leagues':{},'rows':[]})
            bycode = board['leagues']
            for code, old_meta in bycode.items():
                if code in cat['leagues']:
                    old_meta['country'] = cat['leagues'][code]['country']
            for m in events:
                code = m['code']
                if code not in bycode:
                    bycode[code] = {k:v for k,v in cat['leagues'][code].items() if k != 'seasons'}
            for game in board['rows']:
                if game['id'] in patches:
                    game['rank'],game['rankSource'] = patches[game['id']]
            board['rows'].extend(events)
            if date in review[sport]:
                board['review']=review[sport][date]
            if date in moved[sport]:
                board['moved']=moved[sport][date]
            if date in locators[sport]:
                board['sourceIds']=locators[sport][date]
                if not set(board['sourceIds'].values()) <= {m['id'] for m in board['rows']}:
                    raise ValueError('Invalid daily match link '+date)
            board['rows'].sort(key=lambda r:(r.get('utc') or '~',r['id']))
            if len({r['id'] for r in board['rows']}) != len(board['rows']):
                raise ValueError('Duplicate daily record')
        write(path,data)
    added = len(list(dest.rglob('*.json.gz'))) - initial
    if added > capacity:
        raise ValueError('Sports archive exceeds available release capacity')
    return {'sports':summary,'addedFiles':added,'samples':samples}


def build(public, capacity):
    if public.resolve() != ROOT/'.rallybook-deploy/public':
        raise ValueError('Use staging copy only')
    with tempfile.TemporaryDirectory(prefix='center-stage-') as tmp:
        additions, odds = (pathlib.Path(tmp)/key for key in ('leagues','odds'))
        additions.mkdir()
        odds.mkdir()
        subprocess.run([sys.executable,str(ROOT/'scripts/build-center-leagues.py'),
                        '--root',str(public),'--out',str(additions)], check=True,timeout=120)
        subprocess.run(['node',str(ROOT/'scripts/build-center-odds.cjs'),str(public),str(odds)],
                       check=True,timeout=360)
        result = stage_packets(public,additions,odds,capacity)
        before=len(list((public/'center/data').rglob('*.json.gz')))
        added=runpy.run_path(str(ROOT/'scripts/stage-primary.py'))['build'](public,write)
        result['sports'].update(added)
        result['supplement']=runpy.run_path(str(ROOT/'scripts/extra-center.py'))['stage'](public)
        runpy.run_path(str(ROOT/'scripts/stage-series.py'))['build'](public)
        runpy.run_path(str(ROOT/'scripts/world-rank.py'))['stage'](public)
        runpy.run_path(str(ROOT/'scripts/stage-seasons.py'))['build'](public)
        for extension in ('observe-odds','athletes','stage-football-career'):
            runpy.run_path(str(ROOT/'scripts'/(extension+'.py')))['stage'](public)
        runpy.run_path(str(ROOT/'scripts/daily-positions.py'))['stage'](public)
        runpy.run_path(str(ROOT/'scripts/stage-desk.py'))['stage'](public)
        result['samples'].extend(['center/data/athletes/football-days.json.gz','center/data/athletes/football-quality.json.gz','center/data/athletes/football-bio-0.json.gz','center/data/athletes/football-index.json.gz','center/data/athletes/football-fixtures.json.gz','center/data/athletes/football-player-0.json.gz','center/data/athletes/football-sheet-0.json.gz','center/football-career.js'])
        result['samples'].extend(['center/data/tour/rank-audit.json.gz','center/daily-studio.js','center/world-rank.js'])
        result['samples'].extend(['center/data/tour/health.json.gz','center/desk.js','center/navigator.js','center/program.html','center/program.js'])
        result['samples'].extend(['center/data/tour/positions-VB.json.gz','center/data/world/BV.json.gz'])
        result['samples'].extend(['center/data/tour/meet-FB.json.gz','center/data/tour/observed.json.gz'])
        result['samples'].extend(['center/data/tour/index.json.gz','center/data/tour/seasons.json.gz'])
        result['samples'].append('center/data/supplement.json')
        result['addedFiles']+=1
        result['addedFiles']+=len(list((public/'center/data').rglob('*.json.gz')))-before
        result['samples'].extend('center/data/catalog/'+s+'.json.gz' for s in added)
        if result['addedFiles']>capacity:raise ValueError('Center exceeds Workers asset budget')
        print('Sports centers',json.dumps(result))
        return result
