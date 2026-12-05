"""Bounded manual DataSportsAPI check. No retries, credentials or raw payload in reports."""
import datetime as dt
import json
import os
import pathlib
import runpy
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
BASE = 'https://api.datasportsapi.com/v2/fixtures'
MAX_BYTES = 8_000_000
P = runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-datasportsapi-preview.py')))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def requested_date(offset, now):
    if type(offset) is not int or not -7 <= offset <= 7 or now.tzinfo is None:
        raise ValueError('invalid_date_scope')
    return (now.astimezone(TZ).date()+dt.timedelta(days=offset)).isoformat()

def quota_headers(headers):
    # Only known numeric values. Do not print arbitrary provider header values.
    result = {}
    for name, field in (('RateLimit-Limit','limit'),('RateLimit-Remaining','remaining'),
                        ('RateLimit-Reset','resetSeconds'),
                        ('X-RateLimit-Limit','xLimit'),('X-RateLimit-Remaining','xRemaining'),
                        ('Retry-After','retryAfterSeconds')):
        raw = headers.get(name)
        if isinstance(raw,str) and raw.isascii() and raw.isdecimal() and len(raw)<=10:
            result[field] = int(raw)
    return result

ERROR_CODES = {
    401: {'unauthorized':'authentication_failed'},
    403: {'endpoint_not_in_plan':'endpoint_not_in_plan',
          'history_not_in_plan':'history_not_in_plan',
          'ip_not_allowed':'ip_not_allowed'},
    429: {'quota_exceeded':'quota_exceeded','rate_limited':'rate_limited'},
}

def error_status(exc):
    fallback={401:'authentication_failed',403:'access_denied',429:'rate_limited'}.get(exc.code,'http_error')
    try:
        body=exc.read(16385)
        if len(body)>16384:return fallback
        value=json.loads(body)
        error=value.get('error')
        code=error.get('code') if isinstance(error,dict) else None
        return ERROR_CODES.get(exc.code,{}).get(code,fallback) if isinstance(code,str) else fallback
    except (OSError,ValueError,TypeError,AttributeError):
        return fallback

def quota_advice(headers, now, status):
    # Quota is account-wide, not a separate allocation for each sport.
    info={'scope':'shared_account','automaticRequestsEnabled':False,
          'planningDailyLimit':100,'planningRequestsPerMinute':10}
    remaining=headers.get('remaining')
    if remaining is not None:info['remaining']=remaining
    waits=[]
    if status in ('rate_limited','quota_exceeded'):
        waits.append(max(60,headers.get('retryAfterSeconds',0)))
    if remaining==0 or status=='quota_exceeded':
        midnight=dt.datetime.combine(now.astimezone(dt.timezone.utc).date()+dt.timedelta(days=1),dt.time(),tzinfo=dt.timezone.utc)
        waits.append(headers.get('resetSeconds',max(1,int((midnight-now).total_seconds()))))
    if waits:
        info['notBefore']=(now+dt.timedelta(seconds=max(1,*waits))).astimezone(dt.timezone.utc).isoformat()
    return info

def coverage_scope(preview,audit):
    # A partial response is useful positive evidence, not evidence of
    # absence. Later pages may also introduce ambiguity; this is not a
    # guaranteed lower bound. Never turn unmatched rows into missing fixtures.
    complete=preview.get('boardComplete') is True
    report={'providerBoardComplete':complete,
            'scope':'observed_archive_vs_received_provider_rows',
            'worldwideCoveragePct':None,
            'unmatchedInterpretation':'no_exact_match_in_complete_provider_response' if complete else 'not_observed_in_partial_response'}
    if audit.get('status')!='review_only':
        return dict(report,status='archive_unavailable',archiveOverlapPct=None)
    fields=('verified','ambiguous','blocked','noExactCandidate')
    def valid_counts(c):
        return isinstance(c,dict) and all(type(c.get(k)) is int and c[k]>=0 for k in ('rows',)+fields) and c['rows']==sum(c[k] for k in fields)
    counts=audit.get('archiveOverlap')
    if not valid_counts(counts) or counts['rows']!=audit.get('archiveRows'):
        return dict(report,status='invalid_audit_counts',archiveOverlapPct=None)
    def percent(c):
        return round(100*c['verified']/c['rows'],2) if c['rows'] else None
    report.update(status='observed' if complete else 'partial_observation',
                  archiveOverlapPct=percent(counts),
                  archiveRows=counts['rows'],verifiedArchiveRows=counts['verified'],
                  unobservedOrUnmatchedRows=counts['noExactCandidate'])
    groups=audit.get('archiveOverlapByTournament')
    if not isinstance(groups,list) or not all(valid_counts(g) for g in groups):
        return report
    if any(sum(g[k] for g in groups)!=counts[k] for k in ('rows',)+fields):
        return report
    # Review priority is based on actual observed gaps, not an inferred
    # global match count. Never sum overlapping field recovery categories.
    priorities=[]
    for g in groups:
        if not all(isinstance(g.get(k),str) for k in ('competition','country','gender','discipline')):continue
        if not all(type(g.get(k)) is int and 0<=g[k]<=g['verified'] for k in ('metadataRecoveryRows','gameRecoveryRows','finalStatusReviewRows')):continue
        if not g['rows']-g['verified'] and not any(g[k] for k in ('metadataRecoveryRows','gameRecoveryRows','finalStatusReviewRows')):continue
        priorities.append({k:g[k] for k in ('competition','country','gender','discipline','rows','verified','ambiguous','blocked','noExactCandidate','metadataRecoveryRows','gameRecoveryRows','finalStatusReviewRows')}|{'archiveOverlapPct':percent(g)})
    # Distinct non-verified rows first; deterministic tie-break by label.
    priorities.sort(key=lambda g:(-(g['rows']-g['verified']),-g['gameRecoveryRows'],-g['finalStatusReviewRows'],-g['metadataRecoveryRows'],g['competition'],g['country'],g['gender'],g['discipline']))
    report['tournamentReviewPriority']=priorities[:20]
    report['tournamentGroupsWithReviewNeeds']=len(priorities)
    return report

