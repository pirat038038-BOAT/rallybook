"""Append observed quotes; preserve original times and never invent missing markets."""
import pathlib,json,gzip,datetime as dt,time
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
 if row.get('sourceConflicts') or quote.get('sourceConflicts') or quote.get('conflict'):proof['identityVerified']=False
 return proof

def build():
 cutoff=(dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()-dt.timedelta(days=7)).isoformat();count=0;started=time.monotonic();written=0;unchanged=0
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
     for q in m.get('priceQuotes',[]) or ([m['priceInfo']] if m.get('priceInfo') else []):
      # A daily projection is a view of existing archive records, not a new observation.
      if q.get('observationBasis')=='archive_verified_pair':continue
      if q.get('market') in ('handicap','totals','setHandicap','gameHandicap'):
       selections=['Over','Under'] if q['market']=='totals' else ['A','B']
       if q.get('line') is None or not q.get('unit') or not q.get('period'):continue
       for selection,side in zip(selections,q.get('sides',[])):add(m['id'],m['a'],m['b'],q,q['market'],q['period'],q['unit'],q['line'],side.get('bookmaker'),selection,side.get('price'),q.get('quotedAt'),q.get('phase'),'source',evidence=q)
       continue
      if q.get('market')!='match_winner':continue
      sides=q.get('sides',[]);typ='1x2' if q.get('draw') else 'moneyline'
      for i,s in enumerate(sides[:2]):add(m['id'],m['a'],m['b'],q,typ,'match','winner','',s.get('bookmaker'),['A','B'][i],s.get('price'),q.get('quotedAt'),q.get('phase'), 'source',evidence=q)
      if q.get('draw'):add(m['id'],m['a'],m['b'],q,typ,'match','winner','',q.get('drawBookmaker'),'X',q['draw'],q.get('quotedAt'),q.get('phase'),'source',evidence=q)
   added,changed=merge_records(old['records'],pending);count+=added
   if old['records'] and (changed or not exists):
    out.parent.mkdir(parents=True,exist_ok=True);temp=out.with_suffix('.tmp')
    # Same JSON bytes and atomic replacement; compression level 6 avoids
    # the disproportionately expensive default level 9 on growing archives.
    temp.write_bytes(gzip.compress(json.dumps(old,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=6,mtime=0));temp.replace(out);written+=1
   elif exists:unchanged+=1
 print(json.dumps({'newObservedQuotes':count,'writtenArchives':written,'unchangedArchives':unchanged,'elapsedSeconds':round(time.monotonic()-started,2)}),flush=True)
if __name__=='__main__':build()
