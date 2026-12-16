"""Read back representative public assets and actual release identity."""
import hashlib,json,pathlib,time,urllib.request,urllib.error,urllib.parse
ROOT=pathlib.Path(__file__).resolve().parents[1]
def fetch(origin,path):
 req=urllib.request.Request(origin+path,headers={'Cache-Control':'no-cache','Accept-Encoding':'identity','User-Agent':'Rallybook-Release-Check/1'})
 with urllib.request.urlopen(req,timeout=60) as r:
  if urllib.parse.urlsplit(r.url).netloc!=urllib.parse.urlsplit(origin).netloc:raise RuntimeError('Unexpected redirect away from independent site')
  return r.read()
def verify(plan):
 origin=plan['origin']
 for attempt in range(6):
  try:
   status=json.loads(fetch(origin,'/api/updates/status?run='+plan['runId']))
   if status.get('commit')!=plan['commit'] or status.get('runId')!=plan['runId'] or status.get('site')!=origin or status.get('workRequired') is not False:raise RuntimeError('Release identity mismatch')
   for name in ('basketball-center.js','basketball-api/league-master-priority-a.json'):
    if not plan['samples'].get(name):raise RuntimeError('Missing required basketball readback: '+name)
   for name,sha in plan['samples'].items():
    if hashlib.sha256(fetch(origin,'/api/data/'+urllib.parse.quote(name)+'?run='+plan['runId'])).hexdigest()!=sha:raise RuntimeError('Readback bytes differ: '+name)
   for name in ('index.html','style.css','hub.css','sports-research.html','research-source-center.html','rallybook-systems.html','sports-home.html','sport-center.html','basketball-center.html'):
    expected=plan['samples'].get(name)
    if not expected:raise RuntimeError('Missing required page readback: '+name)
    if hashlib.sha256(fetch(origin,'/'+name+'?run='+plan['runId'])).hexdigest()!=expected:raise RuntimeError('Browser page readback differs: '+name)
   return status
  except (RuntimeError,ValueError,urllib.error.URLError,TimeoutError):
   if attempt==5:raise
   time.sleep(min(2**attempt,16))
if __name__=='__main__':
 plan=json.loads((ROOT/'.rallybook-deploy/readback.json').read_text())
 status=verify(plan);print(json.dumps({'verified':True,'commit':status['commit'],'runId':status['runId'],'sampleFiles':len(plan['samples']),'site':plan['origin']},indent=2))
