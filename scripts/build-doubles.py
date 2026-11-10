"""Build independent doubles player/team histories from verified dated archives.
IDs use exact profile URLs; team IDs ignore member display order. No singles results.
"""
import bisect,collections,datetime as dt,gzip,hashlib,json,pathlib,re
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'doubles-data';BASE='https://www.tennisexplorer.com'
def canonical(url):return str(url or '').split('?')[0].rstrip('/')+'/'
def identity(url):return hashlib.sha256(canonical(url).encode()).hexdigest()[:20]
def enc(value):return json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()
def save(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);body=enc(value);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(gzip.compress(body,mtime=0) if path.suffix=='.gz' else body);tmp.replace(path)
def match_rank_day(day,time=None,source_day=None):
 candidates=[day]
 if source_day and re.fullmatch(r'20\d\d-\d\d-\d\d',source_day):candidates.append(source_day)
 if time:
  try:candidates.append(dt.datetime.fromisoformat(day+'T'+time+'+07:00').astimezone(dt.timezone.utc).date().isoformat())
  except ValueError:pass
 return min(candidates)

def rank_for(day,url,gender,snapshots,official,today):
 limit=min(day,today);choices=sorted(snapshots.get(gender,{}));i=bisect.bisect_right(choices,limit)-1;base=None
 if i>=0:
  date=choices[i]
  if (dt.date.fromisoformat(limit)-dt.date.fromisoformat(date)).days<=21:
   data=snapshots[gender][date];p=data['players'].get(canonical(url));base={'rank':p['rank'] if p else 0,'date':date,'source':data['source'],'points':p.get('points') if p else None,'provider':'TennisExplorer'} if p or data.get('complete') else None
 if gender=='women':
  for date in sorted(official,reverse=True):
   if date>limit:continue
   if (dt.date.fromisoformat(limit)-dt.date.fromisoformat(date)).days>21:break
   record=official[date].get('players',{}).get(canonical(url))
   if record and (not base or date>=base['date']):return record
 return base

