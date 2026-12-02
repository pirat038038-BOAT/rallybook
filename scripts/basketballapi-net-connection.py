"""Manual, read-only connection check using documented free endpoints.
No raw payload retention or publication. No retries or pagination.
"""
import datetime as dt
import json
import os
import pathlib,runpy
import urllib.request
import urllib.error
from collections import Counter

BASE='https://api.basketballapi.net/v1'
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None

def request(key,path):
 # Permit only the current or previous UTC day, including midnight rollover.
 today=dt.datetime.now(dt.timezone.utc).date()
 allowed={'/usage'}|{'/games?per_page=50&date='+(today-dt.timedelta(days=n)).isoformat() for n in (0,1)}
 if path not in allowed:return 'date_or_endpoint_not_allowed',None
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
def safe_id(value,prefix):
 return isinstance(value,str) and value.startswith(prefix) and 3<len(value)<=128 and value[3:].isascii() and value[3:].isalnum()
def kickoff(value):
 if not isinstance(value,str):return None
 try:
  stamp=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
  return stamp if stamp.tzinfo is not None else None
 except ValueError:return None
def within_window(data,today):
 window=data.get('window')
 if window is None:return True
 if not isinstance(window,dict):return False
 try:
  day=dt.date.fromisoformat(today)
  lower=dt.date.fromisoformat(window['from']) if window.get('from') else None
  upper=dt.date.fromisoformat(window['to']) if window.get('to') else None
  return (lower is None or lower<=day) and (upper is None or day<=upper)
 except (ValueError,TypeError):return False

def run(key,fetch=request,today=None):
 report={'provider':'BasketballAPI.net','mode':'manual_test_only','calls':0,'quotaChargedCallsMax':0}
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
 if not within_window(data,today):return {**report,'status':'date_outside_account_window'}
 status,doc=fetch(key,'/games?per_page=50&date='+today);report['calls']+=1
 # /usage is unmetered; a single successful games request can consume one slot.
 report['quotaChargedCallsMax']=1
 if status!='ok':return {**report,'status':status}
 meta=doc.get('meta') if isinstance(doc,dict) else None
 rows=doc.get('data') if isinstance(doc,dict) else None
 if not isinstance(meta,dict) or meta.get('plan')!='Free key' or not isinstance(rows,list) or len(rows)>50:
  return {**report,'status':'invalid_games_response'}
 counts=Counter();ids=Counter();competitions=set();bangkok_days=Counter()
 for r in rows:
  if isinstance(r,dict) and safe_id(r.get('id'),'gm_'):ids[r['id']]+=1
 for r in rows:
  if not isinstance(r,dict):counts['invalid']+=1;continue
  counts['rows']+=1
  if not safe_id(r.get('id'),'gm_'):counts['invalidGameId']+=1;continue
  if ids[r['id']]>1:counts['duplicateGameId']+=1;continue
  if all(isinstance(r.get(k),dict) and safe_id(r[k].get('id'),prefix) and isinstance(r[k].get('name'),str) and bool(r[k]['name'].strip()) for k,prefix in (('home','tm_'),('away','tm_'),('competition','cp_'))) and r['home']['id']!=r['away']['id']:
   counts['identityFields']+=1
   competitions.add(r['competition']['id'])
  else:counts['invalidIdentity']+=1
  if r.get('date')==today:counts['venueDateMatchesQuery']+=1
  else:counts['venueDateMissingOrMismatch']+=1
  state=r.get('status')
  if state=='final':
   if integer(r.get('home_score')) and integer(r.get('away_score')) and r['home_score']!=r['away_score']:counts['finalScore']+=1
   else:counts['invalidFinalScore']+=1
  elif state=='scheduled':counts['scheduled']+=1
  elif state=='no_result':counts['noResult']+=1
  else:counts['unknownStatus']+=1
  tip=kickoff(r.get('tip_off'))
  if tip:
   counts['kickoffField']+=1
   # Provider date is the venue day, not the Bangkok day.
   bangkok_days[tip.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()]+=1
  else:counts['invalidKickoff']+=1
 report.update(status='ok',queryVenueDate=today,pageCounts=dict(counts),bangkokDayCounts=dict(bangkok_days),distinctCompetitions=len(competitions),hasMore=bool(meta.get('next_cursor') or meta.get('next_page')))
 if integer(meta.get('total')):report['reportedTotal']=meta['total']
 return report

def main():
 guard=runpy.run_path(str(pathlib.Path(__file__).with_name('basketball-private-context.py')))['private_main_context']
 if not guard(os.environ,('workflow_dispatch',)):
  raise SystemExit('Private main manual basketball capability check required')
 print(json.dumps(run(os.environ.get('BASKETBALLAPI_NET_KEY')),sort_keys=True))

if __name__=='__main__':main()
