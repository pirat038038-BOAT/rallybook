"""Import a trusted local Wikidata catalog into the persistent candidate queue.
No rank, official identity binding, network requests, or publication.
"""
import datetime as dt,hashlib,json,pathlib,re,runpy,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-queue.py'))
MAX_BYTES=8*1024*1024

def read_catalog(path,now):
 if path.is_symlink() or not path.is_file():raise ValueError('Missing regular catalog')
 with path.open('rb') as f:raw=f.read(MAX_BYTES+1)
 if len(raw)>MAX_BYTES:raise ValueError('Catalog too large')
 doc=json.loads(raw)
 if doc.get('schema')!=1 or doc.get('scope')!='wikidata_candidate_inventory_not_bwf_ranking' or doc.get('source')!=Q['W']['ENDPOINT'] or doc.get('property')!='P3620' or doc.get('license')!='CC0' or doc.get('identityVerified') is not False:raise ValueError('Invalid catalog provenance')
 stamp=dt.datetime.fromisoformat(doc['checkedAt'])
 if stamp.utcoffset() is None:raise ValueError('Missing catalog timezone')
 checked=int(stamp.timestamp())
 if checked>now or now-checked>30*Q['DAY']:raise ValueError('Future or stale catalog')
 fields=('responseRows','distinctMappings','numericIds','nonNumericIdsExcluded','conflictingIdsExcluded','candidateCount')
 if any(type(doc.get(k)) is not int or doc[k]<0 for k in fields):raise ValueError('Invalid counters')
 if not 0<doc['candidateCount']<=doc['numericIds']<=doc['distinctMappings']<=doc['responseRows']<=20000 or doc['candidateCount']+doc['conflictingIdsExcluded']!=doc['numericIds'] or doc['numericIds']+doc['nonNumericIdsExcluded']>doc['distinctMappings']:raise ValueError('Inconsistent counters')
 rows=doc['candidates']
 if not isinstance(rows,list) or len(rows)!=doc['candidateCount']:raise ValueError('Invalid catalog size')
 ids=set();qids=set();items=[]
 for row in rows:
  if not isinstance(row,dict) or set(row)!= {'bwfIdCandidate','wikidataId'}:raise ValueError('Unexpected candidate fields')
  b=row['bwfIdCandidate'];q=row['wikidataId']
  if not isinstance(b,str) or not re.fullmatch(r'[1-9][0-9]{0,11}',b) or not isinstance(q,str) or not re.fullmatch(r'Q[1-9][0-9]{0,14}',q) or b in ids or q in qids:raise ValueError('Conflicting candidate identifiers')
  ids.add(b);qids.add(q);items.append((b,q))
 return hashlib.sha256(raw).hexdigest(),checked,items

def import_catalog(con,validated,now):
 digest,checked,items=validated
 con.execute('BEGIN IMMEDIATE')
 try:
  con.execute("""CREATE TABLE IF NOT EXISTS catalog_imports(
   digest TEXT PRIMARY KEY, checked INTEGER NOT NULL, count INTEGER NOT NULL)""")
  con.execute("""CREATE TABLE IF NOT EXISTS catalog_seeds(
   bwf TEXT PRIMARY KEY, qid TEXT NOT NULL, digest TEXT NOT NULL,
   FOREIGN KEY(digest) REFERENCES catalog_imports(digest))""")
  if con.execute('SELECT 1 FROM catalog_imports WHERE digest=?',(digest,)).fetchone():
   con.commit();return {'catalogCandidates':len(items),'catalogNewSeeds':0,'catalogStatus':'already_imported'}
  latest=con.execute('SELECT max(checked) FROM catalog_imports').fetchone()[0]
  if latest is not None and checked<=latest:raise ValueError('Older or conflicting catalog snapshot')
  con.execute('INSERT INTO catalog_imports VALUES (?,?,?)',(digest,checked,len(items)))
  seeded=0
  for b,q in items:
   # Never overwrite a queued, confirmed candidate, conflict or prior retry.
   # The catalog already ran the ID discovery query; newly seeded rows can
   # go directly to the exact-ID entity profile validator.
   candidate={'bwfIdCandidate':b,'wikidataId':q,'identityStatus':'candidate_not_verified',
    'license':'CC0','source':'https://www.wikidata.org/wiki/'+q,'discoverySource':'wikidata_catalog','catalogDigest':digest}
   cur=con.execute("INSERT OR IGNORE INTO queue(bwf,due,status,candidate) VALUES (?,?,'candidate',?)",
     (b,checked+90*Q['DAY'],json.dumps(candidate,separators=(',',':'))))
   if cur.rowcount:
    con.execute('INSERT INTO catalog_seeds VALUES (?,?,?)',(b,q,digest));seeded+=1
  con.commit()
  return {'catalogCandidates':len(items),'catalogNewSeeds':seeded,'catalogStatus':'imported'}
 except BaseException:
  con.rollback();raise

def self_test():
 with tempfile.TemporaryDirectory() as tmp:
  p=pathlib.Path(tmp);c=Q['open_db'](p/'q.sqlite',True);t=1800000000
  checked=dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()
  doc={'schema':1,'scope':'wikidata_candidate_inventory_not_bwf_ranking','source':Q['W']['ENDPOINT'],'property':'P3620','license':'CC0','identityVerified':False,'checkedAt':checked,
   'responseRows':2,'distinctMappings':2,'numericIds':2,'nonNumericIdsExcluded':0,'conflictingIdsExcluded':0,'candidateCount':2,
   'candidates':[{'bwfIdCandidate':'100','wikidataId':'Q1'},{'bwfIdCandidate':'200','wikidataId':'Q2'}]}
  f=p/'catalog.json';f.write_text(json.dumps(doc))
  Q['seed'](c,['100'],t)
  validated=read_catalog(f,t)
  assert import_catalog(c,validated,t)['catalogNewSeeds']==1
  assert import_catalog(c,validated,t)['catalogStatus']=='already_imported'
  assert c.execute("SELECT status FROM queue WHERE bwf='100'").fetchone()==('pending',)
  assert c.execute("SELECT status FROM queue WHERE bwf='200'").fetchone()==('candidate',)
  assert c.execute('SELECT count(*) FROM catalog_seeds').fetchone()==(1,)
  assert Q['report'](c,t)['requestsReservedToday']==0
  for changed in ({**doc,'identityVerified':True},{**doc,'candidateCount':3},{**doc,'candidates':[doc['candidates'][0],dict(doc['candidates'][1],wikidataId='Q1')]}):
   f.write_text(json.dumps(changed))
   try:read_catalog(f,t)
   except ValueError:pass
   else:raise AssertionError('Invalid catalog accepted')
  f.write_text(json.dumps(doc))
  try:read_catalog(f,t+31*Q['DAY'])
  except ValueError:pass
  else:raise AssertionError('Stale catalog accepted')
  c.close()
 print('PASS: candidate catalog provenance, idempotent import, no overwrite or reservation, stale/conflict rejection')
if __name__=='__main__':self_test()
