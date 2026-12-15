"""Diagnose shared refresh failures using GitHub Actions job metadata only."""
import argparse
import datetime as dt
import json
import pathlib
import subprocess

def classify(run,jobs):
    failed=[]
    for job in jobs:
        for step in job.get('steps',[]):
            if step.get('conclusion') in ('failure','timed_out','cancelled'):
                failed.append({'job':job['name'],'step':step['name'],'conclusion':step['conclusion']})
    names=' '.join(s['step'].lower() for s in failed)
    if run.get('status')!='completed':phase='in_progress_or_queued'
    elif run.get('conclusion')=='success':
        phase='refresh_completed' if any(j.get('name')=='refresh' and j.get('conclusion')=='success' for j in jobs) else 'gate_only_or_no_refresh'
    elif 'preflight' in names or 'verify static' in names or 'validate tennis recovery' in names or 'verify shared refresh python' in names or 'validate lossless' in names:phase='preflight_failure'
    elif 'refresh all five sports' in names:phase='collection_failure'
    elif 'publish' in names or 'publication' in names or 'readback' in names or 'preserve verified data' in names:phase='publication_or_validation_failure'
    elif any(j.get('name')=='schedule_gate' and j.get('conclusion')=='failure' for j in jobs):phase='schedule_gate_failure'
    else:phase='other_or_unclassified_failure'
    return {'runId':run['id'],'createdAt':run.get('created_at'),'status':run.get('status'),'conclusion':run.get('conclusion'),'phase':phase,'failedSteps':failed}

def api(endpoint):
    return json.loads(subprocess.check_output(['gh','api',endpoint],text=True,timeout=30))

def collect(repo,run_id=None):
    base=f'repos/{repo}/actions'
    if run_id:
        runs=[api(f'{base}/runs/{run_id}')]
    else:
        runs=api(f'{base}/workflows/hourly-tennis-data.yml/runs?branch=main&per_page=5')['workflow_runs']
    out=[]
    for r in runs:
        if r.get('head_branch')!='main' or r.get('path','').split('@')[0]!='.github/workflows/hourly-tennis-data.yml':
            continue
        jobs=api(f"{base}/runs/{r['id']}/jobs?per_page=50")['jobs']
        out.append(classify(r,jobs))
    return out

def test():
    r={'id':1,'status':'completed','conclusion':'failure'}
    j=[{'name':'refresh','steps':[{'name':'Preflight daily reconciliation and shared odds regression','conclusion':'failure'}]}]
    assert classify(r,j)['phase']=='preflight_failure'
    assert classify(dict(r,status='in_progress'),j)['phase']=='in_progress_or_queued'
    assert classify(dict(r,conclusion='success'),[{'name':'refresh','conclusion':'success'}])['phase']=='refresh_completed'
    assert classify(dict(r,conclusion='success'),[{'name':'refresh','conclusion':'skipped'}])['phase']=='gate_only_or_no_refresh'

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--repo')
    p.add_argument('--run-id',type=int)
    p.add_argument('--output',type=pathlib.Path,default=pathlib.Path('refresh-reliability.json'))
    a=p.parse_args()
    test()
    if a.self_test:print('PASS refresh stage diagnosis');raise SystemExit(0)
    if not a.repo:p.error('--repo required')
    out={'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'scope':'GitHub job metadata only; a successful run is not proof of fresh sports data. No provider requests or changes to collection cadence.','runs':[],'status':'unavailable'}
    try:
        out['runs']=collect(a.repo,a.run_id)
        out['status']='observed' if out['runs'] else 'no_matching_runs'
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        out['status']='metadata_request_failed'
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Refresh reliability:',out['status'],[(r['runId'],r['phase']) for r in out['runs']])
    if out['status']!='observed':print('::warning::Shared refresh metadata unavailable')
    for r in out['runs']:
        if r['phase'].endswith('failure'):print(f"::warning::Shared refresh run {r['runId']}: {r['phase']}")
