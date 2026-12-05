"""Replay retained source fixtures with the current matching rules; no API calls or writes."""
import pathlib,runpy,json,argparse,subprocess,copy,re,hashlib
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'));I=B['I'];M=B['M'];P=B['P']
def baseline_resolver(ref):
    if not re.fullmatch(r'[0-9a-f]{40}',ref):raise ValueError('baseline must be an exact commit SHA')
    path='scripts/api-sports-extra-import.py'
    code=subprocess.check_output(['git','show',ref+':'+path],cwd=ROOT,text=True)
    env={'__file__':str(ROOT/path),'__name__':'basketball_replay_baseline'}
    exec(compile(code,str(ROOT/path),'exec'),env)
    return env['resolve_games']
def fingerprint(rows):
    # Stable across JSON key ordering, intentionally sensitive to row order
    # and content. Not a freshness or completeness guarantee.
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()

def replay(day,baseline=None):
    d=ROOT/'dist'
    src,ss=P['read_input'](M['read'],d/'basketball-api'/(day+'.json.gz'),day,'matches')
    can,cs=P['read_input'](M['read'],d/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    if ss!='ok' or cs!='ok' or src.get('provider')!='API-Basketball' or src.get('sourceOnly') is not True:return {'date':day,'sourceStatus':ss,'canonicalStatus':cs}
    source=[]
    for r in src['matches']:
        source.append({'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']})
    _,links,reasons=I['resolve_games'](copy.deepcopy(source),copy.deepcopy(can['matches']),'basketball')
    prior={r['sourceMatchId']:r['canonicalId'] for r in src['matches'] if r.get('canonicalId')}
    new={sid:r['id'] for sid,r in links.items()}
    result={'date':day,'sourceRows':len(source),'canonicalRows':len(can['matches']),'previousSnapshotMatched':len(prior),'replayedMatched':len(new),'added':len(new.keys()-prior.keys()),'lost':len(prior.keys()-new.keys()),'changed':sum(new[sid]!=prior[sid] for sid in prior.keys()&new.keys()),'modes':dict(Counter(r['_movioddsMappingMode'] for r in links.values())),'newSourceIds':sorted(new.keys()-prior.keys())}
    # A code regression compares identical inputs; different snapshot
    # contents across runs are data drift, not automatically a regression.
    result['inputEvidence']={'sourceSha256':fingerprint(src['matches']),'canonicalSha256':fingerprint(can['matches']),'normalizedSourceSha256':fingerprint(source),'sourceCheckedAt':src.get('checkedAt'),'canonicalCheckedAt':can.get('checkedAt'),'sourceLifecycle':dict(Counter(str(r.get('status') or 'unknown') for r in source)),'canonicalLifecycle':dict(Counter(str(r.get('status') or 'unknown') for r in can['matches']))}
    by_id={r['sourceMatchId']:r for r in src['matches']}
    canonical_by_id={}
    for row in can['matches']:canonical_by_id.setdefault(row.get('id'),[]).append(row)
    def loss_evidence(sid,target):
        r=by_id[sid];candidates=canonical_by_id.get(target,[])
        return {'sourceId':sid,'priorCanonicalId':target,'sourceStatus':r.get('sourceStatus'),'sourceScore':r.get('score'),'sourceStart':r.get('start'),'resolverReason':reasons.get(sid) or 'no_explicit_resolver_reason','canonicalCount':len(candidates),'canonicalCandidates':[{k:c.get(k) for k in ('id','status','score','start','competition','gender','sourceConflicts')} for c in candidates[:3]]}
    result['snapshotLossEvidence']=[loss_evidence(sid,prior[sid]) for sid in sorted(prior.keys()-new.keys())[:50]]
    # Separate coverage by lifecycle; a live-state mismatch must not
    # be hidden by a high scheduled-fixture match rate.
    result['coverageByLifecycle']=coverage_breakdown(source,new,lambda row:str(row.get('status') or 'unknown'))
    result['coverageByGroup']=coverage_breakdown(source,new,lambda row:{'116':'NCAA Men','423':'NCAA Women'}.get(row.get('leagueId'),'International'))
    result['coverageByCountry']=coverage_breakdown(source,new,lambda row:row.get('country') or 'unknown')
    # Independently measure archived market completeness on eligible
    # canonical schedules, not on the fixture-identity coverage denominator.
    odds,os=P['read_input'](M['read'],d/'odds-history'/'basketball'/(day+'.json.gz'),day,'records')
    cutoff=P['instant'](src.get('checkedAt'))
    result['archivedMarketCoverage']={'reviewOnly':True,'inputStatus':os,'cutoff':src.get('checkedAt'),'basis':'retained_canonical_schedules_at_source_cutoff'}
    if os=='ok' and cutoff:
        result['archivedMarketCoverage'].update(archive_coverage(can['matches'],odds['records'],day,cutoff,new))
    elif not cutoff:result['archivedMarketCoverage']['cutoffStatus']='unavailable'
    result['sourceResultCoverage']=source_result_coverage(src['matches'])
    scopes={}
    for r in source:
        key=(r.get('country') or 'unknown',r.get('leagueId') or '',r.get('league') or 'unknown')
        entry=scopes.setdefault(key,{'source':0,'matched':0})
        entry['source']+=1;entry['matched']+=int(r['id'] in new)
    result['unmatchedScopes']=[{'country':k[0],'leagueId':k[1],'league':k[2],**v,'unmatched':v['source']-v['matched']} for k,v in sorted(scopes.items(),key=lambda item:(-(item[1]['source']-item[1]['matched']),item[0])) if v['source']>v['matched']][:20]
    if baseline:
        _,old_links,_=baseline(copy.deepcopy(source),copy.deepcopy(can['matches']),'basketball')
        old={sid:(r['id'],r.get('_movioddsReversed')) for sid,r in old_links.items()}
        current={sid:(r['id'],r.get('_movioddsReversed')) for sid,r in links.items()}
        lost=sorted(old.keys()-current.keys());changed=sorted(sid for sid in old.keys()&current.keys() if old[sid]!=current[sid])
        result['controlledComparison']={'before':len(old),'after':len(current),'added':len(current.keys()-old.keys()),'lost':len(lost),'changedIdentityOrOrientation':len(changed),'lostSourceIds':lost,'changedSourceIds':changed}
        result['controlledComparison']['addedSourceIds']=sorted(current.keys()-old.keys())
        result['controlledComparison']['lostEvidence']=[loss_evidence(sid,old[sid][0]) for sid in lost[:50]]
        result['controlledComparison']['changedEvidence']=[{'sourceId':sid,'beforeCanonicalId':old[sid][0],'afterCanonicalId':current[sid][0],'beforeReversed':old[sid][1],'afterReversed':current[sid][1]} for sid in changed[:50]]

    return result
