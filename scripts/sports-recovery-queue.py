"""Bounded, reusable date/feed recovery queue; no network or new quota."""
import datetime as dt
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
PROVIDERS={'beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}
PENDING={'failed','partial','deferred'}
HORIZON={'football':120,'basketball':7,'volleyball':7,'badminton':14}

def stamp(v,now):
 try:
  t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
  if t.tzinfo is not None and now-dt.timedelta(days=14)<=t<=now:return t
 except (AttributeError,ValueError,TypeError,OverflowError):pass
 return None

def scope(sport,provider,feed,date,today,feeds):
 if not isinstance(sport,str) or sport not in HORIZON or sport not in feeds:return None
 if not isinstance(provider,str) or provider not in PROVIDERS.values():return None
 if provider=='ESPN':
  if not isinstance(feed,str) or feed not in {x[0] for x in feeds[sport]}:return None
 elif feed is not None:return None
 try:
  d=dt.date.fromisoformat(date)
  if d.isoformat()!=date or not -7<=(d-today).days<=HORIZON[sport]:return None
 except (ValueError,TypeError,OverflowError):return None
 return sport,provider,feed,date

def load(previous,today,now,feeds):
 rows={}
 if not isinstance(previous,list):return rows
 for r in previous:
  if not isinstance(r,dict):continue
  k=scope(r.get('sport'),r.get('provider'),r.get('feed'),r.get('date'),today,feeds)
  state=r.get('state')
  first=stamp(r.get('firstObservedAt'),now);last=stamp(r.get('lastObservedAt'),now)
  if not k or not isinstance(state,str) or state not in PENDING or not first or not last or first>last:continue
  promoted=stamp(r.get('lastPromotedAt'),now)
  row=dict(zip(('sport','provider','feed','date'),k),state=state,firstObservedAt=first.isoformat(),lastObservedAt=last.isoformat(),lastPromotedAt=promoted.isoformat() if promoted else None)
  # Conflicting duplicate rows do not establish recovery or priority.
  if k not in rows or last>stamp(rows[k]['lastObservedAt'],now):rows[k]=row
 return rows

def update(previous,reports,today,observed_at,feeds,promoted=None):
 rows=load(previous,today,observed_at,feeds)
 states={}
 for sport,group in reports.items():
  if not isinstance(group,list):continue
  for report in group:
   if not isinstance(report,dict) or report.get('scope') not in (None,'board'):continue
   k=scope(sport,report.get('provider'),report.get('feed'),report.get('date'),today,feeds)
   state=report.get('status')
   if k and isinstance(state,str) and state in PENDING|{'ok'}:states.setdefault(k,set()).add(state)
 iso=observed_at.isoformat()
 for k,observations in states.items():
  if observations=={'ok'}:
   rows.pop(k,None);continue
  # Mixed success/failure is still partial. Pure deferral never closes a gap.
  state='partial' if 'partial' in observations or 'ok' in observations else 'failed' if 'failed' in observations else 'deferred'
  prior=rows.get(k,{})
  rows[k]=dict(zip(('sport','provider','feed','date'),k),state=state,firstObservedAt=prior.get('firstObservedAt',iso),lastObservedAt=iso,lastPromotedAt=prior.get('lastPromotedAt'))
 if promoted in rows:rows[promoted]['lastPromotedAt']=iso
 return sorted(rows.values(),key=lambda r:(r['date'],r['sport'],r['provider'],r['feed'] or ''))

def prioritize(jobs,previous,today,now,feeds):
 # Only reorder one existing dated job. Preserve today, tomorrow, date-less
 # collectors and all other relative ordering. No extra calls, dates or quota.
 rows=load(previous,today,now,feeds)
 protected=[i for i,j in enumerate(jobs) if j[4] is None or j[4] in (today,today+dt.timedelta(days=1))]
 boundary=max(protected,default=-1)+1
 candidates=[]
 for i,j in enumerate(jobs):
  provider,sport,feed,_,day=j
  if i<boundary or provider not in PROVIDERS or not isinstance(day,dt.date):continue
  k=scope(sport,PROVIDERS[provider],feed,day.isoformat(),today,feeds)
  if k not in rows:continue
  r=rows[k]
  # Rotate by least recently promoted, then oldest unresolved observation.
  # Failed/deferred sources still obey their original backoff inside fetch.
  priority=(stamp(r['lastPromotedAt'],now) or stamp(r['firstObservedAt'],now),abs((day-today).days),i)
  candidates.append((priority,i,k))
 if not candidates:return list(jobs),None
 _,index,key=min(candidates)
 result=list(jobs);result.insert(boundary,result.pop(index))
 return result,key
