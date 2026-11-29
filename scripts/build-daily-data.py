"""Build compact daily data and join verified TennisExplorer quotes to player histories.
Inputs: scratch caches populated by explorer-data.py and enrich-schedule.py.
Run with the primary Python runtime. Preserves match results and prior verified prices.
"""
import pathlib,json,re,unicodedata,datetime as dt,collections,runpy,gzip
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';OUT=DIST/'daily';(OUT/'dates').mkdir(parents=True,exist_ok=True);TODAY='2026-11-02';BASE='https://www.tennisexplorer.com'
ns={'re':re,'unicodedata':unicodedata,'datetime':dt,'math':__import__('math')};code=(ROOT/'scripts/import-odds.py').read_text();exec(code[code.index('def norm'):code.index('rosters={')],ns);norm=ns['norm'];match_name=ns['match_name'];scorekey=ns['scorekey']
rosters={}
for f in ['players.js','male-data.js']:
 rosters.update({k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(DIST/f).read_text()) if k in ['players','players25','malePlayers','malePlayers25']})
known_events={}
for file,gender,names in [('male-data.js','men',['maleEvents25','maleEvents']),('events.js','women',['events25','events'])]:
 values={k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(DIST/file).read_text())}
 for year,key in zip([2025,2026],names):known_events[(gender,year)]=values[key]
byid={g:{str(p['id']):p for p in rosters[k]} for g,k in [('men','malePlayers'),('women','players')]};aliases={g:collections.defaultdict(set) for g in byid}
for g,k in [('men','malePlayers'),('women','players')]:
 for key in [k,k+'25']:
  for p in rosters[key]:aliases[g][str(p['id'])].add(p['name'])
identity_evidence=collections.defaultdict(set)
name_rows={g:[(pid,name,norm(name)) for pid,names in values.items() for name in names] for g,values in aliases.items()};resolved={}
profiles={};eventmeta={}
for f in pathlib.Path('/tmp/rally-explorer-meta').glob('*.json'):
 try:r=json.loads(f.read_text())
 except:continue
 if f.name.startswith('player-'):profiles[r['url']]=r
 else:eventmeta[r['url']]=r

def resolve(short,g,url):
 if g not in name_rows:return None
 key=(short,g,url)
 if key in resolved:return resolved[key]
 tokens=short.split();split=next((i for i,t in enumerate(tokens) if '.' in t),None);surname=norm(' '.join(tokens[:split])) if split else norm(short)
 found={pid for pid,name,normal in name_rows[g] if surname in normal and match_name(short,name)}
 if len(found)!=1:
  profile=profiles.get(url,{})
  if profile.get('name'):
   parts=sorted(norm(t) for t in re.split(r'[\s-]+',profile['name']) if norm(t));found={pid for pid,name,normal in name_rows[g] if sorted(norm(t) for t in re.split(r'[\s-]+',name) if norm(t))==parts}
 result=next(iter(found)) if len(found)==1 else None
 if result and profiles.get(url,{}).get('name'):
  full=norm(profiles[url]['name']);parts=re.split(r'[\s-]+',byid[g][result]['name'])
  if full in {norm(' '.join(parts[i:]+parts[:i])) for i in range(len(parts))}:identity_evidence[url].add((g,result))
 resolved[key]=result;return result

def repair_score(score):
 # The v1 cache flattened HTML superscripts (6<sup>5</sup> became 65).
 # In current tiebreak sets, restore the 6 and its superscript points.
 def fix(m):
  a,b=m[1],m[2]
  if len(a)>1 and a.startswith('6') and b=='7':return '6-7('+a[1:]+')'
  if len(b)>1 and b.startswith('6') and a=='7':return '7-6('+b[1:]+')'
  return a+'-'+b
 return re.sub(r'(\d+)-(\d+)',fix,score)
