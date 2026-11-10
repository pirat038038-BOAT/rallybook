"""Import public set statistics incrementally. Preserve records on fetch failures.
Sources: official WTA match feeds and TennisTemple's public match statistics.
No inference of serve statistics from the final score. lxml is required.
"""
import concurrent.futures, datetime as dt, hashlib, json, os, pathlib, re, subprocess, sys, unicodedata
from zoneinfo import ZoneInfo
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=ROOT/'data/set-details';CACHE=pathlib.Path('/tmp/rally-set-details');CACHE.mkdir(exist_ok=True)
def norm(s):return ' '.join(sorted(re.findall('[a-z0-9]+',unicodedata.normalize('NFD',re.sub(r'\([^)]*\)','',s or '')).encode('ascii','ignore').decode().lower())))
def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def declarations(p):return {k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',p.read_text())}
def fetch(url):
 p=CACHE/(dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()+'-'+hashlib.sha256(url.encode()).hexdigest()+'.txt')
 if p.exists():return p.read_text()
 result=subprocess.run(['curl','-fLsS','--retry','1','--max-time','25',url],capture_output=True,check=True)
 body=result.stdout.decode();p.write_text(body);return body
def atom(s):
 s=s.strip();m=re.fullmatch(r'(\d+)\s*/\s*(\d+)',s)
 if m:return {'n':int(m[1]),'d':int(m[2])}
 if re.fullmatch(r'\d+(?:\.\d+)?%',s):return {'pct':float(s[:-1])}
 if re.fullmatch(r'\d+',s):return {'n':int(s)}
 return None
TT={'Aces':'aces','Double faults':'df','1st serve %':'firstIn','1st serve points won':'firstWon','2nd serve points won':'secondWon','Break points won':'bpWon','Winners':'winners','Unforced errors':'ue','Points won':'pointsWon','Match points':'matchPoints','Love games':'loveGames'}
def tt_record(url):
 doc=html.fromstring(fetch(url));schemas=[]
 for s in doc.xpath('//script[@type="application/ld+json"]/text()'):
  try:schemas.extend(json.loads(s).get('@graph',[]))
  except (ValueError,AttributeError):continue
 event=next((s for s in schemas if s.get('@type')=='SportsEvent' and '/schema/match/' in s.get('@id','')),None)
 if not event or len(event.get('competitor',[]))!=2:raise ValueError('Missing verified match participants')
 date=dt.datetime.fromisoformat(event['startDate']).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()
 score=[]
 for side in ['p1','p2']:
  cells=doc.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," player ") and contains(concat(" ",normalize-space(@class)," ")," '+side+' ")]/div[contains(concat(" ",normalize-space(@class)," ")," set ") and not(contains(concat(" ",normalize-space(@class)," ")," null "))]')
  score.append([int(re.sub(r'\D','',c.text or '') or '0') for c in cells])
 periods={}
 for block in doc.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," match2-stats-rows ")][@data-set]'):
  metrics={}
  for row in block.xpath('./div[contains(@class,"match2-stats-row")]'):
   labels=row.xpath('.//*[contains(@class,"match2-stats-label")]/text()');label=TT.get(labels[0].strip() if labels else '')
   if not label:continue
   values=[]
   for side in ['p1','p2']:
    cells=row.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," match2-stats-val-'+side+' ")]');values.append(atom(cells[0].text_content()) if cells else None)
   if any(v is not None for v in values):metrics[label]=values
  if metrics:periods[block.get('data-set')]=metrics
 genders=[s.get('gender','') for s in schemas if s.get('@type')=='Person'];gender='women' if any(g.endswith('/Female') for g in genders) else 'men' if any(g.endswith('/Male') for g in genders) else None
 record={'id':'tt-'+re.search(r'/(\d+)/stats',url)[1],'gender':gender,'names':[p['name'] for p in event['competitor']],'date':date,'score':list(map(list,zip(*score))) if len(score[0])==len(score[1]) else [],'periods':periods,'source':url,'provider':'TennisTemple'}
 teams=[];countries=[]
 for side in ['p1','p2']:
  rows=doc.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," player ") and contains(concat(" ",normalize-space(@class)," ")," '+side+' ")]')
  if not rows:break
  names=rows[0].xpath('.//div[contains(concat(" ",normalize-space(@class)," ")," name ") and contains(concat(" ",normalize-space(@class)," ")," doubles ")]//img[@alt]/@alt')
  teams.append(names)
  flags=rows[0].xpath('.//div[contains(concat(" ",normalize-space(@class)," ")," double ")]//span[contains(@class,"tt-flag")]/@class');countries.append(([flag.split()[-1].upper() for flag in flags]+[None,None])[:2])
 if len(teams)==2 and all(len(team)==2 for team in teams):record.update(discipline='doubles',memberNames=teams,memberCountries=countries,names=[' / '.join(team) for team in teams])
 return record

