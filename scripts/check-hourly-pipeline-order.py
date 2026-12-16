"""Offline hourly orchestration checks; no imports of provider code or requests."""
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
# Daily prices recovered from supplemental providers must also appear in the
# same refresh's match detail archive, without a second full detail rebuild.
import ast
hourly_tree=ast.parse((ROOT/'scripts/run-github-refresh.py').read_text())
def hourly_calls(nodes):
    return [n for node in nodes for n in ast.walk(node) if isinstance(n,ast.Call)]
def script_calls(nodes,name):
    return [n for n in hourly_calls(nodes) if any(isinstance(a,ast.Constant) and a.value=='scripts/'+name for a in ast.walk(n))]
body=[n for n in hourly_tree.body if not isinstance(n,ast.FunctionDef)]
details_fn=next(n for n in hourly_tree.body if isinstance(n,ast.FunctionDef) and n.name=='refresh_sports_details')
assert len(script_calls(hourly_tree.body,'build-sports-details.py'))==1
assert len(script_calls(details_fn.body,'build-sports-details.py'))==1
details_calls=[n for n in hourly_calls(body) if isinstance(n.func,ast.Name) and n.func.id=='refresh_sports_details']
assert len(details_calls)==1
detail_line=details_calls[0].lineno
for script in ('bridge-daily-odds.py','backfill-basketball-retained-results.py'):
    assert script_calls(body,script) and all(n.lineno<detail_line for n in script_calls(body,script))
# Mutating price projection must precede details. A separate non-mutating
# audit-only pass must follow details and precede the freshness report.
sync=script_calls(body,'sync-volleyball-daily-odds.py')
# AST walk returns the guarded call only, not its enclosing try.
assert len(sync)==2
def audit_only(node):
    return any(isinstance(a,ast.Constant) and a.value=='--audit-only' for a in ast.walk(node))
assert sum(audit_only(n) for n in sync)==1
assert all((n.lineno>detail_line)==audit_only(n) for n in sync)
assert all(n.lineno>max(x.lineno for x in sync) for n in script_calls(body,'report-odds-freshness.py'))
bb_audit=script_calls(body,'basketball-daily-column-audit.cjs')
assert len(bb_audit)==1 and detail_line<bb_audit[0].lineno<min(n.lineno for n in script_calls(body,'report-odds-freshness.py'))
bb_health=script_calls(body,'report-basketball-recovery-health.py')
assert len(bb_health)==1 and detail_line<bb_health[0].lineno<bb_audit[0].lineno
bb_ready=sorted(script_calls(body,'basketball-center-readiness.cjs'),key=lambda n:n.lineno)
bb_collect=script_calls(body,'refresh-basketball-center-details.py')
assert len(bb_ready)==2 and len(bb_collect)==1
assert detail_line<bb_ready[0].lineno<bb_collect[0].lineno<bb_ready[1].lineno<bb_audit[0].lineno
assert any(n.value=='--prepare-summary' for n in ast.walk(bb_ready[0]) if isinstance(n,ast.Constant))
assert len([n for n in ast.walk(bb_collect[0]) if isinstance(n,ast.Name) and n.id=='summary_args'])==1
assert len([n for n in ast.walk(bb_ready[1]) if isinstance(n,ast.Name) and n.id=='comparison_args'])==1

print('PASS: supplemental daily prices precede the single match detail rebuild and freshness report')

# Exercise the actual orchestration statements with a fake subprocess runner.
# This is intentionally offline and never calls network/provider scripts.
import datetime as dt
import json
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import runpy
lifecycle=runpy.run_path(str(ROOT/'scripts/api-lifecycle.py'))
guard_fn=next(n for n in hourly_tree.body if isinstance(n,ast.FunctionDef) and n.name=='guarded_run')

# Preserve the surrounding try/except diagnostic wrapper in the offline plan.
def direct_named_calls(nodes,name):
    return [n for n in hourly_calls(nodes) if isinstance(n.func,ast.Name) and n.func.id==name]