def coverage_breakdown(source,links,group):
    totals={}
    for row in source:
        k=group(row)
        e=totals.setdefault(k,{'source':0,'matched':0})
        e['source']+=1;e['matched']+=int(row['id'] in links)
    return {k:{**e,'unmatched':e['source']-e['matched'],'coveragePct':round(100*e['matched']/e['source'],2)} for k,e in sorted(totals.items())}

def source_result_coverage(rows):
    """Count retained provider fields, not official result verification.
    NCAA provider period slots may encode halves; never label these as
    verified regulation quarter scores.
    """
    totals={}
    for r in rows:
        if r.get('sourceStatus') not in ('FT','AOT'):continue
        group={'116':'NCAA Men','423':'NCAA Women'}.get(r.get('leagueId'),'International')
        e=totals.setdefault(group,{'finalStatusRows':0,'validFinalTotal':0,'providerReportedTotal':0,'derivedPeriodTotal':0,'consistentProviderPeriods':0,'verifiedHalfFields':0})
        e['finalStatusRows']+=1
        total=r.get('score')
        if r.get('status')!='completed' or not isinstance(total,list) or len(total)!=2 or not all(type(v) is int and 0<=v<10000 for v in total) or total[0]==total[1]:continue
        basis=r.get('scoreBasis')
        if basis not in ('provider_reported','complete_period_sum'):continue
        halves=B['G']['half_scores'](r['sourceStatus'],total,r.get('periodScores'))
        if basis=='complete_period_sum' and halves is None:continue
        e['validFinalTotal']+=1
        e['providerReportedTotal']+=int(basis=='provider_reported')
        e['derivedPeriodTotal']+=int(basis=='complete_period_sum')
        if halves is not None:
            e['consistentProviderPeriods']+=1
            e['verifiedHalfFields']+=int(r.get('halfScoreBasis')=='verified_quarter_sum' and r.get('halfScores')==halves)
    return {group:{**counts,'coveragePct':{k:round(100*v/counts['finalStatusRows'],2) for k,v in counts.items() if k!='finalStatusRows'}} for group,counts in sorted(totals.items())}

def archive_coverage(rows,records,day,cutoff,links):
    """Read-only complete paired market evidence using the existing validator.
    A source timestamp is an audit cutoff, not evidence of the current time
    or a historical reconstruction of the canonical board.
    """
    graded=P['grades'](rows,records,day,cutoff)
    targets=set(links.values())
    matched={mid:v for mid,v in graded.items() if mid in targets}
    def summarize(group):
        n=len(group)
        return {'eligibleFixtures':n,'markets':{market:{**counts,'complete':counts['fresh']+counts['stale'],'completePct':round(100*(counts['fresh']+counts['stale'])/n,2) if n else None,'freshPct':round(100*counts['fresh']/n,2) if n else None} for market,counts in P['summarize'](group).items()}}
    return {'archiveRecords':len(records),'archiveSha256':fingerprint(records),'canonicalUpcoming':summarize(graded),'matchedUpcoming':summarize(matched)}

