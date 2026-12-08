"""Provider standings columns normalized without inventing absent season totals."""
import re,math

def num(v):
 try:n=float(v);return n if math.isfinite(n)else None
 except (TypeError,ValueError):return None

def counts(text,sport):
 parts=re.fullmatch(r'(\d+)-(\d+)(?:-(\d+))?',str(text or '').strip())
 if not parts:return {}
 if parts[3]is not None and sport=='football':return {'wins':int(parts[1]),'draws':int(parts[2]),'losses':int(parts[3])}
 if parts[3]is None and sport!='football':return {'wins':int(parts[1]),'draws':0,'losses':int(parts[2])}
 return {}

def finish(view,sport):
 if sport!='football' and view.get('wins')is not None and view.get('losses')is not None and view.get('draws')is None:view['draws']=0
 if view.get('played')is None and all(view.get(k)is not None for k in ['wins','draws','losses']):view['played']=sum(view[k]for k in ['wins','draws','losses'])
 if view.get('difference')is None and all(view.get(k)is not None for k in ['for','against']):view['difference']=view['for']-view['against']
 return view

def basketball_espn_record(entry,prefix,record):
 """Recover explicit W/L from numeric or integer display fields.
 Conflicting representations invalidate the entire record, not just one side.
 """
 stats=[s for s in entry.get('stats',[]) if isinstance(s,dict) and isinstance(s.get('type'),str)]
 invalid=False
 def integer(v):
  if type(v) in (int,float) and math.isfinite(v) and 0<=v<=1000000 and int(v)==v:return int(v)
  if isinstance(v,str) and re.fullmatch(r'[0-9]{1,7}',v.strip()) and int(v)<=1000000:return int(v)
  return None
 def read(keys):
  nonlocal invalid
  values=set()
  for s in stats:
   if s['type'].lower() not in keys:continue
   for k in ('value','displayValue'):
    raw=s.get(k)
    if raw is None or raw=='':continue
    n=integer(raw)
    if n is None:invalid=True
    else:values.add(n)
  if len(values)>1:invalid=True
  return next(iter(values)) if len(values)==1 else None
 w=read({prefix+'wins'});l=read({prefix+'losses'})
 d=read({prefix+'ties',prefix+'draws'});p=read({prefix+'gamesplayed',prefix+'games'})
 pairs=set()
 for s in stats:
  if s['type'].lower() not in ({record,'overall'} if record=='total' else {record}):continue
  text=s.get('displayValue')
  if text is None or text=='':continue
  v=counts(text,'basketball')
  if not v:invalid=True;continue
  pairs.add((v['wins'],v['losses']))
 if len(pairs)>1:invalid=True
 if len(pairs)==1:
  rw,rl=next(iter(pairs))
  if (w is not None and w!=rw) or (l is not None and l!=rl):invalid=True
  w=rw if w is None else w;l=rl if l is None else l
 if invalid or w is None or l is None or not 0<w+l<=1000000 or d not in (None,0) or p not in (None,w+l):
  return dict(wins=None,losses=None,draws=None,played=None)
 return dict(wins=w,losses=l,draws=0,played=w+l)

def espn(entry,sport):
 raw={s['type'].lower():s for s in entry.get('stats',[])if s.get('type')};views={}
 for name,prefix,record in [('overall','','total'),('home','home_','home'),('away','road_','road')]:
  def val(*keys):return next((num(raw[prefix+k].get('value'))for k in keys if num(raw.get(prefix+k,{}).get('value'))is not None),None)
  text=raw.get(record,raw.get('overall',{})if name=='overall'else {}).get('displayValue');fallback=counts(text,sport)
  view={'rank':val('rank','playoffseed'),'played':val('gamesplayed','games'),'wins':val('wins'),'draws':val('ties','draws'),'losses':val('losses'),'for':val('pointsfor','goalsfor'),'against':val('pointsagainst','goalsagainst'),'difference':val('pointdifferential'),'points':val('points')if sport in ['football','volleyball']else None,'record':text}
  for k,v in fallback.items():
   if view.get(k)is None:view[k]=v
  if sport=='basketball':view.update(basketball_espn_record(entry,prefix,record))
  if view.get('rank')==0:view['rank']=None
  views[name]=finish(view,sport)
 return views

def aiscore(raw,sport):
 views={}
 for name,prefix in [('overall',''),('home','home'),('away','away')]:
  def val(*keys):
   for k in keys:
    key=prefix+k[0].upper()+k[1:] if prefix else k
    n=num(raw.get(key))
    if n is not None:return n
   return None
  view={'rank':val('position'),'played':val('total','matches'),'wins':val('won'),'draws':val('draw'),'losses':val('loss','lost'),'for':val('goals'),'against':val('goalsAgainst'),'difference':val('goalDiff'),'points':val('points')if sport in ['football','volleyball']else None}
  if sport=='basketball' and name=='overall':view.update(forAverage=num(raw.get('pointsAvg')),againstAverage=num(raw.get('pointsAgainst')))
  for k,v in counts(raw.get(name),sport).items():
   if view.get(k)is None:view[k]=v
  views[name]=finish(view,sport)
 return views

def scores24(raw,sport):
 views={}
 for name,suffix in [('overall','Total'),('home','Home'),('away','Away')]:
  def val(key):return num(raw.get(key+suffix))
  view={'rank':val('position')if raw.get('position'+suffix)is not None else num(raw.get('position'))if name=='overall'else None,'played':val('matches'),'wins':val('win'),'draws':val('draw'),'losses':val('loss'),'for':val('goalsFor'),'against':val('goalsAgainst'),'difference':None,'points':val('points')}
  views[name]=finish(view,sport)
 return views

def recent(raw):
 keep=['id','matchDate','matchTime','slug','sportSlug','resultScore','resultScores','isFinished','isLive','winner','status','type','bestOf']
 result=[]
 for m in raw or []:
  if not isinstance(m,dict):continue
  r={k:m[k]for k in keep if k in m};r['teams']=[{k:t[k]for k in ['id','name','slug']if k in t}for t in m.get('teams',[])];result.append(r)
 return result

def basketball_verified_record(row):
 """A coherent source W/L record is useful even if no rank was reported."""
 if not isinstance(row,dict):return False
 view=row.get('views',{}).get('overall',{}) if isinstance(row.get('views'),dict) else {}
 if not isinstance(view,dict):return False
 def value(k):return view.get(k) if view.get(k) is not None else row.get(k)
 def valid(v):return type(v) in (int,float) and math.isfinite(v) and 0<=v<=1000000 and int(v)==v
 w,l,d,p=(value(k) for k in ('wins','losses','draws','played'))
 return valid(w) and valid(l) and w+l>0 and (d is None or valid(d) and d==0) and (p is None or valid(p) and p==w+l)

