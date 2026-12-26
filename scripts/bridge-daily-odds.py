"""Publish validated supplemental winner observations to the daily board.
No new requests. No fixture creation, result changes, or fabricated timestamps.
"""
import datetime as dt,gzip,json,pathlib,runpy,collections,math,hashlib,time
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
PENDING_ESPN=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))['pending_espn_fixture']
R=runpy.run_path(str(ROOT/'scripts/report-odds-freshness.py'))
BADMINTON_BINDING=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))['row_binding_matches']
SPORTS=('football','basketball','volleyball','badminton')
PROVIDERS={'football':{'MoviOdds','API-Football'},'basketball':{'MoviOdds','API-Basketball'},'volleyball':{'MoviOdds','API-Volleyball'},'badminton':{'MoviOdds'}}
def valid_price(v):return type(v) in (int,float) and 1<v<100000
def complete_existing(row,sport,now):
    q=row.get('priceInfo') or {};s=q.get('sides') or []
    t=R['instant'](q.get('checkedAt'))
    if sport=='badminton' and (q.get('identityVerified') is not True or not BADMINTON_BINDING(row,q) or [v.get('price') for v in s if isinstance(v,dict)]!=row.get('prices')):return None
    if not t or t>now or R['historical'](q) or not R['observation_is_current'](q) or R['quote_stage'](q)=='inplay' or q.get('market')!='match_winner' or q.get('identityVerified') is False or len(s)!=2 or not all(isinstance(x,dict) and valid_price(x.get('price')) for x in s):return None
    name=R['named_book'](s[0])
    if not name or R['named_book'](s[1])!=name or q.get('sameBookmaker') is False:return None
    if sport=='basketball':
        kick=R['instant'](row.get('start'))
        if not kick or t>=kick or R['conflicting_phase'](q) or q.get('conflict') or q.get('period') not in (None,'','match') or [x['price'] for x in s]!=row.get('prices'):return None
    if sport=='football':
        if not valid_price(q.get('draw')) or R['named_book']({'bookmaker':q.get('drawBookmaker')})!=name or R['conflicting_phase'](q) or q.get('conflict') or [x['price'] for x in s]!=row.get('prices'):return None
        kick=R['instant'](row.get('start'))
        if not kick or t>=kick or q.get('period') not in (None,'','match'):return None
        binding=q.get('rowBinding')
        if binding is not None and (not isinstance(binding,dict) or any(binding.get(k)!=row.get(k) for k in ('id','aId','bId','start'))):return None
    return t
FOOTBALL_MARKETS = {
    'doubleChance': ('doubleChanceQuote', ('1X', '12', 'X2')),
    'totals': ('goalsTotalQuote', ('Over', 'Under')),
    'handicap': ('asianHandicapQuote', ('A', 'B')),
}


FOOTBALL_QUOTE_SOURCES = {
    'MoviOdds': ('https://moviodds.com/odds?sport=soccer', 'market_polled_at'),
    'API-Football': ('https://www.api-football.com/', 'provider_snapshot_update'),
}


NATIVE_FOOTBALL_PROVIDERS={'ESPN','Scores24'}

def native_football_leg(row,q,now,allow_retained=False):
    """Fresh native proof by default; bounded retained proof only for truly empty cells."""
    p=q.get('provider');sid=q.get('sourceMatchId')
    if p not in NATIVE_FOOTBALL_PROVIDERS or row.get('provider')!=p or q.get('identityVerified') is not True:return False
    import re
    if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or row.get('id')!=('espn' if p=='ESPN' else 'scores24')+'-football-'+sid:return False
    binding=q.get('dailyBinding')
    keys={'id','provider','aId','bId','start'}
    if not isinstance(binding,dict) or set(binding)!=keys or any(not isinstance(row.get(k),str) or not row[k].strip() or binding[k]!=row[k] for k in keys):return False
    ids=[row['aId'],row['bId']]
    if ids[0]==ids[1] or not all(re.fullmatch(r'[1-9][0-9]*',x) for x in ids):return False
    source=q.get('source')
    if source!=row.get('source') or not isinstance(source,str):return False
    if p=='ESPN':
        if not re.fullmatch(r'https://www\.espn\.com/[^\s#]*(?:gameId/|gameId=)'+sid+r'(?:[/&?][^\s#]*)?',source) or q.get('phase')!='current':return False
    else:
        if not re.fullmatch(r'https://scores24\.live/en/soccer/m-[a-zA-Z0-9-]+',source) or q.get('phase')!='source_display':return False
        original=q.get('sourceTeamIds')
        if q.get('teamIds')!=ids or original not in (ids,ids[::-1]):return False
        contexts=[c for c in row.get('sourceContexts',[]) or [] if isinstance(c,dict) and c.get('provider')==p and str(c.get('providerMatchId'))==sid]
        if len(contexts)!=1 or any(contexts[0].get(k)!=q.get(k) for k in ('teamIds','sourceTeamIds','source')):return False
    t=R['instant'](q.get('checkedAt'));kick=R['instant'](row.get('start'))
    book=R['named_book'](q)
    return bool(book and book not in ('none','null','undefined','tbd','—','ไม่ระบุ','ไม่มีข้อมูล') and t and kick and t<kick and dt.timedelta(0)<=now-t<=dt.timedelta(hours=24 if allow_retained and empty_football_price(row) else 1)
        and row.get('status')=='scheduled' and kick>now and not row.get('sourceConflicts') and not row.get('supplemental') and row.get('kickoffConfirmed') is not False
        and (q.get('a'),q.get('b'))==(row.get('a'),row.get('b')) and q.get('market')=='1x2' and q.get('period')=='match' and q.get('unit')=='winner'
        and q.get('line') in (None,'') and q.get('selection') in ('A','X','B') and valid_price(q.get('price'))
        and q.get('stage')=='prematch' and q.get('observationBasis')=='market_polled_at' and R['quote_stage'](q)=='prematch'
        and not R['historical'](q) and not R['conflicting_phase'](q) and not q.get('conflict') and not q.get('sourceConflicts'))