starts=[i for i,n in enumerate(body) if direct_named_calls([n],'refresh_hourly_sports')]
assert len(starts)==1,'Expected exactly one multisport orchestration entry'
start=starts[0]
assert len(direct_named_calls([body[start]],'refresh_hourly_sports'))==1
end = next(i for i,n in enumerate(body) if script_calls([n],'report-odds-freshness.py'))
fixture_fn=next(n for n in hourly_tree.body if isinstance(n,ast.FunctionDef) and n.name=='refresh_hourly_sports')
assert start<end,'Multisport entry must precede freshness report'
plan=compile(ast.Module(body=[guard_fn,fixture_fn,details_fn,*body[start:end+1]],type_ignores=[]),'hourly-offline','exec')

def exercise(full=False,fail=(),approved=True):
    calls=[];error=None
    def fake_run(args,**kwargs):
        name=pathlib.Path(args[1]).name
        calls.append((name,*args[2:]))
        assert kwargs.get('check') is True
        assert kwargs['env']['API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED']==('yes' if approved else 'no')
        if name in fail:raise subprocess.CalledProcessError(1,args)
        return SimpleNamespace(returncode=0)
    with tempfile.TemporaryDirectory() as folder:
        root=pathlib.Path(folder);(root/'data').mkdir()
        fake=SimpleNamespace(run=fake_run,TimeoutExpired=subprocess.TimeoutExpired,CalledProcessError=subprocess.CalledProcessError)
        env=SimpleNamespace(environ={'API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED':'yes' if approved else 'no'})
        _,initial=lifecycle['apply'](env.environ,dt.datetime.now(dt.timezone.utc))
        # This sliced plan starts after the real pre-refresh capture. Supply
        # its captured state and exercise the post-refresh audit with the
        # real offline helper rooted at the isolated test directory.
        loss=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))
        days=['2026-12-09']
        started=dt.datetime.now(dt.timezone.utc)
        before=loss['capture'](days,root)
        def audit_capture(selected):
            assert selected==days
            assert any(c[0]=='build-sports-details.py' for c in calls)
            return loss['capture'](selected,root)
        def audit_write(report):
            loss['write'](report,root)
        audit={**loss,'capture':audit_capture,'write':audit_write}
        try:
            exec(plan,{'ROOT':root,'full':full,'subprocess':fake,'sys':sys,'dt':dt,'json':json,'os':env,'lifecycle':lifecycle,'lifecycle_rows':initial,
                'runpy':SimpleNamespace(run_path=lambda p: runpy.run_path(str(ROOT/'scripts'/pathlib.Path(p).name))),
                'football_before':before,'football_loss_audit':audit,'football_audit_days':days,'football_audit_started':started,
                'basketball_snapshot':None,'basketball_snapshot_dir':None})
            result=json.loads((root/'dist/sports-detail/football/data-loss-audit.json').read_text())
            assert result['missingPreviouslyAvailableCells']==0 and result['networkRequests']==0
            preview=json.loads((root/'dist/sports-detail/football/automatic-recovery-preview.json').read_text())
            assert preview['mode']=='dry_run' and preview['canonicalBoardsWritten']==0 and preview['networkRequests']==0
            health=json.loads((root/'dist/sports-detail/football/provider-health.json').read_text())
            assert len(health['providers'])==8 and health['networkRequests']==0
            verified=json.loads((root/'dist/sports-detail/football/recovery-verification.json').read_text())
            assert verified['verifiedRecoveredCells']==0 and verified['networkRequests']==0
        except subprocess.CalledProcessError as e:error=pathlib.Path(e.cmd[1]).name
    return calls,error

