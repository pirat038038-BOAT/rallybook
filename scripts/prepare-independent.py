"""Stage tracked public assets only; private data/, .git and credentials excluded."""
import datetime as dt,gzip,hashlib,json,os,pathlib,re,shutil,subprocess,sys,runpy,tempfile
from urllib.parse import urlsplit
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'.rallybook-deploy'
REQUIRED={'sports-home.html','sport-center.html','sports-navigation.js','sports-navigation.css','sports-home-dashboard.js','sports-home-games.js','sports-home-workspace.js','sports-home-workspace.css','sport-center-dashboard.js','sports-dashboard-quality.js','sports-research.html','research-workspace.js','research-workspace.css','research-source-center.html','research-catalog.js','research-recent.js','research-catalog.css','research-data/sources.json','rallybook-systems.html','hub-core.js','excel-export.js','index.html','daily-overview.html','sports.html','odds-history.html','runtime-data.js','daily.js','tournament-timeline.js','career-high-resolver.js','career-high.json','style.css','hub.css','mobile-tools.js','sports-daily.js','odds-history.js','daily/index.json','sports-daily/index.json','basketball-center.html','basketball-center.js','basketball-api/league-master-priority-a.json'}
REQUIRED.update({'research-deep.html','research-deep.js','research-deep.css','research-deep-core.js','research-markets.js','research-breakdown.js','research-scopes.js','research-team-odds.js','research-team-report.js','research-club.js'})
REQUIRED.update({'research-player.html','research-player.css','research-player-core.js','research-player-extra.js','research-tennis-meta.js','research-player.js','research-data/player-tennis.json.gz','research-data/player-badminton.json.gz','research-data/player-chess.json.gz'})
REQUIRED.update({'research-situations.js','research-situations-field.js','research-situations-racket.js','research-situations-duel.js'})
REQUIRED.update({'research-coverage.html','research-coverage.js','research-archive-index.js','research-archive.js','research-import-universal.js'})
REQUIRED.update({'research-import-csv.js','research-import-mma.js','research-import-football.js','research-import-panel.js','research-import-stats.js','research-data/player-football.json.gz'})
REQUIRED.update({'research-hub.html','research-hub.js','research-hub.css','research-study-core.js','research-study.js','research-study.css','research-watch.js','research-quality-evidence.json.gz',
                 'research-events.html','research-events-core.js','research-events.js','research-events.css',
                 'research-ledger.html','research-ledger-core.js','research-ledger.js','research-ledger.css'})
REQUIRED.update('research-data/events-'+s+'.json.gz' for s in 'americanfootball baseball basketball chess cricket football hockey mma tennis'.split())
REQUIRED.update('research-data/free-'+s+'.json.gz' for s in 'football tennis badminton tabletennis chess snooker mma boxing muaythai basketball baseball hockey americanfootball volleyball beachvolleyball handball futsal rugby cricket'.split())
REQUIRED.update('research-data/'+p+'-football.json.gz' for p in 'europe americas asia clubuk clubeu league egypt'.split())
REQUIRED.update(['research-data/vig-rugby.json.gz','research-rugby-players.json.gz','research-free-status.js','research-prematch.js', 'research-lens-core.js', 'research-common-core.js', 'research-common.js', 'research-specific-core.js', 'research-specific.js', 'research-lens-analysis.js', 'research-lens.js', 'research-lens.css', 'research-prematch-main.json.gz', 'research-prematch-tennis.json.gz', 'research-specific-evidence.json.gz'])
def site_url(value):
 p=urlsplit(value)
 if p.scheme!='https' or not p.hostname or p.username or p.password or p.port or p.path not in ('','/') or p.query or p.fragment or not re.fullmatch(r'rallybook-sports\.[a-z0-9-]+\.workers\.dev',p.hostname):raise ValueError('Use the new rallybook-sports.<account>.workers.dev origin')
 return 'https://'+p.hostname
# Only the staged copy is compacted. Git keeps the original per-match files.
# Match IDs are also validated in worker/set-archive.mjs.
PACK_ROOT='_rb-set-v1'
SET_ID=re.compile(r'set-details/matches/((?:tt-[0-9]+|wta-([12][0-9]{3})-[A-Za-z0-9_-]+))\.json\.gz')
PACK_LIMIT=2*1024*1024
ASSET_LIMIT=20000

