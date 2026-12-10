"""Read explicit career-high ranks from official WTA profiles; never infer from partial history."""
import concurrent.futures,datetime,gzip,json,pathlib,re,runpy,time,threading,unicodedata,urllib.request,urllib.error
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'career-high.json'
physical_fields=runpy.run_path(str(ROOT/'scripts/wta-physical-fields.py'))['physical_fields']
def name_key(value):return sorted(re.findall(r'[^\W_]+',''.join(c for c in unicodedata.normalize('NFKD',str(value).casefold()) if not unicodedata.combining(c))))
def parse(body,pid):
 doc=html.fromstring(body);nodes=doc.xpath('//*[@data-player-stats]');persons=[]
 for s in doc.xpath('//script[@type="application/ld+json"]/text()'):
  try:
   v=json.loads(s)
   if v.get('@type')=='Person':persons.append(v)
  except (ValueError,AttributeError):pass
 person=next((v for v in persons if '/players/'+str(pid)+'/' in v.get('@id','')),None)
 if not person or len(nodes)!=1:raise ValueError('Official player identity/stat block not verified')
 career=json.loads(nodes[0].get('data-player-stats')).get('career',{});out={}
 for kind in ['singles','doubles']:
  row=career.get(kind,{});rank=row.get('rank');raw=row.get('highRankDate');date=None
  if not isinstance(rank,int) or rank<=0:continue
  if raw:
   try:date=datetime.datetime.strptime(raw,'%d %b %y').date().isoformat()
   except ValueError:pass
  if date and date>datetime.date.today().isoformat():date=None
  out[kind]={'rank':rank,'date':date,'dateBasis':'official career high date' if date else 'not provided'}
 if not out:raise ValueError('No explicit career high')
 physical=physical_fields(person)
 absent=[k for k,raw in (('heightCm','height'),('weightKg','weight')) if all(person.get(x) is None or (isinstance(person.get(x),str) and person[x].strip() in ('','-')) for x in (k,raw))]
 return {'name':person['name'],'birthDate':person.get('birthDate'),'source':person['url']+'/stats','provider':'WTA','records':out,'physical':physical,'_absentPhysical':absent}

def retain_physical(record,previous,player):
 """Retain only omitted/blank measurements from the same independently verified WTA identity."""
 absent=record.pop('_absentPhysical',[])
 if not isinstance(previous,dict):return 0
 pid=str(player.get('id',''))
 if not pid.isdigit():return 0
 birth=player.get('birthDate');url=player.get('explorerUrl')
 if not isinstance(birth,str) or not isinstance(url,str) or not re.fullmatch(r'https://www\.tennisexplorer\.com/player/[^/?#]+/',url):return 0
 try:
  if datetime.date.fromisoformat(birth).isoformat()!=birth:return 0
 except ValueError:return 0
 name=name_key(player.get('name',''))
 if not name:return 0
 for r in (record,previous):
  if r.get('provider')!='WTA' or r.get('birthDate')!=birth or r.get('explorerUrl')!=url or name_key(r.get('name',''))!=name:return 0
  if not isinstance(r.get('source'),str) or not re.fullmatch(r'https://www\.wtatennis\.com/players/'+re.escape(pid)+r'/[^/?#]+/stats',r['source']):return 0
 physical=record.get('physical');prior=previous.get('physical')
 if not isinstance(physical,dict) or not isinstance(prior,dict):return 0
 count=0
 for k in absent:
  if k in physical or k not in ('heightCm','weightKg'):continue
  v=prior.get(k)
  if type(v) in (int,float) and (100<=v<=250 if k=='heightCm' else 25<=v<=200):
   physical[k]=v;count+=1
 return count
def main():
 old=json.loads(OUT.read_text()) if OUT.exists() else {'players':{},'attempts':{}}
 if old.get('retryAfter',0)>time.time():print('WTA Retry-After active; retaining verified career highs');return
 stopped=threading.Event()
 start=time.monotonic();now=datetime.datetime.now(datetime.timezone.utc).isoformat()
 ps=json.loads(re.search(r'const players=(.*?);\n',(D/'players.js').read_text())[1]);
 for d in json.loads(gzip.decompress((D/'doubles-data/index.json.gz').read_bytes()))['players'].values():
  rid=d.get('ranking',{}).get('officialId')
  if d.get('gender')=='women' and rid and not any(p['id']==rid for p in ps):ps.append({'id':rid,'name':d['name'],'explorerUrl':d['url'],'birthDate':d.get('birthDate'),'rank':d.get('ranking',{}).get('rank',9999)})
 ps=[p for p in ps if not old.get('players',{}).get('women:'+str(p['id']),{}).get('checkedAt','').startswith(now[:10])]
 ps.sort(key=lambda p:(0 if p['id'] in [319280,330375] else 1,old.get('attempts',{}).get(str(p['id']),''),p.get('rank') or 99999));jobs=ps[:24];success=0;errors=[];retained_physical=0
 def fetch(p):
  if stopped.is_set() or time.monotonic()-start>90:return p,None,'deferred budget'
  url='https://www.wtatennis.com/players/'+str(p['id'])+'/name/stats'
  try:
   record=parse(urllib.request.urlopen(url,timeout=20).read(),p['id'])
   if not name_key(p.get('name','')) or name_key(p['name'])!=name_key(record.get('name','')):raise ValueError('Name mismatch')
   if p.get('birthDate') and record.get('birthDate')!=p['birthDate']:raise ValueError('Birth date mismatch')
   record.update(checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),explorerUrl=p.get('explorerUrl'));return p,record,None
  except urllib.error.HTTPError as e:
   if e.code==429:stopped.set();old['retryAfter']=time.time()+max(3600,int(e.headers.get('Retry-After','3600')) if str(e.headers.get('Retry-After','')).isdigit() else 3600)
   return p,None,str(e)
  except Exception as e:return p,None,str(e)
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
  for p,r,e in pool.map(fetch,jobs):
   if e=='deferred budget':continue
   old.setdefault('attempts',{})[str(p['id'])]=now
   if r:
    key='women:'+str(p['id'])
    retained_physical+=retain_physical(r,old['players'].get(key),p)
    old['players'][key]=r;success+=1
   else:errors.append({'id':p['id'],'error':e})
 old.update(attemptedAt=now,errors=errors,wtaPhysicalRetention={'checkedAt':now,'fieldsCarriedForward':retained_physical,'scope':'same WTA ID, name, full birth date and Explorer URL; omitted or explicitly blank fields only'});OUT.write_text(json.dumps(old,ensure_ascii=False,separators=(',',':')))
 print(json.dumps({'success':success,'retained':len(old['players']),'errors':len(errors)}),flush=True)
if __name__=='__main__':main()
