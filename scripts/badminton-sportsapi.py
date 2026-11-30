"""Optional documented SportsAPI badminton fallback, approved free access only.
Bounded fixture pages; no odds inference, no bypassing source limits.
"""
import datetime as dt,json,os,re,time,urllib.request,urllib.parse,urllib.error
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
BASE='https://api.sportsapi.app/v2/fixtures'
PROVIDER='SportsAPI'
def integer(v):return type(v) is int and v>=0
def normalize(x,day,checked):
 if x.get('sport')!='badminton' or not integer(x.get('id')) or x['id']==0:raise ValueError('Wrong sport or event ID')
 a,b=x['home'],x['away'];league=x['league']
 if not all(isinstance(k,dict) and integer(k.get('id')) and k['id']>0 and isinstance(k.get('name'),str) and k['name'].strip() for k in (a,b,league)) or a['id']==b['id']:raise ValueError('Unknown participants or competition')
 if any(k['name'].strip().casefold() in ('tbd','tba','bye','unknown') for k in (a,b)):raise ValueError('Placeholder')
 start=dt.datetime.fromisoformat(x['startTime'].replace('Z','+00:00'))
 if start.tzinfo is None:raise ValueError('Missing timezone')
 start=start.astimezone(TZ)
 if start.date().isoformat()!=day:raise ValueError('Wrong Bangkok date')
 name=league['name'];gender='mixed' if re.search(r'\bmixed\b|\bXD\b',name,re.I) else 'women' if re.search(r'\bwomen\b|\bfemale\b|\bW[SD]\b',name,re.I) else 'men' if re.search(r'\bmen\b|\bmale\b|\bM[SD]\b',name,re.I) else ''
 kind=[a.get('kind'),b.get('kind')]
 members=[x.get('homeMembers'),x.get('awayMembers')]
 if all(isinstance(v,list) and len(v)==2 and all(isinstance(p,dict) and integer(p.get('id')) and p['id']>0 for p in v) for v in members):kind=['pair','pair']
 disc='doubles' if kind==['pair','pair'] or re.search(r'doubles|\b[MWX]D\b',name,re.I) else 'singles' if kind==['individual','individual'] or re.search(r'singles|\b[MW]S\b',name,re.I) else ''
 status=x['status'];raw=status.get('type');finish=status.get('finish');state={'notstarted':'scheduled','inprogress':'live','finished':'completed','postponed':'postponed','canceled':'cancelled'}.get(raw,'unconfirmed')
 if x.get('stale') is True:state='unconfirmed'
 scores=[None,None];periods=[[],[]];winner=None
 if state in ('live','completed'):
  sides=[x.get('homeScore') or {},x.get('awayScore') or {}]
  values=[v.get('current') for v in sides]
  if all(integer(v) and v<=2 for v in values):scores=values
  for i in range(1,4):
   key='period'+str(i);v=[(z.get('periods') or {}).get(key) for z in sides]
   if not all(integer(p) and p<=30 for p in v):break
   for side,p in zip(periods,v):side.append(str(p))
  if state=='completed':
   win={'home':1,'away':2}.get(x.get('winner'))
   if finish=='regular' and win and scores[win-1]==2 and scores[2-win] in (0,1):winner=win
   else:state='unconfirmed'
 venue=x.get('venue') or {};country=venue.get('country') or {};basis='venue'
 if not isinstance(country,dict) or not country.get('name'):country=league.get('country') or {};basis='league'
 country=country.get('name','') if isinstance(country,dict) else ''
 rnd=x.get('round') or {};rnd=rnd.get('name') or '' if isinstance(rnd,dict) else ''
 return dict(id='sportsapi-badminton-'+str(x['id']),provider=PROVIDER,source='https://api.sportsapi.app/v2/fixtures/'+str(x['id']),checkedAt=checked,date=day,time=start.strftime('%H:%M'),start=start.isoformat(),a=a['name'],b=b['name'],aId=str(a['id']),bId=str(b['id']),competition=name,country=country,countryBasis=basis,gender=gender,discipline=disc,round=rnd,status=state,statusDetail=str(finish or raw or ''),score=[str(v) if v is not None else None for v in scores],winner=winner,periodScores=periods,prices=[None,None],priceQuotes=[],sourceContexts=[])
def collect(days,fetch=None,enabled=None,deadline=None):
 key=os.environ.get('SPORTSAPI_BADMINTON_KEY','')
 if enabled is None:enabled=bool(key) and os.environ.get('SPORTSAPI_BADMINTON_PUBLICATION_APPROVED')=='true'
 if not enabled:return [],[{'provider':PROVIDER,'status':'not_configured','date':None,'matches':0}]
 def network(url):
  req=urllib.request.Request(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
  with urllib.request.urlopen(req,timeout=8) as res:
   body=res.read(5000001)
  if len(body)>5000000:raise ValueError('Response too large')
  return json.loads(body)
 fetch=fetch or network;rows=[];reports=[];budget=6
 for day in days:
  cursor=None;seen=set();accepted={};conflicts=set();rejected=0;complete=False;reason=''
  while budget>0:
   if deadline is not None and time.monotonic()+8>deadline:reason='Time budget reached';break
   query={'date':day,'sport':'badminton','tz':'Asia/Bangkok'}
   if cursor:query['cursor']=cursor
   url=BASE+'?'+urllib.parse.urlencode(query);budget-=1
   try:
    payload=fetch(url);meta=payload['meta'];data=payload['data']
    if meta.get('date')!=day or meta.get('sport')!='badminton' or not isinstance(data,list):raise ValueError('Response identity mismatch')
    checked=dt.datetime.now(TZ).isoformat()
    for x in data:
     try:
      row=normalize(x,day,checked)
      if row['id'] in conflicts:raise ValueError('Conflicting source ID')
      if row['id'] in accepted and {k:v for k,v in accepted[row['id']].items() if k!='checkedAt'}!={k:v for k,v in row.items() if k!='checkedAt'}:
       conflicts.add(row['id']);accepted.pop(row['id']);raise ValueError('Duplicate source ID')
      accepted[row['id']]=row
     except (ValueError,TypeError,KeyError,AttributeError):rejected+=1
    cursor=meta.get('nextCursor')
    if meta.get('complete') is False:reason='Partial upstream response';break
    if not cursor:
     complete=meta.get('hasNextPage') is False or ('nextCursor' in meta and meta.get('nextCursor') is None)
     break
    if not isinstance(cursor,str) or cursor in seen:reason='Invalid pagination';break
    seen.add(cursor)
   except urllib.error.HTTPError as e:
    reason='HTTP '+str(e.code)
    if e.code in (401,403,429):budget=0
    break
   except (ValueError,KeyError,TypeError,AttributeError,OSError) as e:reason=type(e).__name__;break
  rows.extend(accepted.values())
  reports.append(dict(provider=PROVIDER,date=day,status='ok' if complete and not rejected else 'partial' if accepted else 'failed',matches=len(accepted),rejected=rejected,error=reason or ('Page budget reached' if not complete else None),source=BASE))
  if budget<=0:break
 return rows,reports
