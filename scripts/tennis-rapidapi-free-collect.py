"""Bounded Tennis API REST collector. Never publishes to the existing site.

Requires confirmed free hard limit and exclusive use of the subscription
by this workflow. A durable reservation on main precedes every request.
Provider response storage requires separate permission. No retries.
"""
import datetime as dt
import json
import math
import os
import pathlib
import re
import runpy
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
LEDGER=ROOT/'data/tennis-rapidapi-free-quota.json'
REPORT=ROOT/'tennis-rapidapi-private-output'
P=runpy.run_path(str(ROOT/'scripts/tennis-rapidapi-probe.py'))
UTC=dt.timezone.utc
CAP=48
HOURLY=2
MAX_BYTES=4_000_000
HOST=P['HOST']
PREFIX='/tennis/v2/'

def now():
    return dt.datetime.now(UTC)

def stamp(value):
    if not isinstance(value,str):
        raise ValueError('invalid timestamp')
    t=dt.datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError('timezone required')
    return t.astimezone(UTC)

def reserve_slots(ledger,t,wanted):
    if ledger.get('version')!=1 or not isinstance(ledger.get('reservations'),list):
        raise ValueError('invalid ledger')
    kept=[]
    for row in ledger['reservations']:
        at=stamp(row['at'])
        n=row['count']
        if type(n) is not int or not 1<=n<=HOURLY or at>t:
            raise ValueError('invalid reservation')
        if at>t-dt.timedelta(hours=24):
            kept.append(row)
    if ledger.get('blockedUntil') and stamp(ledger['blockedUntil'])>t:
        return 0
    total=sum(r['count'] for r in kept)
    hour=sum(r['count'] for r in kept if stamp(r['at'])>t-dt.timedelta(hours=1))
    n=max(0,min(wanted,CAP-total,HOURLY-hour))
    if n:
        kept.append({'at':t.isoformat(),'count':n,'run':os.environ.get('GITHUB_RUN_ID'),
                     'attempt':os.environ.get('GITHUB_RUN_ATTEMPT')})
        ledger['reservations']=kept
    return n

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True,timeout=30,stderr=subprocess.DEVNULL).strip()

def save_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    tmp.replace(path)

def push_ledger(ledger,reason):
    local=git('rev-parse','HEAD')
    if not re.fullmatch('[a-f0-9]{40}',local) or git('ls-remote','--exit-code','origin','refs/heads/main').split()!=[local,'refs/heads/main']:
        raise RuntimeError('main advanced; fail closed')
    save_json(LEDGER,ledger)
    git('config','user.name','rallybook-hourly-bot')
    git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
    git('add',str(LEDGER.relative_to(ROOT)))
    git('commit','-m',reason)
    git('push','origin','HEAD:main')

def upcoming(t,page=1,group='singles',ahead=1):
    day=t.astimezone(ZoneInfo('Asia/Bangkok')).date()
    return ('upcoming',PREFIX+'upcoming/matches',{
        'dateFrom':(day-dt.timedelta(days=1)).isoformat(),
        'dateTo':(day+dt.timedelta(days=ahead)).isoformat(),
        'group':group,'page':page,'limit':500,'includeAll':'true',
        'include':'preMatchOdds,fixtureDetails,metadata'})

