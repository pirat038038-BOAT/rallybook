"""Publish compact dated BWF snapshots and matched rank changes for the ranking center."""
import bisect,collections,datetime as dt,gzip,json,pathlib,re,runpy,tempfile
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
 if not rows and (out/'index.json').exists():
  # A missing inbox/archive on a runner must not publish empty histories
  # over a previously verified collection of weekly observations.
  try:
   old=json.loads((out/'index.json').read_text(encoding='utf-8'))
   if any(v.get('dates') for v in old['categories'].values()):
    return {'status':'retained_previous','reason':'ranking_archive_empty'}
  except (OSError,ValueError,TypeError,KeyError,AttributeError):
   return {'status':'retained_previous','reason':'ranking_index_unreadable'}
 build(rows,out=out,**kwargs)
 return {'status':'rebuilt'}

def feed_receipt(state,now,today):
 # The runner's approved feed file is temporary. Persist its real clock
 # and outcome so later hourly archive reads do not imply another fetch.
 if not isinstance(state,dict) or state.get('checkedDay')!=today.isoformat():return None
 fingerprint=state.get('feedFingerprint')
 if not isinstance(fingerprint,str) or not re.fullmatch('[a-f0-9]{64}',fingerprint):return None
 try:
  checked=dt.datetime.fromisoformat(state['checkedAt'])
  if (not checked.tzinfo or checked>now or
      checked.astimezone(dt.timezone(dt.timedelta(hours=7))).date()!=today):return None
 except (ValueError,TypeError,KeyError,OverflowError):return None
 if state.get('status') not in ('attempted','staged','unchanged','empty','http_error','retained_previous'):return None
 result={'checkedDay':today.isoformat(),'checkedAt':checked.isoformat(),'status':state['status']}
 for k in ('requestsAttempted','httpStatus','received','validated','deduplicated'):
  if type(state.get(k)) is int and 0<=state[k]<=1000000:result[k]=state[k]
 if state['status'] in ('staged','unchanged'):
  try:day=R['date'](state.get('publishedDate'))
  except (TypeError,ValueError):return None
  if day>today:return None
  result['publishedDate']=day.isoformat()
 return result

def hourly_assets(read_committed,scoped,now,root=ROOT):
 """Project only approved BWF evidence onto the actual recovered boards.

 The independent hourly publisher doesn't run the full sports detail build.
 Use a temporary archive, then submit private history and public projections
 together in its existing guarded commit. Never publish the inbox itself.
 """
 today=now.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
 def read(path):
  return scoped[path] if path in scoped else read_committed(path)
 def optional(path):
  try:return read(path)
  except FileNotFoundError:return None
 changes={};receipt=None
 feed_path='data/badminton-ranking-feed-status.json'
 feed=root/feed_path
 if feed.is_file() and not feed.is_symlink():
  # Keep the attempt fingerprint private so subsequent jobs respect the
  # once-per-Bangkok-day quota. No endpoint or raw response enters Git.
  try:state=json.loads(feed.read_bytes())
  except (OSError,ValueError):state=None
  receipt=feed_receipt(state,now,today)
  if receipt:
   changes[feed_path]=R['row_bytes']({**receipt,'feedFingerprint':state['feedFingerprint']})+b'\n'
 with tempfile.TemporaryDirectory() as directory:
  base=pathlib.Path(directory)
  store=base/'data'/R['STORE'].name
  store.parent.mkdir()
  archives=[store,R['backup_path'](store),R['previous_backup_path'](store)]
  for p in archives:
   raw=optional(p.relative_to(base).as_posix())
   if raw is not None:p.write_bytes(raw)
  observations,health=R['ingest_exports'](today,root/'data/badminton-ranking-inbox',store)
  if receipt:
   health['feed']=receipt
   if health['status']=='not_configured':
    if receipt['status']=='empty':health['status']='partial'
    elif any(r['publishedDate']==receipt.get('publishedDate') for r in observations):health['status']='ok'
    else:health['status']='failed'
  out=base/'dist/badminton-ranking'
  atomic(out/'source-health.json',{'checkedAt':now.isoformat(),**health,
         'categories':R['ranking_health'](observations,today),'source':'https://extranet-api.bwf.sport/'})
  if observations:
   for p in archives:
    if p.exists():changes[p.relative_to(base).as_posix()]=p.read_bytes()
   dates=json.loads(read('dist/sports-daily/index.json'))['sports']['badminton']['dates']
   fixtures=[]
   for day in dates:
    R['date'](day)
    doc=json.loads(gzip.decompress(read('dist/sports-daily/badminton/'+day+'.json.gz')))
    if doc.get('sport')!='badminton' or doc.get('date')!=day:raise ValueError('badminton_board_scope')
    fixtures.extend(r if r.get('date')==day else dict(r,sourceConflicts=True) for r in doc['matches'])
   # Only exact provider keys or authorized native BWF member IDs can
   # attach a rank. No inference from aliases, names or reversed players.
   keys={'|'.join((r.get('provider') or '','badminton',r.get('gender') or '',
                   r.get('discipline') or '',str(r[k]))) for r in fixtures for k in ('aId','bId') if r.get(k)}
   history=optional('dist/sports-detail/badminton/history.json.gz')
   matches=json.loads(gzip.decompress(history))['matches'] if history else []
   keys.update(r[k] for r in matches for k in ('aKey','bKey') if r.get(k))
   canonical={k:k for k in keys}
   index=R['canonical_rank_index'](observations,canonical,today)
   native=R['native_rank_index'](observations,today)
   blocked=set()
   days=R['daily_projection'](fixtures,index,canonical,today,native_index=native,quarantine=blocked)
   for day in dates:
    path='dist/sports-detail/badminton/ranks/'+day+'.json.gz'
    projected=days.get(day,{})
    previous=optional(path)
    if previous:
     existing=json.loads(gzip.decompress(previous))
     projected=R['retain_daily_ranks'](existing,day,projected,native,blocked)
     if projected==existing['matches']:continue
    if projected:
     atomic(base/path,{'sport':'badminton','date':day,'matches':projected},True)
   published=build(observations,out,today,matches,canonical)
   old=optional('dist/badminton-ranking/index.json')
   if old:
    for d,cat in json.loads(old)['categories'].items():
     counts={r['date']:r['count'] for r in published['categories'][d]['dates']}
     if any(counts.get(r['date'],0)<r['count'] for r in cat['dates']):
      raise ValueError('ranking_history_would_shrink')
  changes.update({p.relative_to(base).as_posix():p.read_bytes() for p in (base/'dist').rglob('*') if p.is_file()})
 return changes

if __name__=='__main__':
 print(json.dumps(build(R['read']()),ensure_ascii=False))
