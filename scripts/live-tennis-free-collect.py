"""Private diagnostic collector for Live Tennis API's direct FREE key.
Reference: https://docs.livetennisapi.com/reference.html
No paid endpoints, public writes, or automatic subscriptions.
"""
import datetime as dt
import json
import os
import pathlib
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'live-tennis-private-output'
BASE='https://api.livetennisapi.com/api/public/v1'
TZ=ZoneInfo('Asia/Bangkok')
CAP=96
LIMIT=200

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def obj(x):return x if isinstance(x,dict) else {}
def integer(x):return type(x) is int and x>=0
def ident(x):return integer(x) and x>0
def named(x):return isinstance(x,str) and bool(x.strip())
def instant(x):
    try:
        if not isinstance(x,str):return None
        t=dt.datetime.fromisoformat(x.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except ValueError:return None

def usage(data):
    limits=obj(data.get('limits')); today=obj(data.get('today'))
    calls,errors,remaining=(today.get(k) for k in ('calls','errors','remaining_day'))
    if data.get('tier')!='free' or data.get('base_tier')!='free' or limits.get('per_day')!=100:
        raise ValueError('free tier not confirmed')
    if not all(integer(v) for v in (calls,errors,remaining)) or errors>calls or remaining!=max(0,100-(calls-errors)):
        raise ValueError('unknown daily balance')
    return {'servedToday':calls-errors,'providerRemaining':remaining,'safeRemaining':max(0,CAP-(calls-errors))}

def get(path,params,key):
    # Strict endpoint allowlist; never request history, markets or model APIs.
    if path not in ('/usage','/fixtures','/matches','/players','/tournaments') and not re.fullmatch(r'/players/[1-9][0-9]*',path):
        raise ValueError('route not allowed')
    if path=='/matches' and params.get('status') not in ('live','upcoming'):raise ValueError('status not allowed')
    req=urllib.request.Request(BASE+path+('?' +urllib.parse.urlencode(params) if params else ''),
        headers={'X-API-Key':key,'Accept':'application/json'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as r:
        raw=r.read(8_000_001)
    if len(raw)>8_000_000:raise ValueError('response too large')
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('error'):raise ValueError('unexpected response')
    return data

def unique_rows(data):
    rows=data.get('data')
    if not isinstance(rows,list):raise ValueError('missing list')
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and ident(r.get('id')))
    valid=[r for r in rows if isinstance(r,dict) and ident(r.get('id')) and ids[r['id']]==1]
    meta=obj(data.get('meta'))
    return valid,{'rowsReturned':len(rows),'validRows':len(valid),'rejectedRows':len(rows)-len(valid),
                  'providerCount':meta.get('count') if integer(meta.get('count')) else None}

def fields_report(counts,fields,n):
    return {'fieldsPresent':{k:counts[k] for k in fields},'fieldsMissing':{k:n-counts[k] for k in fields},
            'coveragePct':{k:round(100*counts[k]/n,2) if n else None for k in fields}}

def fixtures(data):
    rows,report=unique_rows(data)
    fields=('tournament','round_code','surface','gender','is_qualifying','player1_id','player2_id','player1_name','player2_name','match_id','start_time')
    counts=Counter(); dates=Counter(); tours=Counter(); statuses=Counter()
    for r in rows:
        start=instant(r.get('start_time'))
        dates[start.astimezone(TZ).date().isoformat() if start else 'unknown_local_date']+=1
        if named(r.get('tour')):tours[r['tour']]+=1
        if r.get('status') in ('scheduled','live','finished','cancelled','postponed'):statuses[r['status']]+=1
        for k in fields:
            v=r.get(k)
            ok=ident(v) if k.endswith('_id') else type(v) is bool if k=='is_qualifying' else start is not None if k=='start_time' else named(v)
            if ok:counts[k]+=1
    return {**report,**fields_report(counts,fields,len(rows)),'byBangkokDate':dict(dates),'byRawTour':dict(tours),
            'statusCounts':dict(statuses),'scope':'one_page; date_only_not_converted; no canonical mapping'}

def matches(data):
    rows,report=unique_rows(data)
    fields=('tournament','tier','surface','round_code','gender','draw','scheduled_time','score')
    counts=Counter(); tiers=Counter(); dates=Counter()
    for r in rows:
        start=instant(r.get('scheduled_time'))
        dates[start.astimezone(TZ).date().isoformat() if start else 'unknown_local_date']+=1
        if named(r.get('tier')):tiers[r['tier']]+=1
        for k in fields:
            v=r.get(k)
            ok=start is not None if k=='scheduled_time' else isinstance(v,dict) and bool(v) if k=='score' else named(v)
            if ok:counts[k]+=1
    return {**report,**fields_report(counts,fields,len(rows)),'byTier':dict(tiers),'byBangkokDate':dict(dates),
            'scope':'one_page; score_presence_not_result_validation'}

def catalogue(data):
    rows=data.get('data')
    if not isinstance(rows,list):raise ValueError('missing catalogue')
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and named(r.get('id')))
    valid=[r for r in rows if isinstance(r,dict) and named(r.get('id')) and ids[r['id']]==1]
    fields=('name','tour','country','city','surface','category')
    c=Counter(k for r in valid for k in fields if named(r.get(k)))
    return {'rowsReturned':len(rows),'validRows':len(valid),**fields_report(c,fields,len(valid))}

def profile(data,pid):
    if data.get('id')!=pid:raise ValueError('player ID mismatch')
    fields=('name','country','birth_date','height','hand','ranking')
    return {'playerIdentityConfirmed':True,'fieldPresence':{k:data.get(k) is not None for k in fields},'scope':'current_profile_only'}

def collect(key,manual=False):
    report={'status':'started','requests':0,'usageChecks':0,'endpoints':[],'publicationReady':False}
    # Usage calls are quota-exempt per provider. Recheck actual daily balance
    # before every data call, including when other clients use this key.
    def call(path,params,kind):
        report['usageChecks']+=1
        balance=usage(get('/usage',{},key))
        report['balance']=balance
        if balance['safeRemaining']<1:return None
        report['requests']+=1
        payload=get(path,params,key)
        summary=fixtures(payload) if kind=='fixtures' else matches(payload) if kind in ('live','upcoming') else catalogue(payload) if kind=='tournaments' else profile(payload,int(path.rsplit('/',1)[-1]))
        report['endpoints'].append({'family':kind,**summary})
        return payload
    try:
        # Four data calls per scheduled run maximum, 24 hourly runs normally.
        # The provider's hard daily cap is authoritative; no retry on refusal.
        f=call('/fixtures',{'limit':LIMIT,'offset':0},'fixtures')
        if f is None:report['status']='quota_reserved';return report
        if manual:report['status']='observed';return report
        live=call('/matches',{'status':'live','limit':LIMIT,'offset':0},'live')
        if live is None:report['status']='partial';return report
        u=call('/matches',{'status':'upcoming','limit':LIMIT,'offset':0},'upcoming')
        if u is None:report['status']='partial';return report
        rows=f.get('data',[])
        count=obj(f.get('meta')).get('count')
        if integer(count) and count>LIMIT and len(rows)==LIMIT:
            call('/fixtures',{'limit':LIMIT,'offset':LIMIT},'fixtures')
        else:
            hour=dt.datetime.now(dt.timezone.utc).hour
            ids=sorted({r[k] for r in rows if isinstance(r,dict) for k in ('player1_id','player2_id') if ident(r.get(k))})
            if ids and hour%3:call('/players/'+str(ids[hour%len(ids)]),{},'profile')
            else:call('/tournaments',{'limit':LIMIT,'offset':0},'tournaments')
        report['status']='observed'
    except urllib.error.HTTPError as e:
        report.update(status='failed',httpStatus=e.code)
    except Exception as e:
        report.update(status='failed',errorType=type(e).__name__)
    return report

def main():
    key=os.environ.get('LIVE_TENNIS_API_FREE_KEY')
    if not key:report={'status':'disabled','reason':'missing_key','requests':0}
    elif os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise SystemExit('main workflow only')
    else:report=collect(key,os.environ.get('LIVE_TENNIS_MANUAL')=='true')
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report))
    if report['status']=='failed':raise SystemExit(1)

def self_test():
    u={'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':10,'errors':2,'remaining_day':92}}
    assert usage(u)['safeRemaining']==88
    for bad in ({**u,'tier':'pro'},{**u,'today':{'calls':10,'errors':2,'remaining_day':99}}):
        try:usage(bad)
        except ValueError:pass
        else:raise AssertionError('unsafe quota accepted')
    row={'id':1,'start_time':'2026-12-01T18:00:00Z','is_qualifying':False,'player1_id':12,'player2_id':13,'surface':'hard'}
    f=fixtures({'data':[row,{'id':2,'start_time':None}]})
    assert f['byBangkokDate']=={'2026-12-02':1,'unknown_local_date':1}
    assert f['fieldsPresent']['is_qualifying']==1
    assert fixtures({'data':[row,row]})['validRows']==0
    assert matches({'data':[]})['coveragePct']['tier'] is None
    assert catalogue({'data':[{'id':'event','country':'THA'}]})['fieldsPresent']['country']==1
    assert profile({'id':1,'name':'Example'},1)['playerIdentityConfirmed']
    print('PASS Live Tennis FREE quota and schema checks')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:self_test()
    else:main()
