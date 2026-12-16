"""Hourly daily snapshots for all five sports; full historical enrichment once per Bangkok day."""
import datetime as dt,gzip,json,os,pathlib,runpy,subprocess,sys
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
  guarded_run([sys.executable,'scripts/'+script,*flags],cwd=ROOT,check=True,timeout=timeout)

def refresh_sports_details():
 # Build after all daily price projections, retaining optional source recovery.
 try:guarded_run([sys.executable,'scripts/volleyball-api-standing-recovery.py'],cwd=ROOT,check=True,timeout=60)
 except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional volleyball standing recovery failed safely:',type(e).__name__,flush=True)
 guarded_run([sys.executable,'scripts/recover-volleyball-daily-v411.py','--apply'],cwd=ROOT,check=True,timeout=50)
 try:guarded_run([sys.executable,'scripts/refresh-football-summaries.py'],cwd=ROOT,check=True,timeout=55)
 except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional football summary enrichment failed safely:',type(e).__name__,flush=True)
 # Retain superseded ESPN schedules before rebuilding basketball detail IDs.
 guarded_run([sys.executable,'scripts/reconcile-basketball-fixture-dates.py','--apply'],cwd=ROOT,check=True,timeout=25)
 guarded_run([sys.executable,'scripts/build-sports-details.py'],cwd=ROOT,check=True,timeout=120)

