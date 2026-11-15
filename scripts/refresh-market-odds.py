"""Refresh verified per-bookmaker prices; retain last good quotes on provider errors."""
import concurrent.futures,datetime as dt,gzip,json,pathlib,runpy,sys,urllib.request,time
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'markets';CACHE=pathlib.Path('/tmp/rally-market-cache');CACHE.mkdir(exist_ok=True);M=runpy.run_path(str(ROOT/'scripts/market-parser.py'))
def read(path):return json.loads(gzip.decompress(path.read_bytes()))
def save(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True);b=json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode();tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(gzip.compress(b,mtime=0) if path.suffix=='.gz' else b);tmp.replace(path)
def refresh(all_matches=False):
 now=dt.datetime.now(ZoneInfo('Asia/Bangkok'));today=now.date();jobs={};seeds={};index_path=OUT/'index.json';index=json.loads(index_path.read_text()) if index_path.exists() else {'matches':{}};prior=index.get('matches',{});errors=[]
 for f in sorted((D/'daily/dates').glob('*.gz'),reverse=True):
  day=dt.date.fromisoformat(f.name[:10]);in_window=today-dt.timedelta(days=1)<=day<=today+dt.timedelta(days=3)
  if not in_window and len(seeds)==5:continue
  doc=read(f)
  for r in doc['matches']:
   if not any(isinstance(p,(int,float)) and p>1 for p in r[8]):continue
   category=(r[15] if len(r)>15 else doc['events'][r[2]].get('gender'))+'-'+r[10];entry={'row':r,'day':doc['date'],'players':[doc['players'][k] for k in r[3:5]],'category':category}
   if category not in seeds and day<=today:seeds[category]=entry
   if in_window:jobs[r[0]]=entry
 for entry in seeds.values():jobs.setdefault(entry['row'][0],entry)
 candidates=[]
 for mid,j in jobs.items():
  old=prior.get(mid);terminal=j['row'][5] in ['completed','retired','walkover','cancelled'];path=OUT/'matches'/(mid+'.json.gz')
  if not all_matches and old and path.exists() and terminal and old.get('quotes',0)>0:continue
  candidates.append((mid,j))
 candidates.sort(key=lambda x:(prior.get(x[0],{}).get('checkedAt',''),x[1]['day'],x[0]));candidates=candidates if all_matches else candidates[:240]
 def fetch(item):
  mid,j=item;url='https://www.tennisexplorer.com/match-detail/?id='+mid.removeprefix('te-');cache=CACHE/(mid+'.html')
  try:
   if not cache.exists() or time.time()-cache.stat().st_mtime>1800:
    body=urllib.request.urlopen(urllib.request.Request(url,headers={'Cache-Control':'no-cache'}),timeout=15).read();cache.write_bytes(body)
   else:body=cache.read_bytes()
   checked=dt.datetime.fromtimestamp(cache.stat().st_mtime,ZoneInfo('Asia/Bangkok')).isoformat();result=M['parse'](body,j['players'],mid,checked);result.update(day=j['day'],discipline=j['row'][10],category=j['category'],status=j['row'][5]);save(OUT/'matches'/(mid+'.json.gz'),result);return mid,{'day':j['day'],'category':j['category'],'checkedAt':checked,'quotes':sum(len(group['bookmakers']) for groups in result['markets'].values() for group in groups),'markets':{k:len(v) for k,v in result['markets'].items()}},None
  except Exception as e:return mid,None,{'id':mid,'source':url,'error':str(e)}
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  for i,(mid,result,error) in enumerate(pool.map(fetch,candidates),1):
   if result:prior[mid]=result
   if error:errors.append(error)
   if i%50==0:print('Market matches checked',i,'/',len(candidates),flush=True)
 index={'lastAttemptAt':now.isoformat(),'finishedAt':dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat(),'matches':prior,'checkedMatches':len(candidates),'errors':errors,'supported':['moneyline','totals','handicap','correctScore','oddEven'],'oddEvenStatus':'No verified source offers found; never synthesize prices','oddsPortalStatus':'Public tennis landing page reachable; match quote feed not yet verified'};save(index_path,index);print(json.dumps({'checked':len(candidates),'retained':len(prior),'errors':len(errors),'quotes':sum(m.get('quotes',0) for m in prior.values())}),flush=True);return index
if __name__=='__main__':refresh('--all' in sys.argv)
