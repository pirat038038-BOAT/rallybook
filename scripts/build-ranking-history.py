"""Weekly/monthly ranking navigation, exact dated publications and shared biographies."""
import calendar,datetime as dt,gzip,hashlib,json,pathlib,re
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
def read(p):
 b=p.read_bytes();return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def save(p,x):
 b=json.dumps(x,ensure_ascii=False,separators=(',',':')).encode();tmp=p.with_suffix('.tmp');tmp.write_bytes(gzip.compress(b,mtime=0) if p.suffix=='.gz' else b);tmp.replace(p)
def build():
 today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date();year=today.year;cal=read(D/'daily/rankings/index.json');publications={k:{} for k in ['men-singles','women-singles','men-doubles','women-doubles']};type_players={k:set() for k in publications};sources={s['url']:s for s in cal.get('sources',[])};catalog=read(ROOT/'data/profile-catalog.json')['players'];physical=json.loads((D/'physical-profiles.js').read_text().split('=',1)[1].rstrip(';\n'))['profiles'];photos=read(D/'player-portraits.json.gz') if (D/'player-portraits.json.gz').exists() else {};doublephotos=read(D/'doubles-data/portraits.json')['players'];di=read(D/'doubles-data/index.json.gz');base={};exception_players={k:set() for k in publications}
 for gender in ['men','women']:
  for p in read(D/'singles-data'/(gender+'.json.gz'))['players']:
   base[p['url']]={**p,'tour':gender};exception_players[gender+'-singles'].add(p['url'])
 for f in list((D/'daily/rankings').glob('*.json.gz'))+list((D/'official-ranking-history').glob('*.json.gz')):
  snap=read(f);key=snap['gender']+'-'+snap['discipline'];day=snap['date']
  if key not in publications or day>today.isoformat() or day<str(year-1)+'-12-01' or not (snap.get('complete') or snap.get('positiveOnly')):continue
  if day in publications[key] and snap.get('positiveOnly') and not publications[key][day].get('positiveOnly'):continue
  publications[key][day]={'positiveOnly':bool(snap.get('positiveOnly')),'provider':snap.get('provider','TennisExplorer'),'date':day,'path':str(f.relative_to(D)),'source':snap['source'],'count':len(snap['players'])}
  for u,p in snap['players'].items():
   type_players[key].add(u)
   if u not in base:base[u]={'id':hashlib.sha256(u.encode()).hexdigest()[:20],'url':u,'name':p['name'],'country':p.get('country'),'tour':snap['gender']}
 mixed={p['url'] for p in di['players'].values() if 'mixed' in p.get('categories',[])}
 for p in di['players'].values():
  gender=p.get('gender');cats=set(p.get('categories') or [])
  if gender in ('men','women') and (gender in cats or 'doubles' in cats or gender+'-doubles' in cats):exception_players[gender+'-doubles'].add(p['url'])
  if p['url'] in mixed or any(p['url'] in v for v in type_players.values()) or any(p['url'] in v for v in exception_players.values()):base.setdefault(p['url'],{'id':p['id'],'url':p['url'],'name':p['name'],'tour':p.get('gender'),'country':p.get('countryCode') or p.get('country'),'birthDate':p.get('birthDate')})
 ci=read(D/'careers/index.json.gz');stats={};mixed_stats={}
 career_by_id=ci['players']
 def add_career_member(pid,key):
  cp=career_by_id.get(pid) or {};u=cp.get('url');gender=key.split('-')[0];known=(cp.get('native') or {}).get('gender') or cp.get('gender')
  if not u or not cp.get('name') or known not in (None,gender) or (u in base and base[u].get('tour') not in (None,gender)):return
  exception_players[key].add(u);base.setdefault(u,{'id':pid,'url':u,'name':cp['name'],'tour':gender,'country':cp.get('country'),'birthDate':cp.get('birthDate')})
 for f in (D/'careers'/str(year)).glob('*.json.gz'):
  for pid,entries in read(f).items():
   for e in entries:
    if e.get('discipline') in ('singles','doubles') and e.get('gender') in ('men','women') and e.get('finished',0)>0:add_career_member(pid,e['gender']+'-'+e['discipline'])
   for kind,storage in [('doubles',stats),('mixed',mixed_stats)]:
    relevant=[e for e in entries if e['discipline']=='doubles' and ((e.get('gender')=='mixed')==(kind=='mixed'))]
    if relevant:
     played=sum(e['finished'] for e in relevant);wins=sum(e['wins'] for e in relevant);storage[pid]={'played':played,'wins':wins,'losses':played-wins,'winRate':round(wins/played*100,1) if played else None}

 for u,p in base.items():
  bio=catalog.get(u,{})
  for k in ['country','birthDate']:
   if not p.get(k):p[k]=bio.get(k)
  for k in ['heightCm','weightKg','hand']:
   if not p.get(k):p[k]=physical.get(u,{}).get(k)
  if p.get('birthDate'):
   b=dt.date.fromisoformat(p['birthDate']);p['age']=today.year-b.year-((today.month,today.day)<(b.month,b.day))
  p['statsByDiscipline']={'singles':p.pop('stats',None),'doubles':stats.get(p['id']),'mixed':mixed_stats.get(p['id'])};p['photo']=p.get('photo') or photos.get(u,{}).get('path') or doublephotos.get(u,{}).get('path');p['organization']='ATP' if p.get('tour')=='men' else 'WTA' if p.get('tour')=='women' else None
  if p.get('photo') and not (D/p['photo']).is_file():p['photo']=None
 weeks=[];start=dt.date(year,1,1);start-=dt.timedelta(days=start.weekday())
 while start<=today:weeks.append(start.isoformat());start+=dt.timedelta(days=7)
 manifest={'year':year,'today':today.isoformat(),'builtAt':dt.datetime.now(dt.timezone.utc).isoformat(),'weeks':weeks,'months':[f'{year}-{m:02}' for m in range(1,today.month+1)],'types':{}}
 for key,known in publications.items():
  gender,discipline=key.split('-');url='https://www.tennisexplorer.com/ranking/'+('atp-men' if gender=='men' else 'wta-women')+'/?t='+discipline;expected=sorted(set(cal['publications'].get(key,[]))|set(known));manifest['types'][key]={'publications':known,'expected':expected,'players':sorted(type_players[key]),'exceptionPlayers':sorted(type_players[key]|exception_players[key]),'calendarVerified':bool(sources.get(url,{}).get('sha256')),'source':url}
 import runpy
 runpy.run_path(str(ROOT/'scripts/build-rank-chart-history.py'))['build']()
 manifest['mixedPlayers']=sorted(mixed);save(D/'ranking-history.json',manifest);save(D/'ranking-bios.json.gz',base);runpy.run_path(str(ROOT/'scripts/build-ranking-summary.py'))['build'](manifest,D);print(json.dumps({'weeks':len(weeks),'biographies':len(base),'mixedPlayers':len(mixed),'completePublications':{k:len(v) for k,v in publications.items()},'portraits':sum(bool(p.get('photo')) for p in base.values())}),flush=True);return manifest
if __name__=='__main__':build()
