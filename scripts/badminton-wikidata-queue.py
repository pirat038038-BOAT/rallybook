"""Persistent local Wikidata candidate queue; bounded single-request worker.
No automatic publication or official identity binding. Run only on a durable
private host, not an ephemeral runner or public repository.
"""
import argparse,datetime as dt,json,pathlib,re,runpy,sqlite3,sys,tempfile,urllib.error
from email.utils import parsedate_to_datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
W=runpy.run_path(str(ROOT/'scripts/badminton-wikidata.py'))
R=runpy.run_path(str(ROOT/'scripts/badminton-ranking.py'))
DAY=86400
CAP=2
CONTACT='https://github.com/pirat038038-BOAT/rallybook'
SCHEMA="""
CREATE TABLE config (key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE queue (bwf TEXT PRIMARY KEY, due INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 status TEXT NOT NULL DEFAULT 'pending', candidate TEXT, reservation_id INTEGER REFERENCES reservations(id));
CREATE TABLE reservations (id INTEGER PRIMARY KEY, at INTEGER NOT NULL);
INSERT INTO config VALUES ('schema','2'),('pauseUntil','0');
"""
def open_db(path,initialize=False):
 if path.resolve().is_relative_to(ROOT) or path.is_symlink():raise ValueError('Private durable database outside repository required')
 if initialize:
  if path.exists():raise ValueError('Database already exists')
  # exclusive creation avoids accidental reinitialization
  with path.open('xb'):pass
  con=sqlite3.connect(path)
  try:con.executescript(SCHEMA)
  finally:con.close()
 con=sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True,timeout=5)
 try:
  if con.execute("SELECT value FROM config WHERE key='schema'").fetchone()!=('2',):raise ValueError('Unknown queue schema')
 except Exception:
  con.close();raise
 return con

def seed_ids(rows,today):
 # Use only actual approved archive observations, never guessed name
 # matches or a provider ID from another sport. Dedup doubles members.
 ids=set()
 for raw in rows:
  row=R['approved_observation'](raw,today)
  ids.update(row['bwfId'].split('+'))
 for bid in ids:W['query']([bid])
 return sorted(ids,key=int)

def seed(con,ids,now):
 for bid in ids:W['query']([bid])
 with con:
  con.executemany("INSERT OR IGNORE INTO queue(bwf,due) VALUES (?,?)",[(b,now) for b in ids])

def reserve(con,now):
 # Reserve before networking. An interrupted call still consumes one
 # slot and receives a one-day lease. No retries within the same run.
 con.execute('BEGIN IMMEDIATE')
 try:
  pause=int(con.execute("SELECT value FROM config WHERE key='pauseUntil'").fetchone()[0])
  last=con.execute('SELECT max(at) FROM reservations').fetchone()[0]
  if last is not None and (last>now or now-last<3600):
   con.commit();return None,'cooldown'
  if pause>now:
   con.commit();return None,'provider_backoff'
  day=now//DAY*DAY
  if con.execute('SELECT count(*) FROM reservations WHERE at>=? AND at<?',(day,day+DAY)).fetchone()[0]>=CAP:
   con.commit();return None,'daily_cap'
  ids=[r[0] for r in con.execute('SELECT bwf FROM queue WHERE due<=? ORDER BY due,bwf LIMIT 20',(now,))]
  if not ids:
   con.commit();return None,'no_due_ids'
  rid=con.execute('INSERT INTO reservations(at) VALUES (?)',(now,)).lastrowid
  con.executemany("UPDATE queue SET due=?, attempts=attempts+1,status='reserved',reservation_id=? WHERE bwf=?",[(now+DAY,rid,b) for b in ids])
  con.commit()
  return (rid,ids),'reserved'
 except BaseException:
  con.rollback();raise

def retry_delay(exc,now):
 # Respect Retry-After on any HTTP error; never retry sooner than a day.
 if isinstance(exc,urllib.error.HTTPError):
  raw=exc.headers.get('Retry-After') if exc.headers else None
  if raw:
   try:
    seconds=int(raw)
   except (TypeError,ValueError):
    try:seconds=int(parsedate_to_datetime(raw).timestamp())-now
    except (TypeError,ValueError,OverflowError,AttributeError):seconds=0
   return max(DAY,seconds)
 return DAY

def owns_reservation(con,reservation):
 rid,ids=reservation
 if not ids or len(set(ids))!=len(ids):return False
 actual={r[0] for r in con.execute("SELECT bwf FROM queue WHERE reservation_id=? AND status='reserved'",(rid,))}
 return actual==set(ids)