def build():
 today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat();catalog=json.loads((ROOT/'data/profile-catalog.json').read_text())['players'];snapshots=collections.defaultdict(dict)
 for file in (D/'daily/rankings').glob('*-doubles.json.gz'):
  data=json.loads(gzip.decompress(file.read_bytes()))
  if data.get('complete') or data.get('players'):snapshots[data['gender']][data['date']]=data
 dates={g:sorted(v) for g,v in snapshots.items()}
 official={}
 for path in (OUT/'official-rankings').glob('*.json.gz'):
  snapshot=json.loads(gzip.decompress(path.read_bytes()));official[snapshot['date']]=snapshot
 def ranked(url,gender,day):return rank_for(day,url,gender,snapshots,official,today)
 players={};teams={};events={};months=collections.defaultdict(dict);counts=collections.Counter();unknown=[];seen=set()
 for file in sorted((D/'daily/dates').glob('*.json.gz')):
  doc=json.loads(gzip.decompress(file.read_bytes()));day=doc['date'];month=day[:7];year=day[:4]
  for row in doc['matches']:
   if row[10]!='doubles':continue
   if row[0] in seen:raise ValueError('Duplicate doubles match ID '+row[0])
   seen.add(row[0]);event=doc['events'][row[2]];category=row[15] if len(row)>15 else event.get('gender');team_ids=[];rank_sides=[]
   for teamkey in row[3:5]:
    team=doc['players'][teamkey];member_ids=[];ranks=[]
    for member in team.get('members',[]):
     url=canonical(member['url']);pid=identity(url);bio=catalog.get(url,{});gender=member.get('gender') or bio.get('gender') or (category if category in ('men','women') else None)
     person=players.setdefault(pid,{'id':pid,'url':url,'name':member.get('name') or bio.get('name') or url.split('/')[-2],'gender':gender,'country':member.get('country') or bio.get('country'),'birthDate':member.get('birthDate') or bio.get('birthDate'),'months':{},'categories':[]})
     for k in ('country','birthDate','gender'):
      if not person.get(k) and (member.get(k) or bio.get(k)):person[k]=member.get(k) or bio.get(k)
     if len(member.get('name',''))>len(person['name']):person['name']=member['name']
     person['months'].setdefault(year,set()).add(month)
     if category not in person['categories']:person['categories'].append(category)
     member_ids.append(pid);ranks.append(ranked(url,gender,match_rank_day(day,row[1] if row[11]=='Thailand' else None,row[12])))
    if len(member_ids)!=2 or len(set(member_ids))!=2:raise ValueError('No exact two-member team '+row[0])
    tid=identity('|'.join(sorted(players[p]['url'] for p in member_ids)));t=teams.setdefault(tid,{'id':tid,'members':sorted(member_ids),'url':team['url'],'months':{},'categories':[]});t['months'].setdefault(year,set()).add(month)
    if category not in t['categories']:t['categories'].append(category)
    team_ids.append(tid);rank_sides.append({pid:rank for pid,rank in zip(member_ids,ranks)})
   if len(set(team_ids))!=2:raise ValueError('Same doubles team on both sides '+row[0])
   eid=identity(event['url']);events[eid]={k:v for k,v in event.items() if k in ('title','url','country','hostName','level','surface','venue','prize','currency','metadataSource')}
   m={'id':row[0],'date':day,'time':row[1],'event':eid,'teams':team_ids,'status':row[5],'winner':row[6],'score':row[7],'prices':row[8],'round':row[9],'category':category,'ranks':rank_sides,'dateBasis':row[11],'sourceDate':row[12],'source':'https://www.tennisexplorer.com/match-detail/?id='+row[0].removeprefix('te-'),'checkedAt':(row[16] or {}).get('checkedAt') if len(row)>16 else doc.get('updatedAt')}
   months[month][row[0]]=m;counts[category]+=1
   if any(rank is None for side in rank_sides for rank in side.values()):unknown.append(row[0])
 # Add ranked specialists even when no results are retained in this archive.
 for gender,publications in snapshots.items():
  date=max(publications);publication=publications[date]
  for url,p in publication['players'].items():
   url=canonical(url);pid=identity(url);bio=catalog.get(url,{})
   players.setdefault(pid,{'id':pid,'url':url,'name':bio.get('name') or p['name'],'gender':gender,'country':bio.get('country') or p.get('country'),'birthDate':bio.get('birthDate'),'months':{},'categories':[gender]})
 for collection in (players,teams):
  for record in collection.values():record['months']={year:sorted(values) for year,values in record['months'].items()};record['categories']=sorted(c for c in record['categories'] if c)
 native=collections.defaultdict(set);countrymap=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
 for file,key,gender in [('players.js','players','women'),('male-data.js','malePlayers','men')]:
  decl={k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(D/file).read_text())}
  for suffix in ['','25']:
   for p in decl[key+suffix]:
    url=p.get('explorerUrl') or p.get('profileUrl') or ''
    if url.startswith(BASE+'/player/'):
     url=canonical(url);native[url].add((gender,p['id']));pid=identity(url);players.setdefault(pid,{'id':pid,'url':url,'name':p['name'],'gender':gender,'country':p.get('country'),'birthDate':p.get('birthDate'),'categories':[gender],'months':{}})
 for p in players.values():
  known=native.get(p['url'],set())
  if len(known)==1:
   gender,pid=next(iter(known));p['native']={'gender':gender,'id':pid}
  p['countryCode']=countrymap.get(re.sub('[^a-z]','',str(p.get('country') or '').lower()))
  p['ranking']=ranked(p['url'],p.get('gender'),today);p['monthlyRanks']={}
  for year in sorted({m[:4] for m in months}):
   points=[]
   for month in range(1,13):
    prefix=f'{year}-{month:02d}';choices=[date for date in set(dates.get(p.get('gender'),[]))|set(official if p.get('gender')=='women' else []) if date.startswith(prefix) and date<=today]
    rank=ranked(p['url'],p.get('gender'),max(choices)) if choices else None;points.append([rank['rank'],rank['date']] if rank else None)
   p['monthlyRanks'][year]=points
 for month,data in months.items():save(OUT/'months'/(month+'.json.gz'),data)
 index={'builtAt':dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat(),'sourceUpdatedAt':json.loads((D/'daily/index.json').read_text()).get('updatedAt'),'players':players,'teams':teams,'events':events,'years':sorted({m[:4] for m in months},reverse=True),'counts':dict(counts),'matches':sum(counts.values()),'rankUnconfirmedMatches':len(unknown),'publicationSources':{g:{date:data['source'] for date,data in publications.items()} for g,publications in snapshots.items()},'rankingPublications':{g:max(v) for g,v in snapshots.items()},'limitations':['Mixed doubles uses ATP/WTA individual doubles rankings, not a separate mixed ranking.','No singles results are included.','A missing historical publication older than 21 days is unknown, not an unranked player.']}
 for date,snapshot in official.items():index['publicationSources'].setdefault('women',{})[date]='https://www.wtatennis.com/rankings/doubles'
 save(OUT/'index.json.gz',index)
 current={p['url']:{'id':p['id'],'name':p['name'],'gender':p.get('gender'),'ranking':p['ranking']} for p in players.values() if p['url'] in native};(D/'doubles-ranks.js').write_bytes(b'window.rallyDoublesRanks='+enc({'builtAt':index['builtAt'],'players':current})+b';\n')
 save(OUT/'coverage.json',{'builtAt':index['builtAt'],'matches':index['matches'],'counts':dict(counts),'players':len(players),'teams':len(teams),'rankUnconfirmedMatches':len(unknown),'unconfirmedRankMatchIds':unknown})
 print(json.dumps({k:v for k,v in index.items() if k in ('builtAt','matches','counts','rankUnconfirmedMatches','rankingPublications')}),flush=True);return index
if __name__=='__main__':build()