def wta_record(match,stats):
 def n(row,key):
  v=row.get(key);return v if isinstance(v,(int,float)) and v>=0 else None
 periods={}
 for row in stats:
  if sum(row.get('totservplayed'+s) or 0 for s in 'ab')<=0:continue
  metrics={}
  for metric,field in [('aces','aces'),('df','dblflt'),('pointsWon','totptswon')]:metrics[metric]=[{'n':n(row,field+s)} if n(row,field+s) is not None else None for s in 'ab']
  for metric,win,total in [('firstIn','ptsplayed1stserv','totservplayed'),('firstWon','ptswon1stserv','ptsplayed1stserv'),('serviceWon','ptstotwonserv','totservplayed'),('bpWon','breakptsconv','breakptsplayed')]:metrics[metric]=[{'n':n(row,win+s),'d':n(row,total+s)} if n(row,win+s) is not None and n(row,total+s) is not None else None for s in 'ab']
  metrics['secondWon']=[];metrics['firstReturn']=[];metrics['secondReturn']=[];metrics['returnWon']=[];metrics['bpSaved']=[];metrics['serviceGamesWon']=[];metrics['returnGamesWon']=[]
  for side,opp in [('a','b'),('b','a')]:
   values=[n(row,k+side) for k in ['ptstotwonserv','ptswon1stserv','totservplayed','ptsplayed1stserv']]
   metrics['secondWon'].append({'n':values[0]-values[1],'d':values[2]-values[3]} if all(v is not None for v in values) else None)
   for metric,field,total in [('firstReturn','ptswon1stserv','ptsplayed1stserv'),('returnWon','ptstotwonserv','totservplayed'),('bpSaved','breakptsconv','breakptsplayed')]:
    w,t=n(row,field+opp),n(row,total+opp);metrics[metric].append({'n':t-w,'d':t} if w is not None and t is not None and t>=w else None)
   values=[n(row,k+opp) for k in ['ptstotwonserv','ptswon1stserv','totservplayed','ptsplayed1stserv']]
   metrics['secondReturn'].append({'n':values[2]-values[3]-values[0]+values[1],'d':values[2]-values[3]} if all(v is not None for v in values) else None)
   games,broken,breaks=n(row,'servgamesplayed'+side),n(row,'breakptsconv'+opp),n(row,'breakptsconv'+side)
   metrics['serviceGamesWon'].append({'n':games-broken} if games is not None and broken is not None and games>=broken else None)
   metrics['returnGamesWon'].append({'n':breaks} if breaks is not None else None)
  periods[str(row['setnum'])]={k:v for k,v in metrics.items() if any(x is not None for x in v)}
 names=[(match['PlayerNameFirst'+s]+' '+match['PlayerNameLast'+s]).strip() for s in 'AB'];scores=[]
 for i in range(1,6):
  a,b=match.get(f'ScoreSet{i}A'),match.get(f'ScoreSet{i}B')
  if str(a).isdigit() and str(b).isdigit():scores.append([int(a),int(b)])
 record={'sourceMatchUpdatedAt':match.get('LastUpdated'),'id':f'wta-{match["EventYear"]}-{match["EventID"]}-{match["MatchID"]}','gender':'women','names':names,'ids':[int(match['PlayerIDA']),int(match['PlayerIDB'])],'date':dt.datetime.fromisoformat(match['MatchTimeStamp']).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat(),'score':scores,'periods':periods,'source':f'https://api.wtatennis.com/tennis/tournaments/{match["EventID"]}/{match["EventYear"]}/matches/{match["MatchID"]}/stats','provider':'WTA Official'}
 if match.get('DrawMatchType')=='D':
  record['discipline']='doubles';record['memberCountries']=[[match.get('PlayerCountry'+side),match.get('PlayerCountry'+side+'2')] for side in 'AB'];record['memberIds']=[[int(match['PlayerID'+side]),int(match['PlayerID'+side+'2'])] for side in 'AB'];record['memberNames']=[[(match['PlayerNameFirst'+side]+ ' '+match['PlayerNameLast'+side]).strip(),(match['PlayerNameFirst'+side+'2']+' '+match['PlayerNameLast'+side+'2']).strip()] for side in 'AB'];record['names']=[' / '.join(team) for team in record['memberNames']];record.pop('ids',None)
  if str(match.get('ScoreSys'))=='9' and len(record['score'])==3 and sorted(record['score'][-1])==[0,1] and str(match.get('ScoreTbSet3','')).isdigit():
   low=int(match['ScoreTbSet3']);high=max(10,low+2);record['score'][-1]=[high if v==1 else low for v in record['score'][-1]];record['scoreNormalization']='WTA ScoreSys=9: explicit deciding match-tiebreak points'
 return record

