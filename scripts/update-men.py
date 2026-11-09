"""Merge public 2026 ATP/Challenger results; keep original ITF records.
Usage: python scripts/update-men.py /path/to/downloads
Inputs: ATP CSV 2026.csv, tmlchallenger.txt, tmlq.txt, tmlongoing.txt,
tmlchongoing.txt; optional TennisTale results1.json/results2.json.
Source: https://stats.tennismylife.org/tennis-match-database
"""
import csv,json,re,sys,unicodedata,datetime,pathlib,collections
ROOT=pathlib.Path(__file__).resolve().parents[1]; DATA=pathlib.Path(sys.argv[1]); DIST=ROOT/'dist'
s=(DIST/'male-data.js').read_text();obj={k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',s)}
players=obj['malePlayers']; events=obj['maleEvents']
def norm(s):return re.sub('[^a-z0-9]','',unicodedata.normalize('NFD',s).encode('ascii','ignore').decode().lower())
byname={norm(p['name']):p for p in players}; byslug={p.get('slug'):p for p in players}
buckets={p.stem:json.loads(p.read_text()) for p in (DIST/'men/2026/matches').glob('*.json')}
def record(p):return buckets[str(p['bucket'])][str(p['id'])]
def canonical(k):
 a=k.split('-');return a[0]+'-'+str(int(a[-1])) if a[-1].isdigit() else k
existingevents={canonical(k):k for k in events}
def key(r):return (canonical(r[13]),norm(r[5]),r[4])
lookup={p['id']:{key(r):i for i,r in enumerate(record(p)['rows'])} for p in players}; added=updated=0
for filename in ['2026.csv','tmlchallenger.txt','tmlq.txt','tmlongoing.txt','tmlchongoing.txt']:
 f=DATA/filename
 if not f.exists():continue
 for m in csv.DictReader(f.open()):
  if not m.get('score') or re.search(r'W/O|DEF|Walkover',m['score'],re.I):continue
  date=datetime.datetime.strptime(m['tourney_date'],'%Y%m%d').date().isoformat()
  if date>'2026-11-02':continue
  eid=m['tourney_id'];eid=existingevents.get(canonical(eid),eid)
  level={'G':'Grand Slam','M':'ATP Masters 1000','500':'ATP 500','250':'ATP 250','C':'ATP Challenger (ยังไม่แยกระดับ)','F':'ATP Finals','D':'Davis Cup'}.get(m['tourney_level'],m['tourney_name'] if m['tourney_name']=='United Cup' else 'ATP Tour (ยังไม่แยกระดับ)')
  if eid not in events:events[eid]={'title':m['tourney_name'],'level':level,'host':None,'prize':None,'currency':None};existingevents[canonical(eid)]=eid
  elif m['tourney_level'] in ['500','250','M','G','C','D']:events[eid]['level']=level
  events[eid]['resultsSource']='https://stats.tennismylife.org/tennis-match-database'
  for side,opp,win in [('winner','loser',1),('loser','winner',0)]:
   p=byname.get(norm(m[side+'_name']))
   if not p:continue
   o=byname.get(norm(m[opp+'_name'])); rank=int(m[opp+'_rank']) if m[opp+'_rank'].isdigit() else None
   try:age=int(float(m[opp+'_age']))
   except:age=None
   row=[date,int(m['match_num']),m['tourney_name'],m['surface'].upper(),m['round'],m[opp+'_name'],rank,win,m['score'],'R' if 'RET' in m['score'].upper() else 'W',o['id'] if o else None,not rank,'event' if rank else 'no_record',eid,m.get('indoor'),age,None,None,m[opp+'_ioc'],'TennisMyLife']
   rows=record(p)['rows']; idx=lookup[p['id']].get(key(row))
   if idx is None:lookup[p['id']][key(row)]=len(rows);rows.append(row);added+=1
   else:rows[idx]=row;updated+=1
# Add finished results missing from the latest public CSV; no fixture is counted as a result.
future={}; seen=set()
rounds={'Final':'F','Semi-final':'SF','Semi-finals':'SF','Quarter-final':'QF','Quarter-finals':'QF','Round of 16':'R16','Round of 32':'R32','Round of 64':'R64','Round of 128':'R128'}
for filename in ['results1.json','results2.json']:
 f=DATA/filename
 if not f.exists():continue
 for m in json.loads(f.read_text()).get('matches',[]):
  if m.get('gender')!='men' or m['id'] in seen:continue
  seen.add(m['id'])
  for side,opp in [('p1','p2'),('p2','p1')]:
   p=byslug.get(m.get(side,{}).get('profile')) or byname.get(norm(m.get(side,{}).get('name','')))
   if not p:continue
   if not m['finished']:
    if m['date']<'2026-11-02':continue
    future.setdefault(str(p['id']),[]).append({'id':m['id'],'date':m['date'],'time':None,'tournament':m['tournament'],'opponent':m[opp]['name'],'opponentId':(byslug.get(m[opp].get('profile')) or {}).get('id'),'round':m.get('qround') or m['round'],'qualifying':m.get('qual',False),'status':'withdrawn' if m.get('wo') else 'scheduled','source':'https://tennistale.com/matches','observedAt':'2026-11-02'})
    continue
   if not m.get('winner') or m.get('wo') or m['date']>'2026-11-02':continue
   round=rounds.get(m.get('qround') or m['round'],m['round']);round=('Q'+('2' if round=='F' else '1')) if m.get('qual') else round
   # Daily feed only supplies current results; match by opponent/round/week to avoid duplicate final records.
   rows=record(p)['rows'];o=m[opp]; matchdate=datetime.date.fromisoformat(m['date'])
   if any(norm(r[5])==norm(o['name']) and r[4]==round and abs((matchdate-datetime.date.fromisoformat(r[0])).days)<=9 for r in rows):continue
   candidates=[(k,e) for k,e in events.items() if norm(m['tournament']) in norm(e['title']) and (k.startswith('2026'))]
   eid=next((k for k,e in reversed(candidates)), 'daily-'+str(m['tournamentKey']))
   if eid not in events:events[eid]={'title':m['tournament'],'level':'ไม่ระบุระดับ','host':None,'prize':None,'currency':None}
   score=' '.join((x['a']+'-'+x['b'] if m['winner']=='p1' else x['b']+'-'+x['a']) for x in m.get('sets',[]))
   if not score:continue
   row=[m['date'],m['id'],m['tournament'],next((r[3] for r in rows if r[13]==eid),''),round,o['name'],None,int(m['winner']==side),score,'W',(byslug.get(o.get('profile')) or {}).get('id'),False,'unknown',eid,None,None,m['date'],None,o.get('cc','').upper(),'TennisTale'];rows.append(row);added+=1
for p in players:
 rows=record(p)['rows'];rows.sort(key=lambda r:(r[0],r[1]),reverse=True)
for k,b in buckets.items():(DIST/'men/2026/matches'/f'{k}.json').write_text(json.dumps(b,ensure_ascii=False,separators=(',',':')))
(DIST/'male-data.js').write_text(''.join('const '+k+'='+json.dumps(v,ensure_ascii=False,separators=(',',':'))+';\n' for k,v in obj.items()))
(DIST/'men/2026/upcoming.json').write_text(json.dumps({'asOf':'2026-11-02','players':future},ensure_ascii=False,separators=(',',':')))
print(json.dumps({'addedPlayerResults':added,'updatedPlayerResults':updated,'scheduledPlayerRows':sum(map(len,future.values())),'playersWithResults':sum(bool(record(p)['rows']) for p in players),'latestResult':max(r[16] or r[0] for p in players for r in record(p)['rows'])}))