def refresh_team_rank_overlays():
 # Reuse existing archive evidence; no provider calls or separate schedule.
 # Review all three sports before replacing any published overlay.
 with tempfile.TemporaryDirectory(prefix='team-rank-review-') as review:
  staged=pathlib.Path(review)
  try:
   result=guarded_run(['node','scripts/build_team_historical_ranks.cjs','--review-dir',str(staged)],
       cwd=ROOT,check=True,timeout=120,capture_output=True,text=True)
   reports=[json.loads(line) for line in result.stdout.splitlines() if line.strip()]
   expected={'football','basketball','volleyball'}
   if len(reports)!=len(expected) or {r['sport'] for r in reports}!=expected:
    raise ValueError('Incomplete team rank review')
   for report in reports:
    sport=report['sport']
    doc=json.loads(gzip.decompress((staged/(sport+'-historical-ranks.json.gz')).read_bytes()))
    coverage=doc['coverage']
    if report.get('mode')!='dry-run' or report.get('errors') or doc.get('version')!=1 or doc.get('sport')!=sport:
     raise ValueError('Invalid team rank review scope')
    if len(doc['entries'])!=report['entries'] or coverage['completed']!=report['completed'] or coverage['both']!=report['both']:
     raise ValueError('Team rank review mismatch')
    if not doc.get('coverageTrend') or doc['coverageTrend'][-1]['day']!=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat():
     raise ValueError('Missing current team rank coverage snapshot')
   print('Team rank archive review:',json.dumps([{k:r[k] for k in ('sport','completed','bothPct','chartReadyPct')} for r in reports]),flush=True)
  except (OSError,ValueError,TypeError,KeyError,EOFError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
   print('Team rank review incomplete; retain previous overlays:',type(e).__name__,flush=True)
   return False
  # Promotion failures abort the surrounding refresh before any Git push.
  for sport in sorted(expected):
   target=ROOT/'dist/sports-detail'/sport/'historical-ranks.json.gz'
   tmp=target.with_name(target.name+'.tmp')
   tmp.write_bytes((staged/(sport+'-historical-ranks.json.gz')).read_bytes())
   tmp.replace(target)
  return True

def verify_basketball_detail_targets(daily,detail):
 # A lookup key alone is insufficient: the target must exist exactly once
 # in the rebuilt basketball archive. Cross-provider aliases may reverse
 # orientation or differ in start time, so do not guess equivalence here.
 if detail.get('sport')!='basketball' or not isinstance(detail.get('matches'),list) or not isinstance(detail.get('lookup'),dict):
  raise RuntimeError('Invalid basketball detail archive scope')
 targets={}
 for row in detail['matches']:
  if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id']:
   raise RuntimeError('Invalid basketball detail target identity')
  mid=row['id']
  if mid in targets:raise RuntimeError('Duplicate basketball detail target')
  targets[mid]=row
 for row in daily['matches']:
  mid=row['id'];target=detail['lookup'].get(mid)
  if not isinstance(target,str) or target not in targets:
   raise RuntimeError('Unresolved basketball detail target')
  if target==mid and targets[target].get('date')!=row['date']:
   raise RuntimeError('Basketball direct detail date mismatch')
 return len(daily['matches'])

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
  verified_targets=verify_basketball_detail_targets(doc,detail) if sport=='basketball' else None
  attempted=doc.get('attemptedAt')
  if not attempted or dt.datetime.fromisoformat(attempted).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=today:
   raise RuntimeError('No current-day sports refresh attempt: '+sport)
  # A partial or failed provider check is not a successful source update.
  current=[x for x in meta.get('sources',[]) if x.get('date')==today]
  summary[sport]={'matches':len(ids),'attemptedAt':attempted,
   'connectionStatus':doc.get('connectionStatus'),'datedSourcesOk':sum(x.get('status')=='ok' for x in current),
   'datedSourcesPartial':sum(x.get('status')=='partial' for x in current),
   'datedSourcesFailed':sum(x.get('status')=='failed' for x in current)}
  if sport=='basketball':summary[sport]['verifiedDetailTargets']=verified_targets
 print('Sports snapshots:',json.dumps(summary,ensure_ascii=False),flush=True)
 return summary
# Report configuration in private Actions logs/summary, never reveal key values or
# infer that a configured key is valid. Preserve each collector's permission gate.
def report_api_configuration():
 specs=[
  ('VolleyballAPI','VOLLEYBALLAPI_FREE_KEY','VOLLEYBALLAPI_PUBLICATION_APPROVED',('yes','true')),
  ('BadmintonAPI','BADMINTONAPI_FREE_KEY','BADMINTONAPI_PUBLICATION_APPROVED',('true',)),
  ('SportsAPI badminton','SPORTSAPI_BADMINTON_KEY','SPORTSAPI_BADMINTON_PUBLICATION_APPROVED',('true',)),
  ('API-Sports football','API_SPORTS_FREE_KEY','API_FOOTBALL_FREE_AND_PUBLICATION_APPROVED',('yes',)),
  ('API-Sports basketball','API_SPORTS_FREE_KEY','API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED',('yes',)),
  ('API-Sports volleyball','API_SPORTS_FREE_KEY','API_VOLLEYBALL_FREE_AND_PUBLICATION_APPROVED',('yes',)),
  ('Football-Data.org','FOOTBALLDATA','FOOTBALLDATA_PUBLICATION_APPROVED',('yes',)),
  ('MoviOdds','MOVIODDS_FREE_KEY','MOVIODDS_FREE_AND_PUBLICATION_APPROVED',('yes',)),
 ]
 lines=['### Free API configuration (not a live connection test)','',
        '| Provider | Secret present | Publication gate | Required approved value |','|---|---|---|---|']
 for name,key,gate,values in specs:
  present=bool(os.environ.get(key,'').strip())
  raw=os.environ.get(gate,'')
  approved=(raw.lower() if name=='VolleyballAPI' else raw) in values
  status='approved' if approved else 'missing' if not raw else 'not approved / value mismatch'
  lines.append(f"| {name} | {'yes' if present else 'missing'} | {gate}: {status} | {' or '.join(values)} |")
 lines+=['','No credentials or provider payloads are included. Authorization and free-plan coverage must be verified separately.']
 output='\n'.join(lines)+'\n'
 print(output,flush=True)
 summary=os.environ.get('GITHUB_STEP_SUMMARY')
 if summary:
  try:
   with open(summary,'a',encoding='utf-8') as f:f.write(output)
  except OSError:print('Configuration summary unavailable',flush=True)
lifecycle=runpy.run_path(str(ROOT/'scripts/api-lifecycle.py'))
effective_env,lifecycle_rows=lifecycle['apply'](os.environ,dt.datetime.now(dt.timezone.utc))
for key in lifecycle['ACCOUNTS'].values():
 if key[2] not in effective_env:os.environ.pop(key[2],None)
def guarded_run(*args,**kwargs):
 # Recheck lifecycle policy at each process boundary, including between
 # reservation and collection. Never pass a removed key to later stages.
 env,_=lifecycle['stage_environment'](os.environ,lifecycle_rows,dt.datetime.now(dt.timezone.utc))
 return subprocess.run(*args,env=env,**kwargs)
report_api_configuration()
# Capture the same Bangkok date window before any refresh writer runs.
football_loss_audit=None
football_before=None
football_audit_started=dt.datetime.now(dt.timezone.utc)
football_audit_days=[(dt.date.fromisoformat(today)+dt.timedelta(days=n)).isoformat() for n in range(-2,3)]
try:
 football_loss_audit=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))
 football_before=football_loss_audit['capture'](football_audit_days)
