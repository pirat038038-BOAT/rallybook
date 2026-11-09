"""Update published ATP/WTA singles ranks <=1800, preserving all saved history.
Run daily via refresh-daily.py; --force checks again. WTA IDs are official IDs;
new ATP local IDs are deterministic by TennisExplorer profile URL.
"""
import concurrent.futures,datetime as dt,gzip,hashlib,json,pathlib,re,sys,unicodedata,urllib.request,os
from zoneinfo import ZoneInfo
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';BASE='https://www.tennisexplorer.com';LIMIT=1800
CACHE=pathlib.Path('/tmp/rally-roster-cache');CACHE.mkdir(exist_ok=True)
def norm(s):return ' '.join(sorted(re.findall('[a-z0-9]+',unicodedata.normalize('NFD',s or '').encode('ascii','ignore').decode().lower())))
def text(e):return ' '.join(e.text_content().split())
def fetch(url,date):
 p=CACHE/(date+'-'+hashlib.sha256(url.encode()).hexdigest()+'.json')
 if p.exists():return json.loads(p.read_text())
 for attempt in range(2):
  try:
   b=urllib.request.urlopen(url,timeout=25).read();break
  except OSError:
   if attempt:raise
 if url.startswith('https://api.wtatennis.com/'):
  rows=json.loads(b)
  if not isinstance(rows,list):raise ValueError('Unexpected WTA ranking response')
  result={'rows':[{'id':int(r['player']['id']),'name':r['player']['fullName'],'country':r['player'].get('countryCode'),'birthDate':r['player'].get('dateOfBirth'),'rank':int(r['ranking']),'points':r['points'],'rankDate':r['rankedAt'][:10]} for r in rows]}
 else:
  doc=html.fromstring(b);h=doc.xpath('//h1');m=re.search(r'(\d{2})\.(\d{2})\.(\d{4})',text(h[0]) if h else '')
  if not m:raise ValueError('No verified TennisExplorer ranking publication date')
  day=f'{m[3]}-{m[2]}-{m[1]}';rows=[]
  for tr in doc.xpath('//table[contains(@class,"result")]//tr[.//a[contains(@href,"/player/")]]'):
   cells=tr.xpath('./td');a=tr.xpath('.//a[contains(@href,"/player/")]')[0];rank=re.match(r'(\d+)',text(cells[0]));flag=tr.xpath('.//span[contains(@class,"fl-")]/@class');cc=re.search(r'fl-([a-z]{2})',flag[0] if flag else '')
   if not rank:continue
   rows.append({'name':text(a),'url':BASE+a.get('href'),'countryISO':cc[1].upper() if cc else None,'rank':int(rank[1]),'points':int(re.sub(r'\D','',text(cells[-1]))),'rankDate':day})
  result={'rows':rows}
 p.write_text(json.dumps(result,ensure_ascii=False));return result

def ranking(kind,date):
 result=[];page=0 if kind=='official-wta' else 1;size=100 if kind=='official-wta' else 50
 while page<65:
  numbers=list(range(page,page+4))
  def url(n):
   return f'https://api.wtatennis.com/tennis/players/ranked?page={n}&pageSize=100&type=rankSingles&sort=asc&metric=SINGLES' if kind=='official-wta' else f'{BASE}/ranking/{"wta-women" if kind=="wta" else "atp-men"}/?page={n}'
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:batch=list(pool.map(lambda n:fetch(url(n),date),numbers))
  for blob in batch:
   rows=blob['rows'];result.extend(r for r in rows if r['rank']<=LIMIT)
   if len(rows)<size or any(r['rank']>LIMIT for r in rows):
    dates={r['rankDate'] for r in result}
    if len(dates)!=1 or not result or min(r['rank'] for r in result)!=1:raise ValueError('Incomplete/inconsistent ranking snapshot')
    identities=[r.get('id',r.get('url')) for r in result]
    if len(identities)!=len(set(identities)):raise ValueError('Repeated ranking page; preserve previous roster')
    return result
  page+=4
  print(kind,'ranking pages through',page-1,'players',len(result),flush=True)
 raise ValueError('Ranking pagination did not terminate')

