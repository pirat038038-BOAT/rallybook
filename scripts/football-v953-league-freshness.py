"""Measure retained daily football fixture and market freshness by exact league scope."""
import argparse,datetime as dt,gzip,json,pathlib,runpy,math
from collections import Counter,defaultdict
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
A=runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
MARKETS=('1x2','doubleChance','handicap','totals')
def monitor(rows,records,day,now):
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and A['text'](r.get('id')))
    groups=defaultdict(list);excluded=0
    for r in rows:
        if not isinstance(r,dict) or not A['text'](r.get('id')) or ids[r['id']]!=1 or r.get('date')!=day or r.get('supplemental') or r.get('sourceConflicts') or M['PENDING_ESPN'](r):
            excluded+=1;continue
        # Raw country/league/sex are separate; do not combine unknown or
        # differently labelled leagues into an inferred common competition.
        key=tuple(r.get(k) if A['text'](r.get(k)) else 'unknown' for k in ('country','competition','gender'))
        groups[key].append(r)
    by_id={r['id']:r for rs in groups.values() for r in rs};quotes=defaultdict(list)
    for q in records:
        if not isinstance(q,dict) or not isinstance(q.get('matchId'),str):continue
        r=by_id.get(q['matchId'])
        if r and (q.get('a'),q.get('b'))==(r.get('a'),r.get('b')) and q.get('identityVerified') is not False:
            quotes[r['id']].append(q)
    out=[]
    for (country,league,gender),rs in groups.items():
        fresh=0;missing=0;stale=0;providers=defaultdict(Counter)
        for r in rs:
            p=r.get('provider') if A['text'](r.get('provider')) else 'unknown'
            t=A['stamp'](r.get('checkedAt'))
            state='missingOrFuture' if not t or t>now else 'fresh' if now-t<=dt.timedelta(hours=1) else 'stale'
            providers[p][state]+=1
            if state=='fresh':fresh+=1
            elif state=='stale':stale+=1
            else:missing+=1
        active=[r for r in rs if r.get('status') in ('scheduled','live') and (t:=A['stamp'](r.get('start'))) and r.get('kickoffConfirmed') is not False and ((r['status']=='scheduled' and t>now) or (r['status']=='live' and t<=now))]
        active_ids={r['id'] for r in active}
        eligible=[]
        for r in active:
            for q in quotes[r['id']]:
                # Only scope-consistent recent source observations, not
                # opening/closing or old price changes masquerading as polls.
                stage='prematch' if r['status']=='scheduled' else 'inplay'
                if q.get('stage')!=stage or q.get('period')!=('match' if stage=='prematch' else 'match-inplay') or q.get('phase')!=('source_display' if stage=='prematch' else 'live') or q.get('observationBasis') not in ('market_polled_at','provider_snapshot_update'):continue
                t=A['stamp'](q.get('checkedAt'));kick=A['stamp'](r['start'])
                if not t or t>now or (stage=='prematch' and t>=kick) or (stage=='inplay' and t<kick):continue
                eligible.append(q)
        covered=M['complete_market_ids'](eligible,active_ids)
        recent=M['complete_market_ids']([q for q in eligible if now-A['stamp'](q['checkedAt'])<=dt.timedelta(hours=1)],active_ids)
        markets={k:{'activeEligible':len(active),'recorded':len(covered.get(k,set())),'fresh':len(recent.get(k,set()))} for k in MARKETS}
        # Explicit Asian Handicap only, not generic handicaps.
        asian=[q for q in eligible if q.get('market')=='handicap' and q.get('sourceMarketName')=='asian handicap']
        aa=M['complete_market_ids'](asian,active_ids);af=M['complete_market_ids']([q for q in asian if now-A['stamp'](q['checkedAt'])<=dt.timedelta(hours=1)],active_ids)
        markets['explicitAsianHandicap']={'activeEligible':len(active),'recorded':len(aa.get('handicap',set())),'fresh':len(af.get('handicap',set()))}
        out.append({'country':country,'league':league,'gender':gender,'fixtures':len(rs),'sourceFresh':fresh,'sourceStale':stale,'sourceMissingOrFuture':missing,'fixtureProviders':dict(providers),'activeEligible':len(active),'markets':markets})
    out.sort(key=lambda x:(-x['activeEligible'],-x['sourceStale'],x['country'],x['league'],x['gender']))
    return {'date':day,'checkedAt':now.isoformat(),'inputRows':len(rows),'excludedRows':excluded,'canonicalRows':sum(x['fixtures'] for x in out),'leagueScopes':len(out),'activeEligible':sum(x['activeEligible'] for x in out),'sourceFresh':sum(x['sourceFresh'] for x in out),'sourceStale':sum(x['sourceStale'] for x in out),'sourceMissingOrFuture':sum(x['sourceMissingOrFuture'] for x in out),'leagues':out,'networkRequests':0,'basis':'Exact retained league scopes. Active scheduled future or live started fixtures only. Complete same-bookmaker recorded observations and age <=1h separately; no provider outage or executable quote claim.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date',required=True);p.add_argument('--summary',action='store_true');a=p.parse_args()
    day=dt.date.fromisoformat(a.date).isoformat()
    def read(p):return json.loads(gzip.decompress(p.read_bytes()))
    board=read(ROOT/'dist/sports-daily/football'/(day+'.json.gz'));odds=read(ROOT/'dist/odds-history/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day or odds.get('sport')!='football' or odds.get('date')!=day:raise ValueError('document identity mismatch')
    r=monitor(board['matches'],odds['records'],day,dt.datetime.now(TZ))
    if a.summary:
        r['topActiveScopes']=r.pop('leagues')[:10]
    print(json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