def plan(t,manual=False):
    # Six live blocks; eighteen upcoming blocks per 24 hours. Rank pages
    # rotate by UTC date, result pages and future dates share remaining slots.
    if manual:
        return [upcoming(t,ahead=0)]
    h=t.hour
    day=t.date()
    if h%4==0:
        return [('live',PREFIX+'extend/api/events/live',{}),('live_odds',None,{})]
    first=upcoming(t,page=1+(h//4)%3,ahead=1)
    if h%4==1:
        second=('results',PREFIX+('atp' if (h//4)%2==0 else 'wta')+'/results/'+(day-dt.timedelta(days=(h//8)%2)).isoformat(),
                {'pageNo':1,'pageSize':500,'filter':'PlayerGroup:both'})
    elif h%4==2:
        tour='atp' if (h//4)%2==0 else 'wta'
        page=1+(day.toordinal()+h//8)%4
        second=('rankings',PREFIX+tour+'/ranking/singles',{'pageNo':page,'pageSize':500})
    elif (h//4)%2==0:
        second=upcoming(t,page=1+(h//8)%3,group='doubles',ahead=2)
    else:
        second=('prematch_odds',None,{})
    return [first,second]

def quota(headers):
    result={}
    for name in ('x-ratelimit-requests-limit','x-ratelimit-requests-remaining','x-ratelimit-requests-reset',
                 'x-rate-limit-rapid-free-plans-hard-limit-limit','x-rate-limit-rapid-free-plans-hard-limit-remaining',
                 'x-rate-limit-rapid-free-plans-hard-limit-reset'):
        v=headers.get(name)
        if isinstance(v,str) and re.fullmatch('[0-9]{1,12}',v):
            result[name]=int(v)
    return result

def sufficient(q):
    # Unknown or unexpectedly small remaining quota stops the batch.
    return q.get('x-ratelimit-requests-remaining',0)>2 and q.get('x-rate-limit-rapid-free-plans-hard-limit-remaining',0)>2

def get(path,params,key):
    if not path or not path.startswith(PREFIX) or '?' in path or '..' in path or '://' in path:
        raise ValueError('invalid endpoint')
    url='https://'+HOST+path
    if params:url+='?'+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,headers={'X-RapidAPI-Key':key,'X-RapidAPI-Host':HOST,'Accept':'application/json'})
    with urllib.request.build_opener(P['NoRedirect']()).open(req,timeout=20) as r:
        q=quota(r.headers)
        if r.headers.get('x-rapidapi-mock-response','').lower()=='true':
            raise ValueError('mock response')
        raw=r.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError('response too large')
    return json.loads(raw),q

def live_ids(payload):
    if not isinstance(payload,dict) or payload.get('success') is not True or not isinstance(payload.get('results'),list):
        raise ValueError('invalid live response')
    ids=[]
    for row in payload['results']:
        if not isinstance(row,dict) or row.get('status')!='InPlay' or row.get('tourType') not in ('atp','wta'):
            continue
        # Stable live matchKey is different from live event ID; do not use
        # deprecated matchId or numeric fixture ID for live odds.
        key=row.get('matchKey')
        eid=P['ident'](row.get('id'))
        if eid and isinstance(key,str) and re.fullmatch(r'[0-9]+-[0-9]+-[0-9]+-[0-9]+',key):
            ids.append(eid)
    counts=Counter(ids)
    return sorted(k for k,n in counts.items() if n==1)

def candidate_matches(payload,t):
    rows=payload.get('matches',[])
    found=[]
    for row in rows:
        if not isinstance(row,dict) or row.get('type') not in ('atp','wta'):continue
        key=row.get('liveMatchId')
        if not isinstance(key,str) or not re.fullmatch(r'[0-9]+-[0-9]+-[0-9]+-[0-9]+',key):continue
        a,b,tour,round_id=map(int,key.split('-'))
        if min(a,b,tour)<=0 or a==b:continue
        if (P['ident'](P['obj'](row.get('player1')).get('id')),P['ident'](P['obj'](row.get('player2')).get('id')),P['ident'](P['obj'](row.get('tournament')).get('id')))!=(a,b,tour):continue
        if str(row.get('roundId'))!=str(round_id):continue
        try:
            start=stamp(row['date'].replace('Z','+00:00'))
        except (KeyError,ValueError,TypeError,AttributeError):continue
        if not t<=start<=t+dt.timedelta(hours=48):continue
        o=P['obj'](row.get('odds'))
        missing=not (P['price'](o.get('k1')) and P['price'](o.get('k2')) and P['price'](o.get('kf1')) and P['price'](o.get('kf2')))
        found.append((row['type'],key,missing))
    counts=Counter((x[0],x[1]) for x in found)
    return sorted((x for x in found if counts[x[:2]]==1),key=lambda x:(not x[2],x[0],x[1]))

def prematch_summary(payload,key):
    if not isinstance(payload.get('odds'),list):raise ValueError('invalid odds array')
    a,b,tour,round_id=map(int,key.split('-'))
    counts=Counter()
    for row in payload['odds']:
        if not isinstance(row,dict):continue
        if {P['ident'](row.get('id1_o')),P['ident'](row.get('id2_o'))}!={a,b}:continue
        if P['ident'](row.get('id_t_o'))!=tour or str(row.get('id_r_o'))!=str(round_id):continue
        unit={'Marathonbet':'games','Pinnacle':'sets'}.get(row.get('bookmaker'))
        if not unit or str(row.get('id_b_o'))!=('1' if unit=='games' else '2'):continue
        counts['verifiedBookmakerRows']+=1
        if all(P['price'](row.get(k)) for k in ('k1','k2')):counts['moneylinePairs']+=1
        try:
            total=float(row.get('total'))
            if math.isfinite(total) and total>0 and row.get('totalUnit')==unit and all(P['price'](row.get(k)) for k in ('ktb','ktm')):counts[unit+'TotalPairs']+=1
        except (ValueError,TypeError):pass
        try:
            x,y=float(row.get('f1')),float(row.get('f2'))
            if math.isfinite(x) and math.isfinite(y) and abs(x+y)<1e-8 and row.get('handicapUnit')==unit and all(P['price'](row.get(k)) for k in ('kf1','kf2')):counts[unit+'HandicapPairs']+=1
        except (ValueError,TypeError):pass
        if all(P['price'](row.get(k)) for k in ('k20','k21','k12','k02')):counts['completeBestOfThreeCorrectScoreRows']+=1
        if all(P['price'](row.get(k)) for k in ('k30','k31','k32','k23','k13','k03')):counts['completeBestOfFiveCorrectScoreRows']+=1
    return {'rowsReturned':len(payload['odds']),**dict(counts),'quoteTimestampVerified':False,'canonicalCoveragePct':None}

def summarize(kind,payload,t):
    if not isinstance(payload,dict) or payload.get('error') or payload.get('success') is False:
        raise ValueError('unexpected response')
    if kind=='upcoming':
        day=t.astimezone(ZoneInfo('Asia/Bangkok')).date()
        return P['summarize'](payload,day)
    if kind in ('results','rankings'):
        rows=payload.get('data')
        if not isinstance(rows,list):
            raise ValueError('missing data array')
        return {'rowsReturned':len(rows),'hasNextPage':payload.get('hasNextPage') if type(payload.get('hasNextPage')) is bool else None}
    if kind=='live':
        ids=live_ids(payload)
        return {'rowsReturned':len(payload['results']),'uniqueInPlayIds':len(ids)}
    if kind=='live_odds':
        groups=payload.get('result')
        if not isinstance(groups,dict):
            raise ValueError('invalid odds response')
        # Count stored pairs only, without mapping them into canonical A/B.
        pairs=fresh=0
        for books in groups.values():
            if not isinstance(books,dict):continue
            for row in books.values():
                if not isinstance(row,dict) or row.get('oddType')!='inplay' or not all(P['price'](row.get(k)) for k in ('od1','od2')):continue
                pairs+=1
                try:
                    if isinstance(row.get('addTime'),bool):continue
                    seconds=float(row.get('addTime'))
                    age=t.timestamp()-seconds
                    if 0<=age<=3600:fresh+=1
                except (TypeError,ValueError,OverflowError):pass
        return {'storedInPlayPairs':pairs,'timestampWithin60Minutes':fresh,'canonicalCoveragePct':None}
    raise ValueError('unknown endpoint family')

def main():
    report={'attemptedAt':now().isoformat(),'reserved':0,'requests':0,'endpoints':[],
            'publicationReady':False,'status':'disabled'}
    key=os.environ.get('TENNIS_API_FREE_KEY')
    if not key or os.environ.get('TENNIS_API_FREE_HARD_LIMIT_CONFIRMED')!='true':
        print(json.dumps(report))
        return
    manual=os.environ.get('TENNIS_API_MANUAL')=='true'
    if not manual and os.environ.get('TENNIS_API_FREE_AUTOMATION_APPROVED')!='true':
        print(json.dumps(report));return
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise RuntimeError('main workflow only')
    t=now()
    ledger=json.loads(LEDGER.read_text()) if LEDGER.exists() else {'version':1,'reservations':[]}
    tasks=plan(t,manual)
    n=reserve_slots(ledger,t,len(tasks))
    report['reserved']=n
    if not n:
        report['status']='no_safe_quota_slot'
        save_json(REPORT/'summary.json',report);print(json.dumps(report));return
    # Spend all reserved slots even if a request fails or the run is cancelled.
    push_ledger(ledger,'Reserve free Tennis API requests')
    live=[];candidates=[];blocked=False
    for i,(kind,path,params) in enumerate(tasks[:n]):
        if now()-t>dt.timedelta(minutes=5):break
        if kind=='live_odds':
            if not live:break
            path=PREFIX+'extend/api/event/recent-odds/get/'+str(live[(t.toordinal()+t.hour//4)%len(live)])
            params={'inplay':'true'}
        if kind=='prematch_odds':
            if not candidates:break
            tour,match_key,_=candidates[(t.toordinal()+t.hour//4)%len(candidates)]
            path=PREFIX+'matches/'+match_key+'/odds'
            params={'type':tour,'source':'today'}
        if i:time.sleep(1)
        report['requests']+=1
        try:
            data,q=get(path,params,key)
            evidence=prematch_summary(data,match_key) if kind=='prematch_odds' else summarize(kind,data,now())
            report['endpoints'].append({'family':kind,'status':'observed','quota':q,**evidence})
            if kind=='live':live=live_ids(data)
            if kind=='upcoming':candidates=candidate_matches(data,now())
            if os.environ.get('TENNIS_API_PRIVATE_STORAGE_APPROVED')=='true':
                save_json(REPORT/('response-'+str(i)+'.json'),{'family':kind,'endpoint':path,'params':params,'retrievedAt':now().isoformat(),'payload':data})
            if not sufficient(q):
                blocked=True
                report['stopReason']='low_or_unconfirmed_provider_quota'
                break
        except urllib.error.HTTPError as e:
            report['endpoints'].append({'family':kind,'status':'failed','httpStatus':e.code})
            blocked=e.code in (401,403,429)
            break
        except Exception as e:
            report['endpoints'].append({'family':kind,'status':'failed','errorType':type(e).__name__})
            break
    report['status']='observed' if any(x['status']=='observed' for x in report['endpoints']) else 'failed'
    if blocked:
        # Conservative hold if actual provider allowance cannot be verified.
        ledger['blockedUntil']=(now()+dt.timedelta(hours=24)).isoformat()
        try:push_ledger(ledger,'Pause free Tennis API after quota or access warning')
        except Exception:report['backoffPersistence']='failed; hard-limit confirmation remains mandatory'
    save_json(REPORT/'summary.json',report)
    print(json.dumps(report))

def self_test():
    t=dt.datetime(2026,12,1,8,tzinfo=UTC)
    ledger={'version':1,'reservations':[]}
    assert reserve_slots(ledger,t,2)==2
    assert reserve_slots(ledger,t,2)==0
    assert reserve_slots(ledger,t+dt.timedelta(minutes=59),2)==0
    assert reserve_slots(ledger,t+dt.timedelta(hours=1),2)==2
    full={'version':1,'reservations':[{'at':(t-dt.timedelta(hours=i,minutes=1)).isoformat(),'count':2} for i in range(24)]}
    assert reserve_slots(full,t,2)==0
    assert reserve_slots(full,t+dt.timedelta(hours=1),2)==2
    assert reserve_slots({'version':1,'reservations':[],'blockedUntil':(t+dt.timedelta(hours=1)).isoformat()},t,2)==0
    assert len(plan(t))==2 and len(plan(t,True))==1
    assert {k for h in range(24) for k,_,_ in plan(t.replace(hour=h))}=={'upcoming','results','rankings','live','live_odds','prematch_odds'}
    assert not sufficient({}) and not sufficient({'x-ratelimit-requests-remaining':2,'x-rate-limit-rapid-free-plans-hard-limit-remaining':200})
    assert sufficient({'x-ratelimit-requests-remaining':10,'x-rate-limit-rapid-free-plans-hard-limit-remaining':200})
    ev={'id':'42','tourType':'atp','status':'InPlay','matchKey':'1-2-3-4'}
    assert live_ids({'success':True,'results':[ev]})==[42]
    assert live_ids({'success':True,'results':[ev,ev]})==[]
    assert live_ids({'success':True,'results':[{**ev,'matchKey':None,'matchId':'1-2-3-4'}]})==[]
    quote={'od1':'1.9','od2':'2.0','oddType':'inplay','addTime':str(int(t.timestamp())-60)}
    payload={'success':True,'result':{'Full Time Result':{'Book A':quote,'Book B':{**quote,'addTime':str(int(t.timestamp())-7200)},'Book C':{**quote,'oddType':'pre'}}}}
    assert summarize('live_odds',payload,t)=={'storedInPlayPairs':2,'timestampWithin60Minutes':1,'canonicalCoveragePct':None}
    assert summarize('results',{'data':[],'hasNextPage':False},t)=={'rowsReturned':0,'hasNextPage':False}
    o={'id1_o':'2','id2_o':'1','id_t_o':'3','id_r_o':4,'id_b_o':'1','bookmaker':'Marathonbet','k1':2,'k2':1.8,'total':22.5,'totalUnit':'games','ktb':1.9,'ktm':1.9,'f1':-2.5,'f2':2.5,'handicapUnit':'games','kf1':1.9,'kf2':1.9}
    pm=prematch_summary({'odds':[o,{**o,'id_t_o':'9'}]},'1-2-3-4')
    assert pm['verifiedBookmakerRows']==1 and pm['gamesTotalPairs']==1 and pm['gamesHandicapPairs']==1
    assert 'setsTotalPairs' not in pm and not pm['quoteTimestampVerified']
    print('PASS free Tennis API collector quota, rotation, identity, quote shape and header guards')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:self_test()
    else:main()