def declarations(path):return {k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',path.read_text())}
def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def iso3(code):
 if not code:return None
 try:
  import pycountry
  c=pycountry.countries.get(alpha_2=code);return c.alpha_3 if c else code
 except ImportError:return code

def refresh(force=False):
 today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date();date=today.isoformat();statuspath=DIST/'roster-status.json';status=json.loads(statuspath.read_text()) if statuspath.exists() else {};pending={};changed=False;new_ids={};cross={};rosters={};records={};events={}
 for gender,filename,playerKey,eventKey in [('women','players.js','players','events'),('men','male-data.js','malePlayers','maleEvents')]:
  oldstatus=status.get(gender,{})
  if not force and oldstatus.get('checkedOn')==date:continue
  try:
   source=ranking('official-wta' if gender=='women' else 'atp',date)
   if len(source)<1000:raise ValueError('Suspiciously small ranking response')
   effective=source[0]['rankDate']
   if effective>date or oldstatus.get('rankDate','')>effective:raise ValueError('Invalid/backward ranking publication')
   obj=declarations(DIST/filename);roster=list({p['id']:p for p in obj[playerKey]}.values());obj[playerKey]=roster;old={p['id']:p for p in roster};nameIndex={};urlIndex={p.get('explorerUrl') or p.get('profileUrl'):p for p in roster if p.get('explorerUrl') or str(p.get('profileUrl','')).startswith(BASE)}
   for p in roster:nameIndex.setdefault(norm(p['name']),[]).append(p)
   te=ranking('wta',date) if gender=='women' else source
   teIndex={}
   for r in te:teIndex.setdefault(norm(r['name']),[]).append(r)
   seen=set();added=[];profileIds={}
   for r in source:
    if gender=='women':pid=r['id'];match=old.get(pid)
    else:
     candidates=nameIndex.get(norm(r['name']),[]);match=urlIndex.get(r['url']) or (candidates[0] if len(candidates)==1 else None)
     pid=match['id'] if match else 900000000000+int(hashlib.sha256(r['url'].encode()).hexdigest()[:10],16)
    match=match or old.get(pid)
    if pid in seen:raise ValueError('Duplicate player identity')
    seen.add(pid);p=match or {'id':pid,'name':r['name'],'bucket':'auto'}
    if not match:roster.append(p);old[pid]=p;added.append(pid)
    p.update(rank=r['rank'],points=r['points'],rankDate=effective,rankStatus='published')
    if r.get('country'):p['country']=r['country']
    elif r.get('countryISO'):p['country']=iso3(r['countryISO'])
    if r.get('birthDate'):p['birthDate']=r['birthDate'][:10]
    if p.get('birthDate'):
     born=dt.date.fromisoformat(p['birthDate']);p['age']=today.year-born.year-((today.month,today.day)<(born.month,born.day))
    else:p.setdefault('age',None)
    if gender=='women':p['profileUrl']='https://www.wtatennis.com/players/'+str(pid)
    else:p['profileUrl']=r['url']
    candidates=teIndex.get(norm(r['name']),[])
    if len(candidates)==1:p['explorerUrl']=candidates[0]['url'];profileIds[candidates[0]['url']]=pid
    elif r.get('url'):p['explorerUrl']=r['url'];profileIds[r['url']]=pid
   for p in roster:
    if p['id'] not in seen:p.update(rank=None,points=None,rankStatus='outside_snapshot',rankDate=effective)
   roster.sort(key=lambda p:(p['rank'] is None,p.get('rank') or 999999,p['name']))
   # New players are usable immediately in both saved seasons, with unknown
   # old rankings left unknown. Never replace a previously saved match record.
   historicalKey=playerKey+'25';hist={p['id']:p for p in obj[historicalKey]}
   for pid in added:
    if pid not in hist:
     q=dict(old[pid]);q.update(rank=None,points=None,rankStatus='not_collected',rankDate=None)
     if q.get('birthDate'):
      born=dt.date.fromisoformat(q['birthDate']);q['age']=2025-born.year
     obj[historicalKey].append(q)
   obj[historicalKey]=list({p['id']:p for p in obj[historicalKey]}.values())
   if gender=='women':eventObj=declarations(DIST/'events.js');eventsets={2025:eventObj['events25'],2026:eventObj['events']}
   else:eventObj=obj;eventsets={2025:obj['maleEvents25'],2026:obj['maleEvents']}
   buckets={}
   for year in [2025,2026]:
    folder=DIST/('2025/matches' if gender=='women' and year==2025 else 'matches' if gender=='women' else f'men/{year}/matches');path=folder/'auto.json';bucket=json.loads(path.read_text()) if path.exists() else {}
    for pid in [p['id'] for p in roster if p.get('bucket')=='auto']:bucket.setdefault(str(pid),{'rows':[],'monthly':[None]*12})
    buckets[year]=(path,bucket)
   status[gender]={'checkedOn':date,'rankDate':effective,'limit':LIMIT,'rankedPlayers':len(source),'maxPublishedRank':max(r['rank'] for r in source),'rosterPlayers':len(roster),'newPlayers':len(added),'source':'https://api.wtatennis.com/tennis/players/ranked?type=rankSingles&metric=SINGLES' if gender=='women' else BASE+'/ranking/atp-men/'}
   rosters[gender]=(filename,obj,eventObj,eventsets,buckets);new_ids[gender]={p['id'] for p in roster if p.get('bucket')=='auto'};cross[gender]=profileIds;changed=True
   print(gender,'ranked',len(source),'new players',len(added),'pool',len(roster),'published',effective,flush=True)
  except Exception as e:
   print('ROSTER UPDATE FAILED',gender,str(e),'— preserved previous roster',flush=True)
   status[gender]={**oldstatus,'lastAttempt':date,'error':str(e)}
 if not changed:return status
 # Join new profiles to public daily history using an exact profile URL, not
 # an initial-only name. Rank values remain the match record's saved ranks.
 for file in sorted((DIST/'daily/dates').glob('*.json.gz')):
  year=int(file.name[:4])
  if year not in (2025,2026):continue
  d=json.loads(gzip.decompress(file.read_bytes()))
  for r in d['matches']:
   if r[10]!='singles' or r[6] not in (1,2) or r[5] not in ('completed','retired'):continue
   for side in [0,1]:
    p=d['players'].get(r[3+side],{});gender=p.get('gender') or d['events'][r[2]].get('gender');pid=cross.get(gender,{}).get(p.get('url'))
    if pid not in new_ids.get(gender,set()):continue
    filename,obj,eventObj,eventsets,buckets=rosters[gender];e=d['events'][r[2]];key='te:'+r[2].split('?')[0];level='UTR Series' if 'utr-' in e['url'] else ('ATP Challenger' if e.get('level')=='Challenger' and gender=='men' else e.get('level') or 'ไม่ระบุระดับ');eventsets[year].setdefault(key,{'title':e['title'],'level':level,'host':e.get('country') or e.get('hostName'),'prize':e.get('prize'),'currency':e.get('currency'),'url':e['url'],'resultsSource':BASE})
    opponent=d['players'][r[4-side]];oppId=cross.get(gender,{}).get(opponent.get('url'));ranks=r[13] if len(r)>13 else [];rank=ranks[1-side] if len(ranks)>1-side else None;ages=r[14] if len(r)>14 else [];age=ages[1-side] if len(ages)>1-side else None
    if opponent.get('birthDate'):
     b=dt.date.fromisoformat(opponent['birthDate']);day=dt.date.fromisoformat(d['date']);age=day.year-b.year-((day.month,day.day)<(b.month,b.day))
    win=r[6]==side+1;score=r[7] if r[6]==1 else ' '.join(re.sub(r'^(\d+)-(\d+)(.*)$',r'\2-\1\3',s) for s in r[7].split())
    price=r[8];odds={'player':price[side],'opponent':price[1-side],'date':r[12],'kind':'source_display','source':'tennisexplorer','url':BASE+'/match-detail/?id='+r[0].removeprefix('te-')} if all(price) else None
    own=ranks[side] if len(ranks)>side else None;row=[d['date'],int(r[0].removeprefix('te-')),e['title'],e.get('surface') or '',r[9] or '',opponent.get('name') or '',rank,int(win),score,'R' if r[5]=='retired' else 'W',oppId,False,'event' if rank else 'unknown',key,e.get('venue'),age,d['date'],None,opponent.get('country'),'TennisExplorer',odds,[own,None,'event'] if own else None]
    rows=buckets[year][1][str(pid)]['rows']
    if not any(x[1]==row[1] and x[19]=='TennisExplorer' for x in rows):rows.append(row)
 for gender,(filename,obj,eventObj,eventsets,buckets) in rosters.items():
  key='players' if gender=='women' else 'malePlayers'
  effective=status[gender]['rankDate'];rankYear=int(effective[:4]);month=int(effective[5:7])-1
  if rankYear==2026:
   dateKey='monthlyDates' if gender=='women' else 'maleDates'
   eventObj[dateKey][month]=effective
   for player in obj[key]:
    folder=DIST/('matches' if gender=='women' else 'men/2026/matches');path=folder/(str(player['bucket'])+'.json')
    if player['bucket']=='auto':bucket=buckets[2026][1]
    else:
     if path not in records:records[path]=json.loads(path.read_text())
     bucket=records[path]
    bucket[str(player['id'])]['monthly'][month]=player.get('rank')
  pending[DIST/filename]=''.join('const '+k+'='+encode(v)+';\n' for k,v in obj.items())
  if gender=='women':pending[DIST/'events.js']=''.join('const '+k+'='+encode(v)+';\n' for k,v in eventObj.items())
  for path,bucket in buckets.values():
   for record in bucket.values():record['rows'].sort(key=lambda r:(r[16] or r[0],r[1]),reverse=True)
   pending[path]=encode(bucket)
 for path,bucket in records.items():pending[path]=encode(bucket)
 pending[statuspath]=encode(status);pending[DIST/'roster-meta.js']='window.RallybookRosterMeta='+encode(status)+';\n'
 for path,body in pending.items():
  path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_name(path.name+'.tmp');temp.write_text(body);os.replace(temp,path)
 return status
if __name__=='__main__':refresh('--force' in sys.argv)
