"""Optional API-Football: bounded private probe; publication requires explicit rights.
No paid subscription, no retries, no primary fixture/result edits. All calls are
reserved and pushed before network access inside the serialized main workflow.
"""
import datetime as dt, gzip, json, os, pathlib, re, runpy, subprocess, sys, time
import urllib.request, urllib.error, urllib.parse
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]; D=ROOT/'dist'
LIFECYCLE=runpy.run_path(str(ROOT/'scripts/api-lifecycle.py'))
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
read,save,instant,number=M['read'],M['save'],M['instant'],M['number']
LEDGER=ROOT/'data/api-football-quota.json'
REPORT=ROOT/'data/api-football-last-attempt.json'
TICKET=pathlib.Path(os.environ.get('RUNNER_TEMP','/tmp'))/'rallybook-api-football-ticket.json'
CACHE=ROOT/'data/api-football-fixtures.json'
CURSOR=ROOT/'data/api-football-cursor.json'
CAP=90; BASE='https://v3.football.api-sports.io'
TZ=ZoneInfo('Asia/Bangkok')
def now():return dt.datetime.now(dt.timezone.utc)
def day(t):return t.astimezone(dt.timezone.utc).date().isoformat()
def hour(t):return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H')
def approved():return os.environ.get('API_FOOTBALL_FREE_AND_PUBLICATION_APPROVED')=='yes'
def plan_slots(ledger,t,public):
 slots=ledger.setdefault('slots',{});key=hour(t)
 if key in slots:return 0
 used=sum(v for k,v in slots.items() if k.startswith(day(t)))
 # Before approval one private diagnostic request per UTC day at most.
 count=min(3 if public else max(0,1-used),max(0,CAP-used))
 if count:slots[key]=count
 return count
def daily_quota_gate(t,public):
 # Private diagnostic and lifecycle/permission policy remain unchanged.
 if not public:return {'skip':False,'reason':'private_probe_unchanged'}
 try:
  gate=runpy.run_path(str(ROOT/'scripts/football-v101072-archive-first-gate.py'))
  result=gate['for_date'](D,t)
 except Exception:result={'skip':False,'reason':'gate_unavailable'}
 print('API_FOOTBALL_DAILY_GATE '+json.dumps(result,sort_keys=True),flush=True)
 return result
