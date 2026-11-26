"""Hourly verified tennis, with the existing all-sport enrichment once per Bangkok day."""
import datetime as dt,json,os,pathlib,subprocess,sys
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
 state.update(lastFullDate=today,lastFullCompletedAt=dt.datetime.now(dt.timezone.utc).isoformat())
 statefile.write_text(json.dumps(state,indent=2)+'\n')
# Refresh the status data without inventing a source refresh for unchanged sports.
p=ROOT/'dist/daily/index.json';index=json.loads(p.read_text());report=json.loads((p.parent/'reconciliation-report.json').read_text())
healthpath=p.parent/'update-health.json';health=json.loads(healthpath.read_text()) if healthpath.exists() else {}
health.update(generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(),sourceUpdatedAt=index.get('lastSuccessAt',index.get('updatedAt')),sourceFailures=len(report.get('sourceFailures',[])),detailFailures=len(report.get('detailFailures',[])),automation={'engine':'github-actions','isEnabled':True,'observedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'cadence':'hourly','cron':'17 * * * *','timezone':'UTC','repository':'pirat038038-BOAT/rallybook','branch':'main','workRequired':False,'runId':os.environ.get('GITHUB_RUN_ID'),'mode':'full' if full else 'hourly-tennis','lastFullCompletedAt':state.get('lastFullCompletedAt')})
healthpath.write_text(json.dumps(health,ensure_ascii=False,separators=(',',':'))+'\n')
print('Refresh mode:',health['automation']['mode'])