def set_bucket(match):
 # Stable grouping avoids repacking all seasons on a one-match change.
 key=0
 for char in match[1]:
  key=(31*key+ord(char))%32
 return (match[2] or 'tt')+'-'+str(key)

def set_plan(files):
 groups={}
 for name in sorted(files):
  match=SET_ID.fullmatch(name)
  if not match:continue
  size=files[name].stat().st_size
  # Unknown formats and large objects keep their original direct route.
  if not 0<size<=PACK_LIMIT:continue
  parts=groups.setdefault(set_bucket(match),[])
  if not parts or parts[-1]['size']+size>PACK_LIMIT:parts.append({'size':0,'files':[]})
  parts[-1]['files'].append((name,size))
  parts[-1]['size']+=size
 return {k:v for k,v in groups.items() if sum(len(p['files']) for p in v)>len(v)+1}

def pack_counts(plan):
 physical=sum(len(parts)+1 for parts in plan.values())
 logical=sum(len(p['files']) for parts in plan.values() for p in parts)
 return {'members':logical,'assets':physical,'saved':logical-physical}

def stage_set_archive(public,plan):
 """Write bounded range-readable packs and verify every original byte."""
 counts=pack_counts(plan)
 if not plan:return counts,{}
 if public.is_symlink() or public.resolve().is_relative_to((ROOT/'dist').resolve()):raise ValueError('Refuse to pack the source tree')
 root=public/PACK_ROOT
 root.mkdir()  # always a fresh generated directory, never from dist/
 samples={}
 originals=[]
 for bucket,parts in plan.items():
  index={}
  for number,part in enumerate(parts):
   path=root/(bucket+'-'+str(number)+'.bin')
   with path.open('xb') as dest:
    for name,size in part['files']:
     src=public/name
     if src.is_symlink() or not src.resolve().is_relative_to(public.resolve()):
      raise ValueError('Unsafe staged path')
     raw=src.read_bytes()
     if len(raw)!=size:raise ValueError('Set archive member changed: '+name)
     ident=SET_ID.fullmatch(name)[1]
     digest=hashlib.sha256(raw).hexdigest()
     index[ident]=[number,dest.tell(),size,digest]
     dest.write(raw)
     originals.append(src)
     samples.setdefault(bucket.split('-')[0],(name,digest))
   if path.stat().st_size!=part['size'] or part['size']>PACK_LIMIT:raise ValueError('Invalid set archive size')
  manifest=root/(bucket+'.json')
  manifest.write_text(json.dumps(index,separators=(',',':')),encoding='ascii')
  if manifest.stat().st_size>PACK_LIMIT:raise ValueError('Set archive index too large')
  # Read staged output back through the actual offsets in its serialized index.
  verified=json.loads(manifest.read_bytes())
  for number,part in enumerate(parts):
   packed=(root/(bucket+'-'+str(number)+'.bin')).read_bytes()
   for name,size in part['files']:
    n,start,length,digest=verified[SET_ID.fullmatch(name)[1]]
    data=packed[start:start+length]
    if n!=number or size!=length or data!=(public/name).read_bytes() or hashlib.sha256(data).hexdigest()!=digest:
     raise ValueError('Set archive readback mismatch: '+name)
 if len(originals)!=counts['members'] or len(list(root.iterdir()))!=counts['assets']:
  raise ValueError('Set archive file count mismatch')
 for src in originals:src.unlink()
 return counts,dict(samples.values())

