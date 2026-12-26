"""Import evidenced BWF ranking snapshots, without name-based identity guesses.

CSV columns: publishedDate,discipline,bwfId,participantKey,rank,points,source.
participantKey may be empty until a provider-to-BWF identity is verified.
This is an offline importer, not a scraper. Supply only authorized BWF exports;
manual CSV imports use the same source, date and identity checks as the inbox.
"""
import argparse,bisect,csv,datetime as dt,hashlib,json,pathlib,re
from urllib.parse import urlparse
DISCIPLINES={'MS','WS','MD','WD','XD'}
ROOT=pathlib.Path(__file__).resolve().parents[1]
STORE=ROOT/'data/badminton-ranking-snapshots.json'
def date(value):
 if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(value)):raise ValueError('Invalid publication date')
 return dt.date.fromisoformat(value)
def number(value,minimum):
 if isinstance(value,bool) or not re.fullmatch(r'[0-9]+',str(value)):raise ValueError('Invalid integer')
 value=int(value)
 if value<minimum:raise ValueError('Integer out of range')
 return value
def normalize(row):
 publication=date(row['publishedDate']).isoformat()
 discipline=str(row['discipline']).upper().strip()
 if discipline not in DISCIPLINES:raise ValueError('Unknown discipline')
 identity=str(row['bwfId']).strip()
 if not identity or identity in ('0','None'):raise ValueError('Missing BWF identity')
 key=str(row.get('participantKey')or '').strip()
 if key and ('|badminton|' not in key or len(key.split('|'))!=5):raise ValueError('Invalid archive identity')
 source=str(row['source']).strip();url=urlparse(source)
 if url.scheme!='https' or not url.hostname:raise ValueError('Source URL required')
 return dict(publishedDate=publication,discipline=discipline,bwfId=identity,participantKey=key,rank=number(row['rank'],1),points=number(row['points'],0),source=source,name=str(row.get('name')or '').strip(),country=str(row.get('country')or '').strip())
def combine(rows):
 entries={};bindings={};reverse={}
 for raw in rows:
  r=normalize(raw);identity=(r['publishedDate'],r['discipline'],r['bwfId'])
  old=entries.get(identity)
  if old:
   if any(old[k]!=r[k]for k in ('rank','points','source')):raise ValueError('Conflicting ranking observation: '+str(identity))
   if old['participantKey'] and r['participantKey'] and old['participantKey']!=r['participantKey']:raise ValueError('Conflicting observation binding')
   r['participantKey']=r['participantKey'] or old['participantKey']
   for field in ('name','country'):
    if old[field] and r[field] and old[field]!=r[field]:raise ValueError('Conflicting ranking metadata: '+field)
    r[field]=r[field] or old[field]
  entries[identity]=r
  if r['participantKey']:
   k=(r['discipline'],r['participantKey']);bid=(r['discipline'],r['bwfId'])
   if k in bindings and bindings[k]!=r['bwfId']:raise ValueError('Conflicting BWF identity binding')
   if bid in reverse and reverse[bid]!=r['participantKey']:raise ValueError('Conflicting archive identity for BWF ID')
   bindings[k]=r['bwfId'];reverse[bid]=r['participantKey']
 # Explicit stable identity bindings can attach prior unbound observations.
 for r in entries.values():
  r['participantKey']=reverse.get((r['discipline'],r['bwfId']),r['participantKey'])
 return sorted(entries.values(),key=lambda r:(r['publishedDate'],r['discipline'],r['rank'],r['bwfId']))
def read(path=STORE):
 if not path.exists():return []
 return combine(json.loads(path.read_text(encoding='utf-8'))['rows'])
# Approved, normalized BWF ranking exports (not scraped or guessed from names).
EXPORTS=ROOT/'data/badminton-ranking-inbox'
OFFICIAL_HOSTS={'bwfbadminton.com','www.bwfbadminton.com','system.bwfbadminton.com','bwf.tournamentsoftware.com','extranet-api.bwf.sport','bwf.sport'}
def official_url(value):
 if not isinstance(value,str) or re.search(r'[\x00-\x20\x7f\\?#]',value):return False
 try:
  u=urlparse(value)
  return u.scheme=='https' and u.netloc.lower() in OFFICIAL_HOSTS
 except ValueError:return False

