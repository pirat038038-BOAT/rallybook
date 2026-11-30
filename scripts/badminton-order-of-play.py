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
def normalize(x,now):
 source=label(x['source']);u=urllib.parse.urlsplit(source)
 if u.scheme!='https' or u.hostname not in HOSTS or u.username or u.password or not u.path.startswith('/tournament/'):raise ValueError('Not an approved tournament source URL')
 observed=stamp(x['checkedAt']);start=stamp(x['start']).astimezone(TZ)
 if observed>now:raise ValueError('Future observation')
 if x['status'] not in ('scheduled','postponed','cancelled'):raise ValueError('Only explicit fixture status is supported')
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
 return {'id':'bwf-badminton-'+event+'-'+match,'provider':'BWF import','source':source,'checkedAt':observed.isoformat(),'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':start.isoformat(),'a':' / '.join(an),'b':' / '.join(bn),'aId':'+'.join(sorted(ai)),'bId':'+'.join(sorted(bi)),'competition':label(x['competition']),'country':label(x['country']),'countryBasis':'league','gender':gender,'discipline':discipline,'category':category,'round':label(x['round']) if x.get('round') else '', 'status':x['status'],'statusDetail':'authorized order-of-play import','score':[None,None],'winner':None,'periodScores':[[],[]],'prices':[None,None],'priceQuotes':[],'sourceContexts':[],'sourceEventId':event,'sourceMatchId':match}
def load(path,now):
 path=pathlib.Path(path)
 if not path.exists():return [],{'provider':'BWF import','status':'not_configured','matches':0,'date':None}
 try:
  if path.stat().st_size>10000000:raise ValueError('Export too large')
  payload=json.loads(path.read_text(encoding='utf-8-sig'))
  if payload.get('schema')!=1 or payload.get('authorized') is not True or not isinstance(payload.get('matches'),list):raise ValueError('Expected authorized schema 1 export')
 except (OSError,ValueError,TypeError,AttributeError) as e:return [],{'provider':'BWF import','status':'failed','matches':0,'date':None,'error':str(e)}
 grouped=collections.defaultdict(list);rejected=[]
 for x in payload['matches']:
  try:
   row=normalize(x,now);grouped[row['id']].append(row)
  except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:rejected.append({'matchId':str(x.get('matchId','')) if isinstance(x,dict) else '', 'error':str(e)})
 rows=[]
 for mid,group in grouped.items():
  latest=max(stamp(r['checkedAt']) for r in group);choices=[r for r in group if stamp(r['checkedAt'])==latest]
  if any(r!=choices[0] for r in choices):rejected.append({'matchId':mid,'error':'Conflicting same-time observations'})
  else:rows.append(choices[0])
 return rows,{'provider':'BWF import','date':None,'status':'partial' if rejected else 'ok','matches':len(rows),'rejected':rejected,'coverage':'Authorized supplied order-of-play rows only; no global coverage claim'}
