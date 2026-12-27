"""Accept only first-attempt scheduler completions from trusted Rallybook workflows."""
import json
import os
import sys
from pathlib import Path

REPO = 'pirat038038-BOAT/rallybook'
TRIGGERS = {
    'Rallybook hourly five-sport data refresh',
    'Tennis Daily public hourly freshness monitor',
    'Tennis Daily coverage watchdog',
    'TennisExplorer.net daily refresh',
}


def eligible(payload):
    run = payload.get('workflow_run') or {}
    return (
        payload.get('action') == 'completed'
        and (payload.get('repository') or {}).get('full_name') == REPO
        and (run.get('head_repository') or {}).get('full_name') == REPO
        and run.get('head_branch') == 'main'
        and run.get('name') in TRIGGERS
        and run.get('event') == 'schedule'
        and type(run.get('run_attempt')) is int
        and run['run_attempt'] == 1
        and run.get('status') == 'completed'
        and run.get('conclusion') in ('success', 'failure')
    )


def self_test():
    sample = {'action': 'completed', 'repository': {'full_name': REPO},
              'workflow_run': {'head_repository': {'full_name': REPO},
                               'head_branch': 'main', 'event': 'schedule', 'run_attempt': 1,
                               'name': 'Tennis Daily coverage watchdog', 'status': 'completed',
                               'conclusion': 'success'}}
    assert eligible(sample)
    run = sample['workflow_run']
    assert all(eligible({**sample, 'workflow_run': {**run, 'name': n, 'conclusion': 'failure'}})
               for n in TRIGGERS)
    for key, value in [('event', 'pull_request'), ('event', 'push'), ('event', 'workflow_run'),
                       ('event', 'workflow_dispatch'), ('run_attempt', True), ('run_attempt', 2),
                       ('head_repository', {'full_name': 'someone/rallybook'}), ('head_repository', None),
                       ('head_branch', 'test'), ('conclusion', 'cancelled'), ('status', 'in_progress'),
                       ('name', 'Live Tennis API free collector')]:
        assert not eligible({**sample, 'workflow_run': {**run, key: value}}), (key, value)
    assert not eligible({**sample, 'action': 'requested'})
    assert not eligible({**sample, 'repository': {}})
    assert not eligible({})
    print('PASS: own first-attempt schedule, rejects fork/PR/dispatch/rerun/cascade/cancellation')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        self_test()
    elif not sys.argv[1:]:
        payload = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
        accepted = os.environ.get('GITHUB_EVENT_NAME') == 'workflow_run' and eligible(payload)
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
            print('accepted=' + str(accepted).lower(), file=out)
        print('Scheduled upstream completion: ' + ('accepted' if accepted else 'ignored'))
    else:
        sys.exit('Usage: tennis-fallback-trigger.py [--self-test]')
