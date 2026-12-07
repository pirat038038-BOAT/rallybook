"""Free Wikidata CC0 player candidate lookup, manual only.
No rank generation, automatic binding, image reuse or public deployment.
https://www.wikidata.org/wiki/Property:P3620
https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/API
"""
import argparse,datetime as dt,json,pathlib,re,sys,urllib.request,urllib.parse,urllib.error
ENDPOINT='https://query-next.wikidata.org/sparql'
MAX_IDS=20
MAX_BYTES=1024*1024

def query(ids):
 if not ids or len(ids)>MAX_IDS or any(not isinstance(x,str) or not re.fullmatch(r'[1-9][0-9]{0,11}',x) for x in ids):raise ValueError('Supply 1–20 numeric BWF player IDs')
 values=' '.join('"'+x+'"' for x in sorted(set(ids)))
 # Exact numeric BWF profile identifier, not names or doubles IDs.
 return """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT DISTINCT ?item ?bwf ?name ?citizenship WHERE {
 VALUES ?bwf { """+values+""" }
 ?item wdt:P3620 ?bwf ; wdt:P31 wd:Q5 .
 OPTIONAL { ?item rdfs:label ?name . FILTER(LANG(?name)="en") }
 OPTIONAL { ?item wdt:P27 ?citizenship . }
} LIMIT 1001"""

def normalize(payload,ids):
 query(ids)
 rows=payload['results']['bindings']
 if not isinstance(rows,list) or len(rows)>1000:raise ValueError('Truncated or invalid results')
 entries={};by_id={};by_qid={}
 def val(row,k,kind):
  x=row.get(k)
  if x is None:return None
  if not isinstance(x,dict) or x.get('type')!=kind or not isinstance(x.get('value'),str):raise ValueError('Invalid binding')
  return x['value']
 def qid(v):
  if not isinstance(v,str) or not re.fullmatch(r'https?://www\.wikidata\.org/entity/Q[1-9][0-9]*',v):raise ValueError('Invalid entity')
  return v.rsplit('/',1)[1]
 for row in rows:
  bid=val(row,'bwf','literal');q=qid(val(row,'item','uri'))
  if bid not in ids:raise ValueError('Unrequested BWF ID')
  name=val(row,'name','literal');cit=val(row,'citizenship','uri')
  if name is not None and (not name.strip() or len(name)>300):raise ValueError('Invalid label')
  e=entries.setdefault((bid,q),{'names':set(),'citizenships':set()})
  if name:e['names'].add(name)
  if cit:e['citizenships'].add(qid(cit))
  by_id.setdefault(bid,set()).add(q);by_qid.setdefault(q,set()).add(bid)
 candidates=[];conflicts=[]
 for (bid,q),e in sorted(entries.items()):
  if len(by_id[bid])!=1 or len(by_qid[q])!=1 or len(e['names'])>1:
   conflicts.append(bid);continue
  candidates.append({'bwfIdCandidate':bid,'wikidataId':q,'name':next(iter(e['names']),None),
   'citizenshipIds':sorted(e['citizenships']),'source':'https://www.wikidata.org/wiki/'+q,
   'identityStatus':'candidate_not_verified','license':'CC0'})
 return {'schema':1,'scope':'wikidata_candidate_only_not_bwf_ranking','requested':len(set(ids)),
  'matched':len(candidates),'conflictingIds':sorted(set(conflicts)),'missingIds':sorted(set(ids)-set(by_id)),
  'candidates':candidates}

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None

def fetch(ids,contact):
 if not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+|[^\s@]+@[^\s@]+\.[^\s@]+',contact):raise ValueError('Provide a valid public project contact URL or email')
 req=urllib.request.Request(ENDPOINT,data=urllib.parse.urlencode({'query':query(ids),'timeout':'20s'}).encode(),
  headers={'Accept':'application/sparql-results+json','Content-Type':'application/x-www-form-urlencoded','User-Agent':'RallybookBadminton/1.0 ('+contact+')'})
 with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as resp:
  if resp.status!=200:raise ValueError('Request failed')
  raw=resp.read(MAX_BYTES+1)
 if len(raw)>MAX_BYTES:raise ValueError('Response too large')
 return normalize(json.loads(raw),ids)

def self_test():
 def row(b,q,name='Synthetic',cit='Q1'):
  return {'bwf':{'type':'literal','value':b},'item':{'type':'uri','value':'http://www.wikidata.org/entity/'+q},
  'name':{'type':'literal','value':name},'citizenship':{'type':'uri','value':'http://www.wikidata.org/entity/'+cit}}
 ids=['100','200','300']
 p={'results':{'bindings':[row('100','Q10'),row('100','Q10',cit='Q2'),row('200','Q20'),row('200','Q21')]}}
 r=normalize(p,ids)
 assert r['matched']==1 and r['conflictingIds']==['200'] and r['missingIds']==['300']
 assert r['candidates'][0]['citizenshipIds']==['Q1','Q2']
 assert r['candidates'][0]['identityStatus']=='candidate_not_verified'
 assert 'P3620' in query(ids) and 'P27' in query(ids)
 for bad in (['100+200'],['P100'],['0'],['100" }'],['1']*21):
  try:query(bad)
  except ValueError:pass
  else:raise AssertionError('Invalid ID accepted')
 p['results']['bindings'].append(row('300','Q10'))
 assert normalize(p,ids)['matched']==0
 print('PASS: exact BWF ID candidate query, deduplication, conflict quarantine, no rank or name matching')

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--self-test',action='store_true')
 p.add_argument('--bwf-id',action='append',default=[])
 p.add_argument('--contact',default='')
 p.add_argument('--output',type=pathlib.Path)
 a=p.parse_args()
 if a.self_test:self_test();return
 if not a.output:p.error('Choose a new local output outside the repository')
 root=pathlib.Path(__file__).resolve().parents[1]
 if a.output.resolve().is_relative_to(root) or a.output.exists() or a.output.is_symlink():p.error('Choose a new outside-repo output')
 try:
  result=fetch(a.bwf_id,a.contact)
  result['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
  with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
  print('Wikidata candidates:',result['matched'],'of',result['requested'],'requested; not verified BWF binding')
 except urllib.error.HTTPError as e:
  print('Wikidata HTTP',e.code,'; no automatic retry',file=sys.stderr);sys.exit(1)
 except (OSError,ValueError,KeyError,TypeError) as e:
  print('Lookup failed:',type(e).__name__,file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
