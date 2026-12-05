"""Manual private SportAPI.ai basketball date check. One request, no raw retention.
Documented contract: https://sportapi.ai/docs (Basketball games).
Shared account with football; no recurring requests or production writes.
"""
import datetime as dt
import json,os,pathlib,runpy,sys
from collections import Counter
from urllib.parse import urlencode
from urllib.request import Request,build_opener
from urllib.error import HTTPError

ROOT=pathlib.Path(__file__).resolve().parents[1]
D=runpy.run_path(str(ROOT/'scripts/datasportsapi-basketball-check.py'))
F=runpy.run_path(str(ROOT/'scripts/sportapi-ai-connection-check.py'))
TZ=D['TZ']
BASE='https://sportapi.ai/api/basketball/games/date/'
STATUS={'NS':'notstarted','Q1':'inprogress','Q2':'inprogress','Q3':'inprogress','Q4':'inprogress','H1':'inprogress','H2':'inprogress','HT':'inprogress','OT':'inprogress','FT':'finished','AOT':'finished','POST':'postponed','CANC':'canceled'}
# Only explicitly known competition formats. Other leagues keep their
# provider slot counts without asserting quarters or regulation halves.
REGULATION={'ncaa-men':2,'ncaa-women':4,'nba':4,'wnba':4,'g-league':4,'nbl':4,'euroleague':4,'eurocup':4}

def period_format(home,away,slug,status,total):
    p=[home.get('periods'),away.get('periods')]
    if not total or any(not isinstance(x,list) or not 1<=len(x)<=12 or any(type(v) is not int or not 0<=v<10000 for v in x) for x in p):return 'unavailable'
    if len(p[0])!=len(p[1]) or [sum(x) for x in p]!=total:return 'inconsistent'
    n=REGULATION.get(slug)
    if n is None:return 'consistent_unknown_format'
    if status=='FT':
        if len(p[0])!=n:return 'inconsistent'
    elif status=='AOT':
        if len(p[0])<=n:return 'inconsistent'
        # Regulation and each non-final overtime must end tied.
        if any(sum(p[0][:i])!=sum(p[1][:i]) for i in range(n,len(p[0]))):return 'inconsistent'
    else:return 'unavailable'
    return 'verified_reported_halves' if n==2 else 'verified_quarter_slots'

def normalize(row,day,now):
    if not isinstance(row,dict) or not D['positive'](row.get('id')):return None
    h,a,l=(row.get(k) for k in ('home','away','league'))
    if not all(isinstance(x,dict) and D['positive'](x.get('id')) and D['label'](x.get('name')) for x in (h,a,l)) or h['id']==a['id']:return None
    slug=l.get('slug');season=row.get('season')
    if not isinstance(slug,str) or not slug or not isinstance(season,str) or not season.strip():return None
    key=D['pair'](h['name'],a['name'],l['name'],row.get('start'))
    short=row.get('status')
    if not key or key[0].astimezone(TZ).date().isoformat()!=day or not isinstance(short,str) or short not in STATUS:return None
    if type(row.get('live')) is not bool or row['live']!=(STATUS[short]=='inprogress'):return None
    if short in ('FT','AOT') and key[0]>=now:return None
    updated=D['instant'](row.get('updated_at'))
    total=[h.get('score'),a.get('score')]
    final=D['scores'](total) if short in ('FT','AOT') and all(type(x) is int for x in total) and updated and key[0]<updated<=now else None
    return dict(id=row['id'],key=key,a=D['label'](h['name']),status=STATUS[short],score=final,leagueId=l['id'],slug=slug,periodFormat=period_format(h,a,slug,short,final),boxscoreAdvertised=row.get('has_boxscore') is True,observationVerified=bool(updated and updated<=now))

