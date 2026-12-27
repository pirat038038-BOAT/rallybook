"""Free, read-only account preflight for the supplemental sports collector.
Never publish a body, a key, an account ID, request URL, plan details or exception.
https://oddspapi.io/en/docs/get-account
"""
from datetime import datetime,timezone
import json,os,re,runpy,sys
from pathlib import Path
from urllib.request import Request,build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError

scripts=Path(__file__).resolve().parent
history=runpy.run_path(str(scripts/'extra-history.py'))
policy=runpy.run_path(str(scripts/'badminton-oddspapi-fixtures.py'))['allowed']

def account(key):
    url='https://api.oddspapi.io/v4/account?'+urlencode({'apiKey':key})
    req=Request(url,headers={'User-Agent':'Rallybook/1.0 (account check)','Accept':'application/json'})
    with build_opener(history['NoRedirect']()).open(req,timeout=10) as res:
        if res.status!=200 or res.url!=url:raise ValueError()
        body=res.read(1_000_001)
    if len(body)>1_000_000:raise ValueError()
    return json.loads(body)

def check(env,now,client=account):
    key=env.get('ODDSPAPI_FREE_KEY','').strip()
    if not key:return 'missing_key'
    if not re.fullmatch('[A-Za-z0-9_-]{12,200}',key):return 'invalid_format'
    if not policy(env,now):return 'disabled_by_policy'
    try:
        doc=client(key)
        current=doc['current_subscription_id']
        plans=[row for row in doc['subscriptions'] if current and row.get('subscription_id')==current and row.get('is_active') is True]
        if len(plans)!=1:return 'no_active_plan'
        plan=plans[0]
        if 'price' not in plan or plan['price'] not in (None,0) or plan.get('auto_renew') is True:return 'free_plan_unconfirmed'
        if plan.get('valid_until') and history['instant'](plan['valid_until'])<=now:return 'expired'
        if plan.get('valid_from') and history['instant'](plan['valid_from'])>now:return 'not_started'
        if type(plan.get('request_limit')) is not int or type(plan.get('request_count')) is not int:return 'unknown_quota'
        if plan['request_limit']<=plan['request_count']:return 'quota_exhausted'
        if plan.get('sport_ids') and not set(plan['sport_ids']).intersection(history['SPORTS'].values()):return 'unavailable_sports'
        if plan.get('bookmakers') and not set(plan['bookmakers']).intersection(history['BOOKS']):return 'unavailable_books'
        return 'eligible'
    except HTTPError as error:
        return {401:'unauthorized',403:'access_denied',429:'rate_limited'}.get(error.code,'account_unavailable')
    except Exception:
        return 'account_unavailable'

def run(env):
    approval=env.get('ODDSPAPI_PUBLICATION_APPROVED')=='yes'
    state=check(env,datetime.now(timezone.utc))
    approved='yes' if approval else 'no'
    print('Supplementary odds check:',state,'publication_approved='+approved)
    if env.get('GITHUB_OUTPUT'):
        enabled='yes' if state=='eligible' and approval else 'no'
        with open(env['GITHUB_OUTPUT'],'a') as fh:fh.write('enabled='+enabled+'\n')

if __name__=='__main__':run(os.environ)
