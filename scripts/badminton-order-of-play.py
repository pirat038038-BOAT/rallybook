"""Validate a locally supplied, authorized BWF order-of-play export.
No network access, no guessed dates, no synthetic prices or results.
"""
import collections,datetime as dt,json,pathlib,re,urllib.parse
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
HOSTS={'bwfbadminton.com','www.bwfbadminton.com','bwf.tournamentsoftware.com','bwfworldtour.bwfbadminton.com'}
CATEGORIES={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}
def stamp(v):
 if not isinstance(v,str):raise ValueError('Timestamp must be a string')
 t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
 if t.tzinfo is None:raise ValueError('Timestamp must contain UTC offset')
 return t
def label(v):
 if not isinstance(v,str) or not v.strip() or len(v)>300:raise ValueError('Missing or invalid text')
 return v.strip()
def ident(v):
 v=label(v)
 if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',v):raise ValueError('Invalid stable source ID')
 return v
def approved_source(value):
 # Only public tournament evidence may be written into the public archive.
 # Reject query/fragment credentials, custom ports and path traversal.
 source=label(value)
 if any(ord(c)<33 or ord(c)==127 for c in source) or '\\' in source:raise ValueError('Invalid tournament source URL')
 u=urllib.parse.urlsplit(source)
 if u.scheme!='https' or u.hostname not in HOSTS or u.username is not None or u.password is not None or u.port is not None or u.query or u.fragment or '?' in source or '#' in source:
  raise ValueError('Not an approved public tournament source URL')
 path=u.path
 if not re.fullmatch(r'/tournament/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*/?',path):raise ValueError('Invalid tournament source path')
 return source

def regular_result(x,observed,start):
 # Explicit authorized result contract. Side order matches a/b in the
 # same observation. Never convert retirement or walkover to a final score.
 if x.get('resultType')!='regular' or observed<start:
  raise ValueError('Unverified regular final')
 winner=x.get('winner');totals=x.get('score');games=x.get('periodScores')
 if type(winner) is not int or winner not in (1,2) or not isinstance(totals,list) or len(totals)!=2 or any(type(v) is not int for v in totals):
  raise ValueError('Explicit final winner and totals required')
 if not isinstance(games,list) or len(games)!=2 or not all(isinstance(side,list) for side in games) or len(games[0])!=len(games[1]) or len(games[0]) not in (2,3):
  raise ValueError('Complete ordered game scores required')
 wins=[0,0]
 for a,b in zip(*games):
  if any(type(v) is not int or not 0<=v<=30 for v in (a,b)) or max(wins)==2:
   raise ValueError('Invalid game sequence')
  hi,lo=max(a,b),min(a,b)
  if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):
   raise ValueError('Unsupported game result')
  wins[int(b>a)]+=1
 if wins!=totals or wins[winner-1]!=2 or wins[2-winner] not in (0,1):
  raise ValueError('Game totals or winner mismatch')
 return {'score':list(map(str,totals)),'winner':winner,'periodScores':[[str(v) for v in side] for side in games],'statusDetail':'authorized regular result import'}

def normalize(x,now):
 source=approved_source(x['source'])
 observed=stamp(x['checkedAt']);start=stamp(x['start']).astimezone(TZ)
 if observed>now:raise ValueError('Future observation')
 if x['status'] not in ('scheduled','postponed','cancelled','completed'):raise ValueError('Only explicit fixture status is supported')
 result=regular_result(x,observed,start) if x['status']=='completed' else {}
 if not result and any(x.get(k) is not None for k in ('resultType','winner','score','periodScores')):raise ValueError('Non-final row carries result evidence')
 event=ident(x['eventId']);match=ident(x['matchId']);category=x['category'];gender,discipline=CATEGORIES[category]
 a,b=[x[k] for k in ('a','b')]
 n=1 if discipline=='singles' else 2
 def side(v):
  ids=v['playerIds'];names=v['names']
  if not isinstance(ids,list) or not isinstance(names,list) or len(ids)!=n or len(names)!=n:raise ValueError('Incorrect participant count')
  ids=[ident(i) for i in ids];names=[label(i) for i in names]
  if len(set(ids))!=n or any(i.casefold() in ('tbd','bye','unknown','0') for i in ids) or any(i.casefold() in ('tbd','bye','unknown') for i in names):raise ValueError('Unconfirmed participant')
  return ids,names
 ai,an=side(a);bi,bn=side(b)
 if set(ai)&set(bi):raise ValueError('Overlapping participants')
 if any(re.search(r'[/&+<>\x00-\x1f]',name) for name in an+bn) or len({name.casefold() for name in an+bn})!=2*n:
  raise ValueError('Ambiguous participant names')
 row={'id':'bwf-badminton-'+event+'-'+match,'provider':'BWF import','source':source,'checkedAt':observed.isoformat(),'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':start.isoformat(),'a':' / '.join(an),'b':' / '.join(bn),'aId':'+'.join(sorted(ai)),'bId':'+'.join(sorted(bi)),'competition':label(x['competition']),'country':label(x['country']),'countryBasis':'league','gender':gender,'discipline':discipline,'category':category,'round':label(x['round']) if x.get('round') else '', 'status':x['status'],'statusDetail':'authorized order-of-play import','score':[None,None],'winner':None,'periodScores':[[],[]],'prices':[None,None],'priceQuotes':[],'sourceContexts':[],'sourceEventId':event,'sourceMatchId':match}
 if result:
  row.update(result)
  row['fieldEvidence']={k:{'provider':row['provider'],'source':source,'checkedAt':row['checkedAt'],'sourceMatchId':row['id'],'basis':'authorized_ordered_regular_result'} for k in ('status','winner','score','periodScores')}
 return row
