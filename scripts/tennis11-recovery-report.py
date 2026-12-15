"""Publish a compact, validated recovery report from retained data; no network."""
import datetime as dt
import json
import os
import pathlib
import sys
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'dist/tennis11-recovery-report.json'
FIELDS=('before','after','new','improved','unchanged','lost','worse','missingBoth','sourceMissing','sourceWorse','retainedWithoutFresh')

def timestamp(s):
    t=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.tzinfo is None or t>dt.datetime.now(dt.timezone.utc):
        raise ValueError('Invalid cycle timestamp')
    return t.astimezone(dt.timezone.utc)

def count(n):
    return type(n) is int and n>=0

def validate_counts(c,n):
    if not isinstance(c,dict) or not all(count(c.get(k)) for k in FIELDS):
        raise ValueError('Invalid rank counts')
    if (c['before']!=sum(c[k] for k in ('improved','unchanged','lost','worse'))
        or c['after']!=sum(c[k] for k in ('new','improved','unchanged','worse'))
        or sum(c[k] for k in ('new','improved','unchanged','lost','worse','missingBoth'))!=n
        or c['retainedWithoutFresh']>min(c['unchanged'],c['sourceMissing'])
        or c['sourceMissing']+c['sourceWorse']>c['before']):
        raise ValueError('Inconsistent rank counts')

def validate_reasons(r):
    # Older cycles do not have reason data; do not turn them into zero failures.
    if 'lookupReasons' not in r:return
    reasons=r['lookupReasons']
    if not isinstance(reasons,dict) or set(reasons)!= {'success','failure'}:
        raise ValueError('Invalid reason groups')
    for group,total in (('success','lookupSuccesses'),('failure','lookupFailures')):
        values=reasons[group]
        if not isinstance(values,dict) or not all(isinstance(k,str) and 0<len(k)<=60 and count(v) for k,v in values.items()) or sum(values.values())!=r[total]:
            raise ValueError('Inconsistent reason totals')

def validate_level_recovery(r):
    if 'dailyLevelRecovery' not in r:return
    levels=r['dailyLevelRecovery']
    if not isinstance(levels,dict):raise ValueError('Invalid level groups')
    for level,g in levels.items():
        if not isinstance(level,str) or not level or len(level)>100 or not isinstance(g,dict):raise ValueError('Invalid level')
        keys=('eligibleProfiles','selectedProfiles','attemptedProfiles','requestedRankFields','resolvedRankFields','fullyResolvedProfiles','partiallyResolvedProfiles','unresolvedProfiles')
        if not all(count(g.get(k)) for k in keys):raise ValueError('Invalid level counts')
        e,s,a,q,v,f,p,u=(g[k] for k in keys)
        if not 0<=a<=s<=e or s>r['selectedProfiles'] or a>r['attemptedProfiles'] or not a<=q<=2*a or v>q or f+p+u!=a or not f+p<=v<=2*(f+p) or q-v<p+u:
            raise ValueError('Inconsistent level recovery')
        expected=round(100*v/q,2) if q else None
        if g.get('resolutionPct')!=expected:raise ValueError('Incorrect level percentage')
        reasons=g.get('lookupReasons')
        if not isinstance(reasons,dict) or set(reasons)!= {'success','failure'}:raise ValueError('Invalid level reasons')
        for values in reasons.values():
            if not isinstance(values,dict) or not all(isinstance(k,str) and 0<len(k)<=60 and count(n) for k,n in values.items()):raise ValueError('Invalid level reason counts')
        if sum(sum(values.values()) for values in reasons.values())!=a:raise ValueError('Level reason totals mismatch')