def flipped(s):return ' '.join(re.sub(r'^(\d+)-(\d+)(.*)$',r'\2-\1\3',x) for x in s.split())
def day(s):return dt.date.fromisoformat(s[:10])
def player_key(p):return p['url'].removeprefix(BASE).strip('/')
def event_key(e):return e['url'].removeprefix(BASE).strip('/')
def upgrade_event(e):
 e=dict(e)
 if e.get('eventIdentity')=='unlinked_source_group':return e
 meta=eventmeta.get(e['url'],{});e['url']=e['url'].split('?')[0]
 if e['title'].lower() in ['australian open','french open','wimbledon','us open']:e['level']='Grand Slam'
 for k in ['surface','prize','currency','venue','hostName']:
  if meta.get(k) is not None:e[k]=meta[k]
 pts=meta.get('winnerPoints')
 if e['level']=='Challenger' and pts in [50,75,100,125,175]:e['level']='ATP Challenger '+str(pts)
 elif e['level'] in ['ATP','WTA'] and pts in [125,250,500,1000]:e['level']+=' '+str(pts)
 elif pts==2000:e['level']='Grand Slam'
 return e
# A page can include a few unfinished matches from the preceding source date.
records={};loaded=[]
for f in sorted(pathlib.Path('/tmp/rally-explorer-cache').glob('*.json')):
 try:blob=json.loads(f.read_text())
 except:continue
 loaded.append(blob['requestedDate'])
 for r in blob['matches']:
  r['score']=repair_score(r['score']);r['round']=eventmeta.get(r['tournament']['url'],{}).get('rounds',{}).get(r['id']) or r.get('round');r['tournament']=upgrade_event(r['tournament'])
  if r['date']<TODAY and r['status'] in ['live','scheduled']:r['status']='unconfirmed'
  priority=lambda x:({'completed':4,'retired':3,'walkover':3,'live':2,'unconfirmed':1,'scheduled':0}.get(x['status'],0),len(x.get('score','')))
  if r['id'] not in records or priority(r)>=priority(records[r['id']]):records[r['id']]=r
print('Daily unique records',len(records),flush=True)
players={};events={};byplayer=collections.defaultdict(list)
for r in records.values():
 g=r['tournament']['gender'];events[event_key(r['tournament'])]=r['tournament'];r['ranks']=[None,None];r['ages']=[None,None]
 for side,p in enumerate(r['players']):
  key=player_key(p);pid=resolve(p['name'],g,p['url']) if r['discipline']=='singles' else None;p['id']=int(pid) if pid else None
  known=byid.get(g,{}).get(pid,{});profile=profiles.get(p['url'],{})
  if key not in players:
   players[key]={'name':known.get('name') or profile.get('name') or p['name'],'sourceName':p['name'],'url':p['url'],'id':p['id'],'gender':g,'country':known.get('country') or profile.get('countryName'),'birthDate':profile.get('birthDate'),'snapshotAge':known.get('age'),'ageDate':'2026-11-01','rank':profile.get('rank') or known.get('rank'),'rankDate':TODAY if profile.get('rank') else '2026-10-26'}
  if pid and r['discipline']=='singles':byplayer[(g,pid)].append((r,side))