def active_double_chance_leg(row,q,now):
    """Strict current-stage evidence; retain up to 24h only before kickoff."""
    if row.get('supplemental') or row.get('kickoffConfirmed') is False or row.get('sourceConflicts') or q.get('identityVerified') is not True or q.get('conflict') or q.get('sourceConflicts'):return False
    kick=R['instant'](row.get('start'));stamp=R['instant'](q.get('checkedAt'))
    if not kick or not stamp or stamp>now or not R['observation_is_current'](q):return False
    if row.get('status')=='scheduled':
        return kick>now and stamp<kick and now-stamp<=dt.timedelta(hours=24) and q.get('stage')=='prematch' and q.get('period')=='match' and R['quote_stage'](q)=='prematch'
    if row.get('status')=='live':
        return dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4) and kick<=stamp and now-stamp<=dt.timedelta(hours=1) and q.get('period')=='match-inplay' and R['quote_stage'](q)=='inplay'
    return False


def verified_double_chance(rows,records,now,prior=None):
    """Attach fresh or bounded retained exact source proof; never advance its clock."""
    prior=prior or {}
    counts=collections.Counter(r.get('id') for r in rows)
    fixtures={r['id']:r for r in rows if isinstance(r.get('id'),str) and counts[r['id']]==1 and not PENDING_ESPN(r) and r.get('status') in ('scheduled','live')}
    groups=collections.defaultdict(list);observations=collections.defaultdict(list)
    stats=collections.Counter(eligibleFixtures=0,verifiedCandidates=0,verifiedSelected=0,filled=0,refreshed=0,evidenceAttached=0,retainedNewerOrDifferent=0,retainedPrematchSelected=0,ambiguousLatest=0,freshSelected=0)
    keys={'id','provider','aId','bId','start'}
    required={'1X','12','X2'}
    def token(v):
        return isinstance(v,str) and v.strip() and v.strip().casefold() not in ('0','-1','none','null','undefined','unknown','tbd','n/a','-')
    for r in fixtures.values():
        kick=R['instant'](r.get('start'))
        if kick and not r.get('sourceConflicts') and not r.get('supplemental') and r.get('kickoffConfirmed') is not False and (r['status']=='scheduled' and kick>now or r['status']=='live' and dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4)):
            stats['eligibleFixtures']+=1
    for q in records:
        if not isinstance(q,dict) or q.get('market')!='doubleChance' or q.get('provider')!='MoviOdds':continue
        r=fixtures.get(q.get('matchId'))
        if not r or (q.get('a'),q.get('b'))!=(r.get('a'),r.get('b')):continue
        t=R['instant'](q.get('checkedAt'));book=R['named_book'](q)
        if not t or not book or not dt.timedelta(0)<=now-t<=dt.timedelta(hours=24 if r['status']=='scheduled' else 1) or (q.get('source'),q.get('observationBasis'))!=FOOTBALL_QUOTE_SOURCES['MoviOdds']:continue
        if q.get('period') not in ('match','match-inplay') or q.get('selection') not in required or not valid_price(q.get('price')) or q.get('unit')!='winner' or q.get('line') not in (None,''):continue
        # Include otherwise usable legacy legs in the conflict veto.
        obs=(r['id'],t,book)
        observations[obs].append(q)
        binding=q.get('dailyBinding')
        if not active_double_chance_leg(r,q,now) or not isinstance(binding,dict) or set(binding)!=keys or any(not token(r.get(k)) or binding[k]!=r[k] for k in keys) or r['aId']==r['bId']:continue
        if q.get('sourceIdentityBasis')!='unique_exact_league_team_kickoff' or q.get('sourceMarketName')!='double chance' or type(q.get('sourceReversed')) is not bool:continue
        if not all(token(q.get(k)) for k in ('sourceMatchId','sourceSelectionId','sourceMarketGroupId')) or q.get('phase')!=('source_display' if r['status']=='scheduled' else 'live'):continue
        if R['historical'](q) or R['conflicting_phase'](q):continue
        groups[obs+(q['sourceMatchId'],q['sourceMarketGroupId'],q['sourceReversed'],q['period'],q['stage'])].append(q)
    candidates=collections.defaultdict(list)
    for key,legs in groups.items():
        mid,t,book,sid,gid,rev,period,stage=key
        by=collections.defaultdict(set)
        for q in legs:by[q['selection']].add((q['price'],q['sourceSelectionId']))
        if set(by)!=required or any(len(v)!=1 for v in by.values()):continue
        values={k:next(iter(v)) for k,v in by.items()}
        if len({v[1] for v in values.values()})!=3:continue
        # Never select between conflicting same-book observations, including
        # an incomplete legacy observation or a different source market group.
        if any(str(q.get('sourceMatchId'))!=sid or q.get('period')!=period or q.get('stage')!=stage or q.get('price')!=values[q['selection']][0] or q.get('sourceSelectionId') not in (None,'',values[q['selection']][1]) or q.get('sourceMarketGroupId') not in (None,'',gid) or ('sourceReversed' in q and q['sourceReversed']!=rev) or ('dailyBinding' in q and q['dailyBinding']!=legs[0]['dailyBinding']) or q.get('identityVerified') is False or q.get('conflict') or q.get('sourceConflicts') for q in observations[key[:3]]):continue
        quote=dict(prices={k:v[0] for k,v in values.items()},checkedAt=t.isoformat(),bookmaker=book,provider='MoviOdds',sourceMatchId=sid,period=period,stage=stage,
                   identityVerified=True,sourceIdentityBasis='unique_exact_league_team_kickoff',dailyBinding=dict(legs[0]['dailyBinding']),sourceReversed=rev,sourceMarketGroupId=gid,
                   sourceSelectionIds={k:v[1] for k,v in values.items()},sourceMarketName='double chance',observationBasis='market_polled_at',source=legs[0]['source'])
        if now-t>dt.timedelta(hours=1):quote['retainedPrematch']=True
        candidates[mid].append((t,book,quote))
    def comparable(q):
        return isinstance(q,dict) and all(k in q for k in ('prices','checkedAt','bookmaker','provider','sourceMatchId','period','stage'))
    def same(a,b):
        return comparable(a) and all(a[k]==b[k] for k in ('prices','bookmaker','provider','sourceMatchId','period','stage')) and R['instant'](a['checkedAt'])==R['instant'](b['checkedAt'])
    for mid,options in candidates.items():
        latest=max(t for t,_,_ in options)
        pool=[q for t,_,q in options if t==latest]
        r=fixtures[mid];old=r.get('doubleChanceQuote');previous=prior.get(mid)
        # If several books share the newest clock, only an exact existing
        # displayed observation may disambiguate; never choose by price.
        if len(pool)!=1:
            pool=[q for q in pool if same(old,q) or same(previous,q)]
        if len(pool)!=1:
            stats['ambiguousLatest']+=1;continue
        q=pool[0];stats['verifiedCandidates']+=1
        retained=q.get('retainedPrematch') is True
        # A stale observation may fill an empty cell or attach proof to
        # the identical legacy value, never replace a different price.
        if retained and any(v is not None and not same(v,q) for v in (old,previous)):
            stats['retainedNewerOrDifferent']+=1;continue
        def safe(v):
            if v is None:return True
            if not comparable(v):return False
            t=R['instant'](v['checkedAt'])
            if t==latest and any(k in v and v[k]!=q.get(k) for k in ('dailyBinding','sourceMarketGroupId','sourceSelectionIds','sourceReversed')):return False
            return bool(t and (t<latest or same(v,q)))
        if not safe(old) or not safe(previous):
            stats['retainedNewerOrDifferent']+=1;continue
        stats['verifiedSelected']+=1
        stats['retainedPrematchSelected' if retained else 'freshSelected']+=1
        if old==q:continue
        if old is None:stats['filled']+=1
        elif same(old,q):stats['evidenceAttached']+=1
        else:stats['refreshed']+=1
        r['doubleChanceQuote']=q
    return dict(stats)


