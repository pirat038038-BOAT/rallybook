"""Explicit one-shot live free source diagnostic, no data storage or publication."""
import argparse,datetime as dt,json,pathlib,runpy,socket,ssl,urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1]
W=runpy.run_path(str(ROOT/'scripts/badminton-wikidata.py'))
P=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile.py'))
# Public numeric examples from https://www.wikidata.org/wiki/Property:P3620.
# Not ranking rows and not a seed for the production queue.
IDS=['52749','53159']
CONTACT='https://github.com/pirat038038-BOAT/rallybook'

def diagnostic(lookup=W['fetch'],profile=P['fetch'],today=None):
 today=today or dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
 result={'scope':'public_example_connection_only','requestedIds':len(IDS),'requestsAttempted':0,
  'lookup':'not_run','profile':'not_run','candidateCount':None,'profileFieldCount':None,
  'profileFieldTotal':8,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
 stage='lookup'
 try:
  result['requestsAttempted']+=1
  rows=lookup(IDS,CONTACT)
  candidates=rows['candidates']
  result['candidateCount']=len(candidates)
  result['lookup']='response_valid' if candidates else 'no_candidate'
  if not candidates:return result
  item=sorted(candidates,key=lambda x:x['bwfIdCandidate'])[0]
  if item['bwfIdCandidate'] not in IDS or item.get('identityStatus')!='candidate_not_verified':raise ValueError('Unexpected diagnostic mapping')
  stage='profile'
  result['requestsAttempted']+=1
  row=profile(item['bwfIdCandidate'],item['wikidataId'],CONTACT,today)
  if row.get('scope')!='wikidata_profile_candidate_not_verified' or row.get('bwfIdCandidate')!=item['bwfIdCandidate'] or row.get('wikidataId')!=item['wikidataId']:raise ValueError('Unexpected profile')
  fields=('name','birthDate','heightCm','weightKg','playingHandId','citizenshipIds','sportCountryIds','commonsFileCandidate')
  result['profileFieldCount']=sum(row.get(k) not in (None,'',[]) for k in fields)
  result['profile']='response_valid'
 except urllib.error.HTTPError as e:
  result[stage]='http_error';result['httpStatus']=e.code
 except urllib.error.URLError as e:
  cause=e.reason
  result[stage]='transport_error'
  result['errorType']='dns' if isinstance(cause,socket.gaierror) else 'tls' if isinstance(cause,ssl.SSLError) else 'timeout' if isinstance(cause,TimeoutError) else 'other_transport'
 except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
  result[stage]='failed';result['errorType']=type(e).__name__
 return result

def self_test():
 calls=[]
 def lookup(ids,contact):
  calls.append('lookup')
  return {'candidates':[{'bwfIdCandidate':IDS[0],'wikidataId':'Q1','identityStatus':'candidate_not_verified'}]}
 def profile(b,q,contact,today):
  calls.append('profile')
  return {'scope':'wikidata_profile_candidate_not_verified','bwfIdCandidate':b,'wikidataId':q,'name':'Synthetic'}
 r=diagnostic(lookup,profile)
 assert r['profile']=='response_valid' and r['profileFieldCount']==1 and r['requestsAttempted']==2
 assert 'Synthetic' not in json.dumps(r) and 'Q1' not in json.dumps(r)
 assert calls==['lookup','profile']
 r=diagnostic(lambda *args:{'candidates':[]},profile)
 assert r['lookup']=='no_candidate' and r['requestsAttempted']==1
 def fail(*args):raise urllib.error.HTTPError('https://example.invalid',429,'limited',None,None)
 r=diagnostic(fail,profile)
 assert r['httpStatus']==429 and r['requestsAttempted']==1 and r['profile']=='not_run'
 def dns(*args):raise urllib.error.URLError(socket.gaierror('synthetic'))
 r=diagnostic(dns,profile)
 assert r['lookup']=='transport_error' and r['errorType']=='dns' and r['requestsAttempted']==1
 assert r['profileFieldTotal']==8 and r['profile']=='not_run'
 print('PASS: bounded diagnostic, aggregate output, transport classification, no retries or production writes')

def main():
 p=argparse.ArgumentParser(description=__doc__)
 group=p.add_mutually_exclusive_group(required=True)
 group.add_argument('--self-test',action='store_true')
 group.add_argument('--live',action='store_true')
 a=p.parse_args()
 if a.self_test:self_test();return
 r=diagnostic()
 print(json.dumps(r,ensure_ascii=False))
 if r['lookup']!='response_valid' or r['profile']!='response_valid':raise SystemExit(1)
if __name__=='__main__':main()
