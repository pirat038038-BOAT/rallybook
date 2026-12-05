"""One-request Sportradar Badminton v2 trial connectivity check.

Official reference: https://developer.sportradar.com/badminton/reference/badminton-daily-summaries
Trial responses are evaluated in memory only. No fixture output, files,
artifacts, public data merge, or retry. Live checks require a private
repository and explicit manual dispatch on the reviewed default branch.
"""
import argparse,datetime as dt,json,os,pathlib,re,runpy,urllib.error,urllib.request
from zoneinfo import ZoneInfo

BASE='https://api.sportradar.com/badminton/trial/v2/en/schedules/'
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

def probe(env,day,opener=None):
 if not trusted_context(env):return 'blocked_context'
 try:req=request_for(day,env.get(KEY_ENV,''))
 except ValueError:return 'not_configured'
 if opener is None:opener=urllib.request.build_opener(NoRedirect()).open
 try:
  with opener(req,timeout=10) as response:
   if response.status!=200:return 'unexpected_status'
   raw=response.read(MAX_BYTES+1)
   if len(raw)>MAX_BYTES:return 'response_too_large'
   return validate(json.loads(raw))
 except urllib.error.HTTPError as exc:
  return {401:'authentication_failed',403:'access_denied',404:'endpoint_unavailable',429:'rate_limited'}.get(exc.code,'http_error')
 except (OSError,ValueError,TypeError,AttributeError,UnicodeError):
  return 'connection_or_schema_failed'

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
 print('PASS: one-request trial probe, private context, schema and redacted failures')

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--self-test',action='store_true')
 args=parser.parse_args()
 if args.self_test:self_test()
 else:
  try:day=selected_day(os.environ.get('DATE_OFFSET','0'),dt.datetime.now(dt.timezone.utc))
  except ValueError:
   print('Sportradar badminton trial check: invalid_date_offset')
   raise SystemExit(1)
  lifecycle=runpy.run_path(str(pathlib.Path(__file__).with_name('api-lifecycle.py')))
  config,invalid=lifecycle['policy'](os.environ.get('RALLYBOOK_API_LIFECYCLE_JSON',''))
  state=lifecycle['evaluate']('sportradar_badminton',config.get('sportradar_badminton',{}),dt.datetime.now(dt.timezone.utc),invalid)
  if state['state']!='manual_trial_only':
   print('Sportradar badminton trial check:',state['state'])
   raise SystemExit(1)
  result=probe(os.environ,day)
  print('Sportradar badminton trial check:',result)
  raise SystemExit(0 if result in ('connected','connected_empty_sample') else 1)