except (OSError,ValueError,TypeError,KeyError,EOFError) as e:
 print('Football pre-refresh audit unavailable:',type(e).__name__,flush=True)
# Capture basketball availability before any daily writer. Keep raw IDs in
# a private temporary directory, outside dist/data and git publication.
import tempfile
basketball_snapshot_dir=None
basketball_snapshot=None
try:
 basketball_snapshot_dir=tempfile.TemporaryDirectory(prefix='basketball-integrity-')
 candidate=pathlib.Path(basketball_snapshot_dir.name)/'before.json'
 guarded_run(['node','scripts/basketball-refresh-integrity.cjs','--capture',str(candidate),*football_audit_days],cwd=ROOT,check=True,timeout=60)
 basketball_snapshot=candidate
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Basketball pre-refresh integrity unavailable:',type(e).__name__,flush=True)
print('Tennis core refresh: started',flush=True)
try:
 guarded_run([sys.executable,'scripts/refresh-daily.py',*args],cwd=ROOT,check=True)
except subprocess.CalledProcessError as e:
 print('Tennis core refresh failed: exit='+str(e.returncode),flush=True)
 # Full refresh already attempts multisport stages before tennis.
 # Do not repeat provider calls in that mode; retain its candidate for review.
 if full:
  print('Full-mode multisport attempt not repeated; candidate not published',flush=True)
 else:
  try:
   guarded_run([sys.executable,'scripts/refresh-sports-daily.py','--back','2','--ahead','2','--seconds','80'],cwd=ROOT,check=True,timeout=125)
   print('Independent four-sport fixture attempt completed; candidate not published',flush=True)
  except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as recovery_error:
   print('Independent four-sport fixture attempt failed: '+type(recovery_error).__name__,flush=True)
 raise
print('Tennis core refresh: completed; subsequent multisport failures are separate',flush=True)
if full:
 guarded_run([sys.executable, "scripts/build-daily-surfaces.py"], cwd=ROOT, check=True)
 state.update(lastFullDate=today,lastFullCompletedAt=dt.datetime.now(dt.timezone.utc).isoformat())
 statefile.write_text(json.dumps(state,indent=2)+'\n')
# Preserve fail-closed publication, but identify the failing stage explicitly.
try:
 refresh_hourly_sports(fixtures=not full)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Multisport refresh failed after tennis core completed: '+type(e).__name__+'; publication not verified',flush=True)
 raise
