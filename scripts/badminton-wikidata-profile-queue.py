"""Local persistent candidate profile enrichment, sharing the discovery request cap."""
import datetime as dt,json,pathlib,runpy,sqlite3,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-queue.py'))
P=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile.py'))
DAY=Q['DAY']

def initialize(con):
 # Additive extension: never recreate or reset the schema-2 request ledger.
 with con:
  con.execute("""CREATE TABLE IF NOT EXISTS candidate_profiles(
   bwf TEXT PRIMARY KEY, qid TEXT NOT NULL, due INTEGER NOT NULL,
   status TEXT NOT NULL, payload TEXT, reservation_id INTEGER,
   FOREIGN KEY(bwf) REFERENCES queue(bwf),
   FOREIGN KEY(reservation_id) REFERENCES reservations(id))""")

def candidates(con):
 # Only current unique discovery candidates are eligible. A stale cached
 # discovery result retained after failure is not a current candidate.
 items={}
 reverse={}
 for bid,raw in con.execute("SELECT bwf,candidate FROM queue WHERE status='candidate' AND candidate IS NOT NULL"):
  c=json.loads(raw)
  if c.get('bwfIdCandidate')!=bid or c.get('identityStatus')!='candidate_not_verified':raise ValueError('Invalid candidate')
  q=P['qid'](c.get('wikidataId'))
  items[bid]=q;reverse.setdefault(q,[]).append(bid)
 return {b:q for b,q in items.items() if len(reverse[q])==1}

def reserve_many(con,now,limit=1):
 if type(limit) is not int or not 1<=limit<=50:raise ValueError('Invalid batch limit')
 con.execute('BEGIN IMMEDIATE')
 try:
  pause=int(con.execute("SELECT value FROM config WHERE key='pauseUntil'").fetchone()[0])
  last=con.execute('SELECT max(at) FROM reservations').fetchone()[0]
  if last is not None and (last>now or now-last<3600):
   con.commit();return None,'cooldown'
  if pause>now:
   con.commit();return None,'provider_backoff'
  day=now//DAY*DAY
  if con.execute('SELECT count(*) FROM reservations WHERE at>=? AND at<?',(day,day+DAY)).fetchone()[0]>=Q['CAP']:
   con.commit();return None,'daily_cap'
  eligible=candidates(con)
  existing={b:(qid,due) for b,qid,due in con.execute('SELECT bwf,qid,due FROM candidate_profiles')}
  jobs=[]
  for b,q in eligible.items():
   old=existing.get(b)
   if old is None or old[0]!=q:jobs.append((0,b,q))
   elif old[1]<=now:jobs.append((old[1],b,q))
  if not jobs:
   con.commit();return None,'no_due_profiles'
  selected=sorted(jobs)[:limit]
  rid=con.execute('INSERT INTO reservations(at) VALUES (?)',(now,)).lastrowid
  con.executemany("""INSERT INTO candidate_profiles(bwf,qid,due,status,payload,reservation_id)
   VALUES (?,?,?,'reserved',NULL,?) ON CONFLICT(bwf) DO UPDATE SET
   payload=CASE WHEN candidate_profiles.qid=excluded.qid THEN candidate_profiles.payload ELSE NULL END,
   qid=excluded.qid,due=excluded.due,status='reserved',reservation_id=excluded.reservation_id""",[(b,q,now+DAY,rid) for _,b,q in selected])
  con.commit();return [(rid,b,q) for _,b,q in selected],'reserved'
 except BaseException:
  con.rollback();raise

def reserve(con,now):
 jobs,state=reserve_many(con,now,1)
 return (jobs[0] if jobs else None),state

def owns(con,job):
 rid,b,q=job
 return con.execute("SELECT 1 FROM candidate_profiles WHERE bwf=? AND qid=? AND reservation_id=? AND status='reserved'",(b,q,rid)).fetchone() is not None

def finish(con,job,result,now):
 rid,b,q=job
 if result.get('scope')!='wikidata_profile_candidate_not_verified' or result.get('bwfIdCandidate')!=b or result.get('wikidataId')!=q or result.get('imageLicenseStatus')!='not_checked' or result.get('license')!='CC0':
  raise ValueError('Unexpected candidate profile')
 con.execute('BEGIN IMMEDIATE')
 with con:
  if not owns(con,job):return False
  if candidates(con).get(b)!=q:
   con.execute("UPDATE candidate_profiles SET status='superseded',due=?,payload=NULL,reservation_id=NULL WHERE bwf=?",(now,b))
   return False
  con.execute("UPDATE candidate_profiles SET status='candidate',due=?,payload=?,reservation_id=NULL WHERE bwf=?",(now+90*DAY,json.dumps(result,ensure_ascii=False,separators=(',',':')),b))
 return True

