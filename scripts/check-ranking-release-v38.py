"""V38: read-only production ranking baseline reproducibility and coverage gate.
A passing audit is not approval to publish recovered data. No provider requests.
"""
import argparse,importlib.util,json,pathlib,shutil,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
def module(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
P=module('preview_v32','preview-ranking-recovery-v32.py')
KEYS=P.KEYS
def readiness(rows,source_unchanged):
    total=sum(r['expected'] for r in rows)
    complete=sum(r['complete'] for r in rows)
    coverage=100*complete/total if total else None
    verified=all(r['calendarVerified'] and r['expected']>0 for r in rows)
    reproducible=source_unchanged and all(r['reproducible'] for r in rows)
    target=verified and all(r['neededFor90']==0 for r in rows)
    return {'baselineReproducible':reproducible,'calendarVerified':verified,
            'expected':total,'complete':complete,'coveragePct':coverage,
            'neededFor90':sum(r['neededFor90'] for r in rows) if verified else None,
            'allCategoriesAt90':target,'historicalRecoveryRelease':'not_authorized',
            'status':'baseline_mismatch' if not reproducible else 'calendar_review_required' if not verified else 'coverage_target_unmet' if not target else 'coverage_target_met_source_approval_still_required'}
def inspect(root):
    root=root.resolve();dist=root/'dist';calendar=dist/'daily/rankings/index.json'
    files={k:dist/'rank-chart-history'/(k+'.json.gz') for k in KEYS}
    # Include original source snapshots so concurrent replacement cannot escape detection.
    def input_hashes():
        all_files=[calendar,*files.values()]
        for sub in ('daily/rankings','official-ranking-history'):
            all_files.extend((dist/sub).glob('*.json.gz'))
        return {str(p.relative_to(dist)):P.sha(p) for p in all_files}
    hashes=input_hashes()
    before={k:P.read(p) for k,p in files.items()}
    rows=[]
    with tempfile.TemporaryDirectory(prefix='rallybook-v38-') as tmp:
        target=pathlib.Path(tmp)/'dist'
        for sub in ('daily/rankings','official-ranking-history'):shutil.copytree(dist/sub,target/sub)
        spec=importlib.util.spec_from_file_location('builder_v38',root/'scripts/build-rank-chart-history.py')
        builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
        builder.D=target;builder.build()
        for k in KEYS:
            a=before[k];b=P.read(target/'rank-chart-history'/(k+'.json.gz'))
            old,new=P.unpack(a),P.unpack(b)
            lost=sorted(set(old)-set(new));added=sorted(set(new)-set(old))
            changed=sorted(d for d in set(old)&set(new) if old[d]!=new[d])
            same_calendar=a['expected']==b['expected'] and a['calendarVerified']==b['calendarVerified']
            result={**P.metrics(a),'category':k,'calendarVerified':a['calendarVerified'] is True,
                    'reproducible':not(lost or added or changed) and same_calendar,
                    'calendarMatchesBuilder':same_calendar,'lostDates':lost,'additionalDates':added,
                    'changedDates':changed,'preservedPublications':len(set(old)&set(new))-len(changed),
                    'rankRecords':sum(len(p['ranks']) for p in old.values()),
                    'baselineSha256':hashes[str(files[k].relative_to(dist))]}
            rows.append(result)
    stable=hashes==input_hashes()
    return {'summary':readiness(rows,stable),'categories':rows,'sourceFilesUnchanged':stable,
            'originalSnapshotsChecked':sum(p.endswith('.json.gz') and not p.startswith('rank-chart-history/') for p in hashes),
            'calendarSha256':hashes['daily/rankings/index.json'],'published':False}
def self_test():
    rows=[{'expected':10,'complete':9,'neededFor90':0,'calendarVerified':True,'reproducible':True} for _ in KEYS]
    assert readiness(rows,True)['allCategoriesAt90']
    assert readiness(rows,True)['historicalRecoveryRelease']=='not_authorized'
    rows[0]={**rows[0],'complete':8,'neededFor90':1}
    assert readiness(rows,True)['status']=='coverage_target_unmet'
    assert readiness(rows,False)['status']=='baseline_mismatch'
    rows[1]={**rows[1],'calendarVerified':False,'neededFor90':None}
    assert readiness(rows,True)['neededFor90'] is None
    print('PASS V38 coverage and baseline readiness separation; no release authorization')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--require-reproducible',action='store_true')
    a=p.parse_args()
    self_test()
    if a.self_test:return
    r=inspect(ROOT)
    print('V38_RELEASE_AUDIT '+json.dumps(r,ensure_ascii=False,separators=(',',':')))
    if a.require_reproducible and not r['summary']['baselineReproducible']:
        raise SystemExit('Baseline does not reproduce; investigate before approving historical recovery')
if __name__=='__main__':main()
