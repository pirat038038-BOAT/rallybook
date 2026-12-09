"""Compare incremental football odds coverage across providers using bound, active, complete sets."""
import argparse,datetime as dt,gzip,json,pathlib,runpy,math
from collections import Counter,defaultdict
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
R=runpy.run_path(str(ROOT/'scripts/report-odds-freshness.py'))
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
MARKETS=('1x2','doubleChance','explicitAsianHandicap','totals','oddEven','correctScore')
def compare(rows,records,day,now):
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    fixtures={}
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'].strip() or ids[r['id']]!=1 or r.get('date')!=day or r.get('supplemental') or r.get('sourceConflicts') or M['PENDING_ESPN'](r) or r.get('kickoffConfirmed') is False:continue
        kick=R['instant'](r.get('start'))
        if not kick or kick.astimezone(TZ).date().isoformat()!=day or not all(isinstance(r.get(k),str) and r[k].strip() for k in ('a','b')) or r['a']==r['b']:continue
        stage='prematch' if r.get('status')=='scheduled' and kick>now else 'inplay' if r.get('status')=='live' and dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4) else None
        if stage:fixtures[r['id']]=(r,kick,stage)
    groups=defaultdict(list);excluded=Counter()
    for q in records:
        if not isinstance(q,dict) or not isinstance(q.get('matchId'),str) or q['matchId'] not in fixtures:excluded['outside_active_scope']+=1;continue
        r,kick,stage=fixtures[q['matchId']]
        t=R['instant'](q.get('checkedAt'));provider=q.get('provider');price=q.get('price')
        if (q.get('a'),q.get('b'))!=(r['a'],r['b']) or q.get('identityVerified') is False or not isinstance(provider,str) or not provider.strip() or not R['named_book'](q) or not t or t>now or type(price) not in (int,float) or not 1<price<100000:
            excluded['invalid_identity_or_observation']+=1;continue
        if R['historical'](q) or not R['observation_is_current'](q) or R['conflicting_phase'](q) or R['quote_stage'](q)!=stage or q.get('period')!=('match' if stage=='prematch' else 'match-inplay') or (stage=='prematch' and t>=kick) or (stage=='inplay' and t<kick):
            excluded['wrong_stage_or_clock']+=1;continue
        market=q.get('market')
        if market=='handicap':
            if q.get('sourceMarketName')!='asian handicap':excluded['unconfirmed_asian_market']+=1;continue
            market='explicitAsianHandicap'
        if market not in MARKETS:excluded['other_market']+=1;continue
        if not isinstance(q.get('source'),str) or not q['source'].startswith('https://') or not R['valid_id'](q.get('sourceMatchId')):excluded['missing_source_binding']+=1;continue
        # Normalize only the documented archived A/B 1X2 aliases.
        if market=='1x2':q={**q,'selection':{'1':'A','2':'B'}.get(q.get('selection'),q.get('selection'))}
        groups[(provider,market)].append((q,t))
    stored=defaultdict(dict);fresh=defaultdict(dict)
    for (provider,market),values in groups.items():
        def covered(v):
            if market=='correctScore':return {q['matchId'] for q,t in v if isinstance(q.get('selection'),str) and q['selection'].strip()}
            k='handicap' if market=='explicitAsianHandicap' else market
            g=R['complete_groups'](v,k) or {}
            required=R['REQUIRED_SELECTIONS'][k]
            return {key[0] for key,sides in g.items() if required<=sides.keys() and all(len(p)==1 for p in sides.values())}
        stored[market][provider]=covered(values)
        fresh[market][provider]=covered([(q,t) for q,t in values if now-t<=dt.timedelta(hours=1)])
    out={}
    for market in MARKETS:
        sr=stored[market];fr=fresh[market]
        union=set().union(*sr.values());recent=set().union(*fr.values())
        counts=Counter(mid for v in sr.values() for mid in v);fc=Counter(mid for v in fr.values() for mid in v)
        out[market]={'activeEligible':len(fixtures),'unionRecorded':len(union),'unionFresh':len(recent),'uncoveredRecorded':len(fixtures)-len(union),'uncoveredFresh':len(fixtures)-len(recent),'measurement':'presence_only' if market=='correctScore' else 'complete_named_bookmaker_set','providers':{p:{'recorded':len(sr[p]),'fresh':len(fr[p]),'exclusiveRecorded':sum(counts[mid]==1 for mid in sr[p]),'exclusiveFresh':sum(fc[mid]==1 for mid in fr[p])} for p in sorted(sr)}}
    return {'date':day,'checkedAt':now.isoformat(),'inputRows':len(rows),'activeEligible':len(fixtures),'markets':out,'excludedRecords':dict(excluded),'networkRequests':0,'basis':'Active canonical fixtures; exact ordered names, named bookmaker and source identity; complete comparable current-stage sets, except Correct Score presence. Exclusivity is measured only among retained providers, not a provider guarantee or a recommendation to buy API access.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date',required=True);a=p.parse_args();day=dt.date.fromisoformat(a.date).isoformat()
    def read(p):return json.loads(gzip.decompress(p.read_bytes()))
    board=read(ROOT/'dist/sports-daily/football'/(day+'.json.gz'));history=read(ROOT/'dist/odds-history/football'/(day+'.json.gz'))
    if any(d.get('date')!=day or d.get('sport')!='football' for d in (board,history)):raise ValueError('document identity mismatch')
    print(json.dumps(compare(board['matches'],history['records'],day,dt.datetime.now(TZ)),ensure_ascii=False))
if __name__=='__main__':main()
