"""Append observed quotes; preserve original times and never invent missing markets."""
import pathlib,json,gzip,datetime as dt,hashlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def write_history(out,doc):
 # Level 6 keeps archive size practical without maximum-compression CPU cost.
 out.parent.mkdir(parents=True,exist_ok=True)
 temp=out.with_suffix('.tmp')
 temp.write_bytes(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=6,mtime=0))
 temp.replace(out)

def build():
 cutoff=(dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()-dt.timedelta(days=7)).isoformat();count=0
 for sport in ['tennis','football','basketball','volleyball','badminton']:
  folder=D/'markets/dates' if sport=='tennis' else D/'sports-daily'/sport
  for p in sorted(folder.glob('*.json.gz')):
   day=p.name[:10]
   if day<cutoff:continue
   doc=read(p);out=D/'odds-history'/sport/p.name;old=read(out) if out.exists() else {'sport':sport,'date':day,'records':[]}
   initial=len(old['records']);legacy_keys=False;seen=set()
   for r in old['records']:
    if 'key' in r:r.pop('key');legacy_keys=True
    seen.add(json.dumps(r,sort_keys=True))
   def add(mid,a,b,q,market,period,unit,line,book,selection,price,quoted=None,phase='source_display',timezone=None,evidence=None):
    nonlocal count
    if not isinstance(price,(int,float)) or not 1<price<100000 or not q.get('checkedAt'):return
    r=dict(matchId=mid,a=a,b=b,market=market,period=period,unit=unit,line=line,bookmaker=book or 'ไม่ระบุ Bookmaker',selection=selection,price=price,quotedAt=quoted,checkedAt=q['checkedAt'],timezone=timezone or 'unconfirmed',phase=phase,source=q.get('source'),provider=q.get('provider'))
    # Stage evidence must belong to the actual quote, not the fixture or a later refresh.
    if evidence is not None:
     if isinstance(evidence.get('stage'),str) and evidence['stage'].strip():r['stage']=evidence['stage']
     if type(evidence.get('inPlay')) is bool:r['inPlay']=evidence['inPlay']
     if isinstance(evidence.get('observationBasis'),str) and evidence['observationBasis'].strip():r['observationBasis']=evidence['observationBasis']
    key=json.dumps(r,sort_keys=True)
    if key not in seen:old['records'].append(r);seen.add(key);count+=1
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
   if old['records'] and (len(old['records'])!=initial or legacy_keys):
    old['records'].sort(key=lambda r:(r['matchId'],r['bookmaker'],r['market'],str(r['line']),r['selection'],r['checkedAt'],str(r['phase'])))
    write_history(out,old)
   # Unchanged quote archives are not sorted, recompressed or rewritten.
 print(json.dumps({'newObservedQuotes':count}))
if __name__=='__main__':build()
