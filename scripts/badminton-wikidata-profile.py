"""Manual Wikidata entity profile lookup; candidates, not verified BWF profiles.
No API key, automatic identity binding, ranking, public export or image reuse.
"""
import argparse,datetime as dt,json,pathlib,re,runpy,sys,urllib.request,urllib.error
from decimal import Decimal,InvalidOperation
W=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-wikidata.py')))
ROOT=pathlib.Path(__file__).resolve().parents[1]
MAX_BYTES=2*1024*1024

def qid(v):
 if not isinstance(v,str) or not re.fullmatch(r'Q[1-9][0-9]{0,14}',v):raise ValueError('Invalid QID')
 return v

def values(entity,prop,*,unqualified=False):
 # Best-ranked statements only; an unknown or qualified best statement
 # must not silently turn into a lower-ranked assertion of current fact.
 statements=entity.get('claims',{}).get(prop,[])
 if not isinstance(statements,list):raise ValueError('Invalid claims')
 active=[s for s in statements if s.get('rank') in ('normal','preferred')]
 best=[s for s in active if s['rank']=='preferred'] or active
 out=[]
 for s in best:
  snak=s.get('mainsnak',{})
  if snak.get('property')!=prop or snak.get('snaktype')!='value' or (unqualified and s.get('qualifiers')):
   return []
  out.append(snak.get('datavalue',{}).get('value'))
 return out

def entity_ids(vals):
 if not vals:return []
 if any(not isinstance(v,dict) or v.get('entity-type')!='item' for v in vals):raise ValueError('Invalid item claim')
 return sorted({qid(v.get('id')) for v in vals})

def single(vals,convert):
 if not vals:return None
 try:converted=[convert(v) for v in vals]
 except (ValueError,TypeError,KeyError,InvalidOperation,OverflowError,AttributeError):return None
 if any(v is None for v in converted) or len(set(converted))!=1:return None
 return converted[0]

def dob(v,today):
 if v.get('precision')!=11 or v.get('calendarmodel')!='http://www.wikidata.org/entity/Q1985727':return None
 m=re.fullmatch(r'\+(\d{4})-(\d{2})-(\d{2})T00:00:00Z',v['time'])
 if not m:return None
 day=dt.date(*map(int,m.groups()))
 return day.isoformat() if day<=today else None

def quantity(v,units,low,high):
 # Retain only supported units and finite point values. Never infer a
 # unitless quantity, or round uncertainty bounds into an exact measure.
 unit=v['unit'];factor=units.get(unit.rsplit('/',1)[-1]) if isinstance(unit,str) and unit.startswith('http://www.wikidata.org/entity/') else None
 if factor is None:return None
 a=Decimal(v['amount'])
 if not a.is_finite():return None
 for key in ('lowerBound','upperBound'):
  if v.get(key) is not None and Decimal(v[key])!=a:return None
 n=a*factor
 return float(n) if low<=n<=high else None

def profile(payload,bwf,q,today):
 W['query']([bwf]);qid(q)
 e=payload['entities'][q]
 if e.get('id')!=q or e.get('type')!='item' or e.get('missing') is not None:raise ValueError('Wrong or missing entity')
 if set(entity_ids(values(e,'P31')))!={'Q5'}:raise ValueError('Human entity required')
 # Require exact single BWF identifier; multiple best-rank IDs remain
 # ambiguous even if a prior SPARQL query returned only the requested ID.
 ids=values(e,'P3620')
 if not ids or any(not isinstance(x,str) or x!=bwf for x in ids):raise ValueError('BWF identity conflict')
 revision=e.get('lastrevid')
 if type(revision) is not int or revision<=0:raise ValueError('Missing source revision')
 name=e.get('labels',{}).get('en',{}).get('value')
 if not isinstance(name,str) or not name.strip() or len(name)>300:name=None
 birth=single(values(e,'P569',unqualified=True),lambda v:dob(v,today))
 age=None
 if birth:
  b=dt.date.fromisoformat(birth);age=today.year-b.year-((today.month,today.day)<(b.month,b.day))
 hand=single(values(e,'P741',unqualified=True),lambda v:entity_ids([v])[0])
 height=single(values(e,'P2048',unqualified=True),lambda v:quantity(v,{'Q11573':100,'Q174728':1},50,250))
 weight=single(values(e,'P2067',unqualified=True),lambda v:quantity(v,{'Q11570':1},15,300))
 # P18 is only a file title candidate: CC0 of statements is not a
 # license for the image itself. No image URL or binary is published.
 def image(v):
  return v if isinstance(v,str) and v.strip() and len(v)<=255 and not any(ord(c)<32 or c in '/\\' for c in v) else None
 return {'schema':1,'scope':'wikidata_profile_candidate_not_verified','wikidataId':q,'bwfIdCandidate':bwf,
  'source':'https://www.wikidata.org/wiki/'+q,'sourceRevision':revision,'license':'CC0',
  'asOf':today.isoformat(),'name':name,'birthDate':birth,'ageAtDate':age,
  'citizenshipIds':entity_ids(values(e,'P27')),'sportCountryIds':entity_ids(values(e,'P1532',unqualified=True)),
  'heightCm':height,'weightKg':weight,'playingHandId':hand,
  'commonsFileCandidate':single(values(e,'P18',unqualified=True),image),'imageLicenseStatus':'not_checked'}

