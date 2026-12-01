"""Hourly daily snapshots for all five sports; full historical enrichment once per Bangkok day."""
import datetime as dt,gzip,json,os,pathlib,subprocess,sys
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
statefile=ROOT/'data/github-refresh-state.json'
state=json.loads(statefile.read_text()) if statefile.exists() else {}
today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
mode=os.environ.get('REFRESH_SCOPE','hourly')
full=mode=='full' or (os.environ.get('GITHUB_EVENT_NAME')=='schedule' and state.get('lastFullDate')!=today)
args=['--fast','--skip-supplemental']+([] if full else ['--hourly-core'])
SPORTS=('football','basketball','volleyball','badminton')

def refresh_hourly_sports(fixtures=True):
 # Preserve the existing source adapters, source limits, identity checks and archive.
 # Hourly: recent results and the next two Bangkok days; full daily run: wider window.
 # Run sequentially to avoid overlapping writers of the same sports snapshots.
 steps=[
  ('refresh-sports-daily.py',['--back','2','--ahead','2','--seconds','80'],125),
  ('refresh-sports-context.py',['--recent','--seconds','75','--hourly-odds'],420),
  ('refresh-sports-odds-fallback.py',['--seconds','100','--pages','96'],180),
 ]
 for script,flags,timeout in (steps if fixtures else steps[1:]):
  print('Hourly multisport:',script,flush=True)
  # Provider errors are handled by each existing importer, retaining evidence.
  # A crashing or timed-out writer aborts publication rather than serving a broken archive.
  subprocess.run([sys.executable,'scripts/'+script,*flags],cwd=ROOT,check=True,timeout=timeout)

def refresh_sports_details():
 # Build after all daily price projections, retaining optional source recovery.
 try:subprocess.run([sys.executable,'scripts/volleyball-api-standing-recovery.py'],cwd=ROOT,check=True,timeout=40)
 except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional volleyball standing recovery failed safely:',type(e).__name__,flush=True)
 try:subprocess.run([sys.executable,'scripts/refresh-football-summaries.py'],cwd=ROOT,check=True,timeout=55)
 except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional football summary enrichment failed safely:',type(e).__name__,flush=True)
 subprocess.run([sys.executable,'scripts/build-sports-details.py'],cwd=ROOT,check=True,timeout=120)

def verify_sports_today():
 base=ROOT/'dist/sports-daily'
 board=json.loads((base/'index.json').read_text())
 summary={}
 for sport in SPORTS:
  meta=board['sports'][sport]
  daily=meta['dates'][today]
  doc=json.loads(gzip.decompress((base/sport/(today+'.json.gz')).read_bytes()))
  if doc['sport']!=sport or doc['date']!=today or daily['matches']!=len(doc['matches']):
   raise RuntimeError('Sports daily index/snapshot mismatch: '+sport)
  ids=[r['id'] for r in doc['matches']]
  if len(ids)!=len(set(ids)) or any(r.get('date')!=today or not r.get('a') or not r.get('b') for r in doc['matches']):
   raise RuntimeError('Invalid sport/date/participant identity: '+sport)
  detail=json.loads(gzip.decompress((ROOT/'dist/sports-detail'/sport/'history.json.gz').read_bytes()))
  if any(mid not in detail['lookup'] for mid in ids):
   raise RuntimeError('Missing sports detail route: '+sport)
  attempted=doc.get('attemptedAt')
  if not attempted or dt.datetime.fromisoformat(attempted).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=today:
   raise RuntimeError('No current-day sports refresh attempt: '+sport)
  # A partial or failed provider check is not a successful source update.
  current=[x for x in meta.get('sources',[]) if x.get('date')==today]
  summary[sport]={'matches':len(ids),'attemptedAt':attempted,
   'connectionStatus':doc.get('connectionStatus'),'datedSourcesOk':sum(x.get('status')=='ok' for x in current),
   'datedSourcesPartial':sum(x.get('status')=='partial' for x in current),
   'datedSourcesFailed':sum(x.get('status')=='failed' for x in current)}
 print('Sports snapshots:',json.dumps(summary,ensure_ascii=False),flush=True)
 return summary
subprocess.run([sys.executable,'scripts/refresh-daily.py',*args],cwd=ROOT,check=True)
if full:
 subprocess.run([sys.executable, "scripts/build-daily-surfaces.py"], cwd=ROOT, check=True)
 state.update(lastFullDate=today,lastFullCompletedAt=dt.datetime.now(dt.timezone.utc).isoformat())
 statefile.write_text(json.dumps(state,indent=2)+'\n')
refresh_hourly_sports(fixtures=not full)
# The lightweight daily updater returns before the detailed tennis market importer.
# Always run the bounded current-day market pass, regardless of full/hourly mode.
subprocess.run([sys.executable,'scripts/refresh-market-odds.py','--hourly','--limit','1200','--seconds','420'],cwd=ROOT,check=True,timeout=540)
subprocess.run([sys.executable,'scripts/build-odds-history.py'],cwd=ROOT,check=True,timeout=180)
try:
 # Reserve in the actual collection hour, after the primary fixture/market pass.
 # Reservation remains committed before any network request; failed push means no call.
 subprocess.run([sys.executable,'scripts/free-odds-supplement.py','--reserve'],cwd=ROOT,check=True,timeout=90)
 subprocess.run([sys.executable,'scripts/free-odds-supplement.py','--collect'],cwd=ROOT,check=True,timeout=240)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 # Optional source must not block the already verified primary sports.
 # Quota stays reserved: never retry the interrupted request.
 print('Optional MoviOdds collection failed safely:',type(e).__name__,flush=True)
 failure_path=ROOT/'data/free-odds-last-attempt.json'
 try:prior=json.loads(failure_path.read_text())
 except (OSError,ValueError):prior={}
 prior.update(latestSkippedAt=dt.datetime.now(dt.timezone.utc).isoformat(),latestSkipReason='collector_'+type(e).__name__)
 tmp=failure_path.with_suffix('.tmp');tmp.write_text(json.dumps(prior,ensure_ascii=False));tmp.replace(failure_path)
