"""Stage tracked public assets only; private data/, .git and credentials excluded."""
import datetime as dt,gzip,hashlib,json,os,pathlib,re,shutil,subprocess,sys
from urllib.parse import urlsplit
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'.rallybook-deploy'
REQUIRED={'basketball-api/league-master-priority-a.json','basketball-api/league-readiness.json','basketball-api/leagues.json.gz','basketball-api/database-integrity.json','basketball-api/historical-coverage.json','basketball-api/upcoming-coverage.json','basketball-api/hourly-health.json','basketball-api/summary-recovery-queue.json','basketball-center.html','basketball-center.js','sports-home.html','sport-center.html','sports-navigation.js','sports-navigation.css','sports-home-dashboard.js','sport-center-dashboard.js','sports-dashboard-quality.js','sports-research.html','research-source-center.html','rallybook-systems.html','hub-core.js','excel-export.js','index.html','daily-overview.html','sports.html','odds-history.html','runtime-data.js','daily.js','tournament-timeline.js','career-high-resolver.js','career-high.json','style.css','hub.css','mobile-tools.js','sports-daily.js','odds-history.js','daily/index.json','sports-daily/index.json'}
def site_url(value):
 p=urlsplit(value)
 if p.scheme!='https' or not p.hostname or p.username or p.password or p.port or p.path not in ('','/') or p.query or p.fragment or not re.fullmatch(r'rallybook-sports\.[a-z0-9-]+\.workers\.dev',p.hostname):raise ValueError('Use the new rallybook-sports.<account>.workers.dev origin')
 return 'https://'+p.hostname
def inventory(root,tracked):
 files={};excluded=[]
 for raw in tracked:
  if not raw.startswith('dist/'):raise ValueError('Non-public path')
  p=pathlib.PurePosixPath(raw.removeprefix('dist/'))
  if any(x.startswith('.') for x in p.parts):excluded.append(str(p));continue
  src=root/raw
  known_connector=(str(p)=='rallybook-connect-r357.zip' and src.is_file() and not src.is_symlink() and src.stat().st_size<8192 and hashlib.sha256(src.read_bytes()).hexdigest()=='33f2eb792a6af7c075e2264e87c1ec248b4422adb73d9d5351c0b87239c5e501')
  if not known_connector and not re.fullmatch(r'[a-zA-Z0-9_/ .-]+\.(json|json\.gz|js|css|html|svg|png|webp|jpg|jpeg|ico|woff2?|csv)',str(p)) or p.parts[0] in {'api','server','client'} or not src.is_file() or src.is_symlink() or not src.resolve().is_relative_to((root/'dist').resolve()):raise ValueError('Unsafe asset: '+raw)
  if src.stat().st_size>25*1024*1024:raise ValueError('Static asset exceeds 25 MiB: '+raw)
  files[str(p)]=src
 if not REQUIRED<=files.keys():raise ValueError('Required files missing: '+str(sorted(REQUIRED-files.keys())))
 if {'release-status.json','career-high.json.gz'} & files.keys():raise ValueError('Reserved generated path')
 if len(files)+2>20000:raise ValueError('Free plan 20,000 file limit exceeded; migrate archive to R2, do not prune history')
 return files,excluded
def validate_basketball_queue(report):
 if not isinstance(report,dict) or type(report.get('schema')) is not int or report.get('schema')!=1 or report.get('sport')!='basketball' or report.get('basis')!='eligible_retained_espn_summary_jobs_after_cooldown':raise ValueError('Invalid basketball summary queue identity')
 groups=report.get('groups')
 if not isinstance(groups,list):raise ValueError('Invalid basketball summary queue groups')
 seen=set();total=0
 for group in groups:
  if not isinstance(group,dict):raise ValueError('Invalid basketball queue group')
  key=(group.get('window'),group.get('feed'))
  if key[0] not in ('historical','recent') or not isinstance(key[1],str) or key[1] not in ('basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball') or key in seen:raise ValueError('Invalid or duplicate basketball queue group')
  seen.add(key)
  for field in ('new','repair'):
   count=group.get(field)
   if type(count) is not int or count<0:raise ValueError('Invalid basketball queue count')
   total+=count
 if type(report.get('eligibleJobs')) is not int or report['eligibleJobs']!=total:raise ValueError('Basketball queue total mismatch')
 if type(report.get('maxSummaryAttempts')) is not int or report.get('maxSummaryAttempts')!=1 or type(report.get('summaryAttempts')) is not int or not 0<=report['summaryAttempts']<=1:raise ValueError('Basketball summary attempt budget mismatch')

 # New scheduling metadata is optional for previously published schema-1 reports.
 if 'selected' in report:
  selected=report['selected']
  if selected is None:
   if total:raise ValueError('Basketball queue has jobs but no selection')
  else:
   if not isinstance(selected,dict) or selected.get('kind') not in ('new','repair'):raise ValueError('Invalid basketball queue selection')
   if not any(g['window']==selected.get('window') and g['feed']==selected.get('feed') and g[selected['kind']]>0 for g in groups):raise ValueError('Basketball selection not in eligible queue')
   try:day=dt.date.fromisoformat(selected.get('date'))
   except (ValueError,TypeError):raise ValueError('Invalid basketball selection date') from None
   if day.isoformat()!=selected['date']:raise ValueError('Invalid basketball selection date')
 if any(k in report for k in ('selectedWindow','windowFallback')):
  selected=report.get('selected')
  window=selected.get('window') if isinstance(selected,dict) else None
  preferred=report.get('preferredWindow')
  if preferred not in ('historical','recent') or 'selectedWindow' not in report or report['selectedWindow']!=window or type(report.get('windowFallback')) is not bool or report['windowFallback']!=(window is not None and window!=preferred):raise ValueError('Basketball window selection mismatch')

