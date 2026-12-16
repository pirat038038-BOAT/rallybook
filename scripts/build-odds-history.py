"""Append observed quotes; preserve original times and never invent missing markets."""
import pathlib,json,gzip,datetime as dt,time,re,runpy,collections
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def record_key(r):
 return json.dumps(r,sort_keys=True)
def sort_key(r):
 return (r['matchId'],r['bookmaker'],r['market'],str(r['line']),r['selection'],r['checkedAt'],str(r['phase']))
def quote_bucket(r):
 # Equal serialized records necessarily have equal string match/time fields.
 # Anything outside that schema uses the full exact-key comparison.
 mid,stamp=r.get('matchId'),r.get('checkedAt')
 return (mid,stamp) if isinstance(mid,str) and isinstance(stamp,str) else None
def merge_records(old,pending):
 # Pending is keyed by the ORIGINAL exact serialization, not a lossy hash.
 # Most retained observations have timestamps absent from the current board.
 buckets={quote_bucket(r) for r in pending.values()}
 broad=None in buckets
 changed=False
 for r in old:
  if 'key' in r:r.pop('key');changed=True
  if pending and (broad or quote_bucket(r) in buckets):
   pending.pop(record_key(r),None)
 added=len(pending)
 if added:old.extend(pending.values());changed=True
 # Preserve the old stable sorting semantics even for pre-existing unsorted
 # archives. Skip rewriting a byte-identical logical archive when unchanged.
 if not changed:
  prior=None
  for r in old:
   current=sort_key(r)
   if prior is not None and prior>current:changed=True;break
   prior=current
 if changed:old.sort(key=sort_key)
 return added,changed
def badminton_archive_evidence(row,quote):
 # Retain the actual source match identifier and explicit identity result,
 # never manufacture a successful identity check from a fixture ID alone.
 proof={}
 sid=quote.get('sourceMatchId')
 if isinstance(sid,str) and sid.strip() or type(sid) is int:proof['sourceMatchId']=sid
 flag=quote.get('identityVerified')
 if type(flag) is bool:proof['identityVerified']=flag
 if 'rowBinding' in quote:
  b=quote['rowBinding'];keys={'id','aId','bId','start'}
  valid=isinstance(b,dict) and set(b) in (keys,keys|{'provider'}) and all(isinstance(row.get(k),str) and row[k].strip() and b[k]==row[k] for k in b)
  if valid:proof['dailyBinding']=dict(b)
  else:proof['identityVerified']=False
 if row.get('sourceConflicts') or quote.get('sourceConflicts') or quote.get('conflict') or quote.get('sameBookmaker') is False:proof['identityVerified']=False
 return proof

def volleyball_archive_evidence(row,quote):
 # Preserve the original binding, not an inferred binding from a display name.
 proof=badminton_archive_evidence(row,quote)
 if 'rowBinding' in quote:
  # Betapilive native team IDs can be positive integers. Preserve their
  # original type and reject string/int coercion or mismatched bindings.
  b=quote['rowBinding'];keys={'id','aId','bId','start'}
  def valid_id(v):return type(v) is int and v>0 or isinstance(v,str) and bool(v.strip()) and v==v.strip() and v.casefold() not in ('0','-1','-2','unknown','null','undefined','none','n/a')
  valid=(isinstance(b,dict) and set(b) in (keys,keys|{'provider'})
   and all(type(v) is type(row.get(k)) and v==row.get(k) for k,v in b.items())
   and all(valid_id(b[k]) for k in ('aId','bId')) and str(b['aId'])!=str(b['bId'])
   and all(isinstance(b[k],str) and b[k].strip() for k in b if k not in ('aId','bId')))
  if valid:
   proof['dailyBinding']=dict(b)
   if quote.get('identityVerified') is not False and not (row.get('sourceConflicts') or quote.get('sourceConflicts') or quote.get('conflict') or quote.get('sameBookmaker') is False):
    if type(quote.get('identityVerified')) is bool:proof['identityVerified']=quote['identityVerified']
    else:proof.pop('identityVerified',None)
  else:
   proof.pop('dailyBinding',None);proof['identityVerified']=False
 if 'dailyBinding' in proof:
  b=proof['dailyBinding']
  proof.update({k:b[k] for k in ('aId','bId','start')})
 gid=quote.get('sourceMarketGroupId')
 if gid is not None:
  if type(gid) in (str,int) and str(gid).strip():proof['sourceMarketGroupId']=str(gid)
  else:proof['identityVerified']=False
 # A conflicting quote must not become eligible simply because its
 # conflict flags were dropped by archive serialization.
 return proof