def inventory(root,tracked):
 files={};excluded=[]
 for raw in tracked:
  if not raw.startswith('dist/'):raise ValueError('Non-public path')
  p=pathlib.PurePosixPath(raw.removeprefix('dist/'))
  if any(x.startswith('.') for x in p.parts):excluded.append(str(p));continue
  src=root/raw
  known_connector=(str(p)=='rallybook-connect-r357.zip' and src.is_file() and not src.is_symlink() and src.stat().st_size<8192 and hashlib.sha256(src.read_bytes()).hexdigest()=='33f2eb792a6af7c075e2264e87c1ec248b4422adb73d9d5351c0b87239c5e501')
  if not known_connector and not re.fullmatch(r'[a-zA-Z0-9_/ .-]+\.(json|json\.gz|js|css|html|svg|png|webp|jpg|jpeg|ico|woff2?|csv)',str(p)) or p.parts[0] in {'api','server','client',PACK_ROOT} or not src.is_file() or src.is_symlink() or not src.resolve().is_relative_to((root/'dist').resolve()):raise ValueError('Unsafe asset: '+raw)
  if src.stat().st_size>25*1024*1024:raise ValueError('Static asset exceeds 25 MiB: '+raw)
  files[str(p)]=src
 if not REQUIRED<=files.keys():raise ValueError('Required files missing: '+str(sorted(REQUIRED-files.keys())))
 if {'research-recent.json.gz','release-status.json','career-high.json.gz','daily/tournament-master.json','sports-detail/football/standings-quality.json.gz'} & files.keys():raise ValueError('Reserved generated path')
 if len(files)+3-pack_counts(set_plan(files))['saved']>ASSET_LIMIT:raise ValueError('Free plan 20,000 file limit exceeded after packing')
 return files,excluded
def stage_profile(public):
 raw=(public/'career-high.json').read_bytes()
 data=json.loads(raw)
 if not isinstance(data,dict) or not any(isinstance(data.get(k),dict) and data[k] for k in ('players','atpPlayers','explorerPlayers','archiveBestPlayers')):raise ValueError('Invalid career-high source dataset')
 packed=gzip.compress(raw,compresslevel=9,mtime=0)
 if len(packed)>25*1024*1024 or gzip.decompress(packed)!=raw:raise ValueError('Invalid compressed career-high asset')
 (public/'career-high.json.gz').write_bytes(packed)

def stage_tournament_master(public, capacity):
 # Optional derived asset: never prevent the core site from deploying if an archive shard is unavailable.
 target=public/'daily/tournament-master.json'
 if not capacity:return {'status':'skipped_file_limit'}
 try:
  subprocess.run(['node',str(ROOT/'scripts/build-tennis-tournament-master.mjs'),'--staged','--allow-partial'],cwd=ROOT,check=True,timeout=180)
  if not target.is_file() or target.stat().st_size>25*1024*1024:raise ValueError('Tournament master exceeds asset limit or is missing')
  a=json.loads(target.read_text(encoding='utf-8'))
  if a.get('schema')!=1 or not isinstance(a.get('rows'),list) or not a.get('loadedDays'):raise ValueError('Invalid tournament master')
  return {'status':'partial' if a.get('failedDays') else 'ready','indexDays':a['indexDays'],'loadedDays':a['loadedDays'],'failedDays':len(a.get('failedDays',[])),'records':len(a['rows']),'indexAsOf':a.get('indexAsOf')}
 except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
  target.unlink(missing_ok=True)
  print('Optional tournament master generation failed: '+str(e),file=sys.stderr)
  return {'status':'unavailable'}
