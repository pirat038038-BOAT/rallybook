"""Read back representative public assets and actual release identity."""
import hashlib,json,pathlib,re,time,urllib.request,urllib.error,urllib.parse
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
   weekly=status.get('footballWeeklyStandings',{})
   if weekly.get('status')=='ready':
    latest=weekly.get('latestWeek')
    if not isinstance(latest,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',latest):raise RuntimeError('Invalid weekly release identity')
    for name in ('football-standings.html','sports-detail/football/weekly-standings/index.json.gz','sports-detail/football/weekly-standings/'+latest+'.json.gz'):
     if not plan['samples'].get(name):raise RuntimeError('Missing required football weekly readback: '+name)
   quality=status.get('footballStandingsQuality',{})
   if quality.get('status')=='ready':
    for name in ('football-standings-quality.html','football-standings-quality.js','sports-detail/football/standings-quality.json.gz'):
     if not plan['samples'].get(name):raise RuntimeError('Missing required football quality readback: '+name)
    if hashlib.sha256(fetch(origin,'/football-standings-quality.html?run='+plan['runId'])).hexdigest()!=plan['samples']['football-standings-quality.html']:raise RuntimeError('Browser quality page readback differs')
   if 'center/desk.js' in plan['samples']:
    if len(status.get('centerCoverage',{}).get('sports',{}))!=19:raise RuntimeError('Missing center coverage')
    for tab in ('overview','timeline','watch','duel','seasons'):
     page=fetch(origin,'/sports-center.html?hub='+tab+'&sport=VB&run='+plan['runId'])
     if hashlib.sha256(page).hexdigest()!=plan['samples'].get('center/program.html'):raise RuntimeError('Center route differs: '+tab)
   archive=plan.get('setArchive')
   if archive is not None and status.get('setArchive')!=archive:
    raise RuntimeError('Set archive inventory mismatch')
   packed=[name for name in plan['samples'] if name.startswith('set-details/matches/')]
   if archive and archive.get('members') and not packed:
    raise RuntimeError('Missing set archive readback')
   for name in packed:
    if hashlib.sha256(fetch(origin,'/'+name+'?run='+plan['runId'])).hexdigest()!=plan['samples'][name]:
     raise RuntimeError('Direct set archive bytes differ: '+name)
   for name,sha in plan['samples'].items():
    if hashlib.sha256(fetch(origin,'/api/data/'+urllib.parse.quote(name)+'?run='+plan['runId'])).hexdigest()!=sha:raise RuntimeError('Readback bytes differ: '+name)
   # urllib follows legacy route redirects. Check the final canonical page bytes,
   # as well as the legacy source bytes already checked via /api/data above.
   center=plan['samples'].get('sports-center.html')
   if not center:raise RuntimeError('Missing required sports center')
   for name in ('index.html','style.css','hub.css','sports-research.html','research-source-center.html','rallybook-systems.html','sports-home.html','sport-center.html','basketball-center.html'):
    expected=plan['samples'].get(name)
    if not expected:raise RuntimeError('Missing required page readback: '+name)
    if name=='basketball-center.html':expected=center
    if hashlib.sha256(fetch(origin,'/'+name+'?run='+plan['runId'])).hexdigest()!=expected:raise RuntimeError('Browser page readback differs: '+name)
   if 'football-standings.html' in plan['samples']:
    if hashlib.sha256(fetch(origin,'/football-standings.html?run='+plan['runId'])).hexdigest()!=center:raise RuntimeError('Browser page readback differs: football-standings.html')
   return status
  except (RuntimeError,ValueError,urllib.error.URLError,TimeoutError):
   if attempt==5:raise
   time.sleep(min(2**attempt,16))
if __name__=='__main__':
 plan=json.loads((ROOT/'.rallybook-deploy/readback.json').read_text())
 status=verify(plan);print(json.dumps({'verified':True,'commit':status['commit'],'runId':status['runId'],'sampleFiles':len(plan['samples']),'site':plan['origin']},indent=2))
