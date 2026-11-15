"""Enrich older imported evidence and publish exact gap reasons without changing prices."""
import collections,gzip,hashlib,json,pathlib,runpy
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];R=runpy.run_path(str(ROOT/'scripts/refresh-market-odds.py'));state=R['read'](R['STATE']);summary=R['read'](R['OUT']/'index.json');counts=collections.Counter();changed=0
for path in (R['OUT']/'dates').glob('*.json.gz'):
 doc=R['read'](path);dirty=False
 for mid,d in doc['matches'].items():
  if not d.get('marketStatus') and d.get('participantProof'):
   cache=R['CACHE']/(mid+'.html');gz=R['CACHE']/(mid+'.html.gz');body=gzip.decompress(gz.read_bytes()) if gz.exists() else cache.read_bytes() if cache.exists() else None
   if body and hashlib.sha256(body).hexdigest()==d.get('sourceHash'):
    players=[{'members':[{'url':u} for u in group]} for group in d['participantProof']];proof=R['M']['parse'](body,players,mid,d['checkedAt']);d['marketStatus']=proof['marketStatus'];dirty=True;changed+=1
  metadata=state['matches'].get(mid,{})
  if metadata.get('lastError'):d.update(lastError=metadata['lastError'],lastAttemptAt=metadata['lastAttemptAt']);dirty=True
  if d.get('marketStatus'):metadata['marketStatus']=d['marketStatus']
  for k,v in d.get('marketStatus',{}).items():
   if v['state']=='not_offered':counts[k]+=1
 if dirty:R['save'](path,doc)
# Persist failed first attempts as failures, never as a checked/no-market success.
byday={}
for mid,m in state['matches'].items():
 if m.get('lastError') and not m.get('checkedAt'):byday.setdefault(m['day'],[]).append((mid,m))
for day,rows in byday.items():
 path=R['OUT']/'dates'/(day+'.json.gz');doc=R['read'](path) if path.exists() else {'date':day,'matches':{}}
 for mid,m in rows:doc['matches'].setdefault(mid,{'id':mid,'day':day,'category':m['category'],'source':'https://www.tennisexplorer.com/match-detail/?id='+mid[3:],'checkedAt':None,'lastAttemptAt':m['lastAttemptAt'],'lastError':m['lastError'],'markets':{k:[] for k in R['CORE']+['oddEven']}})
 R['save'](path,doc)
summary['sourceNotOffered']=dict(counts);R['save'](R['STATE'],state);R['save'](R['OUT']/'index.json',summary);print({'legacyEvidenceEnriched':changed,'sourceNotOffered':dict(counts)})