def reserve():
 TICKET.unlink(missing_ok=True)
 if not LIFECYCLE['request_allowed']('api_sports',os.environ,now()):return
 if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':return
 t=now();last=read(REPORT,{})
 if last.get('blockedDay')==day(t):return
 if daily_quota_gate(t,approved())['skip']:return
 ledger=read(LEDGER,{'slots':{}})
 count=plan_slots(ledger,t,approved())
 if not count:return
 save(LEDGER,ledger)
 def git(*a):subprocess.run(['git',*a],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
 git('config','user.name','rallybook-hourly-bot');git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
 git('add',str(LEDGER.relative_to(ROOT)));git('commit','-m','Reserve API-Football free quota');git('push','origin','HEAD:main')
 save(TICKET,{'hour':hour(t),'count':count,'public':approved(),'run':os.environ.get('GITHUB_RUN_ID'),'attempt':os.environ.get('GITHUB_RUN_ATTEMPT')})
class Stop(Exception):
 def __init__(self,reason,block=False):self.reason=reason;self.block=block
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def fetch(path,params,report):
 # Minimum 7 seconds between calls, no retries, no secret in URL.
 last=report.get('_last',0);time.sleep(max(0,7-(time.monotonic()-last)))
 if hour(now())!=report['hour']:raise Stop('reservation_expired')
 if not LIFECYCLE['request_allowed']('api_sports',os.environ,now()):raise Stop('lifecycle_policy')
 if report['requests']>=report['reserved']:raise Stop('reserved_limit')
 if report.get('remaining') is not None and report['remaining']<=10:raise Stop('provider_reserve_reached')
 report['requests']+=1;report['_last']=time.monotonic()
 req=urllib.request.Request(BASE+path+'?'+urllib.parse.urlencode(params),headers={'x-apisports-key':os.environ['API_SPORTS_FREE_KEY'],'Accept':'application/json'})
 try:
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as r:
   raw=r.read(24000001)
   if len(raw)>24000000:raise Stop('response_limit')
   remaining=r.headers.get('x-ratelimit-requests-remaining')
   if remaining is not None:
    try:report['remaining']=int(remaining)
    except ValueError:raise Stop('invalid_quota_header')
   limit=r.headers.get('x-ratelimit-requests-limit')
   if limit is not None and limit!='100':raise Stop('unexpected_plan_limit',True)
 except urllib.error.HTTPError as e:raise Stop('http_'+str(e.code),e.code in (401,403,429))
 except (OSError,TimeoutError):raise Stop('connection_error')
 try:p=json.loads(raw)
 except (ValueError,TypeError):raise Stop('invalid_json')
 if not isinstance(p,dict):raise Stop('invalid_schema')
 if p.get('errors'):raise Stop('provider_error',True)
 if not isinstance(p.get('response'),list):raise Stop('invalid_response')
 return p
def source_fixture(x):
 try:
  f=x['fixture'];teams=x['teams'];league=x['league']
  if not f['id'] or not all(isinstance(v,str) and v.strip() for v in (teams['home']['name'],teams['away']['name'],league['name'])):return None
  t=instant(f['date'])
  if not t:return None
  return {'id':str(f['id']),'home':teams['home']['name'],'away':teams['away']['name'],'league':league['name'],'kickoff_utc':t.isoformat(),'leagueId':str(league['id'])}
 except (KeyError,TypeError,ValueError):return None
def normalized_quote(bet,value,source,row,book,stamp,updated):
 name=str(bet.get('name','')).casefold().strip();label=str(value.get('value','')).strip()
 q={'phase':'prematch','fixture_id':source['id'],'ts':updated.isoformat(),'odds_dec':value.get('odd'),'suspended':False,'group_name':'','label':label}
 # Reuse the strict, orientation-aware market normalizer for explicit
 # full-match market types only; no guessed alternatives or period scopes.
 if name in ('match winner','match result'):
  q.update(group_name='Full Time Result',label=label)
 elif name=='double chance':
  q.update(group_name='Double Chance',label={'home/draw':'1X','draw/away':'X2','home/away':'12'}.get(label.casefold().replace(' ',''),label))
 elif name in ('goals over/under','total goals'):
  m=re.fullmatch(r'(Over|Under)\s+(\d+(?:\.\d+)?)',label,re.I)
  if not m:return None
  q.update(group_name='Goals Over/Under',side=m[1],line=m[2])
 elif name=='asian handicap':
  m=re.fullmatch(r'(Home|Away)\s+([+-]?\d+(?:\.\d+)?)',label,re.I)
  if not m:return None
  q.update(group_name='Asian Handicap',side=m[1],handicap=m[2])
 elif name=='correct score':q.update(group_name='Correct Score')
 elif name in ('odd/even','goals odd/even','total goals odd/even'):q.update(group_name='Odd/Even')
 else:return None
 r=M['market_row'](q,source,row,'football',stamp)
 if not r:return None
 # API-Football's update is a snapshot timestamp, not last price movement.
 return {**r,'provider':'API-Football','source':'https://www.api-football.com/',
  'bookmaker':book,'quotedAt':None,'checkedAt':updated.isoformat(),
  'observationBasis':'provider_snapshot_update','sourceSelectionId':str(bet.get('id',''))+':'+label}
def import_page(payload,fixtures,primary,stamp,dist=D):
 source_counts=Counter(f['id'] for f in fixtures)
 sources={f['id']:f for f in fixtures if source_counts[f['id']]==1}
 dates={r['id']:r['date'] for r in primary}
 additions=defaultdict(list);counts=Counter()
 _,proposals,_=M['resolve_board'](list(sources.values()),primary,'football',{})
 for item in payload['response']:
  if not isinstance(item,dict):continue
  fid=str((item.get('fixture') or {}).get('id',''));counts['sourceFixtures']+=1
  f=sources.get(fid)
  if not f:counts['missingFixtureIdentity']+=1;continue
  # The odds entry must agree with the fixture registry itself.
  league=item.get('league') or {};fixture=item.get('fixture') or {}
  if str(league.get('id',''))!=f['leagueId'] or instant(fixture.get('date'))!=instant(f['kickoff_utc']):
   counts['identityConflict']+=1;continue
  row=proposals.get(fid)
  if not row:counts['unmatched']+=1;continue
  updated=instant(item.get('update'))
  if not updated or updated>stamp:counts['invalidUpdate']+=1;continue
  counts['matched']+=1
  for bm in item.get('bookmakers') or []:
   book=bm.get('name')
   if not isinstance(book,str) or not book.strip():continue
   for bet in bm.get('bets') or []:
    for v in bet.get('values') or []:
     r=normalized_quote(bet,v,f,row,book.strip(),stamp,updated)
     if r:additions[dates[row['id']]].append(r);counts['accepted']+=1
 for date,records in additions.items():
  p=dist/'odds-history/football'/(date+'.json.gz');doc=read(p,{'sport':'football','date':date,'records':[]})
  def key(r):return json.dumps({k:v for k,v in r.items() if k!='downloadedAt'},sort_keys=True)
  seen={key(r) for r in doc['records']};added=0
  for r in records:
   k=key(r)
   if k not in seen:doc['records'].append(r);seen.add(k);added+=1
  if added and len(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))<=5*1024*1024:
   doc['records'].sort(key=lambda r:(r['matchId'],r['market'],str(r.get('line')),r['selection'],r['checkedAt']))
   save(p,doc);counts['newRecords']+=added
 return dict(counts)
