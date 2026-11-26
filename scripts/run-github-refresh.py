"""Hourly verified tennis, with the existing all-sport enrichment once per Bangkok day."""
import datetime as dt,gzip,json,os,pathlib,subprocess,sys
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
statefile=ROOT/'data/github-refresh-state.json'
state=json.loads(statefile.read_text()) if statefile.exists() else {}
today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
mode=os.environ.get('REFRESH_SCOPE','hourly')
full=mode=='full' or (os.environ.get('GITHUB_EVENT_NAME')=='schedule' and state.get('lastFullDate')!=today)
args=['--fast','--skip-supplemental']+([] if full else ['--hourly-core'])
subprocess.run([sys.executable,'scripts/refresh-daily.py',*args],cwd=ROOT,check=True)
if full:
 subprocess.run([sys.executable, "scripts/build-daily-surfaces.py"], cwd=ROOT, check=True)
 state.update(lastFullDate=today,lastFullCompletedAt=dt.datetime.now(dt.timezone.utc).isoformat())
 statefile.write_text(json.dumps(state,indent=2)+'\n')
# Refresh the status data without inventing a source refresh for unchanged sports.
p=ROOT/'dist/daily/index.json';index=json.loads(p.read_text());report=json.loads((p.parent/'reconciliation-report.json').read_text())
healthpath=p.parent/'update-health.json';health=json.loads(healthpath.read_text()) if healthpath.exists() else {}
health.update(generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(),sourceUpdatedAt=index.get('lastSuccessAt',index.get('updatedAt')),sourceFailures=len(report.get('sourceFailures',[])),detailFailures=len(report.get('detailFailures',[])),automation={'engine':'github-actions','isEnabled':True,'observedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'cadence':'hourly','cron':'17 * * * *','timezone':'UTC','repository':'pirat038038-BOAT/rallybook','branch':'main','workRequired':False,'runId':os.environ.get('GITHUB_RUN_ID'),'mode':'full' if full else 'hourly-tennis','lastFullCompletedAt':state.get('lastFullCompletedAt')})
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