def approved_observation(raw,today):
 # Both manual CSV and automated approved exports must use the same evidence rules.
 r=normalize(raw)
 if not official_url(r['source']):raise ValueError('Unapproved or credential-bearing source link')
 if date(r['publishedDate'])>today:raise ValueError('Future ranking publication')
 if not re.fullmatch(r'[1-9][0-9]*(?:\+[1-9][0-9]*)?',r['bwfId']):raise ValueError('Stable BWF ID required')
 if r['discipline'] in ('MD','WD','XD'):
  pair=r['bwfId'].split('+')
  if len(pair)!=2 or len(set(pair))!=2 or '0' in pair:raise ValueError('Two actual BWF member IDs required for doubles')
  r['bwfId']='+'.join(sorted(pair,key=int))
 elif '+' in r['bwfId']:raise ValueError('Singles cannot use pair ID')
 if r['participantKey']:
  provider,sport,gender,discipline,ident=r['participantKey'].split('|')
  expected={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}[r['discipline']]
  if not provider or not ident or (gender,discipline)!=expected:raise ValueError('Binding category mismatch')
 return r
def backup_path(store):
 return store.with_name(store.stem+'-backup.json')
def previous_backup_path(store):
 return store.with_name(store.stem+'-backup-previous.json')
def row_bytes(rows):
 return json.dumps(rows,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode('utf-8')
def write_atomic(path,doc):
 # The existing serialized refresh is the single writer.
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_name(path.name+'.tmp')
 tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
 tmp.replace(path)
def verified_backup_rows(rows,today):
 if not isinstance(rows,list) or not rows:raise ValueError('Nonempty ranking backup required')
 return combine([approved_observation(r,today) for r in rows])
def load_backup_file(path,today):
 if path.is_symlink() or not path.is_file():raise ValueError('No regular backup')
 doc=json.loads(path.read_text(encoding='utf-8'))
 if doc.get('schema')!=1 or not isinstance(doc.get('rows'),list) or hashlib.sha256(row_bytes(doc['rows'])).hexdigest()!=doc.get('sha256'):raise ValueError('Invalid ranking backup checksum')
 rows=verified_backup_rows(doc['rows'],today)
 if rows!=doc['rows']:raise ValueError('Noncanonical backup')
 return rows
def load_backup(store,today):
 return load_backup_file(backup_path(store),today)
def recover_backup(store,today):
 for generation,path in (('latest',backup_path(store)),('previous',previous_backup_path(store))):
  try:return load_backup_file(path,today),generation
  except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
 raise ValueError('No verified ranking backup generation')
def save_backup(store,rows,today):
 if not rows:return 'empty_archive'
 try:
  checked=verified_backup_rows(rows,today)
  if checked!=rows:raise ValueError('Noncanonical archive')
  path=backup_path(store)
  if path.is_symlink():raise ValueError('Invalid backup path')
  doc={'schema':1,'sha256':hashlib.sha256(row_bytes(checked)).hexdigest(),'rows':checked}
  try:prior=load_backup_file(path,today)
  except (OSError,ValueError,TypeError,KeyError,AttributeError):prior=None
  if prior==checked:return 'verified'
  if prior is not None:
   # Only a verified previous generation may replace the older copy.
   prev=previous_backup_path(store)
   if prev.is_symlink():raise ValueError('Invalid previous backup path')
   write_atomic(prev,{'schema':1,'sha256':hashlib.sha256(row_bytes(prior)).hexdigest(),'rows':prior})
  write_atomic(path,doc)
  return 'updated'
 except (OSError,ValueError,TypeError,KeyError,AttributeError):return 'failed'
def ingest_exports(today,folder=EXPORTS,store=STORE,*,limit=100):
 """Incremental automatic import. Durable receipts and rows commit together.
 New filenames get most of the budget, with a bounded rotating recheck share. Unchanged
 accepted content is not parsed or merged again. Changed content is checked;
 rejected content remains eligible for later checks, not a blocking queue.
 """
 if type(limit) is not int or not 1<=limit<=100:raise ValueError('Invalid batch limit')
 restored=False;generation=None
 try:
  if store.is_symlink():raise ValueError('Invalid archive path')
  if not store.exists() and (backup_path(store).exists() or previous_backup_path(store).exists()):raise ValueError('Missing archive with backup')
  rows=combine(approved_observation(r,today) for r in read(store))
  doc=json.loads(store.read_text(encoding='utf-8')) if store.exists() else {}
 except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
  try:
   if store.is_symlink():raise ValueError('Invalid archive path')
   rows,generation=recover_backup(store,today)
   # Rebuild disposable receipts; never trust a previous receipt after restore.
   doc={'rows':rows,'inboxReceipts':{}}
   write_atomic(store,doc);restored=True
  except (OSError,ValueError,TypeError,KeyError,AttributeError):
   return [],{'status':'failed','files':0,'acceptedFiles':0,'rejected':[{'file':store.name,'reason':'Stored ranking archive invalid: '+type(e).__name__}],'newObservations':0,'storedObservations':None,'backupStatus':'unavailable','backupRestored':False}
 # Ranking history is append-only. A syntactically valid primary may still
 # have lost observations. Compare with a verified generation before
 # publishing or rotating it. Never overwrite conflicting evidence.
 integrity='restored_archive' if restored else 'no_verified_backup'
 recovered=0
 if not restored:
  try:prior,prior_generation=recover_backup(store,today)
  except (OSError,ValueError,TypeError,KeyError,AttributeError):prior=None
  if prior is not None:
   try:
    merged=combine(rows+prior)
    if verified_backup_rows(merged,today)!=merged:raise ValueError('Noncanonical merged archive')
   except (ValueError,TypeError,KeyError,AttributeError):
    return [],{'status':'failed','files':0,'acceptedFiles':0,'rejected':[{'file':store.name,'reason':'Ranking archive conflicts with verified backup'}],'newObservations':0,'storedObservations':None,'backupStatus':'retained','backupRestored':False,'integrityStatus':'conflict'}
   integrity='consistent'
   if merged!=rows:
    recovered=len(merged)-len(rows)
    try:write_atomic(store,{'rows':merged,'inboxReceipts':{}})
    except OSError:
     return [],{'status':'failed','files':0,'acceptedFiles':0,'rejected':[{'file':store.name,'reason':'Could not restore compatible ranking history'}],'newObservations':0,'storedObservations':None,'backupStatus':'retained','backupRestored':False,'integrityStatus':'write_failed'}
    rows=merged;doc={'rows':rows,'inboxReceipts':{}}
    restored=True;generation=prior_generation;integrity='restored_history'
 # Receipts are disposable scheduling metadata, not ranking observations.
 # A malformed receipt must not erase an otherwise readable archive.
 old=doc.get('inboxReceipts',{})
 repaired=False
 try:
  if not isinstance(old,dict):raise ValueError('Invalid inbox receipts')
  for name,r in old.items():
   if not isinstance(name,str) or not isinstance(r,dict) or r.get('status') not in ('accepted','rejected') or type(r.get('sequence')) is not int or r['sequence']<1 or (r.get('sha256') is not None and not re.fullmatch(r'[0-9a-f]{64}',r['sha256'])) or (r['status']=='accepted' and not r.get('sha256')):raise ValueError('Invalid inbox receipt')
 except (ValueError,TypeError,KeyError,AttributeError):
  old={};repaired=True
 existing=rows
 report={'status':'not_configured','files':0,'acceptedFiles':0,'rejected':[],'newObservations':0,'storedObservations':len(rows),
  'checkedFiles':0,'unchangedFiles':0,'pendingNewFiles':0,'deferredRecheckFiles':0,'mode':'incremental_inbox','receiptReset':repaired,'backupRestored':restored,'backupGeneration':generation,'integrityStatus':integrity,'recoveredObservations':recovered}
 files=sorted(folder.glob('*.json')) if folder.exists() else []
 report['files']=len(files)
 if not files and not repaired:
  report['backupStatus']=save_backup(store,rows,today)
  return rows,report
 # Previously accepted receipts are valid only for the exact archive
 # written in the same transaction. Ordinary manual writes drop receipts
 # and therefore trigger a safe rescan.
 receipts={p.name:old[p.name] for p in files if p.name in old}
 seq=max((r['sequence'] for r in old.values()),default=0)
 # Reserve a bounded slice for older receipts even when new files arrive
 # faster than the importer can consume them. Otherwise rejected or changed
 # files could be starved forever. A one-file test budget keeps new priority.
 new=[p for p in files if p.name not in receipts]
 seen=sorted((p for p in files if p.name in receipts),key=lambda p:(receipts[p.name]['sequence'],p.name))
 reserve=min(len(seen),max(1,limit//10)) if limit>1 and new else 0
 first=new[:limit-reserve]
 ordered=first+seen[:limit-len(first)]
 ordered+=new[len(first):len(first)+limit-len(ordered)]
 for p in ordered:
  seq+=1;report['checkedFiles']+=1;digest=None
  try:
   if p.is_symlink() or not p.is_file() or p.stat().st_size>5*1024*1024:raise ValueError('Invalid export size or path')
   with p.open('rb') as stream:raw=stream.read(5*1024*1024+1)
   if len(raw)>5*1024*1024:raise ValueError('Invalid export size')
   digest=hashlib.sha256(raw).hexdigest()
   prior=receipts.get(p.name,{})
   if prior.get('status')=='accepted' and prior.get('sha256')==digest:
    report['unchangedFiles']+=1
   else:
    payload=json.loads(raw.decode('utf-8-sig'))
    if payload.get('schema')!=1 or payload.get('authorized') is not True or not isinstance(payload.get('rows'),list) or not payload['rows']:raise ValueError('Missing or empty approved ranking export')
    incoming=[approved_observation(r,today) for r in payload['rows']]
    rows=combine(rows+incoming)
   receipts[p.name]={'status':'accepted','sha256':digest,'sequence':seq}
  except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
   receipts[p.name]={'status':'rejected','sha256':digest,'sequence':seq,'reason':type(e).__name__}
 report['acceptedFiles']=sum(r['status']=='accepted' for r in receipts.values())
 report['rejected']=[{'file':name,'reason':r.get('reason','Invalid export')} for name,r in sorted(receipts.items()) if r['status']=='rejected']
 report['pendingNewFiles']=len(files)-len(receipts)
 report['deferredRecheckFiles']=max(0,len(files)-report['checkedFiles']-report['pendingNewFiles'])
 report.update(status='partial' if report['pendingNewFiles'] or (report['rejected'] and report['acceptedFiles']) else 'failed' if report['rejected'] else 'ok' if files else 'not_configured',
  newObservations=len(rows)-len(existing),storedObservations=len(rows))
 # A receipt is a previous check, not a claim that every file was
 # reread this hour. Persist receipt rotation even if no new rows arrive.
 if repaired or rows!=existing or receipts!=old:
  store.parent.mkdir(parents=True,exist_ok=True)
  tmp=store.with_suffix('.tmp')
  tmp.write_text(json.dumps({'rows':rows,'inboxReceipts':receipts},ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8');tmp.replace(store)
 report['backupStatus']=save_backup(store,rows,today)
 return rows,report

def ranking_health(rows,today):
 # Distinguish no publication, stale publication and unbound participants.
 # Counts are observations, not claims about complete world ranking lists.
 result={}
 for d in sorted(DISCIPLINES):
  dated=[r for r in rows if r['discipline']==d and date(r['publishedDate'])<=today]
  latest=max((r['publishedDate'] for r in dated),default=None)
  entries=[r for r in dated if r['publishedDate']==latest]
  age=(today-date(latest)).days if latest else None
  result[d]={'latest':latest,'ageDays':age,'participants':len(entries),'boundParticipants':sum(bool(r.get('participantKey')) for r in entries),'status':'missing' if not latest else 'stale' if age>14 else 'observed'}
 return result

class RankingIndex(dict):
 # Track publications separately from identity bindings. A player absent
 # from a newer (even partial) publication has no proven rank for that week.
 def __init__(self,observations):
  super().__init__()
  dates={d:set() for d in DISCIPLINES}
  for r in observations:dates[r['discipline']].add(r['publishedDate'])
  self.publications={d:sorted(v) for d,v in dates.items()}

def canonical_rank_index(rows,canonical,today=None):
 # A verified identity binding may be on an alias, rather than the graph root.
 # Resolve only existing graph mappings; conflicting BWF IDs fail closed.
 observations=combine(r for r in rows if today is None or date(r['publishedDate'])<=today)
 keys=RankingIndex(observations)
 for r in observations:
  key=r['participantKey']
  if key:
   root=canonical.get(key,key)
   keys.setdefault((r['discipline'],root),[]).append(r)
 for k in list(keys):
  if len({r['bwfId'] for r in keys[k]})!=1:del keys[k]
 return keys
def rank_index(rows):
 observations=combine(rows)
 by_key=RankingIndex(observations)
 for r in observations:
  if r['participantKey']:by_key.setdefault((r['discipline'],r['participantKey']),[]).append(r)
 return by_key
def match_discipline(row):
 raw=str(row.get('discipline')or '').strip()
 if raw.upper() in DISCIPLINES:return raw.upper()
 gender=str(row.get('gender')or '').lower()
 return {('singles','men'):'MS',('singles','women'):'WS',('doubles','men'):'MD',('doubles','women'):'WD',('doubles','mixed'):'XD'}.get((raw.lower(),gender))
def match_ranks(index,row,today=None):
 discipline=match_discipline(row)
 if not discipline or row.get('sourceConflicts'):return [None,None]
 keys=[row.get(k) for k in ('aKey','bKey')]
 if keys[0] and keys[0]==keys[1]:return [None,None]
 return [as_of(index,key,discipline,row.get('date'),today) for key in keys]
def as_of(index,key,discipline,match_date,today=None):
 # Publication time is unknown. Never use same-day or future snapshots.
 if not key or discipline not in DISCIPLINES:return None
 try:day=date(match_date)
 except (TypeError,ValueError):return None
 # Filter by the observation cutoff BEFORE selecting the latest eligible
 # ranking. Future publications must not hide earlier valid evidence.
 candidates=[r for r in index.get((discipline,key),[]) if date(r['publishedDate'])<day and (today is None or date(r['publishedDate'])<=today)]
 if not candidates:return None
 latest=max(candidates,key=lambda r:r['publishedDate'])
 if isinstance(index,RankingIndex):
  dates=index.publications[discipline]
  end=bisect.bisect_left(dates,match_date)
  if today is not None:end=min(end,bisect.bisect_right(dates,today.isoformat()))
  if not end or dates[end-1]!=latest['publishedDate']:return None
 # Age is measured at actual kickoff, not the current refresh date.
 age=(day-date(latest['publishedDate'])).days
 if age>14:return None
 return {k:latest[k]for k in ('publishedDate','rank','points','source','bwfId')}|{'ageDays':age}
def native_rank_index(rows,today):
 # Only approved observations may be looked up by native BWF member ID.
 # No alias/name-derived binding, and no mutation of the ranking archive.
 observations=combine(approved_observation(r,today) for r in rows)
 index=RankingIndex(observations)
 for r in observations:
  index.setdefault((r['discipline'],r['bwfId']),[]).append(r)
 return index

def native_bwf_sides(row,discipline):
 # The authorized order-of-play importer preserves actual member IDs.
 # Never interpret an unrelated provider's numeric ID as a BWF member ID.
 if row.get('provider')!='BWF import' or row.get('sourceConflicts') or row.get('supplemental'):return None
 source=row.get('source')
 if not isinstance(source,str) or any(ord(c)<33 or ord(c)==127 for c in source) or '\\' in source:return None
 try:
  u=urlparse(source)
  if u.scheme!='https' or u.hostname not in ('bwfbadminton.com','www.bwfbadminton.com','bwf.tournamentsoftware.com','bwfworldtour.bwfbadminton.com') or u.username is not None or u.password is not None or u.port is not None or u.query or u.fragment or '?' in source or '#' in source:return None
 except ValueError:return None
 if not re.fullmatch(r'/tournament/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*/?',u.path):return None
 event,match=row.get('sourceEventId'),row.get('sourceMatchId')
 if not all(isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',v) for v in (event,match)):return None
 if row.get('id')!='bwf-badminton-'+event+'-'+match:return None
 expected={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}.get(discipline)
 if (row.get('gender'),row.get('discipline'))!=expected or row.get('category')!=discipline:return None
 sides=[]
 for k in ('aId','bId'):
  value=row.get(k)
  if not isinstance(value,str) or not re.fullmatch(r'[1-9][0-9]*(?:\+[1-9][0-9]*)?',value):return None
  parts=value.split('+')
  if len(parts)!=(2 if discipline.endswith('D') else 1) or len(set(parts))!=len(parts):return None
  sides.append(parts)
 if set(sides[0])&set(sides[1]):return None
 return ['+'.join(sorted(parts,key=int)) for parts in sides]

def member_ids(bid,discipline):
 if not isinstance(bid,str) or not re.fullmatch(r'[1-9][0-9]*(?:\+[1-9][0-9]*)?',bid):return set()
 members=bid.split('+')
 if len(members)!=(2 if discipline.endswith('D') else 1) or len(set(members))!=len(members):return set()
 return set(members)

def verified_rank_sides(row,ranks):
 # Caller has already checked the exact ordered fixture binding, cutoff,
 # rank and points. Validate the BWF identity independently of display names.
 d=match_discipline(row)
 if (not d or row.get('supplemental') or row.get('sourceConflicts')
     or str(row.get('aId'))==str(row.get('bId'))
     or row.get('category') and row['category']!=d
     or not isinstance(ranks,list) or len(ranks)!=2):return [None,None]
 native=native_bwf_sides(row,d)
 accepted=[None,None]
 seen=set()
 for i,q in enumerate(ranks):
  if not isinstance(q,dict) or not official_url(q.get('source')):continue
  members=member_ids(q.get('bwfId'),d)
  if not members:continue
  if native and set(native[i].split('+'))!=members:return [None,None]
  if seen.intersection(members):return [None,None]
  seen.update(members)
  accepted[i]=q
 if all(accepted) and accepted[0].get('publishedDate')!=accepted[1].get('publishedDate'):return [None,None]
 return accepted

def verified_profile_sides(row,profiles,today):
 """Verify a previously observed BWF identity independently of current rank.

 The enclosing sidecar binding must match the fixture before this call.
 Identity evidence can outlast a weekly list, but cannot come from a
 future publication, a similarly named player, or an unrelated alias.
 """
 empty=[None,None]
 d=match_discipline(row)
 ids=[row.get(k) for k in ('aId','bId')]
 if (not d or row.get('discipline') not in ('singles','doubles')
     or row.get('supplemental') or row.get('sourceConflicts')
     or row.get('category') and row['category']!=d
     or not isinstance(profiles,list) or len(profiles)!=2
     or not isinstance(row.get('provider'),str) or not row['provider']
     or str(ids[0])==str(ids[1]) or any(type(v) not in (str,int) or type(v) is int and abs(v)>9007199254740991
       or str(v) in ('','0','-1','-2','None') for v in ids)):
  return empty
 try:day=date(row['date'])
 except (KeyError,TypeError,ValueError):return empty
 native=native_bwf_sides(row,d)
 ranks=verified_rank_sides(row,row.get('bwfRanks'))
 accepted=[None,None]
 seen=set()
 for i,p in enumerate(profiles):
  known=set(native[i].split('+')) if native else member_ids(ranks[i]['bwfId'],d) if ranks[i] else set()
  if isinstance(p,dict) and official_url(p.get('source')):
   key='|'.join([row['provider'],'badminton',str(row.get('gender') or ''),str(row.get('discipline') or ''),str(ids[i])])
   members=member_ids(p.get('bwfId'),d)
   try:published=date(p.get('publishedDate'))
   except (TypeError,ValueError):published=None
   if (published and published<day and published<=today and members
       and key.count('|')==4 and p.get('participantKey')==key):
    if known and known!=members:return empty
    known=members
    accepted[i]={k:p[k] for k in ('bwfId','source','publishedDate','participantKey')}
  if seen.intersection(known):return empty
  seen.update(known)
 return accepted

def profile_links(row,side,today=None):
 # Public BWF member URL format documented by Wikidata property P3620.
 d=match_discipline(row)
 if not d or row.get('sourceConflicts') or row.get('supplemental'):return []
 rank=verified_rank_sides(row,row.get('bwfRanks'))[side]
 native=native_bwf_sides(row,d)
 today=today or dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
 profile=verified_profile_sides(row,row.get('bwfProfiles'),today)[side]
 bid=rank['bwfId'] if rank else native[side] if native else profile['bwfId'] if profile else None
 return [f'https://bwfbadminton.com/player/{member}' for member in sorted(bid.split('+'),key=lambda x:(len(x),x))] if bid else []

def retain_daily_ranks(previous,day,projected,native,blocked=()):
 """Retain prior ordered bindings across empty or partial imports.

 Readers check the fixture binding again. If a later publication supersedes
 a missing player, preserve the evidence separately from the active ranks.
 """
 if previous.get('date')!=day or previous.get('sport')!='badminton' or not isinstance(previous.get('matches'),dict):
  raise ValueError('invalid_previous_ranking_scope')
 result=dict(projected)
 for mid,entry in previous['matches'].items():
  current=projected.get(mid)
  binding=entry['binding']
  if current and current['binding']!=binding:continue
  d=match_discipline(binding)
  dates=native.publications.get(d,[])
  end=bisect.bisect_left(dates,day)
  effective=dates[end-1] if end else None
  active=list(current['ranks']) if current else [None,None]
  prior=list(entry.get('previousRanks',[None,None]))
  for i,q in enumerate(entry['ranks']):
   if not q or active[i]:continue
   if mid in blocked or (effective and q['publishedDate']<effective):prior[i]=q
   else:active[i]=q
  result[mid]={**entry,**(current or {}),'ranks':active}
  if any(prior):result[mid]['previousRanks']=prior
  if entry.get('profiles'):
   if mid in blocked:
    result[mid]['previousProfiles']=result[mid].pop('profiles')
   elif current and current.get('profiles'):
    result[mid]['profiles']=[new or old for new,old in zip(current['profiles'],entry['profiles'])]
 return result

def daily_projection(rows,index,canonical,today,*,native_index=None,quarantine=None):
 # Read only already verified archive participant keys. Every output carries
 # the original ordered fixture identity so a reschedule cannot reuse a rank.
 # Quarantine contradictory observations of the same fixture ID, even when
 # only one of the observations has a usable rank.
 out={};bindings={};blocked=set()
 explicit={}
 if native_index is not None:
  for (discipline,bid),observations in native_index.items():
   for observation in observations:
    key=observation.get('participantKey')
    if key:explicit.setdefault((discipline,canonical.get(key,key)),set()).add(bid)
 tz=dt.timezone(dt.timedelta(hours=7))
 for row in rows:
  mid=row.get('id')
  if not isinstance(mid,str) or not mid.strip():continue
  binding={k:row.get(k) for k in ('provider','aId','bId','start','gender','discipline')}
  identity=(row.get('date'),binding)
  if mid in bindings and bindings[mid]!=identity:blocked.add(mid)
  bindings[mid]=identity
  if row.get('sourceConflicts') or row.get('supplemental'):blocked.add(mid)
  day=row.get('date')
  if not day or mid in blocked or not isinstance(row.get('provider'),str) or not row.get('provider'):continue
  try:
   kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
   if kickoff.tzinfo is None or kickoff.astimezone(tz).date()!=date(day):continue
  except (KeyError,TypeError,ValueError,AttributeError,OverflowError):continue
  d=match_discipline(row)
  if not d or row.get('category') and row['category']!=d:continue
  raw=[row.get(k) for k in ('aId','bId')]
  if any(v is None or isinstance(v,bool) or str(v) in ('','0','-1','-2','None') for v in raw) or str(raw[0])==str(raw[1]):continue
  keys=['|'.join([row['provider'],'badminton',row.get('gender') or '',row.get('discipline') or '',str(v)]) for v in raw]
  sides=native_bwf_sides(row,d) if native_index is not None else None
  if not sides and not all(k in canonical for k in keys):continue
  roots=[canonical.get(k,k) for k in keys]
  if roots[0]==roots[1]:
   blocked.add(mid);continue
  if any(len(explicit.get((d,root),()))>1 for root in roots):
   blocked.add(mid);continue
  # Use the identical publication cutoff and fixture-age rules for
  # archive details and daily projections.
  ranks=[as_of(index,root,d,day,today) for root in roots]
  if sides:
   # An explicit conflicting mapping is a dispute, not permission to
   # replace a previously projected identity with a different member.
   if any((explicit.get((d,root),set())-{bid}) or any(r['bwfId']!=bid for r in index.get((d,root),[])) for root,bid in zip(roots,sides)):
    blocked.add(mid);continue
   ranks=[rank or as_of(native_index,bid,d,day,today) for rank,bid in zip(ranks,sides)]
  if native_index is not None:ranks=verified_rank_sides(row,ranks)
  # Direct, authorized participant keys remain usable when an athlete
  # is absent from the effective week. Never copy old points or ranks.
  profiles=[]
  for key,root in zip(keys,roots):
   observations=(q for q in index.get((d,root),[]) if q.get('participantKey')==key
                 and q['publishedDate']<day and date(q['publishedDate'])<=today)
   profiles.append(max(observations,key=lambda q:q['publishedDate'],default=None))
  profiles=verified_profile_sides(dict(row,bwfRanks=ranks),profiles,today)
  if any(ranks) or any(profiles):
   entry={'binding':binding,'ranks':ranks}
   if any(profiles):entry['profiles']=profiles
   out.setdefault(day,{})[mid]=entry
 if quarantine is not None:quarantine.update(blocked)
 return {day:kept for day,entries in out.items() if (kept:={mid:value for mid,value in entries.items() if mid not in blocked})}

def read_csv_observations(paths,today):
 # Shared shape and bounded input validation, including non-writing preflight.
 rows=[]
 required={'publishedDate','discipline','bwfId','rank','points','source'}
 for path in paths:
  if path.is_symlink() or path.stat().st_size>5*1024*1024:raise ValueError('Invalid input size or path')
  with path.open(encoding='utf-8-sig',newline='') as f:
   reader=csv.DictReader(f)
   if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames) or not required.issubset(reader.fieldnames):raise ValueError('Missing or duplicated CSV columns')
   for raw in reader:
    if None in raw or any(v is None for v in raw.values()):raise ValueError('Invalid CSV row width')
    rows.append(approved_observation(raw,today))
    if len(rows)>50000:raise ValueError('Ranking CSV row limit exceeded')
 if not rows:raise ValueError('Empty ranking CSV')
 return combine(rows)
def weekly_export(paths,today,authorized=False):
 # Permission to collect and publish is an explicit operator assertion.
 if authorized is not True:raise ValueError('Explicit source permission required')
 rows=read_csv_observations(paths,today)
 dates={r['publishedDate'] for r in rows}
 if len(dates)!=1 or {r['discipline'] for r in rows}!=DISCIPLINES:raise ValueError('One publication date and all five disciplines required')
 return {'schema':1,'authorized':True,'rows':rows}
def write_weekly_export(payload,folder=EXPORTS):
 day=payload['rows'][0]['publishedDate']
 target=folder/('bwf-weekly-'+day+'.json')
 raw=(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n').encode('utf-8')
 if len(raw)>5*1024*1024:raise ValueError('Weekly export exceeds inbox limit')
 folder.mkdir(parents=True,exist_ok=True)
 if target.is_symlink():raise ValueError('Invalid output path')
 if target.exists():
  if target.read_bytes()!=raw:raise ValueError('Existing publication export differs; review before replacement')
  return target
 with target.open('xb') as f:f.write(raw)
 return target
def history_exports(paths,today,authorized=False,archive=STORE):
 # Prepare dated exports from a multi-date normalized CSV, without writing.
 # A category must be present on each actual supplied publication date;
 # never invent dates or fill gaps from a different week.
 if authorized is not True:raise ValueError('Explicit source permission required')
 rows=read_csv_observations(paths,today)
 combine(read(archive)+rows)
 grouped={}
 for r in rows:grouped.setdefault(r['publishedDate'],[]).append(r)
 if len(grouped)>100:raise ValueError('History export date limit exceeded')
 out=[]
 for day,entries in sorted(grouped.items()):
  if {r['discipline'] for r in entries}!=DISCIPLINES:raise ValueError('Every publication date requires all five disciplines')
  payload={'schema':1,'authorized':True,'rows':entries}
  raw=(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n').encode('utf-8')
  if len(raw)>5*1024*1024:raise ValueError('Weekly export exceeds inbox limit')
  out.append((day,payload,raw))
 return out

def history_preflight(exports):
 counts=[{'publishedDate':day,'observations':len(payload['rows']),
  'categories':{d:sum(r['discipline']==d for r in payload['rows']) for d in sorted(DISCIPLINES)}} for day,payload,_ in exports]
 return {'status':'validated_not_imported','publicationCount':len(counts),
  'incomingObservations':sum(x['observations'] for x in counts),'publications':counts,
  'scope':'shape_and_conflicts_only_not_source_verification'}

def prepare_history(exports,folder):
 # New review directory only, to prevent overwriting or partially updating
 # an existing export batch. Roll back newly created files on failure.
 if folder.exists() or folder.is_symlink():raise ValueError('Choose a new review directory')
 if not folder.parent.is_dir():raise ValueError('Review parent directory must exist')
 if folder.resolve().is_relative_to(ROOT.resolve()):raise ValueError('History review directory must be outside the public repository')
 folder.mkdir()
 created=[]
 try:
  for day,payload,raw in exports:
   target=folder/('bwf-weekly-'+day+'.json')
   with target.open('xb') as f:
    created.append(target)
    f.write(raw)
 except BaseException:
  for p in created:p.unlink()
  folder.rmdir()
  raise
 return len(created)

def preflight(paths,today,authorized=False,weekly=False,archive=STORE):
 # Never create files, publish rows, or reveal names/IDs in the report.
 # Source links alone cannot establish a license or verify actual ranks.
 if authorized is not True:raise ValueError('Explicit source permission required')
 incoming=weekly_export(paths,today,True)['rows'] if weekly else read_csv_observations(paths,today)
 existing=read(archive)
 combined=combine(existing+incoming)
 dates=sorted({r['publishedDate'] for r in incoming})
 categories={d:sum(r['discipline']==d for r in incoming) for d in sorted(DISCIPLINES)}
 return {'status':'validated_not_imported','publicationDates':dates,'incomingObservations':len(incoming),
  'categories':categories,'existingObservations':len(existing),'newObservations':len(combined)-len(existing),
  'weeklyFiveCategories':len(dates)==1 and all(categories.values()),
  'scope':'shape_and_conflicts_only_not_source_verification'}
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('csv',type=pathlib.Path);parser.add_argument('--output',type=pathlib.Path,default=STORE)
 parser.add_argument('--weekly-inbox',action='store_true',help='Prepare a dated five-discipline inbox export instead of changing the archive')
 parser.add_argument('--preflight',action='store_true',help='Validate against current archive; print aggregate counts only; no writes')
 parser.add_argument('--history-inbox',action='store_true',help='Prepare multiple dated five-category exports in a new outside-repo review directory')
 parser.add_argument('--additional-csv',type=pathlib.Path,action='append',default=[])
 parser.add_argument('--authorized',action='store_true',help='Assert actual permission to collect and publish the supplied data')
 parser.add_argument('--inbox-folder',type=pathlib.Path,default=EXPORTS)
 args=parser.parse_args()
 today=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
 if not args.authorized:parser.error('--authorized required: confirm actual collection and publication rights')
 if args.history_inbox:
  if args.weekly_inbox:parser.error('Choose weekly or history mode, not both')
  exports=history_exports([args.csv]+args.additional_csv,today,True,args.output)
  if args.preflight:print(json.dumps(history_preflight(exports),ensure_ascii=False))
  else:print('Prepared review files:',prepare_history(exports,args.inbox_folder))
  return
 if args.preflight:
  if args.additional_csv and not args.weekly_inbox:parser.error('--additional-csv requires --weekly-inbox')
  print(json.dumps(preflight([args.csv]+args.additional_csv,today,True,args.weekly_inbox,args.output),ensure_ascii=False))
  return
 if args.weekly_inbox:
  payload=weekly_export([args.csv]+args.additional_csv,today,args.authorized)
  target=write_weekly_export(payload,args.inbox_folder)
  print('Prepared approved weekly export:',target.name,'observations:',len(payload['rows']))
  return
 if args.additional_csv:parser.error('--additional-csv requires --weekly-inbox')
 incoming=read_csv_observations([args.csv],today)
 rows=combine(read(args.output)+incoming)
 args.output.parent.mkdir(parents=True,exist_ok=True);tmp=args.output.with_suffix('.tmp')
 tmp.write_text(json.dumps({'rows':rows},ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(args.output)
 print('Stored',len(rows),'ranking observations')
if __name__=='__main__':main()
