"""Inspect native-source football 1X2 evidence without promoting legacy quotes."""
import collections
import datetime as dt
import pathlib
import re
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
D=runpy.run_path(str(ROOT/'scripts/football-v101061-odds-gap-diagnostics.py'))
R=D['R']; B=D['B']
PROVIDERS=('ESPN','Scores24')

def book(value):
    if not isinstance(value,str) or value.strip().casefold() in ('none','null','undefined','tbd','—','ไม่ระบุ','ไม่มีข้อมูล'):return None
    return R['named_book']({'bookmaker':value})

def native_binding(row,q):
    p=q.get('provider');sid=q.get('sourceMatchId')
    if row.get('provider')!=p or p not in PROVIDERS:return False
    match=re.fullmatch(('espn' if p=='ESPN' else 'scores24')+r'-football-([1-9][0-9]*)',str(row.get('id')))
    if not match or str(sid)!=match[1] or q.get('identityVerified') is not True:return False
    ids=[row.get('aId'),row.get('bId')]
    if not all(isinstance(v,str) and v.isdecimal() and int(v)>0 for v in ids) or ids[0]==ids[1]:return False
    if p=='ESPN':
        # Only an explicitly captured quote-level identity, not an inferred ID
        # from an ESPN league scoreboard URL or the current fixture state.
        binding=q.get('rowBinding')
        return isinstance(binding,dict) and set(binding)=={'id','provider','aId','bId','start'} and all(binding[k]==row.get(k) for k in binding)
    original=q.get('sourceTeamIds')
    if q.get('teamIds')!=ids or original not in (ids,ids[::-1]) or q.get('source')!=row.get('source') or not re.fullmatch(r'https://scores24\.live/en/soccer/m-[a-zA-Z0-9-]+',str(q.get('source'))):return False
    contexts=[c for c in row.get('sourceContexts',[]) or [] if isinstance(c,dict) and c.get('provider')==p and str(c.get('providerMatchId'))==str(sid)]
    return len(contexts)==1 and contexts[0].get('teamIds')==ids and contexts[0].get('sourceTeamIds')==original and contexts[0].get('source')==q.get('source')

def quote_status(row,q,now):
    if q.get('market')!='match_winner' or q.get('dailyArchiveBridge') or q.get('observationBasis')=='archive_verified_pair':
        return 'not_native_winner'
    if q.get('identityVerified') is False or q.get('conflict') or q.get('sourceConflicts') or q.get('sameBookmaker') is False:return 'disputed'
    sides=q.get('sides')
    if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(s,dict) for s in sides):return 'incomplete_1x2'
    prices=[s.get('price') for s in sides]+[q.get('draw')]
    if not all(B['valid_price'](v) for v in prices):return 'incomplete_1x2'
    books=[book(s.get('bookmaker')) for s in sides]+[book(q.get('drawBookmaker'))]
    if not books[0] or len(set(books))!=1 or q.get('sameBookmaker') is not True:return 'unnamed_or_mixed_book'
    kick=R['instant'](row.get('start'));t=R['instant'](q.get('checkedAt'))
    if not kick or not t or t>now or t>=kick:return 'invalid_clock'
    if R['historical'](q) or R['conflicting_phase'](q) or not R['observation_is_current'](q) or R['quote_stage'](q)=='inplay':return 'non_current_or_wrong_stage'
    if not native_binding(row,q):return 'native_binding_missing'
    if R['quote_stage'](q)!='prematch' or q.get('period')!='match' or q.get('observationBasis') not in ('market_polled_at','provider_snapshot_update'):
        return 'explicit_stage_or_basis_missing'
    return 'verified_fresh' if now-t<=dt.timedelta(hours=1) else 'verified_stale'

def audit(board,archive,day,now):
    gaps=D['diagnose'](board,archive,day,now)
    missing={r['matchId'] for r in gaps['missingFixtures']}
    rows={r['id']:r for r in board['matches'] if isinstance(r,dict) and r.get('id') in missing}
    archive_ids=collections.defaultdict(set)
    for q in (archive or {}).get('records',[]):
        if isinstance(q,dict) and q.get('matchId') in missing and q.get('provider') in PROVIDERS and q.get('market')=='1x2':
            archive_ids[q['provider']].add(q['matchId'])
    by={p:collections.Counter() for p in PROVIDERS}
    details=[]
    for mid,r in rows.items():
        offers=list(r.get('priceQuotes') or []) if isinstance(r.get('priceQuotes'),list) else []
        selected=r.get('priceInfo')
        if isinstance(selected,dict) and selected not in offers:offers.append(selected)
        for p in PROVIDERS:
            native=[q for q in offers if isinstance(q,dict) and q.get('provider')==p and q.get('market')=='match_winner' and not q.get('dailyArchiveBridge')]
            if mid not in archive_ids[p] and not native:continue
            c=by[p];c['fixturesWithEvidence']+=1
            c['fixturesWithArchiveRecords']+=int(mid in archive_ids[p])
            c['fixturesWithOriginalOffers']+=int(bool(native))
            reasons=collections.Counter(quote_status(r,q,now) for q in native)
            for k,n in reasons.items():c['offer_'+k]+=n
            c['fixturesWithVerifiedFreshOffer']+=int('verified_fresh' in reasons)
            details.append(dict(matchId=mid,provider=p,competition=r.get('competition'),archivePresent=mid in archive_ids[p],offerReasons=dict(reasons)))
    return dict(date=day,checkedAt=now.isoformat(),missingDailyFresh=len(missing),byProvider={p:dict(c) for p,c in by.items()},details=details,networkRequests=0,canonicalWrites=0,basis='Native fixture and original quote only; overlapping provider groups. No publication, no inference of missing stage, no validation of archive-only legacy prices.')
