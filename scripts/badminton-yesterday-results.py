"""Optional Badminton API free yesterday-results fallback.
Official documented endpoint; never invent times, scores, players or odds.
"""
import datetime as dt,json,os,re,urllib.request,urllib.error
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
URL='https://api.badmintonapi.com/v1/results/yesterday'
PROVIDER='Badminton API'
CATEGORIES={'MS':('men','singles',1),'WS':('women','singles',1),'MD':('men','doubles',2),'WD':('women','doubles',2),'XD':('mixed','doubles',2)}
def normalize(x,now):
 if x.get('status')!='finished' or x.get('team_event') is not False:raise ValueError('Not a confirmed individual event')
 mid=x['id']
 if not isinstance(mid,str) or not re.fullmatch(r'ev_[A-Za-z0-9_-]{1,80}',mid):raise ValueError('Invalid event id')
 category=x['discipline'];gender,discipline,n=CATEGORIES[category]
 start=dt.datetime.fromisoformat(x['start'].replace('Z','+00:00'))
 if start.tzinfo is None or start>now:raise ValueError('Missing actual scheduled start instant')
 start=start.astimezone(TZ)
 def side(v):
  p=v['players']
  if not isinstance(p,list) or len(p)!=n:raise ValueError('Invalid side count')
  ids=[];names=[]
  for person in p:
   i,name=person['id'],person['name']
   if not isinstance(i,str) or not re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',i) or not isinstance(name,str) or not name.strip() or name.strip().casefold() in ('tbd','bye','unknown'):raise ValueError('Missing participant identity')
   ids.append(i);names.append(name.strip())
  if len(set(ids))!=n:raise ValueError('Repeated participant')
  return ids,names
 ai,an=side(x['side1']);bi,bn=side(x['side2'])
 if set(ai)&set(bi):raise ValueError('Overlapping participants')
 tour=x['tournament'];name=tour['name']
 if not isinstance(name,str) or not name.strip() or not isinstance(tour['id'],str) or not tour['id'].startswith('tr_'):raise ValueError('Unknown tournament')
 sets=x['sets'];games=x['games'];winner=x['winner']
 if type(winner) is not int or winner not in (1,2) or not isinstance(sets,list) or len(sets)!=2 or any(type(v) is not int for v in sets) or sets[winner-1]!=2 or sets[2-winner] not in (0,1):raise ValueError('Invalid result')
 if not isinstance(games,list) or len(games) not in (2,3):raise ValueError('Missing complete game scores')
 wins=[0,0]
 for g in games:
  if not isinstance(g,list) or len(g)!=2 or any(type(v) is not int or v<0 for v in g) or max(wins)==2:raise ValueError('Invalid game')
  hi,lo=max(g),min(g)
  if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):raise ValueError('Invalid game')
  wins[int(g[1]>g[0])]+=1
 if wins!=sets:raise ValueError('Game/result disagreement')
 return dict(id='badmintonapi-badminton-'+mid,provider=PROVIDER,source='https://api.badmintonapi.com/v1/events/'+mid,checkedAt=now.isoformat(),date=start.date().isoformat(),time=start.strftime('%H:%M'),start=start.isoformat(),a=' / '.join(an),b=' / '.join(bn),aId='+'.join(sorted(ai)),bId='+'.join(sorted(bi)),competition=name,gender=gender,discipline=discipline,country='',round='',status='completed',statusDetail='finished',score=list(map(str,sets)),winner=winner,periodScores=[[str(g[i]) for g in games] for i in (0,1)],prices=[None,None],priceQuotes=[],sourceContexts=[])
def collect(now,days,fetch=None,enabled=None):
 key=os.environ.get('BADMINTONAPI_FREE_KEY','')
 approved=os.environ.get('BADMINTONAPI_PUBLICATION_APPROVED')=='true'
 if enabled is None:enabled=bool(key.strip()) and approved
 report={'provider':PROVIDER,'date':None,'matches':0,'source':URL,'scope':'yesterday UTC results only'}
 if not enabled:return [],dict(report,status='not_configured',configuration={'credentialPresent':bool(key.strip()),'publicationApproved':approved})
 def network():
  req=urllib.request.Request(URL,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
  with urllib.request.urlopen(req,timeout=7) as res:body=res.read(5000001)
  if len(body)>5000000:raise ValueError('Response too large')
  return json.loads(body)
 try:
  p=(fetch or network)();data=p['data'];meta=p['meta']
  if not isinstance(data,list) or not isinstance(meta,dict):raise ValueError('Wrong response schema')
  observed=dt.datetime.fromisoformat(meta['as_of'].replace('Z','+00:00'))
  if observed.tzinfo is None or observed>now or now-observed>dt.timedelta(hours=2):raise ValueError('Response timestamp not current')
 except urllib.error.HTTPError as e:return [],dict(report,status='failed',error='HTTP '+str(e.code))
 except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:return [],dict(report,status='failed',error=type(e).__name__)
 rows={};conflicts=set();rejected=0;outside=0
 for x in data:
  try:
   row=normalize(x,observed);mid=row['id']
   if row['date'] not in days:outside+=1;continue
   if mid in conflicts:raise ValueError('Conflicting ID')
   if mid in rows and rows[mid]!=row:conflicts.add(mid);rows.pop(mid);raise ValueError('Conflicting ID')
   rows[mid]=row
  except (ValueError,TypeError,KeyError,AttributeError):rejected+=1
 return list(rows.values()),dict(report,status='partial' if rejected or meta.get('next_cursor') else 'ok',matches=len(rows),rejected=rejected,outsideWindow=outside,checkedAt=observed.isoformat())
