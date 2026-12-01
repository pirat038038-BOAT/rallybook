"""Manual, private BALLDONTLIE free-tier basketball capability probe.
Only documented zero-cost endpoints. Never publish provider data or print keys.
The workflow has no deployment, billing, subscription, or repository-write action.
"""
import datetime as dt
import json,os,time,urllib.request,urllib.parse,urllib.error
from zoneinfo import ZoneInfo

BASE='https://api.balldontlie.io'
TZ=ZoneInfo('Asia/Bangkok')
CAP=4
INTERVAL=16
# NCAA standings require conference_id and season. Use the actual conference
# returned by the free conferences endpoint, not guessed IDs.
SCOPES={'nba':('/v1','games'),'wnba':('/wnba/v1','games'),
        'ncaab':('/ncaab/v1','standings'),'ncaaw':('/ncaaw/v1','standings')}
class Stop(Exception):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def plan(scope,stamp):
 if scope not in SCOPES:raise Stop('invalid_scope')
 base,kind=SCOPES[scope]
 # Only two calendar dates around the Thai day; provider dates can be UTC.
 today=stamp.astimezone(TZ).date()
 dates=[today.isoformat(),(today-dt.timedelta(days=1)).isoformat()]
 jobs=[('teams',base+'/teams',{}),('players',base+'/players',{'per_page':25})]
 if kind=='games':jobs.append(('games',base+'/games',{'dates[]':dates,'per_page':100}))
 else:jobs.append(('conferences',base+'/conferences',{}))
 return jobs
def fetch(path,params,key):
 url=BASE+path+'?'+urllib.parse.urlencode(params,doseq=True)
 req=urllib.request.Request(url,headers={'Authorization':key,'Accept':'application/json'})
 try:
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as response:
   raw=response.read(4000001)
   if len(raw)>4000000:raise Stop('response_limit')
 except urllib.error.HTTPError as e:
  raise Stop({401:'unauthorized_or_tier_restricted',403:'forbidden',429:'rate_limited'}.get(e.code,'http_'+str(e.code))) from None
 except (OSError,TimeoutError):raise Stop('connection_error') from None
 try:payload=json.loads(raw)
 except (TypeError,ValueError):raise Stop('invalid_json') from None
 if not isinstance(payload,dict) or not isinstance(payload.get('data'),list):raise Stop('invalid_schema')
 return payload
def valid_id(row):
 return isinstance(row,dict) and type(row.get('id')) is int and row['id']>0
def summary(label,payload):
 rows=payload['data'];meta=payload.get('meta');meta=meta if isinstance(meta,dict) else {}
 out={'status':'ok' if rows else 'empty','received':len(rows),'nextPage':type(meta.get('next_cursor')) is int}
 if label in ('teams','players','games','conferences'):
  out['validIds']=sum(valid_id(r) for r in rows)
 if label=='games':
  out['withQuarterFields']=sum(isinstance(r,dict) and all(type(r.get(k)) is int for k in ('home_q1','home_q2','home_q3','home_q4','visitor_q1','visitor_q2','visitor_q3','visitor_q4')) for r in rows)
 if label=='standings':
  out['withWinLoss']=sum(isinstance(r,dict) and type(r.get('wins')) is int and type(r.get('losses')) is int and valid_id(r.get('team')) for r in rows)
 return out
def probe(scope,key,stamp,request=fetch,sleep=time.sleep):
 jobs=plan(scope,stamp);report={'provider':'BALLDONTLIE','scope':scope,'checkedAt':stamp.isoformat(),'requests':0,'mode':'private_probe','endpoints':{}}
 if not key:report['status']='missing_secret';return report
 while jobs and report['requests']<CAP:
  label,path,params=jobs.pop(0)
  if report['requests']:sleep(INTERVAL)
  report['requests']+=1
  try:payload=request(path,params,key)
  except Stop as e:
   report['endpoints'][label]={'status':str(e)}
   # Do not retry, switch plans, or bypass the provider's access decision.
   report['status']='stopped';return report
  report['endpoints'][label]=summary(label,payload)
  if label=='conferences':
   ids=sorted({r['id'] for r in payload['data'] if valid_id(r)})
   if ids:
    # NCAA uses start year of season (e.g. 2026 for 2026-27).
    local=stamp.astimezone(TZ);year=local.year if local.month>=7 else local.year-1
    jobs.append(('standings',SCOPES[scope][0]+'/standings',{'conference_id':ids[0],'season':year}))
 report['status']='completed';return report
def main():
 if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_EVENT_NAME')!='workflow_dispatch' or os.environ.get('GITHUB_REF')!='refs/heads/main' or os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook':
  raise SystemExit('Manual main-branch capability probe only')
 scope=os.environ.get('BDL_SCOPE','')
 if scope not in SCOPES:raise SystemExit('Invalid scope')
 report=probe(scope,os.environ.get('BALLDONTLIE_FREE_KEY'),dt.datetime.now(dt.timezone.utc))
 # Only aggregated counters; no raw responses or provider IDs in logs.
 print(json.dumps(report,ensure_ascii=True,indent=2))
 if report['status']=='missing_secret':raise SystemExit('Configure BALLDONTLIE_FREE_KEY first')
if __name__=='__main__':main()