# Source quotes are matched with both player identities, played-set score and dates.
added=0;covered=collections.Counter();season_report={}
for g,year,folder in [('men',2025,'men/2025/matches'),('men',2026,'men/2026/matches'),('women',2025,'2025/matches'),('women',2026,'matches')]:
 new=total=count=0
 for f in (DIST/folder).glob('*.json'):
  bucket=json.loads(f.read_text());changed=False
  for pid,d in bucket.items():
   own=byid[g].get(pid,{})
   if not own:continue
   for row in d['rows']:
    count+=1;existing=len(row)>20 and bool(row[20]);candidates=[];base=day(row[16] or (row[20]['date'] if existing else row[0]));exact=bool(row[16]) or (len(row)>19 and row[19]=='TennisMyLife') or existing
    for rec,side in byplayer.get((g,pid),[]):
     delta=(day(rec['sourceDate'])-base).days
     if abs(delta)>(1 if exact else 16):continue
     opponent=rec['players'][1-side]
     if row[10] is not None and opponent['id'] is not None:
      if str(row[10])!=str(opponent['id']):continue
     elif not match_name(opponent['name'],row[5]):continue
     winner=side+1 if row[7] else 2-side
     if rec['winner'] and rec['winner']!=winner:continue
     expected=rec['score'] if winner==1 else flipped(rec['score'])
     if scorekey(expected)!=scorekey(row[8]):continue
     candidates.append((rec,side))
    if len(candidates)!=1:
     total+=existing;continue
    rec,side=candidates[0]
    identity_evidence[rec['players'][side]['url']].add((g,pid))
    if row[10] is not None and str(row[10]) in byid[g]:identity_evidence[rec['players'][1-side]['url']].add((g,str(row[10])))
    rec['ranks'][1-side]=row[6];rec['ages'][1-side]=row[15]
    if not rec.get('round') and row[4] not in ['ไม่ระบุ','',None]:rec['round']=row[4]
    event=events[event_key(rec['tournament'])]
    if not event.get('surface') and row[3] in ['HARD','CLAY','GRASS','CARPET']:event['surface']=row[3]
    original=known_events[(g,year)].get(row[13],{})
    for field in ['prize','currency','venue']:
     if not event.get(field) and original.get(field):
      event[field]=original[field]
      if field=='prize':event['moneySource']=original.get('url')
    if not event.get('prize') and original.get('prize'):event['moneySource']=original.get('url')
    if original.get('scope') and not event.get('scope'):event['scope']=original['scope']
    if event.get('level') in ['ATP','WTA','ITF','Challenger'] and original.get('level') and not original['level'].startswith('ATP Challenger ('):event['level']=original['level']
    rec['tournament']=event
    if not existing and all(rec['prices']):
     while len(row)<21:row.append(None)
     row[20]={'player':rec['prices'][side],'opponent':rec['prices'][1-side],'date':rec['sourceDate'],'matchId':rec['id'],'source':'tennisexplorer','kind':'source_display','url':rec['source'],'observedAt':TODAY};new+=1;changed=True
    total+=int(existing or all(rec['prices']))
   d['oddsCoverage']={'priced':sum(len(r)>20 and bool(r[20]) for r in d['rows']),'total':len(d['rows'])}
  f.write_text(json.dumps(bucket,ensure_ascii=False,separators=(',',':')))
 season_report[f'{g}-{year}']={'newPlayerRows':new,'pricedPlayerRows':total,'resultRows':count};added+=new
 print(g,year,'new prices',new,'total prices',total,flush=True)
# Never bind new history or a profile link using an abbreviated name alone.
# Full-name profiles and uniquely matched existing results establish stable URL identity.
verified={url:next(iter(values)) for url,values in identity_evidence.items() if len(values)==1}
for key,entry in players.items():
 identity=verified.get(entry['url']);profile=profiles.get(entry['url'],{});known=byid[identity[0]].get(identity[1],{}) if identity else {}
 entry.update(id=int(identity[1]) if identity else None,gender=identity[0] if identity else entry['gender'],name=known.get('name') or profile.get('name') or entry.get('sourceName') or entry['name'],country=known.get('country') or profile.get('countryName'),snapshotAge=known.get('age'),rank=profile.get('rank') or known.get('rank'),rankDate=TODAY if profile.get('rank') else '2026-10-26')
for rec in records.values():
 genders=set()
 for participant in rec['players']:
  identity=verified.get(participant['url']);participant['id']=int(identity[1]) if identity else None
  if identity:genders.add(identity[0])
 rec['gender']=next(iter(genders)) if len(genders)==1 and rec['discipline']=='singles' else rec['tournament']['gender']
rejected=0
for g,year,folder in [('men',2025,'men/2025/matches'),('men',2026,'men/2026/matches'),('women',2025,'2025/matches'),('women',2026,'matches')]:
 for f in (DIST/folder).glob('*.json'):
  bucket=json.loads(f.read_text())
  for pid,data in bucket.items():
   for row in data['rows']:
    if len(row)<=20 or not row[20] or row[20]['source']!='tennisexplorer':continue
    rec=records[row[20]['matchId']];sides=[i for i,p in enumerate(rec['players']) if verified.get(p['url'])==(g,pid)]
    if len(sides)!=1 or [row[20]['player'],row[20]['opponent']]!=[rec['prices'][sides[0]],rec['prices'][1-sides[0]]]:row[20]=None;rejected+=1
  f.write_text(json.dumps(bucket,ensure_ascii=False,separators=(',',':')))
print('Verified source player identities',len(verified),'ambiguous price bindings removed',rejected,flush=True)
# Complete remaining quote joins using the now-verified source URL identities.
trusted_by_player=collections.defaultdict(list)
for rec in records.values():
 if rec['discipline']=='singles' and all(rec['prices']):
  for side,participant in enumerate(rec['players']):
   identity=verified.get(participant['url'])
   if identity:trusted_by_player[identity].append((rec,side))