def self_test():
    source=[{'id':'a','status':'FT'},{'id':'b','status':'NS'},{'id':'c','status':'NS'},{'id':'d'}]
    links={'a':'canon-a','b':'canon-b'}
    result=coverage_breakdown(source,links,lambda r:r.get('status') or 'unknown')
    assert result=={'FT':{'source':1,'matched':1,'unmatched':0,'coveragePct':100.0},'NS':{'source':2,'matched':1,'unmatched':1,'coveragePct':50.0},'unknown':{'source':1,'matched':0,'unmatched':1,'coveragePct':0.0}}
    assert coverage_breakdown([],{},lambda r:'all')=={}
    assert fingerprint([{'a':1,'b':2}])==fingerprint([{'b':2,'a':1}])
    assert fingerprint([{'a':1}])!=fingerprint([{'a':2}])
    day='2026-12-05';cutoff=P['instant'](day+'T08:00:00+07:00')
    row={'id':'match','a':'Alpha','b':'Beta','date':day,'start':day+'T10:00:00+07:00','status':'scheduled'}
    base={'matchId':'match','a':'Alpha','b':'Beta','market':'moneyline','period':'match','unit':'winner','line':None,'phase':'prematch','checkedAt':day+'T07:30:00+07:00','price':1.9,'provider':'test','bookmaker':'Test Book','source':'https://example.com/test','observationBasis':'market_polled_at'}
    paired=[{**base,'selection':side} for side in ('A','B')]
    audit=archive_coverage([row],paired,day,cutoff,{'source':'match'})
    assert audit['canonicalUpcoming']['markets']['moneyline']['completePct']==100.0
    assert audit['matchedUpcoming']['markets']['moneyline']['freshPct']==100.0
    assert audit['canonicalUpcoming']['markets']['handicap']['missing']==1
    assert archive_coverage([row],paired[:1],day,cutoff,{})['canonicalUpcoming']['markets']['moneyline']['completePct']==0.0
    assert archive_coverage([row],paired,day,cutoff,{})['matchedUpcoming']['markets']['moneyline']['completePct'] is None
    assert archive_coverage([row],[{**q,'checkedAt':day+'T09:00:00+07:00'} for q in paired],day,cutoff,{})['canonicalUpcoming']['markets']['moneyline']['completePct']==0.0
    assert archive_coverage([{**row,'status':'completed'}],paired,day,cutoff,{})['canonicalUpcoming']['eligibleFixtures']==0
    assert archive_coverage([row,row],paired,day,cutoff,{})['canonicalUpcoming']['eligibleFixtures']==0
    print('PASS archived market coverage: paired evidence, cutoff, denominator and duplicate guards')
    good={'leagueId':'116','sourceStatus':'FT','status':'completed','score':[80,70],'scoreBasis':'provider_reported','periodScores':[[0,40,0,40],[0,35,0,35]],'halfScores':[[40,35],[40,35]],'halfScoreBasis':'verified_quarter_sum'}
    fields=source_result_coverage([good,{**good,'periodScores':None},{**good,'score':[70,70]},{**good,'sourceStatus':'NS'}])['NCAA Men']
    assert fields['finalStatusRows']==3 and fields['validFinalTotal']==2 and fields['consistentProviderPeriods']==1 and fields['verifiedHalfFields']==1
    assert source_result_coverage([{**good,'scoreBasis':'complete_period_sum','periodScores':None}])['NCAA Men']['validFinalTotal']==0
    print('PASS retained result coverage: final validation and consistent provider periods')

    print('PASS replay coverage breakdown and fingerprints')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline');parser.add_argument('--require-no-regression',action='store_true')
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    if args.self_test:self_test();raise SystemExit(0)
    baseline=baseline_resolver(args.baseline) if args.baseline else None
    if args.require_no_regression and not baseline:parser.error('baseline required')
    self_test()
    compared=0;regressions=0
    for path in sorted((ROOT/'dist'/'basketball-api').glob('????-??-??.json.gz'))[-3:]:
        result=replay(path.name[:10],baseline)
        print('BASKETBALL_REPLAY '+json.dumps(result,ensure_ascii=True),flush=True)
        comparison=result.get('controlledComparison')
        if comparison:
            compared+=1;regressions+=comparison['lost']+comparison['changedIdentityOrOrientation']
    if args.require_no_regression and (not compared or regressions):raise SystemExit('Basketball controlled replay did not preserve previous mappings')
