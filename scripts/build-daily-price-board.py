"""Compact daily winner prices from the verified odds archive, without network calls."""
import datetime as dt,gzip,json,pathlib,runpy
from collections import Counter
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';TZ=ZoneInfo('Asia/Bangkok')
R=runpy.run_path(str(ROOT/'scripts/report-odds-freshness.py'))
SPORTS=R['SPORTS']
def read(p):
 return json.loads(gzip.decompress(p.read_bytes())) if p.is_file() else None
def active_ids(doc,sport):
 if not isinstance(doc,dict):return {}
 rows=doc.get('matches',[])
 entries=[(r[0],r[5]) for r in rows if isinstance(r,list) and len(r)>5] if sport=='tennis' else [(r.get('id'),r.get('status') if not r.get('sourceConflicts') else 'conflicting') for r in rows if isinstance(r,dict)]
 counts=Counter(mid for mid,status in entries if R['valid_id'](mid))
 return {mid:status for mid,status in entries if R['valid_id'](mid) and counts[mid]==1 and status in ('scheduled','live')}
def ordered_identity(doc,sport,day,now):
 # Exact canonical IDs are necessary but insufficient when archive identity has changed.
 # TennisExplorer archive uses the participant-proof URLs, supplement uses URLs or names.
 active=active_ids(doc,sport)
 out={}
 live_ids=R['fresh_live_ids'](doc,sport,now) if isinstance(doc,dict) else set()
 for r in doc.get('matches',[]) if isinstance(doc,dict) else []:
  if sport=='tennis':
   if not isinstance(r,list) or len(r)<6 or r[0] not in active:continue
   mid,status=r[0],active[r[0]]
   players=doc.get('players',{})
   a,b=(players.get(k,{}) for k in r[3:5])
   def aliases(p):
    if not isinstance(p,dict):return set()
    names={p.get(k) for k in ('name','sourceName','url') if isinstance(p.get(k),str) and p.get(k)}
    members=p.get('members') or []
    if members and all(isinstance(x,dict) and isinstance(x.get('url'),str) and x['url'] for x in members):
     names.add(' / '.join(sorted(x['url'] for x in members)))
    return names
   aa,bb=aliases(a),aliases(b)
   start=R['instant'](day+'T'+str(r[1])+':00+07:00') if isinstance(r[1],str) and len(r[1])==5 else None
  else:
   if not isinstance(r,dict) or r.get('id') not in active or r.get('date')!=day:continue
   mid,status=r['id'],active[r['id']]
   aa={r['a']} if isinstance(r.get('a'),str) and r['a'] else set()
   bb={r['b']} if isinstance(r.get('b'),str) and r['b'] else set()
   start=R['instant'](r.get('start'))
  if not aa or not bb or aa&bb:continue
  if status=='scheduled' and (not start or start<=now):continue
  if status=='live' and mid not in live_ids:continue
  out[mid]=(status,aa,bb)
 return out
def safe_source(s):
 try:
  u=urlsplit(s);return u.scheme=='https' and bool(u.hostname) and not u.username and not u.password
 except (ValueError,TypeError,AttributeError):return False
def select(records,fixtures,sport,now):
 market='1x2' if sport=='football' else 'moneyline'
 required={'a','x','b'} if sport=='football' else {'a','b'}
 groups={}
 for r in records:
  if not isinstance(r,dict) or not R['valid_id'](r.get('matchId')) or r['matchId'] not in fixtures or r.get('market')!=market or r.get('period') not in ('match','match-inplay'):continue
  mid=r['matchId'];t=R['instant'](r.get('checkedAt'));p=r.get('price');book=R['named_book'](r)
  if not t or not 0<=(now-t).total_seconds()<=3600 or type(p) not in (int,float) or not 1<p<100000 or not book or R['historical'](r) or not R['observation_is_current'](r):continue
  stage=R['quote_stage'](r)
  status,aa,bb=fixtures[mid]
  if r.get('a') not in aa or r.get('b') not in bb:continue
  if r.get('period')=='match-inplay' and (status!='live' or stage!='inplay'):continue
  if status=='live' and stage!='inplay' or status=='scheduled' and stage=='inplay' or status not in ('live','scheduled'):continue
  # Unknown phase is not evidence of prematch; retain its uncertainty.
  if stage=='unknown' and any(R['norm'](r.get(k)) in ('live','inplay','in_play','prematch','pre_match','pre_game','pregame') for k in ('phase','stage')):continue
  sel=str(r.get('selection','')).strip().casefold()
  provider=r.get('provider');source=r.get('source');unit=r.get('unit')
  if sel not in required or not isinstance(provider,str) or not provider.strip() or not safe_source(source) or unit!='winner' or r.get('line') not in (None,''):continue
  key=(mid,t,book,provider,source,unit,stage,r['period'],str(r.get('sourceMatchId') or ''))
  g=groups.setdefault(key,{})
  if sel in g and g[sel]!=p:g[sel]=None
  else:g[sel]=p
 out={};keys={}
 for (mid,t,book,provider,source,unit,stage,period,source_id),g in groups.items():
  if any(g.get(s) is None for s in required):continue
  rank=(t,provider,book,source,unit,stage,period,source_id)
  if mid in keys and rank<=keys[mid]:continue
  keys[mid]=rank
  q={'market':'match_winner','provider':provider,'source':source,'checkedAt':t.isoformat(),'phase':'live' if stage=='inplay' else 'source_display','stage':stage,'sameBookmaker':True,'sides':[{'price':g[s],'bookmaker':book} for s in ('a','b')]}
  if sport=='football':q.update(draw=g['x'],drawBookmaker=book)
  out[mid]={'status':fixtures[mid][0],'prices':[g['a'],g['b']],'priceInfo':q}
 return out
def build(dist=D,now=None):
 now=now or dt.datetime.now(TZ);today=now.astimezone(TZ).date();summary={}
 for offset in range(3):
  day=(today+dt.timedelta(days=offset)).isoformat()
  doc={'schema':1,'date':day,'generatedAt':now.isoformat(),'sports':{}}
  for sport in SPORTS:
   path=dist/('daily/dates' if sport=='tennis' else 'sports-daily/'+sport)/(day+'.json.gz')
   fixture=read(path);archive=read(dist/'odds-history'/sport/(day+'.json.gz'))
   ids=active_ids(fixture,sport)
   bound=ordered_identity(fixture,sport,day,now)
   quotes=select(archive.get('records',[]),bound,sport,now) if isinstance(archive,dict) and archive.get('sport')==sport and archive.get('date')==day else {}
   doc['sports'][sport]={'activeMatches':len(ids) if fixture is not None else None,'identityEligibleMatches':len(bound) if fixture is not None else None,'archivePresent':isinstance(archive,dict) and archive.get('sport')==sport and archive.get('date')==day,'matches':quotes}
  p=dist/'daily-price-board'/(day+'.json');p.parent.mkdir(parents=True,exist_ok=True)
  tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(p)
  summary[day]={s:len(v['matches']) for s,v in doc['sports'].items()}
 print('Daily price board:',json.dumps(summary),flush=True)
 return summary
if __name__=='__main__':build()
