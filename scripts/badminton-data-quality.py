"""Build badminton tournament calendar and measurable archive quality (no global coverage claim)."""
import collections,datetime as dt,math,re
def valid_price(v):
 return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>1
def priced(r):
 p=r.get('prices');info=r.get('priceInfo')
 return isinstance(p,list) and len(p)==2 and all(valid_price(v)for v in p) and isinstance(info,dict) and bool(info.get('source')) and bool(info.get('checkedAt')) and not r.get('sourceConflicts')
def valid_games(r):
 if r.get('status')!='completed' or r.get('winner')not in (1,2) or r.get('sourceConflicts') or r.get('periodScoreConflict') or re.search(r'retir|walkover|walk.over|withdraw|abandon|cancel',str(r.get('statusDetail')or ''),re.I):return False
 p=r.get('periodScores')
 if not isinstance(p,list) or len(p)!=2 or not all(isinstance(s,list)for s in p) or len(p[0])!=len(p[1]) or len(p[0])not in (2,3):return False
 def n(v):
  if isinstance(v,bool) or not re.fullmatch(r'[0-9]+',str(v)):return None
  return int(v)
 a=b=0
 for x,y in zip(*p):
  x,y=n(x),n(y)
  if x is None or y is None or a==2 or b==2:return False
  hi,lo=max(x,y),min(x,y)
  if not ((hi==21 and lo<=19)or(21<hi<30 and hi-lo==2)or(hi==30 and lo in (28,29))):return False
  a+=x>y;b+=y>x
 return max(a,b)==2 and r.get('winner')==(1 if a==2 else 2) and list(map(n,r.get('score')or []))==[a,b]
def stats(rows):
 confirmed=[r for r in rows if r.get('status')=='completed' and r.get('winner')in (1,2) and not r.get('sourceConflicts')]
 eligible=[r for r in rows if r.get('status')in ('scheduled','live','completed') and not r.get('sourceConflicts')]
 def ranked(r):
  p=r.get('bwfRanks')
  return isinstance(p,list) and len(p)==2 and all(isinstance(x,dict) and isinstance(x.get('rank'),int) and x['rank']>0 for x in p)
 return dict(records=len(rows),confirmed=len(confirmed),eligibleOdds=len(eligible),priced=sum(priced(r)for r in eligible),validGames=sum(valid_games(r)for r in confirmed),rankedBoth=sum(ranked(r)for r in confirmed),unconfirmed=sum(r.get('status')=='unconfirmed' or bool(r.get('sourceConflicts'))for r in rows))
def build(matches,daily_ids,lookup,today,generated_at):
 daily_canonical={lookup[i]for i in daily_ids if i in lookup}
 daily=[r for r in matches if r['id']in daily_canonical]
 by_day=collections.defaultdict(list);calendar=collections.defaultdict(list)
 for r in daily:
  day=r.get('date')or ''
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day):continue
  by_day[day].append(r)
  if day>=today and r.get('status')in ('scheduled','live','postponed','cancelled','unconfirmed') and r.get('competition'):
   calendar[(r['competition'],r.get('country')or '')].append(r)
 events=[]
 for (name,country),rows in calendar.items():
  dates=collections.defaultdict(collections.Counter)
  for r in rows:dates[r['date']][r['status']]+=1
  events.append(dict(name=name,country=country,dates=[dict(date=day,counts=dict(c))for day,c in sorted(dates.items())],providers=sorted({str(r['provider'])for r in rows if r.get('provider')})))
 events.sort(key=lambda r:(r['dates'][0]['date'],r['name'],r['country']))
 return dict(schema=1,generatedAt=generated_at,asOf=today,archive=stats(matches),daily=stats(daily),days=[dict(date=d,**stats(rs))for d,rs in sorted(by_day.items())],events=events,note='Observed canonical archive only; daily excludes supplemental-only fixtures not in this archive. Competition labels are not verified tournament editions or official dates.')
