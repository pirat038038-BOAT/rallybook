"""Audit every archived row; join identities by exact source URL, never by guessed names.
Use --network to refresh current tournament calendars and incomplete recent profiles.
Unpublished dates, historical rankings and prizes stay unknown, with coverage reported.
"""
import csv, unicodedata, collections, concurrent.futures, datetime as dt, gzip, hashlib, json, pathlib, re, sys, urllib.request
from zoneinfo import ZoneInfo
from lxml import html

ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';OUT=DIST/'daily'
NOW=dt.datetime.now(ZoneInfo('Asia/Bangkok'));TODAY=NOW.date().isoformat();STAMP=NOW.isoformat()
BASE='https://www.tennisexplorer.com';CACHE=pathlib.Path('/tmp/rally-coverage-cache');CACHE.mkdir(exist_ok=True)
def enc(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def save(p,x):
 b=enc(x).encode();p.write_bytes(gzip.compress(b,mtime=0) if p.suffix=='.gz' else b)
def text(e):return ' '.join(e.text_content().split())
def declarations(p):return {k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',p.read_text())}
def catalog_profile(p):
 record={k:v for k,v in p.items() if v is not None and k in ['name','gender','country','birthDate','members','doublesRank','doublesRankDate','profileSource','profileChecked','bioSource']}
 if record.get('members'):record['members']=[{k:v for k,v in member.items() if not k.startswith('matchRank')} for member in record['members']]
 return record
def canonical(u):return (u or '').split('?')[0].rstrip('/')+'/'
def city(s):
 s=re.sub(r'\([^)]*\)|\b(?:challenger|chall\.?|ITF|WTA|ATP|[WM]\d+|\d+)\b',' ',s,flags=re.I)
 return ' '.join(re.findall(r'[^\W\d_]+',s.casefold()))
def get(u):
 p=CACHE/(TODAY+'-'+hashlib.sha256(u.encode()).hexdigest()+'.html')
 if not p.exists():
  req=urllib.request.Request(u,headers={'User-Agent':'Rallybook data verification','Cache-Control':'no-cache'})
  p.write_bytes(urllib.request.urlopen(req,timeout=18).read())
 return html.fromstring(p.read_bytes())
def bio(box,url):
 line=text(box);a=box.xpath('.//h3//a');name=text(a[0]) if a else ''
 out={'url':url,'name':name,'profileSource':url,'profileChecked':TODAY}
 country=re.search(r'Country:\s*(.+?)(?=Height|Weight|Age:|Sex:|Plays:|Current/Highest|$)',line)
 if country:out['country']=country[1].strip()
 born=re.search(r'Age:\s*\d+\s*\((\d+)\.\s*(\d+)\.\s*(\d{4})\)',line)
 if born:out['birthDate']=dt.date(int(born[3]),int(born[2]),int(born[1])).isoformat()
 for kind,field in [('singles','rank'),('doubles','doublesRank')]:
  rank=re.search(r'Current/Highest rank\s*-\s*'+kind+r':\s*(\d+)',line)
  if rank:out[field]=int(rank[1]);out[field+'Date']=TODAY
 return out
def profile(u):
 try:
  doc=get(u);boxes=doc.xpath('//table[contains(@class,"plDetail")]')
  if not boxes:raise ValueError('No source profile table')
  if '/doubles-team/' in u:
   members=[]
   for box in boxes:
    links=box.xpath('.//h3//a[contains(@href,"/player/")]/@href')
    if links:members.append(bio(box,BASE+links[0]))
   if len(members)!=2:raise ValueError('No verified two-player team')
   return u,{'members':members,'profileSource':u,'profileChecked':TODAY}
  return u,bio(boxes[0],u)
 except Exception as e:return u,{'error':str(e)}
def tournament(e):
 u=e['url']
 try:
  doc=get(u);heading=doc.xpath('//h1');title=text(heading[0]) if heading else ''
  year=re.search(r'/(20\d\d)/',u)
  if not year or year[1] not in title:raise ValueError('Edition mismatch')
  line=doc.xpath('//h1/following-sibling::div[1]');line=text(line[0]) if line else ''
  result={'metadataSource':u,'metadataCheckedAt':STAMP}
  country=re.search(r'\(([^()]*)\)$',title)
  if country:result['hostName']=country[1]
  for word,surf in [('clay','CLAY'),('grass','GRASS'),('hard','HARD'),('carpet','CARPET')]:
   if word in line.lower():result['surface']=surf;break
  if 'indoors' in line.lower():result['venue']='I'
  elif re.search(r'\b(clay|grass|hard|carpet)\b',line,re.I):result['venue']='O'
  prize=re.search(r'([\d, .]+)\s*([$€£])',line)
  if prize:result.update(prize=float(prize[1].replace(',','').replace(' ','')),currency={'$':'USD','€':'EUR','£':'GBP'}[prize[2]])
  # A dated final confirms an actual end; the last currently scheduled match does not.
  finals=[]
  for row in doc.xpath('//table[contains(@class,"result")]//tr'):
   rounds=row.xpath('./td[contains(@class,"round")]');dates=row.xpath('./td[contains(@class,"time")]')
   if rounds and text(rounds[0])=='F' and dates:
    m=re.match(r'(\d\d)\.(\d\d)\.',text(dates[0]))
    if m:
     day=f'{year[1]}-{m[2]}-{m[1]}'
     if day<=TODAY:finals.append(day)
  if finals:result.update(endDate=max(finals),endDateBasis='published_final')
  return u,result
 except Exception as ex:return u,{'error':str(ex)}
def calendar_source(gender):
 kind='atp-men' if gender=='men' else 'wta-women';url=BASE+f'/calendar/{kind}/?year={NOW.year}';doc=get(url);out=[]
 for row in doc.xpath('//tr[.//th[contains(@class,"t-name")]]'):
  links=row.xpath('.//th//a/@href');date=row.xpath('./td[contains(@class,"shortdate")]')
  if not links or not date:continue
  match=re.search(r'(\d\d)\.(\d\d)\.\s*(20\d\d)',text(date[0]))
  if not match:continue
  start=f'{match[3]}-{match[2]}-{match[1]}'
  if start<(NOW.date()-dt.timedelta(days=14)).isoformat():continue
  title=row.xpath('.//th//span/@title');surface=row.xpath('./td[contains(@class,"s-color")]//span/@title');money=row.xpath('./td[contains(@class,"tr")]')
  p=re.search(r'([\d, .]+)\s*([$€£])',text(money[0]) if money else '')
  e={'title':title[0] if title else text(row.xpath('.//th')[0]),'date':start,'startDate':start,'dateBasis':'calendar','gender':gender,'url':BASE+links[0],'status':'calendar','calendarSource':url}
  if surface:e['surface']={'Hard':'HARD','Clay':'CLAY','Grass':'GRASS','Carpet':'CARPET','Indoors':'HARD'}.get(surface[0]);e['venue']='I' if surface[0]=='Indoors' else 'O'
  if p:e.update(prize=float(p[1].replace(',','').replace(' ','')),currency={'$':'USD','€':'EUR','£':'GBP'}[p[2]])
  out.append(e)
 return out
def repair(network=False):
 files=sorted((OUT/'dates').glob('*.json.gz'));docs=[json.loads(gzip.decompress(p.read_bytes())) for p in files]
 prior_report=json.loads((OUT/'coverage-report.json').read_text()) if (OUT/'coverage-report.json').exists() else {}
 reg=json.loads((OUT/'upcoming-registry.json').read_text());cal=json.loads((OUT/'tournaments.json').read_text())
 people={};events={};rank_days=collections.defaultdict(dict);local={};failures=[] if network else prior_report.get('sourceFailures',[])
 birthdays=json.loads(re.search(r'window.rallyBirthdays=(.*?);', (DIST/'birthdays.js').read_text(),re.S)[1])
 for gender,file,key in [('men','male-data.js','malePlayers'),('women','players.js','players')]:
  obj=declarations(DIST/file)
  for suffix in ['25','']:
   for p in obj[key+suffix]:
    u=canonical(p.get('explorerUrl') or p.get('profileUrl'))
    if '/player/' not in u or 'tennisexplorer.com' not in u:continue
    b=p.get('birthDate') or birthdays.get(gender,{}).get(str(p['id']))
    meta={'name':p['name'],'country':p.get('country'),'birthDate':b}
    local.setdefault(u,{}).update({k:v for k,v in meta.items() if v})
    if p.get('rank') and p.get('rankDate'):rank_days[u][p['rankDate']]=p['rank']
 for d in docs+[reg]:
  for p in d.get('players',{}).values():
   u=canonical(p.get('url'));people.setdefault(u,{}).update({k:v for k,v in p.items() if v is not None})
   if p.get('rank') and p.get('rankDate'):rank_days[u][p['rankDate']]=p['rank']
  for e in d.get('events',{}).values():events.setdefault(canonical(e['url']),{}).update({k:v for k,v in e.items() if v is not None})
 for filename,keys in [('male-data.js',['maleEvents','maleEvents25']),('events.js',['events','events25'])]:
  native=declarations(DIST/filename)
  for key in keys:
   for meta in native[key].values():
    if not meta.get('url') or 'tennisexplorer.com/' not in meta['url']:continue
    event=events.setdefault(canonical(meta['url']),{})
    if event.get('level') in (None,'ATP','WTA','Challenger','ITF') and meta.get('level') not in (None,'ATP','WTA','Challenger','ITF'):event['level']=meta['level']
 for u,p in local.items():people.setdefault(u,{}).update(p)
 catalog_path=ROOT/'data/profile-catalog.json'
 catalog_players=json.loads(catalog_path.read_text()).get('players',{}) if catalog_path.exists() else {}
 if catalog_path.exists():
  for u,p in catalog_players.items():people.setdefault(u,{}).update({k:v for k,v in p.items() if v and not people.get(u,{}).get(k)})
 if '--player-tables' in sys.argv:
  directory=pathlib.Path(sys.argv[sys.argv.index('--player-tables')+1]);lookup={}
  def norm_name(x):return ' '.join(sorted(re.findall('[a-z]+',unicodedata.normalize('NFD',re.sub(r'\([^)]*\)','',x)).encode('ascii','ignore').decode().casefold())))
  for gender,file in [('men','atp'),('women','wta')]:
   for record in csv.DictReader((directory/(file+'-players.csv')).open()):lookup.setdefault((gender,norm_name(record['name_first']+' '+record['name_last'])),[]).append(record)
  for u,p in people.items():
   catalog_name=catalog_players.get(u,{}).get('name') if catalog_path.exists() else None
   candidates=lookup.get((p.get('gender'),norm_name(catalog_name or p.get('name',''))),[])
   if len(candidates)!=1:continue
   record=candidates[0];born=record.get('dob','')
   if len(born)==8:
    try:birth=dt.datetime.strptime(born,'%Y%m%d').date().isoformat()
    except ValueError:birth=None
    if birth and birth<=TODAY and not p.get('birthDate'):p['birthDate']=birth;p['bioSource']='https://github.com/Aneeshers/tennis-sackmann-archive/blob/main/'+('atp/atp_players.csv' if p.get('gender')=='men' else 'wta/wta_players.csv')
   if not p.get('country') and record.get('ioc'):p['country']=record['ioc'];p['bioSource']='https://github.com/Aneeshers/tennis-sackmann-archive'

 if network:
  # All local archive joins are unlimited; remote work prioritizes the active fortnight.
  recent={canonical(p['url']):d['date'] for d in docs if d['date']>=(NOW.date()-dt.timedelta(days=14)).isoformat() for p in d['players'].values()};active=set(recent)
  jobs=sorted(active,key=lambda u:(-dt.date.fromisoformat(recent[u]).toordinal(),'/doubles-team/' not in u,u))
  jobs=[u for u in jobs if ('/doubles-team/' in u and any(not m.get('doublesRank') for m in people[u].get('members',[{}]))) or ('/doubles-team/' not in u and (not people[u].get('birthDate') or not people[u].get('country')))]
  print('Incomplete recent source profiles',len(jobs),flush=True)
  if '--all-profiles' in sys.argv:
   requested={canonical(issue['source']):issue for issue in prior_report.get('profiles',[]) if any(f in issue.get('missingFields',[]) for f in ('birthDate','country'))}
   for u,issue in requested.items():people.setdefault(u,{'url':u,'name':issue['name'],'gender':issue.get('gender')})
   jobs=sorted(requested)
   print('Incomplete archive source profiles',len(jobs),flush=True)
  limit=int(sys.argv[sys.argv.index('--profile-limit')+1]) if '--profile-limit' in sys.argv else 600
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(u,p) in enumerate(pool.map(profile,jobs[:limit])):
    if p.get('error'):failures.append({'url':u,'error':p['error']});continue
    # Never replace an existing dated rank with a current profile value.
    people[u].update({k:v for k,v in p.items() if not k.startswith('rank') or not people[u].get('rank')})
    if p.get('rank'):rank_days[u][TODAY]=p['rank']
    if (i+1)%50==0:print('Verified profiles',i+1,'/',min(limit,len(jobs)),flush=True)
  new=[]
  for g in ['men','women']:
   try:new+=calendar_source(g)
   except Exception as ex:failures.append({'url':'calendar/'+g,'error':str(ex)})
  for source in new:
   matches=[e for e in cal['events'] if e['gender']==source['gender'] and city(e['title'])==city(source['title']) and abs((dt.date.fromisoformat(e['date'])-dt.date.fromisoformat(source['date'])).days)<=1]
   if matches:
    for e in matches:e.update(source)
   else:cal['events'].append(source)
  jobs={canonical(e['url']):e for e in cal['events'] if 'tennisexplorer.com/' in e['url']}
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for u,meta in pool.map(tournament,jobs.values()):
    if meta.get('error'):failures.append({'url':u,'error':meta['error']});continue
    events.setdefault(canonical(u),{}).update(meta)
 # Share dated ranks from the player's own and opponent's exact match records.
 for gender,file,key,folder in [('men','male-data.js','malePlayers','men'),('women','players.js','players','')]:
  obj=declarations(DIST/file)
  for year,suffix,path in [(2025,'25',f'{folder}/2025/matches' if folder else '2025/matches'),(2026,'',f'{folder}/2026/matches' if folder else 'matches')]:
   roster={str(p['id']):p for p in obj[key+suffix]};byid={pid:canonical(p.get('explorerUrl') or p.get('profileUrl')) for pid,p in roster.items()}
   for f in (DIST/path).glob('*.json'):
    for pid,record in json.loads(f.read_bytes()).items():
     for r in record['rows']:
      day=r[16] or r[0];own=r[21] if len(r)>21 else None
      if own and own[0]>0 and own[1]:rank_days[byid.get(pid,'')][own[1]]=own[0]
      if r[6] and r[17] and str(r[10]) in byid:rank_days[byid[str(r[10])]][r[17]]=r[6]
 counts=collections.Counter();details=[];profile_issues={};pending_results=[]
 def hydrate(p):
  u=canonical(p.get('url'));meta=people.get(u,{})
  if p.get('members'):
   verified={m['url']:m for m in meta.get('members',[])}
   for member in p['members']:
    proof={**people.get(canonical(member['url']),{}),**{k:v for k,v in verified.get(member['url'],{}).items() if v is not None}}
    for field in ['birthDate','country','gender','doublesRank','doublesRankDate','profileSource']:
     if proof.get(field) and not member.get(field):member[field]=proof[field]
  for field in ['birthDate','country','members','profileSource','profileChecked','bioSource']:
   if not p.get(field) and meta.get(field):p[field]=meta[field];counts['filled_'+field]+=1
  if '/doubles-team/' in u and not p.get('members'):
   slugs=u.split('/doubles-team/')[-1].strip('/').split('/');names=p.get('name','').split(' / ')
   if len(slugs)==2:
    p['members']=[{'url':BASE+'/player/'+s+'/',**{k:v for k,v in people.get(BASE+'/player/'+s+'/',{}).items() if k in ['name','country','birthDate','doublesRank','doublesRankDate']},'name':people.get(BASE+'/player/'+s+'/',{}).get('name') or (names[i] if len(names)==2 else s)} for i,s in enumerate(slugs)]
 def fill_event(e):
  meta=events.get(canonical(e['url']),{})
  if meta.get('hostName') and e.get('locationBasis')=='historical_location':e['hostName']=meta['hostName'];e['locationBasis']='source'
  for k,v in events.get(canonical(e['url']),{}).items():
   if k in ['hostName','country','surface','venue','prize','currency','metadataSource','metadataCheckedAt','endDate','endDateBasis','level'] and (not e.get(k) or k=='level' and e.get(k) in ('ATP','WTA','Challenger','ITF')):e[k]=v
 for f,d in zip(files,docs):
  before=enc(d)
  for p in d['players'].values():hydrate(p)
  for e in d['events'].values():fill_event(e)
  for r in d['matches']:
   while len(r)<=13:r.append(None)
   ranks=list(r[13] or [None,None]);ranks=(ranks+[None,None])[:2]
   for i,k in enumerate(r[3:5]):
    p=d['players'][k];u=canonical(p['url']);week=dt.date.fromisoformat(d['date']);week=(week-dt.timedelta(days=week.weekday())).isoformat()
    if ranks[i] is None and rank_days.get(u,{}).get(week):ranks[i]=rank_days[u][week];counts['filled_match_rank']+=1
    if not p.get('members'):
     for field in ['birthDate','country']:
      if not p.get(field):counts['missing_daily_'+field]+=1
   r[13]=ranks
   counts['status_'+r[5]]+=1
   if r[5]=='unconfirmed' or r[5] in ('retired','walkover') and r[6] not in (1,2):pending_results.append({'date':d['date'],'title':d['players'][r[3]].get('name','')+' / '+d['players'][r[4]].get('name','')+' · '+d['events'][r[2]].get('title',''),'gender':r[15] if len(r)>15 else d['events'][r[2]].get('gender'),'missingFields':['verifiedResult'],'source':BASE+'/match-detail/?id='+r[0].removeprefix('te-')})
   for i,k in enumerate(r[3:5]):
    p=d['players'][k];members=p.get('members') or [p]
    for m in members:
     missing=[field for field in ['birthDate','country'] if not m.get(field)]
     rank_ok=(m.get('matchRank') is not None or bool(m.get('doublesRank'))) if p.get('members') else (ranks[i] is not None or bool(d['date']>=TODAY and p.get('rank')))
     if not rank_ok:missing.append('doublesRank' if p.get('members') else 'matchDateRank')
     if missing:
      key=canonical(m.get('url') or p['url']);issue=profile_issues.setdefault(key,{'name':m.get('name',p['name']),'gender':m.get('gender') or people.get(key,{}).get('gender') or p.get('gender'),'source':key,'missingFields':[],'affectedAppearances':0,'firstDate':d['date'],'lastDate':d['date']})
      issue['missingFields']=sorted(set(issue['missingFields']+missing));issue['affectedAppearances']+=1;issue['lastDate']=d['date']
      for field in missing:counts['unresolved_'+field]+=1

  if enc(d)!=before:save(f,d);counts['changed_days']+=1
  plain=f.with_suffix('')
  if plain.exists():save(plain,d)
 for p in reg['players'].values():hydrate(p)
 for e in reg['events'].values():fill_event(e)
 hosts=collections.defaultdict(dict)
 for meta in events.values():
  host=meta.get('hostName')
  if host:hosts[(meta.get('gender'),city(meta.get('title','')))][host]=meta.get('metadataSource') or meta.get('url')
 official_path=OUT/'tournament-metadata.json'
 official=json.loads(official_path.read_text()) if official_path.exists() else {'events':[]}
 for e in cal['events']:
  if e.get('locationSource') and not e.get('locationBasis'):e['locationBasis']='historical_location'
  fill_event(e)
  candidates=[t for t in official['events'] if e['gender']=='women' and city(e['title']) in (city(t.get('city','')),city(t['tournamentGroup']['name'])) and abs((dt.date.fromisoformat(e['date'])-dt.date.fromisoformat(t['startDate'])).days)<=1]
  if len(candidates)==1:
   t=candidates[0];e.update(locationBasis='official_calendar',startDate=t['startDate'],endDate=t['endDate'],endDateBasis='official_calendar',hostName=t['country'],surface={'Hard':'HARD','Clay':'CLAY','Grass':'GRASS','Carpet':'CARPET'}.get(t['surface']),venue=t.get('inOutdoor'),metadataSource=official['source'],metadataCheckedAt=STAMP)
   if t.get('prizeMoney',0)>0:e.update(prize=t['prizeMoney'],currency=t['prizeMoneyCurrency'])
  known=hosts.get((e.get('gender'),city(e['title'])),{})
  if not e.get('hostName') and len(known)==1:
   e['hostName']=next(iter(known));e['locationSource']=next(iter(known.values()));e['locationBasis']='historical_location'
  fill_event(e);e.setdefault('firstRecordedAt',STAMP);e.setdefault('firstRecordedBasis','tracking_started')
  if not e.get('startDate') and e.get('dateBasis')=='calendar':e['startDate']=e['date']
  required=['startDate','endDate','hostName','surface','venue','prize','currency','gender']
  e['missingFields']=[k for k in required if not e.get(k) and not (k=='hostName' and e.get('country'))]
  if e.get('locationBasis')=='historical_location':e['missingFields'].append('countryVerification')
  if e['missingFields']:details.append({'kind':'tournament','gender':e['gender'],'title':e['title'],'date':e['date'],'source':e['url'],'missingFields':e['missingFields']})
 # Exact duplicates only; source declarations remain attached for provenance.
 unique={}
 for e in cal['events']:
  key=(e['gender'],e['date'],canonical(e['url']),e['title'])
  if key not in unique:unique[key]=e
 cal['events']=sorted(unique.values(),key=lambda e:(e['date'],e['title']));cal['verifiedAt']=STAMP
 save(OUT/'tournaments.json',cal);save(OUT/'upcoming-registry.json',reg)
 # Recover missing source links only with matching full name, country and birth date.
 country_codes=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
 def country_key(value):return country_codes.get(re.sub(r'[^a-z]','',str(value or '').casefold()))
 def identity_name(value):return ' '.join(sorted(re.findall('[a-z]+',unicodedata.normalize('NFD',re.sub(r'\([^)]*\)','',str(value))).encode('ascii','ignore').decode().casefold())))
 name_index=collections.defaultdict(list)
 for url,person in people.items():
  if '/player/' in url:name_index[identity_name(person.get('name',''))].append((url,person))
 # Keep the profile cards and age filters consistent with verified biographies.
 for gender,filename,key in [('men','male-data.js','malePlayers'),('women','players.js','players')]:
  obj=declarations(DIST/filename)
  for suffix in ['25','']:
   for p in obj[key+suffix]:
    current=p.get('explorerUrl') or p.get('profileUrl') or ''
    if current.startswith(BASE+'/player/'):continue
    born=p.get('birthDate') or birthdays.get(gender,{}).get(str(p['id']));country=country_key(p.get('country'))
    matches=[(u,m) for u,m in name_index.get(identity_name(p['name']),[]) if born and m.get('birthDate')==born and (not country or country_key(m.get('country'))==country) and m.get('gender',gender)==gender]
    if len(matches)==1:p['explorerUrl']=matches[0][0];p['profileLinkVerification']='name_birthDate_country_when_available'
  shared={p['id']:p.get('explorerUrl') or p.get('profileUrl') for suffix in ['25',''] for p in obj[key+suffix] if str(p.get('explorerUrl') or p.get('profileUrl','')).startswith(BASE+'/player/')}
  for suffix in ['25','']:
   for p in obj[key+suffix]:
    if not str(p.get('explorerUrl') or p.get('profileUrl','')).startswith(BASE+'/player/') and p['id'] in shared:p['explorerUrl']=shared[p['id']];p['profileLinkVerification']='same_local_id'
  links={p['id']:canonical(p.get('explorerUrl') or p.get('profileUrl')) for suffix in ['25',''] for p in obj[key+suffix] if p.get('explorerUrl') or p.get('profileUrl')}
  publication={};index_path=OUT/'rankings/index.json'
  if index_path.exists():
   dates=json.loads(index_path.read_text()).get('publications',{}).get(gender+'-singles',[])
   if dates:
    pubfile=OUT/'rankings'/(max(dates)+'-'+gender+'-singles.json.gz')
    if pubfile.exists():publication=json.loads(gzip.decompress(pubfile.read_bytes()))
  for suffix in ['25','']:
   reference=dt.date(2025,12,31) if suffix else NOW.date()
   for p in obj[key+suffix]:
    meta=people.get(links.get(p['id']),{});born=meta.get('birthDate')
    if born:
     p.setdefault('birthDate',born);birthdays.setdefault(gender,{}).setdefault(str(p['id']),born)
     if p.get('age') is None:
      b=dt.date.fromisoformat(born);p['age']=reference.year-b.year-((reference.month,reference.day)<(b.month,b.day));p['ageDate']=reference.isoformat()
    if not p.get('country') and country_key(meta.get('country')):p['country']=country_key(meta['country'])
    if not str(p.get('explorerUrl') or p.get('profileUrl','')).startswith(BASE+'/player/'):
     issue=profile_issues.setdefault('native:'+gender+':'+str(p['id']),{'name':p['name'],'gender':gender,'source':p.get('profileUrl'),'missingFields':['verifiedProfileLink'],'affectedAppearances':0,'firstDate':'2025' if suffix else '2026','lastDate':'2025' if suffix else '2026'})
     issue['lastDate']='2025' if suffix else '2026'
     for field,missing in [('country',not p.get('country')),('birthDate',not (p.get('birthDate') or birthdays.get(gender,{}).get(str(p['id']))))]:
      if missing and field not in issue['missingFields']:issue['missingFields'].append(field)

    if not suffix and links.get(p['id']) and publication.get('complete'):
     ranked=publication['players'].get(links[p['id']])
     if p.get('rank') is None:
      p.update(rank=ranked['rank'] if ranked else None,rankDate=publication['date'],rankStatus='published' if ranked else 'not_ranked',rankSource=publication['source'])
     if p.get('points') is None and ranked and p.get('rank')==ranked['rank'] and p.get('rankDate')==publication['date']:p['points']=ranked.get('points');p['pointsSource']=publication['source']
  (DIST/filename).write_text(''.join('const '+k+'='+enc(v)+';\n' for k,v in obj.items()))
 birthday_path=DIST/'birthdays.js';birthday_path.write_text(re.sub(r'window.rallyBirthdays=.*?;',lambda _: 'window.rallyBirthdays='+enc(birthdays)+';',birthday_path.read_text(),flags=re.S))
 save(catalog_path,{'verifiedAt':STAMP,'players':{u:catalog_profile(p) for u,p in people.items()}})
 report={'checkedAt':STAMP,'archiveDays':len(docs),'archiveMatches':sum(len(d['matches']) for d in docs),'counts':dict(counts),'tournaments':details,'profiles':list(profile_issues.values()),'unconfirmedMatches':pending_results,'sourceFailures':failures,'limitations':['A week declaration is not an exact start/end date.','Current ranks are not historical ranks.','Unknown source values are retained and counted.']}
 save(OUT/'coverage-report.json',report);print(enc({**report,'tournaments':len(details),'profiles':len(profile_issues),'unconfirmedMatches':len(pending_results),'sourceFailures':len(failures)}),flush=True)
 return report
if __name__=='__main__':repair('--network' in sys.argv)
