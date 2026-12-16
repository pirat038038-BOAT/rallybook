"""Diagnose refresh stages and scheduled-run delivery using Actions metadata."""
import argparse
import datetime as dt
import json
import pathlib
import subprocess

STAGES = {
    'schedule_gate': ('decide whether collection or recovery is due',),
    'preflight': ('verify static page runtime', 'verify shared refresh python',
                  'validate tennis recovery', 'validate lossless publication', 'preflight daily reconciliation'),
    'collection': ('refresh all five sports',),
    'saved_source_validation': ('validate saved source evidence',),
    'reconciliation': ('verify a/b identity', "require today's actual source evidence"),
    'league_master_validation': ('build verified football league master',),
    'database_save': ('preserve verified data on private main',),
    'publication_readback': ('atomically update the existing rallybook site and verify public bytes',),
}
PUBLICATION = STAGES['publication_readback'][0]


def stage_of(step_name):
    name = step_name.casefold()
    return next((stage for stage, prefixes in STAGES.items() if name.startswith(prefixes)), None)


def classify(run, jobs):
    failed = []
    stages = {stage: [] for stage in STAGES}
    for job in jobs:
        for step in job.get('steps', []):
            status = step.get('conclusion') or step.get('status') or 'unknown'
            stage = stage_of(step['name'])
            if stage:
                stages[stage].append(status)
            if status in ('failure', 'timed_out', 'cancelled'):
                failed.append({'job': job['name'], 'step': step['name'], 'conclusion': status, 'stage': stage})
    if run.get('status') != 'completed':
        phase = 'in_progress_or_queued'
    elif run.get('conclusion') == 'success':
        if 'success' in stages['publication_readback']:
            if 'success' in stages['collection']:
                phase = 'collection_and_publication_passed'
            elif 'success' in stages['saved_source_validation']:
                phase = 'saved_snapshot_publication_passed'
            else:
                phase = 'publication_passed_source_mode_unknown'
        elif any(j.get('name') == 'refresh' and j.get('conclusion') == 'success' for j in jobs):
            phase = 'refresh_job_passed_publication_unverified'
        else:
            phase = 'gate_only_or_no_refresh'
    else:
        first = next((s['stage'] for s in failed if s['stage'] and s['conclusion'] in ('failure', 'timed_out')), None)
        if first is None and any(j.get('name') == 'schedule_gate' and j.get('conclusion') == 'failure' for j in jobs):
            first = 'schedule_gate'
        phase = first + '_failure' if first else 'cancelled' if run.get('conclusion') == 'cancelled' else 'other_or_unclassified_failure'
    return {'runId': run['id'], 'event': run.get('event'), 'createdAt': run.get('created_at'),
            'status': run.get('status'), 'conclusion': run.get('conclusion'), 'phase': phase,
            'stages': {key: statuses for key, statuses in stages.items() if statuses}, 'failedSteps': failed}


def schedule_delivery(runs, now):
    stamps = []
    for run in runs:
        if run.get('event') != 'schedule':
            continue
        try:
            stamp = dt.datetime.fromisoformat(run['created_at'].replace('Z', '+00:00'))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if stamp.tzinfo is not None and stamp <= now:
            stamps.append((stamp, run['id']))
    stamps.sort(reverse=True)
    if not stamps:
        return {'status': 'unverified', 'observedRuns': 0}
    stamp, rid = stamps[0]
    age = (now - stamp).total_seconds() / 60
    return {'status': 'no_scheduled_run_in_last_hour' if age > 60 else 'recent_scheduled_run',
            'observedRuns': len(stamps), 'latestRunId': rid, 'latestCreatedAt': stamp.isoformat(),
            'ageMinutes': round(age, 2), 'previousGapMinutes': round((stamp - stamps[1][0]).total_seconds()/60, 2) if len(stamps) > 1 else None}


def api(endpoint):
    return json.loads(subprocess.check_output(['gh', 'api', endpoint], text=True, timeout=30))