def finish(con,reservation,result,now):
 rid,ids=reservation
 candidates=result['candidates']
 by={c['bwfIdCandidate']:c for c in candidates}
 missing=set(result['missingIds']);conflict=set(result['conflictingIds'])
 if (set(by)&missing or set(by)&conflict or missing&conflict or
     set(by)|missing|conflict!=set(ids) or len(by)!=len(candidates) or
     any(c.get('identityStatus')!='candidate_not_verified' for c in candidates)):
  raise ValueError('Invalid result partition')
 con.execute('BEGIN IMMEDIATE')
 with con:
  if not owns_reservation(con,reservation):return False
  for b in ids:
   status='candidate' if b in by else 'conflict' if b in conflict else 'not_found'
   # Revalidate matches every 90 days; unresolved IDs after 7 days.
   due=now+(90 if status=='candidate' else 7)*DAY
   payload=json.dumps(by[b],ensure_ascii=False,separators=(',',':')) if b in by else None
   con.execute('UPDATE queue SET status=?,due=?,candidate=?,reservation_id=NULL WHERE bwf=?',(status,due,payload,b))
 return True

def fail(con,reservation,now,exc):
 rid,ids=reservation
 pause=now+retry_delay(exc,now)
 con.execute('BEGIN IMMEDIATE')
 with con:
  if not owns_reservation(con,reservation):return False
  # Retain previous candidate metadata after a transient provider error.
  con.executemany("UPDATE queue SET status='retry',due=?,reservation_id=NULL WHERE bwf=?",[(pause,b) for b in ids])
  prior=int(con.execute("SELECT value FROM config WHERE key='pauseUntil'").fetchone()[0])
  con.execute("UPDATE config SET value=? WHERE key='pauseUntil'",(str(max(prior,pause)),))
 return True

def cycle(con,now,fetch=W['fetch']):
 reservation,state=reserve(con,now)
 if reservation is None:return state
 try:
  result=fetch(reservation[1],CONTACT)
  completed=finish(con,reservation,result,now)
 except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
  return 'retry_scheduled' if fail(con,reservation,now,e) else 'superseded_reservation'
 return 'lookup_completed' if completed else 'superseded_reservation'