def volleyball_archive_quotes(row,now,fresh_pair):
 offers=row.get('priceQuotes')
 quotes=[q for q in offers if isinstance(q,dict)] if isinstance(offers,list) else []
 def projected(q):return q.get('observationBasis')=='archive_verified_pair' or q.get('dailyArchiveBridge') is True
 quotes=[q for q in quotes if not projected(q)]
 selected=row.get('priceInfo')
 if isinstance(selected,dict) and not projected(selected) and selected not in quotes and (not offers or fresh_pair(row,now)):
  quotes.append(selected)
 return quotes

def football_archive_evidence(row,quote):
 # Preserve only evidence already carried by the observation. Legacy
 # records without source IDs, stage or verification remain unverified.
 proof=badminton_archive_evidence(row,quote)
 for field in ('teamIds','sourceTeamIds'):
  ids=quote.get(field)
  if isinstance(ids,list) and len(ids)==2 and all(isinstance(v,str) and v.strip() for v in ids) and ids[0]!=ids[1]:
   proof[field]=list(ids)
 return proof

def badminton_archive_quotes(row,now,quality):
 # Preserve the previous archive fallback and include independent selected
 # observations even when a nonempty offers list exists. Do not invent or
 # retimestamp evidence, or promote a displayed pair with mismatched sides.
 offers=row.get('priceQuotes')
 quotes=list(offers) if isinstance(offers,list) else []
 selected=row.get('priceInfo')
 # A MoviOdds bridge is a display projection of existing observations,
 # not an independent source poll. Re-archiving it loses source selection
 # and download IDs and creates an artificial duplicate at the old time.
 def projected(q):return isinstance(q,dict) and (q.get('dailyArchiveBridge') is True or q.get('observationBasis')=='archive_verified_pair')
 if not quotes:return [selected] if isinstance(selected,dict) and not projected(selected) else []
 quotes=[q for q in quotes if not projected(q)]
 if (row.get('status') in ('scheduled','live') and isinstance(selected,dict)
     and not projected(selected) and not row.get('sourceConflicts') and not selected.get('sourceConflicts')
     and not selected.get('conflict') and selected not in quotes
     and quality['selected_quote_state'](row,now) in ('fresh','stale')):
  quotes.append(selected)
 return quotes

