"""All retained singles players and complete dated weekly ranking changes."""
import collections,datetime as dt,gzip,hashlib,json,pathlib,re
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'singles-data'
def canon(u):return str(u or '').split('?')[0].rstrip('/')+'/'
def identity(u):return hashlib.sha256(canon(u).encode()).hexdigest()[:20]
def declarations(p):return {k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',p.read_text())}
def save(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);body=json.dumps(v,ensure_ascii=False,separators=(',',':')).encode();tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_bytes(gzip.compress(body,mtime=0) if p.suffix=='.gz' else body);tmp.replace(p)
def movement(current,previous,has_previous):
 if not has_previous:return {'kind':'unknown','delta':None,'previousRank':None}
 if current and previous:return {'kind':'same' if current==previous else 'up' if current<previous else 'down','delta':previous-current,'previousRank':previous}
 return {'kind':'new' if current else 'out' if previous else 'absent','delta':None,'previousRank':previous}
def build():
 now=dt.datetime.now(ZoneInfo('Asia/Bangkok'));today=now.date();year='2026';catalog=json.loads((ROOT/'data/profile-catalog.json').read_text())['players'];physical=json.loads((D/'physical-profiles.js').read_text().split('=',1)[1].rstrip(';\n'))['profiles'];portraits=json.loads((D/'cached-portraits.js').read_text().split('=',1)[1].rstrip(';\n'));photos=json.loads((D/'doubles-data/portraits.json').read_text())['players'];careers=json.loads(gzip.decompress((D/'careers/index.json.gz').read_bytes()));stats_cache={};career_cache={};summary={};links={}
 for gender,file,key in [('men','male-data.js','malePlayers'),('women','players.js','players')]:
  obj=declarations(D/file);snapshots=[]
  for sy,suffix in [('2026',''),('2025','25')]:links[gender+'-'+sy]={str(p['id']):{'url':canon(p.get('explorerUrl') or p.get('profileUrl')),'name':p['name'],'gender':gender} for p in obj[key+suffix]}
  for f in (D/'daily/rankings').glob('*-'+gender+'-singles.json.gz'):
   data=json.loads(gzip.decompress(f.read_bytes()))
   if data.get('complete') and data['date']<=today.isoformat():snapshots.append(data)
  if not snapshots:raise ValueError('No complete singles publication '+gender)
  current=max(snapshots,key=lambda s:s['date']);previous_day=(dt.date.fromisoformat(current['date'])-dt.timedelta(days=7)).isoformat();previous=next((s for s in snapshots if s['date']==previous_day),None);ranked={canon(u):p for u,p in current['players'].items()};prior={canon(u):p for u,p in (previous or {}).get('players',{}).items()};pool={};ids=set()
  for p in obj[key]+obj[key+'25']:
   if p['id'] in ids:continue
   ids.add(p['id']);url=canon(p.get('explorerUrl') or p.get('profileUrl'));pool.setdefault(url,{'native':p,'url':url})
  for url in ranked:pool.setdefault(url,{'native':None,'url':url})
  official_photos={}
  for photo_file in ['womens-portraits.js' if gender=='women' else 'mens-portraits.js','extra-portraits.js','archived-portraits.js']:
   raw=(D/photo_file).read_text();match=re.search(r'window\.\w+\s*=\s*(\{[\s\S]*\});',raw)
   if match:
    try:
     mapped=json.loads(match[1]);mapped=mapped.get(gender,mapped)
     for pid,path in mapped.items():
      if isinstance(path,str) and not path.startswith('http') and (D/path).is_file():official_photos[str(pid)]=path
    except ValueError:pass
  additional=json.loads(gzip.decompress((D/'player-portraits.json.gz').read_bytes())) if (D/'player-portraits.json.gz').exists() else {}
  records=[]
  for url,item in pool.items():
   native=item['native'];r=ranked.get(url);old=prior.get(url);bio=catalog.get(url,{});pid=identity(url);fields=physical.get(url,{});record={'id':pid,'url':url,'name':native['name'] if native else bio.get('name') or r['name'],'country':(native or {}).get('country') or bio.get('country') or (r or {}).get('country'),'birthDate':(native or {}).get('birthDate') or bio.get('birthDate'),'rank':r['rank'] if r else None,'points':r.get('points') if r else None,'movement':movement(r['rank'] if r else None,old['rank'] if old else None,previous is not None),'heightCm':fields.get('heightCm'),'weightKg':fields.get('weightKg'),'hand':fields.get('hand'),'stats':None,'nativeId':native['id'] if native else None,'historyYear':year,'photo':None}
   if record['birthDate']:
    b=dt.date.fromisoformat(record['birthDate']);record['age']=today.year-b.year-((today.month,today.day)<(b.month,b.day))
   else:record['age']=None
   photo=(official_photos.get(str(native['id'])) or portraits.get(gender,{}).get(str(native['id']))) if native else None;photo=photo or additional.get(url,{}).get('path') or photos.get(url,{}).get('path')
   if photo and not photo.startswith('http') and (D/photo).is_file():record['photo']=photo
   if native:
    path=D/('matches' if gender=='women' else 'men/2026/matches')/(str(native['bucket'])+'.json')
    if path not in stats_cache:stats_cache[path]=json.loads(path.read_text())
    data=stats_cache[path].get(str(native['id']))
    if data:
     rows=data.get('rows',[]);finished=[x for x in rows if x[9] not in ['V','W/O'] and x[7] in [0,1] and re.search(r'\d+-\d+',str(x[8]))];ranks=[x[6] for x in finished if isinstance(x[6],(int,float)) and x[6]>0];wins=sum(x[7]==1 for x in finished)
     def price(o):
      if not isinstance(o,dict):return False
      pair=lambda q:isinstance(q.get('player'),(float,int)) and q['player']>1 and isinstance(q.get('opponent'),(float,int)) and q['opponent']>1
      if pair(o) and (o.get('source'),o.get('kind')) in [('minmaxxxer','best_closing'),('tennisexplorer','source_display')]:return True
      paired=o.get('paired')
      return isinstance(paired,dict) and pair(paired) and bool(re.fullmatch(r'https://www\.tennisexplorer\.com/match-detail/\?id=\d+',paired.get('url','')))
     record['stats']={'played':len(finished),'wins':wins,'losses':len(finished)-wins,'winRate':round(wins/len(finished)*100,1) if finished else None,'averageOpponentRank':round(sum(ranks)/len(ranks),1) if ranks else None,'rankedOpponentMatches':len(ranks),'pricedMatches':sum(price(x[20]) for x in finished if len(x)>20)}
   if record['stats'] is None and pid in careers['players'] and year in careers['players'][pid]['years']:
    prefix=pid[:2]
    if prefix not in career_cache:career_cache[prefix]=json.loads(gzip.decompress((D/'careers'/year/(prefix+'.json.gz')).read_bytes()))
    groups=[g for g in career_cache[prefix].get(pid,[]) if g['discipline']=='singles'];played=sum(g['finished'] for g in groups);wins=sum(g['wins'] for g in groups)
    if groups:record['stats']={'played':played,'wins':wins,'losses':played-wins,'winRate':round(wins/played*100,1) if played else None,'averageOpponentRank':None,'rankedOpponentMatches':None,'pricedMatches':None}
   record['historyAvailable']=pid in careers['players'];records.append(record)
  records.sort(key=lambda p:(p['rank'] is None,p['rank'] or 999999,p['name'].casefold(),p['id']));data={'builtAt':now.isoformat(),'tour':gender,'statsYear':year,'rankDate':current['date'],'previousDate':previous['date'] if previous else None,'expectedPreviousDate':previous_day,'source':current['source'],'previousSource':previous['source'] if previous else None,'sourceUpdatedAt':json.loads((D/'daily/index.json').read_text()).get('updatedAt'),'players':records,'ranked':len(ranked),'total':len(records)};save(OUT/(gender+'.json.gz'),data);summary[gender]={k:data[k] for k in ['rankDate','previousDate','ranked','total']}
 save(OUT/'links.json.gz',links)
 save(OUT/'index.json',{'builtAt':now.isoformat(),'tours':summary});print(json.dumps(summary),flush=True);return summary
if __name__=='__main__':build()