def collect(repo, run_id=None):
    base = f'repos/{repo}/actions'
    if run_id:
        runs = [api(f'{base}/runs/{run_id}')]
    else:
        runs = api(f'{base}/workflows/hourly-tennis-data.yml/runs?branch=main&per_page=5')['workflow_runs']
    out = []
    for run in runs:
        if run.get('head_branch') != 'main' or run.get('path', '').split('@')[0] != '.github/workflows/hourly-tennis-data.yml':
            continue
        jobs = api(f"{base}/runs/{run['id']}/jobs?per_page=50")['jobs']
        out.append(classify(run, jobs))
    return out


def test():
    r = {'id': 1, 'status': 'completed', 'conclusion': 'failure'}

    def trial(names, **patch):
        steps = [{'name': name, 'conclusion': status} for name, status in names]
        return classify({**r, **patch}, [{'name': 'refresh', 'conclusion': patch.get('conclusion', 'failure'), 'steps': steps}])['phase']

    assert trial([('Preflight daily reconciliation', 'failure')]) == 'preflight_failure'
    assert trial([('Verify A/B identity, history and authenticated publication', 'failure')]) == 'reconciliation_failure'
    assert trial([('Build verified Football league master', 'failure')]) == 'league_master_validation_failure'
    assert trial([('Preserve verified data on private main', 'failure')]) == 'database_save_failure'
    assert trial([('Refresh all five sports', 'failure')]) == 'collection_failure'
    assert trial([(PUBLICATION, 'timed_out')]) == 'publication_readback_failure'
    assert trial([], status='in_progress') == 'in_progress_or_queued'
    assert trial([], conclusion='success') == 'refresh_job_passed_publication_unverified'
    assert trial([(PUBLICATION, 'success'), ('Refresh all five sports', 'success')], conclusion='success') == 'collection_and_publication_passed'
    assert trial([(PUBLICATION, 'success'), ('Validate saved source evidence', 'success')], conclusion='success') == 'saved_snapshot_publication_passed'
    assert classify({**r, 'conclusion': 'success'}, [{'name': 'refresh', 'conclusion': 'skipped'}])['phase'] == 'gate_only_or_no_refresh'
    now = dt.datetime(2026, 12, 16, 2, tzinfo=dt.timezone.utc)
    scheduled = {'id': 2, 'event': 'schedule', 'created_at': '2026-12-16T00:30:00Z'}
    push = {'id': 3, 'event': 'push', 'created_at': '2026-12-16T01:59:00Z'}
    assert schedule_delivery([push], now)['status'] == 'unverified'
    assert schedule_delivery([push, scheduled], now)['ageMinutes'] == 90
    assert schedule_delivery([push, scheduled], now)['status'] == 'no_scheduled_run_in_last_hour'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--repo')
    parser.add_argument('--run-id', type=int)
    parser.add_argument('--output', type=pathlib.Path, default=pathlib.Path('refresh-reliability.json'))
    args = parser.parse_args()
    if args.self_test:
        test()
        print('PASS collection, saved snapshot, legacy success, failure stages and schedule delivery')
        return
    if not args.repo:
        parser.error('--repo required')
    now = dt.datetime.now(dt.timezone.utc)
    out = {'checkedAt': now.isoformat(), 'scope': 'GitHub Actions metadata; publication stage includes readback. Scheduled creation is not data freshness.',
           'runs': [], 'status': 'unavailable'}
    try:
        out['runs'] = collect(args.repo, args.run_id)
        out['status'] = 'observed' if out['runs'] else 'no_matching_runs'
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        out['status'] = 'metadata_request_failed'
    try:
        base = f'repos/{args.repo}/actions/workflows/hourly-tennis-data.yml'
        scheduled = api(f'{base}/runs?branch=main&event=schedule&per_page=5')['workflow_runs']
        out['scheduleDelivery'] = schedule_delivery(scheduled, now)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        out['scheduleDelivery'] = {'status': 'metadata_request_failed'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Refresh reliability:', out['status'], [(r['runId'], r['phase']) for r in out['runs']], out['scheduleDelivery'])
    if out['status'] != 'observed':
        print('::warning::Shared refresh metadata unavailable')
    for run in out['runs']:
        if run['phase'].endswith('failure'):
            print(f"::warning::Shared refresh run {run['runId']}: {run['phase']}")


if __name__ == '__main__':
    main()