def probe(key, mode, offset, now=None, opener=None):
    now = now or dt.datetime.now(TZ)
    day = requested_date(offset, now)
    if mode not in ('full','summary'):
        raise ValueError('invalid_mode')
    report = dict(date=day,mode=mode,requestsAttempted=0,publicationEnabled=False)
    if not isinstance(key,str) or not key.strip():
        return dict(report,status='missing_credential')
    endpoint = BASE+('/summary' if mode=='summary' else '')
    query = urllib.parse.urlencode({'sport':'badminton','date':day,'tz':'Asia/Bangkok'})
    req = urllib.request.Request(endpoint+'?'+query,headers={'Authorization':'Bearer '+key.strip(),'Accept':'application/json'})
    report['requestsAttempted']=1
    try:
        with (opener or urllib.request.build_opener(NoRedirect()).open)(req,timeout=25) as response:
            report['httpStatus']=response.status
            report['quotaHeaders']=quota_headers(response.headers)
            if response.status != 200:
                return dict(report,status='http_error')
            body=response.read(MAX_BYTES+1)
            if len(body)>MAX_BYTES:
                return dict(report,status='response_too_large')
            payload=json.loads(body)
    except urllib.error.HTTPError as exc:
        status=error_status(exc)
        headers=quota_headers(exc.headers or {})
        return dict(report,status=status,httpStatus=exc.code,quotaHeaders=headers,quotaAdvice=quota_advice(headers,now,status))
    except (OSError,ValueError,TypeError):
        return dict(report,status='connection_or_json_failed')
    try:
        rows,preview=P['preview']([payload],day,dt.datetime.now(TZ).isoformat(),mode=mode)
    except (ValueError,TypeError,KeyError,AttributeError):
        return dict(report,status='response_validation_failed')
    audit=P['archive_overlap'](rows,day)
    status='preview_ok' if preview['boardComplete'] else 'preview_partial'
    # The next integration decision must be based on usable provider rows
    # and unique, verified recovery opportunities, not HTTP success alone.
    if not preview['accepted']:
        readiness='no_usable_fixtures'
    elif audit.get('status')!='review_only':
        readiness='archive_unavailable'
    elif not preview['boardComplete']:
        readiness='partial_board_review_only'
    elif audit.get('ambiguousPreviewRows') or audit.get('blockedIdentityRows'):
        readiness='identity_review_required'
    elif audit.get('rowsWithVerifiedMetadataRecovery') or audit.get('resultReview',{}).get('possibleGameScoreRecovery'):
        readiness='verified_field_dry_run_available'
    elif audit.get('uniqueExactPairs') or audit.get('existingSourceRows'):
        readiness='exact_overlap_no_verified_field_gain'
    else:
        readiness='unmatched_fixture_review_required'
    return dict(report,status=status,preview=preview,canonicalOverlap=audit,coverageScope=coverage_scope(preview,audit),quotaAdvice=quota_advice(report.get('quotaHeaders',{}),now,status),integrationReadiness=readiness)

def trusted_manual_context(env):
    return all(env.get(k)==v for k,v in {
        'GITHUB_ACTIONS':'true',
        'GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook',
        'GITHUB_REF':'refs/heads/main',
        'GITHUB_EVENT_NAME':'workflow_dispatch',
        'DATASPORTSAPI_REPOSITORY_PRIVATE':'true',
    }.items())

def main():
    if not trusted_manual_context(os.environ):
        print('Trusted private main manual workflow only')
        return 1
    try:
        report=probe(os.environ.get('DATASPORTSAPI_KEY',''),os.environ.get('FIXTURE_MODE') or 'full',int(os.environ.get('DATE_OFFSET') or '0'))
    except (ValueError,TypeError):
        report={'status':'invalid_configuration','requestsAttempted':0,'publicationEnabled':False}
    safe=json.dumps(report,indent=2,ensure_ascii=True)
    print(safe)
    path=os.environ.get('GITHUB_STEP_SUMMARY')
    if path:
        with open(path,'a',encoding='utf-8') as f:
            f.write('### DataSportsAPI badminton preview\n\n```json\n'+safe+'\n```\n')
    return 0 if report['status'] in ('preview_ok','preview_partial') else 1