def names(calls):return [c[0] for c in calls]
for full in (False,True):
    calls,error=exercise(full)
    order=names(calls)
    assert error is None
    assert ('refresh-sports-daily.py' in order)==(not full)
    assert order.count('build-sports-details.py')==1
    assert calls.count(('basketball-daily-column-audit.cjs','--hourly-check','--publish-history'))==1
    assert calls.count(('report-basketball-recovery-health.py',))==1
    assert order.index('build-sports-details.py')<order.index('report-basketball-recovery-health.py')<order.index('basketball-daily-column-audit.cjs')
    assert order.index('build-sports-details.py')<order.index('basketball-daily-column-audit.cjs')<order.index('report-odds-freshness.py')
    assert order.index('bridge-daily-odds.py')<order.index('sync-volleyball-daily-odds.py')<order.index('build-sports-details.py')<order.index('report-odds-freshness.py')
    assert calls.count(('sync-volleyball-daily-odds.py',))==1
    assert calls.count(('sync-volleyball-daily-odds.py','--audit-only'))==1
    assert order.index('build-sports-details.py')<calls.index(('sync-volleyball-daily-odds.py','--audit-only'))<order.index('report-odds-freshness.py')
    assert order.index('volleyball-api-standing-recovery.py')<order.index('refresh-football-summaries.py')<order.index('build-sports-details.py')
    for collector in ('free-odds-supplement.py','api-football-supplement.py'):
        assert calls.index((collector,'--reserve'))<calls.index((collector,'--collect'))<order.index('bridge-daily-odds.py')
    assert calls.count(('backfill-basketball-retained-results.py','--rolling','--apply'))==1
    assert order.index('bridge-daily-odds.py')<order.index('backfill-basketball-retained-results.py')<order.index('build-sports-details.py')
    denied,error=exercise(full,approved=False)
    assert error is None and 'backfill-basketball-retained-results.py' not in names(denied)
    assert names(denied).count('build-sports-details.py')==1
    assert 'report-basketball-recovery-health.py' not in names(denied)
for optional in ('report-basketball-recovery-health.py','basketball-daily-column-audit.cjs','backfill-basketball-retained-results.py','free-odds-supplement.py','api-football-supplement.py','api-sports-extra-probe.py','sync-volleyball-daily-odds.py','volleyball-api-standing-recovery.py','refresh-football-summaries.py'):
    calls,error=exercise(fail=(optional,))
    assert error is None and names(calls)[-1]=='report-odds-freshness.py'
    if optional in ('free-odds-supplement.py','api-football-supplement.py'):assert (optional,'--collect') not in calls
for required in ('refresh-sports-context.py','build-odds-history.py','bridge-daily-odds.py','build-sports-details.py'):
    calls,error=exercise(fail=(required,))
    assert error==required and names(calls)[-1]==required
    assert 'report-odds-freshness.py' not in names(calls)
print('PASS: hourly/full plans, optional provider failure isolation, and mandatory-stage fail-closed behavior (mocked subprocesses; no network)')
# Validate the real pre-publication basketball route guard without a refresh.
target_fn=next(n for n in hourly_tree.body if isinstance(n,ast.FunctionDef) and n.name=='verify_basketball_detail_targets')
verify_fn=next(n for n in hourly_tree.body if isinstance(n,ast.FunctionDef) and n.name=='verify_sports_today')
assert any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='verify_basketball_detail_targets' for n in ast.walk(verify_fn))
ns={}
exec(compile(ast.Module(body=[target_fn],type_ignores=[]),'basketball-publication-offline','exec'),ns)
verify=ns['verify_basketball_detail_targets']
day='2026-12-09'
daily={'matches':[{'id':'a','date':day},{'id':'alias','date':day}]}
detail={'sport':'basketball','matches':[{'id':'a','date':day},{'id':'b','date':day}],'lookup':{'a':'a','alias':'b'}}
assert verify(daily,detail)==2
for bad in ({**detail,'sport':'football'},{**detail,'matches':[]},
            {**detail,'matches':detail['matches']+[detail['matches'][0]]},
            {**detail,'lookup':{'a':'a','alias':'absent'}},
            {**detail,'lookup':{'a':'a','alias':[]}},
            {**detail,'matches':[{'id':'a','date':'2026-12-08'},detail['matches'][1]]}):
    try:verify(daily,bad)
    except RuntimeError:pass
    else:raise AssertionError('Invalid basketball detail target accepted')
assert verify({'matches':[]},detail)==0
print('PASS: basketball pre-publication route targets, unique identities and direct date validation')