def validate_row(r):
    t=timestamp(r['checkedAt'])
    if not all(count(r.get(k)) for k in ('attemptedProfiles','selectedProfiles','lookupSuccesses','lookupFailures')):
        raise ValueError('Invalid lookup counts')
    n=r['attemptedProfiles']
    if n>r['selectedProfiles'] or r['lookupSuccesses']+r['lookupFailures']!=n or type(r.get('sourcePaused')) is not bool:
        raise ValueError('Inconsistent lookup counts')
    for k in ('singles','doubles'):
        validate_counts(r['byDiscipline'][k],n)
    validate_counts(r['total'],2*n)
    if any(r['total'][k]!=sum(r['byDiscipline'][d][k] for d in ('singles','doubles')) for k in FIELDS):
        raise ValueError('Inconsistent discipline totals')
    validate_reasons(r)
    validate_level_recovery(r)
    return t

def streak_performance(data,latest):
    """Only expose threshold outcomes belonging to the latest completed collector batch."""
    queue=data.get('profileRecoveryQueue',{})
    try:
        if not timestamp(queue['plannedAt'])<=timestamp(latest['startedAt'])<=timestamp(latest['checkedAt']):
            raise ValueError('Cycle mismatch')
        if queue['attempted']!=latest['attemptedProfiles'] or queue['selected']!=latest['selectedProfiles']:
            raise ValueError('Queue totals mismatch')
        daily=queue['dailyCareerHighPriority']
        rows=[]
        for n in (3,6,12,24):
            key=str(n)
            eligible,selected,attempted=(daily[k][key] for k in ('profilesByStreakThreshold','selectedByStreakThreshold','attemptedByStreakThreshold'))
            outcome=daily['outcomeByStreakThreshold'][key]
            requested,resolved,full,partial,unresolved=(outcome[k] for k in ('requestedRankFields','resolvedRankFields','fullyResolvedProfiles','partiallyResolvedProfiles','unresolvedProfiles'))
            if not all(count(v) for v in (eligible,selected,attempted,requested,resolved,full,partial,unresolved)):
                raise ValueError('Invalid threshold counts')
            if not 0<=attempted<=selected<=eligible or selected>latest['selectedProfiles'] or attempted>latest['attemptedProfiles'] or attempted!=outcome['attemptedProfiles'] or full+partial+unresolved!=attempted or not attempted<=requested<=2*attempted or resolved>requested or not full+partial<=resolved<=2*(full+partial) or requested-resolved<partial+unresolved:
                raise ValueError('Inconsistent threshold outcomes')
            rows.append({'threshold':n,'eligibleProfiles':eligible,'selectedProfiles':selected,'attemptedProfiles':attempted,
                         'requestedRankFields':requested,'resolvedRankFields':resolved,'fullyResolvedProfiles':full,
                         'partiallyResolvedProfiles':partial,'unresolvedProfiles':unresolved,
                         'resolutionPct':round(100*resolved/requested,2) if requested else None})
        for a,b in zip(rows,rows[1:]):
            if any(b[k]>a[k] for k in ('eligibleProfiles','selectedProfiles','attemptedProfiles','requestedRankFields','resolvedRankFields','fullyResolvedProfiles','partiallyResolvedProfiles','unresolvedProfiles')):
                raise ValueError('Cumulative thresholds inconsistent')
        return {'state':'checked','checkedAt':latest['checkedAt'],'rows':rows}
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
        return {'state':'unavailable','rows':[]}

def build(data):
    history=data['careerHighRefreshHistory']
    latest=data['careerHighRefreshAudit']
    if not isinstance(history,list) or not history or len(history)>800:
        raise ValueError('Missing or oversized history')
    times=[validate_row(r) for r in history]
    if times!=sorted(set(times)) or validate_row(latest)!=times[-1]:
        raise ValueError('History not ordered or latest cycle mismatch')
    last=history[-1]
    keys=('attemptedProfiles','selectedProfiles','lookupSuccesses','lookupFailures','sourcePaused','total','byDiscipline')
    if any(last[k]!=latest[k] for k in keys) or last.get('lookupReasons')!=latest.get('lookupReasons') or last.get('dailyLevelRecovery')!=latest.get('dailyLevelRecovery'):
        raise ValueError('Latest values differ from history')
    details=latest['regressionDetails']
    if not isinstance(details,list) or len(details)!=latest['total']['lost']+latest['total']['worse']:
        raise ValueError('Inconsistent regression details')
    return {'schemaVersion':1,'checkedAt':latest['checkedAt'],
            'scope':'Attempted TennisExplorer profiles only; repeated profiles across cycles are not unique players',
            'careerHighRefreshHistory':history,'careerHighRefreshAudit':latest,
            'streakPerformance':streak_performance(data,latest)}