def report(payload,day,now,canonical,api):
    if not isinstance(payload,dict) or payload.get('success') is not True or payload.get('date')!=day or payload.get('tz')!='Asia/Bangkok' or not isinstance(payload.get('data'),list):raise ValueError('invalid_scope')
    rows=payload['data']
    if len(rows)>3000 or type(payload.get('count')) is not int or payload['count']!=len(rows):raise ValueError('invalid_count')
    ids=Counter(r['id'] for r in rows if isinstance(r,dict) and D['positive'](r.get('id')))
    normalized=[normalize(r,day,now) for r in rows]
    valid=[v for v in normalized if v is not None and ids[v['id']]==1]
    finals=[v for v in valid if v['status']=='finished']
    return {'provider':'SportAPI.ai','dateBangkok':day,'received':len(rows),'validUnique':len(valid),'rejected':sum(v is None for v in normalized),'duplicateRows':sum(n for n in ids.values() if n>1),'distinctLeagues':len({v['leagueId'] for v in valid}),'statusCounts':dict(Counter(v['status'] for v in valid)),'finalStatusRows':len(finals),'validFinalTotals':sum(v['score'] is not None for v in finals),'periodFormatCounts':dict(Counter(v['periodFormat'] for v in finals)),'boxscoreAdvertised':sum(v['boxscoreAdvertised'] for v in valid),'observationVerified':sum(v['observationVerified'] for v in valid),'canonicalComparison':D['compare'](valid,canonical,day),'apiBasketballComparison':D['compare'](valid,api,day),'worldwideCoveragePct':None,'publicationEnabled':False}

def probe(token,day,now,canonical,api,opener=None):
    if not isinstance(token,str) or not token.startswith('sk_live_') or not token.isascii() or any(c.isspace() for c in token):return {'status':'missing_or_invalid_key','requests':0}
    if day!=now.astimezone(TZ).date().isoformat():return {'status':'invalid_date','requests':0}
    try:
        req=Request(BASE+day+'?'+urlencode({'tz':'Asia/Bangkok'}),headers={'X-Api-Key':token,'Accept':'application/json','User-Agent':'Rallybook/1.0'})
        with (opener or build_opener(F['NoRedirect']())).open(req,timeout=20) as res:
            raw=res.read(8_000_001)
            if len(raw)>8_000_000:return {'status':'response_too_large','requests':1}
            quota=F['rate_limits'](res.headers)
            result=report(json.loads(raw),day,now,canonical,api)
        verified=quota.get('dailyLimit')==1000 and quota.get('monthlyLimit')==7000 and type(quota.get('dailyRemaining')) is int and 0<=quota['dailyRemaining']<=1000 and type(quota.get('monthlyRemaining')) is int and 0<=quota['monthlyRemaining']<=7000
        return {'status':'connected' if verified else 'connected_plan_unconfirmed','requests':1,'quotaScope':'shared_account','quotaHeaders':quota,'freePlanHeadersVerified':verified,**result}
    except HTTPError as e:return {'status':{401:'authentication_failed',403:'plan_or_access_restricted',429:'quota_or_rate_limited'}.get(e.code,'http_error'),'httpStatus':e.code,'requests':1,'quotaHeaders':F['rate_limits'](e.headers or {})}
    except (OSError,ValueError,TypeError,AttributeError,TimeoutError):return {'status':'connection_or_validation_failed','requests':1}

def main():
    guard=runpy.run_path(str(ROOT/'scripts/basketball-private-context.py'))['private_main_context']
    if not guard(os.environ,('workflow_dispatch',)):
        print('Trusted private main manual workflow only');return 1
    now=dt.datetime.now(dt.timezone.utc);day=now.astimezone(TZ).date().isoformat()
    out=probe(os.environ.get('SPORTAPI_AI_FREE_KEY'),day,now,D['load_local'](day),D['load_local'](day,True))
    body=json.dumps(out,ensure_ascii=True,indent=2);print(body)
    if p:=os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(p,'a',encoding='utf-8') as f:f.write('### SportAPI.ai basketball (review only)\n\n```json\n'+body+'\n```\n')
    return 0 if out['status']=='connected' else 1

if __name__=='__main__':sys.exit(main())