secondary_prices=0
for g,year,folder in [('men',2025,'men/2025/matches'),('men',2026,'men/2026/matches'),('women',2025,'2025/matches'),('women',2026,'matches')]:
 for f in (DIST/folder).glob('*.json'):
  bucket=json.loads(f.read_text())
  for pid,data in bucket.items():
   for row in data['rows']:
    if len(row)>20 and row[20]:continue
    found=[];base=day(row[16] or row[0]);exact=bool(row[16]) or (len(row)>19 and row[19]=='TennisMyLife')
    for rec,side in trusted_by_player.get((g,pid),[]):
     if abs((day(rec['sourceDate'])-base).days)>(1 if exact else 16):continue
     opponent=rec['players'][1-side]
     if row[10] is not None:
      if opponent['id']!=row[10]:continue
     elif not match_name(opponent['name'],row[5]):continue
     winner=side+1 if row[7] else 2-side
     if rec['winner'] and rec['winner']!=winner:continue
     if scorekey(rec['score'] if winner==1 else flipped(rec['score']))!=scorekey(row[8]):continue
     found.append((rec,side))
    if len(found)!=1:continue
    rec,side=found[0]
    while len(row)<21:row.append(None)
    row[20]={'player':rec['prices'][side],'opponent':rec['prices'][1-side],'date':rec['sourceDate'],'matchId':rec['id'],'source':'tennisexplorer','kind':'source_display','url':rec['source'],'observedAt':TODAY};secondary_prices+=1
  f.write_text(json.dumps(bucket,ensure_ascii=False,separators=(',',':')))
added+=secondary_prices
print('Additional prices from verified identities',secondary_prices,flush=True)
def finish_bo3(score):
 wins=[0,0]
 for token in score.split():
  m=re.fullmatch(r'\[?(\d+)\]?-(?:\[)?(\d+)\]?(?:\(\d+\))?',token)
  if not m:continue
  a,b=map(int,m.groups()[:2]);high,low=max(a,b),min(a,b)
  if (high==6 and low<=4) or (high==7 and low in [5,6]) or (high>=10 and high-low>=2):wins[0 if a>b else 1]+=1
 return (1 if wins[0]>wins[1] else 2) if max(wins)>=2 else None
for rec in records.values():
 qualifying=bool(re.match(r'^Q(?:[123]|-)',rec.get('round') or '')) or (rec.get('round') or '').startswith('คัดเลือก')
 if rec['status'] in ['unconfirmed','live'] and (rec['discipline']=='doubles' or qualifying):
  final=finish_bo3(rec['score'])
  if final:rec['winner']=final;rec['status']='completed'
# Add newly confirmed singles results to the current-year player histories.
# Existing rows remain authoritative; an opponent/date collision is not inserted again.
all_constants={}
for filename in ['male-data.js','events.js']:
 all_constants[filename]=[(key,json.loads(value)) for key,value in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(DIST/filename).read_text())]