def stage_profile(public):
 raw=(public/'career-high.json').read_bytes()
 data=json.loads(raw)
 if not isinstance(data,dict) or not any(isinstance(data.get(k),dict) and data[k] for k in ('players','atpPlayers','explorerPlayers','archiveBestPlayers')):raise ValueError('Invalid career-high source dataset')
 packed=gzip.compress(raw,compresslevel=9,mtime=0)
 if len(packed)>25*1024*1024 or gzip.decompress(packed)!=raw:raise ValueError('Invalid compressed career-high asset')
 (public/'career-high.json.gz').write_bytes(packed)

def main():
 check='--check-only' in sys.argv
 if not check and (os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook' or os.environ.get('GITHUB_REF')!='refs/heads/main'):raise SystemExit('Authorized main workflow only')
 tracked=subprocess.check_output(['git','ls-files','-z','dist'],cwd=ROOT).decode().strip('\0').split('\0')
 files,excluded=inventory(ROOT,tracked)
 print(json.dumps({'files':len(files)+2,'bytes':sum(p.stat().st_size for p in files.values()),'excludedHiddenFiles':excluded,'limit':20000}))
 validate_basketball_queue(json.loads(files['basketball-api/summary-recovery-queue.json'].read_text()))
 if check:return
 origin=site_url(os.environ.get('RALLYBOOK_SITE_URL',''))
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
 if subprocess.check_output(['git','status','--porcelain','--','dist'],cwd=ROOT).strip():raise RuntimeError('Commit public assets before deployment')
 if OUT.is_symlink():raise RuntimeError('Unsafe staging directory')
 if OUT.exists():shutil.rmtree(OUT)
 public=OUT/'public';public.mkdir(parents=True)
 for name,src in files.items():
  dest=public/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
 stage_profile(public)
 index=json.loads((public/'daily/index.json').read_text())
 source=index.get('lastSuccessAt') or index.get('updatedAt')
 if not source:raise RuntimeError('Missing source timestamp')
 dt.datetime.fromisoformat(source.replace('Z','+00:00'))
 today=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date().isoformat()
 run=os.environ.get('GITHUB_RUN_ID','')
 if not run.isdigit():raise RuntimeError('Missing GitHub run identity')
 status={'engine':'github-actions','repository':'pirat038038-BOAT/rallybook','branch':'main','cadence':'17 * * * * (UTC)','commit':commit,'runId':run,'runUrl':'https://github.com/pirat038038-BOAT/rallybook/actions/runs/'+run,'buildCreatedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'sourceUpdatedAt':source,'verifiedThrough':index.get('verifiedThrough',index.get('asOf')),'fileCount':len(files)+2,'site':origin}
 (public/'release-status.json').write_text(json.dumps(status,separators=(',',':')),encoding='utf-8')
 names=set(REQUIRED)|{'career-high.json.gz','release-status.json','daily/update-health.json','odds-history/update-health.json','sports-extra/index.json','markets/index.json'}
 names.update(n for n in files if n.endswith('/'+today+'.json.gz') and n.startswith(('daily/dates/','sports-daily/','sports-extra/','odds-history/','markets/dates/','moviodds-daily/')))
 names.update(n for n in files if n.endswith('/'+today+'.json.gz') and n.startswith(('basketball-api/','sports-detail/basketball/')))
 samples={n:hashlib.sha256((public/n).read_bytes()).hexdigest() for n in sorted(names) if (public/n).is_file()}
 (OUT/'readback.json').write_text(json.dumps({'origin':origin,'commit':commit,'runId':run,'samples':samples},indent=2),encoding='utf-8')
if __name__=='__main__':main()