def publish(report):
    raw=json.dumps(report,ensure_ascii=False,separators=(',',':')).encode()
    with tempfile.NamedTemporaryFile(dir=OUT.parent,delete=False) as f:
        path=pathlib.Path(f.name)
        try:
            f.write(raw);f.flush();os.fsync(f.fileno())
        except BaseException:
            f.close();path.unlink(missing_ok=True);raise
    try:os.replace(path,OUT)
    finally:path.unlink(missing_ok=True)
    print('TENNIS11_RECOVERY_REPORT cycles=%d bytes=%d'%(len(report['careerHighRefreshHistory']),len(raw)))

def self_test():
    zero={k:0 for k in FIELDS}
    row={'checkedAt':'2025-01-01T00:00:00Z','attemptedProfiles':0,'selectedProfiles':0,
         'lookupSuccesses':0,'lookupFailures':0,'sourcePaused':True,
         'total':dict(zero),'byDiscipline':{'singles':dict(zero),'doubles':dict(zero)}}
    data={'careerHighRefreshHistory':[row],'careerHighRefreshAudit':{**row,'regressionDetails':[]}}
    assert build(data)['schemaVersion']==1
    for bad in ({**data,'careerHighRefreshHistory':[row,row]},
                {**data,'careerHighRefreshAudit':{**row,'lookupFailures':1,'regressionDetails':[]}},
                {**data,'careerHighRefreshAudit':{**row,'regressionDetails':[{}]}}):
        try:build(bad)
        except ValueError:pass
        else:raise AssertionError('Inconsistent report accepted')
    assert build(data)['streakPerformance']['state']=='unavailable'
    latest={**row,'startedAt':'2024-12-31T23:59:00Z','regressionDetails':[]}
    thresholds={str(n):0 for n in (3,6,12,24)}
    empty={'attemptedProfiles':0,'requestedRankFields':0,'resolvedRankFields':0,
           'fullyResolvedProfiles':0,'partiallyResolvedProfiles':0,'unresolvedProfiles':0}
    q={'plannedAt':'2024-12-31T23:58:00Z','attempted':0,'selected':0,
       'dailyCareerHighPriority':{**{k:dict(thresholds) for k in ('profilesByStreakThreshold','selectedByStreakThreshold','attemptedByStreakThreshold')},
          'outcomeByStreakThreshold':{k:dict(empty) for k in thresholds}}}
    assert streak_performance({'profileRecoveryQueue':q},latest)['rows'][0]['resolutionPct'] is None
    q['dailyCareerHighPriority']['selectedByStreakThreshold']['24']=1
    assert streak_performance({'profileRecoveryQueue':q},latest)['state']=='unavailable'
    with_reasons={**row,'lookupReasons':{'success':{},'failure':{}}}
    assert validate_row(with_reasons)==timestamp(row['checkedAt'])
    try:validate_row({**with_reasons,'lookupReasons':{'success':{},'failure':{'timeout':1}}})
    except ValueError:pass
    else:raise AssertionError('Invalid failure counts accepted')
    level={**empty,'eligibleProfiles':1,'selectedProfiles':0,'resolutionPct':None,'lookupReasons':{'success':{},'failure':{}}}
    assert validate_row({**row,'dailyLevelRecovery':{'ITF W15':level}})==timestamp(row['checkedAt'])
    try:validate_row({**row,'dailyLevelRecovery':{'ITF W15':{**level,'selectedProfiles':1}}})
    except ValueError:pass
    else:raise AssertionError('Invalid level selection accepted')
    print('PASS recovery report: paused cycle, duplicate, invalid lookup, regression mismatch')

if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:publish(build(json.loads((ROOT/'dist/career-high.json').read_text())))