new_results=collections.Counter()
for g,eventfile,eventname,folder in [('men','male-data.js','maleEvents','men/2026/matches'),('women','events.js','events','matches')]:
 eventmap=next(v for k,v in all_constants[eventfile] if k==eventname)
 buckets={f.stem:json.loads(f.read_text()) for f in (DIST/folder).glob('*.json')}
 for rec in sorted(records.values(),key=lambda r:r['sourceDate']):
  if rec['discipline']!='singles' or rec.get('gender',rec['tournament']['gender'])!=g or not rec['sourceDate'].startswith('2026') or rec['sourceDate']>TODAY or rec['status']!='completed' or not rec['winner'] or not rec['score']:continue
  e=events[event_key(rec['tournament'])];rec['tournament']=e;eid='te-'+event_key(e);score=rec['score'] if rec['winner']==1 else flipped(rec['score'])
  for side,participant in enumerate(rec['players']):
   pid=str(participant['id']) if participant['id'] else None;player=byid[g].get(pid)
   if not player:continue
   data=buckets[str(player['bucket'])][pid];opponent=rec['players'][1-side];current=day(rec['sourceDate']);collision=False
   for row in data['rows']:
    exact=bool(row[16]) or (len(row)>19 and row[19]=='TennisMyLife')
    if abs((current-day(row[16] or row[0])).days)>(1 if exact else 16):continue
    same=str(row[10])==str(opponent['id']) if row[10] is not None and opponent['id'] is not None else match_name(opponent['name'],row[5])
    if same:collision=True;break
   if collision:continue
   if eid not in eventmap:eventmap[eid]={'title':e['title'],'host':e.get('country') or e.get('hostName'),'level':e['level'],'prize':e.get('prize'),'currency':e.get('currency'),'url':e['url'],'scope':'ตามหน้ารายการของ TennisExplorer'}
   opponent_profile=players[player_key(opponent)];age=None
   if opponent_profile.get('birthDate'):
    born=day(opponent_profile['birthDate']);age=current.year-born.year-((current.month,current.day)<(born.month,born.day))
   odds={'player':rec['prices'][side],'opponent':rec['prices'][1-side],'date':rec['sourceDate'],'matchId':rec['id'],'source':'tennisexplorer','kind':'source_display','url':rec['source'],'observedAt':TODAY} if all(rec['prices']) else None
   row=[rec['sourceDate'],int(rec['id'].removeprefix('te-')),e['title'],e.get('surface') or '',rec['round'] or 'ไม่ระบุ',opponent_profile['name'],rec['ranks'][1-side],int(rec['winner']==side+1),score,'W',opponent['id'],False,'event' if rec['ranks'][1-side] else 'unknown',eid,e.get('venue'),age,rec['sourceDate'],None,opponent_profile.get('country'),'TennisExplorer',odds]
   data['rows'].append(row);new_results[g]+=1
 for bid,bucket in buckets.items():
  for data in bucket.values():
   data['rows'].sort(key=lambda r:(r[16] or r[0],r[1]),reverse=True);data['oddsCoverage']={'priced':sum(len(r)>20 and bool(r[20]) for r in data['rows']),'total':len(data['rows'])}
  (DIST/folder/(bid+'.json')).write_text(json.dumps(bucket,ensure_ascii=False,separators=(',',':')))
 (DIST/eventfile).write_text(''.join('const '+k+'='+json.dumps(v,ensure_ascii=False,separators=(',',':'))+';\n' for k,v in all_constants[eventfile]))
 print(g,'new completed singles player rows',new_results[g],flush=True)
# Serialize shared dictionaries only once. Daily files hold compact match tuples.
dates=collections.defaultdict(list);future=collections.defaultdict(list)
for r in records.values():
 keys=[player_key(p) for p in r['players']];row=[r['id'],r['time'],event_key(r['tournament']),*keys,r['status'],r['winner'],r['score'],r['prices'],r['round'],r['discipline'],r['dateBasis'],r['sourceDate'],r['ranks'],r['ages'],r.get('gender',r['tournament']['gender'])];dates[r['date']].append(row)
 if TODAY<=r['date'] and r['status'] in ['scheduled','live','unconfirmed']:
  for p in r['players']:
   if p['id'] and r['discipline']=='singles':future[(p['id'],r.get('gender',r['tournament']['gender']))].append([r['date'],row])
for date,rows in dates.items():
 rows.sort(key=lambda r:(r[1] or '99:99',events[r[2]]['title'],players[r[3]]['name']))
 payload=json.dumps({'date':date,'asOf':TODAY,'matches':rows,'players':{k:players[k] for r in rows for k in [r[3],r[4]]},'events':{r[2]:events[r[2]] for r in rows}},ensure_ascii=False,separators=(',',':')).encode('utf-8')
 (OUT/'dates'/f'{date}.json.gz').write_bytes(gzip.compress(payload,compresslevel=6,mtime=0))
for old_file in (OUT/'dates').glob('*.json'):old_file.unlink()
future_rows=[row for matches in future.values() for date,row in matches]

