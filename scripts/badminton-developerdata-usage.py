"""One non-metered entitlement check for the newly configured DeveloperData key."""
import argparse,datetime as dt,hmac,json,os,re,urllib.request,urllib.error
URL='https://api.badmintonapi.com/v1/usage'
CAP=65536
KEY='DEVELOPERDATA_BADMINTON_API_KEY'
OLD='BADMINTONAPI_FREE_KEY'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def parse(payload):
    if not isinstance(payload,dict):raise ValueError('invalid_response')
    d=payload.get('data',payload)
    if not isinstance(d,dict):raise ValueError('invalid_data')
    plan=d.get('plan')
    if isinstance(plan,dict):plan=plan.get('slug') or plan.get('name')
    plan=plan.casefold().strip() if isinstance(plan,str) else None
    plan={'free key':'free','free':'free','archive':'archive','odds':'odds','live':'live'}.get(plan)
    def safe_counts(field,keys):
        v=d.get(field)
        if not isinstance(v,dict):return {}
        return {k:v[k] for k in keys if type(v.get(k)) is int and 0<=v[k]<=10**9}
    return dict(plan=plan,limits=safe_counts('limits',('minute','day','daily','per_minute','per_day')),
                remaining=safe_counts('remaining',('minute','day','daily','per_minute','per_day','today')),
                calls=safe_counts('calls',('today','month','day','this_month')),
                status='entitlement_observed' if plan else 'response_schema_unconfirmed')
def valid_provider_key(key):
    return bool(re.fullmatch(r'bda_live_[A-Za-z0-9]{40}',key))
def probe(env=None,opener=None,*,existing=False):
    env=os.environ if env is None else env
    key=env.get(KEY,'').strip();old=env.get(OLD,'').strip()
    r=dict(checkedAt=dt.datetime.now(dt.timezone.utc).isoformat(),provider='BadmintonAPI / DeveloperData',
           configured=bool(key),existingKeyConfigured=bool(old),
           sameCredential=hmac.compare_digest(key.encode(),old.encode()) if key and old else None,
           requestsAttempted=0,productionKeyChanged=False,publicationEnabled=False)
    r.update(newKeyFormatMatches=valid_provider_key(key),existingKeyFormatMatches=valid_provider_key(old),checkedCredential='existing' if existing else 'new')
    key=old if existing else key
    if not key:return dict(r,status='not_configured')
    if not valid_provider_key(key):return dict(r,status='provider_credential_format_unconfirmed')
    r['requestsAttempted']=1
    try:
        req=urllib.request.Request(URL,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
        with (opener or urllib.request.build_opener(NoRedirect())).open(req,timeout=15) as resp:
            if resp.status!=200 or resp.geturl()!=URL or resp.headers.get_content_type()!='application/json':return dict(r,status='unexpected_response')
            raw=resp.read(CAP+1)
            if len(raw)>CAP:return dict(r,status='response_too_large')
        return dict(r,**parse(json.loads(raw)))
    except urllib.error.HTTPError as e:return dict(r,status='http_error',httpStatus=e.code)
    except (OSError,ValueError,TypeError):return dict(r,status='connection_or_parse_failed')
def self_test():
    raw={'data':{'key':'private-prefix','plan':'free','limits':{'day':50,'minute':10,'unsafe':'private-key'},'remaining':{'day':48},'calls':{'today':2},'data':'untrusted text'}}
    r=parse(raw)
    assert r['plan']=='free' and r['limits']=={'minute':10,'day':50} and r['remaining']=={'day':48}
    assert 'private' not in json.dumps(r) and 'untrusted' not in json.dumps(r)
    assert parse({'data':{'plan':'secret-string','limits':{'day':True}}})['plan'] is None
    assert probe({})['requestsAttempted']==0
    assert probe({KEY:'invalid key'})['requestsAttempted']==0
    assert probe({KEY:'unrelated-token'})['status']=='provider_credential_format_unconfirmed'
    assert valid_provider_key('bda_live_'+'a'*40) and not valid_provider_key('bda_live_'+'a'*39)
    assert probe({KEY:'bda_live_'+'a'*40},existing=True)['status']=='not_configured'
    print('PASS: entitlement allowlist, missing credential, safe aggregate output and no key disclosure')
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true');g.add_argument('--live-existing',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:
        r=probe(existing=a.live_existing);print(json.dumps(r,sort_keys=True));raise SystemExit(0 if r['status']=='entitlement_observed' else 1)
