"""One-request private DataSportsAPI basketball summary comparison.
Aggregate review only: no source rows, credentials, odds or publication.
Contract: https://datasportsapi.com/docs/fixtures/summary/
"""
import datetime as dt
import gzip,json,os,pathlib,runpy,sys,unicodedata
from collections import Counter,defaultdict
from urllib.parse import urlencode
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
BASE='https://api.datasportsapi.com/v2/fixtures/summary'
STATUSES={'notstarted','inprogress','interrupted','willcontinue','postponed','canceled','finished'}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except (AttributeError,TypeError,ValueError):return None

def label(v):
    # Preserve digits and all words: no nickname, reserve or gender stripping.
    if not isinstance(v,str) or not 0<len(v.strip())<=200:return ''
    return ' '.join(unicodedata.normalize('NFKC',v).casefold().split())

def positive(v):return type(v) is int and 0<v<10**18

def pair(a,b,league,start):
    a,b,league=map(label,(a,b,league))
    t=instant(start)
    return (t,tuple(sorted((a,b))),league) if a and b and a!=b and league and t else None

def scores(v):
    if not isinstance(v,list) or len(v)!=2:return None
    if not all(type(x) is int or isinstance(x,str) and x.isascii() and x.isdecimal() and len(x)<=4 for x in v):return None
    v=[int(x) for x in v]
    return v if all(0<=x<10000 for x in v) and v[0]!=v[1] else None

def normalize(row,day):
    if not isinstance(row,dict) or row.get('sport')!='basketball' or not positive(row.get('id')) or row.get('stale') is True:return None
    h,a,l=(row.get(k) for k in ('home','away','league'))
    if not all(isinstance(x,dict) and positive(x.get('id')) and label(x.get('name')) for x in (h,a,l)) or h['id']==a['id']:return None
    key=pair(h['name'],a['name'],l['name'],row.get('startTime'))
    status=row.get('status')
    if not key or key[0].astimezone(TZ).date().isoformat()!=day or not isinstance(status,str) or status not in STATUSES:return None
    total=[row.get('homeScore'),row.get('awayScore')]
    final=scores(total) if status=='finished' and all(type(x) is int for x in total) else None
    return dict(id=row['id'],key=key,a=label(h['name']),status=status,score=final)

def compare(rows,local,day):
    if local is None:return {'status':'archive_unavailable'}
    ids=Counter(r.get('id') for r in local if isinstance(r,dict) and isinstance(r.get('id'),str))
    idx=defaultdict(list)
    for r in local:
        if not isinstance(r,dict) or r.get('date')!=day:continue
        k=pair(r.get('a'),r.get('b'),r.get('competition'),r.get('start'))
        if k and k[0].astimezone(TZ).date().isoformat()==day:idx[k].append(r)
    source_keys=Counter(r['key'] for r in rows)
    c=Counter();matched=set()
    for f in rows:
        candidates=idx.get(f['key'],[])
        if source_keys[f['key']]!=1 or len(candidates)>1:c['ambiguous']+=1;continue
        if not candidates:c['noExactCandidate']+=1;continue
        r=candidates[0];mid=r.get('id')
        if not isinstance(mid,str) or ids[mid]!=1 or r.get('sourceConflicts'):c['blocked']+=1;continue
        matched.add(mid)
        reverse=f['a']!=label(r['a'])
        if f['status']=='finished':
            total=f['score']
            if not total:c['sourceFinalUnverified']+=1;continue
            if reverse:total=total[::-1]
            if r.get('status')=='completed':
                final=scores(r.get('score'))
                winner=1 if final and final[0]>final[1] else 2
                c['equalFinal' if final==total and type(r.get('winner')) is int and r['winner']==winner else 'finalConflict']+=1
            elif r.get('status')=='scheduled' and r.get('score') in (None,[None,None]):c['staleScheduledReview']+=1
            else:c['lifecycleReview']+=1
        elif f['status']=='notstarted' and r.get('status')=='scheduled' and r.get('score') in (None,[None,None]):c['bothScheduled']+=1
        else:c['lifecycleReview']+=1
    return {'status':'review_only','localRows':len(local),'uniqueExactCandidates':len(matched),'counts':dict(c)}

