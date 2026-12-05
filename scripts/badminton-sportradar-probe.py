"""One-request Sportradar Badminton v2 trial connectivity check.

Official reference: https://developer.sportradar.com/badminton/reference/badminton-daily-summaries
Trial responses are evaluated in memory only. No fixture output, files,
artifacts, public data merge, or retry. GitHub live checks require a private
repository and manual dispatch. A separate interactive local check may be
run on the account owner's private computer, outside CI, for evaluation only.
"""
import argparse,datetime as dt,getpass,json,os,pathlib,re,runpy,sys,urllib.error,urllib.request,warnings
from zoneinfo import ZoneInfo

BASE='https://api.sportradar.com/badminton/trial/v2/en/schedules/'
RANKINGS='https://api.sportradar.com/badminton/trial/v2/en/rankings.json'
KEY_ENV='SPORTRADAR_BADMINTON_API_KEY'
MAX_BYTES=5_000_000

def trusted_context(env):
 return (env.get('GITHUB_ACTIONS')=='true'
         and env.get('GITHUB_REPOSITORY')=='pirat038038-BOAT/rallybook'
         and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
         and env.get('GITHUB_REF')=='refs/heads/main'
         and env.get('SPORTRADAR_REPOSITORY_PRIVATE')=='true')

def selected_day(value,now):
 # Manual evaluation can select a recent historical day when today's
 # trial board is empty. Limit the scope; never fetch multiple dates.
 if not isinstance(value,str) or not re.fullmatch(r'-?[0-9]{1,2}',value):
  raise ValueError('Invalid date offset')
 offset=int(value)
 if not -7<=offset<=7:raise ValueError('Date offset out of range')
 return (now.astimezone(ZoneInfo('Asia/Bangkok')).date()+dt.timedelta(days=offset)).isoformat()

def request_for(day,key):
 if not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day):
  raise ValueError('Invalid date')
 dt.date.fromisoformat(day)
 if not isinstance(key,str) or not key.strip() or any(ord(c)<33 or ord(c)>126 for c in key):
  raise ValueError('Invalid credential configuration')
 return urllib.request.Request(BASE+day+'/summaries.json?limit=1&start=0',
     headers={'x-api-key':key,'Accept':'application/json'},method='GET')

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  return None

def validate(payload):
 if not isinstance(payload,dict) or not isinstance(payload.get('summaries'),list):
  raise ValueError('Unexpected response schema')
 rows=payload['summaries']
 if len(rows)>1:raise ValueError('Unexpected page length')
 for row in rows:
  if not isinstance(row,dict) or not isinstance(row.get('sport_event'),dict):
   raise ValueError('Unexpected event schema')
  event=row['sport_event']
  sport=event.get('sport_event_context',{}).get('sport',{})
  if not isinstance(sport,dict) or sport.get('id')!='sr:sport:31':
   raise ValueError('Unexpected sport')
  if not isinstance(event.get('id'),str) or not re.fullmatch(r'sr:sport_event:[1-9][0-9]*',event['id']):
   raise ValueError('Unexpected event ID')
 # An empty page proves schema access, not full-day or global coverage.
 return 'connected' if rows else 'connected_empty_sample'

def ranking_request(key):
 if not isinstance(key,str) or not key.strip() or any(ord(c)<33 or ord(c)>126 for c in key):
  raise ValueError('Invalid credential configuration')
 return urllib.request.Request(RANKINGS,headers={'x-api-key':key,'Accept':'application/json'},method='GET')