registry={'asOf':TODAY,'players':{k:players[k] for r in future_rows for k in [r[3],r[4]]},'events':{r[2]:events[r[2]] for r in future_rows},'source':BASE};(OUT/'upcoming-registry.json').write_text(json.dumps(registry,ensure_ascii=False,separators=(',',':')))
if (OUT/'registry.json').exists():(OUT/'registry.json').unlink()
index={'asOf':TODAY,'timezone':'Asia/Bangkok','source':BASE,'dateBasis':'Known start times converted from Europe/Berlin to Asia/Bangkok; unknown times retain source date','dates':{date:{'matches':len(rows),'priced':sum(all(r[8]) for r in rows),'tournaments':len(set(r[2] for r in rows))} for date,rows in sorted(dates.items())},'importedPages':len(loaded),'requestedRange':[min(loaded),max(loaded)],'newHistoryPrices':added,'newHistoryResults':dict(new_results),'historyCoverage':season_report}
(OUT/'index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2));(OUT/'upcoming.json').write_text(json.dumps({g:{str(pid):rows for (pid,gender),rows in future.items() if gender==g} for g in ['men','women']},ensure_ascii=False,separators=(',',':')))
# Official/published entry lists remain declarations, separate from scheduled matches.
entries=json.loads((DIST/'men/2026/entries.json').read_text());calendar={}
for g in ['men','women']:
 path=pathlib.Path('/tmp/rally-calendar-'+g)
 if not path.exists():continue
 doc=html.parse(str(path))
 for row in doc.xpath('//table[contains(@class,"result")]//tr'):
  a=row.xpath('./th[contains(@class,"t-name")]//a');datecell=row.xpath('./td[contains(@class,"shortdate")]')
  if not a or not datecell:continue
  date=re.sub(r'\s+','',datecell[0].text_content());m=re.fullmatch(r'(\d{2})\.(\d{2})\.(\d{4})',date)
  if not m:continue
  date=f'{m[3]}-{m[2]}-{m[1]}'
  if date<'2026-10-26':continue
  url=(BASE+a[0].get('href')).split('?')[0];title=' '.join(a[0].text_content().split());inner=a[0].xpath('.//*[@title]/@title');title=inner[0] if inner else title
  srf=row.xpath('./td[contains(@class,"s-color")]//span/@title');srf=srf[0].upper() if srf else None;cells=row.xpath('./td[@class="tr"]');money=' '.join(cells[0].text_content().split()) if cells else '';amount=re.search(r'([\d, .]+)\s*([$€£])',money)
  calendar[url]={'date':date,'title':title,'gender':g,'level':'ITF' if 'itf' in title.lower() else 'Challenger' if 'chall' in title.lower() else 'ATP' if g=='men' else 'WTA','surface':'HARD' if srf=='INDOORS' else srf,'venue':'I' if srf=='INDOORS' else None,'prize':float(amount[1].replace(',','').replace(' ','')) if amount else None,'currency':{'$':'USD','€':'EUR','£':'GBP'}[amount[2]] if amount else None,'url':url,'status':'calendar','hostName':eventmeta.get(url,{}).get('hostName')}
for event in events.values():
 url=event['url'];ds=[d for d,rs in dates.items() if d>=TODAY and any(events[r[2]]['url']==url for r in rs)]
 if ds and url not in calendar:calendar[url]={**event,'date':min(ds),'status':'published_matches'}
for es in entries['players'].values():
 for e in es:
  title=e['tournament']
  clean=lambda value:norm(value).replace('rolex','').replace('masters','').replace('challenger','').replace('chall','')
  if any(c['gender']=='men' and c['date']==e['date'] and clean(c['title'])==clean(title) for c in calendar.values()):continue
  key=e['source']+'#'+norm(title);calendar[key]={'date':e['date'],'title':title,'gender':'men','level':e.get('level'),'surface':e.get('surface'),'prize':None,'currency':None,'url':e['source'],'status':'entry_list'}
(OUT/'tournaments.json').write_text(json.dumps({'asOf':TODAY,'events':sorted(calendar.values(),key=lambda e:(e['date'],e['title'])),'entries':entries['players']},ensure_ascii=False,separators=(',',':')))
(DIST/'odds-coverage-extra.json').write_text(json.dumps({'source':BASE,'importedOn':TODAY,'newPlayerRows':added,'coverage':season_report,'rule':'Two player identities, result side, played-set score and date; ambiguous records excluded. Existing prices preserved. Displayed source quotes are not labelled closing or best prices.'},ensure_ascii=False,indent=2))
print(json.dumps({'dates':len(dates),'records':len(records),'players':len(players),'events':len(events),'futurePlayerKeys':len(future),'calendar':len(calendar),'newHistoryPrices':added},ensure_ascii=False),flush=True)
