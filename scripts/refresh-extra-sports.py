"""Independent daily fixture-only extension. No API keys, no odds, no primary data writes."""
import datetime as dt,gzip,json,pathlib,runpy,re,time,urllib.error,urllib.request
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/sports-extra';TZ=ZoneInfo('Asia/Bangkok')
S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
SLUGS={'baseball':'baseball','hockey':'ice-hockey','americanfootball':'american-football','futsal':'futsal','snooker':'snooker','tabletennis':'table-tennis'}
S['extract'].__globals__['SLUG'].update(SLUGS)
ALL=(*SLUGS,'beachvolleyball')
def read(p,default):
 if not p.exists():return default
 return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())
def save(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True);b=json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode();tmp=p.with_suffix('.tmp');tmp.write_bytes(gzip.compress(b,mtime=0) if p.suffix=='.gz' else b);tmp.replace(p)
def normalize(m,league,sport,checked):
 # Reuse the verified existing Scores24 participant/date parser.
 row=S['normalize'](m,league,sport,checked)
 t=dt.datetime.fromisoformat(m['matchDate'].replace('Z','+00:00'))
 if t.tzinfo is None:raise ValueError('No timezone')
 if not all(isinstance(row[k],str) and row[k].strip() for k in ('a','b','competition','id')):raise ValueError('Incomplete identity')
 if not m.get('id'):raise ValueError('No source ID')
 if sport=='tabletennis':
  # Do not guess singles, doubles or team-event format from two participant labels.
  rawtype=str(m.get('type','')).lower()
  row['discipline']=rawtype if rawtype in ('singles','doubles','teams') else ''
 else:row['discipline']='singles' if sport=='snooker' else 'teams'
 # Futsal and American football may end in a draw. Only explicitly finished,
 # tied scores are treated as a draw, never an in-play tie.
 score=row['score'];raw=row['statusDetail']
 if sport in ('futsal','americanfootball','hockey','baseball') and m.get('isFinished') and raw in ('ended','finished','ft') and score[0] is not None and score[0]==score[1] and m.get('winner') not in (1,2):
  row['status']='completed';row['winner']='draw'
 return row
def fetch(sport,day,checked):
 url='https://scores24.live/en/'+SLUGS[sport]+'/'+day
 req=urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0'})
 with urllib.request.urlopen(req,timeout=7) as response:
  raw=response.read(12000001)
 if len(raw)>12000000:raise ValueError('Response size limit')
 groups=S['extract'](raw.decode('utf-8'),sport,day);rows=[];rejected=0
 for g in groups:
  for m in g.get('matches',[]):
   try:rows.append(normalize(m,g['league'],sport,checked))
   except (ValueError,TypeError,KeyError,AttributeError,IndexError):rejected+=1
 return rows,{'provider':'Scores24','date':day,'source':url,'status':'partial' if rejected else 'ok','matches':len(rows),'rejected':rejected}
# A missing value is not a reason to erase previously sourced metadata.
# Do not carry forward volatile status, odds or score from an older observation.
def known(value):
 return isinstance(value,str) and value.strip().casefold() not in ('','-','—','n/a','unknown','ไม่ระบุ','ไม่มีข้อมูล','ยังไม่ยืนยันรายการ')
def exact_identity(prior,row):
 return all(prior.get(k) and prior.get(k)==row.get(k) for k in ('id','provider','date','aId','bId'))
def recover_metadata(prior,row):
 if not exact_identity(prior,row):return row
 # League labels and classifications may legitimately change. Never carry
 # a country or classification across different known competitions.
 if known(prior.get('competition')) and known(row.get('competition')) and prior['competition']!=row['competition']:return row
 # Only recover from a documented observation; retain its original timestamp.
 source=prior.get('source');checked=prior.get('checkedAt')
 if not isinstance(source,str) or not source.startswith('https://') or not checked:return row
 out=dict(row);evidence={}
 old_evidence=prior.get('recoveredMetadata') or {}
 for field in ('competition','country','gender','discipline'):
  if known(out.get(field)) or not known(prior.get(field)):continue
  out[field]=prior[field]
  evidence[field]=old_evidence.get(field) or {'source':source,'checkedAt':checked}
 if evidence:out['recoveredMetadata']=evidence
 return out
