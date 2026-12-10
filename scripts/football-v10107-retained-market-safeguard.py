"""Protect verified existing daily markets; never create a new observation."""
import collections
import datetime as dt
import math
import pathlib
import runpy
B=runpy.run_path(str(pathlib.Path(__file__).with_name('bridge-daily-odds.py')))
R=B['R']
FIELDS=B['FOOTBALL_MARKETS']
def token(v):
    return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('0','-1','none','null','undefined','unknown','tbd','n/a','-')
def valid(row,q,market,now):
    if not isinstance(q,dict) or q.get('identityVerified') is not True or q.get('provider')!='MoviOdds' or (q.get('source'),q.get('observationBasis'))!=B['FOOTBALL_QUOTE_SOURCES']['MoviOdds'] or q.get('sourceIdentityBasis')!='unique_exact_league_team_kickoff' or type(q.get('sourceReversed')) is not bool or q.get('conflict') or q.get('sourceConflicts'):return False
    if row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False or B['PENDING_ESPN'](row):return False
    binding=q.get('dailyBinding');keys={'id','provider','aId','bId','start'}
    if not isinstance(binding,dict) or set(binding)!=keys or any(not token(row.get(k)) or binding[k]!=row[k] for k in keys) or row['aId']==row['bId']:return False
    if not all(token(q.get(k)) for k in ('sourceMatchId','sourceMarketGroupId')) or not R['named_book'](q):return False
    req=set(FIELDS[market][1]);prices=q.get('prices');ids=q.get('sourceSelectionIds')
    if not isinstance(prices,dict) or set(prices)!=req or not all(B['valid_price'](v) for v in prices.values()) or not isinstance(ids,dict) or set(ids)!=req or not all(token(v) for v in ids.values()) or len(set(ids.values()))!=len(req):return False
    line=q.get('line')
    if market=='doubleChance':
        if line not in (None,''):return False
    elif type(line) not in (float,int) or not math.isfinite(line) or abs(line)>100 or line*4!=round(line*4):return False
    elif market=='handicap' and q.get('sourceMarketName')!='asian handicap':return False
    elif market=='totals' and (line<0 or q.get('sourceMarketName') not in ('alternative total goals','goals over/under','goal line','alternative goal line','match goals')):return False
    t=R['instant'](q.get('checkedAt'));kick=R['instant'](row.get('start'))
    if not t or not kick or t>now:return False
    if row.get('status')=='scheduled':return q.get('stage')=='prematch' and q.get('period')=='match' and t<now+dt.timedelta(microseconds=1) and t<kick and kick>now and now-t<=dt.timedelta(hours=24)
    if row.get('status')=='live':return q.get('stage')=='inplay' and q.get('period')=='match-inplay' and kick<=t<=now and now-kick<=dt.timedelta(hours=4) and now-t<=dt.timedelta(hours=1)
    return False
def contradicts(q,legs,market):
    t=R['instant'](q['checkedAt']);book=R['named_book'](q)
    for r in legs:
        if r.get('provider')!=q['provider'] or R['instant'](r.get('checkedAt'))!=t or R['named_book'](r)!=book:continue
        if market!='doubleChance' and r.get('line')!=q['line']:continue
        if r.get('selection') not in q['prices']:continue
        k=r['selection']
        if (r.get('a'),r.get('b'))!=r['_expectedNames'] or str(r.get('sourceMatchId'))!=q['sourceMatchId'] or r.get('period')!=q['period'] or R['quote_stage'](r)!=q['stage'] or r.get('price')!=q['prices'][k] or r.get('identityVerified') is False or r.get('conflict') or r.get('sourceConflicts') or r.get('sourceMarketGroupId') not in (None,'',q['sourceMarketGroupId']) or r.get('sourceSelectionId') not in (None,'',q['sourceSelectionIds'][k]) or ('dailyBinding' in r and r['dailyBinding']!=q['dailyBinding']) or ('sourceReversed' in r and r['sourceReversed']!=q['sourceReversed']):return True
    return False
def protect(rows,records,prior,now):
    """Before strict projection, retain bounded prior evidence only on absence,
    older observations or an identical observation stripped of proof.
    Do not override a same-clock different or newer observation."""
    counts=collections.Counter(r.get('id') for r in rows)
    index=collections.defaultdict(list)
    for q in records:
        if isinstance(q,dict) and q.get('market') in FIELDS:index[(q.get('matchId'),q['market'])].append(q)
    stats={market:dict(restoredMissing=0,retainedNewer=0,retainedEvidence=0,blockedConflict=0) for market in FIELDS}
    for row in rows:
        mid=row.get('id')
        if counts[mid]!=1:continue
        for market,(field,_) in FIELDS.items():
            old=prior.get(mid,{}).get(field)
            if not valid(row,old,market,now):continue
            current=row.get(field)
            if current==old:continue
            t=R['instant'](old['checkedAt'])
            ct=R['instant'](current.get('checkedAt')) if isinstance(current,dict) else None
            if current is not None and not ct:continue
            if ct and ct>t:continue
            same=bool(ct==t and all(current.get(k)==old.get(k) for k in ('prices','bookmaker','provider','sourceMatchId','period','stage','line')))
            if ct==t and not same:
                stats[market]['blockedConflict']+=1;continue
            legs=[{**q,'_expectedNames':(row.get('a'),row.get('b'))} for q in index[(mid,market)]]
            if contradicts(old,legs,market):
                stats[market]['blockedConflict']+=1;continue
            row[field]=old
            stats[market]['restoredMissing' if current is None else 'retainedEvidence' if same else 'retainedNewer']+=1
    return stats