def enrich_match_points(record):
 # Match points saved = opponent opportunities minus opponent conversions.
 # Require a completed regulation score and a reported closing opportunity.
 periods=record.get('periods',{});score=record.get('score',[])
 def finished(pair):
  a,b=pair;return (max(a,b)>=6 and abs(a-b)>=2) or (max(a,b)==7 and min(a,b)==6)
 if not score or not all(finished(pair) for pair in score):return record
 wins=[sum(pair[s]>pair[1-s] for pair in score) for s in (0,1)]
 winner=0 if wins[0]>wins[1] else 1
 if wins[winner] not in (2,3) or score[-1][winner]<=score[-1][1-winner]:return record
 total=periods.get('0',{}).get('matchPoints')
 if not total or len(total)!=2 or not all(isinstance(v,dict) and isinstance(v.get('n'),int) for v in total) or total[winner]['n']<1:return record
 # Missing set opportunities are zero only when reported sets exhaust the total.
 for side in (0,1):
  known=[periods.get(str(i),{}).get('matchPoints',[None,None])[side] for i in range(1,len(score)+1)]
  if sum(v['n'] for v in known if v is not None)==total[side]['n']:
   for i,v in enumerate(known,1):
    if v is None and str(i) in periods:periods[str(i)].setdefault('matchPoints',[None,None])[side]={'n':0}
 for period,metrics in periods.items():
  pair=metrics.get('matchPoints')
  if not pair or len(pair)!=2:continue
  saved=[]
  for side in (0,1):
   opp=1-side;converted=int(opp==winner and (period=='0' or int(period)==len(score)))
   n=pair[opp].get('n') if isinstance(pair[opp],dict) else None
   saved.append({'n':n-converted} if isinstance(n,int) and n>=converted else None)
  if any(v is not None for v in saved):metrics['matchPointsSaved']=saved
 record.setdefault('derivedMetrics',{})['matchPointsSaved']='Opponent match-point opportunities minus converted closing match point; completed score only'
 return record

