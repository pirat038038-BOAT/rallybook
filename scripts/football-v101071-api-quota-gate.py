"""Conservative quota gate for approved prematch collector; never fetch or write."""
import collections
import datetime as dt
import pathlib
import runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/football-v10107-retained-market-safeguard.py'))
B=S['B'];R=S['R'];TZ=ZoneInfo('Asia/Bangkok')
MARKETS=('1x2','doubleChance','handicap','totals')
def decide(board,day,now):
    result=dict(date=day,skip=False,reason='invalid_board',eligible=0,unresolved=0,
        missing={k:0 for k in MARKETS},networkRequests=0,canonicalWrites=0)
    if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):return result
    checked=R['instant'](board.get('attemptedAt'))
    if not checked or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=1) or now.astimezone(TZ).date().isoformat()!=day:
        result['reason']='stale_or_wrong_day';return result
    if board.get('connectionStatus')!='ok' or board.get('errors') or not board['matches']:
        result['reason']='incomplete_board';return result
    rows=board['matches']
    counts=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    for r in rows:
        if not isinstance(r,dict) or not S['token'](r.get('id')) or counts[r['id']]!=1 or r.get('date')!=day or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False or B['PENDING_ESPN'](r):
            result['unresolved']+=1;continue
        if r.get('status') in ('completed','cancelled','postponed','abandoned','walkover'):continue
        kick=R['instant'](r.get('start'))
        if not kick or kick.astimezone(TZ).date().isoformat()!=day or not all(S['token'](r.get(k)) for k in ('provider','a','b','aId','bId')) or r['a']==r['b'] or r['aId']==r['bId']:
            result['unresolved']+=1;continue
        if r.get('status')=='live' and dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4):continue
        if r.get('status')!='scheduled' or kick<=now:
            result['unresolved']+=1;continue
        result['eligible']+=1
        q=r.get('priceInfo') or {};t=B['complete_existing'](r,'football',now)
        binding=q.get('rowBinding')
        if not (t and now-t<=dt.timedelta(hours=1) and q.get('identityVerified') is True and q.get('sameBookmaker') is True and not q.get('sourceConflicts') and q.get('stage')=='prematch' and q.get('period')=='match' and isinstance(binding,dict) and set(binding) in ({'id','aId','bId','start'},{'id','provider','aId','bId','start'}) and all(binding[k]==r.get(k) for k in binding)):
            result['missing']['1x2']+=1
        for market,(field,_) in S['FIELDS'].items():
            quote=r.get(field);stamp=R['instant'](quote.get('checkedAt')) if isinstance(quote,dict) else None
            if not (S['valid'](r,quote,market,now) and stamp and now-stamp<=dt.timedelta(hours=1)):
                result['missing'][market]+=1
    if result['unresolved']:result['reason']='unresolved_fixtures'
    elif not result['eligible']:result['reason']='no_confirmed_future_fixtures'
    elif any(result['missing'].values()):result['reason']='daily_market_gaps'
    else:result.update(skip=True,reason='all_existing_daily_markets_verified_fresh')
    return result
def for_date(dist,now):
    day=now.astimezone(TZ).date().isoformat()
    try:return decide(B['read'](dist/'sports-daily/football'/(day+'.json.gz')),day,now)
    except Exception:return dict(date=day,skip=False,reason='gate_unavailable',networkRequests=0,canonicalWrites=0)