# The lightweight daily updater returns before the detailed tennis market importer.
# Always run the bounded current-day market pass, regardless of full/hourly mode.
guarded_run([sys.executable,'scripts/refresh-market-odds.py','--hourly','--limit','1200','--seconds','420'],cwd=ROOT,check=True,timeout=540)
# Current Monday rankings may not yet exist. Keep this optional and bounded;
# do not substitute a previous week's ranking when publication is unavailable.
try:guarded_run([sys.executable,'scripts/refresh-historical-rankings.py','--current-week-only'],cwd=ROOT,check=True,timeout=100)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional tennis current-week ranking recovery failed safely:',type(e).__name__,flush=True)
# Backfill the compact ranking summary even when no new ranking publication was collected.
try:guarded_run([sys.executable,'scripts/build-ranking-summary.py','--if-stale'],cwd=ROOT,check=True,timeout=90)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional tennis ranking summary unavailable:',type(e).__name__,flush=True)
guarded_run([sys.executable,'scripts/tennis-match-fields.py'],cwd=ROOT,check=True,timeout=120)
# ATP probe is audit-only and cannot overwrite verified career highs.
try:guarded_run([sys.executable,'scripts/refresh-atp-career-probe.py'],cwd=ROOT,check=True,timeout=20)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional ATP overview probe incomplete:',type(e).__name__,flush=True)
# Public CC0 physical measurements: one bounded batch per six hours.
try:guarded_run([sys.executable,'scripts/refresh-wikidata-tennis-physical.py'],cwd=ROOT,check=True,timeout=25)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:print('Optional Wikidata tennis profile batch incomplete:',type(e).__name__,flush=True)
# Career-high collection runs once in the independent pre-fixture workflow step.
# The archive grows with observations. Keep the fail-closed writer and
# bounded job; allow headroom after the optimized exact archive merge.
guarded_run([sys.executable,'scripts/build-odds-history.py'],cwd=ROOT,check=True,timeout=600)
moviodds_stage='reserve'
try:
 # Reserve in the actual collection hour, after the primary fixture/market pass.
 # Reservation remains committed before any network request; failed push means no call.
 guarded_run([sys.executable,'scripts/free-odds-supplement.py','--reserve'],cwd=ROOT,check=True,timeout=90)
 moviodds_stage='collect'
 guarded_run([sys.executable,'scripts/free-odds-supplement.py','--collect'],cwd=ROOT,check=True,timeout=240)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 # Optional source must not block the already verified primary sports.
 # Quota stays reserved: never retry the interrupted request.
 print('Optional MoviOdds collection failed safely:',type(e).__name__,flush=True)
 failure_path=ROOT/'data/free-odds-last-attempt.json'
 try:prior=json.loads(failure_path.read_text())
 except (OSError,ValueError):prior={}
 prior.update(latestSkippedAt=dt.datetime.now(dt.timezone.utc).isoformat(),latestSkipReason='collector_'+type(e).__name__)
 prior['latestFailureStage']=moviodds_stage
 prior['latestFailureType']=type(e).__name__
 prior['latestFailureExitCode']=e.returncode if isinstance(e,subprocess.CalledProcessError) else None
 tmp=failure_path.with_suffix('.tmp');tmp.write_text(json.dumps(prior,ensure_ascii=False));tmp.replace(failure_path)
try:
 # Private diagnostics and approved collection share the existing persisted budget.
 guarded_run([sys.executable,'scripts/api-football-supplement.py','--reserve'],cwd=ROOT,check=True,timeout=90)
 guarded_run([sys.executable,'scripts/api-football-supplement.py','--collect'],cwd=ROOT,check=True,timeout=100)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional API-Football collector failed safely:',type(e).__name__,flush=True)
try:
 # Private, disabled by default, and independent of existing odds imports.
 guarded_run([sys.executable,'scripts/api-sports-extra-probe.py'],cwd=ROOT,check=True,timeout=100)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional API-Sports capability probe failed safely:',type(e).__name__,flush=True)
# Recover complete verified supplemental prices before measuring current coverage.
guarded_run([sys.executable,'scripts/bridge-daily-odds.py'],cwd=ROOT,check=True,timeout=90)
# Recover retained football boards separately from the time budget for today's
# prices. Unprocessed dates remain eligible in subsequent hourly runs.
try:
 guarded_run([sys.executable,'scripts/bridge-daily-odds.py','--backfill-football'],cwd=ROOT,check=True,timeout=150)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Historical football replay incomplete:',type(e).__name__,flush=True)
