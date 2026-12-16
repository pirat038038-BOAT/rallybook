"""Send verified data from private main to the SAME Site using GitHub OIDC.
No Work, GitHub PAT, browser token, or per-hour Site deployment is required.
"""
import base64,concurrent.futures,datetime as dt,gzip,hashlib,json,os,pathlib,re,subprocess,tempfile,time,urllib.request,urllib.parse,urllib.error
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
ORIGIN='https://rallybook-wta-th.primebead25.chatgpt.site'
_token=None;_token_at=0

def request(path,data=None,auth=False):
 global _token,_token_at
 for attempt in range(5):
  headers={'Accept':'application/json','User-Agent':'Rallybook-GitHub-Updater/1'}
  if auth:
   if not _token or time.time()-_token_at>180:
    target=os.environ['ACTIONS_ID_TOKEN_REQUEST_URL']+'&audience='+urllib.parse.quote(ORIGIN,safe='')
    req=urllib.request.Request(target,headers={'Authorization':'Bearer '+os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']})
    with urllib.request.urlopen(req,timeout=30) as response:_token=json.load(response)['value'];_token_at=time.time()
   headers['Authorization']='Bearer '+_token
  payload=None if data is None else json.dumps(data,separators=(',',':')).encode()
  if payload is not None:headers['Content-Type']='application/json'
  try:
   with urllib.request.urlopen(urllib.request.Request(ORIGIN+path,data=payload,headers=headers),timeout=90) as response:return json.load(response)
  except urllib.error.HTTPError as e:
   if e.code not in [429,500,502,503,504] or attempt==4:
    raise RuntimeError('Site request failed: HTTP '+str(e.code)+' '+e.read(600).decode(errors='replace')) from None
  except (TimeoutError,urllib.error.URLError):
   if attempt==4:raise RuntimeError('Site request timed out; previous snapshot is retained') from None
  time.sleep(min(2**attempt,16))

def verify_asset(path,expected,revision):
 for attempt in range(6):
  try:
   req=urllib.request.Request(ORIGIN+'/api/data/'+urllib.parse.quote(path)+'?verify='+revision,headers={'Cache-Control':'no-cache','Accept-Encoding':'identity','User-Agent':'Rallybook-GitHub-Updater/1'})
   with urllib.request.urlopen(req,timeout=90) as response:raw=response.read()
   if hashlib.sha256(raw).hexdigest()!=expected:raise RuntimeError('Published bytes differ: '+path)
   return path
  except urllib.error.HTTPError as error:
   if error.code not in [429,500,502,503,504] or attempt==5:raise RuntimeError(f'Readback failed for {path}: HTTP {error.code}') from None
   retry=error.headers.get('Retry-After','')
   delay=min(60,max(2**attempt,int(retry) if retry.isdigit() else 0))
  except (TimeoutError,urllib.error.URLError,ConnectionError):
   if attempt==5:raise RuntimeError('Readback repeatedly timed out: '+path) from None
   delay=min(2**attempt,30)
  time.sleep(delay)

def inventory():
 baseline=json.loads((ROOT/'data/site-static-baseline.json').read_text())['files']
 # Only tracked public assets, never repository files, credentials or caches.
 tracked=subprocess.check_output(['git','ls-files','-z','dist'],cwd=ROOT).decode().split('\0')
 files={}
 for p in tracked:
  if not p:continue
  path=ROOT/p
  if path.is_symlink() or not path.is_file():raise RuntimeError('Missing or unsafe public asset: '+p)
  raw=path.read_bytes();files[p.removeprefix('dist/')]=(hashlib.sha256(raw).hexdigest(),len(raw),path)
 return baseline,files

def native_asset(path):
 return path.endswith('.html') or path=='rallybook-connect-r357.zip'

def publication_plan(baseline,remote_files,files,*,today=None,deferred=None):
 # Never send HTML through the data uploader or mark it natively published.
 # An unshipped page must not freeze independently verified data/JS on existing pages.
 changed=[];pending_html=[]
 for path,(sha,size,file) in files.items():
  old=remote_files.get(path) or baseline.get(path)
  if not old or old['sha256']!=sha:
   if native_asset(path):
    pending_html.append(path);continue
   if size>6*1024*1024:
    # Only an older odds archive with an existing remote revision may be deferred.
    # Current-day assets, missing historical copies and unrelated assets fail closed.
    match=re.fullmatch(r'odds-history/(tennis|football|basketball|volleyball|badminton)/(\d{4}-\d{2}-\d{2})\.json\.gz',path)
    remote=remote_files.get(path)
    older=False
    if today is not None and match:
     try:older=dt.date.fromisoformat(match.group(2))<dt.date.fromisoformat(today)
     except ValueError:pass
    if deferred is not None and older and isinstance(remote,dict) and re.fullmatch(r'[a-f0-9]{64}',str(remote.get('sha256',''))) and type(remote.get('size')) is int and 0<remote['size']<=6*1024*1024:
     deferred.append({'path':path,'localSha256':sha,'localBytes':size,'retainedSha256':remote['sha256'],'retainedBytes':remote['size']})
     continue
    raise RuntimeError('Asset exceeds safe batch size; compress losslessly before publishing: '+path)
   changed.append((path,sha,size,file))
 return changed,sorted(pending_html)


def multipart_publication_plan(baseline, remote_files, files, staging, *, today):
 """Offline integration of the existing publisher and lossless packager.

 Planning itself has no network, activation, deletion or changes to dist.
 The caller must gate use on verified live reader rollout.
 Every generated asset is required for readback, even if reused remotely.
 Once a manifest exists, keep using it even if a later gzip becomes smaller.
 """
 import runpy
 stage = runpy.run_path(str(ROOT/'scripts/prepare-odds-archive-parts.py'))['stage_publication']
 staging = pathlib.Path(staging)
 if staging.resolve().is_relative_to((ROOT/'dist').resolve()):
  raise ValueError('Staging must be outside dist')
 # A previously published manifest may outlive the original static baseline.
 # Never report full archive readback if its logical source disappeared.
 for key in set(remote_files)|set(baseline):
  match = re.fullmatch(r'(odds-history/(?:tennis|football|basketball|volleyball|badminton)/\d{4}-\d{2}-\d{2})\.parts/manifest\.json',key)
  if match and match.group(1)+'.json.gz' not in files:
   raise RuntimeError('Published multipart archive source missing: '+match.group(1)+'.json.gz')
 ordinary = dict(files)
 packed = {}
 expected = {}
 uploads = []
 for logical,(sha,size,source) in sorted(files.items()):
  match = re.fullmatch(r'odds-history/(tennis|football|basketball|volleyball|badminton)/(\d{4}-\d{2}-\d{2})\.json\.gz', logical)
  if not match:
   continue
  manifest_path = logical[:-8]+'.parts/manifest.json'
  if size <= 6*1024*1024 and manifest_path not in remote_files and manifest_path not in baseline:
   continue
  if source is None or source.is_symlink() or not source.is_file():
   raise ValueError('Missing or unsafe archive: '+logical)
  raw = source.read_bytes()
  if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=sha:
   raise ValueError('Archive inventory changed: '+logical)
  plan = stage(raw, logical, staging/match.group(1)/match.group(2), remote_files)
  for key,digest,n,local in plan['expected']:
   if key in files or key in expected:
    raise ValueError('Generated publication path collision: '+key)
   expected[key]=(digest,n,local)
  uploads.extend(plan['changed'])
  packed[logical]={'archiveSha256':sha,'archiveBytes':size,'recordCount':plan['recordCount'],'manifestPath':manifest_path,'readbackPaths':[item[0] for item in plan['expected']]}
  del ordinary[logical]
 deferred=[]
 changed,html=publication_plan(baseline,remote_files,ordinary,today=today,deferred=deferred)
 # Unrelated oversized assets still fail closed under the existing plan.
 return {'changed':changed+uploads,'pendingNativeHtml':html,'pendingHistoricalAssets':deferred,
         'multipartArchives':packed,'multipartReadback':expected}


def public_bytes(path, revision, limit=4*1024*1024):
 # Bounded same-origin GET of native scripts/pages, without credentials.
 req=urllib.request.Request(ORIGIN+'/'+path+'?verify='+urllib.parse.quote(revision,safe=''),headers={'Cache-Control':'no-cache','Accept-Encoding':'identity','User-Agent':'Rallybook-GitHub-Updater/1'})
 with urllib.request.urlopen(req,timeout=20) as response:
  if urllib.parse.urlsplit(response.geturl()).netloc!=urllib.parse.urlsplit(ORIGIN).netloc:
   raise RuntimeError('Unexpected public route origin: '+path)
  raw=response.read(limit+1)
 if len(raw)>limit:raise RuntimeError('Public route exceeds preflight size budget: '+path)
 return raw

def verify_native_reader_routes(files, revision, *, fetch=public_bytes):
 from html.parser import HTMLParser
 bridge=files.get('runtime-data.js')
 if not bridge or hashlib.sha256(fetch('runtime-data.js',revision)).hexdigest()!=bridge[0]:
  raise RuntimeError('Native runtime data bridge checksum not verified')
 class Scripts(HTMLParser):
  def __init__(self):super().__init__();self.sources=[]
  def handle_starttag(self,tag,attrs):
   if tag!='script':return
   a=dict(attrs);src=a.get('src')
   if src and 'async' not in a and 'defer' not in a:
    u=urllib.parse.urljoin(ORIGIN+'/',src);p=urllib.parse.urlsplit(u)
    if p.scheme=='https' and p.netloc==urllib.parse.urlsplit(ORIGIN).netloc:self.sources.append(p.path)
 for page,consumer in [('odds-history.html','/api/data/odds-history.js'),('sports-match.html','/api/data/sports-match.js')]:
  parser=Scripts();parser.feed(fetch(page,revision).decode('utf-8'))
  required=['/runtime-data.js','/api/data/hub-core.js',consumer]
  if not all(p in parser.sources for p in required) or [parser.sources.index(p) for p in required]!=sorted(parser.sources.index(p) for p in required):
   raise RuntimeError('Native reader route not verified: '+page)

def resolve_multipart_approval(mode, baseline, remote, files, *, verify, verify_routes):
 """Auto rollout only after public reader and native route preflight.

 Explicit false remains a supported operator override before migration.
 A preflight failure in auto mode preserves the legacy plan; the existing
 no-downgrade guard still rejects fallback after a multipart manifest exists.
 """
 if mode=='true':return True,'explicit_approval'
 if mode in ('','false'):return False,'disabled'
 if mode!='auto':raise RuntimeError('Invalid multipart publication approval mode')
 needs=any(re.fullmatch(r'odds-history/(tennis|football|basketball|volleyball|badminton)/\d{4}-\d{2}-\d{2}\.json\.gz',p) and n>6*1024*1024 for p,(_,n,_) in files.items())
 needs=needs or any(re.fullmatch(r'odds-history/(tennis|football|basketball|volleyball|badminton)/\d{4}-\d{2}-\d{2}\.parts/manifest\.json',p) for p in set(remote['files'])|set(baseline))
 if not needs:return False,'not_needed'
 reader=files.get('hub-core.js')
 if not reader or not remote.get('revision'):return False,'reader_not_ready'
 try:
  verify('hub-core.js',reader[0],remote['revision'])
  verify_routes(files,remote['revision'])
 except (RuntimeError,ValueError,TimeoutError,OSError,urllib.error.URLError) as exc:
  print('Multipart auto preflight not ready: '+str(exc),flush=True)
  return False,'reader_not_ready'
 return True,'verified_auto'

PROFILE_GZIP='career-high.json.gz'
PROFILE_DAILY='career-high-daily.json'
def daily_profile_bytes(raw):
 """Minimal rank-only projection for Daily; no browser gzip support required."""
 data=json.loads(raw)
 out={'transport':'daily-career-high-v1','combinedCoverage':data.get('combinedCoverage')}
 for key in ('players','atpPlayers','explorerPlayers','archiveBestPlayers'):
  rows={}
  for ident,p in (data.get(key) or {}).items():
   if not isinstance(p,dict):continue
   row={f:p[f] for f in ('name','birthDate','source','provider','tour','explorerUrl','checkedAt') if f in p}
   row['records']={}
   for kind,r in (p.get('records') or {}).items():
    if not isinstance(r,dict):continue
    record={f:r[f] for f in ('rank','date','checkedAt') if f in r}
    if isinstance(r.get('observedHigh'),dict):
     record['observedHigh']={f:r['observedHigh'][f] for f in ('rank','date') if f in r['observedHigh']}
    row['records'][kind]=record
   rows[ident]=row
  out[key]=rows
 return json.dumps(out,ensure_ascii=False,separators=(',',':')).encode('utf-8')

def pack_profile_index(files, staging):
 """Lossless transport of the same saved profile bytes; legacy JSON stays intact."""
 source=files.get('career-high.json')
 if not source:return files
 raw=source[2].read_bytes()
 if hashlib.sha256(raw).hexdigest()!=source[0] or len(raw)!=source[1]:raise RuntimeError('Career-high source changed during packing')
 packed=gzip.compress(raw,compresslevel=9,mtime=0)
 if len(packed)>6*1024*1024:raise RuntimeError('Compressed profile exceeds safe batch size')
 path=staging/PROFILE_GZIP
 path.write_bytes(packed)
 daily=daily_profile_bytes(raw)
 if len(daily)>4*1024*1024:raise RuntimeError('Daily rank-only profile exceeds safe transport size')
 daily_path=staging/PROFILE_DAILY
 daily_path.write_bytes(daily)
 return {**files,PROFILE_GZIP:(hashlib.sha256(packed).hexdigest(),len(packed),path),PROFILE_DAILY:(hashlib.sha256(daily).hexdigest(),len(daily),daily_path)}

GAP_REPORT='tennis11-career-high-gaps.json'
GAP_GZIP=GAP_REPORT+'.gz'

def pack_gap_report(files, staging):
 """Publish the complete optional gap report as lossless gzip; never truncate."""
 source=files.get(GAP_REPORT)
 if not source:return files
 raw=source[2].read_bytes()
 if hashlib.sha256(raw).hexdigest()!=source[0] or len(raw)!=source[1]:
  raise RuntimeError('Gap report source changed during packing')
 packed=gzip.compress(raw,compresslevel=9,mtime=0)
 if len(packed)>6*1024*1024:
  raise RuntimeError('Compressed gap report exceeds safe batch size')
 path=staging/GAP_GZIP
 path.write_bytes(packed)
 return {**files,GAP_GZIP:(hashlib.sha256(packed).hexdigest(),len(packed),path)}

def defer_oversized_gap_report(files,remote,*,verify):
 """Only the named optional report may use the gzip transport instead of raw JSON."""
 local=files.get(GAP_REPORT)
 if not local or local[1]<=6*1024*1024:return files,[]
 compressed=files.get(GAP_GZIP)
 if not compressed or not compressed[2] or not 0<compressed[1]<=6*1024*1024:
  raise RuntimeError('Oversized gap report requires verified lossless gzip transport')
 packed=compressed[2].read_bytes()
 raw=gzip.decompress(packed)
 if len(packed)!=compressed[1] or hashlib.sha256(packed).hexdigest()!=compressed[0] or len(raw)!=local[1] or hashlib.sha256(raw).hexdigest()!=local[0]:
  raise RuntimeError('Gap report gzip transport does not match source')
 item={'path':GAP_REPORT,'localSha256':local[0],'localBytes':local[1],
       'replacementPath':GAP_GZIP,'replacementSha256':compressed[0],'legacyState':'not_verified'}
 old=remote['files'].get(GAP_REPORT)
 if old is not None:
  if not isinstance(old,dict) or not remote.get('revision') or not re.fullmatch(r'[a-f0-9]{64}',str(old.get('sha256',''))) or type(old.get('size')) is not int or not 0<old['size']<=6*1024*1024:
   raise RuntimeError('Invalid retained gap report manifest')
  verify(GAP_REPORT,old['sha256'],remote['revision'])
  item.update(retainedSha256=old['sha256'],retainedBytes=old['size'],legacyState='retained_verified')
 return {p:v for p,v in files.items() if p!=GAP_REPORT},[item]

def retain_oversized_profile(files, remote, *, verify):
 """Allow sports publication to proceed while retaining verified old profile bytes.
 Only the optional tennis profile index qualifies; never defer daily fixtures or
 reader JS. A missing legacy copy is allowed only with a lossless gzip replacement.
 """
 path='career-high.json'
 local=files.get(path)
 if not local or local[1]<=6*1024*1024:return files,[]
 old=remote['files'].get(path)
 if old is None and remote.get('revision'):
  compressed=files.get(PROFILE_GZIP)
  if compressed and compressed[2] and 0<compressed[1]<=6*1024*1024:
   packed=compressed[2].read_bytes()
   raw=gzip.decompress(packed)
   if len(packed)!=compressed[1] or hashlib.sha256(packed).hexdigest()!=compressed[0] or len(raw)!=local[1] or hashlib.sha256(raw).hexdigest()!=local[0]:
    raise RuntimeError('Profile gzip transport does not match source')
   item={'path':path,'localSha256':local[0],'localBytes':local[1],
         'replacementPath':PROFILE_GZIP,'replacementSha256':compressed[0],'legacyState':'not_verified'}
   return {p:v for p,v in files.items() if p!=path},[item]
 if not isinstance(old,dict) or not remote.get('revision') or not re.fullmatch(r'[a-f0-9]{64}',str(old.get('sha256',''))) or type(old.get('size')) is not int or not 0<old['size']<=6*1024*1024:
  raise RuntimeError('Oversized profile index has no verified-size remote copy: '+path)
 verify(path,old['sha256'],remote['revision'])
 kept={'path':path,'localSha256':local[0],'localBytes':local[1],'retainedSha256':old['sha256'],'retainedBytes':old['size']}
 return {p:v for p,v in files.items() if p!=path},[kept]

def select_publication_plan(baseline, remote, files, staging, *, today, approved, verify):
 """Default to the existing publisher. Opt-in requires a verified live reader."""
 files,pending_profiles=retain_oversized_profile(files,remote,verify=verify)
 files,pending_gaps=defer_oversized_gap_report(files,remote,verify=verify)
 remote_files=remote['files']
 has_parts=any(re.fullmatch(r'odds-history/(tennis|football|basketball|volleyball|badminton)/\d{4}-\d{2}-\d{2}\.parts/manifest\.json',p) for p in set(remote_files)|set(baseline))
 if not approved:
  if has_parts:
   raise RuntimeError('Multipart archives already published; cannot revert to legacy uploader without a verified migration')
  deferred=[]
  changed,html=publication_plan(baseline,remote_files,files,today=today,deferred=deferred)
  return {'changed':changed,'pendingNativeHtml':html,'pendingHistoricalAssets':deferred,'pendingProfileAssets':pending_profiles,'pendingGapAssets':pending_gaps,'multipartArchives':{},'multipartReadback':{}}
 reader=files.get('hub-core.js')
 if not reader or not remote.get('revision'):
  raise RuntimeError('Multipart rollout requires an existing verified browser reader')
 # Require the exact checked-out reader to be publicly readable BEFORE upload.
 verify('hub-core.js',reader[0],remote['revision'])
 plan=multipart_publication_plan(baseline,remote_files,files,staging,today=today)
 plan['pendingProfileAssets']=pending_profiles
 plan['pendingGapAssets']=pending_gaps
 # Reuse only publicly readable bytes, not just remote manifest claims.
 changed_paths={x[0] for x in plan['changed']}
 for key,(sha,_,_) in plan['multipartReadback'].items():
  if key not in changed_paths:
   verify(key,sha,remote['revision'])
 return plan

def publication_readback_hashes(files, paths, plan):
 """Use generated parts instead of a stale logical gzip for multipart archives."""
 packed=plan['multipartArchives']
 gaps=plan.get('pendingGapAssets',[])
 retained={item['path']:item['retainedSha256'] for item in plan['pendingHistoricalAssets']+plan.get('pendingProfileAssets',[])+gaps if 'retainedSha256' in item}
 replacements=gaps+plan.get('pendingProfileAssets',[])
 unavailable={item['path'] for item in replacements if 'retainedSha256' not in item}
 result={p:retained.get(p,files[p][0]) for p in paths if p in files and p not in packed and p not in unavailable and not native_asset(p)}
 for item in replacements:
  if 'replacementPath' in item:result[item['replacementPath']]=item['replacementSha256']
 result.update(retained)
 result.update({p:entry[0] for p,entry in plan['multipartReadback'].items()})
 return result

def sports_daily_layout_readback(files, hashes, pending_html):
 """Verify published reader bytes independently of optional data providers."""
 path='sports-daily.js'
 if path not in files or hashes.get(path)!=files[path][0]:
  raise RuntimeError('Daily sports reader not checksum verified')
 code=files[path][2].read_text(encoding='utf-8')
 return {'readerSha256':hashes[path],'assetReadbackVerified':True,
  'continuousTableCodePresent':"shown.length?table(shown,sport):" in code and "u.searchParams.delete('view')" in code,
  'legacyShellAdapterPresent':'async function start(){syncContinuousDailyShell(document);' in code,
  'nativeHtmlPending':'sports.html' in pending_html,
  'browserRenderingVerified':False}

BASKETBALL_DASHBOARD_ASSETS=(
 'basketball-api/recovery-health.json.gz',
 'basketball-api/recovery-coverage-history.json.gz',
 'basketball-api/column-coverage-history.json.gz',
)

def basketball_dashboard_readback(files, hashes):
 """Evidence for the exact public dashboard assets, even when unchanged."""
 reader='sports-daily.js'
 present=[p for p in BASKETBALL_DASHBOARD_ASSETS if p in files]
 missing=[p for p in BASKETBALL_DASHBOARD_ASSETS if p not in files]
 required=[reader,*present]
 if any(p not in files or hashes.get(p)!=files[p][0] for p in required):
  raise RuntimeError('Basketball dashboard assets not checksum verified')
 return {'scope':'public_asset_bytes_not_browser_rendering_or_data_freshness',
         'readerSha256':hashes[reader],
         'assetHashes':{p:hashes[p] for p in present},
         'missingAssets':missing,
         'allDashboardAssetsVerified':not missing,
         'browserRenderingVerified':False}

FOOTBALL_MASTER = 'sports-detail/football/league-master.json.gz'
FOOTBALL_MASTER_READER = 'football-coverage-center.js'
FOOTBALL_COLUMN_DASHBOARD = 'sports-detail/football/column-dashboard.json.gz'


def football_master_readback(files, hashes):
 """Record the verified football directory and its reader after public readback."""
 if FOOTBALL_MASTER not in files:
  return None
 required = (FOOTBALL_MASTER, FOOTBALL_MASTER_READER)
 if any(p not in files or hashes.get(p) != files[p][0] for p in required):
  raise RuntimeError('Football league master assets not checksum verified')
 doc = json.loads(gzip.decompress(files[FOOTBALL_MASTER][2].read_bytes()))
 leagues = doc.get('leagues')
 if (doc.get('sport') != 'football' or doc.get('version') != '12.0'
     or not isinstance(leagues, list) or len(leagues) != doc.get('totals', {}).get('verifiedEspnNative')):
  raise RuntimeError('Invalid Football league master')
 return {'path':FOOTBALL_MASTER, 'readerPath':FOOTBALL_MASTER_READER,
         'sha256':hashes[FOOTBALL_MASTER], 'readerSha256':hashes[FOOTBALL_MASTER_READER],
         'verifiedEspnNative':len(leagues), 'readbackVerified':True}


def football_column_dashboard_readback(files, hashes):
 """Public checksum receipt, not a claim that the browser rendered or coverage passed."""
 if FOOTBALL_COLUMN_DASHBOARD not in files:return None
 required=(FOOTBALL_COLUMN_DASHBOARD,FOOTBALL_MASTER_READER)
 if any(p not in files or hashes.get(p)!=files[p][0] for p in required):
  raise RuntimeError('Football column dashboard assets not checksum verified')
 doc=json.loads(gzip.decompress(files[FOOTBALL_COLUMN_DASHBOARD][2].read_bytes()))
 days=doc.get('days')
 if doc.get('sport')!='football' or doc.get('version')!='13.13' or not isinstance(days,list) or len(days)!=3 or not all(isinstance(d,dict) and isinstance(d.get('date'),str) and d.get('state') in ('observed','empty','snapshot_unavailable_or_invalid') for d in days):
  raise RuntimeError('Invalid Football column dashboard')
 return dict(path=FOOTBALL_COLUMN_DASHBOARD,readerPath=FOOTBALL_MASTER_READER,sha256=hashes[FOOTBALL_COLUMN_DASHBOARD],
  readerSha256=hashes[FOOTBALL_MASTER_READER],checkedAt=doc.get('checkedAt'),days=[dict(date=d['date'],state=d['state'],evaluatedRows=d.get('evaluatedRows')) for d in days],
  readbackVerified=True,browserRenderingVerified=False)


def sportapi_board_readback(files, hashes, today):
 """Report only checksum-verified assets, not browser rendering or unique matches."""
 path='sportapi-ai-football-board.json'
 if path not in files:return None
 required=(path,'sports-daily.js')
 if any(p not in hashes or hashes[p]!=files[p][0] for p in required):
  raise RuntimeError('SportAPI.ai board assets not checksum verified')
 doc=json.loads(files[path][2].read_text())
 if doc.get('provider')!='SportAPI.ai' or not isinstance(doc.get('days'),dict):
  raise RuntimeError('Invalid SportAPI.ai board projection')
 def counts(day):
  rows=day.get('matches',[])
  active=[r for r in rows if isinstance(r,dict) and r.get('status') in ('scheduled','live')]
  def valid(r):
   pair=r.get('standings')
   if not isinstance(pair,dict) or not isinstance(pair.get('season'),str) or not pair['season'].strip():return False
   try:
    checked=dt.datetime.fromisoformat(pair['checkedAt'].replace('Z','+00:00'))
    projected=dt.datetime.fromisoformat(doc['checkedAt'].replace('Z','+00:00'))
    if not 0<=(projected-checked).total_seconds()<=86400:return False
   except (ValueError,TypeError,AttributeError,KeyError):return False
   for side in ('a','b'):
    row=pair.get(side)
    if not isinstance(row,dict) or not all(type(row.get(k)) is int for k in ('rank','points','wins','draws','losses')):return False
    if row['rank']<1 or any(row[k]<0 for k in ('wins','draws','losses')):return False
   return True
  complete=sum(valid(r) for r in active)
  return {'matches':len(rows),'window':day.get('window','unavailable'),
          'activeMatches':len(active),'standingsCompleteMatches':complete,
          'standingsMissingMatches':len(active)-complete,
          'standingsCoveragePct':round(100*complete/len(active),2) if active else None}
 day=doc['days'].get(today,{})
 return {'enabled':doc.get('enabled') is True,'checkedAt':doc.get('checkedAt'),
  'date':today,**counts(day),
  'dates':{k:counts(v) for k,v in doc['days'].items()},
  'sha256':hashes[path],'readerSha256':hashes['sports-daily.js'],'assetReadbackVerified':True,
  'scope':'separate source rows; not canonical counts or browser rendering'}

def verified_tennis_source_proof(index, report, attempt, now):
 # Bind publication to the same actual collection, not merely a retained day.
 # A partial source result may still contain valid current-day observations.
 today=now.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()
 source=index.get('lastSuccessAt')
 count=report.get('freshMatches')
 try:
  observed=dt.datetime.fromisoformat(source)
  finished=dt.datetime.fromisoformat(attempt.get('finishedAt'))
  valid_time=(observed.tzinfo is not None and finished.tzinfo is not None
              and observed<=finished<=now and observed.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()==today)
 except (TypeError,ValueError,OverflowError):
  valid_time=False
 pages=report.get('sourcePages')
 failures=report.get('sourceFailures')
 if not (valid_time and index.get('verifiedThrough')==today
         and report.get('startedAt')==source and attempt.get('startedAt')==source
         and attempt.get('status') in ('updated','partial','updated_with_unresolved')
         and type(count) is int and count>0
         and type(attempt.get('freshMatches')) is int and attempt['freshMatches']==count
         and isinstance(failures,list)
         and isinstance(pages,list) and any(isinstance(p,dict) and p.get('sourceDate')==today
             and not p.get('error') and type(p.get('matches')) is int and p['matches']>0 for p in pages)):
  raise RuntimeError('Tennis collection evidence mismatch; refusing publication before activation')
 return {'verifiedThrough':today,'sourceUpdatedAt':source,'freshMatches':count,'sourceFailures':len(failures)}

def main():
 with tempfile.TemporaryDirectory(prefix='rallybook-publish-') as staging:
  publish(pathlib.Path(staging))

def publish(staging):
 if os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook' or os.environ.get('GITHUB_REF')!='refs/heads/main':raise SystemExit('Only the authorized main-branch GitHub runner can publish')
 index=json.loads((ROOT/'dist/daily/index.json').read_text());report=json.loads((ROOT/'dist/daily/reconciliation-report.json').read_text())
 attempt=json.loads((ROOT/'dist/daily/last-attempt.json').read_text())
 now=dt.datetime.now(ZoneInfo('Asia/Bangkok'))
 today=now.date().isoformat()
 proof=verified_tennis_source_proof(index,report,attempt,now)
 baseline,files=inventory();files=pack_gap_report(pack_profile_index(files,staging),staging);remote=request('/api/updates/manifest')
 sports=('football','basketball','volleyball','badminton')
 mandatory={'daily/index.json','daily/update-health.json',f'daily/dates/{today}.json.gz','sports-daily/index.json'}
 mandatory.update(f'sports-daily/{sport}/{today}.json.gz' for sport in sports)
 if 'daily/tennis-match-quality.json' in files:mandatory.add('daily/tennis-match-quality.json')
 if 'daily/level-coverage.json' in files:mandatory.add('daily/level-coverage.json')
 # Optional expansion is verified independently; its failure does not
 # remove or block the existing five sports.
 extra_index='sports-extra/index.json'
 if extra_index in files:
  mandatory.add(extra_index)
  mandatory.update(p for p in files if p.startswith('sports-extra/') and p.endswith('/'+today+'.json.gz'))
 # Read back the real odds audit and any published current-day odds history,
 # even if a provider returned no new quotes in this run.
 mandatory.update({'odds-history/update-health.json','markets/index.json','odds-history/free-quota-plan.json'})
 mandatory.update(p for p in [f'markets/dates/{today}.json.gz',*[f'odds-history/{sport}/{today}.json.gz' for sport in ('tennis',*sports)]] if p in files)

 mandatory.add('sports-daily.js')
 mandatory.update(p for p in ('daily.js','career-high-resolver.js',PROFILE_GZIP,PROFILE_DAILY,GAP_GZIP) if p in files)
 mandatory.update(p for p in BASKETBALL_DASHBOARD_ASSETS if p in files)
 if FOOTBALL_MASTER in files:mandatory.update((FOOTBALL_MASTER,FOOTBALL_MASTER_READER))
 if FOOTBALL_COLUMN_DASHBOARD in files:mandatory.update((FOOTBALL_COLUMN_DASHBOARD,FOOTBALL_MASTER_READER))
 if 'sportapi-ai-football-board.json' in files:mandatory.add('sportapi-ai-football-board.json')
 if not mandatory<=files.keys():raise RuntimeError('Missing mandatory public sports assets: '+str(sorted(mandatory-files.keys())))
 missing=set(baseline)-set(files)
 if missing:raise RuntimeError('Public history/assets disappeared locally; refusing publication: '+str(sorted(missing)[:5]))
 approved,rollout=resolve_multipart_approval(os.environ.get('RALLYBOOK_MULTIPART_PUBLICATION_APPROVED',''),baseline,remote,files,verify=verify_asset,verify_routes=verify_native_reader_routes)
 print('Multipart rollout status: '+rollout,flush=True)
 plan=select_publication_plan(baseline,remote,files,staging,today=today,approved=approved,verify=verify_asset)
 changed,pending_html,pending_history=plan['changed'],plan['pendingNativeHtml'],plan['pendingHistoricalAssets']
 # Confirm retained public bytes BEFORE activation; no silent loss of archives.
 for item in pending_history:
  verify_asset(item['path'],item['retainedSha256'],remote['revision'])
  print('Historical update deferred (full archive remains in GitHub): '+item['path'],flush=True)
 pending_profiles=plan.get('pendingProfileAssets',[])
 pending_gaps=plan.get('pendingGapAssets',[])
 for item in pending_gaps:print('Optional gap report uses lossless gzip; legacy JSON '+item['legacyState']+': '+item['path'],flush=True)
 for item in pending_profiles:
  print(('Tennis profile uses lossless gzip; no verified legacy JSON: ' if 'replacementPath' in item else 'Tennis profile update deferred; previous public checksum verified; full index remains in GitHub: ')+item['path'],flush=True)
 if pending_html:print('Native HTML publication still required (not uploaded by data workflow): '+', '.join(pending_html),flush=True)
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
 start=request('/api/updates/start',{'parent':remote['revision'],'commit':commit},True)
 batches=[];batch=[];size=0
 for path,sha,n,file in sorted(changed):
  if batch and (len(batch)>=32 or size+n>4*1024*1024):batches.append(batch);batch=[];size=0
  batch.append((path,sha,n,file));size+=n
 if batch:batches.append(batch)
 for i,batch in enumerate(batches):
  payload=[{'path':p,'sha256':sha,'base64':base64.b64encode(f.read_bytes()).decode()} for p,sha,n,f in batch]
  request('/api/updates/batch',{'revision':start['revision'],'index':i,'files':payload},True)
  print(f'Uploaded and checksum-verified batch {i+1}/{len(batches)} ({len(batch)} files)',flush=True)
 active=request('/api/updates/activate',{'revision':start['revision'],'batches':len(batches),'fileCount':len(changed),'proof':proof},True)
 # Read every changed data asset byte-for-byte through the browser API.
 # HTML is published separately: the host can inject per-request scripts into HTML,
 # so its delivered bytes are not a stable data checksum (unlike JSON/gzip/JS).
 paths={p for p,_,_,_ in changed}|mandatory
 bootstrap_path=ROOT/'data/runtime-migration-readback.json'
 bootstrap=json.loads(bootstrap_path.read_text()) if bootstrap_path.exists() else {}
 baseline_verified=bootstrap.get('allHashesMatch') is True and bootstrap.get('site')==ORIGIN and bootstrap.get('revision')==remote['revision']
 if not (ROOT/'data/github-readback.json').exists() and not baseline_verified:paths.update(remote['files'])
 hashes=publication_readback_hashes(files,paths,plan)
 paths=set(hashes)
 def verify(path):return verify_asset(path,hashes[path],active['revision'])
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  for _ in pool.map(verify,sorted(paths)):pass
 status=request('/api/updates/status')
 if status.get('revision')!=active['revision']:raise RuntimeError('Readback did not return the activated snapshot')
 summary={'site':ORIGIN,'revision':active['revision'],'commit':commit,'changedFiles':len(changed),'readbackFiles':len(paths),'verifiedThrough':proof['verifiedThrough'],'sourceUpdatedAt':proof['sourceUpdatedAt'],'activatedAt':active['activatedAt'],'workRequired':bool(pending_html),'dataPublicationVerified':not (pending_history or pending_profiles or pending_gaps),'pendingProfileAssets':pending_profiles,'pendingGapAssets':pending_gaps,'profilePublicationVerified':not pending_profiles,'currentDayPublicationVerified':True,'pendingHistoricalAssets':pending_history,'pendingNativeHtml':pending_html}
 if PROFILE_GZIP in files:
  source=files['career-high.json']
  compressed=files[PROFILE_GZIP]
  summary['profileCompressedReadback']={'path':PROFILE_GZIP,'sourceSha256':source[0],'sourceBytes':source[1],'compressedSha256':compressed[0],'compressedBytes':compressed[1],'readbackVerified':hashes.get(PROFILE_GZIP)==compressed[0]}
  summary['profilePublicationVerified']=summary['profileCompressedReadback']['readbackVerified']
 if GAP_GZIP in files:
  summary['gapReportCompressedReadback']={'path':GAP_GZIP,'sourceSha256':files[GAP_REPORT][0],'sourceBytes':files[GAP_REPORT][1],'compressedSha256':files[GAP_GZIP][0],'compressedBytes':files[GAP_GZIP][1],'readbackVerified':hashes.get(GAP_GZIP)==files[GAP_GZIP][0]}
 summary['tennisDailyReaderReadback']={p:hashes.get(p)==files[p][0] for p in ('daily.js','career-high-resolver.js') if p in files}
 summary['multipartArchives']=plan['multipartArchives']
 summary['multipartRolloutStatus']=rollout
 # These hashes were read through the existing Site, not merely from GitHub.
 board=json.loads((ROOT/'dist/sports-daily/index.json').read_text())
 summary['sportsDaily']={}
 for sport in sports:
  doc=json.loads(gzip.decompress((ROOT/'dist/sports-daily'/sport/(today+'.json.gz')).read_bytes()))
  summary['sportsDaily'][sport]={'date':today,'matches':len(doc['matches']),
   'attemptedAt':doc.get('attemptedAt'),'connectionStatus':doc.get('connectionStatus'),
   'sha256':files[f'sports-daily/{sport}/{today}.json.gz'][0],'readbackVerified':True}
 summary['sportsIndexUpdatedAt']=board.get('updatedAt')
 summary['sportsDailyLayout']=sports_daily_layout_readback(files,hashes,pending_html)
 summary['basketballDashboard']=basketball_dashboard_readback(files,hashes)
 football_master = football_master_readback(files,hashes)
 if football_master is not None:summary['footballLeagueMaster']=football_master
 column_dashboard=football_column_dashboard_readback(files,hashes)
 if column_dashboard is not None:summary['footballColumnDashboard']=column_dashboard
 sportapi=sportapi_board_readback(files,hashes,today)
 if sportapi is not None:summary['sportApiAiFootballBoard']=sportapi
 summary['oddsFreshness']=json.loads((ROOT/'dist/odds-history/update-health.json').read_text())
 summary['oddsReadbackVerified']=not pending_history
 summary['currentDayOddsReadbackVerified']=True
 summary['readbackAt']=dt.datetime.now(dt.timezone.utc).isoformat()
 summary['runId']=os.environ['GITHUB_RUN_ID']
 record=ROOT/'data/github-readback.json';record.write_text(json.dumps(summary,indent=2)+'\n')
 subprocess.run(['git','add','data/github-readback.json'],cwd=ROOT,check=True)
 subprocess.run(['git','commit','-m','Record verified Rallybook live data readback'],cwd=ROOT,check=True)
 subprocess.run(['python3','scripts/push-verified-main.py'],cwd=ROOT,check=True)
 print(json.dumps(summary,indent=2))
 if os.environ.get('GITHUB_STEP_SUMMARY'):
  with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write('### Current Rallybook data updated and read back (pending historical/profile assets and native HTML tracked separately)\n```json\n'+json.dumps(summary,indent=2)+'\n```\n')
if __name__=='__main__':main()
