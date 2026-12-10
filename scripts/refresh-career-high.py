"""Read explicit career-high ranks from official WTA profiles; never infer from partial history."""
import concurrent.futures,datetime,gzip,json,pathlib,re,runpy,time,threading,unicodedata,urllib.request,urllib.error
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'career-high.json'
physical_fields=runpy.run_path(str(ROOT/'scripts/wta-physical-fields.py'))['physical_fields']
def name_key(value):return sorted(re.findall(r'[^\W_]+',''.join(c for c in unicodedata.normalize('NFKD',str(value).casefold()) if not unicodedata.combining(c))))
def parse(body,pid,allow_physical_only=False):
 doc=html.fromstring(body);nodes=doc.xpath('//*[@data-player-stats]');persons=[]
 for s in doc.xpath('//script[@type="application/ld+json"]/text()'):
  try:
   v=json.loads(s)
   if v.get('@type')=='Person':persons.append(v)
  except (ValueError,AttributeError):pass
 profile=re.compile(r'https://www\.wtatennis\.com/players/'+re.escape(str(pid))+r'/[a-z0-9-]+/?',re.I)
 matches=[v for v in persons if isinstance(v.get('@id'),str) and profile.fullmatch(v['@id']) and isinstance(v.get('url'),str) and profile.fullmatch(v['url'])]
 if len(matches)!=1 or len(nodes)>1 or (not nodes and not allow_physical_only):raise ValueError('Official player identity/stat block not verified')
 person=matches[0]
 career=json.loads(nodes[0].get('data-player-stats')).get('career',{}) if nodes else {};out={}
 if not isinstance(career,dict):raise ValueError('Invalid career block')
 for kind in ['singles','doubles']:
  row=career.get(kind,{})
  if not isinstance(row,dict):continue
  rank=row.get('rank');raw=row.get('highRankDate');date=None
  if type(rank) is not int or not 1<=rank<=100000:continue
  if raw:
   try:date=datetime.datetime.strptime(raw,'%d %b %y').date().isoformat()
   except ValueError:pass
  if date and date>datetime.date.today().isoformat():date=None
  out[kind]={'rank':rank,'date':date,'dateBasis':'official career high date' if date else 'not provided'}
 physical=physical_fields(person)
 if not out and not (allow_physical_only and physical):raise ValueError('No explicit career high or eligible measurement')
 absent=[k for k,raw in (('heightCm','height'),('weightKg','weight')) if all(person.get(x) is None or (isinstance(person.get(x),str) and person[x].strip() in ('','-')) for x in (k,raw))]
 return {'name':person['name'],'birthDate':person.get('birthDate'),'source':person['url'].rstrip('/')+'/stats','provider':'WTA','records':out,'physical':physical,'_absentPhysical':absent}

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
def retain_missing_ranks(record,previous,player):
 """A physical-only refresh must not erase verified career ranks for the same identity."""
 if not isinstance(previous,dict):return 0
 pid=str(player.get('id',''));birth=player.get('birthDate');url=player.get('explorerUrl')
 if not pid.isdigit() or not birth or not url:return 0
 try:
  if datetime.date.fromisoformat(birth).isoformat()!=birth:return 0
 except (TypeError,ValueError):return 0
 name=name_key(player.get('name',''))
 if not name:return 0
 for r in (record,previous):
  if r.get('provider')!='WTA' or r.get('birthDate')!=birth or r.get('explorerUrl')!=url or name_key(r.get('name',''))!=name:return 0
  if not isinstance(r.get('source'),str) or not re.fullmatch(r'https://www\.wtatennis\.com/players/'+re.escape(pid)+r'/[^/?#]+/stats',r['source']):return 0
 if not isinstance(record.get('records'),dict) or not isinstance(previous.get('records'),dict):return 0
 count=0
 for k in ('singles','doubles'):
  r=previous['records'].get(k)
  if k not in record['records'] and isinstance(r,dict) and type(r.get('rank')) is int and 1<=r['rank']<=100000:
   record['records'][k]=dict(r);count+=1
 return count