# Apply volleyball live-price projection and audit the final daily columns.
try:
 guarded_run([sys.executable,'scripts/sync-volleyball-daily-odds.py'],cwd=ROOT,check=True,timeout=45)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Volleyball daily odds sync failed safely:',type(e).__name__,flush=True)
try:
 guarded_run([sys.executable,'scripts/football-data-free-recovery.py'],cwd=ROOT,check=True,timeout=40)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional Football-Data.org recovery failed safely:',type(e).__name__,flush=True)
try:
 # Private source staging, separate from canonical fixtures and public dist.
 guarded_run([sys.executable,'scripts/sportapi-ai-private-fixtures.py','--reserve'],cwd=ROOT,check=True,timeout=90)
 guarded_run([sys.executable,'scripts/sportapi-ai-private-fixtures.py','--collect'],cwd=ROOT,check=True,timeout=80)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional SportAPI.ai private fixture collector failed safely:',type(e).__name__,flush=True)
try:
 guarded_run([sys.executable,'scripts/report-sportapi-ai-overlap.py'],cwd=ROOT,check=True,timeout=30)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional SportAPI.ai overlap diagnostic failed safely:',type(e).__name__,flush=True)
# Always refresh or clear the publication projection; failure aborts publication.
guarded_run([sys.executable,'scripts/project-sportapi-ai-board.py'],cwd=ROOT,check=True,timeout=30)
# Recover retained completed basketball fields after daily writers and
# before the detail index is rebuilt. No extra provider calls or reservations.
# Respect the same publication approval as the existing basketball collector.
if os.environ.get('API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED')=='yes':
 try:
  guarded_run([sys.executable,'scripts/backfill-basketball-retained-results.py','--rolling','--apply'],cwd=ROOT,check=True,timeout=45)
 except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
  print('Optional retained basketball result backfill incomplete:',type(e).__name__,flush=True)
# Revalidate retained native fields after all daily/context writers.
try:
 guarded_run([sys.executable,'scripts/recover-basketball-native-columns.py','--apply'],cwd=ROOT,check=True,timeout=30)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional native basketball recovery incomplete:',type(e).__name__,flush=True)
# Optional OpenFootball CC0 staging only; daily Bangkok gate inside importer.
# Reuse the existing main writer and commit, without separate push or API quota.
try:
 guarded_run([sys.executable,'scripts/import-openfootball-staging.py','--refresh-if-due'],cwd=ROOT,check=True,timeout=200)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional OpenFootball staging refresh incomplete:',type(e).__name__,flush=True)
refresh_sports_details()
# Optional Basketball Center detail expansion: one exact ESPN summary job,
# shared provider cache/backoff, no new paid API or schedule.
summary_args=[]
comparison_args=[]
if basketball_snapshot_dir is not None:
 try:
  summary_dir=basketball_snapshot_dir.name
  guarded_run(['node','scripts/basketball-center-readiness.cjs','--prepare-summary',summary_dir],cwd=ROOT,check=True,timeout=60)
  summary_args=['--recovery-hints',str(pathlib.Path(summary_dir)/'summary-hints.json')]
  comparison_args=['--compare-summary',summary_dir]
 except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
  print('Basketball summary baseline unavailable; skip optional recovery:',type(e).__name__,flush=True)
# No optional Summary writes without a same-run baseline for verification.
if comparison_args:
 try:
  guarded_run([sys.executable,'scripts/refresh-basketball-center-details.py',*summary_args],cwd=ROOT,check=True,timeout=35)
 except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
  print('Optional basketball center detail refresh unavailable:',type(e).__name__,flush=True)
else:
 print('Basketball Summary recovery skipped: no verified baseline',flush=True)
# Compare exactly the same retained dates, not aggregate counts from different days.
football_after=None
if football_before is not None:
 try:
  football_after=football_loss_audit['capture'](football_audit_days)
  football_loss_report=football_loss_audit['compare'](football_before,football_after,football_audit_started,dt.datetime.now(dt.timezone.utc))
  football_loss_audit['write'](football_loss_report)
  print('Football data loss audit:',json.dumps({'counts':football_loss_report['counts'],'missingByColumn':football_loss_report['missingByColumn']},ensure_ascii=False),flush=True)
 except (OSError,ValueError,TypeError,KeyError,EOFError) as e:
  print('Football post-refresh audit unavailable:',type(e).__name__,flush=True)