def validate_rankings(payload):
 # Evaluate schema in memory only. Do not log or return actual ranks,
 # competitor identities, counts or publication week values.
 if not isinstance(payload,dict) or not isinstance(payload.get('rankings'),list):raise ValueError('Unexpected ranking response')
 groups=payload['rankings']
 if not groups:return 'connected_empty_sample'
 covered=set()
 for group in groups:
  if not isinstance(group,dict):raise ValueError('Invalid ranking group')
  name=group.get('name');gender=group.get('gender')
  if not isinstance(name,str) or gender not in ('men','women','mixed'):raise ValueError('Invalid ranking metadata')
  year,week=group.get('year'),group.get('week')
  if type(year) is not int or type(week) is not int:raise ValueError('Invalid ranking period')
  dt.date.fromisocalendar(year,week,1)
  if type(group.get('type_id')) is not int:raise ValueError('Invalid ranking type')
  rows=group.get('competitor_rankings')
  if not isinstance(rows,list):raise ValueError('Invalid ranking rows')
  # The reference documents BWF world-ranking names, but not every
  # literal doubles label. Recognize only unambiguous name tokens.
  tokens=set(name.lower().split('_'))
  kind='singles' if 'singles' in tokens and 'doubles' not in tokens else 'doubles' if 'doubles' in tokens and 'singles' not in tokens else None
  category={('men','singles'):'MS',('women','singles'):'WS',('men','doubles'):'MD',('women','doubles'):'WD',('mixed','doubles'):'XD'}.get((gender,kind))
  named_gender=tokens & {'men','women','mixed'}
  if not {'bwf','world','ranking'}.issubset(tokens) or named_gender!={gender}:category=None
  seen=set()
  for row in rows:
   if not isinstance(row,dict):raise ValueError('Invalid competitor ranking')
   rank,points=row.get('rank'),row.get('points')
   if type(rank) is not int or rank<1 or type(points) is not int or points<0:raise ValueError('Invalid ranking values')
   competitor=row.get('competitor')
   if not isinstance(competitor,dict):raise ValueError('Invalid competitor')
   ident=competitor.get('id')
   if not isinstance(ident,str) or not re.fullmatch(r'sr:competitor:[1-9][0-9]*',ident) or ident in seen:raise ValueError('Invalid or duplicate competitor ID')
   seen.add(ident)
   if not isinstance(competitor.get('name'),str) or not competitor['name'].strip():raise ValueError('Missing competitor name')
  if category and rows:covered.add(category)
 return 'ranking_schema_valid' if covered=={'MS','WS','MD','WD','XD'} else 'ranking_schema_partial'

def probe(env,day,opener=None,endpoint='daily'):
 if not trusted_context(env):return 'blocked_context'
 if endpoint not in ('daily','rankings'):return 'invalid_endpoint'
 try:req=ranking_request(env.get(KEY_ENV,'')) if endpoint=='rankings' else request_for(day,env.get(KEY_ENV,''))
 except ValueError:return 'not_configured'
 return evaluate_request(req,endpoint,opener)

def evaluate_request(req,endpoint,opener=None):
 if opener is None:opener=urllib.request.build_opener(NoRedirect()).open
 try:
  with opener(req,timeout=10) as response:
   if response.status!=200:return 'unexpected_status'
   raw=response.read(MAX_BYTES+1)
   if len(raw)>MAX_BYTES:return 'response_too_large'
   return (validate_rankings if endpoint=='rankings' else validate)(json.loads(raw))
 except urllib.error.HTTPError as exc:
  return {401:'authentication_failed',403:'access_denied',404:'endpoint_unavailable',429:'rate_limited'}.get(exc.code,'http_error')
 except (OSError,ValueError,TypeError,AttributeError,UnicodeError):
  return 'connection_or_schema_failed'

def local_context(env,interactive):
 # Not an alternative CI entry point. No secrets read from environment,
 # no redirected console input or output, no scheduled run.
 return interactive is True and not any(env.get(k) for k in ('CI','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_EVENT_NAME','TF_BUILD','JENKINS_URL','GITLAB_CI'))

def local_ranking_check(env,interactive,expires_at,confirmed,key_reader,now,opener=None):
 if not local_context(env,interactive):return 'blocked_local_context'
 if confirmed is not True:return 'evaluation_not_confirmed'
 lifecycle=runpy.run_path(str(pathlib.Path(__file__).with_name('api-lifecycle.py')))
 state=lifecycle['evaluate']('sportradar_badminton',{'plan':'trial','expiresAt':expires_at},now)
 if state['state']!='manual_trial_only':return state['state']
 try:
  # Refuse getpass's echoing fallback if the terminal cannot hide input.
  with warnings.catch_warnings():
   warnings.simplefilter('error',getpass.GetPassWarning)
   req=ranking_request(key_reader())
 except (ValueError,EOFError,KeyboardInterrupt,getpass.GetPassWarning):return 'credential_input_cancelled_or_invalid'
 return evaluate_request(req,'rankings',opener)

