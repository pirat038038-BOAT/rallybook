"""Opt-in private capability probes for additional API-Sports sports.
No quote imports or public output; inspect documented endpoints and actual
account access before enabling a separate publisher with confirmed rights.
"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import urllib.request
import urllib.parse
import urllib.error
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
SPORTS=('basketball','volleyball')
LEDGER=ROOT/'data/api-sports-extra-probe-quota.json'
REPORT=ROOT/'data/api-sports-extra-probe-report.json'
CAP=2
def now():return dt.datetime.now(dt.timezone.utc)
def utc_day(t):return t.astimezone(dt.timezone.utc).date().isoformat()
def read(path,default):
 if not path.exists():return default
 return json.loads(path.read_text())
def save(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp')
 tmp.write_text(json.dumps(value,indent=2)+'\n')
 tmp.replace(path)
def plan(ledger,stamp,approved):
 slots=ledger.setdefault('days',{})
 day=slots.setdefault(utc_day(stamp),{})
 selected=[]
 for sport in SPORTS:
  if sport in approved and sport not in day:
   day[sport]=CAP;selected.append(sport)
 return selected
def active():
 if not os.environ.get('API_SPORTS_FREE_KEY'):return []
 return [sport for sport in SPORTS if os.environ.get('API_'+sport.upper()+'_FREE_PROBE_APPROVED')=='yes']
class Stop(Exception):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def fetch(sport,path,params,report,day):
 if sport not in SPORTS or path not in ('/games','/odds'):raise Stop('invalid_endpoint')
 if utc_day(now())!=day:raise Stop('reservation_expired')
 if report['requests']>=CAP:raise Stop('reserved_limit')
 if report.get('remaining') is not None and report['remaining']<=10:raise Stop('provider_reserve_reached')
 report['requests']+=1
 url='https://v1.'+sport+'.api-sports.io'+path+'?'+urllib.parse.urlencode(params)
 req=urllib.request.Request(url,headers={'x-apisports-key':os.environ['API_SPORTS_FREE_KEY'],'Accept':'application/json'})
 try:
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as r:
   raw=r.read(8000001)
   if len(raw)>8000000:raise Stop('response_limit')
   # Explicit free-plan gate: don't spend a second request if quota is unknown.
   limit=r.headers.get('x-ratelimit-requests-limit')
   remaining=r.headers.get('x-ratelimit-requests-remaining')
   if limit!='100' or remaining is None:raise Stop('free_plan_headers_unconfirmed')
   try:report['remaining']=int(remaining)
   except ValueError:raise Stop('invalid_quota_header')
 except urllib.error.HTTPError as e:raise Stop('http_'+str(e.code))
 except (OSError,TimeoutError):raise Stop('connection_error')
 try:p=json.loads(raw)
 except (TypeError,ValueError):raise Stop('invalid_json')
 if not isinstance(p,dict) or p.get('errors') or not isinstance(p.get('response'),list):raise Stop('provider_error_or_invalid_schema')
 return p['response']
def upcoming_game(rows):
 # Select only an explicitly not-started game; never infer a live status.
 for row in rows:
  if not isinstance(row,dict):continue
  status=row.get('status');gid=row.get('id')
  if isinstance(status,dict) and status.get('short')=='NS' and type(gid) is int and gid>0:return gid
 return None
def odds_shape(rows):
 # Counters only: no identifiers, names, bookmaker labels, prices, or raw payload.
 return {'oddsEntries':len(rows),'entriesWithBookmakers':sum(isinstance(r,dict) and isinstance(r.get('bookmakers'),list) and bool(r['bookmakers']) for r in rows),
 'entriesWithSourceUpdateField':sum(isinstance(r,dict) and bool(r.get('update') or r.get('updatedAt')) for r in rows)}
def collect_one(sport,stamp):
 report={'attemptedAt':stamp.isoformat(),'requests':0,'reserved':CAP,'mode':'private_probe','status':'started'}
 day=utc_day(stamp)
 try:
  games=fetch(sport,'/games',{'date':stamp.astimezone(TZ).date().isoformat(),'timezone':'Asia/Bangkok'},report,day)
  report['gameCount']=len(games)
  gid=upcoming_game(games)
  if gid is None:report['status']='no_upcoming_game';return report
  odds=fetch(sport,'/odds',{'game':gid},report,day)
  report.update(odds_shape(odds),status='ok')
 except Stop as e:report.update(status='stopped',reason=str(e))
 except Exception as e:report.update(status='failed',errorType=type(e).__name__)
 return report
def main():
 approved=active()
 if not approved:return
 if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main' or os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook':return
 stamp=now();ledger=read(LEDGER,{'days':{}});selected=plan(ledger,stamp,approved)
 if not selected:return
 save(LEDGER,ledger)
 # Commit and push before any request. Conflict means fail closed.
 def git(*args):subprocess.run(['git',*args],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
 git('config','user.name','rallybook-hourly-bot')
 git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
 git('add',str(LEDGER.relative_to(ROOT)))
 git('commit','-m','Reserve private API-Sports extra capability probes')
 git('push','origin','HEAD:main')
 report=read(REPORT,{'sports':{}})
 for sport in selected:
  if utc_day(now())!=utc_day(stamp):break
  report['sports'][sport]=collect_one(sport,stamp)
  save(REPORT,report)
 print('Private API-Sports capability probe completed; no public quotes imported')
if __name__=='__main__':main()