def stage_football_weekly(public,capacity):
 # Derive only from tracked source observations and retained weekly shards.
 # A tennis provider outage must not leave the football archive route at 404.
 base=public/'sports-detail/football'
 target=base/'weekly-standings'
 promoting=False
 try:
  m=runpy.run_path(str(ROOT/'scripts/football-weekly-standings.py'))
  source=m['read'](base/'tables.json.gz')
  if source.get('sport')!='football' or not isinstance(source.get('tables'),list):
   raise ValueError('Invalid football tables source')
  with tempfile.TemporaryDirectory(prefix='football-weekly-stage-') as tmp:
   candidate=pathlib.Path(tmp)/'weekly-standings'
   if target.exists():shutil.copytree(target,candidate)
   result=m['capture'](candidate,source['tables'])
   index=m['read'](candidate/'index.json.gz')
   if not index['weeks']:raise ValueError('No observed football standings')
   names={p.name for p in candidate.iterdir()}
   expected={'index.json.gz'}|{w['week']+'.json.gz' for w in index['weeks']}
   if names!=expected:raise ValueError('Unexpected weekly archive files')
   for w in index['weeks']:
    shard=m['read'](candidate/(w['week']+'.json.gz'))
    if len(shard['tables'])!=w['tables'] or not w['tables']:raise ValueError('Weekly index/shard mismatch')
   old_names={p.name for p in target.iterdir()} if target.exists() else set()
   added=len(names-old_names)
   if added>capacity:return {'status':'skipped_file_limit','addedFiles':0}
   promoting=True
   target.mkdir(parents=True,exist_ok=True)
   for p in sorted(candidate.iterdir(),key=lambda p:p.name=='index.json.gz'):
    shutil.copyfile(p,target/p.name)
   return {'status':'ready','addedFiles':added,'weeks':result['weeks'],'observations':result['observations'],'latestWeek':index['weeks'][0]['week'],'basis':'source_observed_latest_per_week'}
 except (OSError,ValueError,KeyError,TypeError,EOFError) as e:
  if promoting:raise RuntimeError('Weekly staging promotion incomplete; refuse deployment') from e
  print('Football weekly staging unavailable: '+str(e),file=sys.stderr)
  return {'status':'unavailable','addedFiles':0}

def stage_football_quality(public,capacity):
 target=public/'sports-detail/football/standings-quality.json.gz'
 if capacity<1:return {'status':'skipped_file_limit','addedFiles':0}
 try:
  subprocess.run(['node',str(ROOT/'scripts/build-football-standings-quality.cjs'),'--public',str(public),'--output',str(target)],cwd=ROOT,check=True,timeout=180)
  if not target.is_file() or target.stat().st_size>25*1024*1024:raise ValueError('Quality report asset missing or oversized')
  with gzip.open(target,'rb') as f:raw=f.read(64*1024*1024+1)
  if len(raw)>64*1024*1024:raise ValueError('Quality report size limit')
  d=json.loads(raw)
  if d.get('schema')!=1 or d.get('sport')!='football' or d.get('audited')!=len(d['snapshots']) or d.get('canonicalWrites')!=0:raise ValueError('Invalid quality report')
  for n in ('tables.json.gz','history.json.gz','league-master.json.gz'):
   if d['inputDigests'][n]!=hashlib.sha256((target.parent/n).read_bytes()).hexdigest():raise ValueError('Quality input digest mismatch')
  return {'status':'ready','addedFiles':1,'audited':d['audited'],'generatedAt':d['generatedAt'],'historyRows':d['historyRows']}
 except (OSError,ValueError,KeyError,TypeError,EOFError,subprocess.SubprocessError) as e:
  target.unlink(missing_ok=True)
  print('Optional football quality report unavailable: '+str(e),file=sys.stderr)
  return {'status':'unavailable','addedFiles':0}

def basketball_readback_names(files,today):
 # Reports and archive days are optional observations, not fabricated if absent.
 day=dt.date.fromisoformat(today)
 days=[day.isoformat(),(day+dt.timedelta(days=1)).isoformat(),(day+dt.timedelta(days=2)).isoformat()]
 names={'basketball-api/league-readiness.json','basketball-api/hourly-health.json'}
 names.update('basketball-api/'+d+'.json.gz' for d in days)
 names.update(prefix+str(day+dt.timedelta(days=n))+'.json.gz'
              for prefix in ('sports-daily/basketball/','sports-detail/basketball/form/') for n in range(8))
 return names.intersection(files)