def interactive_ranking_check():
 interactive=sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()
 if not local_context(os.environ,interactive):return 'blocked_local_context'
 print('Private local evaluation only. No ranking data will be displayed or stored.')
 try:
  confirmed=input('Confirm authorized internal trial evaluation (type YES): ')=='YES'
  if not confirmed:return 'evaluation_not_confirmed'
  expiry=input('Confirmed trial expiry with timezone (YYYY-MM-DDTHH:MM:SS+07:00): ').strip()
  return local_ranking_check(os.environ,interactive,expiry,confirmed,lambda:getpass.getpass('Sportradar API key (hidden): '),dt.datetime.now(dt.timezone.utc))
 except (EOFError,KeyboardInterrupt):return 'cancelled'

def self_test():
 import io
 env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook',
      'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REF':'refs/heads/main',
      'SPORTRADAR_REPOSITORY_PRIVATE':'true',KEY_ENV:'synthetic-test-only'}
 day='2026-12-05';calls=[]
 class Response(io.BytesIO):
  status=200
 def fake(req,timeout):
  calls.append(req)
  return Response(b'{"summaries":[]}')
 assert probe(env,day,fake)=='connected_empty_sample' and len(calls)==1
 assert calls[0].full_url==BASE+day+'/summaries.json?limit=1&start=0'
 assert calls[0].get_header('X-api-key')=='synthetic-test-only'
 assert 'synthetic-test-only' not in calls[0].full_url
 for k,v in [('GITHUB_ACTIONS','false'),('GITHUB_REF','refs/heads/test'),('GITHUB_EVENT_NAME','pull_request'),('GITHUB_REPOSITORY','other/repo'),('SPORTRADAR_REPOSITORY_PRIVATE','false')]:
  assert probe(dict(env,**{k:v}),day,fake)=='blocked_context'
 assert probe(dict(env,**{KEY_ENV:''}),day,fake)=='not_configured'
 assert len(calls)==1
 good={'sport_event':{'id':'sr:sport_event:1','sport_event_context':{'sport':{'id':'sr:sport:31'}}}}
 assert validate({'summaries':[good]})=='connected'
 for bad in ({},{'summaries':[{}]},{'summaries':[good,good]},{'summaries':[{'sport_event':{'id':'sr:sport_event:1','sport_event_context':{'sport':{'id':'sr:sport:1'}}}}]}):
  try:validate(bad)
  except ValueError:pass
  else:raise AssertionError('Invalid schema accepted')
 for code,status in [(401,'authentication_failed'),(403,'access_denied'),(429,'rate_limited')]:
  def denied(req,timeout):
   raise urllib.error.HTTPError(req.full_url,code,'synthetic error',None,None)
  assert probe(env,day,denied)==status
 now=dt.datetime(2026,12,4,17,tzinfo=dt.timezone.utc)
 assert selected_day('0',now)=='2026-12-05'
 assert selected_day('-7',now)=='2026-11-28'
 assert selected_day('7',now)=='2026-12-12'
 for invalid in ('8','-8','0.0','',None,'1&limit=200'):
  try:selected_day(invalid,now)
  except ValueError:pass
  else:raise AssertionError('Invalid date offset accepted')
 # Synthetic ranking schema only; no licensed data included in tests.
 def group(g,k):
  return {'name':'bwf_'+g+'_'+k+'_world_ranking','gender':g,'type_id':1,'year':2026,'week':49,'competitor_rankings':[{'rank':1,'points':123,'competitor':{'id':'sr:competitor:1','name':'Synthetic'}}]}
 ranking_groups=[group(g,k) for g,k in [('men','singles'),('women','singles'),('men','doubles'),('women','doubles'),('mixed','doubles')]]
 assert validate_rankings({'rankings':ranking_groups})=='ranking_schema_valid'
 assert validate_rankings({'rankings':ranking_groups[:-1]})=='ranking_schema_partial'
 assert validate_rankings({'rankings':[]})=='connected_empty_sample'
 def ranking_fake(req,timeout):
  calls.append(req)
  return Response(json.dumps({'rankings':ranking_groups}).encode())
 prior=len(calls)
 assert probe(env,day,ranking_fake,endpoint='rankings')=='ranking_schema_valid'
 assert len(calls)==prior+1 and calls[-1].full_url==RANKINGS
 assert calls[-1].get_header('X-api-key')=='synthetic-test-only'
 assert probe(dict(env,SPORTRADAR_REPOSITORY_PRIVATE='false'),day,ranking_fake,endpoint='rankings')=='blocked_context'
 assert probe(env,day,ranking_fake,endpoint='other')=='invalid_endpoint'
 assert len(calls)==prior+1
 for bad in ({'rankings':[{}]},{'rankings':[dict(ranking_groups[0],week=99)]},{'rankings':[dict(ranking_groups[0],competitor_rankings=[{'rank':True}])]}):
  try:validate_rankings(bad)
  except ValueError:pass
  else:raise AssertionError('Invalid ranking response accepted')
 # Local interactive evaluation does not alter the private GitHub gate.
 key_reads=[]
 def local_key():
  key_reads.append(True)
  return 'synthetic-test-only'
 expiry='2026-12-20T00:00:00+07:00'
 for local_env,terminal,confirmed,end,status in (
  ({'CI':'true'},True,True,expiry,'blocked_local_context'),
  ({'GITHUB_ACTIONS':'true'},True,True,expiry,'blocked_local_context'),
  ({},False,True,expiry,'blocked_local_context'),
  ({},True,False,expiry,'evaluation_not_confirmed'),
  ({},True,True,'2026-12-01T00:00:00+07:00','expired'),
  ({},True,True,'2026-12-20','invalid_policy'),
  ({},True,True,None,'expiry_unconfirmed')):
  assert local_ranking_check(local_env,terminal,end,confirmed,local_key,now,ranking_fake)==status
 assert not key_reads and len(calls)==prior+1
 assert local_ranking_check({},True,expiry,True,local_key,now,ranking_fake)=='ranking_schema_valid'
 assert len(key_reads)==1 and len(calls)==prior+2 and calls[-1].full_url==RANKINGS
 assert probe(dict(env,SPORTRADAR_REPOSITORY_PRIVATE='false'),day,ranking_fake,endpoint='rankings')=='blocked_context'
 print('PASS: private GitHub and interactive local evaluation, expiry and redacted failures')

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 mode=parser.add_mutually_exclusive_group()
 mode.add_argument('--self-test',action='store_true')
 mode.add_argument('--local-ranking-check',action='store_true',help='One interactive internal ranking evaluation on a private local computer')
 args=parser.parse_args()
 if args.self_test:self_test()
 elif args.local_ranking_check:
  result=interactive_ranking_check()
  print('Sportradar local ranking trial check:',result)
  raise SystemExit(0 if result in ('connected_empty_sample','ranking_schema_valid','ranking_schema_partial') else 1)
 else:
  endpoint=os.environ.get('SPORTRADAR_CHECK_ENDPOINT','daily')
  try:day=selected_day(os.environ.get('DATE_OFFSET','0'),dt.datetime.now(dt.timezone.utc)) if endpoint=='daily' else None
  except ValueError:
   print('Sportradar badminton trial check: invalid_date_offset')
   raise SystemExit(1)
  lifecycle=runpy.run_path(str(pathlib.Path(__file__).with_name('api-lifecycle.py')))
  config,invalid=lifecycle['policy'](os.environ.get('RALLYBOOK_API_LIFECYCLE_JSON',''))
  state=lifecycle['evaluate']('sportradar_badminton',config.get('sportradar_badminton',{}),dt.datetime.now(dt.timezone.utc),invalid)
  if state['state']!='manual_trial_only':
   print('Sportradar badminton trial check:',state['state'])
   raise SystemExit(1)
  result=probe(os.environ,day,endpoint=endpoint)
  print('Sportradar badminton trial check:',result)
  raise SystemExit(0 if result in ('connected','connected_empty_sample','ranking_schema_valid','ranking_schema_partial') else 1)