HISTORICAL_WINDOW_DAYS=31
HISTORICAL_LOOKBACK_DAYS=366

def historical_window(value,today):
 if value is None:return None
 if not isinstance(value,dict) or set(value)!= {'from','to'}:raise ValueError('Invalid historical window')
 first,last=(dt.date.fromisoformat(value[k]) for k in ('from','to'))
 if first.isoformat()!=value['from'] or last.isoformat()!=value['to'] or not today-dt.timedelta(days=HISTORICAL_LOOKBACK_DAYS)<=first<=last<today or (last-first).days>=HISTORICAL_WINDOW_DAYS:raise ValueError('Historical window outside allowed bounds')
 return {'from':first.isoformat(),'to':last.isoformat()}

def historical_days(base_days,today,rows,window):
 window=historical_window(window,today)
 if not window:return set()
 return {dt.date.fromisoformat(r['date']) for r in rows if r.get('provider')=='BWF import' and r.get('status')=='completed' and window['from']<=r.get('date','')<=window['to']}-set(base_days)

def archive_scan_paths(directory,days,full=False):
 directory=pathlib.Path(directory)
 if not full:return [directory/(d.isoformat()+'.json.gz') for d in sorted(days)]
 paths=sorted(directory.glob('*.json.gz'))
 if len(paths)>2000:raise ValueError('Historical archive scan limit')
 for p in paths:
  name=p.name.removesuffix('.json.gz')
  if p.is_symlink() or dt.date.fromisoformat(name).isoformat()!=name:raise ValueError('Invalid historical archive path')
 return paths

