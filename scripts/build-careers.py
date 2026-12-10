"""Annual individual tournament ledgers; observed match dates are not event dates."""
import collections,datetime,gzip,hashlib,json,pathlib,re,unicodedata
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'careers'
def canon(u):return str(u or '').split('?')[0].rstrip('/')+'/'
def ident(u):return hashlib.sha256(canon(u).encode()).hexdigest()[:20]
def save(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(gzip.compress(json.dumps(v,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
def declarations(f):return {k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',f.read_text())}
ROUND={'F':100,'SF':90,'QF':80,'R16':70,'R32':60,'R64':50,'R128':40,'RR':30,'Q3':23,'Q2':22,'Q1':21}
def result(records):
 known=[r for r in records if r['round'] in ROUND and r['played']]
 if not known:return 'ยังไม่ยืนยันรอบ' if any(r['played'] for r in records) else 'มีคู่แข่งขันประกาศ · ยังไม่ยืนยันการลงแข่ง'
 top=max(known,key=lambda r:ROUND[r['round']]);round=top['round']
 if round=='F' and top['winner'] is True and top['status']=='completed':return 'แชมป์ (ยืนยันผลรอบชิง)'
 if round=='F' and top['winner'] is False and top['status'] in ['completed','retired']:return 'รองแชมป์'
 labels={'F':'รอบชิงชนะเลิศ','SF':'รอบรองชนะเลิศ','QF':'รอบก่อนรองชนะเลิศ','RR':'รอบแบ่งกลุ่ม','Q1':'คัดเลือกรอบ 1','Q2':'คัดเลือกรอบ 2','Q3':'คัดเลือกรอบ 3'}
 return labels.get(round,round)+' · รอบสูงสุดที่ยืนยันในคลัง'
def totals(records):
 finished=[r for r in records if r['status'] in ['completed','retired'] and r['winner'] is not None and r['played']]
 wins=sum(r['winner'] is True for r in finished)
 return {'finished':len(finished),'wins':wins,'losses':len(finished)-wins,'walkovers':sum(r['status']=='walkover' for r in records),'unresolved':sum(r['status'] not in ['completed','retired','walkover','cancelled'] or r['status'] in ['completed','retired'] and (r['winner'] is None or not r['played']) for r in records)}
def event_metadata_coverage(events):
 """Count distinct event identities, not matches, players or entry-list URLs."""
 fields=('level','surface','prize','currency','prizeWithCurrency','country','venue','startDate','endDate')
 def valid_date(v):
  if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):return False
  try:datetime.date.fromisoformat(v);return True
  except ValueError:return False
 def valid(k,e):
  v=e.get(k)
  if k=='surface':return isinstance(v,str) and v.upper() in ('HARD','CLAY','GRASS','CARPET')
  if k=='prize':return type(v) in (int,float) and 0<v<1e12
  if k=='currency':return isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{3}',v))
  if k=='prizeWithCurrency':return valid('prize',e) and valid('currency',e)
  if k=='country':return isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{2}',v))
  if k=='venue':return v in ('I','O')
  if k in ('startDate','endDate'):return valid_date(v) and (k!='endDate' or not valid_date(e.get('startDate')) or e['startDate']<=v)
  return isinstance(v,str) and bool(v.strip()) and v.strip().upper() not in ('UNKNOWN','MIXED','-','N/A')
 def empty():return {'events':0,'available':dict.fromkeys(fields,0)}
 total=empty();by_level={};excluded=0
 for u,e in events.items():
  if not isinstance(e,dict) or not re.fullmatch(r'https://www\.tennisexplorer\.com/[^/]+/\d{4}/(?:atp-men|wta-women)/',u):
   excluded+=1;continue
  group=e['level'] if valid('level',e) else 'Unknown'
  for bucket in (total,by_level.setdefault(group,empty())):
   bucket['events']+=1
   for k in fields:bucket['available'][k]+=int(valid(k,e))
 for bucket in (total,*by_level.values()):
  n=bucket['events'];bucket['missing']={k:n-v for k,v in bucket['available'].items()}
  bucket['coveragePct']={k:round(100*v/n,2) if n else None for k,v in bucket['available'].items()}
 return {'total':total,'byLevel':by_level,'excludedNonEventKeys':excluded,'scope':'distinct explicit TennisExplorer event-year-tour URLs in career metadata; not prize earnings or match coverage; unknown values excluded'}
def retain_event_metadata(events,previous):
 """Recover omitted metadata only from the exact prior event URL and hash."""
 fields=('surface','country','venue','prize','currency')
 counts=dict.fromkeys(fields,0);profiles=0
 def blank(v):return v is None or v==''
 def valid(k,v):
  if k=='surface':return isinstance(v,str) and v.upper() in ('HARD','CLAY','GRASS','CARPET')
  if k=='country':return isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{2}',v))
  if k=='venue':return v in ('I','O')
  if k=='prize':return type(v) in (int,float) and 0<v<1e12
  return isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{3}',v))
 for u,e in events.items():
  if not re.fullmatch(r'https://www\.tennisexplorer\.com/[^/]+/\d{4}/(?:atp-men|wta-women)/',u) or canon(e.get('url'))!=u:continue
  old=previous.get(ident(u),{})
  if not isinstance(old,dict) or canon(old.get('url'))!=u:continue
  # Require the prior value to be attributable to the exact event page.
  sources=old.get('retainedMetadataFields') or {}
  if not isinstance(sources,dict):sources={}
  def proven(k):return canon(sources.get(k) or old.get('metadataSource'))==u
  carried=[]
  for k in ('surface','country','venue'):
   if blank(e.get(k)) and proven(k) and valid(k,old.get(k)):
    e[k]=old[k];carried.append(k)
  # Prize amount and currency are a single observation: do not combine mismatched values.
  if proven('prize') and proven('currency') and valid('prize',old.get('prize')) and valid('currency',old.get('currency')):
   if all(blank(e.get(k)) or e.get(k)==old[k] for k in ('prize','currency')):
    for k in ('prize','currency'):
     if blank(e.get(k)):e[k]=old[k];carried.append(k)
  if carried:
   profiles+=1
   origins=e.setdefault('retainedMetadataFields',{})
   for k in carried:counts[k]+=1;origins[k]=u
 return {'events':profiles,'fields':counts,'scope':'omitted fields from exact prior event URL and hash with event-page source; prize and currency paired'}

def event_country_code(v,codes):
 if not isinstance(v,str) or not re.fullmatch(r"[\w .’'-]+",v.strip(),re.UNICODE) or any(ch.isdigit() for ch in v):return None
 key=''.join(ch for ch in unicodedata.normalize('NFKD',v).lower() if ch.isascii() and ch.isalpha())
 # Older retained mapping keys may have removed accented letters instead of transliterating them.
 legacy=''.join(ch for ch in v.lower() if ch.isascii() and ch.isalpha())
 options={codes[k] for k in (key,legacy) if isinstance(codes.get(k),str)}
 code=next(iter(options)) if len(options)==1 else None
 return code if isinstance(code,str) and re.fullmatch(r'[A-Z]{2}',code) else None

def normalize_event_country(events,codes):
 """Normalize explicit retained country values; conflicting host labels block changes."""
 report={'eligibleEvents':0,'normalized':0,'conflicting':0,'unmapped':0,'byLevel':{}}
 for u,e in events.items():
  if not re.fullmatch(r'https://www\.tennisexplorer\.com/[^/]+/\d{4}/(?:atp-men|wta-women)/',u) or canon(e.get('url'))!=u:continue
  raw=e.get('country')
  if not isinstance(raw,str) or not raw.strip():continue
  report['eligibleEvents']+=1
  code=event_country_code(raw,codes)
  if not code:report['unmapped']+=1;continue
  hosts={v for k in ('host','hostName') if (v:=event_country_code(e.get(k),codes))}
  if hosts-{code}:report['conflicting']+=1;continue
  if raw==code:continue
  e['country']=code
  e.setdefault('recoveredMetadataFields',{})['country']={'source':u,'basis':'normalized explicit retained country field','original':raw}
  report['normalized']+=1
  level=e.get('level') or 'Unknown'
  report['byLevel'][level]=report['byLevel'].get(level,0)+1
 return report

def recover_event_country(events,codes):
 """Normalize an explicitly recorded host country, never infer it from the event title."""
 report={'eligibleEvents':0,'recovered':0,'conflicting':0,'unmapped':0,'byLevel':{}}
 for u,e in events.items():
  if not re.fullmatch(r'https://www\.tennisexplorer\.com/[^/]+/\d{4}/(?:atp-men|wta-women)/',u) or canon(e.get('url'))!=u or canon(e.get('metadataSource'))!=u:continue
  host=e.get('hostName')
  if not isinstance(host,str) or not host.strip():continue
  report['eligibleEvents']+=1
  code=event_country_code(host,codes)
  if not code:report['unmapped']+=1;continue
  country=e.get('country')
  if country not in (None,''):
   if event_country_code(country,codes)!=code:report['conflicting']+=1
   continue
  e['country']=code
  e.setdefault('recoveredMetadataFields',{})['country']={'source':u,'basis':'explicit hostName mapped to country code'}
  report['recovered']+=1
  level=e.get('level') or 'Unknown'
  report['byLevel'][level]=report['byLevel'].get(level,0)+1
 return report

def recover_country_from_host_suffix(events,codes):
 """Use only explicitly delimited host-country suffixes, not tournament titles or city guesses."""
 report={'eligibleEvents':0,'recovered':0,'conflicting':0,'unmapped':0,'byLevel':{}}
 def suffix(v):
  if not isinstance(v,str) or ',' not in v:return None
  parts=[p.strip() for p in v.split(',')]
  if not all(parts) or len(parts)>3:return None
  # The retained host column may be "CA, UNITED STATES" or "Doha, Qatar".
  # Require a full country name or three-letter code, never a two-letter region suffix.
  last=parts[-1]
  if len(last)<3:return None
  code=event_country_code(last,codes)
  if not code:return None
  # Reject other independently recognizable full country names in the prefix.
  if any(len(p)>2 and (other:=event_country_code(p,codes)) and other!=code for p in parts[:-1]):return None
  return code
 for u,e in events.items():
  if not re.fullmatch(r'https://www\.tennisexplorer\.com/[^/]+/\d{4}/(?:atp-men|wta-women)/',u) or canon(e.get('url'))!=u:continue
  raw=e.get('country')
  if event_country_code(raw,codes):continue
  fields={k:e.get(k) for k in ('country','host','hostName')}
  if not any(isinstance(v,str) and ',' in v for v in fields.values()):continue
  report['eligibleEvents']+=1
  matches={k:code for k,v in fields.items() if (code:=suffix(v))}
  if not matches:report['unmapped']+=1;continue
  evidence=set(matches.values())|{code for v in fields.values() if (code:=event_country_code(v,codes))}
  if len(evidence)!=1:report['conflicting']+=1;continue
  # Do not replace an unrelated nonempty country value with a host suffix.
  if raw not in (None,'') and 'country' not in matches:report['conflicting']+=1;continue
  code=next(iter(evidence));e['country']=code
  e.setdefault('recoveredMetadataFields',{})['country']={'source':u,'basis':'explicit delimited host-country suffix','original':raw,'evidence':{k:fields[k] for k in matches}}
  report['recovered']+=1
  level=e.get('level') or 'Unknown'
  report['byLevel'][level]=report['byLevel'].get(level,0)+1
 return report

def recover_calendar_dates(events,calendar):
 """Recover explicit calendar dates by exact event URL; never use last played match as end date."""
 report={'eligibleEvents':0,'recoveredEvents':0,'fields':{'startDate':0,'endDate':0},'conflictingEvents':0}
 def valid(v):
  if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):return False
  try:datetime.date.fromisoformat(v);return True
  except ValueError:return False
 observations={}
 for row in calendar:
  if not isinstance(row,dict) or row.get('status')!='calendar' or row.get('origin')=='entry_snapshot':continue
  u=canon(row.get('url'))
  if u not in events or not re.fullmatch(r'https://www\.tennisexplorer\.com/[^/]+/\d{4}/(?:atp-men|wta-women)/',u):continue
  start,end=row.get('startDate'),row.get('endDate')
  if not valid(start) or start[:4]!=u.split('/')[-3]:continue
  if row.get('dateBasis') not in ('calendar','official_calendar'):continue
  if end not in (None,'') and (not valid(end) or end<start):continue
  values={'startDate':start}
  if valid(end) and row.get('endDateBasis')=='official_calendar':values['endDate']=end
  if 'endDate' in values and not str(row.get('metadataSource','')).startswith('https://api.wtatennis.com/tennis/tournaments?'):values.pop('endDate')
  observations.setdefault(u,[]).append(values)
 for u,rows in observations.items():
  e=events[u]
  if canon(e.get('url'))!=u:continue
  report['eligibleEvents']+=1
  combined={k:{r[k] for r in rows if k in r} for k in ('startDate','endDate')}
  if any(len(v)>1 for v in combined.values()):report['conflictingEvents']+=1;continue
  values={k:next(iter(v)) for k,v in combined.items() if v}
  if any(e.get(k) not in (None,'',v) for k,v in values.items()):report['conflictingEvents']+=1;continue
  start=e.get('startDate') or values.get('startDate');end=e.get('endDate') or values.get('endDate')
  if end not in (None,'') and (not valid(end) or not valid(start) or end<start):report['conflictingEvents']+=1;continue
  changed=False
  for k,v in values.items():
   if e.get(k) in (None,''):
    e[k]=v;changed=True;report['fields'][k]+=1
    e.setdefault('recoveredMetadataFields',{})[k]={'source':u,'basis':'exact retained calendar event'}
    if k=='endDate':e['endDateBasis']='official_calendar'
    elif k=='startDate':e['dateBasis']='calendar'
  report['recoveredEvents']+=int(changed)
 return report

def observed_event_activity(events,shards,today):
 """Aggregate actual played-match dates from daily-linked references only.
 Never reinterpret observed activity as official tournament start/end."""
 from collections import defaultdict
 event_keys={ident(u):u for u,e in events.items() if isinstance(e,dict) and canon(e.get('url'))==u and re.fullmatch(r'https://www\.tennisexplorer\.com/[^/]+/\d{4}/(?:atp-men|wta-women)/',u)}
 seen=defaultdict(dict);conflicts=set()
 for rows in shards:
  if not isinstance(rows,dict):continue
  for pid,groups in rows.items():
   if not isinstance(groups,dict):continue
   for key,refs in groups.items():
    if not isinstance(key,str) or not isinstance(refs,list):continue
    event_id=key.split(':',1)[0]
    if event_id not in event_keys:continue
    for ref in refs:
     # Rich native references may use event dates rather than match dates.
     if not isinstance(ref,list) or len(ref)!=2:continue
     mid,day=ref
     if not isinstance(mid,str) or not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day):continue
     try:d=datetime.date.fromisoformat(day)
     except ValueError:continue
     if d>today:continue
     # A daily reference alone is not proof of play; checked below using source matches.
     prior=seen[event_id].get(mid)
     if prior is not None and prior!=day:conflicts.add((event_id,mid))
     seen[event_id][mid]=day
 return event_keys,seen,conflicts

def attach_observed_event_dates(events,detail_shards,played_matches,today):
 """Count verified played daily references, deduplicated by match ID."""
 event_keys,seen,conflicts=observed_event_activity(events,detail_shards,today)
 report={'eligibleEvents':len(event_keys),'eventsWithActivity':0,'uniqueMatchReferences':0,'conflictingReferences':len(conflicts),'scope':'observed completed/retired daily-linked match dates; not official event dates'}
 for eid,refs in seen.items():
  u=event_keys[eid]
  days=[day for mid,day in refs.items() if (eid,mid) not in conflicts and played_matches.get(mid)==(u,day)]
  if not days:continue
  events[u]['observedFirstMatchDate']=min(days)
  events[u]['observedLastMatchDate']=max(days)
  events[u]['observedPlayedMatches']=len(days)
  report['eventsWithActivity']+=1
  report['uniqueMatchReferences']+=len(days)
 return report

def build():
 people={};events={};seen_records={};groups=collections.defaultdict(dict);match_events={};match_days={};match_people={};cross=collections.defaultdict(list);played_matches={};cal=json.loads((D/'daily/tournaments.json').read_text())
 for e in cal['events']:
  u=canon(e['url'])
  if e.get('origin')=='entry_snapshot' or e.get('status')=='entry_list':continue
  events[u]=dict(e)
 def person(p):
  url=canon(p.get('url') or p.get('explorerUrl') or p.get('profileUrl'))
  if not url.startswith('https://www.tennisexplorer.com/player/'):return None
  pid=ident(url);people.setdefault(pid,{'id':pid,'url':url,'name':p.get('name') or url.split('/')[-2],'years':set(),'native':None});return pid
 def add(pid,e,day,discipline,gender,r,source,start=None):
  if not pid:return
  prior=seen_records.get((pid,r['id']))
  if prior:
   g,old,original_url=prior
   if old.get('round') not in ROUND and r.get('round') in ROUND:old['round']=r['round']
   if gender!=g['gender']:g['warning']='ประเภทชาย/หญิงต่างกันระหว่างแหล่ง · รอยืนยันประเภท'
   else:
    meta=events[original_url]
    for k,v in e.items():
     if v is not None and v!='' and not meta.get(k):meta[k]=v
    if start and not meta.get('startDate'):meta['startDate']=start;meta['dateBasis']='native_event_start'
   return
  url=canon(e.get('_key') or e['url']);meta=events.setdefault(url,{})
  for k,v in e.items():
   if v is not None and v!='':meta[k]=v
  year=day[:4];people[pid]['years'].add(year);key=(url,discipline,gender);g=groups[(pid,year)].setdefault(key,{'event':ident(url),'discipline':discipline,'gender':gender,'first':day,'last':day,'records':{},'source':source})
  g['first']=min(g['first'],day);g['last']=max(g['last'],day);r.setdefault('ref',[r['id'],day]);old=g['records'].setdefault(r['id'],r);seen_records[(pid,r['id'])]=(g,old,url)
  if old.get('round') not in ROUND and r.get('round') in ROUND:old['round']=r['round']
  if r.get('warning'):g['warning']=r['warning']
  if start and not meta.get('startDate'):meta['startDate']=start;meta['dateBasis']='native_event_start'
 for file in sorted((D/'daily/dates').glob('*.gz')):
  doc=json.loads(gzip.decompress(file.read_bytes()));day=doc['date']
  for row in doc['matches']:
   e=doc['events'][row[2]];discipline=row[10];gender=row[15] if len(row)>15 else e.get('gender');source='https://www.tennisexplorer.com/match-detail/?id='+row[0].removeprefix('te-');match_events[row[0]]=e['url'];match_days[row[0]]=day;match_people[row[0]]={ident(m['url']) for k in row[3:5] for m in doc['players'][k].get('members',[doc['players'][k]]) if m.get('url')}
   if row[5] in ('completed','retired') and row[6] in (1,2) and row[7]:
    observation=(canon(e['url']),day)
    if row[0] not in played_matches:played_matches[row[0]]=observation
    elif played_matches[row[0]]!=observation:played_matches[row[0]]=None
   for side,pkey in enumerate(row[3:5]):
    p=doc['players'][pkey];members=p.get('members',[]) if discipline=='doubles' else [p]
    for member in members:
     pid=person(member);status=row[5];played=status in ['completed','retired','live'] or bool(row[7]) and status not in ['scheduled','cancelled','postponed','walkover']
     if discipline=='singles' and pid and row[7]:
      opponent=doc['players'][row[4-side]];score=tuple((int(b),int(a)) if row[6]==2 else (int(a),int(b)) for a,b in re.findall(r'(\d+)-(\d+)',row[7]));cross[(pid,canon(opponent.get('url')),score)].append((day,row[0],e['url']))
     add(pid,e,day,discipline,gender,{'id':row[0],'round':row[9],'played':played,'winner':None if row[6] not in [1,2] else row[6]==side+1,'status':status},source)
 # Supplement native season archives, retaining exact source identities and event starts.
 evs=declarations(D/'events.js');men=declarations(D/'male-data.js');women=declarations(D/'players.js')
 for gender,decl,key in [('women',women,'players'),('men',men,'malePlayers')]:
  for year,suffix in [('2026',''),('2025','25')]:
   roster=decl[key+suffix];lookup={str(p['id']):p for p in roster};metas=(evs['events'+suffix] if gender=='women' else men['maleEvents'+suffix]);base=(D/('2025/matches' if year=='2025' else 'matches')) if gender=='women' else D/'men'/year/'matches'
   records=[];bridges=collections.defaultdict(collections.Counter);all_lookup={str(p['id']):p for suffix2 in ['','25'] for p in decl[key+suffix2]}
   def match(pid,r):
    opponent=all_lookup.get(str(r[10]),{});opurl=canon(opponent.get('explorerUrl') or opponent.get('profileUrl'));score=tuple((int(a),int(b)) for a,b in re.findall(r'(\d+)-(\d+)',str(r[8])));day=r[16] if len(r)>16 and r[16] else r[0]
    has_day=len(r)>16 and bool(r[16]);candidates=[v for v in cross.get((pid,opurl,score),[]) if (abs((datetime.date.fromisoformat(v[0])-datetime.date.fromisoformat(day)).days)<=1 if has_day else -1<=(datetime.date.fromisoformat(v[0])-datetime.date.fromisoformat(day)).days<=21)]
    return candidates[0] if len(candidates)==1 else None
   for file in base.glob('*.json'):
    for nativeid,data in json.loads(file.read_text()).items():
     p=lookup.get(nativeid)
     if not p:continue
     pid=person(p)
     if not pid:continue
     records.append((nativeid,data,p,pid))
     for r in data.get('rows',[]):
      linked=match(pid,r)
      if linked:bridges[r[13]][linked[2]]+=1
   for nativeid,data,p,pid in records:
     prior=people[pid].get('native') or {};people[pid]['native']={'id':int(nativeid),'gender':gender,'buckets':prior.get('buckets',{}),'ids':prior.get('ids',{})}
     people[pid]['native']['buckets'][year]=p['bucket'];people[pid]['native']['ids'][year]=int(nativeid)
     for r in data.get('rows',[]):
      eventkey=r[13];e=dict(metas.get(eventkey,{}));u=bridges[eventkey].most_common(1)[0][0] if len(bridges[eventkey])==1 else e.get('url')
      if not u and eventkey.startswith('te:'):u='https://www.tennisexplorer.com/'+eventkey[3:].strip('/')+'/'
      if not u:e['_key']='urn:rallybook:'+gender+':'+eventkey;u=p.get('explorerUrl') or p.get('profileUrl')
      e.update(url=u,title=e.get('title') or r[2]);e.setdefault('country',e.get('host'));e.setdefault('surface',r[3]);e.setdefault('venue',r[14] if len(r)>14 else None)
      day=r[16] if len(r)>16 and r[16] else r[0];linked=match(pid,r);mid=linked[1] if linked else ('te-' if len(r)>19 and r[19]=='TennisExplorer' else 'native-'+eventkey+'-')+str(r[1]);source=r[20].get('url') if len(r)>20 and isinstance(r[20],dict) else None
      identity_ok=pid in match_people.get(mid,{pid})
      if mid in match_events and identity_ok:e.pop('_key',None);e['url']=match_events[mid];day=match_days[mid]
      is_walkover=r[9] in ['W/O','V'] or bool(re.search(r'walkover|w/o',str(r[8]),re.I));status='walkover' if is_walkover else 'retired' if r[9]=='R' else 'completed';played=not is_walkover and bool(re.search(r'\d+-\d+',str(r[8])));winner=True if r[7]==1 else False if r[7]==0 else None
      warning=None
      if not identity_ok:status='unconfirmed';played=False;winner=None;warning='ยังไม่ยืนยันตัวตนผู้เล่นกับบันทึกแมตช์ · ไม่รวมในแพ้ชนะ'
      ref=[linked[1],linked[0]] if linked else [mid,match_days[mid]] if mid in match_events and identity_ok else {'id':mid,'date':r[16] if len(r)>16 else None,'eventDate':r[0],'round':r[4],'status':status,'played':played,'winner':winner,'score':r[8],'opponent':r[5],'opponentId':r[10],'source':source or u,'warning':warning}
      add(pid,e,day,'singles',gender,{'id':mid,'round':r[4],'played':played,'winner':winner,'status':status,'ref':ref,'warning':warning},source or u,r[0] if len(r)>19 and r[19]!='TennisExplorer' else None)
 shards=collections.defaultdict(dict);detailshards=collections.defaultdict(dict);n=0
 for (pid,year),entries in groups.items():
  rows=[]
  for g in entries.values():
   records=list(g.pop('records').values());detailshards[(year,pid[:1])].setdefault(pid,{})[g['event']+':'+g['discipline']+':'+g['gender']]=[r['ref'] for r in records];g.update(totals(records));g['played']=sum(r['played'] for r in records);g['matches']=len(records);g['result']=result(records);rows.append(g)
  rows.sort(key=lambda g:(g['first'],g['event']),reverse=True);shards[(year,pid[:2])][pid]=rows;n+=len(rows)
 for (year,prefix),records in shards.items():save(OUT/year/(prefix+'.json.gz'),records)
 for (year,prefix),records in detailshards.items():save(OUT/'details'/year/(prefix+'.json.gz'),records)
 previous={}
 try:
  prior=json.loads(gzip.decompress((OUT/'index.json.gz').read_bytes()))
  if isinstance(prior,dict) and isinstance(prior.get('events'),dict):previous=prior['events']
 except (OSError,EOFError,ValueError):pass
 try:codes=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
 except (OSError,ValueError):codes={}
 country_normalization=normalize_event_country(events,codes if isinstance(codes,dict) else {})
 country_recovery=recover_event_country(events,codes if isinstance(codes,dict) else {})
 country_suffix_recovery=recover_country_from_host_suffix(events,codes if isinstance(codes,dict) else {})
 calendar_recovery=recover_calendar_dates(events,cal['events'])
 retention=retain_event_metadata(events,previous)
 observed_activity=attach_observed_event_dates(events,detailshards.values(),played_matches,datetime.datetime.now(datetime.timezone.utc).date())
 metadata={ident(u):{k:v for k,v in e.items() if k in ['title','url','country','host','hostName','level','prize','currency','surface','venue','startDate','endDate','dateBasis','endDateBasis','metadataSource','scope','retainedMetadataFields','recoveredMetadataFields','observedFirstMatchDate','observedLastMatchDate','observedPlayedMatches']} for u,e in events.items()}
 for p in people.values():p['years']=sorted(p['years'],reverse=True)
 save(OUT/'index.json.gz',{'builtAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sourceUpdatedAt':json.loads((D/'daily/index.json').read_text()).get('updatedAt'),'players':people,'events':metadata,'eventMetadataCoverage':event_metadata_coverage(events),'eventMetadataRetention':retention,'eventCountryRecovery':country_recovery,'eventCountryNormalization':country_normalization,'eventCountrySuffixRecovery':country_suffix_recovery,'eventCalendarRecovery':calendar_recovery,'eventObservedActivity':observed_activity,'years':sorted({year for _,year in groups},reverse=True),'participations':n,'coverage':{y:[min(g['first'] for (pid,year),v in groups.items() if year==y for g in v.values()),max(g['last'] for (pid,year),v in groups.items() if year==y for g in v.values())] for y in {year for _,year in groups}}})
 print(json.dumps({'players':len(people),'participations':n,'shards':len(shards)}),flush=True)
if __name__=='__main__':build()