def prior_form(sport, day, board, history, existing, *, now=None, include_empty=False):
 """Recover only missing form bindings from the exact release archive."""
 from collections import Counter, defaultdict
 if (board.get('sport')!=sport or board.get('date')!=day or history.get('sport')!=sport
     or not isinstance(existing,dict)):
  return {}
 rows=history['matches']
 unique=Counter(r['id'] for r in rows)
 fixtures=Counter(r['id'] for r in board['matches'])
 by_id={r['id']:r for r in rows if unique[r['id']]==1}
 now=now or dt.datetime.now(dt.timezone.utc)
 samples=defaultdict(list)
 appearances=Counter()
 def scope(r,key,side):
  return (key,str(r.get(side) or '').strip().casefold(),r.get('discipline'),r.get('ageGroup'),
          r.get('competition'),r.get('country'))
 def native(r):
  return ['|'.join([r['provider'],sport,r.get('gender') or '','',str(r[k])]) for k in ('aId','bId')]
 def conflicted(r):
  return any(p.get('mappingConflict') for p in r.get('alsoReportedBy') or [] if isinstance(p,dict))

 def valid_key(key):
  parts=key.split('|') if isinstance(key,str) else []
  return (len(parts)==5 and parts[0] and parts[1]==sport and
          parts[-1].strip().lower() not in {'','0','-1','-2','none','null','unknown','undefined','tbd'})
 def dated(r):
  try:
   start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
   return start.tzinfo is not None and start.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()==r.get('date')
  except (AttributeError,KeyError,ValueError,OverflowError):
   return False
 def pair(r):
  a,b=r.get('aKey'),r.get('bKey')
  if (a!=b and valid_key(a) and valid_key(b) and not r.get('sourceConflicts')
      and not r.get('supplemental') and r.get('kickoffConfirmed') is not False):
   return [a,b]
 for r in by_id.values():
  keys=pair(r)
  if not keys or r.get('status')!='completed' or not r.get('date') or r['date']>=day:continue
  if (not dated(r) or not r.get('provider') or not r.get('aId') or not r.get('bId')
      or keys!=native(r) or conflicted(r) or r.get('sourceFinalScoreMissing')):continue
  start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
  for key in keys:appearances[key,start]+=1
  try:seen=dt.datetime.fromisoformat(r['checkedAt'].replace('Z','+00:00'))
  except (AttributeError,KeyError,TypeError,ValueError,OverflowError):continue
  if (not seen.tzinfo or not start<seen<=now or r.get('periodScoreConflict')
      or r.get('halfScoreConflict') or not str(r.get('source','')).startswith('https://')):continue
  score=r.get('score')
  if not isinstance(score,list) or len(score)!=2 or not all(re.fullmatch('[0-9]{1,4}',str(v)) for v in score):continue
  a,b=map(int,score)
  winner=1 if a>b else 2 if b>a else 'draw'
  if (type(r.get('winner')) is not type(winner) or r['winner']!=winner or
      (sport!='football' and winner=='draw')):continue
  index=(1,'draw',2).index(winner)
  if sport=='basketball' and min(a,b)==0:continue
  if sport=='volleyball' and max(a,b)!=(2 if r.get('discipline')=='beach' else 3):continue
  for i,side in enumerate('ab'):
   samples[scope(r,keys[i],side)].append((start,seen,r,index if i==0 else 2-index))
 result={}
 for r in board['matches']:
  mid=r['id']
  if mid in existing or fixtures[mid]!=1 or history['lookup'].get(mid)!=mid or mid not in by_id:continue
  saved=by_id[mid]
  keys=pair(saved)
  if (not keys or r.get('date')!=day or not dated(r) or r.get('sourceConflicts') or r.get('supplemental')
      or r.get('kickoffConfirmed') is False or mid in history.get('reversedAliases',[])
      or not all(r.get(k) and r[k]==saved.get(k) for k in ('provider','start','date','a','b','aId','bId'))
      or r['a']==r['b'] or str(r['aId'])==str(r['bId'])):continue
  # Independent recovery creates native keys. Never infer a new cross-provider alias.
  if (keys!=native(r) or conflicted(r) or conflicted(saved)
      or any(r.get(k)!=saved.get(k) for k in ('competition','gender','discipline','ageGroup'))
      or re.search(r'\b(esoccer|virtual|simulated|esports?|efootball)\b',r.get('competition') or '',re.I)):continue
  cutoff=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
  records,proof=[None,None],{}
  for i,side in enumerate('ab'):
   sample=[(m,w) for start,seen,m,w in samples[scope(r,keys[i],side)]
           if appearances[keys[i],start]==1 and seen<cutoff and mid not in (m.get('aliasIds') or [])]
   if sample:
    records[i]=[sum(w==n for _,w in sample) for n in range(3)]
    proof[side]={'basis':'same_native_team_competition_prior_days',
                 'observations':[[m['id'],m['checkedAt']] for m,_ in sample]}
  if not include_empty and not any(records):continue
  result[mid]={'ids':[r['aId'],r['bId']],'start':r['start'],'keys':keys,
               'records':records,'previous':[None,None],'hourlyFormEvidence':proof,
               'basis':'verified_archive_before_fixture_date','cutoffDate':day}
 return result


