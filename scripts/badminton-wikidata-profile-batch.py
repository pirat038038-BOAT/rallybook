"""Bounded batched Wikidata entity profiles, using the existing shared ledger."""
import datetime as dt,json,pathlib,runpy,tempfile,urllib.parse,urllib.request,urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile-queue.py'))
Q=P['Q'];E=P['P'];DAY=Q['DAY']
LIMIT=50
MAX_BYTES=8*1024*1024
ENDPOINT='https://www.wikidata.org/w/api.php'

def parse(payload,items,today):
 if not isinstance(payload,dict) or 'error' in payload or 'warnings' in payload or payload.get('success')!=1:raise ValueError('Incomplete or failed entity response')
 entities=payload.get('entities')
 if not isinstance(entities,dict) or set(entities)!={q for b,q in items}:raise ValueError('Unexpected entity set')
 result={}
 for b,q in items:
  try:result[b]=E['profile'](payload,b,q,today)
  except (ValueError,TypeError,KeyError,AttributeError,OverflowError):result[b]=None
 return result

def fetch(items,contact,today):
 if not 1<=len(items)<=LIMIT or len({b for b,q in items})!=len(items) or len({q for b,q in items})!=len(items):raise ValueError('Invalid batch size or duplicate identity')
 for b,q in items:Q['W']['query']([b]);E['qid'](q)
 args={'action':'wbgetentities','ids':'|'.join(q for b,q in items),
  'props':'info|labels|claims','languages':'en','format':'json','maxlag':'5','redirects':'no'}
 # One GET, no redirects or retries; bounded response.
 req=urllib.request.Request(ENDPOINT+'?'+urllib.parse.urlencode(args),headers={'Accept':'application/json',
  'User-Agent':'RallybookBadmintonBatch/1.0 ('+contact+')'})
 with urllib.request.build_opener(Q['W']['NoRedirect']()).open(req,timeout=30) as response:
  if response.status!=200:raise ValueError('Request failed')
  raw=response.read(MAX_BYTES+1)
 if len(raw)>MAX_BYTES:raise ValueError('Batch response too large')
 return parse(json.loads(raw),items,today)

def finish(con,jobs,results,now):
 if not isinstance(results,dict) or set(results)!={b for _,b,q in jobs}:raise ValueError('Unexpected batch result partition')
 for _,b,q in jobs:
  v=results[b]
  if v is not None and (not isinstance(v,dict) or v.get('scope')!='wikidata_profile_candidate_not_verified' or v.get('bwfIdCandidate')!=b or v.get('wikidataId')!=q or v.get('license')!='CC0' or v.get('imageLicenseStatus')!='not_checked'):
   raise ValueError('Unexpected profile result')
 counts={'saved':0,'rejected':0,'superseded':0}
 con.execute('BEGIN IMMEDIATE')
 with con:
  eligible=P['candidates'](con)
  for job in jobs:
   rid,b,q=job
   if not P['owns'](con,job):
    counts['superseded']+=1;continue
   v=results[b]
   if eligible.get(b)!=q:
    status='superseded';due=now;payload=None
   elif v is None:
    status='identity_review';due=now+7*DAY;payload=None
   else:
    status='candidate';due=now+90*DAY;payload=json.dumps(v,ensure_ascii=False,separators=(',',':'))
   con.execute("UPDATE candidate_profiles SET status=?,due=?,payload=?,reservation_id=NULL WHERE bwf=?",(status,due,payload,b))
   counts['saved' if status=='candidate' else 'rejected' if status=='identity_review' else 'superseded']+=1
 return counts

def fail(con,jobs,now,exc):
 pause=now+Q['retry_delay'](exc,now)
 con.execute('BEGIN IMMEDIATE')
 with con:
  active=[b for job in jobs if P['owns'](con,job) for _,b,q in [job]]
  if not active:return False
  con.executemany("UPDATE candidate_profiles SET status='retry',due=?,reservation_id=NULL WHERE bwf=?",[(pause,b) for b in active])
  old=int(con.execute("SELECT value FROM config WHERE key='pauseUntil'").fetchone()[0])
  con.execute("UPDATE config SET value=? WHERE key='pauseUntil'",(str(max(old,pause)),))
 return True