def recover_missing_football_archives(dist,now,dry_run=False,deadline=None):
 # Recover only existing direct native ESPN 1X2 observations on days without
 # any archive. Never relabel a generic handicap, use closing odds as current
 # or infer a price from scores. No network requests.
 R=runpy.run_path(str(ROOT/'scripts/report-odds-freshness.py'))
 pending_espn=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))['pending_espn_fixture']
 today=now.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()
 report={'dryRun':dry_run,'networkRequests':0,'dates':{},'newRecords':0,'recoveredDates':0,'deferred':False}
 for p in sorted((dist/'sports-daily'/'football').glob('????-??-??.json.gz'),reverse=True):
  day=p.name[:10];out=dist/'odds-history'/'football'/p.name
  if day>=today or out.exists():continue
  if deadline is not None and time.monotonic()>=deadline:report['deferred']=True;break
  try:doc=read(p)
  except (OSError,ValueError,EOFError):
   report['dates'][day]={'state':'invalidBoard'};continue
  if not isinstance(doc,dict) or doc.get('sport')!='football' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):
   report['dates'][day]={'state':'invalidBoard'};continue
  rows=[r for r in doc['matches'] if isinstance(r,dict) and isinstance(r.get('id'),str)]
  ids=collections.Counter(r['id'] for r in rows);records={}
  for r in rows:
   mid=r['id'];sid=re.fullmatch(r'espn-football-(\d+)',mid)
   start=R['instant'](r.get('start'))
   if not sid or ids[mid]!=1 or r.get('provider')!='ESPN' or r.get('date')!=day or not start or start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=day or pending_espn(r) or r.get('sourceConflicts') or not r.get('a') or not r.get('b') or r['a']==r['b']:continue
   source=r.get('source')
   if not isinstance(source,str) or not re.fullmatch(r'https://www\.espn\.com/[^\s#]*(?:gameId/|gameId=)'+sid[1]+r'(?:[/&?][^\s#]*)?',source):continue
   quotes=r.get('priceQuotes') or ([r['priceInfo']] if isinstance(r.get('priceInfo'),dict) else [])
   if not isinstance(quotes,list):continue
   for q in quotes:
    if not isinstance(q,dict) or q.get('provider')!='ESPN' or q.get('source')!=source or q.get('market')!='match_winner' or q.get('phase') not in ('current','source_display','prematch') or q.get('sameBookmaker') is not True or q.get('identityVerified') is False or q.get('observationBasis') in ('archive_verified_pair','last_price_change') or R['historical'](q) or R['conflicting_phase'](q) or R['quote_stage'](q)=='inplay':continue
    checked=R['instant'](q.get('checkedAt'))
    if not checked or checked>now or checked>=start:continue
    sides=q.get('sides')
    if not isinstance(sides,list) or len(sides)!=2 or not all(isinstance(v,dict) for v in sides):continue
    book=R['named_book'](sides[0]);prices=[v.get('price') for v in sides]+[q.get('draw')]
    if not book or book!=R['named_book'](sides[1]) or book!=R['named_book']({'bookmaker':q.get('drawBookmaker')}) or not all(type(v) in (int,float) and 1<v<100000 for v in prices):continue
    for selection,price in zip(('A','B','X'),prices):
     rec=dict(matchId=mid,a=r['a'],b=r['b'],market='1x2',period='match',unit='winner',line='',bookmaker=sides[0]['bookmaker'],selection=selection,price=price,quotedAt=q.get('quotedAt'),checkedAt=q['checkedAt'],timezone='source',phase=q['phase'],source=source,provider='ESPN',sourceMatchId=sid[1])
     if q.get('stage') in ('prematch','pre_match'):rec['stage']=q['stage']
     if q.get('observationBasis'):rec['observationBasis']=q['observationBasis']
     records.setdefault(record_key(rec),rec)
  # Conflicting observations at the same bookmaker/time are withheld as
  # a whole group, not combined into a synthetic complete winner market.
  groups=collections.defaultdict(lambda:collections.defaultdict(set))
  for r in records.values():groups[(r['matchId'],r['checkedAt'],r['bookmaker'].strip().casefold())][r['selection']].add(r['price'])
  accepted=[r for r in records.values() if set(groups[(r['matchId'],r['checkedAt'],r['bookmaker'].strip().casefold())])=={'A','B','X'} and all(len(v)==1 for v in groups[(r['matchId'],r['checkedAt'],r['bookmaker'].strip().casefold())].values())]
  if accepted:
   payload=gzip.compress(json.dumps({'sport':'football','date':day,'records':sorted(accepted,key=sort_key)},ensure_ascii=False,separators=(',',':')).encode(),compresslevel=6,mtime=0)
   if len(payload)>6*1024*1024:report['dates'][day]={'state':'archiveLimit','records':0};continue
   if not dry_run:
    out.parent.mkdir(parents=True,exist_ok=True);tmp=out.with_suffix('.tmp');tmp.write_bytes(payload);tmp.replace(out)
   report['recoveredDates']+=1;report['newRecords']+=len(accepted)
  report['dates'][day]={'state':'recoverable' if dry_run and accepted else 'recovered' if accepted else 'noVerifiedNativeQuotes','records':len(accepted),'matches':len({r['matchId'] for r in accepted})}
 return report

