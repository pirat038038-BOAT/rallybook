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
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline');parser.add_argument('--require-no-regression',action='store_true')
    args=parser.parse_args()
    baseline=baseline_resolver(args.baseline) if args.baseline else None
    if args.require_no_regression and not baseline:parser.error('baseline required')
    compared=0;regressions=0
    for path in sorted((ROOT/'dist'/'basketball-api').glob('????-??-??.json.gz'))[-3:]:
        result=replay(path.name[:10],baseline)
        print('BASKETBALL_REPLAY '+json.dumps(result,ensure_ascii=True),flush=True)
        comparison=result.get('controlledComparison')
        if comparison:
            compared+=1;regressions+=comparison['lost']+comparison['changedIdentityOrOrientation']
    if args.require_no_regression and (not compared or regressions):raise SystemExit('Basketball controlled replay did not preserve previous mappings')
