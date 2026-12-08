"""Bounded volleyball verified-event memory. Evidence only, never authorizes a quote."""
from collections import Counter
import datetime as dt

def volleyball_mapping_memory(previous,valid,links,errors,stamp,instant,source_signature,fixture_signature):
 # Retain verified exact event evidence across hourly boards, not prices or
 # auto-approved aliases. Each current observation is independently resolved.
 # Missing source events are not failures; reused IDs and changed signatures
 # begin a new evidence series. This ledger is never used to authorize a link.
 old=previous.get('mappingMemory',{}) if isinstance(previous,dict) else {}
 entries=old.get('entries',{}) if isinstance(old,dict) else {}
 if not isinstance(entries,dict):entries={}
 kept={};counts=Counter()
 for sid,v in entries.items():
  if not isinstance(v,dict):continue
  last=instant(v.get('lastSeenAt'))
  if not last or not 0<=(stamp-last).total_seconds()<=7*86400:continue
  if not isinstance(sid,str) or not sid.strip() or not isinstance(v.get('source'),dict) or not isinstance(v.get('fixture'),dict):continue
  kept[sid]={k:v[k] for k in ('source','fixture','matchId','reversed','firstVerifiedAt','lastVerifiedAt','lastSeenAt','verifiedObservations') if k in v}
  kept[sid]['currentState']='not_returned'
 by_id=Counter(str(m['id']) for m in valid)
 for m in valid:
  sid=str(m['id'])
  if by_id[sid]!=1:
   kept.pop(sid,None)
   continue
  source=source_signature(m);row=links.get(sid)
  previous_entry=kept.get(sid,{})
  if row:
   proof={'source':source,'matchId':row['id'],'fixture':fixture_signature(row),'reversed':row['_movioddsReversed']}
   same=all(previous_entry.get(k)==v for k,v in proof.items())
   previous_count=previous_entry.get('verifiedObservations',0)
   if type(previous_count) is not int or previous_count<1:previous_count=0
   prior=instant(previous_entry.get('lastVerifiedAt')) if same else None
   repeated=bool(prior and prior<stamp and previous_count)
   count=previous_count+1 if repeated else previous_count if prior==stamp and previous_count else 1
   kept[sid]={**proof,'firstVerifiedAt':previous_entry.get('firstVerifiedAt') if (repeated or prior==stamp) and instant(previous_entry.get('firstVerifiedAt')) else stamp.isoformat(),'lastVerifiedAt':stamp.isoformat(),'lastSeenAt':stamp.isoformat(),'verifiedObservations':count,'currentState':'revalidated' if count>1 else 'verified_new'}
  elif previous_entry and previous_entry.get('source')==source:
   kept[sid]={**previous_entry,'lastSeenAt':stamp.isoformat(),'currentState':'needs_revalidation','reason':errors.get(sid,'no_current_verified_binding')}
  else:
   kept.pop(sid,None)
 # Bound storage; prioritize currently returned and recently observed links.
 ordered=sorted(kept,key=lambda sid:(kept[sid]['currentState']!='not_returned',kept[sid]['lastSeenAt'],sid),reverse=True)[:2000]
 retained={sid:kept[sid] for sid in ordered}
 counts.update(v['currentState'] for v in retained.values())
 return {'version':1,'checkedAt':stamp.isoformat(),'retentionDays':7,'maxEntries':2000,'entries':retained,'stateCounts':dict(counts),'basis':'Current binding revalidated independently on each board; not-returned and needs-revalidation entries cannot authorize odds.'}

def self_test():
 stamp=dt.datetime(2026,12,8,7,tzinfo=dt.timezone.utc)
 def instant(s):
  try:
   t=dt.datetime.fromisoformat(s)
   return t if t.tzinfo else None
  except (ValueError,TypeError):return None
 def source(m):return {k:m[k] for k in ('home','away','league','kickoffUtc')}
 def fixture(r):return {k:r[k] for k in ('a','b','competition','startUtc')}
 m={'id':'s','home':'A','away':'B','league':'L','kickoffUtc':stamp.isoformat()}
 r={'id':'m','a':'A','b':'B','competition':'L','startUtc':stamp.isoformat(),'_movioddsReversed':False}
 def run(previous,valid,links,errors,t):
  return volleyball_mapping_memory(previous,valid,links,errors,t,instant,source,fixture)
 one=run({},[m],{'s':r},{},stamp)
 assert one['stateCounts']=={'verified_new':1}
 two=run({'mappingMemory':one},[m],{'s':r},{},stamp+dt.timedelta(hours=1))
 assert two['entries']['s']['verifiedObservations']==2
 same=run({'mappingMemory':two},[m],{'s':r},{},stamp+dt.timedelta(hours=1))
 assert same['entries']['s']['verifiedObservations']==2
 absent=run({'mappingMemory':two},[],{},{},stamp+dt.timedelta(hours=2))
 assert absent['stateCounts']=={'not_returned':1}
 rejected=run({'mappingMemory':two},[m],{}, {'s':'identity_conflict'},stamp+dt.timedelta(hours=2))
 assert rejected['entries']['s']['currentState']=='needs_revalidation'
 changed=run({'mappingMemory':two},[dict(m,home='C')],{},{},stamp+dt.timedelta(hours=2))
 assert changed['entries']=={}
 duplicate=run({'mappingMemory':two},[m,m],{}, {},stamp+dt.timedelta(hours=2))
 assert duplicate['entries']=={}
 expired=run({'mappingMemory':two},[],{},{},stamp+dt.timedelta(days=8))
 assert expired['entries']=={}
 replaced=run({'mappingMemory':two},[m],{'s':dict(r,id='new')},{},stamp+dt.timedelta(hours=2))
 assert replaced['entries']['s']['verifiedObservations']==1
 print('PASS verified volleyball event memory, replay, changed identity, duplicate, expiry and rejection')

if __name__=='__main__':self_test()
