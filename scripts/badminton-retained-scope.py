"""RC25: recover badminton scope only from exact retained Scores24 event evidence."""
import collections
import datetime as dt
import re
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
VALID={('men','singles'),('women','singles'),('men','doubles'),('women','doubles'),('mixed','doubles')}
BLANK=(None,'')
CODES={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}
def instant(v):
 try:
  t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
  return t if t.utcoffset() is not None else None
 except (AttributeError,ValueError,TypeError,OverflowError):return None
def identifier(v):
 return v if isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_:-]{1,120}',v) and v.lower() not in ('0','-1','-2','none','unknown','null') else None
def explicit_category(name):
 # Only explicit terminal category; generic Singles/Doubles never establishes gender.
 if not isinstance(name,str):return None
 n=name.strip()
 code=re.search(r'(?:^|[,(: /-]\s*)(MS|WS|MD|WD|XD)\)?$',n,re.I)
 words=re.search(r"(?:^|[,(: /-]\s*)(men(?:['’]s)?|women(?:['’]s)?|mixed)\s+(singles|doubles)\)?$",n,re.I)
 if words:
  g=re.sub(r"['’]s$",'',words[1].lower());d=words[2].lower()
  return (g,d) if (g,d) in VALID else None
 if code:return CODES[code[1].upper()]
 return None
def binding(r):
 if not isinstance(r,dict) or r.get('provider')!='Scores24':return None
 mid=re.fullmatch(r'scores24-badminton-([A-Za-z0-9_-]{1,120})',str(r.get('id','')))
 if not mid or mid[1].startswith('history-'):return None
 ids=[identifier(r.get(k)) for k in ('aId','bId')]
 source=r.get('source');start=instant(r.get('start'));checked=instant(r.get('checkedAt'))
 if None in ids or ids[0]==ids[1] or not start or not checked or r.get('date')!=start.astimezone(TZ).date().isoformat():return None
 if not isinstance(source,str) or not re.fullmatch(r'https://scores24\.live/en/badminton/m-[A-Za-z0-9._%-]+/?',source):return None
 contexts=r.get('sourceContexts')
 if not isinstance(contexts,list):return None
 own=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24']
 if not own:return None
 slugs=set()
 for c in own:
  slug=identifier(c.get('leagueSlug'))
  if not slug or c.get('providerMatchId')!=mid[1] or c.get('source')!=source or c.get('teamIds')!=ids or c.get('sourceTeamIds')!=ids or c.get('tableEligible') is False or c.get('tableKey')!='Scores24|badminton|'+slug:return None
  slugs.add(slug)
 if len(slugs)!=1:return None
 return (r['id'],*ids,start,source,next(iter(slugs)))
def scope_evidence(r):
 if r.get('sourceConflicts') or r.get('periodScoreConflict'):return None
 if (r.get('gender'),r.get('discipline')) not in VALID:return None
 e=r.get('fieldEvidence')
 if e is not None and (not isinstance(e,dict) or any(k in e for k in ('gender','discipline'))):return None
 expected=(r['gender'],r['discipline'])
 # Do not use a repaired row as independent evidence; require original category label.
 if explicit_category(r.get('competition'))!=expected:return None
 own=[c for c in r['sourceContexts'] if isinstance(c,dict) and c.get('provider')=='Scores24']
 if not all(explicit_category(c.get('leagueName'))==expected for c in own):return None
 return expected
def plan(rows):
 """Return replacements by input index and diagnostic counts. Never mutate inputs."""
 groups=collections.defaultdict(list);stats=collections.Counter();replacements={}
 for i,r in enumerate(rows):
  if isinstance(r,dict) and r.get('provider')=='Scores24' and isinstance(r.get('id'),str):
   groups[r['id']].append((i,r))
 for group in groups.values():
  targets=[(i,r) for i,r in group if r.get('gender') in BLANK or r.get('discipline') in BLANK]
  if not targets:continue
  stats['blankRows']+=len(targets)
  keys=[binding(r) for _,r in group]
  if None in keys or len(set(keys))!=1:
   stats['invalid_or_conflicting_binding']+=len(targets);continue
  if any(r.get('sourceConflicts') or r.get('periodScoreConflict') for _,r in group):
   stats['source_conflict']+=len(targets);continue
  evidence=[(r,scope_evidence(r)) for _,r in group]
  candidates=[(r,p) for r,p in evidence if p is not None]
  scopes={p for _,p in candidates}
  if len(scopes)!=1:
   stats['no_explicit_evidence' if not scopes else 'conflicting_category']+=len(targets);continue
  g,d=next(iter(scopes))
  if any(r.get('gender') not in (*BLANK,g) or r.get('discipline') not in (*BLANK,d) or
         any(isinstance(c,dict) and (c.get('gender') not in (*BLANK,g) or c.get('discipline') not in (*BLANK,d)) for c in r.get('sourceContexts',[]))
         for _,r in group):
   stats['conflicting_category']+=len(targets);continue
  # Contradictory explicit labels veto even when the normalized fields are blank.
  labels=[r.get('competition') for _,r in group]+[c.get('leagueName') for _,r in group for c in r['sourceContexts'] if isinstance(c,dict)]
  if any(p is not None and p!=(g,d) for p in map(explicit_category,labels)):
   stats['conflicting_category']+=len(targets);continue
  donor=max((r for r,_ in candidates),key=lambda r:instant(r['checkedAt']))
  for i,r in targets:
   old=r.get('fieldEvidence')
   missing=[k for k in ('gender','discipline') if r.get(k) in BLANK]
   if old is not None and (not isinstance(old,dict) or any(k in old for k in missing)):
    stats['existing_evidence']+=1;continue
   p={'provider':'Scores24','source':donor['source'],'checkedAt':donor['checkedAt'],'sourceMatchId':donor['id'],'basis':'exact_retained_badminton_category','category':donor['competition'],'leagueSlug':keys[0][-1]}
   replacement={**r,'gender':g,'discipline':d,'fieldEvidence':{**(old or {}),**{k:dict(p) for k in missing}}}
   replacements[i]=replacement;stats['recoveredRows']+=1
   for k in missing:stats[k+'Recovered']+=1
 return replacements,dict(stats)
