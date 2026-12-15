"""Read-only hourly watchdog for the committed tennis Daily source and coverage."""
import datetime as dt
import json
import pathlib
import sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Asia/Bangkok')

def age_minutes(stamp, now):
    try:
        t = dt.datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if t.tzinfo is None or t > now:
            return None
        return (now-t).total_seconds()/60
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None

def inspect(index, report, now):
    today = now.astimezone(TZ).date().isoformat()
    alerts = []
    def alert(code, severity, **details):
        alerts.append(dict(code=code, severity=severity, **details))
    if not isinstance(index,dict):index={}
    if not isinstance(report,dict):report={}
    source_age = age_minutes(index.get('lastSuccessAt'), now)
    audit_age = age_minutes(report.get('generatedAt'), now)
    if source_age is None or source_age > 60:
        alert('fixture_source_stale_or_unknown', 'error', ageMinutes=source_age)
    if audit_age is None or audit_age > 60:
        alert('coverage_audit_stale_or_unknown', 'error', ageMinutes=audit_age)
    if source_age is not None and audit_age is not None and audit_age > source_age:
        alert('audit_predates_fixture_source', 'error')
    if index.get('verifiedThrough') != today:
        alert('today_source_not_verified', 'error', date=today)
    if report.get('date') != today or report.get('auditState') != 'checked':
        alert('today_audit_unavailable', 'error', date=today)
    if not index.get('lastSuccessAt') or report.get('fixtureSourceUpdatedAt') != index.get('lastSuccessAt'):
        alert('source_audit_mismatch', 'error')
    days = report.get('days', [])
    today_reports = [d for d in days if isinstance(d,dict) and d.get('date') == today] if isinstance(days,list) else []
    current = today_reports[0] if len(today_reports)==1 else {}
    if len(today_reports)>1:
        alert('duplicate_today_audit', 'error', count=len(today_reports))
    count=current.get('matches')
    if current.get('state') != 'checked' or type(count) is not int or count<=0:
        alert('today_board_unavailable_or_empty', 'error', date=today)
    dates=index.get('dates')
    entry=dates.get(today) if isinstance(dates,dict) else None
    expected=entry.get('matches') if isinstance(entry,dict) else None
    if type(expected) is not int or expected<=0:
        alert('index_today_count_unverified','error')
    elif type(count) is not int or count!=expected:
        alert('index_audit_match_count_mismatch','error',indexMatches=expected,auditMatches=count)
    quality=current.get('dataQualityVerification')
    if isinstance(quality,dict) and quality.get('state')=='invalid':
        alert('column_integrity_invalid','error',issues=quality.get('issues',[]))
    elif not isinstance(quality,dict) or quality.get('state')!='valid':
        alert('column_integrity_unverified','warning')
    if index.get('currentSourceState')=='retained_unverified':
        alert('latest_source_attempt_unverified','error')
    columns = current.get('columns', {})
    if not isinstance(columns,dict) or not columns:
        alert('column_audit_missing', 'error')
        columns={}
    below = []
    for field, c in sorted(columns.items()):
        if not isinstance(c,dict):
            alert('column_audit_invalid','error',field=field)
            continue
        if c.get('state') == 'below_target':
            below.append(dict(field=field, coveragePct=c.get('pct'), shortfall90=c.get('shortfall90')))
        elif c.get('state') not in ('met','not_applicable'):
            alert('column_unavailable', 'warning', field=field)
    if below:
        alert('coverage_below_90', 'warning', count=len(below), columns=below)
    comparisons=current.get('beforeAfter',{})
    comparisons=comparisons.get('columns',{}) if isinstance(comparisons,dict) else {}
    for field, c in sorted(comparisons.items()) if isinstance(comparisons,dict) else []:
        if isinstance(c,dict) and c.get('state') == 'comparable' and type(c.get('regressed')) is int and c['regressed']>0:
            alert('same_id_regression', 'warning', field=field,
                  regressed=c['regressed'], recovered=c.get('recovered'),
                  commonEligible=c.get('commonEligible'), deltaPercentagePoints=c.get('deltaPercentagePoints'))
    return dict(date=today, checkedAt=now.isoformat(), sourceAgeMinutes=source_age,
                auditAgeMinutes=audit_age, matches=count,indexMatches=expected,
                belowTargetColumns=len(below),freshnessVerified=not any(a['severity']=='error' for a in alerts),
                status='error' if any(a['severity']=='error' for a in alerts) else 'warning' if alerts else 'ok',
                alerts=alerts)

