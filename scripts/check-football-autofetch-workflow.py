"""Offline checks for Bangkok rollover, serialized writers and verified deployment."""
from pathlib import Path
import re


WORKFLOWS = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
hourly = (WORKFLOWS / 'hourly-tennis-data.yml').read_text(encoding='utf8')
quality = (WORKFLOWS / 'football-v12-hourly-quality.yml').read_text(encoding='utf8')


def job(workflow, name):
    body = workflow.split(f'\n  {name}:\n', 1)[1]
    return re.split(r'^  \w+:$', body, 1, flags=re.M)[0]


gate = job(hourly, 'schedule_gate')
football = job(hourly, 'football_auto')
deploy = job(hourly, 'deploy_independent')
regression = job(quality, 'regression')
assert 'scripts/*football-autofetch*.py' in hourly.split('  push:', 1)[1].split('  schedule:', 1)[0]
assert 'scripts/*football-autofetch*.py' in quality.split('  pull_request:', 1)[1].split('  schedule:', 1)[0]
assert 'group: rallybook-hourly-tennis-main\n  cancel-in-progress: false' in hourly.split('jobs:', 1)[0]
assert 'cron: "17 * * * *"' in hourly and 'cron: "5 17 * * *"' in hourly
assert "github.event.schedule != '5 17 * * *'" in gate
assert 'workflows: ["Football standings public watchdog"]' in hourly
for condition in ("event == 'schedule'", "conclusion == 'failure'", "head_branch == 'main'",
                  'head_repository.full_name == github.repository'):
    assert 'github.event.workflow_run.' + condition in gate, condition

# A scheduled retry must survive a skipped or failed gate. Other events require
# the approved gate and must respect a request to publish saved data only.
assert 'needs: [schedule_gate, refresh]' in football
assert ("always() && !cancelled() && github.ref == 'refs/heads/main' && "
        "(github.event_name == 'schedule' || (needs.schedule_gate.result == 'success' && "
        "inputs.scope != 'publish_only' && needs.schedule_gate.outputs.scope != 'publish_only')) }}") in football
assert "needs.schedule_gate.outputs.due == 'true'" in job(hourly, 'refresh')
for name, previous in [('badminton_auto', 'football_auto'), ('daily_prices', 'badminton_auto')]:
    writer = job(hourly, name)
    assert f'needs: [schedule_gate, refresh, {previous}]' in writer
    assert "needs.schedule_gate.result == 'success'" in writer

assert 'ref: main' in football and 'permissions:\n      contents: write' in football
assert 'secrets.' not in football and 'timeout-minutes: 10' in football
apply = 'python scripts/football-autofetch.py --apply'
assert football.count(apply) == 1 and 'id: football' in football
for suffix in ('-workflow', '-source', ''):
    check = f'scripts/check-football-autofetch{suffix}.py'
    assert f'python {check}' in football.split(apply, 1)[0]
    assert f'python3 {check}' in regression
assert 'commit: ${{ steps.football.outputs.commit }}' in football
assert 'needs: [refresh, football_auto, badminton_auto, daily_prices]' in deploy
assert 'always() && !cancelled()' in deploy and "needs.football_auto.outputs.commit != ''" in deploy
assert ('needs.daily_prices.outputs.commit || needs.badminton_auto.outputs.commit || '
        'needs.football_auto.outputs.commit || needs.refresh.outputs.verified_commit') in deploy
assert 'git merge-base --is-ancestor "$VERIFIED_DATA_COMMIT" HEAD' in deploy
print('PASS football Bangkok schedule, hourly fallback, writer order and verified deployment')