def report(con,now):
 return {'scope':'local_candidate_queue_not_verified_bwf_binding','statuses':dict(con.execute('SELECT status,count(*) FROM queue GROUP BY status')),
  'due':con.execute('SELECT count(*) FROM queue WHERE due<=?',(now,)).fetchone()[0],
  'requestsReservedToday':con.execute('SELECT count(*) FROM reservations WHERE at>=? AND at<?',(now//DAY*DAY,(now//DAY+1)*DAY)).fetchone()[0],
  'dailyRequestCap':CAP,'pauseUntil':int(con.execute("SELECT value FROM config WHERE key='pauseUntil'").fetchone()[0])}

def self_test():
 with tempfile.TemporaryDirectory() as tmp:
  path=pathlib.Path(tmp)/'q.sqlite';t=1800000000//DAY*DAY
  try:open_db(path)
  except sqlite3.Error:pass
  else:raise AssertionError('Missing DB silently initialized')
  c=open_db(path,True)
  rows=[{'publishedDate':'2026-11-24','discipline':'MS','bwfId':'100','rank':1,'points':0,'source':'https://bwfbadminton.com/rankings/'},
        {'publishedDate':'2026-11-24','discipline':'XD','bwfId':'100+200','rank':1,'points':0,'source':'https://bwfbadminton.com/rankings/'}]
  assert seed_ids(rows,dt.date(2026,12,7))==['100','200']
  archive=pathlib.Path(tmp)/'archive.json'
  assert readiness(c,archive,dt.date(2026,12,7),t)['state']=='archive_missing'
  archive.write_text('{"rows":[]}')
  assert readiness(c,archive,dt.date(2026,12,7),t)['state']=='waiting_source'
  archive.write_text(json.dumps({'rows':rows}))
  ready=readiness(c,archive,dt.date(2026,12,7),t)
  assert ready['state']=='ready_for_local_worker' and ready['eligibleArchiveIds']==2 and ready['queuedIds']==0
  assert report(c,t)['requestsReservedToday']==0
  archive.write_text('invalid')
  assert readiness(c,archive,dt.date(2026,12,7),t)['state']=='archive_invalid'
  seed(c,['100','200'],t)
  def ok(ids,contact):
   return {'candidates':[{'bwfIdCandidate':'100','wikidataId':'Q1','identityStatus':'candidate_not_verified'}],
    'missingIds':['200'],'conflictingIds':[]}
  assert cycle(c,t,ok)=='lookup_completed'
  seed(c,['100','200','300'],t+1)
  assert cycle(c,t+1,ok)=='cooldown'
  c.close()
  c=open_db(path)
  def bad(ids,contact):raise OSError('synthetic network failure')
  assert cycle(c,t+3600,bad)=='retry_scheduled'
  assert report(c,t+3600)['requestsReservedToday']==2
  seed(c,['400'],t+7200)
  assert cycle(c,t+7200,ok)=='provider_backoff'
  assert cycle(c,t+DAY,bad)=='provider_backoff'
  def no_match(ids,contact):return {'candidates':[],'missingIds':ids,'conflictingIds':[]}
  assert cycle(c,t+DAY+3600,no_match)=='lookup_completed'
  assert report(c,t+DAY+3600)['statuses']=={'candidate':1,'not_found':3}
  assert report(c,t+DAY+3600)['requestsReservedToday']==1
  c.close()
 with tempfile.TemporaryDirectory() as tmp:
  p=pathlib.Path(tmp)/'lease.sqlite';c=open_db(p,True);seed(c,['100'],t)
  first,_=reserve(c,t);second,_=reserve(c,t+DAY)
  assert first[0]!=second[0]
  assert not finish(c,first,{'candidates':[],'missingIds':['100'],'conflictingIds':[]},t+DAY)
  assert not fail(c,first,t+DAY,OSError('old worker'))
  assert report(c,t+DAY)['pauseUntil']==0
  assert finish(c,second,{'candidates':[],'missingIds':['100'],'conflictingIds':[]},t+DAY)
  assert report(c,t+DAY)['statuses']=={'not_found':1}
  assert not finish(c,second,{'candidates':[],'missingIds':['100'],'conflictingIds':[]},t+DAY)
  c.close()
 print('PASS: persistent free lookup queue, exact BWF seed, double member dedup, cross-day retry, cooldown and retained candidate')

def readiness(con,archive,today,now):
 # Offline health check only; do not initialize, seed or reserve.
 integrity=con.execute('PRAGMA quick_check').fetchall()==[('ok',)]
 archive_exists=archive.is_file() and not archive.is_symlink()
 ids=None
 if archive_exists:
  try:ids=seed_ids(R['read'](archive),today)
  except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
 state='database_invalid' if not integrity else 'archive_missing' if not archive_exists else 'archive_invalid' if ids is None else 'waiting_source' if not ids else 'ready_for_local_worker'
 return {'scope':'offline_readiness_not_live_connection_or_scheduler','state':state,'databaseIntegrityOk':integrity,
  'archiveExists':archive_exists,'eligibleArchiveIds':None if ids is None else len(ids),
  'queuedIds':con.execute('SELECT count(*) FROM queue').fetchone()[0],'checkedAt':dt.datetime.fromtimestamp(now,dt.timezone.utc).isoformat()}

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--self-test',action='store_true');p.add_argument('--db',type=pathlib.Path)
 p.add_argument('--initialize',action='store_true');p.add_argument('--run',action='store_true');p.add_argument('--with-profiles',action='store_true')
 p.add_argument('--archive',type=pathlib.Path,default=R['STORE'])
 p.add_argument('--check-ready',action='store_true')
 a=p.parse_args()
 if a.self_test:self_test();return
 if not a.db:p.error('Choose a durable local database outside repo')
 if sum((a.initialize,a.run,a.check_ready))>1:p.error('Choose initialization, run, or readiness check separately')
 try:
  con=open_db(a.db,a.initialize)
  try:
   now=int(dt.datetime.now(dt.timezone.utc).timestamp())
   if a.check_ready:
    today=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    status=readiness(con,a.archive,today,now)
    print(json.dumps(status,ensure_ascii=False))
    if status['state'] in ('database_invalid','archive_invalid'):sys.exit(1)
    return
   if a.run:
    today=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    seed(con,seed_ids(R['read'](a.archive),today),now)
    if a.with_profiles:
     profiles=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile-queue.py'))
     state=profiles['full_cycle'](con,now)
    else:state=cycle(con,now)
   else:state='read_only_report' if not a.initialize else 'initialized'
   profiles=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile-queue.py'))
   print(json.dumps({'state':state,**report(con,now),'profiles':profiles['report'](con,now)},ensure_ascii=False))
  finally:con.close()
 except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as e:
  print('Queue failed safely:',type(e).__name__,file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
