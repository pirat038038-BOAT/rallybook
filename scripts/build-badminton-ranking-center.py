"""Publish compact dated BWF snapshots and matched rank changes for the ranking center."""
import bisect,collections,datetime as dt,gzip,json,pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/badminton-ranking.py'))
OUT=ROOT/'dist/badminton-ranking'

def monday(day):
 return day-dt.timedelta(days=day.weekday())

def atomic(path,doc,compressed=False):
 path.parent.mkdir(parents=True,exist_ok=True)
 raw=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()
 tmp=path.with_suffix('.tmp');tmp.write_bytes(gzip.compress(raw,mtime=0)if compressed else raw);tmp.replace(path)
def archive_index(matches,now):
 # Count distinct canonical confirmed matches only; never use a name match.
 Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
 seen=collections.Counter(m.get('id') for m in matches if isinstance(m,dict))
 groups=collections.defaultdict(list)
 for m in matches:
  if not isinstance(m,dict) or not m.get('id') or seen[m['id']]!=1 or m.get('sourceConflicts') or m.get('supplemental') or m.get('status')!='completed' or type(m.get('winner')) is not int or m['winner'] not in (1,2):continue
  d=R['match_discipline'](m);a,b=m.get('aKey'),m.get('bKey')
  if not d or not all(isinstance(k,str) and k for k in (a,b)) or a==b:continue
  try:day=R['date'](m['date'])
  except (KeyError,TypeError,ValueError):continue
  start=Q['timestamp'](m.get('start'))
  if not start or start>now or day!=start.astimezone(dt.timezone(dt.timedelta(hours=7))).date():continue
  priced=Q['selected_quote_state'](m,now) in ('fresh','stale')
  ranks=m.get('bwfRanks')
  for i,key in enumerate((a,b)):
   opponent=ranks[1-i] if isinstance(ranks,list) and len(ranks)==2 else None
   rank=None
   if isinstance(opponent,dict) and type(opponent.get('rank')) is int and opponent['rank']>0:
    try:
     age=(day-R['date'](opponent['publishedDate'])).days
     if 1<=age<=14:rank=opponent['rank']
    except (KeyError,TypeError,ValueError):pass
   groups[(d,key,day.year)].append((day.isoformat(),int(m['winner']==i+1),int(priced),rank or 0,int(rank is not None)))
 index={}
 for key,items in groups.items():
  dates=[];totals=[(0,0,0,0)]
  for day,w,p,rank,n in sorted(items):
   dates.append(day);totals.append(tuple(x+y for x,y in zip(totals[-1],(w,p,rank,n))))
  index[key]=(dates,totals)
 return index
def archive_stats(index,canonical,row,day):
 # The selected publication defines a match-date cutoff, not the date on
 # which the historical result was first collected. Unbound identities
 # and missing observations stay unknown, not zero career matches.
 key=row.get('participantKey')
 root=canonical.get(key) if key else None
 if not root:return None
 dates,totals=index.get((row['discipline'],root,int(day[:4])),([],[(0,0,0,0)]))
 n=bisect.bisect_left(dates,day)
 if not n:return None
 w,p,rank_sum,rank_count=totals[n]
 return {'matches':n,'wins':w,'losses':n-w,'winPct':round(100*w/n,1),'pricedMatches':p,'opponentRankAvg':round(rank_sum/rank_count,1) if rank_count else None,'opponentRankSamples':rank_count}
def build(rows,out=OUT,today=None,matches=(),canonical=None):
 today=today or dt.date.today()
 canonical=canonical or {}
 archive=archive_index(matches,dt.datetime.now(dt.timezone.utc)) if matches else {}
 groups={d:{}for d in sorted(R['DISCIPLINES'])}
 observations=[r for r in R['combine'](rows) if R['date'](r['publishedDate'])<=today]
 # Distinct BWF IDs collapsing to one canonical identity are not
 # independent archive participants. Use the same conflict quarantine
 # as the fixture rank projection, even across older publications.
 verified=R['canonical_rank_index'](observations,canonical,today)
 for r in observations:groups[r['discipline']].setdefault(r['publishedDate'],{})[r['bwfId']]=r
 index={'schema':1,'categories':{}}
 for d,snaps in groups.items():
  days=sorted(snaps)
  history={}
  for day in days:
   for ident,r in snaps[day].items():history.setdefault(ident,[]).append([day,r['rank'],r['points']])
  atomic(out/d/'history.json.gz',{'schema':1,'discipline':d,'dates':days,'participants':history},True)
  index['categories'][d]={'dates':[{'date':day,'count':len(snaps[day]),'top200':len({r['rank'] for r in snaps[day].values() if 1<=r['rank']<=200})}for day in reversed(days)],'latest':days[-1]if days else None,'participants':len(history),'observations':sum(len(v)for v in history.values())}
  for i,day in enumerate(days):
   date=R['date'](day)
   def reference(min_age,max_age):
    candidates=[p for p in days[:i]if min_age<=(date-R['date'](p)).days<=max_age]
    return candidates[-1]if candidates else None
   # Weekly movement needs a real prior-week observation. A 1-day
   # correction or 14-day gap is not the previous week's ranking.
   previous=reference(1,14)
   last_week=monday(date)-dt.timedelta(days=7)
   week=next((p for p in reversed(days[max(0,i-8):i]) if
              6<=(date-R['date'](p)).days<=8 and monday(R['date'](p))==last_week),None)
   month=reference(28,42)
   rows_out=[]
   for ident,r in sorted(snaps[day].items(),key=lambda kv:(kv[1]['rank'],kv[0])):
    row={k:r[k]for k in ('bwfId','rank','points','source','name','country')}
    key=r.get('participantKey');root=canonical.get(key)
    allowed=verified.get((d,root),[])
    row['archiveStats']=archive_stats(archive,canonical,r,day) if root and any(v['bwfId']==ident for v in allowed) else None
    for label,ref in [('week',week),('month',month),('previous',previous)]:
     prior=snaps[ref].get(ident)if ref else None
     row[label+'Change']=prior['rank']-r['rank']if prior else None
     row[label+'Points']=r['points']-prior['points']if prior else None
    rows_out.append(row)
   atomic(out/d/(day+'.json.gz'),{'schema':1,'discipline':d,'date':day,'previousDate':previous,'weeklyDate':week,'monthlyDate':month,'rows':rows_out},True)
 atomic(out/'index.json',index)
 return index
def publish_refresh(rows,source_health,out=OUT,**kwargs):
 # A corrupt/unreadable archive is not an empty ranking publication.
 # Keep the last published center files; source-health is written separately
 # by the refresh caller. New fixture rank projections still fail closed.
 if source_health.get('storedObservations') is None:
  return {'status':'retained_previous','reason':'ranking_archive_unreadable'}
 build(rows,out=out,**kwargs)
 return {'status':'rebuilt'}
if __name__=='__main__':
 print(json.dumps(build(R['read']()),ensure_ascii=False))