def cycle(con,now,fetch_batch=fetch,limit=LIMIT):
 jobs,state=P['reserve_many'](con,now,limit)
 if jobs is None:return state,None
 try:
  today=dt.datetime.fromtimestamp(now,dt.timezone(dt.timedelta(hours=7))).date()
  results=fetch_batch([(b,q) for _,b,q in jobs],Q['CONTACT'],today)
  counts=finish(con,jobs,results,now)
  return 'profile_batch_completed',{'reservedProfiles':len(jobs),**counts}
 except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:
  return ('profile_retry_scheduled' if fail(con,jobs,now,e) else 'superseded_reservation'),{'reservedProfiles':len(jobs),'saved':0,'rejected':0,'superseded':0}

def full_cycle(con,now,lookup=Q['W']['fetch'],fetch_batch=fetch,limit=LIMIT):
 P['initialize'](con)
 daily=Q['report'](con,now)['requestsReservedToday']
 if daily==0:
  state=Q['cycle'](con,now,lookup)
  return cycle(con,now,fetch_batch,limit) if state=='no_due_ids' else (state,None)
 state,counts=cycle(con,now,fetch_batch,limit)
 return (Q['cycle'](con,now,lookup),None) if state=='no_due_profiles' else (state,counts)

def self_test():
 with tempfile.TemporaryDirectory() as tmp:
  c=Q['open_db'](pathlib.Path(tmp)/'q.sqlite',True);t=1800000000//DAY*DAY
  ids=[str(x) for x in range(100,160)]
  Q['seed'](c,ids,t)
  with c:
   c.executemany("UPDATE queue SET status='candidate',due=?,candidate=? WHERE bwf=?",
    [(t+90*DAY,json.dumps({'bwfIdCandidate':b,'wikidataId':'Q'+b,'identityStatus':'candidate_not_verified'}),b) for b in ids])
  P['initialize'](c)
  def ok(items,contact,today):
   return {b:None if b=='100' else {'scope':'wikidata_profile_candidate_not_verified','bwfIdCandidate':b,'wikidataId':q,'license':'CC0','imageLicenseStatus':'not_checked'} for b,q in items}
  state,n=full_cycle(c,t,fetch_batch=ok)
  assert state=='profile_batch_completed' and n=={'reservedProfiles':50,'saved':49,'rejected':1,'superseded':0}
  assert Q['report'](c,t)['requestsReservedToday']==1
  assert full_cycle(c,t+1,fetch_batch=ok)[0]=='cooldown'
  state,n=full_cycle(c,t+3600,fetch_batch=ok)
  assert n['saved']==10 and Q['report'](c,t+3600)['requestsReservedToday']==2
  assert full_cycle(c,t+7200,fetch_batch=ok)[0]=='daily_cap'
  assert P['report'](c,t)['statuses']=={'identity_review':1,'candidate':59}
  c.close()
  c=Q['open_db'](pathlib.Path(tmp)/'q.sqlite')
  assert full_cycle(c,t+DAY,fetch_batch=ok)[0]=='no_due_ids'
  assert P['report'](c,t+DAY)['statuses']=={'identity_review':1,'candidate':59}
  c.close()
 today=dt.date(2026,12,8)
 assert parse({'success':1,'entities':{'Q1':{'id':'Q1','missing':''}}},[('100','Q1')],today)=={'100':None}
 for bad in ({'success':1,'entities':{}},{'error':{'code':'maxlag'}},{'success':1,'warnings':{},'entities':{'Q1':{}}}):
  try:parse(bad,[('100','Q1')],today)
  except ValueError:pass
  else:raise AssertionError('Malformed batch accepted')
 print('PASS: 50 profiles per reservation, mixed identity review, shared cap, persistence and incomplete response rejection')
if __name__=='__main__':self_test()