def fail(con,job,now,exc):
 rid,b,q=job
 pause=now+Q['retry_delay'](exc,now)
 con.execute('BEGIN IMMEDIATE')
 with con:
  if not owns(con,job):return False
  con.execute("UPDATE candidate_profiles SET status='retry',due=?,reservation_id=NULL WHERE bwf=?",(pause,b))
  old=int(con.execute("SELECT value FROM config WHERE key='pauseUntil'").fetchone()[0])
  con.execute("UPDATE config SET value=? WHERE key='pauseUntil'",(str(max(old,pause)),))
 return True

def cycle(con,now,fetch=P['fetch']):
 job,state=reserve(con,now)
 if job is None:return state
 try:
  today=dt.datetime.fromtimestamp(now,dt.timezone(dt.timedelta(hours=7))).date()
  result=fetch(job[1],job[2],Q['CONTACT'],today)
  return 'profile_candidate_saved' if finish(con,job,result,now) else 'superseded_reservation'
 except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
  return 'profile_retry_scheduled' if fail(con,job,now,e) else 'superseded_reservation'

def full_cycle(con,now,lookup=Q['W']['fetch'],profile_fetch=P['fetch']):
 # First daily slot favors ID discovery, second favors enrichment.
 # Empty stage can yield its slot, but never do two requests per invocation.
 initialize(con)
 daily=Q['report'](con,now)['requestsReservedToday']
 if daily==0:
  state=Q['cycle'](con,now,lookup)
  return cycle(con,now,profile_fetch) if state=='no_due_ids' else state
 state=cycle(con,now,profile_fetch)
 return Q['cycle'](con,now,lookup) if state=='no_due_profiles' else state

def report(con,now):
 if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='candidate_profiles'").fetchone():return None
 valid=candidates(con)
 rows={b:(q,due,status) for b,q,due,status in con.execute('SELECT bwf,qid,due,status FROM candidate_profiles')}
 count={}
 for b,q in valid.items():
  row=rows.get(b)
  state=row[2] if row and row[0]==q else 'pending'
  count[state]=count.get(state,0)+1
 return {'eligibleCandidateIds':len(valid),'statuses':count,
  'due':sum(b not in rows or rows[b][0]!=q or rows[b][1]<=now for b,q in valid.items()),
  'scope':'candidate_profiles_only_not_verified_or_published'}

def self_test():
 with tempfile.TemporaryDirectory() as temp:
  p=pathlib.Path(temp)/'queue.sqlite';con=Q['open_db'](p,True)
  t=1800000000//DAY*DAY
  Q['seed'](con,['100','200'],t)
  def lookup(ids,contact):
   return {'candidates':[{'bwfIdCandidate':b,'wikidataId':'Q'+b,'identityStatus':'candidate_not_verified'} for b in ids],'missingIds':[],'conflictingIds':[]}
  def profile(b,q,contact,today):
   return {'scope':'wikidata_profile_candidate_not_verified','bwfIdCandidate':b,'wikidataId':q,'imageLicenseStatus':'not_checked','license':'CC0','sourceRevision':123}
  assert full_cycle(con,t,lookup,profile)=='lookup_completed'
  assert full_cycle(con,t+1,lookup,profile)=='cooldown'
  assert full_cycle(con,t+3600,lookup,profile)=='profile_candidate_saved'
  assert Q['report'](con,t+3600)['requestsReservedToday']==2
  assert full_cycle(con,t+7200,lookup,profile)=='daily_cap'
  con.close();con=Q['open_db'](p)
  assert full_cycle(con,t+DAY,lookup,profile)=='profile_candidate_saved'
  assert report(con,t+DAY)['statuses']=={'candidate':2}
  # A changed or duplicate discovery candidate cannot reuse another
  # profile's identity or count old profile metadata as current.
  con.execute("UPDATE queue SET candidate=? WHERE bwf='200'",(json.dumps({'bwfIdCandidate':'200','wikidataId':'Q100','identityStatus':'candidate_not_verified'}),));con.commit()
  assert report(con,t+DAY)['eligibleCandidateIds']==0
  con.close()
 print('PASS: shared daily cap, profile lookup priority, persistence, no duplicate identity projection')
if __name__=='__main__':self_test()
