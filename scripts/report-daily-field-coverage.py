"""Audit missing columns of the canonical five-sport daily boards, not global fixture coverage."""
import datetime as dt,gzip,json,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';SPORTS=('tennis','football','basketball','volleyball','badminton')
def read(p):
 return json.loads(gzip.decompress(p.read_bytes())) if p.is_file() else None
def text(v):return isinstance(v,str) and bool(v.strip()) and v.strip().lower() not in ('-','unknown','n/a','null','undefined')
def num(v):return type(v) in (int,float) and 0<=v<1e12
def odds(v):return num(v) and 1<v<100000
def measure(doc,sport):
 if doc is None:return {'status':'snapshot_missing','matches':None,'columns':{}}
 rows=doc.get('matches',[]);out={}
 def add(k,known,source,applicable=True):
  c=out.setdefault(k,{'eligible':0,'available':0,'missing':0,'sourcePlan':source})
  if applicable:c['eligible']+=1;c['available']+=int(bool(known));c['missing']+=int(not known)
 for r in rows:
  if sport=='tennis':
   if not isinstance(r,list) or len(r)<17:continue
   e=doc.get('events',{}).get(r[2],{});a,b=(doc.get('players',{}).get(k,{}) for k in r[3:5]);status=r[5]
   add('time',text(r[1]),'TennisExplorer listing / authorized order of play')
   add('tournament',text(e.get('title') or e.get('name')),'TennisExplorer event')
   add('country',text(e.get('country') or e.get('hostName')),'TennisExplorer event / official event')
   add('level',text(e.get('level')),'TennisExplorer / official tour')
   add('round',text(r[9]),'TennisExplorer event draw')
   add('gender',r[15] in ('men','women','mixed') or e.get('gender') in ('men','women','mixed'),'TennisExplorer listing')
   add('discipline',r[10] in ('singles','doubles'),'TennisExplorer listing')
   add('prize',num(e.get('prize')) and e['prize']>0 and text(e.get('currency')),'TennisExplorer event / official ATP WTA ITF')
   add('surface',text(e.get('surface')),'TennisExplorer event / official draw')
   for i,p in enumerate((a,b)):
    side='A' if i==0 else 'B';rank=(r[13] or [])
    add('participant'+side,text(p.get('name')),'TennisExplorer fixture')
    add('birthDate'+side,text(p.get('birthDate')),'TennisExplorer profile',r[10]=='singles')
    add('rankAtMatch'+side,len(rank)>i and num(rank[i]),'dated ranking archive',r[10]=='singles')
    add('price'+side,len(r[8] or [])>i and odds(r[8][i]),'TennisExplorer / verified odds archive',status not in ('cancelled','postponed'))
   add('score',text(r[7]),'TennisExplorer result',status=='completed')
  else:
   if not isinstance(r,dict):continue
   status=r.get('status')
   add('time',text(r.get('time')),'ESPN / Scores24 / AiScore / Betapilive / authorized feed')
   for k in ('competition','country','gender','discipline','a','b'):
    add(k,text(r.get(k)),'verified fixture providers')
   add('score',len(r.get('score') or [])==2 and all(v not in (None,'') for v in r['score']) and not r.get('sourceConflicts'),'verified result providers',status=='completed')
   for i,side in enumerate(('A','B')):
    p=r.get('prices') or [];s=r.get('standings') or [];st=s[i] if len(s)>i and isinstance(s[i],dict) else {}
    add('price'+side,len(p)>i and odds(p[i]) and bool(r.get('priceInfo')),'existing verified odds providers / archive',status not in ('cancelled','postponed'))
    if sport!='badminton':
     add('leagueRank'+side,num(st.get('rank')) and st['rank']>0,'ESPN / Scores24 / AiScore / licensed API standings')
     for k in ('wins','draws','losses'):
      v=(st.get('views') or {}).get('overall') or {}
      add(k+side,num(v.get(k,st.get(k))),'verified league table or historical form',sport=='football' or k!='draws')
   if sport=='football':add('priceX',odds((r.get('priceInfo') or {}).get('draw')),'verified 1X2 source',status not in ('cancelled','postponed'))
 for c in out.values():c['availablePct']=round(100*c['available']/c['eligible'],2) if c['eligible'] else None
 return {'status':'observed' if rows else 'empty_snapshot','matches':len(rows),'columns':out}
def build(dist=D,now=None):
 now=now or dt.datetime.now(ZoneInfo('Asia/Bangkok'));today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
 days={}
 for offset in range(3):
  day=(today+dt.timedelta(days=offset)).isoformat()
  days[day]={s:measure(read(dist/('daily/dates' if s=='tennis' else 'sports-daily/'+s)/(day+'.json.gz')),s) for s in SPORTS}
 doc={'schema':1,'generatedAt':now.isoformat(),'scope':'canonical stored daily fields; not live odds or worldwide completeness; no AI output measured','days':days}
 p=dist/'daily/field-coverage.json';p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(p)
 print('Daily column coverage:',json.dumps({s:{'matches':v['matches'],'missing':{k:c['missing'] for k,c in v['columns'].items()}} for s,v in days[today.isoformat()].items()}),flush=True)
 return doc
if __name__=='__main__':build()