def league_identity(row):
 # Country means league country, not nationality or venue. Require both
 # exact provider league identifier and competition label.
 if row.get('provider')!='Scores24' or row.get('sourceConflicts') or not known(row.get('competition')):return None
 keys={ctx.get('leagueSlug') for ctx in row.get('sourceContexts',[]) if ctx.get('provider')=='Scores24' and known(ctx.get('leagueSlug')) and ctx.get('leagueName')==row['competition']}
 return (next(iter(keys)),row['competition']) if len(keys)==1 else None
def recover_league_countries(rows,observations):
 # Reuse independent fixtures from the same league in the current collection.
 # Disagreement blocks recovery. No guessing from team names or countries.
 groups={}
 for row in observations:
  key=league_identity(row)
  if not key or row.get('countryBasis')!='league' or not known(row.get('country')):continue
  if 'country' in (row.get('recoveredMetadata') or {}):continue
  source=row.get('source');stamp=row.get('checkedAt')
  if not isinstance(source,str) or not source.startswith('https://scores24.live/') or not stamp:continue
  try:
   observed=dt.datetime.fromisoformat(stamp)
   if observed.tzinfo is None:continue
  except (ValueError,TypeError):continue
  countries=groups.setdefault(key,{})
  old=countries.get(row['country'])
  if old is None or observed>old[0]:countries[row['country']]=(observed,source,stamp)
 for row in rows:
  if known(row.get('country')):continue
  key=league_identity(row);candidates=groups.get(key,{})
  if len(candidates)!=1:continue
  country,(_,source,stamp)=next(iter(candidates.items()))
  row['country']=country;row['countryBasis']='league'
  row['recoveredMetadata']={**(row.get('recoveredMetadata') or {}),'country':{'source':source,'checkedAt':stamp,'basis':'same_provider_league'}}
 return rows