def double_chance_demand(rows,now,valid):
    """Separate verified fresh, retained, legacy and absent active daily cells."""
    counts=collections.Counter(r.get('id') for r in rows if isinstance(r,dict))
    result=collections.Counter(eligible=0,verifiedFresh=0,verifiedRetained=0,legacyOrUnverified=0,missing=0)
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip() or counts[r['id']]!=1 or PENDING_ESPN(r):continue
        if r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False:continue
        if not all(isinstance(r.get(k),str) and r[k].strip() and r[k].strip().casefold() not in ('0','-1','none','null','unknown','tbd') for k in ('a','b','aId','bId','provider')) or r['aId']==r['bId'] or r['a']==r['b']:continue
        kick=R['instant'](r.get('start'))
        if not kick or not (r.get('status')=='scheduled' and kick>now or r.get('status')=='live' and dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4)):continue
        result['eligible']+=1
        q=r.get('doubleChanceQuote')
        if valid(r,q,'doubleChance',now):
            stamp=R['instant'](q['checkedAt'])
            result['verifiedFresh' if now-stamp<=dt.timedelta(hours=1) else 'verifiedRetained']+=1
        elif q:result['legacyOrUnverified']+=1
        else:result['missing']+=1
    n=result['eligible'];fresh=result['verifiedFresh'];stored=fresh+result['verifiedRetained']
    return dict(result,verifiedFreshPct=round(100*fresh/n,2) if n else None,verifiedStoredPct=round(100*stored/n,2) if n else None,
                freshTripletsTo90=max(0,(9*n+9)//10-fresh) if n else None,storedTripletsTo90=max(0,(9*n+9)//10-stored) if n else None)

def football_market_quotes(rows, records, now, audit=None, strict_active_double_chance=False):
    """Project one complete observed line per market. The archive retains every line."""
    counts = collections.Counter(row.get('id') for row in rows)
    fixtures = {r['id']: r for r in rows if r.get('id') and counts[r['id']] == 1 and not r.get('sourceConflicts') and not PENDING_ESPN(r)}
    groups = {}
    for q in records:
        if not isinstance(q, dict):
            continue
        market = q.get('market')
        provider = q.get('provider')
        track = audit is not None and market == 'handicap'
        def reject(reason):
            if track:audit[reason] += 1
        if track:audit['offered'] += 1
        if market not in FOOTBALL_MARKETS or provider not in FOOTBALL_QUOTE_SOURCES:
            reject('unsupported_provider');continue
        if (q.get('source'), q.get('observationBasis')) != FOOTBALL_QUOTE_SOURCES[provider]:
            reject('source_or_observation_basis');continue
        if provider == 'API-Football' and (q.get('period') != 'match' or q.get('stage') != 'prematch' or not str(q.get('sourceMatchId', '')).isdecimal()):
            reject('api_scope_or_id');continue
        row = fixtures.get(q.get('matchId'))
        if not row or not row.get('a') or not row.get('b') or row['a'] == row['b'] or (q.get('a'), q.get('b')) != (row['a'], row['b']):
            reject('fixture_identity');continue
        if strict_active_double_chance and market=='doubleChance' and row.get('status') in ('scheduled','live') and not active_double_chance_leg(row,q,now):
            continue
        _, selections = FOOTBALL_MARKETS[market]
        choice, period, line = q.get('selection'), q.get('period'), q.get('line')
        if choice not in selections or period not in ('match', 'match-inplay'):
            reject('selection_or_period');continue
        if market == 'doubleChance':
            if q.get('unit') != 'winner' or line not in (None, ''):
                continue
            line = None
        else:
            if q.get('unit') != 'goals' or type(line) not in (float, int) or not math.isfinite(line):
                reject('unit_or_line');continue
            if market == 'totals' and line < 0 or market == 'handicap' and q.get('sourceMarketName') != 'asian handicap':
                reject('market_name_unconfirmed');continue
        if q.get('identityVerified') is False or not valid_price(q.get('price')) or q.get('phase') not in ('source_display', 'live') or R['historical'](q) or R['conflicting_phase'](q):
            reject('price_identity_or_phase');continue
        stamp = R['instant'](q.get('checkedAt'))
        book = R['named_book'](q)
        if not book or not stamp or stamp > now or not R['valid_id'](q.get('sourceMatchId')):
            reject('book_time_or_source_id');continue
        stage = R['quote_stage'](q)
        if (stage == 'inplay') != (period == 'match-inplay'):
            reject('stage_conflict');continue
        key = (row['id'], market, stamp, book, provider, str(q['sourceMatchId']), period, stage, line)
        groups.setdefault(key, {}).setdefault(choice, set()).add(q['price'])
        if track:audit['acceptedLegs'] += 1

    # At the newest observation choose one actual bookmaker, then the most
    # evenly priced complete line. Conflicting IDs or stages at that observation
    # cannot be resolved by selecting a more attractive line.
    latest = {}
    active_ids={r['id'] for r in fixtures.values() if r.get('status') in ('scheduled','live')} if strict_active_double_chance else set()
    dc_identities=collections.defaultdict(set)
    for mid,market,stamp,book,provider,sid,period,stage,line in groups:
        if market=='doubleChance' and mid in active_ids:
            dc_identities[(mid,stamp,book,provider)].add((sid,period,stage))
    for (mid, market, stamp, book, provider, sid, period, stage, line), legs in groups.items():
        if market=='doubleChance' and mid in active_ids and len(dc_identities[(mid,stamp,book,provider)])!=1:continue
        _, selections = FOOTBALL_MARKETS[market]
        if set(legs) != set(selections) or any(len(v) != 1 for v in legs.values()):
            if audit is not None and market=='handicap':audit['incompleteOrConflictingSets'] += 1
            continue
        if audit is not None and market=='handicap':audit['completeSets'] += 1
        key, order, identity = (mid, market), (stamp, book), (provider, sid, period, stage)
        if key not in latest or order > latest[key][0]:
            latest[key] = (order, {})
        if order != latest[key][0]:
            continue
        prices = {k: next(iter(legs[k])) for k in selections}
        quote = dict(prices=prices, checkedAt=stamp.isoformat(), bookmaker=book, provider=provider,
                     sourceMatchId=sid, period=period, stage=stage)
        if line is not None:
            quote['line'] = line
        rank = (max(prices.values()) - min(prices.values()), line or 0)
        candidates = latest[key][1]
        if identity not in candidates or rank < candidates[identity][0]:
            candidates[identity] = (rank, quote)

    changed = collections.Counter()
    for row in rows:
        for market, (field, _) in FOOTBALL_MARKETS.items():
            candidates = latest.get((row.get('id'), market), (None, {}))[1]
            quote = next(iter(candidates.values()))[1] if len(candidates) == 1 else None
            if row.get(field) == quote:
                continue
            if quote is None:
                row.pop(field, None)
            else:
                row[field] = quote
            changed[market] += 1
    if audit is not None:audit['projectableFixtures'] += sum(bool(r.get('asianHandicapQuote')) for r in rows)
    return dict(changed)


def compatible_retained_basketball_pair(row,info):
    """Complete a partial price only from the identical retained observation.
    Never combine bookmaker legs, change the known price, or advance its clock."""
    prices=row.get('prices');old=row.get('priceInfo')
    if prices in (None,[],[None,None]) and not old:return True
    if not isinstance(prices,list) or len(prices)!=2 or sum(valid_price(v) for v in prices)!=1 or any(v is not None and not valid_price(v) for v in prices):return False
    if not isinstance(old,dict) or old.get('identityVerified') is not True or old.get('conflict') or R['conflicting_phase'](old) or R['historical'](old) or R['quote_stage'](old)!='prematch':return False
    if old.get('sameBookmaker') is not True or old.get('market')!='match_winner' or old.get('period')!='match':return False
    if any(old.get(k)!=info.get(k) for k in ('provider','source','sourceMatchId','observationBasis')) or R['instant'](old.get('checkedAt'))!=R['instant'](info.get('checkedAt')):return False
    binding=old.get('rowBinding')
    if binding is not None and (not isinstance(binding,dict) or any(binding.get(k)!=row.get(k) for k in ('id','aId','bId','start'))):return False
    sides=old.get('sides')
    if not isinstance(sides,list) or len(sides)!=2:return False
    for i,v in enumerate(prices):
        side=sides[i];candidate=info['sides'][i]
        if v is None:
            if side is not None and (not isinstance(side,dict) or side.get('price') is not None or (side.get('bookmaker') is not None and R['named_book'](side)!=R['named_book'](candidate))):return False
        elif not isinstance(side,dict) or side.get('price')!=v or candidate['price']!=v or not R['named_book'](side) or R['named_book'](side)!=R['named_book'](candidate):return False
    return True

def empty_football_price(row):
    # Older observations may fill genuinely empty cells only. A partial,
    # conflicting or otherwise existing quote is not an empty price cell.
    return row.get('prices') in (None,[],[None,None]) and not row.get('priceInfo') and not row.get('priceQuotes') and not row.get('sourceConflicts')

def bridge(doc,archive,sport,day,now):
    rows=doc.get('matches',[]);counts=collections.Counter(r.get('id') for r in rows)
    result={'fixtures':len(rows),'eligibleScheduled':0,'updated':0,'filledOrCompleted':0,'refreshed':0,'archiveAvailable':False,'completeRecentBefore':None,'completeRecentAfter':None,'eligibleWithoutRecentPrice':None,'candidateMatches':0,'updatedByProvider':{}}
    if doc.get('sport')!=sport or doc.get('date')!=day:return result
    eligible={r['id']:r for r in rows if r.get('id') and counts[r['id']]==1 and r.get('date')==day and r.get('status')=='scheduled' and (sport!='football' or not PENDING_ESPN(r)) and not r.get('sourceConflicts') and r.get('a') and r.get('b') and r['a']!=r['b'] and (kick:=R['instant'](r.get('start'))) and kick>now}
    result['eligibleScheduled']=len(eligible)
    def recent(row):
        t=complete_existing(row,sport,now)
        return bool(t and (now-t).total_seconds()<=3600)
    result['completeRecentBefore']=sum(recent(r) for r in eligible.values())
    result['completeRecentAfter']=result['completeRecentBefore']
    result['eligibleWithoutRecentPrice']=len(eligible)-result['completeRecentBefore']
    archive_ok=isinstance(archive,dict) and archive.get('sport')==sport and archive.get('date')==day and isinstance(archive.get('records'),list)
    if not archive_ok:
        if sport!='badminton':return result
        # No usable archive: evaluate only already bound canonical quotes.
        archive=dict(sport=sport,date=day,records=[])
    result['archiveAvailable']=archive_ok
    if sport=='football':
        daily=[r for r in rows if r.get('date')==day]
        prior={r['id']:r.get('doubleChanceQuote') for r in daily if r.get('id')}
        asian_prior={r['id']:r.get('asianHandicapQuote') for r in daily if r.get('id')}
        total_prior={r['id']:r.get('goalsTotalQuote') for r in daily if r.get('id')}
        retained_prior={r['id']:{field:r.get(field) for field,_ in FOOTBALL_MARKETS.values()} for r in daily if r.get('id')}
        changes=football_market_quotes(daily,archive['records'],now)
        safeguard=runpy.run_path(str(ROOT/'scripts/football-v10107-retained-market-safeguard.py'))
        result['verifiedRetainedMarkets']=safeguard['protect'](daily,archive['records'],retained_prior,now)
        totals=runpy.run_path(str(ROOT/'scripts/football-v101068-goals-total-preview.py'))
        result['verifiedGoalsTotal']=totals['apply'](dict(sport='football',date=day,matches=daily),archive,day,now,total_prior)
        total_changed=sum(r.get('goalsTotalQuote')!=total_prior.get(r.get('id')) for r in daily)
        if total_changed:changes['totals']=total_changed
        else:changes.pop('totals',None)
        asian=runpy.run_path(str(ROOT/'scripts/football-v101067-asian-handicap-preview.py'))
        result['verifiedAsianHandicap']=asian['apply'](dict(sport='football',date=day,matches=daily),archive,day,now,asian_prior)
        ah_changed=sum(r.get('asianHandicapQuote')!=asian_prior.get(r.get('id')) for r in daily)
        if ah_changed:changes['handicap']=ah_changed
        else:changes.pop('handicap',None)
        result['verifiedDoubleChance']=verified_double_chance(daily,archive['records'],now,prior)
        result['doubleChanceDemand']=double_chance_demand(daily,now,safeguard['valid'])
        dc_changed=sum(r.get('doubleChanceQuote')!=prior.get(r.get('id')) for r in daily)
        if dc_changed:changes['doubleChance']=dc_changed
        else:changes.pop('doubleChance',None)
        result['doubleChanceChanged']=dc_changed
        # Odd/Even has no legacy daily projector. Keep it outside
        # FOOTBALL_MARKETS so historical replay cannot remove verified pairs.
        parity=runpy.run_path(str(ROOT/'scripts/football-v101069-odd-even-preview.py'))
        result['verifiedGoalsParity']=parity['apply'](dict(sport='football',date=day,matches=daily),archive,day,now)
        parity_changed=sum(result['verifiedGoalsParity'][k] for k in ('filled','refreshed','evidenceAttached'))
        if parity_changed:changes['oddEven']=parity_changed
        result['footballMarketChanges']=changes
        result['footballMarketCoverage']={}
        daily_markets={**FOOTBALL_MARKETS,'oddEven':('goalsParityQuote',('Odd','Even'))}
        for market,(field,_) in daily_markets.items():
            quotes=[r[field] for r in rows if r.get('date')==day and r.get(field)]
            fresh=sum(0 <= (now-R['instant'](q['checkedAt'])).total_seconds() <= 3600 for q in quotes if R['instant'](q.get('checkedAt')))
            result['footballMarketCoverage'][market]={'fixtures':len(rows),'complete':len(quotes),'observedWithinHour':fresh}

    if sport=='badminton':
        projector=runpy.run_path(str(ROOT/'scripts/sync-badminton-daily-odds.py'))
        stats=projector['apply'](doc,archive,now)
        result['candidateMatches']=stats['candidateMatches']
        result['storedPairRecovered']=stats['storedPairRecovered']
        result['updated']=stats['updatedMatches']
        result['filledOrCompleted']=stats['filledMatches']
        result['refreshed']=stats['refreshedMatches']
        result['archiveEvidenceChanged']=stats['changes']>0
        result['newerRetained']=stats['newerRetained']
        result['priceDiagnostics']=stats['priceDiagnostics']
        result['updatedByProvider']=stats['updatedByProvider']
        result['completeRecentAfter']=sum(recent(r) for r in eligible.values())
        result['eligibleWithoutRecentPrice']=len(eligible)-result['completeRecentAfter']
        return result
    market='1x2' if sport=='football' else 'moneyline';required={'A','X','B'} if sport=='football' else {'A','B'}
    groups={}
    # Retained pre-match observations can fill empty basketball price cells
    # without claiming current freshness. Never apply them to a live/final
    # fixture or replace a nonempty price observation.
    result['retainedPrematchFilled']=0
    if sport=='football':result['nativeRetainedPrematchFilled']=0
    if sport=='basketball':result.update(retainedPartialPairsCompleted=0,ambiguousObservationGroups=0)
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('matchId') not in eligible or not isinstance(q.get('provider'),str) or q.get('provider') not in (PROVIDERS.get(sport,set()) | (NATIVE_FOOTBALL_PROVIDERS if sport=='football' else set())):continue
        row=eligible[q['matchId']]
        # Archive producers already bind fixture IDs and side orientation.
        # Also require exact ordered published names: no fuzzy or reverse join here.
        if q.get('a')!=row['a'] or q.get('b')!=row['b'] or q.get('market')!=market or q.get('period')!='match' or q.get('unit')!='winner' or q.get('line') not in (None,'') or q.get('selection') not in required or not valid_price(q.get('price')):continue
        t=R['instant'](q.get('checkedAt'));book=R['named_book'](q);source=q.get('source')
        age=(now-t).total_seconds() if t else -1
        max_age=86400 if sport in ('basketball','football') else 3600
        if not t or not 0<=age<=max_age or not book or not isinstance(source,str) or not source.startswith('https://') or R['historical'](q) or not R['observation_is_current'](q) or R['quote_stage'](q)=='inplay' or q.get('identityVerified') is False:continue
        if q.get('observationBasis') not in ('market_polled_at','provider_snapshot_update'):continue
        if sport=='basketball':
            kick=R['instant'](row['start'])
            if not kick or t>=kick or row.get('kickoffConfirmed') is False or row.get('discipline')=='ebasketball' or R['conflicting_phase'](q) or q.get('phase') not in ('source_display','prematch','pre_match','current') or q.get('stage') not in (None,'','prematch','pre_match') or not R['valid_id'](q.get('sourceMatchId')):continue
            if q['provider']=='MoviOdds' and (q.get('observationBasis')!='market_polled_at' or source!='https://moviodds.com/odds?sport=basketball'):continue
            if age>3600 and R['quote_stage'](q)!='prematch':continue
        if sport=='football' and q['provider'] in NATIVE_FOOTBALL_PROVIDERS:
            if not native_football_leg(row,q,now,allow_retained=True):continue
        elif sport=='football':
            # Full-time archive records from the approved adapters have
            # explicit period and basis; legacy 1X2 may omit stage.
            if (source,q.get('observationBasis'))!=FOOTBALL_QUOTE_SOURCES[q['provider']] or not R['valid_id'](q.get('sourceMatchId')) or q.get('phase')!='source_display' or R['conflicting_phase'](q) or q.get('stage') not in (None,'','prematch') or row.get('kickoffConfirmed') is False or row.get('supplemental'):
                continue
            if q['provider']=='API-Football' and not str(q.get('sourceMatchId')).isdecimal():continue
            kick=R['instant'](row['start'])
            if not kick or t>=kick:continue
            if age>3600 and (q.get('stage')!='prematch' or q.get('identityVerified') is not True or not empty_football_price(row)):continue
        if q['provider'] in ('API-Basketball','API-Volleyball'):
            # Only the existing, opt-in, publication-approved archive adapter.
            if source!='https://api-sports.io/sports/'+sport or q.get('observationBasis')!='provider_snapshot_update' or not R['valid_id'](q.get('sourceMatchId')):continue
            if q.get('inPlay') is True or R['norm'](q.get('stage')) in ('live','inplay','in_play'):continue
        key=(q['matchId'],q['provider'],book,source,t,q.get('phase'),q.get('stage'),q.get('sourceMatchId'),q.get('observationBasis'))
        groups.setdefault(key,{}).setdefault(q['selection'],[]).append(q)
    best={}
    retained_identities=collections.defaultdict(set)
    if sport=='football':
        for key,legs in groups.items():
            mid,provider,book,source,t,phase,stage,source_id,basis=key
            if (now-t).total_seconds()>3600 and set(legs)==required and all(len({q['price'] for q in qs})==1 for qs in legs.values()):
                retained_identities[(mid,t,provider)].add(str(source_id))
    native_observations=collections.defaultdict(set)
    if sport=='football':
        for mid,provider,book,source,t,phase,stage,sid,basis in groups:
            if provider in NATIVE_FOOTBALL_PROVIDERS:
                native_observations[(mid,provider,book,t)].add((source,str(sid),phase,stage,basis))
    # At one provider/book/time, competing native IDs or phases are not
    # resolved by archive iteration order. Include incomplete groups in
    # the veto, since even one conflicting leg is meaningful evidence.
    basketball_identities=collections.defaultdict(set)
    if sport=='basketball':
        for mid,provider,book,source,t,phase,stage,sid,basis in groups:
            basketball_identities[(mid,provider,book,source,t)].add((str(sid),phase,stage,basis))
        result['ambiguousObservationGroups']=sum(len(v)>1 for v in basketball_identities.values())
    for key,legs in groups.items():
        if set(legs)!=required or any(len({q['price'] for q in qs})!=1 for qs in legs.values()):continue
        mid,provider,book,source,t,phase,stage,source_id,basis=key
        if sport=='football' and (now-t).total_seconds()>3600 and len(retained_identities[(mid,t,provider)])!=1:continue
        if sport=='football' and provider in NATIVE_FOOTBALL_PROVIDERS and len(native_observations[(mid,provider,book,t)])!=1:continue
        if sport=='basketball' and len(basketball_identities[(mid,provider,book,source,t)])!=1:continue
        if mid in best and best[mid][0]>= (t,provider,book,source):continue
        one={k:v[0] for k,v in legs.items()}
        info={'market':'match_winner','sides':[{'price':one[k]['price'],'bookmaker':one[k]['bookmaker']} for k in ('A','B')],'sameBookmaker':True,'provider':provider,'source':source,'checkedAt':t.isoformat(),'phase':phase or 'source_display','observationBasis':basis,'dailyArchiveBridge':True}
        if stage:info['stage']=stage
        if source_id is not None:info['sourceMatchId']=source_id
        if sport=='basketball':
            row=eligible[mid]
            daily={k:row.get(k) for k in ('id','provider','aId','bId','start')}
            both=[q for qs in legs.values() for q in qs]
            if any(q.get('dailyBinding',daily)!=daily or q.get('sourceConflicts') or q.get('conflict')
                   or q.get('in_play') or q.get('inPlay') or q.get('suspended')
                   or q.get('sameBookmaker') is False for q in both):continue
            if any('sourceMarketGroupId' in q for q in both):
                groups_seen={q.get('sourceMarketGroupId') for q in both}
                if len(groups_seen)!=1 or not all(groups_seen):continue
            if any('sourceSelectionId' in q for q in both):
                selections=[{q.get('sourceSelectionId') for q in qs} for qs in legs.values()]
                if any(len(s)!=1 or not all(s) for s in selections) or selections[0]==selections[1]:continue
            if all(daily.values()) and row['aId']!=row['bId']:info['rowBinding']=daily
            if one['A'].get('originalSupplementalMatchId') and one['A'].get('originalSupplementalMatchId')==one['B'].get('originalSupplementalMatchId'):
                info['originalSupplementalMatchId']=one['A']['originalSupplementalMatchId']
            info.update(period='match',stage='prematch',identityVerified=True)
        if sport=='football':info.update(draw=one['X']['price'],drawBookmaker=one['X']['bookmaker'],stage='prematch',period='match',identityVerified=True)
        if sport=='football' and provider in NATIVE_FOOTBALL_PROVIDERS:
            # All three legs must carry identical source orientation and binding.
            if any(q.get(k)!=one['A'].get(k) for qs in legs.values() for q in qs for k in ('dailyBinding','teamIds','sourceTeamIds')):continue
            info['rowBinding']=dict(one['A']['dailyBinding'])
            for k in ('teamIds','sourceTeamIds'):
                if k in one['A']:info[k]=list(one['A'][k])

        if sport=='basketball' and (now-t).total_seconds()>3600 and not compatible_retained_basketball_pair(eligible[mid],info):continue
        best[mid]=((t,provider,book,source),info)
    result['candidateMatches']=len(best)
    for mid,(order,info) in best.items():
        row=eligible[mid];old=complete_existing(row,sport,now);t=order[0]
        if old and old>=t:continue
        if sport=='basketball' and (now-t).total_seconds()>3600:
            if old or not compatible_retained_basketball_pair(row,info):continue
            if isinstance(row.get('prices'),list) and any(valid_price(v) for v in row['prices']):result['retainedPartialPairsCompleted']+=1
            # Retain the exact validated binding on partial completion.
            old_binding=(row.get('priceInfo') or {}).get('rowBinding')
            if old_binding is not None:info['rowBinding']=dict(old_binding)
            info['retainedPrematch']=True
            result['retainedPrematchFilled']+=1
        if sport=='football' and (now-t).total_seconds()>3600:
            if old or not empty_football_price(row):continue
            info['retainedPrematch']=True
            result['retainedPrematchFilled']+=1
            if info['provider'] in NATIVE_FOOTBALL_PROVIDERS:result['nativeRetainedPrematchFilled']+=1
        row['priceInfo']=info;row['prices']=[x['price'] for x in info['sides']]
        quotes=row.get('priceQuotes') or []
        # Keep only the latest bridged observation per provider/book; history stays in the archive.
        row['priceQuotes']=[q for q in quotes if not (q.get('dailyArchiveBridge') is True and q.get('provider')==info['provider'] and (q.get('sides') or [{}])[0].get('bookmaker')==info['sides'][0]['bookmaker'])]+[info]
        row['priceCheck']={'status':'retained_prematch' if info.get('retainedPrematch') else 'ok','source':info['source'],'checkedAt':info['checkedAt']}
        result['updated']+=1;result['refreshed' if old else 'filledOrCompleted']+=1
        provider=info['provider'];result['updatedByProvider'][provider]=result['updatedByProvider'].get(provider,0)+1
    result['completeRecentAfter']=sum(recent(r) for r in eligible.values())
    result['eligibleWithoutRecentPrice']=len(eligible)-result['completeRecentAfter']
    return result
def read(path):
    if not path.exists():return None
    return json.loads(gzip.decompress(path.read_bytes()))
def save(path,doc):
    tmp=path.with_suffix('.tmp');tmp.write_bytes(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));tmp.replace(path)
def recover_football_history(dist, today, now, cache=None, deadline=None, progress=None, dry_run=False, audit_asian=False):
    """Replay retained full-match observations into existing historical boards only."""
    result = {}
    if dry_run and cache is not None:
        cache = dict(cache)
    boards = dist/'sports-daily'/'football'
    paths = [p for p in sorted(boards.glob('????-??-??.json.gz'), reverse=True) if p.name[:10] < today]
    asian_audit = collections.Counter(); asian_dates = 0
    counts = collections.Counter(); projected_counts = collections.Counter(); totals = collections.Counter(); dates = []; gaps = []
    def record_gap(day, state, rows=None):
        counts[state] += 1
        if rows is not None:totals['rowsWithoutArchive'] += len(rows)
        if len(gaps)<120:gaps.append({'date':day,'state':state,'boardRows':len(rows) if rows is not None else None})
    def record_day(day, rows, state):
        counts[state] += 1
        ids = collections.Counter(r.get('id') for r in rows)
        eligible = [r for r in rows if r.get('id') and ids[r['id']] == 1 and not r.get('sourceConflicts') and not PENDING_ESPN(r)]
        totals['rows'] += len(rows); totals['eligible'] += len(eligible)
        fields = {market: sum(isinstance(r.get(field), dict) and bool(r[field]) for r in eligible) for market, (field, _) in FOOTBALL_MARKETS.items()}
        projected_counts.update(fields)
        if len(dates) < 60: dates.append({'date':day,'state':state,'eligibleRows':len(eligible),'projectedFieldPresence':fields})
    for path in paths:
        if deadline is not None and time.monotonic() >= deadline:
            break
        counts['visited'] += 1
        day = path.name[:10]
        archive_path = dist/'odds-history'/'football'/path.name
        try:
            board = read(path)
        except (OSError, ValueError, EOFError):
            record_gap(day, 'invalidBoard')
            continue
        if not isinstance(board, dict) or board.get('sport') != 'football' or board.get('date') != day or not isinstance(board.get('matches'), list):
            record_gap(day, 'invalidBoard')
            continue
        if any(not isinstance(row, dict) or not isinstance(row.get('id'), str) for row in board['matches']):
            record_gap(day, 'invalidBoard')
            continue
        rows = [row for row in board['matches'] if row.get('date') == day]
        if not archive_path.is_file():
            record_gap(day,'archiveMissing',rows)
            continue
        # Other jobs update check times on old days. Only identity, conflicting
        # evidence or the markets that this projection fills require a replay.
        def board_hash():
            keys = ['id', 'a', 'b', 'provider', 'date', 'time', 'start', 'kickoffConfirmed', 'sourceConflicts', *(field for field, _ in FOOTBALL_MARKETS.values())]
            data = [[r.get(k) for k in keys] for r in rows]
            return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        if cache is not None:
            try:
                archive_hash = hashlib.sha256(archive_path.read_bytes()).hexdigest()
            except OSError:
                record_gap(day,'invalidArchive')
                continue
            if not audit_asian and cache.get(day) == [3, archive_hash, board_hash()]:
                record_day(day, rows, 'cacheHit')
                continue
        try:
            archive = read(archive_path)
        except (OSError, ValueError, EOFError):
            record_gap(day,'invalidArchive')
            continue
        if not isinstance(archive, dict) or archive.get('sport') != 'football' or archive.get('date') != day or not isinstance(archive.get('records'), list):
            record_gap(day,'invalidArchive')
            continue
        projections = [dict(row) for row in rows]
        try:
            day_audit = collections.Counter() if audit_asian else None
            football_market_quotes(projections, archive['records'], now, day_audit)
        except (TypeError, ValueError, KeyError, AttributeError):
            # A malformed stored quote must not abort all older dates. Do not
            # partially project a failed archive or mark its cache successful.
            record_gap(day,'invalidArchive')
            continue
        if day_audit is not None:
            asian_audit.update(day_audit); asian_dates += 1
        additions = collections.Counter()
        # Previously projected values must not survive a new identity conflict,
        # pending kickoff, or duplicated canonical ID. Do not otherwise erase
        # retained historical prices just because the archive has been trimmed.
        ids = collections.Counter(row.get('id') for row in rows)
        for row, projected in zip(rows, projections):
            blocked = bool(row.get('sourceConflicts') or PENDING_ESPN(row) or not row.get('id') or ids[row.get('id')]!=1)
            for market, (field, _) in FOOTBALL_MARKETS.items():
                if blocked:
                    if field in row:
                        row.pop(field)
                        additions[market+'Quarantined'] += 1
                    continue
                if row.get(field) is None and projected.get(field) is not None:
                    row[field] = projected[field]
                    additions[market] += 1
        if additions and not dry_run:
            save(path, board)
        if cache is not None:
            cache[day] = [3, archive_hash, board_hash()]
        result[day] = dict(additions)
        record_day(day, rows, 'replayed')
    if progress is not None:
        changes = collections.Counter()
        for row in result.values(): changes.update(row)
        progress.update({'checkedAt':now.isoformat(),'beforeDate':today,'historicalBoardFiles':len(paths),
            'visited':counts['visited'],'deferred':len(paths)-counts['visited'],
            'archiveMissing':counts['archiveMissing'],'invalidBoard':counts['invalidBoard'],'invalidArchive':counts['invalidArchive'],
            'cacheHit':counts['cacheHit'],'replayed':counts['replayed'],'eligibleRows':totals['eligible'],'inspectedRows':totals['rows'],
            'projectedFieldPresence':dict(projected_counts),'changes':dict(changes),'dates':dates,
            'dateDetailsTruncated':counts['cacheHit']+counts['replayed']>len(dates),
            'archiveGapDates':gaps,'archiveGapDatesTruncated':counts['archiveMissing']+counts['invalidBoard']+counts['invalidArchive']>len(gaps),
            'boardRowsWithoutArchive':totals['rowsWithoutArchive'],
            'measurement':'projected field presence on visited eligible historical rows with archive; not new quote collection or verified all-market coverage','networkRequests':0,'dryRun':bool(dry_run)})
        if audit_asian:progress['asianArchiveAudit']={'datesAudited':asian_dates,'counts':dict(asian_audit),'measurement':'archived handicap legs and strict complete observation sets; not new data'}
    return result


def main():
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
    report={'checkedAt':now.isoformat(),'sports':{}}
    for sport in SPORTS:
        report['sports'][sport]={}
        for offset in (0,1,2):
            day=(today+dt.timedelta(days=offset)).isoformat();path=D/'sports-daily'/sport/(day+'.json.gz')
            doc=read(path)
            if doc is None:continue
            stats=bridge(doc,read(D/'odds-history'/sport/(day+'.json.gz')),sport,day,now)
            if stats['updated'] or stats.get('archiveEvidenceChanged') or stats.get('footballMarketChanges'):
                doc['archiveOddsBridgedAt']=now.isoformat();save(path,doc)
            report['sports'][sport][day]=stats
    p=D/'sports-daily/archive-odds-bridge-health.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')));tmp.replace(p)
    print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=='__main__':
    with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer') as acquired:
        if acquired:
            import sys
            if sys.argv[1:]==['--backfill-football']:
                now=dt.datetime.now(dt.timezone.utc)
                state=ROOT/'data/football-history-projection.json'
                cache=json.loads(state.read_text()) if state.exists() else {}
                progress={}
                results=recover_football_history(D,now.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat(),now,cache,time.monotonic()+60,progress)
                tmp=state.with_suffix('.tmp')
                tmp.write_text(json.dumps(cache,sort_keys=True,separators=(',',':')))
                tmp.replace(state)
                health=D/'sports-daily'/'football-history-recovery-health.json'
                tmp=health.with_suffix('.tmp');tmp.write_text(json.dumps(progress,ensure_ascii=False,separators=(',',':')));tmp.replace(health)
                print(json.dumps({'changesByDate':results,'progress':progress},ensure_ascii=False))
            elif sys.argv[1:]:
                raise SystemExit('Unknown bridge arguments')
            else:
                main()
        else:print('Skipped: another sports writer is active',flush=True)