def self_test():
    import io
    now=dt.datetime.fromisoformat('2026-12-02T00:30:00+07:00')
    assert requested_date(-1,now)=='2026-12-01'
    assert requested_date(7,now)=='2026-12-09'
    for invalid in (-8,8,True):
        try:requested_date(invalid,now)
        except ValueError:pass
        else:raise AssertionError('Invalid date scope')
    calls=[]
    def missing(*args,**kwargs):raise AssertionError('unexpected network')
    assert probe('', 'full', 0, now, missing)['requestsAttempted']==0
    def blocked(req,timeout):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url,429,'private raw message',{'Retry-After':'120','RateLimit-Remaining':'0','X-RateLimit-Limit':'not a number'},None)
    r=probe('synthetic-secret','summary',1,now,blocked)
    assert r['status']=='rate_limited' and len(calls)==1 and r['quotaHeaders']=={'remaining':0,'retryAfterSeconds':120}
    assert 'synthetic-secret' not in json.dumps(r) and 'private raw message' not in json.dumps(r)
    assert calls[0].startswith(BASE+'/summary?') and 'date=2026-12-03' in calls[0]
    class Response(io.BytesIO):
        status=200
        headers={'RateLimit-Remaining':'99'}
    def good(req,timeout):
        payload={'data':[],'meta':{'date':'2026-12-02','sport':'badminton','tz':'Asia/Bangkok','count':0,'complete':True,'nextCursor':None}}
        return Response(json.dumps(payload).encode())
    r=probe('synthetic-secret','full',0,now,good)
    assert r['status']=='preview_ok' and r['preview']['accepted']==0 and r['quotaHeaders']['remaining']==99
    assert r['integrationReadiness']=='no_usable_fixtures' and not r['publicationEnabled']
    def malformed(req,timeout):return Response(b'{}')
    assert probe('synthetic-secret','full',0,now,malformed)['status']=='response_validation_failed'
    def denied(req,timeout):
        body=io.BytesIO(json.dumps({'error':{'code':'history_not_in_plan','message':'private raw message'}}).encode())
        raise urllib.error.HTTPError(req.full_url,403,'denied',{},body)
    r=probe('synthetic-secret','full',-7,now,denied)
    assert r['status']=='history_not_in_plan' and 'private raw message' not in json.dumps(r)
    def exhausted(req,timeout):
        body=io.BytesIO(b'{"error":{"code":"quota_exceeded"}}')
        raise urllib.error.HTTPError(req.full_url,429,'blocked',{'RateLimit-Remaining':'0','RateLimit-Reset':'7200','Retry-After':'120'},body)
    r=probe('synthetic-secret','summary',0,now,exhausted)
    assert r['status']=='quota_exceeded' and r['quotaAdvice']['scope']=='shared_account'
    assert dt.datetime.fromisoformat(r['quotaAdvice']['notBefore'])==now+dt.timedelta(hours=2)
    assert r['requestsAttempted']==1 and not r['quotaAdvice']['automaticRequestsEnabled']
    trusted={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook',
             'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch',
             'DATASPORTSAPI_REPOSITORY_PRIVATE':'true'}
    assert trusted_manual_context(trusted)
    for k in trusted:
        assert not trusted_manual_context(dict(trusted,**{k:'other'}))
    assert not trusted_manual_context({})
    # Observed overlap is neither global coverage nor proof of absence.
    c={'rows':4,'verified':1,'ambiguous':1,'blocked':0,'noExactCandidate':2}
    group=dict(c,competition='Synthetic Open',country='',gender='men',discipline='singles',metadataRecoveryRows=1,gameRecoveryRows=1,finalStatusReviewRows=0)
    a={'status':'review_only','archiveRows':4,'archiveOverlap':c,'archiveOverlapByTournament':[group]}
    partial=coverage_scope({'boardComplete':False},a)
    assert partial['status']=='partial_observation' and partial['archiveOverlapPct']==25
    assert partial['worldwideCoveragePct'] is None and partial['unmatchedInterpretation']=='not_observed_in_partial_response'
    assert partial['tournamentReviewPriority'][0]['noExactCandidate']==2
    full=coverage_scope({'boardComplete':True},a)
    assert full['status']=='observed' and full['unmatchedInterpretation']=='no_exact_match_in_complete_provider_response'
    assert coverage_scope({},dict(a,archiveRows=5))['status']=='invalid_audit_counts'
    assert 'tournamentReviewPriority' not in coverage_scope({},dict(a,archiveOverlapByTournament=[]))
    assert coverage_scope({}, {'status':'archive_unavailable'})['archiveOverlapPct'] is None
    empty={k:0 for k in c}
    assert coverage_scope({'boardComplete':True},dict(a,archiveRows=0,archiveOverlap=empty,archiveOverlapByTournament=[]))['archiveOverlapPct'] is None
    print('PASS: observed coverage scope, partial responses and tournament review priorities')
    print('PASS: bounded DataSportsAPI probe date scope, one attempt, redacted rate limits, trusted context and response guards')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