# Distinguish reservation from collection failures using the real orchestration
# block, while preserving the last successful report and never retrying calls.
movi_try=next(n for n in body if isinstance(n,ast.Try) and script_calls(n.body,'free-odds-supplement.py'))
stage_init=next(n for n in body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='moviodds_stage' for t in n.targets))
movi_plan=compile(ast.Module(body=[guard_fn,stage_init,movi_try],type_ignores=[]),'moviodds-offline','exec')
for stage in ('reserve','collect'):
    for error_type in ('exit','timeout'):
        calls=[]
        def fail_stage(args,**kwargs):
            action=args[-1];calls.append(action)
            if action=='--'+stage:
                if error_type=='exit':raise subprocess.CalledProcessError(7,args)
                raise subprocess.TimeoutExpired(args,kwargs['timeout'])
            return SimpleNamespace(returncode=0)
        with tempfile.TemporaryDirectory() as folder:
            root=pathlib.Path(folder);(root/'data').mkdir()
            path=root/'data/free-odds-last-attempt.json'
            prior={'attemptedAt':'2026-12-02T08:00:31+00:00','status':'attempted','sports':{'football':{'matched':133}}}
            path.write_text(json.dumps(prior))
            fake=SimpleNamespace(run=fail_stage,TimeoutExpired=subprocess.TimeoutExpired,CalledProcessError=subprocess.CalledProcessError)
            env=SimpleNamespace(environ={})
            _,initial=lifecycle['apply'](env.environ,dt.datetime.now(dt.timezone.utc))
            exec(movi_plan,{'ROOT':root,'subprocess':fake,'sys':sys,'dt':dt,'json':json,'os':env,'lifecycle':lifecycle,'lifecycle_rows':initial})
            updated=json.loads(path.read_text())
            assert all(updated[k]==v for k,v in prior.items())
            assert updated['latestFailureStage']==stage
            expected='CalledProcessError' if error_type=='exit' else 'TimeoutExpired'
            assert updated['latestFailureType']==expected
            assert updated['latestFailureExitCode']==(7 if error_type=='exit' else None)
            assert updated['latestSkipReason']=='collector_'+expected
            assert updated['latestSkippedAt']
            assert calls==(['--reserve'] if stage=='reserve' else ['--reserve','--collect'])
print('PASS: MoviOdds reserve/collect exit and timeout diagnostics; previous data preserved and no retries')

# A stale ESPN fixture on its former Bangkok date must not survive as an
# active route to next day's detail. Keep the original observation intact.
from copy import deepcopy
reconcile_dates=runpy.run_path(str(ROOT/'scripts/reconcile-basketball-fixture-dates.py'))['reconcile']
old_day,new_day='2026-12-12','2026-12-13'
old=dict(id='espn-basketball-401922266',provider='ESPN',
         source='https://www.espn.com/mens-college-basketball/game/_/gameId/401922266/idaho-s-dakota-st',
         date=old_day,start='2026-12-12T05:00Z',checkedAt='2026-12-07T02:16:05+07:00',
         competition="NCAA Men's Basketball",gender='men',aId='2571',bId='70',a='Alpha',b='Beta',
         status='scheduled',score=[None,None],winner=None,periodScores=[[],[]])
new=dict(old,date=new_day,start='2026-12-12T22:30Z',checkedAt='2026-12-10T06:26:08+07:00')
clock=dt.datetime.fromisoformat('2026-12-12T10:00:00+07:00')
def date_boards(older,newer):
    return {old_day:dict(sport='basketball',date=old_day,matches=older,providerCounts={'ESPN':len(older)}),
            new_day:dict(sport='basketball',date=new_day,matches=newer,providerCounts={'ESPN':len(newer)})}