def fetch(bwf,q,contact,today):
 W['query']([bwf]);qid(q)
 if not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+|[^\s@]+@[^\s@]+\.[^\s@]+',contact):raise ValueError('Public project contact required')
 url='https://www.wikidata.org/wiki/Special:EntityData/'+q+'.json'
 req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'RallybookBadminton/1.0 ('+contact+')'})
 with urllib.request.build_opener(W['NoRedirect']()).open(req,timeout=30) as response:
  if response.status!=200:raise ValueError('Request failed')
  raw=response.read(MAX_BYTES+1)
 if len(raw)>MAX_BYTES:raise ValueError('Response too large')
 return profile(json.loads(raw),bwf,q,today)

def self_test():
 today=dt.date(2026,12,7)
 def item(q):return {'entity-type':'item','id':q}
 def claim(p,v,rank='normal',qualifiers=None):
  return {'rank':rank,'mainsnak':{'property':p,'snaktype':'value','datavalue':{'value':v}},'qualifiers':qualifiers or {}}
 birth={'precision':11,'calendarmodel':'http://www.wikidata.org/entity/Q1985727','time':'+2000-12-08T00:00:00Z'}
 def measure(a,u):return {'amount':a,'unit':'http://www.wikidata.org/entity/'+u}
 e={'id':'Q10','type':'item','lastrevid':123,'labels':{'en':{'value':'Synthetic'}},'claims':{
  'P31':[claim('P31',item('Q5'))],'P3620':[claim('P3620','100')],
  'P569':[claim('P569',birth)],'P2048':[claim('P2048',measure('+1.8','Q11573'))],
  'P2067':[claim('P2067',measure('+70','Q11570'))],
  'P27':[claim('P27',item('Q1'))],'P1532':[claim('P1532',item('Q2'))],
  'P741':[claim('P741',item('Q3'))],'P18':[claim('P18','Synthetic.jpg')]}}
 payload={'entities':{'Q10':e}}
 def get():return profile(payload,'100','Q10',today)
 r=get()
 assert r['ageAtDate']==25 and r['heightCm']==180 and r['weightKg']==70
 assert r['citizenshipIds']==['Q1'] and r['sportCountryIds']==['Q2'] and r['playingHandId']=='Q3'
 assert r['imageLicenseStatus']=='not_checked' and r['commonsFileCandidate']=='Synthetic.jpg'
 e['claims']['P569']=[claim('P569',dict(birth,precision=9))]
 assert get()['birthDate'] is None and get()['ageAtDate'] is None
 e['claims']['P2048'].append(claim('P2048',measure('+181','Q174728')))
 assert get()['heightCm'] is None
 e['claims']['P2048']=[claim('P2048',measure('+180','Q174728')),claim('P2048',measure('+1.8','Q11573'))]
 assert get()['heightCm']==180
 e['claims']['P2067']=[claim('P2067',measure('+70','Q11570'),qualifiers={'P585':[]})]
 assert get()['weightKg'] is None
 e['claims']['P3620'].append(claim('P3620','200'))
 try:get()
 except ValueError:pass
 else:raise AssertionError('Ambiguous BWF ID accepted')
 print('PASS: candidate profile identity, revision, date precision, age, units, conflicts and image license separation')

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--self-test',action='store_true')
 p.add_argument('--bwf-id');p.add_argument('--qid');p.add_argument('--contact',default='')
 p.add_argument('--output',type=pathlib.Path)
 a=p.parse_args()
 if a.self_test:self_test();return
 if not a.output or a.output.resolve().is_relative_to(ROOT) or a.output.exists() or a.output.is_symlink():p.error('Choose a new output outside repository')
 try:
  result=fetch(a.bwf_id,a.qid,a.contact,dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date())
  result['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
  with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
  print('Candidate profile saved locally; not an official BWF verification')
 except urllib.error.HTTPError as e:
  print('Wikidata HTTP',e.code,'; no automatic retry',file=sys.stderr);sys.exit(1)
 except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:
  print('Profile lookup failed:',type(e).__name__,file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