football_recovery_plan=None
football_recovery_rejections=None
# The archive recovery plan is audited on actual before/after boards. Keep the
# first hourly release read-only so its candidate evidence can be reviewed.
if football_after is not None:
 try:
  recovery=runpy.run_path(str(ROOT/'scripts/football-v101091-auto-recovery.py'))
  recovery_now=dt.datetime.now(dt.timezone.utc)
  football_recovery_plan,report=recovery['recover'](football_before,football_after,recovery_now)
  football_recovery_rejections=report['rejectedCandidates']
  report.update(mode='dry_run',canonicalBoardsWritten=0,checkedAt=recovery_now.isoformat(),dates=football_audit_days)
  recovery['replace'](ROOT/'dist/sports-detail/football/automatic-recovery-preview.json',
      (json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n').encode())
  print('Football retained recovery preview:',json.dumps(report,ensure_ascii=False),flush=True)
 except (OSError,ValueError,TypeError,KeyError,EOFError) as e:
  print('Football retained recovery preview unavailable:',type(e).__name__,flush=True)
if football_after is not None:
 try:
  provider_health=runpy.run_path(str(ROOT/'scripts/football-v101092-provider-health.py'))
  policy_env,_=lifecycle['stage_environment'](os.environ,lifecycle_rows,dt.datetime.now(dt.timezone.utc))
  report=provider_health['report'](ROOT,football_after,dt.datetime.now(dt.timezone.utc),policy_env)
  provider_health['R']['replace'](ROOT/'dist/sports-detail/football/provider-health.json',
      (json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n').encode())
  print('Football provider health: '+str(len(report['providers']))+' providers from retained receipts',flush=True)
 except (OSError,ValueError,TypeError,KeyError,EOFError) as e:
  print('Football provider health unavailable:',type(e).__name__,flush=True)
if football_after is not None:
 try:
  verification=runpy.run_path(str(ROOT/'scripts/football-v101093-recovery-verification.py'))
  report=verification['verified_cells'](football_before,football_after,dt.datetime.now(dt.timezone.utc),
      football_recovery_plan,football_recovery_rejections)
  verification['R']['replace'](ROOT/'dist/sports-detail/football/recovery-verification.json',
      (json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n').encode())
  print('Football recovery verification:',json.dumps(report['counts'],ensure_ascii=False),flush=True)
 except (OSError,ValueError,TypeError,KeyError,EOFError) as e:
  print('Football recovery verification unavailable:',type(e).__name__,flush=True)
# Measure retained football recovery only after the final detail rebuild.
try:
 guarded_run([sys.executable,'scripts/football-v1096-recovery-monitor.py'],cwd=ROOT,check=True,timeout=30)
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Football recovery monitor unavailable:',type(e).__name__,flush=True)
# Derived football review only: no fixture mutations, network calls or scheduling changes.
try:
 guarded_run([sys.executable,'scripts/football-v10109-final-quality-validation.py','--publish-report'],cwd=ROOT,check=True,timeout=30)
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Final football quality validation unavailable:',type(e).__name__,flush=True)
# Measure recovered fields against the final stored boards, not the
# intermediate collector state. This monitor has no provider calls.
if os.environ.get('API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED')=='yes':
 try:
  guarded_run([sys.executable,'scripts/report-basketball-recovery-health.py'],cwd=ROOT,check=True,timeout=30)
 except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
  print('Final basketball recovery health unavailable:',type(e).__name__,flush=True)
# Compare only identical fixtures on the same dates after canonical rebuild.
try:
 if basketball_snapshot is not None:
  guarded_run(['node','scripts/basketball-refresh-integrity.cjs','--compare',str(basketball_snapshot)],cwd=ROOT,check=True,timeout=60)
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Basketball post-refresh integrity unavailable:',type(e).__name__,flush=True)
# Rebuild the readiness and advisory inventory after the bounded Summary attempt.
try:
 guarded_run(['node','scripts/basketball-center-readiness.cjs',*comparison_args],cwd=ROOT,check=True,timeout=60)
except subprocess.CalledProcessError as e:
 if e.returncode==3 or comparison_args:
  raise RuntimeError('Basketball Summary publication blocked: comparison failed or prior evidence decreased') from e
 print('Basketball league readiness unavailable:',type(e).__name__,flush=True)
except (OSError,subprocess.TimeoutExpired) as e:
 if comparison_args:
  raise RuntimeError('Basketball Summary publication blocked: comparison unavailable') from e
 print('Basketball league readiness unavailable:',type(e).__name__,flush=True)
finally:
 if basketball_snapshot_dir is not None:
  basketball_snapshot_dir.cleanup()
# Read-only basketball measurement after canonical recovery and detail/form
# rebuild, with the same UI eligibility rules as the CI audit.
try:
 guarded_run(['node','scripts/basketball-daily-column-audit.cjs','--hourly-check','--publish-history'],cwd=ROOT,check=True,timeout=30)
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Final basketball column audit unavailable:',type(e).__name__,flush=True)
# Measure actual final columns after the optional standing/result recovery
# and rebuilt historical form. Do not project prices or refetch providers.
try:
 guarded_run([sys.executable,'scripts/sync-volleyball-daily-odds.py','--audit-only'],cwd=ROOT,check=True,timeout=45)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Final volleyball column audit failed safely:',type(e).__name__,flush=True)
# Report rolling per-column volleyball targets without blocking other sports.
try:
 guarded_run([sys.executable,'scripts/volleyball_coverage_target_v412.py'],cwd=ROOT,check=True,timeout=30)
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Volleyball rolling target report unavailable:',type(e).__name__,flush=True)
guarded_run([sys.executable,'scripts/report-odds-freshness.py'],cwd=ROOT,check=True,timeout=90)
guarded_run([sys.executable,'scripts/free-odds-supplement.py'],cwd=ROOT,check=True,timeout=90)
try:
 guarded_run([sys.executable,'scripts/report-odds-monitoring.py'],cwd=ROOT,check=True,timeout=30)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional monitoring report failed safely:',type(e).__name__,flush=True)
try:
 guarded_run([sys.executable,'scripts/refresh-extra-sports.py'],cwd=ROOT,check=True,timeout=125)
except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Optional extra daily sports failed safely:',type(e).__name__,flush=True)
try:
 guarded_run([sys.executable,'scripts/tennis-auto-column-target.py'],cwd=ROOT,check=True,timeout=150)
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Final tennis 90% coverage audit unavailable:',type(e).__name__,flush=True)
 stale=ROOT/'dist/daily/auto-column-coverage.json'
 if stale.exists():
  try:
   data=json.loads(stale.read_text());data['auditState']='retained_after_failed_attempt';stale.write_text(json.dumps(data,ensure_ascii=False))
  except (OSError,ValueError,TypeError):pass
sports_summary=verify_sports_today()
# Replay retained API standings only under the existing publication approval.
# Execute before rebuilding rank overlays; no extra API requests.
if os.environ.get('API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED')=='yes':
 try:
  guarded_run([sys.executable,'scripts/backfill-basketball-historical-ranks.py','--apply'],cwd=ROOT,check=True,timeout=30)
 except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
  print('Optional basketball historical rank replay unavailable:',type(e).__name__,flush=True)
team_rank_updated=refresh_team_rank_overlays()
# V8.27: regenerate long-range inventory on full refresh or when the
# current Bangkok day's report is missing/invalid. Read-only, no provider calls.
season_report=ROOT/'dist/basketball-api/historical-coverage.json'
try:
 season_doc=json.loads(season_report.read_text())
 season_report_current=(season_doc.get('schema')==1 and season_doc.get('sport')=='basketball' and season_doc.get('today')==today and season_doc.get('basis')=='retained_historical_observations_not_fixture_completeness' and isinstance(season_doc.get('leagues'),list) and bool(season_doc['leagues']) and all('seasons' in item and all('verifiedFinals' in v for v in item['seasons']) and isinstance(item.get('windows'),list) and len(item['windows'])==7 and all('resultLifecycle' in w for w in item['windows']) and 'profileInventory' in item for item in season_doc['leagues']))
except (OSError,ValueError,TypeError,AttributeError,KeyError):
 season_report_current=False
if full or not season_report_current:
 try:
  guarded_run(['node','scripts/basketball-historical-coverage.cjs','--write'],cwd=ROOT,check=True,timeout=90)
 except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
  print('Basketball historical coverage unavailable:',type(e).__name__,flush=True)
# V8.30: evidence-based validation after the historical inventory attempt.
try:
 guarded_run(['node','scripts/basketball-module-validation.cjs'],cwd=ROOT,check=True,timeout=30)
except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as e:
 print('Basketball module validation unavailable:',type(e).__name__,flush=True)
# Refresh the status data without inventing a source refresh for unchanged sports.
p=ROOT/'dist/daily/index.json';index=json.loads(p.read_text());report=json.loads((p.parent/'reconciliation-report.json').read_text())
healthpath=p.parent/'update-health.json';health=json.loads(healthpath.read_text()) if healthpath.exists() else {}
health.update(generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(),sourceUpdatedAt=index.get('lastSuccessAt',index.get('updatedAt')),sourceFailures=len(report.get('sourceFailures',[])),detailFailures=len(report.get('detailFailures',[])),automation={'engine':'github-actions','isEnabled':True,'observedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'cadence':'hourly','cron':'17,37,57 * * * *','scheduleDelivery':'best_effort','targetFreshnessMinutes':60,'timezone':'UTC','repository':'pirat038038-BOAT/rallybook','branch':'main','workRequired':False,'runId':os.environ.get('GITHUB_RUN_ID'),'mode':'full' if full else 'hourly-five-sports','lastFullCompletedAt':state.get('lastFullCompletedAt')})
health['sportsDaily']=sports_summary
health['teamHistoricalRanks']={'status':'updated' if team_rank_updated else 'retained_after_failed_attempt','attemptedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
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
# The receipt is from the last completed publication, not proof of this
# candidate snapshot. The publisher writes the new authoritative receipt
# only after successful activation and byte-level public readback.
readback=ROOT/'data/github-readback.json'
automation=health['automation']
automation.update(previousPublicationMatchesSourceAtGeneration=False,
                  publicationEvidenceBasis='previous_readback_at_health_generation')
try:
 previous=json.loads(readback.read_text())
except (OSError,ValueError):previous={}
if isinstance(previous,dict) and previous.get('currentDayPublicationVerified') is True and all(isinstance(previous.get(k),str) and previous[k] for k in ('sourceUpdatedAt','readbackAt','runId','revision')):
 matches_source=previous['sourceUpdatedAt']==health['sourceUpdatedAt'] and previous.get('verifiedThrough')==today
 automation.update(lastRunStatus='ตรวจอ่านเว็บจริงผ่าน (รอบก่อนหน้า) · GitHub Actions',
                   lastRunCompletedAt=previous['readbackAt'],lastReadbackAt=previous['readbackAt'],
                   lastVerifiedVersion='GitHub '+previous['runId'],publishedRevision=previous['revision'],
                   lastVerifiedSourceUpdatedAt=previous['sourceUpdatedAt'],
                   previousPublicationMatchesSourceAtGeneration=matches_source)
policy_checked_at=dt.datetime.now(dt.timezone.utc)
_,final_lifecycle_rows=lifecycle['stage_environment'](os.environ,lifecycle_rows,policy_checked_at)
lifecycle['write_report'](final_lifecycle_rows,policy_checked_at)
healthpath.write_text(json.dumps(health,ensure_ascii=False,separators=(',',':'))+'\n')
print('Refresh mode:',health['automation']['mode'])