def collect():
 ticket=read(TICKET,{});TICKET.unlink(missing_ok=True)
 if not ticket or not os.environ.get('API_SPORTS_FREE_KEY'):return
 t=now()
 if ticket.get('hour')!=hour(t) or ticket.get('run')!=os.environ.get('GITHUB_RUN_ID') or ticket.get('attempt')!=os.environ.get('GITHUB_RUN_ATTEMPT'):return
 public=approved() and ticket.get('public') is True
 report={'attemptedAt':t.isoformat(),'hour':hour(t),'reserved':ticket['count'],'requests':0,'mode':'approved_supplement' if public else 'private_probe','status':'started'}
 date=t.astimezone(TZ).date().isoformat()
 try:
  if not public:
   p=fetch('/odds',{'date':date,'timezone':'Asia/Bangkok','page':1},report)
   # No names, fixture IDs, bookmaker quotes or raw payload saved in probe.
   report.update(status='ok',results=len(p['response']),pages=(p.get('paging') or {}).get('total'))
  else:
   gate=daily_quota_gate(t,public)
   if gate['skip']:
    report.update(status='skipped',reason=gate['reason'],dailyCoverageGate=gate)
    return
   cache=read(CACHE,{})
   at=instant(cache.get('checkedAt'))
   if cache.get('date')!=date or not at or (t-at).total_seconds()>10800:
    p=fetch('/fixtures',{'date':date,'timezone':'Asia/Bangkok'},report)
    fixtures=[f for x in p['response'] if (f:=source_fixture(x))]
    cache={'date':date,'checkedAt':now().isoformat(),'fixtures':fixtures};save(CACHE,cache)
   primary=[]
   for offset in (-1,0,1):
    d=(dt.date.fromisoformat(date)+dt.timedelta(days=offset)).isoformat()
    primary.extend(read(D/'sports-daily/football'/(d+'.json.gz'),{'matches':[]})['matches'])
   cur=read(CURSOR,{})
   page=max(1,int(cur.get('page',1))) if cur.get('date')==date else 1
   counts=Counter()
   while report['requests']<report['reserved']:
    p=fetch('/odds',{'date':date,'timezone':'Asia/Bangkok','page':page},report)
    counts.update(import_page(p,cache['fixtures'],primary,now()))
    total=max(1,int((p.get('paging') or {}).get('total',1)))
    page=page+1 if page<total else 1
    save(CURSOR,{'date':date,'page':page})
    if total==1 or page==1:break
   report.update(status='ok',counts=dict(counts),nextPage=page)
 except Stop as e:
  report.update(status='stopped',reason=e.reason)
  if e.block:report['blockedDay']=day(t)
 except Exception as e:report.update(status='failed',errorType=type(e).__name__)
 finally:
  report.pop('_last',None);save(REPORT,report)
def main():
 if '--reserve' in sys.argv:
  reserve()
  # Probe immediately in its reserved hour, before the long existing refresh.
  if not approved():collect()
 elif '--collect' in sys.argv:collect()
if __name__=='__main__':main()