def build():
 cutoff=(dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()-dt.timedelta(days=7)).isoformat();count=0;started=time.monotonic();written=0;unchanged=0
 quality=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'));now=dt.datetime.now(dt.timezone.utc)
 volleyball_fresh=runpy.run_path(str(ROOT/'scripts/volleyball-column-audit.py'))['fresh_pair']
 for sport in ['tennis','football','basketball','volleyball','badminton']:
  folder=D/'markets/dates' if sport=='tennis' else D/'sports-daily'/sport
  for p in sorted(folder.glob('*.json.gz')):
   day=p.name[:10]
   if day<cutoff:continue
   doc=read(p);out=D/'odds-history'/sport/p.name;exists=out.exists();old=read(out) if exists else {'sport':sport,'date':day,'records':[]};pending={}
   def add(mid,a,b,q,market,period,unit,line,book,selection,price,quoted=None,phase='source_display',timezone=None,evidence=None):
    if not isinstance(price,(int,float)) or not 1<price<100000 or not q.get('checkedAt'):return
    r=dict(matchId=mid,a=a,b=b,market=market,period=period,unit=unit,line=line,bookmaker=book or 'ไม่ระบุ Bookmaker',selection=selection,price=price,quotedAt=quoted,checkedAt=q['checkedAt'],timezone=timezone or 'unconfirmed',phase=phase,source=q.get('source'),provider=q.get('provider'))
    # Stage evidence must belong to the actual quote, not the fixture or a later refresh.
    if evidence is not None:
     if isinstance(evidence.get('stage'),str) and evidence['stage'].strip():r['stage']=evidence['stage']
     if type(evidence.get('inPlay')) is bool:r['inPlay']=evidence['inPlay']
     if isinstance(evidence.get('observationBasis'),str) and evidence['observationBasis'].strip():r['observationBasis']=evidence['observationBasis']
    if sport=='badminton' and evidence is not None:r.update(badminton_archive_evidence(m,evidence))
    if sport=='volleyball' and evidence is not None:r.update(volleyball_archive_evidence(m,evidence))
    if sport=='basketball' and evidence is not None:
     # Preserve exact fixture proof where present; never infer from names.
     r.update(volleyball_archive_evidence(m,evidence))
     if evidence.get('dailyArchiveBridge') is True or evidence.get('observationBasis')=='archive_verified_pair':r['identityVerified']=False
     if type(evidence.get('sameBookmaker')) is bool:r['sameBookmaker']=evidence['sameBookmaker']
    if sport=='football' and evidence is not None and evidence.get('provider') in ('ESPN','Scores24'):r.update(football_archive_evidence(m,evidence))
    key=record_key(r)
    pending.setdefault(key,r)
   if sport=='tennis':
    for mid,m in doc.get('matches',{}).items():
     proof=m.get('participantProof',[[],[]]);a=' / '.join(proof[0]) if len(proof)>0 else '';b=' / '.join(proof[1]) if len(proof)>1 else ''
     for market,groups in m.get('markets',{}).items():
      # A retained market was not observed again during a failed source check.
      retained=m.get('retainedMarkets',{}).get(market,{})
      observed={**m,'checkedAt':retained.get('checkedAt')} if retained else m
      for g in groups:
       typ=('setHandicap' if g.get('unit')=='sets' else 'gameHandicap' if g.get('unit')=='games' else 'handicap') if market=='handicap' else market
       for book in g.get('bookmakers',[]):
        for sel,q in book.get('selections',{}).items():
         add(mid,a,b,observed,typ,g.get('period'),g.get('unit'),g.get('line'),book['name'],sel,q.get('price'),q.get('time'),phase=q.get('phase','source_display'),timezone=q.get('timezone'),evidence=q)
         for phase in ['opening','previous']:
          v=q.get(phase)
          if v:add(mid,a,b,observed,typ,g.get('period'),g.get('unit'),g.get('line'),book['name'],sel,v.get('price'),v.get('time'),phase,q.get('timezone'))
   else:
    for m in doc.get('matches',[]):
     quotes=badminton_archive_quotes(m,now,quality) if sport=='badminton' else volleyball_archive_quotes(m,now,volleyball_fresh) if sport=='volleyball' else m.get('priceQuotes',[]) or ([m['priceInfo']] if m.get('priceInfo') else [])
     for q in quotes:
      if sport in ('badminton','basketball') and not isinstance(q,dict):continue
      # A daily projection is a view of existing archive records, not a new observation.
      if q.get('observationBasis')=='archive_verified_pair':continue
      if sport in ('football','basketball') and q.get('dailyArchiveBridge') is True:continue
      if q.get('market') in ('handicap','totals','setHandicap','gameHandicap'):
       selections=['Over','Under'] if q['market']=='totals' else ['A','B']
       if q.get('line') is None or not q.get('unit') or not q.get('period'):continue
       for selection,side in zip(selections,q.get('sides',[])):add(m['id'],m['a'],m['b'],q,q['market'],q['period'],q['unit'],q['line'],side.get('bookmaker'),selection,side.get('price'),q.get('quotedAt'),q.get('phase'),'source',evidence=q)
       continue
      if q.get('market')!='match_winner':continue
      sides=q.get('sides',[]);typ='1x2' if q.get('draw') else 'moneyline'
      period=q.get('period','match') if sport=='volleyball' else 'match'
      if sport=='volleyball' and period not in ('match','match-inplay'):continue
      for i,s in enumerate(sides[:2]):add(m['id'],m['a'],m['b'],q,typ,period,'winner','',s.get('bookmaker'),['A','B'][i],s.get('price'),q.get('quotedAt'),q.get('phase'), 'source',evidence=q)
      if q.get('draw'):add(m['id'],m['a'],m['b'],q,typ,'match','winner','',q.get('drawBookmaker'),'X',q['draw'],q.get('quotedAt'),q.get('phase'),'source',evidence=q)
   added,changed=merge_records(old['records'],pending);count+=added
   if old['records'] and (changed or not exists):
    out.parent.mkdir(parents=True,exist_ok=True);temp=out.with_suffix('.tmp')
    # Same JSON bytes and atomic replacement; compression level 6 avoids
    # the disproportionately expensive default level 9 on growing archives.
    temp.write_bytes(gzip.compress(json.dumps(old,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=6,mtime=0));temp.replace(out);written+=1
   elif exists:unchanged+=1
 historical=recover_missing_football_archives(D,dt.datetime.now(dt.timezone.utc),deadline=time.monotonic()+15)
 print(json.dumps({'newObservedQuotes':count,'writtenArchives':written,'unchangedArchives':unchanged,'footballHistoricalNativeRecovery':historical,'elapsedSeconds':round(time.monotonic()-started,2)}),flush=True)
if __name__=='__main__':build()