sample=date_boards([old],[new])
baseline=deepcopy(sample)
changes=reconcile_dates(sample,clock)
assert sample==baseline
assert set(changes)=={old_day}
assert changes[old_day]['matches']==[] and changes[old_day]['providerCounts']=={'ESPN':0}
assert changes[old_day]['supersededFixtures'][0]['previous']==old
assert changes[old_day]['supersededFixtures'][0]['rescheduledTo']==new_day
assert reconcile_dates({**sample,**changes},clock)=={}
assert reconcile_dates(date_boards([old],[new,new]),clock)=={}
for wrong in (dict(new,aId='123'),dict(new,gender='women'),dict(new,sourceConflicts=True),
              dict(new,checkedAt=old['checkedAt']),dict(new,kickoffConfirmed=False),
              dict(new,start=old['start']),dict(new,source='https://example.test/401922266')):
    assert reconcile_dates(date_boards([old],[wrong]),clock)=={},wrong
assert reconcile_dates(date_boards([dict(old,status='completed',score=[71,53],winner=1)],[new]),clock)=={}
assert reconcile_dates(date_boards([dict(old,score=[0,0])],[new]),clock)=={}
assert len(script_calls(details_fn.body,'reconcile-basketball-fixture-dates.py'))==1
assert (script_calls(details_fn.body,'reconcile-basketball-fixture-dates.py')[0].lineno
        <script_calls(details_fn.body,'build-sports-details.py')[0].lineno)
print('PASS: strict ESPN Bangkok date move, retained old observation and unchanged publication guard')


# Exercise the actual Summary baseline/collector/verification blocks. A
# successful provider response is never sufficient to authorize publication.
summary_start=next(i for i,n in enumerate(body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='summary_args' for t in n.targets))
summary_end=next(i for i,n in enumerate(body) if i>=summary_start and script_calls([n],'refresh-basketball-center-details.py'))
summary_verify=next(n for n in body if isinstance(n,ast.Try) and script_calls(n.body,'basketball-center-readiness.cjs'))
summary_plan=compile(ast.Module(body=[*body[summary_start:summary_end+1],summary_verify],type_ignores=[]),'summary-guard-offline','exec')

def summary_exercise(baseline=True,fail_stage=None,fail_kind='exit',exit_code=1):
    calls=[]
    cleaned=[]
    def fake_run(args,**kwargs):
        name=pathlib.Path(args[1]).name
        stage=('collect' if name=='refresh-basketball-center-details.py' else
               'prepare' if '--prepare-summary' in args else
               'compare' if '--compare-summary' in args else 'readiness')
        calls.append(stage)
        assert kwargs['check'] is True
        if stage==fail_stage:
            if fail_kind=='timeout':raise subprocess.TimeoutExpired(args,kwargs['timeout'])
            if fail_kind=='io':raise OSError('offline simulated disk failure')
            raise subprocess.CalledProcessError(exit_code,args)
        return SimpleNamespace(returncode=0)
    with tempfile.TemporaryDirectory() as folder:
        snapshot=SimpleNamespace(name=folder,cleanup=lambda:cleaned.append(True)) if baseline else None
        blocked=False
        try:
            exec(summary_plan,{'ROOT':pathlib.Path(folder),'pathlib':pathlib,'sys':sys,
                 'subprocess':subprocess,'guarded_run':fake_run,'basketball_snapshot_dir':snapshot})
        except RuntimeError as e:
            assert 'Basketball Summary publication blocked' in str(e)
            blocked=True
        assert cleaned==([True] if baseline else [])
        return calls,blocked

assert summary_exercise()==(['prepare','collect','compare'],False)
assert summary_exercise(baseline=False)==(['readiness'],False)
for kind in ('exit','timeout','io'):
    assert summary_exercise(fail_stage='prepare',fail_kind=kind)==(['prepare','readiness'],False)
    assert summary_exercise(fail_stage='collect',fail_kind=kind)==(['prepare','collect','compare'],False)
    assert summary_exercise(fail_stage='compare',fail_kind=kind)==(['prepare','collect','compare'],True)
    assert summary_exercise(baseline=False,fail_stage='readiness',fail_kind=kind)==(['readiness'],False)
assert summary_exercise(fail_stage='compare',exit_code=3)==(['prepare','collect','compare'],True)
print('PASS: Summary baseline required, comparison fail-closed, cleanup and optional-stage isolation (offline)')
