"""RC26: verify volleyball scope from retained, same-day, same-provider standings."""
import collections
import datetime as dt
import re
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
BLANK=(None,'')
GENDERS=('men','women')
def instant(v):
 try:
  t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
  return t if t.utcoffset() is not None else None
 except (AttributeError,ValueError,TypeError,OverflowError):return None
def ident(v):
 return v if isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_:-]{1,120}',v) and v.lower() not in ('0','-1','-2','none','null','unknown') else None
def binding(r):
 mid=re.fullmatch(r'scores24-volleyball-([A-Za-z0-9_-]{1,120})',str(r.get('id','')))
 source=r.get('source');ids=[ident(r.get(k)) for k in ('aId','bId')]
 start=instant(r.get('start'));checked=instant(r.get('checkedAt'))
 if not mid or mid[1].startswith('history-') or r.get('provider')!='Scores24' or None in ids or ids[0]==ids[1] or not start or not checked or r.get('date')!=start.astimezone(TZ).date().isoformat():return None
 if not isinstance(source,str) or not re.fullmatch(r'https://scores24\.live/en/volleyball/m-[A-Za-z0-9._%-]+/?',source):return None
 contexts=r.get('sourceContexts')
 if not isinstance(contexts,list):return None
 own=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24']
 if not own:return None
 slugs=set()
 for c in own:
  slug=c.get('leagueSlug')
  if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,160}',slug):return None
  if c.get('providerMatchId')!=mid[1] or c.get('source')!=source or c.get('teamIds')!=ids or c.get('sourceTeamIds')!=ids or c.get('tableEligible') is False or c.get('tableKey')!='Scores24|volleyball|'+slug or c.get('leagueName')!=r.get('competition'):return None
  slugs.add(slug)
 if len(slugs)!=1 or not isinstance(r.get('competition'),str) or not r['competition'].strip():return None
 return (r['id'],*ids,start,source,next(iter(slugs)),r['competition'])
def evidence(r,key):
 # Scores24 standings parser maps explicit source team gender, not a name heuristic.
 # Require both ordered teams, exact league route, same observed season and date.
 standings=r.get('standings')
 if not isinstance(standings,list) or len(standings)!=2 or not all(isinstance(x,dict) for x in standings):return None
 url='https://scores24.live/en/volleyball/l-'+key[-2]+'/standings'
 stamps=[];genders=[];seasons=[]
 for i,x in enumerate(standings):
  stamp=instant(x.get('checkedAt'))
  if x.get('provider')!='Scores24' or x.get('basis')!='latest_verified_table' or x.get('source')!=url or x.get('teamId')!=key[i+1] or x.get('gender') not in GENDERS:return None
  if not stamp or stamp.astimezone(TZ).date().isoformat()!=r['date'] or stamp>instant(r['checkedAt']):return None
  season=x.get('season')
  if not isinstance(season,str) or not season.strip() or len(season)>80:return None
  # Only exact league label; do not normalize names across separate competitions.
  if x.get('league')!=key[-1]:return None
  stamps.append(stamp);genders.append(x['gender']);seasons.append(season)
 if len(set(genders))!=1 or len(set(seasons))!=1 or stamps[0]!=stamps[1]:return None
 return {'gender':genders[0],'provider':'Scores24','source':url,'checkedAt':standings[0]['checkedAt'],'sourceMatchId':r['id'],'basis':'exact_same_day_volleyball_standings_gender','leagueSlug':key[-2],'season':seasons[0],'teamIds':[key[1],key[2]]}
def plan(rows):
 groups=collections.defaultdict(list);stats=collections.Counter();replacements={}
 for i,r in enumerate(rows):
  if isinstance(r,dict) and r.get('provider')=='Scores24' and isinstance(r.get('id'),str):groups[r['id']].append((i,r))
 for group in groups.values():
  targets=[(i,r) for i,r in group if r.get('gender') in BLANK]
  if not targets:continue
  stats['blankRows']+=len(targets)
  keys=[binding(r) for _,r in group]
  if None in keys or len(set(keys))!=1:
   stats['invalid_or_conflicting_binding']+=len(targets);continue
  if any(r.get('sourceConflicts') or r.get('periodScoreConflict') or r.get('discipline')!='teams' for _,r in group):
   stats['source_or_discipline_conflict']+=len(targets);continue
  proofs=[p for _,r in group if (p:=evidence(r,keys[0])) is not None]
  gs={p['gender'] for p in proofs}
  if len(gs)!=1:
   stats['conflicting_evidence' if gs else 'no_same_day_standings_evidence']+=len(targets);continue
  g=next(iter(gs))
  # Any other explicit scope observation is a veto, including conflicting
  # standings that cannot independently qualify as a full proof.
  if any(r.get('gender') not in (*BLANK,g) or
         any(isinstance(c,dict) and c.get('gender') not in (*BLANK,g) for c in r['sourceContexts']) or
         any(isinstance(x,dict) and x.get('gender') not in (*BLANK,g) for x in (r.get('standings') if isinstance(r.get('standings'),list) else []))
         for _,r in group):
   stats['conflicting_evidence']+=len(targets);continue
  # Reject ambiguous textual category explicitly indicating another scope.
  names=[keys[0][-1]]+[c.get('leagueName','') for _,r in group for c in r['sourceContexts'] if isinstance(c,dict)]
  def conflict(name):
   if not isinstance(name,str):return False
   marks=set()
   if re.search(r'\bwomen(?:[’\']s|s)?\b|\bfemale\b',name,re.I):marks.add('women')
   if re.search(r'\bmen(?:[’\']s|s)?\b|\bmale\b',name,re.I):marks.add('men')
   if re.search(r'\bmixed\b|\bbeach\b',name,re.I):return True
   return bool(marks-{g})
  if any(conflict(n) for n in names):
   stats['conflicting_evidence']+=len(targets);continue
  p=max(proofs,key=lambda x:instant(x['checkedAt']))
  for i,r in targets:
   old=r.get('fieldEvidence')
   if old is not None and (not isinstance(old,dict) or 'gender' in old):
    stats['existing_evidence']+=1;continue
   replacements[i]={**r,'gender':g,'fieldEvidence':{**(old or {}),'gender':dict(p)}}
   stats['recoveredRows']+=1
 return replacements,dict(stats)
