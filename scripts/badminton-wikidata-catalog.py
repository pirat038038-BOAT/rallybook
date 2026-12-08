"""Free public Wikidata BWF-ID candidate inventory, independent of official rankings.
One bounded query; no names, profile data, photos, ranks or identity binding.
"""
import argparse,datetime as dt,json,os,pathlib,re,runpy,sys,tempfile,urllib.request,urllib.parse,urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1]
W=runpy.run_path(str(ROOT/'scripts/badminton-wikidata.py'))
LIMIT=20000
MAX_BYTES=8*1024*1024
CONTACT='https://github.com/pirat038038-BOAT/rallybook'
QUERY="""PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
SELECT DISTINCT ?item ?bwf WHERE {
 ?item wdt:P3620 ?bwf ; wdt:P31 wd:Q5 .
} LIMIT 20001"""

def normalize(payload,checked_at):
 rows=payload['results']['bindings']
 if not isinstance(rows,list) or not rows or len(rows)>LIMIT:raise ValueError('Empty or potentially truncated inventory')
 by_id={};by_qid={};pairs=set()
 for row in rows:
  item=row['item'];bid=row['bwf']
  if item.get('type')!='uri' or bid.get('type')!='literal':raise ValueError('Invalid binding type')
  url=item['value'];b=bid['value']
  if not isinstance(url,str) or not re.fullmatch(r'https?://www\.wikidata\.org/entity/Q[1-9][0-9]{0,14}',url):raise ValueError('Invalid QID')
  if not isinstance(b,str) or len(b)>100:raise ValueError('Invalid identifier value')
  q=url.rsplit('/',1)[1]
  pairs.add((b,q));by_id.setdefault(b,set()).add(q);by_qid.setdefault(q,set()).add(b)
 numeric={b for b in by_id if re.fullmatch(r'[1-9][0-9]{0,11}',b)}
 conflicts={b for b in numeric if len(by_id[b])!=1 or any(len(by_qid[q])!=1 for q in by_id[b])}
 candidates=[{'bwfIdCandidate':b,'wikidataId':next(iter(by_id[b]))} for b in sorted(numeric-conflicts,key=int)]
 if not candidates:raise ValueError('No usable candidate identifiers')
 return {'schema':1,'scope':'wikidata_candidate_inventory_not_bwf_ranking',
  'source':W['ENDPOINT'],'property':'P3620','license':'CC0','identityVerified':False,
  'checkedAt':checked_at,'responseRows':len(rows),'distinctMappings':len(pairs),
  'numericIds':len(numeric),'nonNumericIdsExcluded':len(by_id)-len(numeric),
  'conflictingIdsExcluded':len(conflicts),'candidateCount':len(candidates),'candidates':candidates}

def fetch():
 req=urllib.request.Request(W['ENDPOINT'],
  data=urllib.parse.urlencode({'query':QUERY,'timeout':'20s'}).encode(),
  headers={'Accept':'application/sparql-results+json','Content-Type':'application/x-www-form-urlencoded',
   'User-Agent':'RallybookBadmintonCatalog/1.0 ('+CONTACT+')'})
 with urllib.request.build_opener(W['NoRedirect']()).open(req,timeout=30) as resp:
  if resp.status!=200:raise ValueError('Request failed')
  raw=resp.read(MAX_BYTES+1)
 if len(raw)>MAX_BYTES:raise ValueError('Response exceeds bound')
 return normalize(json.loads(raw),dt.datetime.now(dt.timezone.utc).isoformat())

def save_new(path,doc):
 # Keep candidate inventory separate from official ranking and queue data.
 if not path.parent.is_dir() or path.resolve().is_relative_to(ROOT) or path.is_symlink() or path.exists():
  raise ValueError('New output file outside repository required')
 with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix='.candidate-',delete=False) as f:
  tmp=pathlib.Path(f.name)
  try:
   json.dump(doc,f,ensure_ascii=False,allow_nan=False,separators=(',',':'));f.write('\n');f.flush();os.fsync(f.fileno())
  except BaseException:
   f.close();tmp.unlink(missing_ok=True);raise
 try:
  # Exclusive destination; do not overwrite an earlier successful inventory.
  os.link(tmp,path)
 finally:tmp.unlink(missing_ok=True)

def summary(doc):
 return {k:v for k,v in doc.items() if k!='candidates'}

def self_test():
 def row(b,q):
  return {'item':{'type':'uri','value':'http://www.wikidata.org/entity/'+q},'bwf':{'type':'literal','value':b}}
 rows=[row('100','Q1'),row('100','Q1'),row('200','Q2'),row('200','Q3'),
  row('300','Q4'),row('400','Q4'),row('500','Q5'),row('P500','Q5'),row('P1','Q6'),row('600','Q7')]
 doc=normalize({'results':{'bindings':rows}},'2026-12-08T00:00:00Z')
 assert doc['candidateCount']==2 and doc['numericIds']==6 and doc['conflictingIdsExcluded']==4
 assert doc['nonNumericIdsExcluded']==2 and doc['distinctMappings']==9
 assert [x['bwfIdCandidate'] for x in doc['candidates']]==['100','600']
 assert not doc['identityVerified'] and 'candidates' not in summary(doc)
 for bad in ([],rows*2001,[row('100','bad')]):
  try:normalize({'results':{'bindings':bad}},doc['checkedAt'])
  except ValueError:pass
  else:raise AssertionError('Invalid inventory accepted')
 with tempfile.TemporaryDirectory() as t:
  p=pathlib.Path(t)/'catalog.json';save_new(p,doc)
  assert json.loads(p.read_text())==doc
  try:save_new(p,doc)
  except ValueError:pass
  else:raise AssertionError('Inventory overwritten')
 print('PASS: full bounded candidate inventory, dedup, conflicting mappings and nonnumeric exclusion')

def main():
 p=argparse.ArgumentParser(description=__doc__)
 g=p.add_mutually_exclusive_group(required=True)
 g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true')
 p.add_argument('--output',type=pathlib.Path)
 a=p.parse_args()
 if a.self_test:self_test();return
 if not a.output:p.error('Supply a new output file outside repository')
 if a.output.exists() or a.output.is_symlink() or a.output.resolve().is_relative_to(ROOT) or not a.output.parent.is_dir():p.error('New output outside repository required')
 try:
  doc=fetch();save_new(a.output,doc);print(json.dumps(summary(doc),ensure_ascii=False))
 except urllib.error.HTTPError as e:
  print('Catalog HTTP failure:',e.code,file=sys.stderr);sys.exit(1)
 except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
  print('Catalog failed safely:',type(e).__name__,file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