def report(doc,day,canonical,api):
    if not isinstance(doc,dict) or not isinstance(doc.get('data'),list) or not isinstance(doc.get('meta'),dict):raise ValueError('invalid_envelope')
    rows,m=doc['data'],doc['meta']
    if len(rows)>2000 or (m.get('sport'),m.get('date'),m.get('tz'))!=('basketball',day,'Asia/Bangkok') or type(m.get('count')) is not int or m['count']!=len(rows):raise ValueError('invalid_scope')
    # Include malformed duplicates in the veto.
    ids=Counter(r['id'] for r in rows if isinstance(r,dict) and positive(r.get('id')))
    accepted=[v for r in rows if (v:=normalize(r,day)) and ids[v['id']]==1]
    rejected=sum(normalize(r,day) is None for r in rows)
    duplicates=sum(n for n in ids.values() if n>1)
    complete=m.get('complete') is True and m.get('hasNextPage') is False and 'nextCursor' in m and m['nextCursor'] is None and not rejected and not duplicates
    return {'provider':'DataSportsAPI','dateBangkok':day,'received':len(rows),'validUnique':len(accepted),'rejected':rejected,'duplicateRows':duplicates,'completePage':complete,'morePages':bool(m.get('hasNextPage') or m.get('nextCursor')),'statusCounts':dict(Counter(r['status'] for r in accepted)),'validFinishedTotals':sum(r['score'] is not None for r in accepted),'canonicalComparison':compare(accepted,canonical,day),'apiBasketballComparison':compare(accepted,api,day),'worldwideCoveragePct':None,'publicationEnabled':False}

def load_local(day,source=False):
    path=ROOT/'dist'/('basketball-api' if source else 'sports-daily/basketball')/(day+'.json.gz')
    try:
        with gzip.open(path,'rb') as f:raw=f.read(12_000_001)
        if len(raw)>12_000_000:return None
        d=json.loads(raw)
        if d.get('sport')!='basketball' or d.get('date')!=day or not isinstance(d.get('matches'),list):return None
        if source and (d.get('provider')!='API-Basketball' or d.get('sourceOnly') is not True):return None
        return d['matches']
    except (OSError,ValueError,TypeError,AttributeError,EOFError):return None

def probe(key,day,canonical,api,opener=None):
    if not isinstance(key,str) or not key.strip():return {'status':'missing_secret','requests':0}
    try:
        req=Request(BASE+'?'+urlencode({'sport':'basketball','date':day,'tz':'Asia/Bangkok'}),headers={'Authorization':'Bearer '+key.strip(),'Accept':'application/json'})
        with (opener or build_opener(NoRedirect())).open(req,timeout=20) as res:
            raw=res.read(8_000_001)
            if len(raw)>8_000_000:return {'status':'response_too_large','requests':1}
            output=report(json.loads(raw),day,canonical,api)
            quota={}
            for header,name in [('RateLimit-Limit','limit'),('RateLimit-Remaining','remaining'),('X-RateLimit-Limit','xLimit'),('X-RateLimit-Remaining','xRemaining')]:
                v=res.headers.get(header)
                if isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<=10:quota[name]=int(v)
            return {'status':'connected','requests':1,'quotaScope':'shared_account','quotaHeaders':quota,**output}
    except HTTPError as e:return {'status':{401:'authentication_failed',403:'plan_or_access_restricted',429:'quota_or_rate_limited'}.get(e.code,'http_error'),'httpStatus':e.code,'requests':1}
    except (OSError,ValueError,TypeError,AttributeError,TimeoutError):return {'status':'connection_or_validation_failed','requests':1}

def main():
    guard=runpy.run_path(str(ROOT/'scripts/basketball-private-context.py'))['private_main_context']
    if not guard(os.environ,('workflow_dispatch',)):
        print('Trusted private main manual workflow only');return 1
    day=dt.datetime.now(TZ).date().isoformat()
    out=probe(os.environ.get('DATASPORTSAPI_KEY'),day,load_local(day),load_local(day,True))
    body=json.dumps(out,ensure_ascii=True,indent=2)
    print(body)
    if p:=os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(p,'a',encoding='utf-8') as f:f.write('### DataSportsAPI basketball summary (review only)\n\n```json\n'+body+'\n```\n')
    return 0 if out['status']=='connected' else 1

if __name__=='__main__':sys.exit(main())