def refresh(limit=50,requested=None):
 OUT.mkdir(exist_ok=True);(OUT/'matches').mkdir(exist_ok=True);path=OUT/'index.json';index=json.loads(path.read_text()) if path.exists() else {'matches':{},'profiles':{},'queue':[]};today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
 rosters={'women':declarations(D/'players.js')['players'],'men':declarations(D/'male-data.js')['malePlayers']};plans=requested or []
 if not plans:
  for g in ['women','men']:
   candidates=[p for p in rosters[g] if f'{g}:{p["id"]}' not in index['profiles'] or (index['profiles'][f'{g}:{p["id"]}'].get('date','')<today and ((p.get('rank') or 99999)<=50 or index['profiles'][f'{g}:{p["id"]}'].get('error')))]
   plans.extend((g,p['id']) for p in candidates[:2])
 jobs=[];errors=[]
 for g,pid in plans:
  p=next((p for p in rosters[g] if p['id']==pid),None)
  if not p:continue
  try:
   slug='-'.join(re.findall('[a-z0-9]+',unicodedata.normalize('NFD',p['name']).encode('ascii','ignore').decode().lower()));url='https://en.tennistemple.com/player/'+slug+'/results';doc=html.fromstring(fetch(url))
   title=doc.xpath('//title/text()');name=(title[0].split('•')[0].strip() if title else '')
   if norm(name)!=norm(p['name']) and not norm(name).startswith(norm(p['name'])):raise ValueError('Player profile identity mismatch')
   links=list(dict.fromkeys('https://en.tennistemple.com'+a.get('href').rstrip('/')+'/stats' for a in doc.xpath('//a[contains(concat(" ",normalize-space(@class)," ")," player2-result ") and contains(@href,"/match/")]')))
   index['queue'].extend(u for u in links if u not in index['queue']);index['profiles'][f'{g}:{pid}']={'date':today,'name':p['name'],'links':len(links)}
  except Exception as e:
   errors.append(str(e));index['profiles'][f'{g}:{pid}']={'date':today,'name':p['name'],'error':str(e)[:160]};print('SET STATS profile unavailable',g,pid,str(e)[:100],flush=True)
  if g=='women':
   # Use official IDs and tournament editions, then verify exact participants.
   bucket=json.loads((D/'matches'/(str(p['bucket'])+'.json')).read_text()).get(str(pid),{})
   for r in bucket.get('rows',[]):
    m=re.fullmatch(r'(20\d\d)-\d\d-\d\d_(\d+)',r[13])
    if m and r[10]:jobs.append((m[1],m[2],str(pid),str(r[10])))
 stored=0
 def save(record):
  nonlocal stored
  enrich_match_points(record)
  for period,metrics in record['periods'].items():
   for metric,pair in list(metrics.items()):
    clean=[]
    for value in pair:
     valid=value is not None and all(isinstance(n,(int,float)) and n>=0 for n in value.values())
     if valid and 'd' in value:valid=value.get('n',0)<=value['d']
     if valid and 'pct' in value:valid=value['pct']<=100
     clean.append(value if valid else None)
    if any(v is not None for v in clean):metrics[metric]=clean
    else:metrics.pop(metric)
  record['periods']={k:v for k,v in record['periods'].items() if v}
  if not record['periods']:return
  record['updatedAt']=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat();file=OUT/'matches'/(record['id']+'.json');temp=file.with_name(file.name+'.tmp');temp.write_text(encode(record));os.replace(temp,file);index['matches'][record['id']]={k:v for k,v in record.items() if k!='periods'};stored+=1
 # Enrich all cached matches, including records imported before this metric existed.
 for existing in (OUT/'matches').glob('*.json'):
  record=json.loads(existing.read_text());before=encode(record);enrich_match_points(record)
  if encode(record)!=before:save(record)
 stored=0
 # Shared tournament feeds avoid one lookup per history row.
 tournaments={}
 index.setdefault('wtaQueue',[])
 for job in jobs:
  if list(job) not in index['wtaQueue']:index['wtaQueue'].append(list(job))
 for year,event,pid,opp in index['wtaQueue'][:]:
  if stored>=max(1,limit//2):break
  try:
   key=(year,event)
   if key not in tournaments:tournaments[key]=json.loads(fetch(f'https://api.wtatennis.com/tennis/tournaments/{event}/{year}/matches'))['matches']
   for match in tournaments[key]:
    if {match.get('PlayerIDA'),match.get('PlayerIDB')}!={pid,opp}:continue
    mid=f'wta-{year}-{event}-{match["MatchID"]}'
    if mid in index['matches']:continue
    stats=json.loads(fetch(f'https://api.wtatennis.com/tennis/tournaments/{event}/{year}/matches/{match["MatchID"]}/stats'))
    if isinstance(stats,list):save(wta_record(match,stats))
   index['wtaQueue'].remove([year,event,pid,opp])
  except Exception as e:errors.append(str(e))
 index['queue']=[u for u in index['queue'] if 'tt-'+re.search(r'/(\d+)/stats',u)[1] not in index['matches']]
 pending=index['queue'][:max(0,limit-stored)]
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  futures={pool.submit(tt_record,u):u for u in pending}
  for job in concurrent.futures.as_completed(futures):
   u=futures[job]
   try:
    record=job.result();save(record)
    if u in index['queue']:index['queue'].remove(u)
   except Exception as e:errors.append(str(e))
 index['asOf']=today;index['updatedAt']=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat();index['lastRun']={'stored':stored,'errors':len(errors),'pending':len(index['queue'])};temp=path.with_name('index.json.tmp');temp.write_text(encode(index));os.replace(temp,path)
 print('Set detail import:',encode({'matches':len(index['matches']),**index['lastRun']}),flush=True);return index
def backfill_match_points():
 path=OUT/'index.json';index=json.loads(path.read_text());changed=0;covered=0
 for file in (OUT/'matches').glob('*.json'):
  record=json.loads(file.read_text());before=encode(record);enrich_match_points(record)
  if 'matchPointsSaved' in record.get('periods',{}).get('0',{}):covered+=1
  if encode(record)!=before or record.get('derivedMetrics',{}).get('matchPointsSaved'):
   record['updatedAt']=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat();temp=file.with_name(file.name+'.tmp');temp.write_text(encode(record));os.replace(temp,file);index['matches'][record['id']]={k:v for k,v in record.items() if k!='periods'};changed+=1
 index['updatedAt']=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat();index['matchPointsCoverage']={'records':covered,'totalRecords':len(index['matches']),'method':'verified opponent opportunities minus closing conversion'}
 temp=path.with_name(path.name+'.tmp');temp.write_text(encode(index));os.replace(temp,path)
 print(encode({'updated':changed,**index['matchPointsCoverage']}),flush=True)

if __name__=='__main__':
 args=sys.argv[1:]
 if '--backfill-match-points' in args:backfill_match_points();sys.exit(0)
 limit=int(args[args.index('--limit')+1]) if '--limit' in args else 50;people=[(s.split(':')[0],int(s.split(':')[1])) for s in args[args.index('--players')+1].split(',')] if '--players' in args else None;refresh(limit,people)
