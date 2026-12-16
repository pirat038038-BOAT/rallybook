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
 # Only explicit played and zero draws from this scope authorize subtraction.
 recovered=False
 if not invalid and d==0 and p is not None and 0<p<=1000000 and (w is None)!=(l is None):
  known=w if w is not None else l
  if known<=p:
   w=p-l if w is None else w;l=p-w if l is None else l
   recovered=True
  else:invalid=True
 if invalid or w is None or l is None or not 0<w+l<=1000000 or d not in (None,0) or p not in (None,w+l):
  return dict(wins=None,losses=None,draws=None,played=None)
 return dict(wins=w,losses=l,draws=0,played=w+l,**({'recordRecoveryBasis':'explicit_played_and_zero_draws'} if recovered else {}))

def football_espn_view(entry,prefix,record):
 """Use explicit integer source values and display counts, rejecting conflicts.
 Scope is the provider's own overall/home/away record; no cross-scope inference.
 """
 stats=[s for s in entry.get('stats',[]) if isinstance(s,dict) and isinstance(s.get('type'),str)]
 def integer(v,signed=False):
  if type(v) in (int,float) and math.isfinite(v) and int(v)==v and abs(v)<=1000000 and (signed or v>=0):return int(v)
  if isinstance(v,str) and re.fullmatch(r'[+-]?[0-9]{1,7}' if signed else r'[0-9]{1,7}',v.strip()):
   n=int(v);return n if abs(n)<=1000000 else None
  return None
 def read(keys,signed=False):
  values=set();invalid=False
  for s in stats:
   if s['type'].lower() not in {prefix+k for k in keys}:continue
   for k in ('value','displayValue'):
    raw=s.get(k)
    if raw is None or raw=='':continue
    v=integer(raw,signed)
    if v is None:invalid=True
    else:values.add(v)
  return (next(iter(values)) if len(values)==1 and not invalid else None,invalid or len(values)>1)
 rank,rank_bad=read(('rank','playoffseed'))
 pts,pts_bad=read(('points',),True)
 w,wbad=read(('wins',));d,dbad=read(('ties','draws'));l,lbad=read(('losses',));p,pbad=read(('gamesplayed','games'))
 bad=wbad or dbad or lbad or pbad
 triples=set()
 for s in stats:
  if s['type'].lower() not in ({record,'overall'} if record=='total' else {record}):continue
  raw=s.get('displayValue')
  if raw is None or raw=='':continue
  v=counts(raw,'football')
  if not v or any(n>1000000 for n in v.values()):bad=True;continue
  triples.add((v['wins'],v['draws'],v['losses']))
 if len(triples)>1:bad=True
 if len(triples)==1:
  tw,td,tl=next(iter(triples))
  if any(a is not None and a!=b for a,b in zip((w,d,l),(tw,td,tl))):bad=True
  w=tw if w is None else w;d=td if d is None else d;l=tl if l is None else l
 if all(v is not None for v in (w,d,l)):
  n=w+d+l
  if n>1000000 or p not in (None,n):bad=True
  elif p is None:p=n
 elif p is not None and sum(v for v in (w,d,l) if v is not None)>p:bad=True
 if bad:w=d=l=p=None
 gf,gfbad=read(('goalsfor','pointsfor'));ga,gabad=read(('goalsagainst','pointsagainst'))
 gd,gdbad=read(('goaldifference','goaldifferential','pointdifferential'),True)
 if gfbad or gabad or gdbad or (gf is not None and ga is not None and gd is not None and gd!=gf-ga):
  gf=ga=gd=None
 elif gf is not None and ga is not None and gd is None:gd=gf-ga
 return {'rank':rank if rank and not rank_bad else None,'played':p,'wins':w,'draws':d,'losses':l,'for':gf,'against':ga,'difference':gd,'points':pts if not pts_bad else None,
         'record':'-'.join(map(str,(w,d,l))) if all(v is not None for v in (w,d,l)) else None}

def espn(entry,sport):
 raw={s['type'].lower():s for s in entry.get('stats',[])if s.get('type')};views={}
 for name,prefix,record in [('overall','','total'),('home','home_','home'),('away','road_','road')]:
  if sport=='football':
   views[name]=football_espn_view(entry,prefix,record);continue
  def val(*keys):return next((num(raw[prefix+k].get('value'))for k in keys if num(raw.get(prefix+k,{}).get('value'))is not None),None)
  text=raw.get(record,raw.get('overall',{})if name=='overall'else {}).get('displayValue');fallback=counts(text,sport)
  view={'rank':val('rank','playoffseed'),'played':val('gamesplayed','games'),'wins':val('wins'),'draws':val('ties','draws'),'losses':val('losses'),'for':val('pointsfor','goalsfor'),'against':val('pointsagainst','goalsagainst'),'difference':val('pointdifferential'),'points':val('points')if sport in ['football','volleyball']else None,'record':text}
  for k,v in fallback.items():
   if view.get(k)is None:view[k]=v
  if sport=='basketball':view.update(basketball_espn_record(entry,prefix,record))
  if view.get('rank')==0:view['rank']=None
  views[name]=finish(view,sport)
 return views

