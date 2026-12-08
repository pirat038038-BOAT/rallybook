"""One unattended local collection cycle with persistent database and aggregate health.
The OS scheduler runs this on a durable private host, never an ephemeral runner.
No database initialization, public projection, or paid API calls.
"""
import argparse,datetime as dt,json,os,pathlib,runpy,sqlite3,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-queue.py'))
P=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile-queue.py'))
C=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-catalog-import.py'))

def run_once(con,archive,now,lookup=Q['W']['fetch'],profile_fetch=P['P']['fetch'],*,catalog=None,batch_profiles=False):
 today=dt.datetime.fromtimestamp(now,dt.timezone(dt.timedelta(hours=7))).date()
 result={'schema':1,'scope':'local_scheduled_candidate_worker_not_verified_or_published',
  'checkedAt':dt.datetime.fromtimestamp(now,dt.timezone.utc).isoformat(),
  'networkCycleInvoked':False}
 if con.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
  return {**result,'state':'database_invalid'}
 ids=[]
 if archive.is_symlink():return {**result,'state':'archive_invalid','eligibleArchiveIds':None}
 if archive.is_file():
  try:ids=Q['seed_ids'](Q['R']['read'](archive),today)
  except (OSError,ValueError,TypeError,KeyError,AttributeError):
   return {**result,'state':'archive_invalid','eligibleArchiveIds':None}
 elif archive.exists() or catalog is None:
  return {**result,'state':'archive_missing','eligibleArchiveIds':None}
 result['eligibleArchiveIds']=len(ids)
 result['catalogStatus']='not_configured'
 if catalog is not None:
  try:validated=C['read_catalog'](catalog,now)
  except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):return {**result,'state':'catalog_invalid','catalogStatus':'invalid'}
  # Seed real archive IDs first; the catalog never overwrites an existing job.
  Q['seed'](con,ids,now)
  result.update(C['import_catalog'](con,validated,now))
 if not ids and catalog is None:
  return {**result,'state':'waiting_source',**Q['report'](con,now)}
 # An invalid input or absence of both approved inputs must not initiate requests.
 # Never silently initialize a new quota ledger on a scheduled run.
 Q['seed'](con,ids,now)
 result['networkCycleInvoked']=True
 if batch_profiles:
  batch=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile-batch.py'))
  state,counts=batch['full_cycle'](con,now,lookup)
  result['profileBatch']=counts
 else:state=P['full_cycle'](con,now,lookup,profile_fetch)
 return {**Q['report'](con,now),**result,'state':state,'profiles':P['report'](con,now)}

def validate_paths(db,archive,report):
 if not report.parent.is_dir() or report.is_symlink() or report.resolve().is_relative_to(ROOT):
  raise ValueError('Private existing report directory outside repository required')
 # Prevent accidental replacement of the ledger or ranking archive.
 if report.resolve() in (db.resolve(),archive.resolve()):raise ValueError('Report must be separate')
 if report.exists() and not report.is_file():raise ValueError('Invalid report target')

def save_report(path,doc):
 # A unique temporary file avoids partial JSON and overlapping temp writes.
 # Only aggregate state is written; never raw API payloads or identifiers.
 with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix='.badminton-health-',delete=False) as f:
  temp=pathlib.Path(f.name)
  try:
   json.dump(doc,f,ensure_ascii=False,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
  except BaseException:
   f.close();temp.unlink(missing_ok=True);raise
 try:os.replace(temp,path)
 finally:temp.unlink(missing_ok=True)

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--db',type=pathlib.Path);p.add_argument('--archive',type=pathlib.Path,default=Q['R']['STORE'])
 p.add_argument('--report',type=pathlib.Path);p.add_argument('--self-test',action='store_true')
 p.add_argument('--catalog',type=pathlib.Path,help='Explicit trusted local candidate-only catalog')
 p.add_argument('--batch-profiles',action='store_true',help='Opt in to bounded 50-entity profile requests')
 a=p.parse_args()
 if a.self_test:self_test();return
 if not a.db or not a.report:p.error('Supply existing durable database and distinct private report path')
 try:
  validate_paths(a.db,a.archive,a.report)
  if a.catalog is not None and a.report.resolve()==a.catalog.resolve():raise ValueError('Report must not replace catalog')
 except (OSError,ValueError) as e:
  print('Invalid worker paths:',type(e).__name__,file=sys.stderr);sys.exit(1)
 now=int(dt.datetime.now(dt.timezone.utc).timestamp())
 try:
  con=Q['open_db'](a.db)
  try:doc=run_once(con,a.archive,now,catalog=a.catalog,batch_profiles=a.batch_profiles)
  finally:con.close()
 except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error) as e:
  doc={'schema':1,'scope':'local_scheduled_candidate_worker_not_verified_or_published',
   'checkedAt':dt.datetime.fromtimestamp(now,dt.timezone.utc).isoformat(),
   'state':'worker_error','errorType':type(e).__name__}
 try:save_report(a.report,doc)
 except (OSError,ValueError) as e:
  print('Could not write health report:',type(e).__name__,file=sys.stderr);sys.exit(1)
 print(json.dumps(doc,ensure_ascii=False))
 if doc['state'] in ('database_invalid','archive_invalid','archive_missing','catalog_invalid','worker_error'):sys.exit(1)

