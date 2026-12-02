"""Manual, read-only connection check using documented free endpoints.
No raw payload retention or publication. No retries or pagination.
"""
import datetime as dt
import json
import os
import urllib.request
import urllib.error
from collections import Counter

BASE='https://api.basketballapi.net/v1'
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None

def request(key,path):
 if path not in ('/usage','/games?per_page=50&date='+dt.datetime.now(dt.timezone.utc).date().isoformat()):
  raise ValueError('endpoint not allowed')
 req=urllib.request.Request(BASE+path,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
 try:
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as resp:
   raw=resp.read(2_000_001)
   if len(raw)>2_000_000:return 'oversized',None
   return 'ok',json.loads(raw)
 except urllib.error.HTTPError as e:
  return {401:'unauthorized',403:'plan_restricted',429:'rate_limited'}.get(e.code,'http_error'),None
 except (OSError,ValueError):return 'response_error',None

def integer(v):return type(v) is int and v>=0

def run(key,fetch=request,today=None):
 report={'provider':'BasketballAPI.net','mode':'manual_read_only','calls':0}
 if not key:return {**report,'status':'missing_secret'}
 status,usage=fetch(key,'/usage');report['calls']+=1
 if status!='ok':return {**report,'status':status}
 data=usage.get('data') if isinstance(usage,dict) else None
 if not isinstance(data,dict):return {**report,'status':'invalid_usage'}
 limits=data.get('limits')
 if data.get('plan')!='Free key' or not isinstance(limits,dict) or limits.get('per_day')!=100 or limits.get('per_minute')!=10 or not integer(data.get('remaining')) or data['remaining']>100:
  return {**report,'status':'free_plan_unconfirmed'}
 report['remainingBefore']=data['remaining']
 if data['remaining']<1:return {**report,'status':'no_remaining_quota'}
 today=today or dt.datetime.now(dt.timezone.utc).date().isoformat()
 status,doc=fetch(key,'/games?per_page=50&date='+today);report['calls']+=1
 if status!='ok':return {**report,'status':status}
 meta=doc.get('meta') if isinstance(doc,dict) else None
 rows=doc.get('data') if isinstance(doc,dict) else None
 if not isinstance(meta,dict) or meta.get('plan')!='Free key' or not isinstance(rows,list) or len(rows)>50:
  return {**report,'status':'invalid_games_response'}
 counts=Counter()
 for r in rows:
  if not isinstance(r,dict):counts['invalid']+=1;continue
  counts['rows']+=1
  if all(isinstance(r.get(k),dict) and isinstance(r[k].get('id'),str) and bool(r[k]['id']) and isinstance(r[k].get('name'),str) and bool(r[k]['name']) for k in ('home','away','competition')):
   counts['identityFields']+=1
  if r.get('status')=='final' and integer(r.get('home_score')) and integer(r.get('away_score')):counts['finalScore']+=1
  if r.get('status')=='scheduled':counts['scheduled']+=1
  if isinstance(r.get('tip_off'),str):counts['kickoffField']+=1
 report.update(status='ok',date=today,pageCounts=dict(counts),hasMore=bool(meta.get('next_cursor') or meta.get('next_page')))
 if integer(meta.get('total')):report['reportedTotal']=meta['total']
 return report

if __name__=='__main__':
 print(json.dumps(run(os.environ.get('BASKETBALLAPI_NET_KEY')),sort_keys=True))