try:
 # Private diagnostics and approved collection share the existing persisted budget.
 subprocess.run([sys.executable,'scripts/api-football-supplement.py','--reserve'],cwd=ROOT,check=True,timeout=90)
 subprocess.run([sys.executable,'scripts/api-football-supplement.py','--collect'],cwd=ROOT,check=True,timeout=100)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional API-Football collector failed safely:',type(e).__name__,flush=True)
try:
 # Private, disabled by default, and independent of existing odds imports.
 subprocess.run([sys.executable,'scripts/api-sports-extra-probe.py'],cwd=ROOT,check=True,timeout=100)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional API-Sports capability probe failed safely:',type(e).__name__,flush=True)
# Recover complete verified supplemental prices before measuring current coverage.
subprocess.run([sys.executable,'scripts/bridge-daily-odds.py'],cwd=ROOT,check=True,timeout=90)
# Apply volleyball live-price projection and audit the final daily columns.
try:
 subprocess.run([sys.executable,'scripts/sync-volleyball-daily-odds.py'],cwd=ROOT,check=True,timeout=45)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Volleyball daily odds sync failed safely:',type(e).__name__,flush=True)
try:
 subprocess.run([sys.executable,'scripts/football-data-free-recovery.py'],cwd=ROOT,check=True,timeout=25)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional Football-Data.org recovery failed safely:',type(e).__name__,flush=True)
refresh_sports_details()
subprocess.run([sys.executable,'scripts/report-odds-freshness.py'],cwd=ROOT,check=True,timeout=90)
subprocess.run([sys.executable,'scripts/free-odds-supplement.py'],cwd=ROOT,check=True,timeout=90)
try:
 subprocess.run([sys.executable,'scripts/report-odds-monitoring.py'],cwd=ROOT,check=True,timeout=30)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional monitoring report failed safely:',type(e).__name__,flush=True)
try:
 subprocess.run([sys.executable,'scripts/refresh-extra-sports.py'],cwd=ROOT,check=True,timeout=125)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional extra daily sports failed safely:',type(e).__name__,flush=True)
sports_summary=verify_sports_today()
# Refresh the status data without inventing a source refresh for unchanged sports.
p=ROOT/'dist/daily/index.json';index=json.loads(p.read_text());report=json.loads((p.parent/'reconciliation-report.json').read_text())
healthpath=p.parent/'update-health.json';health=json.loads(healthpath.read_text()) if healthpath.exists() else {}
health.update(generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(),sourceUpdatedAt=index.get('lastSuccessAt',index.get('updatedAt')),sourceFailures=len(report.get('sourceFailures',[])),detailFailures=len(report.get('detailFailures',[])),automation={'engine':'github-actions','isEnabled':True,'observedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'cadence':'hourly','cron':'17 * * * *','timezone':'UTC','repository':'pirat038038-BOAT/rallybook','branch':'main','workRequired':False,'runId':os.environ.get('GITHUB_RUN_ID'),'mode':'full' if full else 'hourly-five-sports','lastFullCompletedAt':state.get('lastFullCompletedAt')})
health['sportsDaily']=sports_summary
health['oddsFreshness']=json.loads((ROOT/'dist/odds-history/update-health.json').read_text())
audit=report.get('archiveValidation',{})
health['archiveMatches']=audit.get('uniqueMatches',sum(d.get('matches',0) for d in index.get('dates',{}).values()))
health['unconfirmed']=audit.get('states',{}).get('unconfirmed',report.get('unresolvedCount',0))
health['validation']=json.loads((p.parent/'validation.json').read_text()).get('allChecks','unconfirmed')
health['failures']=[{'url':f.get('url') or f.get('source'),'error':f.get('error','source unavailable')} for f in report.get('sourceFailures',[])+report.get('detailFailures',[])]
health['automation']['scheduleStart']='2026-11-26T00:17:00+07:00'
now=dt.datetime.now(ZoneInfo('Asia/Bangkok'));overdue=0
for day in index.get('dates',{}):
 if not (now.date()-dt.timedelta(days=7)).isoformat()<=day<=now.date().isoformat():continue
 doc=json.loads(gzip.decompress((p.parent/'dates'/(day+'.json.gz')).read_bytes()))
 for row in doc['matches']:
  if row[5] in ['scheduled','live','unconfirmed'] and now-dt.datetime.fromisoformat(day+'T'+(row[1] or '23:59')+'+07:00')>dt.timedelta(hours=6):overdue+=1
health['overdueRecent']=overdue
readback=ROOT/'data/github-readback.json'
if readback.exists():
 previous=json.loads(readback.read_text())
 health['automation'].update(lastRunStatus='ตรวจอ่านเว็บจริงผ่าน · GitHub Actions',lastRunCompletedAt=previous['readbackAt'],lastReadbackAt=previous['readbackAt'],lastVerifiedVersion='GitHub '+previous['runId'],publishedRevision=previous['revision'])
healthpath.write_text(json.dumps(health,ensure_ascii=False,separators=(',',':'))+'\n')
print('Refresh mode:',health['automation']['mode'])