def basketball_aiscore_record(raw,name,prefix):
 """Validate explicit AiScore counts and W-L text before deriving totals."""
 def integer(v):
  if type(v) in (int,float) and math.isfinite(v) and 0<=v<=1000000 and int(v)==v:return int(v)
  if isinstance(v,str) and re.fullmatch(r'[0-9]{1,7}',v.strip()) and int(v)<=1000000:return int(v)
  return None
 invalid=False
 def read(*keys):
  nonlocal invalid
  vals=set()
  for k in keys:
   key=prefix+k[0].upper()+k[1:] if prefix else k
   v=raw.get(key)
   if v is None or v=='':continue
   n=integer(v)
   if n is None:invalid=True
   else:vals.add(n)
  if len(vals)>1:invalid=True
  return next(iter(vals)) if len(vals)==1 else None
 w=read('won');l=read('loss','lost');d=read('draw');p=read('total','matches')
 text=raw.get(name)
 if isinstance(text,str) and text.strip():
  pair=counts(text,'basketball')
  if pair:
   rw,rl=pair['wins'],pair['losses']
   if (w is not None and w!=rw) or (l is not None and l!=rl):invalid=True
   w=rw if w is None else w;l=rl if l is None else l
  elif re.fullmatch(r'[0-9\s-]+',text.strip()):invalid=True
 recovered=False
 if not invalid and d==0 and p is not None and 0<p<=1000000 and (w is None)!=(l is None):
  known=w if w is not None else l
  if known<=p:
   w=p-l if w is None else w;l=p-w if l is None else l
   recovered=True
  else:invalid=True
 if invalid or d not in (None,0) or (w is not None and l is not None and (w+l>1000000 or p not in (None,w+l))):
  return dict(wins=None,losses=None,draws=None,played=None)
 if w is not None and l is not None:
  return dict(wins=w,losses=l,draws=0,played=w+l,**({'recordRecoveryBasis':'explicit_played_and_zero_draws'} if recovered else {}))
 return dict(wins=w,losses=l,draws=d,played=p)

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
  if sport=='basketball':view.update(basketball_aiscore_record(raw,name,prefix))
  views[name]=finish(view,sport)
 return views

def football_scores24_view(raw,name,suffix):
 """Strict integer counts within one native league table scope."""
 def integer(v,signed=False):
  if type(v) in (int,float) and math.isfinite(v) and int(v)==v and abs(v)<=1000000 and (signed or v>=0):return int(v)
  if isinstance(v,str) and re.fullmatch(r'[+-]?[0-9]{1,7}' if signed else r'[0-9]{1,7}',v.strip()):
   n=int(v);return n if abs(n)<=1000000 else None
  return None
 def read(keys,signed=False):
  values=set();bad=False
  for k in keys:
   v=raw.get(k)
   if v is None or v=='':continue
   n=integer(v,signed)
   if n is None:bad=True
   else:values.add(n)
  return (next(iter(values)) if len(values)==1 and not bad else None,bad or len(values)>1)
 rank,_=read(('position'+suffix,) if raw.get('position'+suffix) is not None or name!='overall' else ('position',))
 points,_=read(('points'+suffix,),True)
 w,wb=read(('win'+suffix,));d,db=read(('draw'+suffix,));l,lb=read(('loss'+suffix,));p,pb=read(('matches'+suffix,))
 bad=wb or db or lb or pb
 if all(v is not None for v in (w,d,l)):
  total=w+d+l
  if total>1000000 or p not in (None,total):bad=True
  elif p is None:p=total
 elif p is not None and sum(v for v in (w,d,l) if v is not None)>p:bad=True
 if bad:w=d=l=p=None
 gf,gfb=read(('goalsFor'+suffix,));ga,gab=read(('goalsAgainst'+suffix,))
 gd,gdb=read(('goalDifference'+suffix,'goalDiff'+suffix),True)
 if gfb or gab or gdb or (gf is not None and ga is not None and gd is not None and gd!=gf-ga):
  gf=ga=gd=None
 elif gf is not None and ga is not None and gd is None:gd=gf-ga
 return dict(rank=rank if rank and rank>0 else None,points=points,played=p,wins=w,draws=d,losses=l,
             **{'for':gf,'against':ga,'difference':gd})

def scores24(raw,sport):
 views={}
 for name,suffix in [('overall','Total'),('home','Home'),('away','Away')]:
  if sport=='football':
   views[name]=football_scores24_view(raw,name,suffix);continue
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