def self_test():
 with tempfile.TemporaryDirectory() as tmp:
  root=pathlib.Path(tmp);db=root/'q.sqlite';archive=root/'rank.json';out=root/'health.json'
  t=1800000000//Q['DAY']*Q['DAY']
  c=Q['open_db'](db,True)
  calls=[]
  def lookup(ids,contact):
   calls.append('lookup')
   return {'candidates':[{'bwfIdCandidate':b,'wikidataId':'Q'+b,'identityStatus':'candidate_not_verified'} for b in ids],
    'missingIds':[],'conflictingIds':[]}
  def profile(b,q,contact,today):
   calls.append('profile')
   return {'scope':'wikidata_profile_candidate_not_verified','bwfIdCandidate':b,'wikidataId':q,
    'imageLicenseStatus':'not_checked','license':'CC0','sourceRevision':1}
  def cycle(now):return run_once(c,archive,now,lookup,profile)
  assert cycle(t)['state']=='archive_missing'
  archive.write_text('bad')
  assert cycle(t)['state']=='archive_invalid'
  archive.write_text('{"rows":[]}')
  assert cycle(t)['state']=='waiting_source' and not calls
  row={'publishedDate':'2026-11-24','discipline':'MS','bwfId':'100','rank':1,'points':0,'source':'https://bwfbadminton.com/rankings/'}
  archive.write_text(json.dumps({'rows':[row]}))
  assert cycle(t)['state']=='lookup_completed'
  c.close();c=Q['open_db'](db)
  assert cycle(t+3600)['state']=='profile_candidate_saved'
  assert cycle(t+7200)['state']=='daily_cap'
  archive.write_text('{"rows":[]}')
  assert cycle(t+Q['DAY'])['state']=='waiting_source' and calls==['lookup','profile']
  archive.write_text(json.dumps({'rows':[row,dict(row,bwfId='200',rank=2)]}))
  result=cycle(t+Q['DAY'])
  assert result['state']=='lookup_completed' and result['eligibleArchiveIds']==2
  validate_paths(db,archive,out);save_report(out,result)
  assert json.loads(out.read_text())==result
  try:validate_paths(db,archive,db)
  except ValueError:pass
  else:raise AssertionError('Ledger replacement allowed')
  c.close()
 with tempfile.TemporaryDirectory() as tmp:
  root=pathlib.Path(tmp);c=Q['open_db'](root/'q.sqlite',True);archive=root/'missing.json';cat=root/'cat.json'
  stamp=dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()
  data={'schema':1,'scope':'wikidata_candidate_inventory_not_bwf_ranking','source':Q['W']['ENDPOINT'],'property':'P3620','license':'CC0','identityVerified':False,'checkedAt':stamp,'responseRows':1,'distinctMappings':1,'numericIds':1,'nonNumericIdsExcluded':0,'conflictingIdsExcluded':0,'candidateCount':1,'candidates':[{'bwfIdCandidate':'100','wikidataId':'Q100'}]}
  cat.write_text(json.dumps(data))
  result=run_once(c,archive,t,lookup,profile,catalog=cat)
  assert result['state']=='profile_candidate_saved' and result['catalogNewSeeds']==1 and result['eligibleArchiveIds']==0
  result=run_once(c,archive,t+3600,lookup,profile,catalog=cat)
  assert result['catalogNewSeeds']==0
  cat.write_text('invalid')
  result=run_once(c,archive,t+Q['DAY'],lookup,profile,catalog=cat)
  assert result['state']=='catalog_invalid' and not result['networkCycleInvoked']
  c.close()
 print('PASS: scheduled worker source gate, catalog-only mode, persistent next-day queue, shared cap, aggregate report')
if __name__=='__main__':main()