def select_profile_jobs(players,old,now,limit=24):
 """Deduplicate official IDs and URLs; preserve oldest-first fairness and daily success cooldown."""
 ids={};urls={}
 for p in players:
  if not isinstance(p,dict):continue
  pid=str(p.get('id',''));url=p.get('explorerUrl');name=name_key(p.get('name',''))
  if not re.fullmatch(r'[1-9][0-9]*',pid) or not isinstance(url,str) or not re.fullmatch(r'https://www\.tennisexplorer\.com/player/[a-z0-9-]+/',url) or not name:continue
  ids.setdefault(pid,[]).append(p);urls.setdefault(url,set()).add(pid)
 jobs=[];ambiguous=0
 for pid,rows in ids.items():
  identities={(r['explorerUrl'],tuple(name_key(r['name']))) for r in rows}
  births={r.get('birthDate') for r in rows if r.get('birthDate')}
  if len(identities)!=1 or len(births)>1 or len(urls[rows[0]['explorerUrl']])!=1:
   ambiguous+=1;continue
  p=dict(rows[0]);p['id']=int(pid)
  if births:p['birthDate']=next(iter(births))
  r=old.get('players',{}).get('women:'+pid,{})
  if not isinstance(r,dict):r={}
  if str(r.get('checkedAt','')).startswith(now[:10]):continue
  jobs.append(p)
 def priority(p):
  pid=str(p['id']);r=old.get('players',{}).get('women:'+pid,{})
  physical=r.get('physical',{}) if isinstance(r,dict) else {}
  if not isinstance(physical,dict):physical={}
  gaps=sum(not (type(physical.get(k)) in (int,float) and lo<=physical[k]<=hi) for k,lo,hi in [('heightCm',100,250),('weightKg',25,200)])
  rank=p.get('rank');rank=rank if type(rank) is int and rank>0 else 99999
  return (old.get('attempts',{}).get(pid,'') or '',-gaps,rank,pid)
 jobs.sort(key=priority)
 return jobs[:limit],{'eligible':len(jobs),'ambiguousIds':ambiguous,'selected':min(limit,len(jobs))}

def archive_queue_candidates(players,old,today,explorer=None):
 """Add independently verified archive IDs, and suppress disputed WTA identities."""
 E=explorer or runpy.run_path(str(ROOT/'scripts/refresh-explorer-career-high.py'))
 candidates,_=E['recover_identities'](E['roster'](),old.get('explorerIdentities',{}),old.get('explorerPlayers',{}))
 candidates,audit=E['recover_wta_archive_ids'](candidates,D/'doubles-data/official-rankings',today)
 blocked={u for u,(p,t) in candidates.items() if t=='women' and p.get('wtaIdentityConflict')}
 blocked_ids={str(p.get('id')) for u,(p,t) in candidates.items() if u in blocked and p.get('id')}
 known={(str(p.get('id')),p.get('explorerUrl')) for p in players if isinstance(p,dict)}
 combined=[p for p in players if isinstance(p,dict) and p.get('explorerUrl') not in blocked and str(p.get('id')) not in blocked_ids]
 added=0
 for url,(p,tour) in candidates.items():
  pid=str(p.get('id',''))
  if tour!='women' or url in blocked or pid in blocked_ids or not re.fullmatch(r'[1-9][0-9]*',pid) or not E['valid_date'](p.get('birthDate'),today):continue
  if (pid,url) in known:continue
  combined.append({**p,'id':int(pid),'explorerUrl':url})
  added+=1
 return combined,{'archiveRecoveredIds':audit['addedIds'],'archiveAmbiguousProfiles':audit['ambiguousProfiles'],'additionalCandidates':added,'blockedUrls':len(blocked)}