def stage_prior_forms(public, days):
 """Only modify staged copies. Preserve provider clocks and existing form records."""
 report={}
 def read(path):
  return json.loads(gzip.decompress(path.read_bytes()))
 for sport in ('football','basketball','volleyball'):
  detail=public/'sports-detail'/sport
  archive=detail/'history.json.gz'
  if not archive.is_file():continue
  history=read(archive)
  for day in days:
   path=detail/'form'/(day+'.json.gz')
   board=public/'sports-daily'/sport/(day+'.json.gz')
   if not path.is_file() or not board.is_file():continue
   doc=read(path)
   additions=prior_form(sport,day,read(board),history,doc.get('matches'))
   if not additions:continue
   doc['matches'].update(additions)
   path.write_bytes(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
   report[path.relative_to(public).as_posix()]={'fixtures':len(additions),
     'sides':sum(v is not None for r in additions.values() for v in r['records'])}
 return report


def main():
 check='--check-only' in sys.argv
 if not check and (os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook' or os.environ.get('GITHUB_REF')!='refs/heads/main'):raise SystemExit('Authorized main workflow only')
 tracked=subprocess.check_output(['git','ls-files','-z','dist'],cwd=ROOT).decode().strip('\0').split('\0')
 files,excluded=inventory(ROOT,tracked)
 plan=set_plan(files)
 packing=pack_counts(plan)
 base_files=len(files)-packing['saved']
 print(json.dumps({'files':base_files+3,'setArchive':packing,'bytes':sum(p.stat().st_size for p in files.values()),'excludedHiddenFiles':excluded,'limit':20000}))
 if check:return
 origin=site_url(os.environ.get('RALLYBOOK_SITE_URL',''))
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
 if subprocess.check_output(['git','status','--porcelain','--','dist'],cwd=ROOT).strip():raise RuntimeError('Commit public assets before deployment')
 if OUT.is_symlink():raise RuntimeError('Unsafe staging directory')
 if OUT.exists():shutil.rmtree(OUT)
 public=OUT/'public';public.mkdir(parents=True)
 for name,src in files.items():
  dest=public/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
 if 'center/hourly.js' in files:
  subprocess.run(['node',str(ROOT/'scripts/build-center-finals.cjs'),str(public)],cwd=ROOT,check=True,timeout=90)
 center=runpy.run_path(str(ROOT/'scripts/stage-center.py'))['build'](public,ASSET_LIMIT-base_files-3) if 'center/hourly.js' in files else {'addedFiles':0,'samples':[],'sports':{}}
 if center['sports']:
  subprocess.run([sys.executable,str(ROOT/'scripts/check-center-links.py'),str(public)],cwd=ROOT,check=True,timeout=180)
  subprocess.run([sys.executable,str(ROOT/'scripts/check-center-primary.py'),str(public)],cwd=ROOT,check=True,timeout=180)
 total=base_files+center['addedFiles']+1  # generated research-recent.json.gz
 stage_profile(public)
 master=stage_tournament_master(public,total+3<=ASSET_LIMIT)
 master_ready=master['status'] in ('ready','partial')
 weekly=stage_football_weekly(public,ASSET_LIMIT-total-2-int(master_ready))
 quality=stage_football_quality(public,ASSET_LIMIT-total-2-int(master_ready)-weekly['addedFiles'])
 index=json.loads((public/'daily/index.json').read_text())
 source=index.get('lastSuccessAt') or index.get('updatedAt')
 if not source:raise RuntimeError('Missing source timestamp')
 dt.datetime.fromisoformat(source.replace('Z','+00:00'))
 today=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date().isoformat()
 profiles=runpy.run_path(str(ROOT/'scripts/tennis_daily_profiles.py'))
 rolling=profiles['optional'](ROOT/'data/racket-ranks/TN.json.gz')
 index['tennisProfiles']=profiles['build'](public,today,stage=True,rolling=rolling)
 (public/'daily/index.json').write_text(json.dumps(index,ensure_ascii=False,sort_keys=True,separators=(',',':')),encoding='utf-8')
 run=os.environ.get('GITHUB_RUN_ID','')
 if not run.isdigit():raise RuntimeError('Missing GitHub run identity')
 status={'engine':'github-actions','repository':'pirat038038-BOAT/rallybook','branch':'main','cadence':'17 * * * * (UTC)','commit':commit,'runId':run,'runUrl':'https://github.com/pirat038038-BOAT/rallybook/actions/runs/'+run,'buildCreatedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'sourceUpdatedAt':source,'verifiedThrough':index.get('verifiedThrough',index.get('asOf')),'leagueCenters':center['sports'],'fileCount':total+2+int(master_ready)+weekly['addedFiles']+quality['addedFiles'],'footballStandingsQuality':quality,'footballWeeklyStandings':weekly,'tournamentMaster':master,'site':origin}
 status['supplementarySports']=center.get('supplement',{})
 health=public/'center/data/tour/health.json.gz'
 if health.exists():
  with gzip.open(health) as data:coverage=json.load(data)
  status['centerCoverage']={'day':coverage['day'],'tomorrow':coverage['tomorrow'],'sports':{
    s:{**{k:r.get(k) for k in ('dayCount','checked','lastCheck','linkedToday','both','timed','empty')},
       'tomorrow':{k:r['tomorrow'][k] for k in ('dayCount','checked','lastCheck')}}
    for s,r in coverage['sports'].items()}}
 # Each sport keeps its own evidence clock. A partial release must not
 # assign the deployment timestamp to a retained source.
 audit=runpy.run_path(str(ROOT/'scripts/audit-five-sport-freshness.py'))
 attempt=json.loads((public/'daily/last-attempt.json').read_text()) if 'daily/last-attempt.json' in files else {}
 core_index=json.loads((public/'sports-daily/index.json').read_text())

 live_sidecars=[]
 tomorrow=(dt.date.fromisoformat(today)+dt.timedelta(days=1)).isoformat()
 for selected,key in ((today,'tennisLiveSupplement'),(tomorrow,'tennisLiveNextDaySupplement')):
  live_sidecar='live-tennis-daily/tennis/'+selected+'.json.gz'
  if live_sidecar not in files:continue
  validator=runpy.run_path(str(ROOT/'scripts/tennis-workers-sidecar.py'))['validate']
  live=validator((public/live_sidecar).read_bytes(),selected)
  live_sidecars.append(live_sidecar)
  status[key]={'path':live_sidecar,**audit['live_summary'](live)}
 status['sportFreshness']=audit['audit'](index,attempt,core_index,dt.datetime.now(dt.timezone.utc),status.get('tennisLiveSupplement'))['sports']
 recovery_path='sports-daily/hourly-recovery.json'
 recovery=json.loads((public/recovery_path).read_text()) if recovery_path in files else {}
 recovery_tennis=recovery.get('tennis',{})
 if isinstance(recovery_tennis.get('attemptedAt'),str):
  failed=dt.datetime.fromisoformat(recovery_tennis['attemptedAt'])
  last_attempt=attempt.get('finishedAt')
  if not last_attempt or failed>dt.datetime.fromisoformat(last_attempt):
   status['sportFreshness']['tennis']['latestAttemptStatus']='failed'
   status['sportFreshness']['tennis']['lastFailedAttemptAt']=failed.isoformat()
   status['sportFreshness']['tennis']['lastFailureKinds']=recovery_tennis.get('failureKinds',[])
 from research_sources import primary
 status['recentResearch']=primary.stage(public,today,public/primary.TARGET)
 subprocess.run(['node','--max-old-space-size=3000',str(ROOT/'scripts/build-research-archives.cjs'),'--stage',str(public)],cwd=ROOT,check=True,timeout=320)
 status['sportFreshnessDate']=today
 status['archiveFormRecovery']=stage_prior_forms(public,(today,tomorrow))
 status['setArchive'],archive_samples=stage_set_archive(public,plan)
 # Include all generated files, even optional ones not present in Git.
 status['fileCount']=1+sum(p.is_file() for p in public.rglob('*'))
 if status['fileCount']>ASSET_LIMIT:raise ValueError('Release exceeds Workers free asset limit after packing')
 print(json.dumps({'publishedAssets':status['fileCount'],'headroom':ASSET_LIMIT-status['fileCount'],'setArchive':status['setArchive']}))
 (public/'release-status.json').write_text(json.dumps(status,separators=(',',':')),encoding='utf-8')
 names=set(REQUIRED)|{primary.TARGET,'career-high.json.gz','release-status.json','daily/update-health.json','odds-history/update-health.json','sports-extra/index.json','markets/index.json'}
 names.update(n for n in ('sports-center.html','center-data.js','center/hourly.js','center/data/catalog/FB.json.gz','center/data/catalog/BB.json.gz','center/data/catalog/VB.json.gz') if n in files)
 names.update(center['samples'])
 names.update(live_sidecars)
 names.update(n for n in files if n in {'tennis-net/'+today+'.json.gz','tennis-net/'+tomorrow+'.json.gz'})
 if 'daily/entry-ranks.json.gz' in files:names.add('daily/entry-ranks.json.gz')
 names.update({'badminton-free-results.json','badminton-season-calendar.json'}.intersection(files))
 names.update({'badminton-fixtures/oddspapi.json','badminton-fixtures/sources.json'}.intersection(files))
 names.update(status['archiveFormRecovery'])
 if master_ready:names.add('daily/tournament-master.json')
 if 'football-standings.html' in files:names.add('football-standings.html')
 if quality['status']=='ready':names.update({'football-standings-quality.html','football-standings-quality.js','sports-detail/football/standings-quality.json.gz'})
 if weekly['status']=='ready':
  names.update({'sports-detail/football/weekly-standings/index.json.gz','sports-detail/football/weekly-standings/'+weekly['latestWeek']+'.json.gz'})
 if 'tennis-league-center.html' in files:names.add('tennis-league-center.html')
 names.update(n for n in files if n.startswith('research-data/') and n.endswith('.json.gz'))
 names.update(n for n in files if n.endswith('/'+today+'.json.gz') and n.startswith(('daily/dates/','sports-daily/','sports-extra/','odds-history/','markets/dates/','moviodds-daily/')))
 priority_sports=('football','basketball','volleyball','badminton')
 names.add('sports-daily/priority-odds-health.json')
 for offset in range(8):
  day=(dt.date.fromisoformat(today)+dt.timedelta(days=offset)).isoformat()
  for folder in ('sports-daily/football','sports-detail/football/form','moviodds-daily/football'):
   name=f'{folder}/{day}.json.gz'
   if name in files:names.add(name)
 names.update(f'sports-daily/{sport}/{tomorrow}.json.gz' for sport in priority_sports)
 names.update(f'{folder}/{sport}/{tomorrow}.json.gz' for folder in ('moviodds-daily','odds-history') for sport in (*priority_sports,'tennis'))
 if recovery_path in files:
  names.add(recovery_path)
  for sport,days in recovery.get('sports',{}).items():
   if sport not in ('football','basketball','volleyball','badminton'):continue
   for day,report in days.items():
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) and report.get('state') in ('recovered','verified_empty'):
     names.add(f'sports-daily/{sport}/{day}.json.gz')
     names.add(f'sports-detail/{sport}/history.json.gz')
     if report.get('teamForm',{}).get('archiveSides') or report.get('teamForm',{}).get('previousRankSides'):
      names.add(f'sports-detail/{sport}/form/{day}.json.gz')
 names.update(basketball_readback_names(files,today))
 samples={n:hashlib.sha256((public/n).read_bytes()).hexdigest() for n in sorted(names) if (public/n).is_file()}
 samples.update(archive_samples)
 (OUT/'readback.json').write_text(json.dumps({'origin':origin,'commit':commit,'runId':run,'samples':samples,'setArchive':status['setArchive']},indent=2),encoding='utf-8')
if __name__=='__main__':main()
