"""Offline gap diagnosis for scheduled canonical football 1X2; not provider availability."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
R=B['R']
REQ={'A','X','B'}

def diagnose(board,archive,day,now):
    if board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):
        raise ValueError('wrong football board')
    if archive is not None and (archive.get('sport')!='football' or archive.get('date')!=day or not isinstance(archive.get('records'),list)):
        raise ValueError('wrong football odds archive')
    rows=board['matches'];ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict))
    eligible={}
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip() or ids[r['id']]!=1 or r.get('date')!=day or r.get('status')!='scheduled' or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False or B['PENDING_ESPN'](r):continue
        kick=R['instant'](r.get('start'))
        if not kick or kick<=now or not all(isinstance(r.get(k),str) and r[k].strip() for k in ('a','b')) or r['a']==r['b']:continue
        eligible[r['id']]=(r,kick)
    groups=collections.defaultdict(dict);observed=collections.defaultdict(set)
    exclusions=collections.Counter()
    for q in (archive['records'] if archive is not None else []):
        if not isinstance(q,dict) or not isinstance(q.get('matchId'),str) or q['matchId'] not in eligible or q.get('market')!='1x2':continue
        mid=q['matchId'];r,kick=eligible[mid];p=q.get('provider')
        if not isinstance(p,str) or not p.strip():exclusions['unknown_provider']+=1;continue
        observed[mid].add(p)
        t=R['instant'](q.get('checkedAt'));book=R['named_book'](q)
        if p in B['NATIVE_FOOTBALL_PROVIDERS']:
            if not B['native_football_leg'](r,q,now):
                exclusions['native_binding_or_freshness']+=1;continue
            key=(p,book,t,q.get('phase'),q.get('stage'),str(q['sourceMatchId']))
            groups[mid].setdefault(key,{}).setdefault(q['selection'],set()).add(q['price'])
            continue
        if p not in B['FOOTBALL_QUOTE_SOURCES']:
            exclusions['provider_not_in_bridge']+=1;continue
        if (q.get('a'),q.get('b'))!=(r['a'],r['b']) or q.get('identityVerified') is False or not R['valid_id'](q.get('sourceMatchId')) or p=='API-Football' and not str(q.get('sourceMatchId')).isdecimal():
            exclusions['identity_or_orientation']+=1;continue
        if (q.get('source'),q.get('observationBasis'))!=B['FOOTBALL_QUOTE_SOURCES'][p] or q.get('phase')!='source_display' or q.get('stage') not in (None,'','prematch') or R['historical'](q) or not R['observation_is_current'](q) or R['conflicting_phase'](q) or R['quote_stage'](q)=='inplay':
            exclusions['source_or_stage']+=1;continue
        if not t or t>now or t>=kick:
            exclusions['invalid_clock']+=1;continue
        if not book or q.get('period')!='match' or q.get('unit')!='winner' or q.get('line') not in (None,'') or q.get('selection') not in REQ or not B['valid_price'](q.get('price')):
            exclusions['invalid_market_leg']+=1;continue
        key=(p,book,t,q.get('phase'),q.get('stage'),str(q['sourceMatchId']))
        groups[mid].setdefault(key,{}).setdefault(q['selection'],set()).add(q['price'])
    overall=collections.Counter();scopes=collections.defaultdict(collections.Counter);providers=collections.defaultdict(collections.Counter);details=[]
    for mid,(r,kick) in eligible.items():
        complete=[k for k,v in groups[mid].items() if set(v)==REQ and all(len(prices)==1 for prices in v.values())]
        fresh={k[0] for k in complete if now-k[2]<=dt.timedelta(hours=1)}
        stored={k[0] for k in complete}
        t=B['complete_existing'](r,'football',now)
        daily=bool(t and now-t<=dt.timedelta(hours=1))
        if daily:reason='daily_fresh'
        elif archive is None:reason='archive_missing'
        elif fresh:reason='fresh_archive_not_on_daily'
        elif stored:reason='complete_archive_stale'
        elif groups[mid]:reason='partial_or_conflicting_sets'
        elif observed[mid]:reason='archive_records_rejected'
        else:reason='no_archive_1x2_records'
        scope=tuple(str(r.get(k) or 'unknown') for k in ('country','competition','gender','provider'))
        for c in (overall,scopes[scope]):
            c['eligible']+=1;c[reason]+=1
            if not daily:c['missingDailyFresh']+=1
        for p in observed[mid]|stored|fresh:
            c=providers[p];c['observedFixtures']+=int(p in observed[mid]);c['completeFixtures']+=int(p in stored);c['freshFixtures']+=int(p in fresh);c['freshExclusiveFixtures']+=int(fresh=={p})
        if not daily:details.append(dict(matchId=mid,country=scope[0],competition=scope[1],gender=scope[2],fixtureProvider=scope[3],reason=reason,observedQuoteProviders=sorted(observed[mid]),completeQuoteProviders=sorted(stored),freshQuoteProviders=sorted(fresh)))
    names=('daily_fresh','archive_missing','fresh_archive_not_on_daily','complete_archive_stale','partial_or_conflicting_sets','archive_records_rejected','no_archive_1x2_records')
    def counts(c):
        n=c['eligible'];m=c['missingDailyFresh'];out={k:c[k] for k in names}
        if sum(out.values())!=n or n-out['daily_fresh']!=m:raise ValueError('unreconciled gap partition')
        return dict(eligible=n,missingDailyFresh=m,dailyFreshPct=round(100*out['daily_fresh']/n,2) if n else None,reasons=out)
    return dict(date=day,checkedAt=now.isoformat(),archiveAvailable=archive is not None,inputRows=len(rows),overall=counts(overall),
        byScope=sorted([dict(country=k[0],competition=k[1],gender=k[2],fixtureProvider=k[3],**counts(c)) for k,c in scopes.items()],key=lambda x:(-x['missingDailyFresh'],x['country'],x['competition'],x['gender'],x['fixtureProvider'])),
        byQuoteProvider={p:dict(c) for p,c in sorted(providers.items())},excludedQuoteLegs=dict(exclusions),
        missingFixtures=sorted(details,key=lambda x:x['matchId']),networkRequests=0,canonicalWrites=0,
        basis='Retained scheduled fixtures only; daily fresh uses existing bridge validation, archive diagnostics use complete exact named-book sets. No claim that a missing provider record means upstream has no price. Provider counts overlap; archive-fresh gap is a review candidate, not automatic recovery.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date',required=True);a=p.parse_args()
    day=dt.date.fromisoformat(a.date).isoformat()
    board=B['read'](ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    archive=B['read'](ROOT/'dist/odds-history/football'/(day+'.json.gz'))
    if board is None:raise ValueError('missing board')
    print(json.dumps(diagnose(board,archive,day,dt.datetime.now(dt.timezone.utc)),ensure_ascii=False))
if __name__=='__main__':main()
