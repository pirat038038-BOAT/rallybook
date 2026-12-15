"""Audit actual recorded odds supplier attribution, separately from fixture provider.
No inferred cross-provider joins or modification of quotes.
"""
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
O=runpy.run_path(str(ROOT/'scripts/football-v11-league-odds-audit.py'))
V=O['V'];A=O['A'];R=V['R']

def attribution(row,field,state,now):
    q=A['obj'](row.get('priceInfo' if field=='1X2' else field))
    if state in ('missing','invalid'):return state,None
    supplier=q.get('provider')
    if not isinstance(supplier,str) or not supplier.strip() or supplier.strip().lower() in ('unknown','none','null'):
        return 'supplier_missing',None
    binding=q.get('rowBinding' if field=='1X2' else 'dailyBinding')
    if not isinstance(binding,dict) or not all(R['native_id'](row.get(k)) and binding.get(k)==row.get(k) for k in ('id','provider','aId','bId')) or not row.get('start') or binding.get('start')!=row['start']:
        return 'binding_unverified',None
    at=A['stamp'](q.get('checkedAt'))
    quoted=A['stamp'](q.get('quotedAt')) if q.get('quotedAt') is not None else at
    if not at or not quoted or not quoted<=at<=now or not R['trusted_source'](q.get('source')):
        return 'source_or_timestamp_unverified',None
    if field=='1X2':
        sides=A['seq'](q.get('sides'));prices=A['seq'](row.get('prices'));book=q.get('drawBookmaker')
        if q.get('market')!='match_winner' or q.get('sameBookmaker') is not True or not A['text'](book) or len(sides)!=2 or len(prices)!=2 or any(A['obj'](s).get('bookmaker')!=book or A['obj'](s).get('price')!=p for s,p in zip(sides,prices)):
            return 'bookmaker_unverified',None
    return ('attributed_fresh' if state=='fresh' else 'attributed_stored_not_fresh'),supplier.strip()

def audit(boards,now):
    counts={f:collections.Counter() for f in O['FIELDS']}
    suppliers=collections.defaultdict(collections.Counter)
    leagues=collections.defaultdict(collections.Counter)
    eligible=0
    for entries in R['index'](boards).values():
        if len(entries)!=1:continue
        day,r=entries[0]
        if r.get('status') not in ('scheduled','live') or r.get('sourceConflicts') or r.get('supplemental') or r.get('date')!=day:continue
        eligible+=1
        for f,state in O['classify'](r,now).items():
            verdict,supplier=attribution(r,f,state,now)
            counts[f][verdict]+=1
            leagues[(day,str(r.get('country') or 'unknown'),str(r.get('competition') or 'unknown'),str(r.get('gender') or 'unknown'),f)][verdict]+=1
            if supplier:suppliers[(supplier,f)][verdict]+=1
    return {'checkedAt':now.isoformat(),'scope':'Stored quotes with explicit supplier, source, timestamp and ordered fixture binding; reported supplier is not independently verified. Denominator is eligible unique active fixtures, not supplier market coverage or live API availability.','eligibleFixtures':eligible,'markets':{f:{'counts':dict(c),'attributedFreshPct':round(100*c['attributed_fresh']/eligible,2) if eligible else None,'targetPct':90} for f,c in counts.items()},'supplierObservations':[{'supplier':p,'market':f,**dict(c)} for (p,f),c in sorted(suppliers.items())],'leagueMarkets':[dict(zip(('date','country','competition','gender','market'),k),counts=dict(c)) for k,c in sorted(leagues.items())],'canonicalWrites':0,'networkRequests':0}

def test():
    now=dt.datetime(2026,12,15,8,tzinfo=dt.timezone.utc)
    row={'id':'M','provider':'Fixture','aId':'1','bId':'2','start':'2026-12-15T09:00:00Z'}
    q={'provider':'OddsSource','source':'https://example.org/market','checkedAt':'2026-12-15T07:50:00Z','dailyBinding':dict(row)}
    row['doubleChanceQuote']=q
    assert attribution(row,'doubleChanceQuote','fresh',now)==('attributed_fresh','OddsSource')
    assert attribution(row,'doubleChanceQuote','stored_not_fresh',now)==('attributed_stored_not_fresh','OddsSource')
    assert attribution(row,'doubleChanceQuote','missing',now)==('missing',None)
    q['dailyBinding']['bId']='3'
    assert attribution(row,'doubleChanceQuote','fresh',now)==('binding_unverified',None)

if __name__=='__main__':
    test()
    now=dt.datetime.now(dt.timezone.utc)
    days=[(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat() for i in range(3)]
    capture=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))['capture']
    out=audit(capture(days,ROOT),now)
    assert all(sum(m['counts'].values())==out['eligibleFixtures'] for m in out['markets'].values())
    pathlib.Path('football-odds-supplier-coverage.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Odds supplier coverage:',out['eligibleFixtures'],out['markets'])