def load(path,now):
 path=pathlib.Path(path)
 if not path.exists() and not path.is_symlink():return [],{'provider':'BWF import','status':'not_configured','matches':0,'date':None}
 try:
  if path.is_symlink() or not path.is_file() or path.stat().st_size>10000000:raise ValueError('Invalid export path or size')
  payload=json.loads(path.read_text(encoding='utf-8-sig'))
  if type(payload.get('schema')) is not int or payload.get('schema')!=1 or payload.get('authorized') is not True or not isinstance(payload.get('matches'),list):raise ValueError('Expected authorized schema 1 export')
  window=historical_window(payload.get('historicalWindow'),now.astimezone(TZ).date())
 except (OSError,ValueError,TypeError,AttributeError,OverflowError) as e:return [],{'provider':'BWF import','status':'failed','matches':0,'date':None,'error':'Invalid authorized export: '+type(e).__name__}
 # Keep invalid observations scoped to their exact event/match identity.
 # A malformed newer update cannot silently resurrect an older schedule.
 grouped=collections.defaultdict(list);invalid=collections.defaultdict(list)
 counts=collections.defaultdict(lambda:dict(received=0,validated=0,identicalDuplicates=0))
 rejected=[];identities=collections.defaultdict(set)
 for x in payload['matches']:
  identity=None
  try:counts[stamp(x['start']).astimezone(TZ).date().isoformat()]['received']+=1
  except (KeyError,TypeError,ValueError,OverflowError):pass
  if isinstance(x,dict):
   try:
    event,match=ident(x['eventId']),ident(x['matchId'])
    identity=(event,match)
    identities['bwf-badminton-'+event+'-'+match].add(identity)
   except (ValueError,KeyError,TypeError):pass
  try:
   row=normalize(x,now);grouped[identity].append(row)
   counts[row['date']]['validated']+=1
  except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:
   # Do not echo arbitrary source values or exception text from exports.
   rejected.append({'matchId':identity[1] if identity else '', 'error':'Invalid observation: '+type(e).__name__})
   if identity is not None:
    try:observed=stamp(x['checkedAt'])
    except (ValueError,TypeError,KeyError,OverflowError):observed=None
    invalid[identity].append(observed)
 rows=[];blocked=0
 for identity,group in grouped.items():
  mid=group[0]['id'];latest=max(stamp(r['checkedAt']) for r in group)
  choices=[r for r in group if stamp(r['checkedAt'])==latest]
  # Delimiter collisions between different event/match tuples must not
  # merge or publish different fixtures under the same existing row ID.
  if len(identities[mid])!=1:
   reason='Conflicting composite fixture identity'
  elif any(t is None or t>=latest for t in invalid[identity]):
   reason='Invalid same-time or newer observation'
  elif any(r!=choices[0] for r in choices):
   reason='Conflicting same-time observations'
  elif any(any(r[k]!=choices[0][k] for k in ('aId','bId','competition','category')) or
           r['round'] and choices[0]['round'] and r['round']!=choices[0]['round'] for r in group):
   reason='Participant, category, event or round changed'
  elif any(r['status']=='completed' for r in group) and choices[0]['status']!='completed':
   reason='Final result regression requires reconciliation'
  elif any(r['status']=='completed' and any(r[k]!=choices[0][k] for k in ('start','aId','bId','category','competition','winner','score','periodScores')) for r in group):
   reason='Conflicting final result requires reconciliation'
  else:
   for prior in group:
    if prior is not choices[0]:counts[prior['date']]['identicalDuplicates']+=1
   rows.append(choices[0]);continue
  blocked+=1;rejected.append({'matchId':mid,'error':reason})
 return rows,{'provider':'BWF import','date':None,'status':'partial' if rejected else 'ok','matches':len(rows),'received':len(payload['matches']),'parseByDate':dict(counts),'rejected':rejected,'blockedIdentityGroups':blocked,'historicalWindow':window,'coverage':'Authorized supplied order-of-play rows only; no global coverage claim'}


def scope_rows(rows,allowed_days,existing_dates,report,historical_only=()):
 # The local export can include more dates than the bounded daily refresh.
 # Distinguish parsed observations from rows actually submitted for merging.
 report=dict(report)
 allowed=set(allowed_days)
 selected=[];deferred=0;rescheduled=0
 rejected=list(report.get('rejected',[]))
 for row in rows:
  if row['date'] not in allowed or row['date'] in historical_only and row.get('status')!='completed':
   deferred+=1;continue
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   rescheduled+=1
   rejected.append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   continue
  selected.append(row)
 report.update(parsedMatches=len(rows),matches=len(selected),outsideRefreshWindow=deferred,
               rescheduleConflicts=rescheduled,byDate={})
 if rejected:report.update(status='partial',rejected=rejected)
 for row in selected:
  entry=report['byDate'].setdefault(row['date'],{'matches':0,'checkedAt':row['checkedAt']})
  entry['matches']+=1
  if stamp(row['checkedAt'])>stamp(entry['checkedAt']):entry['checkedAt']=row['checkedAt']
 if selected:report['checkedAt']=max((row['checkedAt'] for row in selected),key=stamp)
 return selected,report


FUTURE_HORIZON_DAYS=30

def import_days(base_days,today,rows):
 # Extend only the local authorized BWF export, not network board jobs.
 # Never generate empty future snapshots from calendar dates alone.
 allowed=set(base_days)
 for row in rows:
  try:day=dt.date.fromisoformat(row['date'])
  except (KeyError,TypeError,ValueError):continue
  if row.get('provider')=='BWF import' and today<=day<=today+dt.timedelta(days=FUTURE_HORIZON_DAYS):
   allowed.add(day)
 return allowed

def archive_dates(doc,day,existing):
 # A canonical row may already represent the official fixture as an alias.
 # Count both direct and retained explicit BWF source IDs for reschedules.
 if not isinstance(doc,dict) or doc.get('sport')!='badminton' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):
  raise ValueError('Invalid badminton archive scope')
 for row in doc['matches']:
  if not isinstance(row,dict) or row.get('date')!=day:continue
  ids=[]
  if row.get('provider')=='BWF import':ids.append(row.get('id'))
  for proof in row.get('alsoReportedBy',[]) or []:
   if isinstance(proof,dict) and proof.get('provider')=='BWF import':ids.append(proof.get('sourceMatchId'))
  for mid in ids:
   if isinstance(mid,str) and mid.startswith('bwf-badminton-'):
    existing.setdefault(mid,set()).add(day)
 return existing