def queue_outcome_audit(queue,success,errors,deferred,physical_only,retained_ranks,now):
 """Keep selected, attempted, successful, failed and deferred counts distinct."""
 selected=queue['selected']
 attempted=success+len(errors)
 if selected!=attempted+deferred:raise ValueError('WTA queue accounting mismatch')
 return {**queue,'checkedAt':now,'attempted':attempted,'accepted':success,'failed':len(errors),'deferred':deferred,'physicalOnlyResponses':physical_only,'rankFieldsCarriedForward':retained_ranks,'acceptancePct':round(100*success/attempted,2) if attempted else None}

def main():
 old=json.loads(OUT.read_text()) if OUT.exists() else {'players':{},'attempts':{}}
 if old.get('retryAfter',0)>time.time():print('WTA Retry-After active; retaining verified career highs');return
 stopped=threading.Event()
 start=time.monotonic();now=datetime.datetime.now(datetime.timezone.utc).isoformat()
 raw=(D/'players.js').read_text()
 ps=[]
 for var in ('players','players25'):
  found=re.search(r'const '+var+r'=(.*?);\n',raw)
  if found:ps.extend(json.loads(found[1]))
 for d in json.loads(gzip.decompress((D/'doubles-data/index.json.gz').read_bytes()))['players'].values():
  ranking=d.get('ranking') or {};rid=ranking.get('officialId')
  if d.get('gender')=='women' and rid and ranking.get('provider')=='WTA Official' and ranking.get('source')=='https://www.wtatennis.com/rankings/doubles':
   ps.append({'id':rid,'name':d['name'],'explorerUrl':d['url'],'birthDate':d.get('birthDate'),'rank':ranking.get('rank',9999)})
 ps,archive_audit=archive_queue_candidates(ps,old,datetime.datetime.now(datetime.timezone.utc).date())
 jobs,queue_audit=select_profile_jobs(ps,old,now);queue_audit.update(archive_audit);success=0;errors=[];retained_physical=0;physical_only=0;retained_ranks=0;deferred=0
 def fetch(p):
  if stopped.is_set() or time.monotonic()-start>90:return p,None,'deferred budget'
  url='https://www.wtatennis.com/players/'+str(p['id'])+'/name/stats'
  try:
   record=parse(urllib.request.urlopen(url,timeout=20).read(),p['id'],allow_physical_only=True)
   if not name_key(p.get('name','')) or name_key(p['name'])!=name_key(record.get('name','')):raise ValueError('Name mismatch')
   if p.get('birthDate') and record.get('birthDate')!=p['birthDate']:raise ValueError('Birth date mismatch')
   if not record['records'] and not p.get('birthDate'):raise ValueError('Physical-only profile requires independent birth date')
   record.update(checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),explorerUrl=p.get('explorerUrl'));return p,record,None
  except urllib.error.HTTPError as e:
   if e.code==429:stopped.set();old['retryAfter']=time.time()+max(3600,int(e.headers.get('Retry-After','3600')) if str(e.headers.get('Retry-After','')).isdigit() else 3600)
   return p,None,str(e)
  except Exception as e:return p,None,str(e)
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
  for p,r,e in pool.map(fetch,jobs):
   if e=='deferred budget':deferred+=1;continue
   old.setdefault('attempts',{})[str(p['id'])]=now
   if r:
    key='women:'+str(p['id'])
    physical_only+=int(not r['records'])
    retained_physical+=retain_physical(r,old['players'].get(key),p)
    retained_ranks+=retain_missing_ranks(r,old['players'].get(key),p)
    old['players'][key]=r;success+=1
   else:errors.append({'id':p['id'],'error':e})
 queue_audit=queue_outcome_audit(queue_audit,success,errors,deferred,physical_only,retained_ranks,now)
 old.update(attemptedAt=now,errors=errors,wtaProfileQueue=queue_audit,wtaPhysicalRetention={'checkedAt':now,'fieldsCarriedForward':retained_physical,'scope':'same WTA ID, name, full birth date and Explorer URL; omitted or explicitly blank fields only'});OUT.write_text(json.dumps(old,ensure_ascii=False,separators=(',',':')))
 print(json.dumps({'success':success,'retained':len(old['players']),'errors':len(errors)}),flush=True)
if __name__=='__main__':main()