def column_gaps(rows):
 # Counts refer only to observed fixture rows; zero fixtures is not 100% coverage.
 counts={k:0 for k in ('competition','country','gender','discipline','time','finalScore')}
 eligible={k:0 for k in counts};recovered={k:0 for k in counts}
 for row in rows:
  for key in counts:
   if key=='finalScore':
    # A provider-reported finish without a validated score is still a gap.
    if row.get('status')!='completed' and row.get('statusDetail') not in ('ended','finished','ft'):continue
    valid=row.get('status')=='completed' and not row.get('sourceConflicts') and isinstance(row.get('score'),list) and len(row['score'])==2 and all(v is not None and re.fullmatch(r'[0-9]+',str(v)) for v in row['score'])
   elif key=='time':
    value=row.get('time')
    valid=isinstance(value,str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',value) is not None
   else:valid=known(row.get(key))
   eligible[key]+=1;counts[key]+=not valid
   recovered[key]+=bool(valid and key in (row.get('recoveredMetadata') or {}))
 return {k:{'eligible':eligible[k],'missing':counts[k],'recovered':recovered[k]} for k in counts}

def merge(old,fresh):
 rows={r['id']:r for r in old}
 for r in fresh:
  prior=rows.get(r['id'])
  if prior and not exact_identity(prior,r):
   # A changed ordered identity must not overwrite an existing fixture.
   continue
  if prior and prior['status']=='completed':
   # Never overwrite an established result with a regression or a conflicting score.
   if r['status']!='completed':continue
   if prior['score']!=r['score'] or prior['winner']!=r['winner']:
    rows[r['id']]={**prior,'sourceConflicts':[{'provider':r['provider'],'score':r['score'],'source':r['source']}],'winner':None};continue
  rows[r['id']]=recover_metadata(prior,r) if prior else r
 return sorted(rows.values(),key=lambda r:(r.get('time') or '99:99',r['competition'],r['id']))
def source_day_plan(today):
 # Bangkok dates span two source dates. Prioritize both halves of today
 # before tomorrow and the remaining half of yesterday.
 return [today+dt.timedelta(days=i) for i in (0,-1,1,-2)]
def source_day_status(day,reports,rows):
 required={day.isoformat(),(day-dt.timedelta(days=1)).isoformat()}
 available={r.get('date') for r in reports if r.get('status')=='ok'}
 relevant=[r for r in reports if r.get('date') in required]
 status='ok' if required<=available else 'partial' if rows or any(r.get('status') in ('ok','partial') for r in relevant) else 'unavailable'
 return status,sorted(required-available)

def main():
 now=dt.datetime.now(TZ);checked=now.isoformat();today=now.date();days=[today+dt.timedelta(days=i) for i in (0,1,-1)]
 # Existing primary collector can already have received 403/429. Do not
 # work around an access restriction, or make requests during our backoff.
 primary=read(ROOT/'dist/sports-daily/index.json',{})
 errors=[e for x in primary.get('sports',{}).values() for e in x.get('sources',[]) if e.get('provider')=='Scores24' and e.get('status')=='failed']
 blocked=any(re.search(r'\b(?:403|429)\b',str(e.get('error',''))) for e in errors)
 state=read(OUT/'index.json',{'sports':{}})
 retry=state.get('retryAfter')
 if retry:
  try:
   retry_at=dt.datetime.fromisoformat(retry)
   if retry_at.tzinfo is None:raise ValueError('timezone required')
   blocked=blocked or retry_at>now
  except (ValueError,TypeError):
   # A corrupt persisted retry value must not crash or bypass source backoff.
   blocked=True
   state['retryAfter']=(now+dt.timedelta(hours=1)).isoformat()
 deadline=time.monotonic()+105
 order=list(SLUGS);offset=now.hour%len(order);order=order[offset:]+order[:offset]
 reports={k:[] for k in ALL};fresh={k:[] for k in ALL}
 for d in source_day_plan(today):
  for sport in order:
   if blocked or time.monotonic()>deadline:
    reports[sport].append({'provider':'Scores24','date':d.isoformat(),'status':'failed','error':'source backoff or hourly request time budget'});continue
   try:
    rows,report=fetch(sport,d.isoformat(),checked);fresh[sport].extend(rows);reports[sport].append(report)
   except urllib.error.HTTPError as e:
    reports[sport].append({'provider':'Scores24','date':d.isoformat(),'status':'failed','error':'HTTP '+str(e.code)})
    if e.code in (403,429):
     blocked=True;seconds=3600
     header=e.headers.get('Retry-After','') if e.headers else ''
     if re.fullmatch(r'[0-9]{1,9}',str(header)):seconds=max(seconds,int(header))
     elif header:
      from email.utils import parsedate_to_datetime
      try:
       until=parsedate_to_datetime(header)
       if until.tzinfo is not None:seconds=max(seconds,(until-dt.datetime.now(TZ)).total_seconds())
      except (ValueError,TypeError,OverflowError):pass
     state['retryAfter']=(dt.datetime.now(TZ)+dt.timedelta(seconds=seconds)).isoformat()
   except Exception as e:reports[sport].append({'provider':'Scores24','date':d.isoformat(),'status':'failed','error':type(e).__name__})
 # Exact source-day/slug evidence is mandatory. Beach volleyball is not
 # silently substituted by indoor volleyball; its source remains pending.
 reports['beachvolleyball']=[{'provider':'ยังไม่เชื่อมต่อ','status':'failed','error':'ไม่มีแหล่งข้อมูลรายแมตช์วอลเลย์บอลชายหาดที่ผ่านการตรวจสอบ'}]
 for sport in ALL:
  old=state['sports'].get(sport,{});dates=dict(old.get('dates',{}));reps=reports[sport]
  for d in days:
   key=d.isoformat();path=OUT/sport/(key+'.json.gz')
   oldrows=read(path,{'matches':[]})['matches']
   matches=merge(oldrows,[r for r in fresh[sport] if r['date']==key])
   matches=recover_league_countries(matches,fresh[sport]+oldrows)
   # A Bangkok calendar day can straddle two source days. Only label ok
   # when both requested source dates returned intact evidence.
   status,missing_days=source_day_status(d,reps,matches)
   coverage='Scores24 · เฉพาะคู่ที่ตรวจหลักฐานได้ · ไม่รับรองทุกลีกทั่วโลก' if sport in SLUGS else 'รอแหล่งข้อมูลรายแมตช์วอลเลย์บอลชายหาดที่ยืนยันได้'
   doc={'sport':sport,'date':key,'attemptedAt':checked,'connectionStatus':status,'coverage':coverage,'matches':matches,'errors':[r for r in reps if r.get('status')!='ok'],'sourceReports':reps,'missingSourceDates':missing_days}
   save(path,doc);dates[key]={'matches':len(matches),'attemptedAt':checked,'connectionStatus':status,'columnGaps':column_gaps(matches),'missingSourceDates':missing_days}
  state['sports'][sport]={'dates':dates,'coverage':coverage,'connectionStatus':dates[today.isoformat()]['connectionStatus'],'sources':reps,'lastAttemptAt':checked}
 state['updatedAt']=checked;save(OUT/'index.json',state)
 print('Extra daily sports:',json.dumps({s:state['sports'][s]['dates'][today.isoformat()] for s in ALL},ensure_ascii=False))
if __name__=='__main__':main()
