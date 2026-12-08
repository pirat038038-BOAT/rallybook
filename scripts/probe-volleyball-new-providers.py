"""Manual-only, read-only capability probe; never print URLs, keys or raw feeds."""
import datetime as dt
import json
import os
import urllib.request
import urllib.parse
import urllib.error
from zoneinfo import ZoneInfo

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def fetch(base,params):
    try:
        url=base+'?'+urllib.parse.urlencode(params)
        req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'Rallybook-capability-check/1'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=25) as response:
            raw=response.read(8_000_001)
            if len(raw)>8_000_000:return 'response_too_large',None
            return 'ok',json.loads(raw)
    except urllib.error.HTTPError as e:
        return 'http_'+str(e.code),None
    except Exception:
        return 'network_or_invalid_json',None

def valid_price(v):
    if type(v) not in (int,float,str):return False
    try:return 1<float(v)<100000
    except (ValueError,OverflowError):return False

def volleyball_summary(fixtures,odds):
    ids={str(r['event_key']) for r in fixtures if isinstance(r,dict) and type(r.get('event_key')) in (str,int)}
    complete=set();books=set()
    for mid,markets in odds.items():
        if mid not in ids or not isinstance(markets,dict):continue
        market=markets.get('Home/Away')
        if not isinstance(market,dict):continue
        a,b=market.get('Home'),market.get('Away')
        if not isinstance(a,dict) or not isinstance(b,dict):continue
        for name in a.keys()&b.keys():
            if isinstance(name,str) and name.strip().casefold() not in ('','unknown','n/a','-','null','none','not disclosed','not_disclosed','tbd','undefined') and valid_price(a[name]) and valid_price(b[name]):
                complete.add(mid);books.add(name.strip().casefold())
    return {'uniqueFixtures':len(ids),'fixturesWithNamedPair':len(complete),'distinctBookmakers':len(books),'fixturesWithSetScores':sum(isinstance(r,dict) and isinstance(r.get('scores'),list) and bool(r['scores']) for r in fixtures)}

def api_result(payload,kind):
    if not isinstance(payload,dict):return 'invalid_schema',None
    if payload.get('success') not in (1,'1',True):
        # The documented error envelope contains message codes. Only emit
        # fixed classifications, never provider text, parameters or keys.
        known={'201':'required_parameter_missing','1004':'invalid_api_key','1005':'method_not_in_plan','1006':'plan_expired'}
        codes=set()
        for field in ('message','messages','errors'):
            value=payload.get(field)
            if isinstance(value,dict):value=[value]
            if isinstance(value,list):
                for item in value:
                    if isinstance(item,dict) and type(item.get('code')) in (str,int):
                        code=str(item['code'])
                        if code in known:codes.add(code)
        return (known[next(iter(codes))] if len(codes)==1 else 'provider_error'),None
    result=payload.get('result')
    return ('ok',result) if isinstance(result,kind) else ('invalid_schema',None)

def probe():
    local=dt.datetime.now(ZoneInfo('Asia/Bangkok'));day=local.date().isoformat()
    start=dt.datetime.combine(local.date(),dt.time(),local.tzinfo)
    end=start+dt.timedelta(days=1)
    report={'date':day,'checkedAt':local.isoformat(),'purpose':'Private capability test; not published price coverage','providers':{}}
    key=os.environ.get('ODDSPAPI_API_KEY')
    p={'status':'not_configured','requests':0};report['providers']['OddsPapi']=p
    if key:
        status,data=fetch('https://api.oddspapi.io/v4/fixtures',{'apiKey':key,'sportId':23,'from':start.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),'to':end.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
        p.update(status=status,requests=1)
        if status=='ok':
            if isinstance(data,list) and all(isinstance(r,dict) and r.get('sportId')==23 for r in data):
                rows=[r for r in data if isinstance(r.get('fixtureId'),str) and r['fixtureId']]
                p.update(uniqueFixtures=len({r['fixtureId'] for r in rows}),advertisedOddsFixtures=len({r['fixtureId'] for r in rows if r.get('hasOdds') is True}))
            else:p['status']='invalid_schema'
    key=os.environ.get('VOLLEYBALL_DATA_API_KEY')
    p={'status':'not_configured','requests':0};report['providers']['API-Volleyball.com']=p
    if key:
        base='https://api.api-volleyball.com/volleyball/'
        status,data=fetch(base,{'APIkey':key,'method':'get_fixtures','date_start':day,'date_stop':day,'timezone':'Asia/Bangkok'})
        if status=='ok':status,data=api_result(data,list)
        p.update(status=status,requests=1)
        if status=='ok':
            p.update(volleyball_summary(data,{}))
            if data:
                second,odds=fetch(base,{'APIkey':key,'method':'get_odds','date_start':day,'date_stop':day})
                if second=='ok':second,odds=api_result(odds,dict)
                p.update(oddsStatus=second,requests=2)
                if second=='ok':p.update(volleyball_summary(data,odds))
    return report

def self_test():
    rows=[{'event_key':1,'scores':[{}]},{'event_key':2,'scores':[]}]
    odds={'1':{'Home/Away':{'Home':{'Book':'1.8'},'Away':{'Book':'2.1'}}},'2':{'Home/Away':{'Home':{'A':'1.7'},'Away':{'B':'2'}}},'3':{'Home/Away':{'Home':{'Book':2},'Away':{'Book':2}}}}
    assert volleyball_summary(rows,odds)=={'uniqueFixtures':2,'fixturesWithNamedPair':1,'distinctBookmakers':1,'fixturesWithSetScores':1}
    assert api_result({'error':'1'},list)==('provider_error',None)
    for code,reason in [('201','required_parameter_missing'),('1004','invalid_api_key'),('1005','method_not_in_plan'),('1006','plan_expired')]:
        assert api_result({'error':'1','messages':[{'code':code,'message':'never echo'}]},list)==(reason,None)
    assert api_result({'error':'1','messages':[{'code':'1004'},{'code':'1006'}]},list)==('provider_error',None)
    assert api_result({'error':'1','message':'secret'},list)==('provider_error',None)
    assert api_result({'success':1,'result':{}},list)==('invalid_schema',None)
    assert api_result({'success':1,'result':[]},list)==('ok',[])
    print('PASS offline capability probe; no network calls')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    elif sys.argv[1:]==['--probe']:print(json.dumps(probe(),ensure_ascii=False,indent=2))
    else:raise SystemExit('Specify --self-test or --probe')