def self_test():
    now=dt.datetime(2026,12,15,12,tzinfo=TZ)
    index={'lastSuccessAt':now.isoformat(),'verifiedThrough':'2026-12-15','dates':{'2026-12-15':{'matches':10}}}
    report={'date':'2026-12-15','auditState':'checked','generatedAt':now.isoformat(),
            'fixtureSourceUpdatedAt':now.isoformat(),'days':[{'date':'2026-12-15','state':'checked','matches':10,
            'dataQualityVerification':{'state':'valid','issues':[]},
            'columns':{'date':{'state':'met'},'winner':{'state':'not_applicable'}}}]}
    assert inspect(index,report,now)['status']=='ok'
    assert inspect(index,report,now+dt.timedelta(minutes=60))['status']=='ok'
    assert inspect(index,{**report,'generatedAt':(now-dt.timedelta(seconds=1)).isoformat()},now)['status']=='error'
    assert any(a['code']=='index_audit_match_count_mismatch' for a in inspect({**index,'dates':{'2026-12-15':{'matches':11}}},report,now)['alerts'])
    assert inspect({**index,'dates':{}},report,now)['status']=='error'
    assert inspect(index,{**report,'days':report['days']*2},now)['status']=='error'
    assert inspect(index,{**report,'days':None},now)['status']=='error'
    assert inspect(index,{**report,'days':[{**report['days'][0],'matches':True}]},now)['status']=='error'
    assert inspect(index,{**report,'days':[{**report['days'][0],'columns':{'date':None}}]},now)['status']=='error'
    assert inspect(None,None,now)['status']=='error'
    assert inspect(index,report,now+dt.timedelta(minutes=61))['status']=='error'
    assert inspect(index,report,now+dt.timedelta(hours=12))['status']=='error'
    assert inspect({**index,'lastSuccessAt':None},report,now)['status']=='error'
    assert inspect(index,{**report,'fixtureSourceUpdatedAt':'different'},now)['status']=='error'
    report['days'][0]['columns']['round']={'state':'below_target','pct':50,'shortfall90':4}
    report['days'][0]['beforeAfter']={'columns':{'round':{'state':'comparable','regressed':1,'recovered':0}}}
    result=inspect(index,report,now)
    assert result['status']=='warning'
    assert {a['code'] for a in result['alerts']}=={'coverage_below_90','same_id_regression'}
    report['days'][0]['dataQualityVerification']={'state':'invalid','issues':[{'field':'round','reason':'arithmetic_mismatch'}]}
    assert inspect(index,report,now)['status']=='error'
    assert any(a['code']=='column_integrity_invalid' for a in inspect(index,report,now)['alerts'])
    report['days'][0]['dataQualityVerification']={'state':'valid','issues':[]}
    assert inspect({**index,'currentSourceState':'retained_unverified'},report,now)['status']=='error'
    print('PASS watchdog freshness, date rollover, source mismatch, count reconciliation, malformed evidence, coverage and regression')

def main():
    def read(name):
        try:
            data=json.loads((ROOT/'dist/daily'/name).read_text())
            return data if isinstance(data,dict) else {}
        except (OSError,ValueError):
            return {}
    result=inspect(read('index.json'),read('auto-column-coverage.json'),dt.datetime.now(TZ))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    for a in result['alerts']:
        print('::'+a['severity']+'::Tennis Daily '+a['code']+' '+str(a.get('field','')))
    return int(result['status']=='error')

if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:sys.exit(main())
