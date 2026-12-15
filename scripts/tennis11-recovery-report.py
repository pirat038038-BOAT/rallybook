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
    return t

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
    if any(last[k]!=latest[k] for k in keys):
        raise ValueError('Latest values differ from history')
    details=latest['regressionDetails']
    if not isinstance(details,list) or len(details)!=latest['total']['lost']+latest['total']['worse']:
        raise ValueError('Inconsistent regression details')
    return {'schemaVersion':1,'checkedAt':latest['checkedAt'],
            'scope':'Attempted TennisExplorer profiles only; repeated profiles across cycles are not unique players',
            'careerHighRefreshHistory':history,'careerHighRefreshAudit':latest}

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
    print('PASS recovery report: paused cycle, duplicate, invalid lookup, regression mismatch')

if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:publish(build(json.loads((ROOT/'dist/career-high.json').read_text())))
