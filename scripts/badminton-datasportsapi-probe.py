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
                        ('X-RateLimit-Limit','xLimit'),('X-RateLimit-Remaining','xRemaining'),
                        ('Retry-After','retryAfterSeconds')):
        raw = headers.get(name)
        if isinstance(raw,str) and raw.isascii() and raw.isdecimal() and len(raw)<=10:
            result[field] = int(raw)
    return result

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
        status={401:'authentication_failed',403:'access_denied',429:'rate_limited'}.get(exc.code,'http_error')
        return dict(report,status=status,httpStatus=exc.code,quotaHeaders=quota_headers(exc.headers or {}))
    except (OSError,ValueError,TypeError):
        return dict(report,status='connection_or_json_failed')
    try:
        rows,preview=P['preview']([payload],day,dt.datetime.now(TZ).isoformat(),mode=mode)
    except (ValueError,TypeError,KeyError,AttributeError):
        return dict(report,status='response_validation_failed')
    audit=P['archive_overlap'](rows,day)
    return dict(report,status='preview_ok' if preview['boardComplete'] else 'preview_partial',preview=preview,canonicalOverlap=audit)

def main():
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
    def malformed(req,timeout):return Response(b'{}')
    assert probe('synthetic-secret','full',0,now,malformed)['status']=='response_validation_failed'
    print('PASS: bounded DataSportsAPI probe date scope, one attempt, redacted rate limits and response guards')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
