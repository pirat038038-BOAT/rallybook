import collections
"""Free ESPN daily snapshots, Bangkok dates, retained history on partial failures."""
import argparse,copy,concurrent.futures,datetime as dt,gzip,json,pathlib,urllib.request,re,runpy,unicodedata,time
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/sports-daily';TZ=ZoneInfo('Asia/Bangkok')
CONTEXT=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
EXPANDED=runpy.run_path(str(ROOT/'scripts/expanded-sports.py'))
SCORES=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
BWF_IMPORT=runpy.run_path(str(ROOT/'scripts/badminton-order-of-play.py'))
SPORTSAPI=runpy.run_path(str(ROOT/'scripts/badminton-sportsapi.py'))
BADMINTONAPI=runpy.run_path(str(ROOT/'scripts/badminton-yesterday-results.py'))
VOLLEYBALL_RETAIN=runpy.run_path(str(ROOT/'scripts/volleyball-result-retention.py'))
FEEDS={'football':[('soccer/all','ฟุตบอลใน scoreboard รวม ESPN')],'basketball':[('basketball/nba','NBA'),('basketball/wnba','WNBA'),('basketball/mens-college-basketball','NCAA ชาย'),('basketball/womens-college-basketball','NCAA หญิง')],'volleyball':[('volleyball/womens-college-volleyball','NCAA หญิง'),('volleyball/mens-college-volleyball','NCAA ชาย')],'badminton':[]}
def read(p):return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())
def save(p,d):
 p.parent.mkdir(parents=True,exist_ok=True);b=json.dumps(d,ensure_ascii=False,separators=(',',':')).encode();tmp=p.with_suffix('.tmp');tmp.write_bytes(gzip.compress(b,mtime=0) if p.suffix=='.gz' else b);tmp.replace(p)
def espn_scoreboard_url(feed,day):
 # Explicit Division I scope: ESPN's default college board may be Top 25.
 # Preserve the existing request count and all other sports' URLs.
 url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000'
 if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):
  url+='&groups=50'
 return url
def ncaa_event_identity(event):
 # Reject ambiguous sides and naive dates before generic normalization.
 def positive_id(value):
  return isinstance(value,str) and re.fullmatch(r'[1-9][0-9]*',value) is not None
 competitions=event.get('competitions')
 if not isinstance(competitions,list) or len(competitions)!=1 or not isinstance(competitions[0],dict):
  raise ValueError('invalid_competition_identity')
 people=competitions[0].get('competitors')
 if not isinstance(people,list) or len(people)!=2 or not all(isinstance(p,dict) for p in people):
  raise ValueError('invalid_team_identity')
 if {p.get('homeAway') for p in people}!={'home','away'}:
  raise ValueError('invalid_team_identity')
 for p in people:
  team=p.get('team')
  if not positive_id(p.get('id')) or not isinstance(team,dict) or not isinstance(team.get('displayName'),str) or not team['displayName'].strip():
   raise ValueError('invalid_team_identity')
  if team.get('id') is not None and team['id']!=p['id']:
   raise ValueError('invalid_team_identity')
 if people[0]['id']==people[1]['id']:
  raise ValueError('invalid_team_identity')
 stamp=event.get('date')
 if not isinstance(stamp,str):
  raise ValueError('invalid_start_time')
 try:
  start=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
  if start.utcoffset() is None:raise ValueError('naive timestamp')
 except (ValueError,OverflowError):raise ValueError('invalid_start_time') from None
def ncaa_final_consistent(event,row):
 if row.get('status')!='completed':return
 scores=row.get('score')
 if not isinstance(scores,list) or len(scores)!=2 or not all(isinstance(s,str) and re.fullmatch(r'[0-9]{1,4}',s) for s in scores):
  raise ValueError('invalid_final_score')
 a,b=map(int,scores)
 if a==b:raise ValueError('invalid_final_score')
 winner=1 if a>b else 2
 people=event['competitions'][0]['competitors']
 reported=[1 if p['homeAway']=='home' else 2 for p in people if p.get('winner') is True]
 if len(reported)>1 or (reported and reported[0]!=winner) or row.get('winner') not in (None,winner):
  raise ValueError('final_winner_conflict')
def ncaa_scoreboard_rows(doc,feed,label,checked):
 # A malformed or duplicate event must not invalidate other valid fixtures.
 events=doc.get('events')
 if not isinstance(events,list):raise ValueError('Invalid ESPN events')
 league_meta=(doc.get('leagues') or [{}])[0]
 if not isinstance(league_meta,dict):raise ValueError('Invalid ESPN league metadata')
 if league_meta.get('slug') and league_meta['slug']!=feed.split('/',1)[1]:raise ValueError('NCAA feed league mismatch')
 expected='women' if feed=='basketball/womens-college-basketball' else 'men'
 counts=collections.Counter()
 for event in events:
  if isinstance(event,dict) and isinstance(event.get('id'),str) and re.fullmatch(r'[1-9][0-9]*',event['id']):
   counts[event['id']]+=1
 rows=[];rejected=[]
 for event in events:
  eid=event.get('id') if isinstance(event,dict) else None
  if not isinstance(eid,str) or not re.fullmatch(r'[1-9][0-9]*',eid):
   rejected.append({'id':'','error':'invalid_event_id'});continue
  if counts[eid]!=1:
   rejected.append({'id':eid,'error':'duplicate_event_id'});continue
  try:
   ncaa_event_identity(event)
   row=normalize(event,'basketball',league_meta.get('name') or label,checked,feed,league_meta)
   if row.get('gender') not in ('',None,expected):raise ValueError('feed_gender_conflict')
   # altGameNote may replace a gendered league label; feed provides explicit gender.
   row['gender']=expected
   if not row.get('aId') or not row.get('bId') or str(row['aId'])==str(row['bId']):
    raise ValueError('invalid_team_identity')
   ncaa_final_consistent(event,row)
   rows.append(row)
  except (KeyError,TypeError,ValueError,IndexError,AttributeError,OverflowError) as e:
   rejected.append({'id':eid,'error':type(e).__name__ if str(e) not in ('feed_gender_conflict','invalid_team_identity','invalid_competition_identity','invalid_start_time','invalid_final_score','final_winner_conflict') else str(e)})
 return rows,rejected
def get(url):
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=9) as r:return json.load(r)
def football_match_events(competition,team_ids):
 # Scoreboard details are event observations, not a complete play-by-play.
 details=competition.get('details')
 if not isinstance(details,list):return None
 def txt(v):return v.strip() if isinstance(v,str) and v.strip() else None
 events=[];seen=set()
 for raw in details:
  if not isinstance(raw,dict):continue
  typ=raw.get('type');clock=raw.get('clock');team=raw.get('team')
  label=txt(typ.get('text')) if isinstance(typ,dict) else None
  minute=txt(clock.get('displayValue')) if isinstance(clock,dict) else None
  tid=str(team.get('id')) if isinstance(team,dict) else None
  if not label or not minute or tid not in team_ids:continue
  athletes=[]
  for athlete in raw.get('athletesInvolved') or []:
   if not isinstance(athlete,dict):continue
   pid=str(athlete.get('id'));name=txt(athlete.get('displayName')) or txt(athlete.get('fullName'))
   if re.fullmatch(r'[0-9]+',pid) and int(pid)>0 and name and not any(p['id']==pid for p in athletes):athletes.append({'id':pid,'name':name})
  event={'teamId':tid,'clock':minute,'type':label,'athletes':athletes}
  # Preserve source type verbatim; do not infer scorer/assist/substitution roles.
  for key in ('scoringPlay','redCard','yellowCard','ownGoal','penaltyKick'):
   if type(raw.get(key)) is bool:event[key]=raw[key]
  eid=raw.get('id')
  if isinstance(eid,(str,int)) and not isinstance(eid,bool) and str(eid).strip():
   eid=str(eid)
   if eid in seen:continue
   seen.add(eid);event['id']=eid
  events.append(event)
 return events

def football_player_match_stats(entry):
 # Accept only explicitly named numeric per-match roster stats. Do not use
 # season totals, generic scoring events, or the score of the team.
 keys={'minutesPlayed','goals','assists','yellowCards','redCards'}
 raw=entry.get('stats')
 result={}
 if isinstance(raw,list):
  candidates={}
  for stat in raw:
   if not isinstance(stat,dict) or stat.get('name') not in keys:continue
   v=stat.get('value')
   if type(v) is int and 0<=v<=9007199254740991:n=v
   elif isinstance(v,str) and re.fullmatch(r'[0-9]{1,15}',v):n=int(v)
   else:n=None
   candidates.setdefault(stat['name'],[]).append(n)
  for k,values in candidates.items():
   if None not in values and len(set(values))==1:result[k]=values[0]
 # An explicit played flag is separate from being listed in the squad.
 if type(entry.get('played')) is bool:result['played']=entry['played']
 if result.get('played') is False and any(result.get(k,0)>0 for k in ('minutesPlayed','goals','assists')):
  result.pop('played',None)
  for k in ('minutesPlayed','goals','assists'):result.pop(k,None)
 return result

def football_match_lineups(event,competition,team_ids):
 # Optional explicit roster objects only. Do not derive lineups from team squads
 # or involved athletes in scoring plays. No additional network requests here.
 lists=[x for x in (competition.get('rosters'),event.get('rosters')) if isinstance(x,list)]
 if not lists or len(lists)==2 and lists[0]!=lists[1]:return None
 def txt(v):return v.strip() if isinstance(v,str) and v.strip() else None
 def ident(v):
  s=str(v)
  return s if re.fullmatch(r'[0-9]+',s) and int(s)>0 else None
 candidates={}
 for group in lists[0]:
  if not isinstance(group,dict) or not isinstance(group.get('team'),dict):continue
  tid=ident(group['team'].get('id'))
  if tid not in team_ids:continue
  candidates.setdefault(tid,[]).append(group)
 result=[]
 for tid in team_ids:
  groups=candidates.get(tid,[])
  if len(groups)!=1:continue
  group=groups[0];raw=group.get('roster')
  if not isinstance(raw,list):continue
  players=[];seen=set();ambiguous=False
  for entry in raw:
   if not isinstance(entry,dict) or not isinstance(entry.get('athlete'),dict):continue
   athlete=entry['athlete'];pid=ident(athlete.get('id'))
   name=txt(athlete.get('displayName')) or txt(athlete.get('fullName'))
   if not pid or not name:continue
   if pid in seen:ambiguous=True;break
   seen.add(pid);pos=entry.get('position');jersey=entry.get('jersey')
   players.append({'id':pid,'name':name,'starter':entry.get('starter') if type(entry.get('starter')) is bool else None,
     'position':(txt(pos.get('displayName')) or txt(pos.get('abbreviation'))) if isinstance(pos,dict) else None,
     'jersey':str(jersey) if isinstance(jersey,(str,int)) and not isinstance(jersey,bool) else None,'matchStats':football_player_match_stats(entry)})
  if ambiguous or not players:continue
  formation=txt(group.get('formation'))
  if not formation or not re.fullmatch(r'[1-9](?:-[1-9]){2,4}',formation) or sum(map(int,formation.split('-')))!=10:formation=None
  starters=sum(x['starter'] is True for x in players)
  # A full XI requires exactly 11 explicitly marked starters, not a list length of 11.
  result.append({'teamId':tid,'formation':formation,'players':players,'elevenConfirmed':starters==11})
 if len(result)==2 and {p['id'] for p in result[0]['players']} & {p['id'] for p in result[1]['players']}:return []
 return result

def football_regulation_halves(event,competition,home,away):
 # Only explicit period IDs, finished regulation time, and reconciled totals.
 # Untagged linescores may omit periods or contain shootout scores.
 status=competition.get('status',event.get('status',{})).get('type',{})
 if status.get('completed') is not True or status.get('name')!='STATUS_FULL_TIME':return None
 def num(v):
  if type(v) is int and 0<=v<=9007199254740991:return v
  if isinstance(v,str) and re.fullmatch(r'[0-9]{1,15}',v):return int(v)
  return None
 sides=[]
 for team in (home,away):
  raw=team.get('linescores')
  if not isinstance(raw,list) or len(raw)!=2:return None
  values={}
  for item in raw:
   if not isinstance(item,dict):return None
   p=num(item.get('period'));v=num(item.get('value',item.get('displayValue')))
   if p not in (1,2) or p in values or v is None:return None
   if 'displayValue' in item and num(item['displayValue'])!=v:return None
   values[p]=v
  if sum(values.values())!=num(team.get('score')):return None
  sides.append([values[1],values[2]])
 return {'basis':'ESPN explicit period IDs, regulation final','periods':[1,2],'scores':sides}

def football_match_metadata(event,competition,home,away,source,checked):
 # Only fields explicitly present in the existing ESPN scoreboard response.
 def text(value):return value.strip() if isinstance(value,str) and value.strip() else None
 def count(value):
  if type(value) is int and value>=0:return value
  if isinstance(value,str) and re.fullmatch(r'[0-9]+',value):return int(value)
  return None
 venue=competition.get('venue') or {}
 if not isinstance(venue,dict):venue={}
 address=venue.get('address') or {}
 if not isinstance(address,dict):address={}
 officials=[]
 for official in competition.get('officials') or []:
  if not isinstance(official,dict):continue
  name=text(official.get('fullName')) or text(official.get('displayName'))
  position=official.get('position')
  role=text(position.get('displayName')) if isinstance(position,dict) else text(position)
  if name and {'name':name,'role':role} not in officials:officials.append({'name':name,'role':role})
 neutral=competition.get('neutralSite')
 return {'provider':'ESPN','eventId':str(event['id']),'teamIds':[str(home['id']),str(away['id'])],
 'source':source,'checkedAt':checked,'start':event.get('date'),'homeAwayVerified':True,
 'venue':{'name':text(venue.get('fullName')),'city':text(address.get('city')),'country':text(address.get('country')),'capacity':count(venue.get('capacity'))},
 'attendance':count(competition.get('attendance')) if (competition.get('status',event.get('status',{})).get('type',{}).get('state') in ('in','post')) else None,
 'neutralSite':neutral if type(neutral) is bool else None,'regulationHalves':football_regulation_halves(event,competition,home,away),'officials':officials,'events':football_match_events(competition,[str(home['id']),str(away['id'])]),'lineups':football_match_lineups(event,competition,[str(home['id']),str(away['id'])])}

def volleyball_espn_feed_metadata(row,feed,league_meta):
 # NCAA scoreboard scope proves team competition and gender independently
 # of free-text altGameNote (e.g. a tournament title). Never infer venue country.
 expected={'volleyball/womens-college-volleyball':'women','volleyball/mens-college-volleyball':'men'}.get(feed)
 if not expected:return row
 if not isinstance(league_meta,dict):raise ValueError('Invalid volleyball league metadata')
 if league_meta.get('slug') and league_meta['slug']!=feed.split('/',1)[1]:raise ValueError('Volleyball feed league mismatch')
 if row.get('gender') not in (None,'',expected):raise ValueError('Volleyball feed gender conflict')
 if row.get('discipline') not in (None,'','teams'):raise ValueError('Volleyball feed discipline conflict')
 row['gender']=expected;row['discipline']='teams'
 return row

def normalize(event,sport,label,checked,feed=None,league_meta=None):
 competition=event['competitions'][0];people=competition.get('competitors',[]);home=next((p for p in people if p.get('homeAway')=='home'),None);away=next((p for p in people if p.get('homeAway')=='away'),None)
 if not home or not away:raise ValueError('Missing ordered home/away identity')
 stamp=event.get('date');start=dt.datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(TZ);t=competition.get('status',event.get('status',{})).get('type',{});name=t.get('name','');state=t.get('state');status='postponed' if 'POSTPON' in name else 'cancelled' if 'CANCEL' in name else 'completed' if t.get('completed') else 'live' if state=='in' else 'scheduled' if state=='pre' else 'unconfirmed';known=status in ('completed','live');scores=[str(p.get('score','')) if known else None for p in (home,away)];winner=None
 if status=='completed':
  wins=[i+1 for i,p in enumerate((home,away)) if p.get('winner') is True]
  if len(wins)==1:winner=wins[0]
  elif sport=='football' and scores[0] is not None and scores[0]==scores[1]:winner='draw'
 league=competition.get('altGameNote') or label
 source=next((l['href'] for l in event.get('links',[]) if l.get('href','').startswith('https://www.espn.com/')),'https://www.espn.com/');slug=(league_meta or {}).get('slug') or (feed.split('/',1)[1] if feed and not feed.endswith('/all') else None)
 if not slug:
  for book in competition.get('odds') or []:
   if not isinstance(book,dict):continue
   for side in ['home','away']:
    for phase in ['close','open']:
     tag=CONTEXT['nested'](book,'moneyline',side,phase,'link','tracking','tags','league')
     if tag:slug=tag
 year=event.get('season',{}).get('year') or (league_meta or {}).get('season',{}).get('year');kind='soccer' if sport=='football' else sport;key='ESPN|'+kind+'/'+slug+'|'+str(year) if slug and year else None
 contexts=[{'provider':'ESPN','teamIds':[str(home['id']),str(away['id'])],'leagueName':label,'leagueSlug':slug,'seasonYear':year,'feed':kind+'/'+slug if slug else None,'tableKey':key,'source':source}] if key else []
 details={}
 if sport=='football':details['matchMetadata']=football_match_metadata(event,competition,home,away,source,checked)
 series=competition.get('series') or {}
 if isinstance(series,dict) and isinstance(series.get('title'),str):details['round']=series['title']
 if competition.get('endDateActual'):details['endTime']=competition['endDateActual']
 if sport=='football' and type(competition.get('timeValid')) is bool:details['kickoffConfirmed']=competition['timeValid']
 row={**details,'id':'espn-'+sport+'-'+event['id'],'date':start.date().isoformat(),'time':start.strftime('%H:%M') if competition.get('timeValid',True) else None,'start':stamp,'a':home['team']['displayName'],'b':away['team']['displayName'],'aId':home['id'],'bId':away['id'],'competition':league,'countryBasis':'venue','country':competition.get('venue',{}).get('address',{}).get('country') or event.get('venue',{}).get('address',{}).get('country') or '', 'gender':'women' if re.search(r'women|NCAAW|หญิง|Liga F|Vrouwen|Première Ligue',league,re.I) else 'men' if re.search(r"men['’]s|NCAAM|ชาย|National Basketball Association",league,re.I) else '', 'status':status,'statusDetail':competition.get('status',{}).get('type',{}).get('detail',''),'score':scores,'winner':winner,'periodScores':[[p.get('displayValue',p.get('value')) for p in team.get('linescores',[])] for team in (home,away)],'prices':[None,None],'source':next((l['href'] for l in event.get('links',[]) if l.get('href','').startswith('https://www.espn.com/')),'https://www.espn.com/'),'provider':'ESPN','checkedAt':checked,'sourceContexts':contexts,'priceQuotes':CONTEXT['espn_quotes'](competition,source,checked,sport)}
 return volleyball_espn_feed_metadata(row,feed,league_meta or {}) if sport=='volleyball' else row

def identity(name):return ''.join(c for c in unicodedata.normalize('NFKD',name).casefold() if c.isalnum() and not unicodedata.combining(c))
def badminton_field_fill(target,source):
 # Called only after an unambiguous exact fixture association. Require
 # independent evidence for each newly recovered field, not a guessed value.
 if target.get('sourceConflicts') or source.get('sourceConflicts'):return
 if not all(isinstance(source.get(k),str) and source[k].strip() for k in ('provider','source','checkedAt')):return
 def valid_stamp(v):
  try:return dt.datetime.fromisoformat(v.replace('Z','+00:00')).tzinfo is not None
  except (ValueError,TypeError,AttributeError):return False
 if not valid_stamp(source['checkedAt']):return
 evidence={k:source[k] for k in ('provider','source','checkedAt')}
 evidence['sourceMatchId']=source.get('id')
 def present(v):
  return isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
 def field_proof(field):
  proofs=source.get('fieldEvidence')
  if proofs is not None and not isinstance(proofs,dict):return None
  def conflicted(provider,url):
   return any(isinstance(x,dict) and x.get('provider')==provider and x.get('source')==url and x.get('mappingConflict') for r in (source,target) for x in r.get('alsoReportedBy',[]) or [])
  if not proofs or field not in proofs:return None if conflicted(source['provider'],source['source']) else dict(evidence)
  proof=proofs[field]
  if not isinstance(proof,dict) or not all(isinstance(proof.get(k),str) and proof[k].strip() for k in ('provider','source','checkedAt')) or not valid_stamp(proof['checkedAt']):return None
  if conflicted(proof['provider'],proof['source']):return None
  # A previously merged source can legitimately carry another provider's
  # original evidence. Accept only its own or independently recorded source.
  if proof['provider']!=source['provider'] and not any(isinstance(x,dict) and x.get('provider')==proof['provider'] and x.get('source')==proof['source'] for x in source.get('alsoReportedBy',[]) or []):return None
  return copy.deepcopy(proof)
 def save_proof(field,proof):
  if not isinstance(target.get('fieldEvidence'),dict):target['fieldEvidence']={}
  target['fieldEvidence'][field]=proof
 for field in ('country','round','gender','discipline'):
  if not present(target.get(field)) and present(source.get(field)):
   proof=field_proof(field)
   if proof is None:continue
   target[field]=source[field].strip()
   if field=='country':target['countryBasis']=source.get('countryBasis')
   save_proof(field,proof)
 # Only a completed, agreeing result can supply missing final game scores.
 # A truncated or contradictory series cannot replace even a partial one.
 def scores(r):
  v=r.get('score')
  return [str(x) for x in v] if isinstance(v,list) and len(v)==2 and all(re.fullmatch(r'[0-2]',str(x)) for x in v) else None
 def games(r):
  p=r.get('periodScores')
  if not isinstance(p,list) or len(p)!=2 or not all(isinstance(v,list) for v in p) or len(p[0])!=len(p[1]) or len(p[0]) not in (2,3):return None
  wins=[0,0]
  try:
   for x,y in zip(*p):
    if isinstance(x,bool) or isinstance(y,bool) or wins[0]==2 or wins[1]==2:return None
    if not all(re.fullmatch(r'[0-9]+',str(v)) for v in (x,y)):return None
    x,y=int(x),int(y);hi,lo=max(x,y),min(x,y)
    if lo<0 or not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):return None
    wins[int(y>x)]+=1
  except (ValueError,TypeError):return None
  return p if list(map(str,wins))==scores(r) and max(wins)==2 and type(r.get('winner')) is int and r.get('winner')==wins.index(2)+1 else None
 if target.get('status')==source.get('status')=='completed' and type(target.get('winner')) is int and type(source.get('winner')) is int and target.get('winner')==source.get('winner') and scores(target)==scores(source) and not re.search(r'retir|walkover|walk.over|withdraw|abandon|cancel|default|awarded',str(target.get('statusDetail') or '')+' '+str(source.get('statusDetail') or ''),re.I):
  # Agreeing final match totals do not prove that individual game scores
  # agree. Preserve disputes across refreshes even when the next report
  # repeats one of the previously disputed observations.
  if target.get('periodScoreConflict') or source.get('periodScoreConflict'):
   target['periodScoreConflict']=True
   return
  good=games(source);current=games(target);old=target.get('periodScores') or [[],[]]
  if good and current and [[int(v) for v in side] for side in good]!=[[int(v) for v in side] for side in current]:
   if field_proof('periodScores') is not None:
    target['periodScoreConflict']=True
   return
  if good and not current and isinstance(old,list) and len(old)==2 and all(isinstance(x,list) and len(x)<=len(y) and [str(v) for v in x]==[str(v) for v in y[:len(x)]] for x,y in zip(old,good)):
   proof=field_proof('periodScores')
   if proof is not None:
    target['periodScores']=copy.deepcopy(good);save_proof('periodScores',proof)
def badminton_retain_final(prior,row):
 # Same source event, regular completed result: a contradictory new
 # observation must not silently replace a previously confirmed final.
 # Keep original observation times and make the discrepancy reviewable.
 if prior.get('id')!=row.get('id') or prior.get('provider')!=row.get('provider') or prior.get('status')!='completed' or row.get('status')!='completed':return None
 if any(prior.get(k)!=row.get(k) for k in ('date','start','aId','bId')):return None
 def score(r):
  v=r.get('score')
  if not isinstance(v,list) or len(v)!=2 or not all(re.fullmatch(r'[0-2]',str(x)) for x in v):return None
  v=list(map(str,v))
  return v if sorted(v) in (['0','2'],['1','2']) else None
 def winner(r):
  w=r.get('winner')
  return w if type(w) is int and w in (1,2) else None
 a,b=score(prior),score(row);old_w,new_w=winner(prior),winner(row)
 if a is None or b is None:return None
 if prior.get('sourceConflicts') or a!=b or (old_w is not None and new_w is not None and old_w!=new_w):
  saved=copy.deepcopy(prior)
  conflicts=saved.get('sourceConflicts')
  if not isinstance(conflicts,list):conflicts=[{'reason':'previously_disputed_result'}] if conflicts else []
  if a!=b or (old_w is not None and new_w is not None and old_w!=new_w):
   proof={k:copy.deepcopy(row.get(k)) for k in ('provider','source','score','winner','checkedAt')}
   proof['reason']='contradictory_same_source_final'
   # Repeated hourly observations must not grow the conflict log.
   if not any(isinstance(x,dict) and all(x.get(k)==proof.get(k) for k in ('provider','source','score','winner','reason')) for x in conflicts):conflicts.append(proof)
  saved['sourceConflicts']=conflicts[-50:];saved['winner']=None
  return saved
 return None
def badminton_name_key(value):
 # A comma explicitly denotes surname, given names; no inferred initials.
 if not isinstance(value,str):return ''
 v=value.strip()
 if v.count(',')==1 and '/' not in v and '+' not in v and '&' not in v:
  surname,given=(x.strip() for x in v.split(','))
  if surname and given and all(len(x.rstrip('.'))>1 for x in given.split()):
   v=given+' '+surname
 return identity(v)
def badminton_competition_key(value,with_category=False):
 # Recognize explicit terminal category words with provider punctuation.
 # Keep the event edition, location, level and all other title text.
 v=value.strip() if isinstance(value,str) else ''
 gender=discipline=None
 title=re.search(r'(?:[,.]\s*|\s+)(?:(men|women|mixed)(?:[,.]\s*|\s+))?(singles|doubles)$',v,re.I)
 if title:
  gender=title[1].lower() if title[1] else None
  discipline=title[2].lower()
  v=v[:title.start()].strip()
 else:
  # Actual Scores24 boards use explicit terminal comma/period codes.
  # Require the delimiter so a bare word or part of the event name cannot
  # be interpreted as a category. Preserve the explicit edition year.
  code=re.search(r'[,.]\s*(MS|WS|MD|WD|XD)
 key=identity(v)
 return (key,gender,discipline) if with_category else key
def badminton_category_recovery(rows,now):
 # Fill only missing fields from an explicit terminal source title, never
 # from a player's name, the tournament's gender mix or a guessed default.
 audit={'genderFilled':0,'disciplineFilled':0,'conflictingRows':0,'unverifiedRows':0}
 missing=lambda v:v is None or isinstance(v,str) and v.strip().casefold() in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
 for row in rows:
  key,gender,discipline=badminton_competition_key(row.get('competition'),with_category=True)
  claims={'gender':gender,'discipline':discipline}
  if not key or not any(claims.values()):continue
  if any(value and not missing(row.get(field)) and (not isinstance(row[field],str) or row[field].strip().casefold()!=value) for field,value in claims.items()) or (gender=='mixed' and (discipline=='singles' or row.get('discipline')=='singles')) or (discipline=='singles' and row.get('gender')=='mixed'):
   audit['conflictingRows']+=1;continue
  gaps=[field for field,value in claims.items() if value and missing(row.get(field))]
  if not gaps:continue
  proofs=row.get('fieldEvidence',{})
  if row.get('sourceConflicts') or not isinstance(proofs,dict) or any(field in proofs for field in gaps) or not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','provider','source','checkedAt')):
   audit['unverifiedRows']+=1;continue
  if any(isinstance(p,dict) and p.get('mappingConflict') and p.get('provider')==row['provider'] and p.get('source')==row['source'] for p in row.get('alsoReportedBy',[]) or []):
   audit['unverifiedRows']+=1;continue
  try:
   stamp=dt.datetime.fromisoformat(row['checkedAt'].replace('Z','+00:00'))
   if stamp.tzinfo is None or stamp>now:raise ValueError('Invalid timestamp')
  except (TypeError,ValueError,AttributeError):
   audit['unverifiedRows']+=1;continue
  for field in gaps:
   row[field]=claims[field]
   row.setdefault('fieldEvidence',{})[field]={k:row[k] for k in ('provider','source','checkedAt')}
   row['fieldEvidence'][field].update(sourceMatchId=row['id'],associationBasis='explicit_source_competition_category')
   audit[field+'Filled']+=1
 return audit
def badminton_exact_association(a,b):
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(badminton_name_key(r.get(k)) for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not badminton_competition_key(a.get('competition')) or badminton_competition_key(a.get('competition'))!=badminton_competition_key(b.get('competition')):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 def categories(r):
  _,gender,discipline=badminton_competition_key(r.get('competition'),with_category=True)
  explicit={'gender':gender,'discipline':discipline}
  return {k:{x for x in (category(r.get(k)),explicit[k]) if x} for k in explicit}
 ca,cb=categories(a),categories(b)
 merged={k:ca[k]|cb[k] for k in ca}
 return all(len(v)<=1 for v in merged.values()) and not ('mixed' in merged['gender'] and 'singles' in merged['discipline'])
def badminton_prior_compatible(row,prior):
 # A source ID alone does not prove that previously recovered metadata,
 # participant aliases and quotes still belong to the observed tournament.
 if row.get('sourceConflicts') or prior.get('sourceConflicts'):return False
 if not all(isinstance(row.get(k),str) and row[k].strip() and row[k]==prior.get(k) for k in ('id','provider','source','aId','bId')):return False
 if not badminton_exact_association(row,prior):return False
 if any(row.get(k)!=prior.get(k) for k in ('a','b')):return False
 for key in ('sourceTournamentId','sourceLeagueId'):
  a,b=row.get(key),prior.get(key)
  if (a not in (None,'') or b not in (None,'')) and a!=b:return False
 return True
def badminton_merge_proofs(*rows):
 # Reconcile archive and current observations, even without cross-provider dedup.
 proofs={}
 def add_proof(p):
  if not isinstance(p,dict) or not p.get('provider') or not p.get('source'):return
  k=(p['provider'],p['source']);existing=proofs.get(k)
  if existing is None:existing={}
  fields=('sourceMatchId','sourceLeagueId','sourceTournamentId')
  old_ids=existing.get('teamIds');new_ids=p.get('teamIds')
  old_ids=old_ids if isinstance(old_ids,list) and len(old_ids)==2 else [None,None]
  new_ids=new_ids if isinstance(new_ids,list) and len(new_ids)==2 else [None,None]
  if existing.get('mappingConflict') or p.get('mappingConflict') or any(existing.get(field) and p.get(field) and existing[field]!=p[field] for field in fields) or any(a and b and a!=b for a,b in zip(old_ids,new_ids)):
   proofs[k]={'provider':k[0],'source':k[1],'checkedAt':existing.get('checkedAt') or p.get('checkedAt'),'mappingConflict':True}
   return
  merged=copy.deepcopy(existing or p)
  for field in fields+('associationBasis','checkedAt'):
   if not merged.get(field) and p.get(field):merged[field]=p[field]
  if any(old_ids+new_ids):merged['teamIds']=[a or b for a,b in zip(old_ids,new_ids)]
  proofs[k]=merged
 for row in rows:
  for p in row.get('alsoReportedBy',[]):add_proof(p)
  add_proof({'provider':row['provider'],'source':row['source'],'checkedAt':row['checkedAt'],'sourceMatchId':row['id'],'teamIds':[row.get('aId'),row.get('bId')],'associationBasis':'exact_kickoff_and_explicit_name_format','sourceLeagueId':row.get('sourceLeagueId'),'sourceTournamentId':row.get('sourceTournamentId')})
 return proofs

def badminton_archive_links(row,*prior):
 return [p for p in badminton_merge_proofs(*prior,row).values() if p.get('mappingConflict') or (p['provider'],p['source'])!=(row['provider'],row['source'])]

def badminton_reported_sources(row):
 # A previously merged row can already represent another provider.
 return {row.get('provider')}|{p.get('provider') for p in row.get('alsoReportedBy',[]) if isinstance(p,dict)}
def badminton_can_merge(a,b):
 if not badminton_exact_association(a,b) or a.get('sourceConflicts') or b.get('sourceConflicts'):return False
 # Avoid merging distinct fixtures from a source already represented.
 # A repeated observation of the identical source URL is safe.
 for r,s in ((a,b),(b,a)):
  if s.get('provider') in badminton_reported_sources(r):
   if r.get('provider')==s.get('provider'):return False
   # Board URLs can be shared by different fixtures. Require an explicit,
   # non-conflicting archived match ID before reusing a provider binding.
   links=[p for p in r.get('alsoReportedBy',[]) if isinstance(p,dict) and p.get('provider')==s.get('provider') and p.get('source')==s.get('source')]
   if len(links)!=1 or links[0].get('mappingConflict') or not s.get('id') or links[0].get('sourceMatchId')!=s['id']:return False
   proof=links[0]
   # A repeated provider fixture ID is not sufficient if its explicit
   # participant or competition binding has changed. Compare side IDs
   # in the archived canonical orientation, never across providers.
   archived=proof.get('teamIds')
   current=[s.get('aId'),s.get('bId')]
   if badminton_name_key(r.get('a'))==badminton_name_key(s.get('b')):current=current[::-1]
   if isinstance(archived,list) and len(archived)==2 and any(x not in (None,'') and y not in (None,'') and x!=y for x,y in zip(archived,current)):return False
   if any(proof.get(k) not in (None,'') and s.get(k) not in (None,'') and proof[k]!=s[k] for k in ('sourceLeagueId','sourceTournamentId')):return False
 return True

def badminton_initial_review(rows):
 # Candidate discovery only. The explicit surname + first initial format
 # is useful for triage but does not establish a permanent player identity.
 def forms(value):
  if not isinstance(value,str) or any(c in value for c in '/+&'):return set()
  v=value.strip()
  short=re.fullmatch(r'(.+?)\s+([^\W\d_])\.',v,re.UNICODE)
  if short:
   return {(identity(short[1]),identity(short[2]),'short')}
  if v.count(',')==1:
   surname,given=[s.strip() for s in v.split(',')]
  elif ',' not in v and len(v.split())>=2:
   given,surname=v.rsplit(None,1)
  else:return set()
  if not surname or not given or not given[0].isalpha() or len(given.split()[0].rstrip('.'))<2:return set()
  return {(identity(surname),identity(given[0]),'full')}
 def match_name(a,b):
  if badminton_name_key(a)==badminton_name_key(b) and badminton_name_key(a):return 'exact'
  if any(x[:2]==y[:2] and x[2]!=y[2] for x in forms(a) for y in forms(b)):return 'initial'
  return None
 buckets=collections.defaultdict(list)
 for r in rows:
  if r.get('sourceConflicts') or r.get('gender')=='mixed' or r.get('discipline')=='doubles':continue
  if r.get('status') in ('cancelled','canceled','postponed','withdrawn','unconfirmed'):continue
  if any(isinstance(p,dict) and p.get('mappingConflict') for p in r.get('alsoReportedBy',[]) or []):continue
  if any(not isinstance(r.get(k),str) or not r[k].strip() for k in ('id','provider','date','start','a','b','competition')):continue
  try:
   start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
   if start.tzinfo is None:continue
  except (TypeError,ValueError):continue
  competition=badminton_competition_key(r['competition'])
  if not competition:continue
  buckets[(r['date'],start,competition)].append(r)
 candidates=[];counts=collections.Counter()
 for group in buckets.values():
  for i,a in enumerate(group):
   for b in group[i+1:]:
    if a['provider']==b['provider'] or b['provider'] in badminton_reported_sources(a) or a['provider'] in badminton_reported_sources(b):continue
    # Require explicit singles evidence; exact association also checks title
    # category contradictions, including unknown structured category fields.
    if not any(r.get('discipline')=='singles' or re.search(r'(?:[,.]\s*|\s+)(?:(?:men|women)\s+)?singles$',r['competition'].strip(),re.I) for r in (a,b)):continue
    if a['id']==b['id']:continue
    # Reuse exact association's category and kickoff guard independently
    # of the candidate name spelling, without changing either source row.
    if not badminton_exact_association(a,dict(b,a=a['a'],b=a['b'])):continue
    aligned=[]
    for reverse in (False,True):
     sides=('b','a') if reverse else ('a','b')
     signals=[match_name(a[k],b[j]) for k,j in zip(('a','b'),sides)]
     if all(signals) and 'initial' in signals:aligned.append(reverse)
    if len(aligned)!=1:continue
    reverse=aligned[0]
    candidates.append({'matchIds':[a['id'],b['id']],'providers':[a['provider'],b['provider']],'reversed':reverse,'reason':'surname_initial_review_only'})
    counts[(a['id'],b['provider'])]+=1;counts[(b['id'],a['provider'])]+=1
 unique=[p for p in candidates if counts[(p['matchIds'][0],p['providers'][1])]==counts[(p['matchIds'][1],p['providers'][0])]==1]
 return {'candidatePairs':len(candidates),'uniqueReviewPairs':len(unique),'ambiguousPairs':len(candidates)-len(unique),'examples':unique[:50],'truncated':len(unique)>50,'policy':'review_only_no_automatic_alias_or_merge'}
def badminton_doubles_order_review(rows):
 # Review only explicit two-member labels with a slash or plus separator.
 # Reordering partners is not proof of a cross-provider player ID mapping.
 def pair(v):
  if not isinstance(v,str):return None
  parts=re.split(r'\s*[/+]\s*',v.strip())
  if len(parts)!=2 or any(not p.strip() or '&' in p for p in parts):return None
  # Single tokens and initial-only labels cannot establish full identity.
  if any(len(p.split())<2 or any(len(t.rstrip('.'))<2 for t in p.split()) for p in parts):return None
  keys=tuple(sorted(badminton_name_key(p) for p in parts))
  return keys if all(keys) and len(set(keys))==2 else None
 buckets=collections.defaultdict(list)
 for row in rows:
  if row.get('discipline')!='doubles' or row.get('status') in ('cancelled','canceled','withdrawn','postponed','unconfirmed') or row.get('sourceConflicts'):continue
  if any(isinstance(p,dict) and p.get('mappingConflict') for p in row.get('alsoReportedBy',[]) or []):continue
  if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','provider','date','start','competition','a','b')):continue
  a,b=pair(row['a']),pair(row['b'])
  if not a or not b or set(a)&set(b):continue
  try:
   stamp=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
   if stamp.tzinfo is None:continue
  except (TypeError,ValueError):continue
  comp=badminton_competition_key(row['competition'])
  if not comp:continue
  buckets[(row['date'],stamp,comp,tuple(sorted((a,b))))].append((row,a,b))
 candidates=[];counts=collections.Counter()
 for group in buckets.values():
  for i,(a,aa,ab) in enumerate(group):
   for b,ba,bb in group[i+1:]:
    if a['id']==b['id'] or a['provider'] in badminton_reported_sources(b) or b['provider'] in badminton_reported_sources(a):continue
    if badminton_exact_association(a,b):continue
    if not badminton_exact_association(a,dict(b,a=a['a'],b=a['b'])):continue
    reversed_sides=aa==bb and ab==ba
    if not reversed_sides and not (aa==ba and ab==bb):continue
    candidates.append({'matchIds':[a['id'],b['id']],'providers':[a['provider'],b['provider']],'reversed':reversed_sides,'reason':'explicit_pair_member_order_review_only'})
    counts[(a['id'],b['provider'])]+=1;counts[(b['id'],a['provider'])]+=1
 unique=[p for p in candidates if counts[(p['matchIds'][0],p['providers'][1])]==counts[(p['matchIds'][1],p['providers'][0])]==1]
 return {'candidatePairs':len(candidates),'uniqueReviewPairs':len(unique),'ambiguousPairs':len(candidates)-len(unique),'examples':unique[:50],'truncated':len(unique)>50,'policy':'review_only_no_automatic_pair_alias_or_merge'}

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(badminton_name_key(r.get(k)) for k in ('a','b'))
  if all(names) and names[0]!=names[1]:buckets[tuple(names)].append(r)
 total=0;examples=[]
 for group in buckets.values():
  for i,a in enumerate(group):
   for b in group[i+1:]:
    if a.get('provider')==b.get('provider'):continue
    try:
     x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
     if x.tzinfo is None or y.tzinfo is None or abs((x-y).total_seconds())>1800:continue
    except (ValueError,TypeError,KeyError,AttributeError):continue
    if any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline')):continue
    total+=1
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':badminton_competition_key(a.get('competition'))==badminton_competition_key(b.get('competition')),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
 return {'candidatePairs':total,'examples':examples,'truncated':total>len(examples),'policy':'review_only_no_fuzzy_merge'}

BASKETBALL_FILL=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
FOOTBALL_FILL=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
def deduplicate(rows):
 # Merge only exact ordered participant names and exact kickoff, with compatible known gender.
 # League title translations cannot create an extra fixture for the same two teams.
 if any('-football-' in str(r.get('id','')) for r in rows):
  rows=copy.deepcopy(rows)
  FOOTBALL_FILL['recover'](rows)
 result=[];seen={}
 for original in sorted(rows,key=lambda m:(m['provider'] in ('BWF import','SportsAPI','Badminton API'),m['provider']!='ESPN',m['id'])):
  m=copy.deepcopy(original)
  if '-basketball-' in m['id']:BASKETBALL_FILL['explicit_category'](m)
  badminton='-badminton-' in m['id']
  if badminton:m['alsoReportedBy']=badminton_archive_links(m)
  name_key=badminton_name_key if badminton else identity
  key=(m['date'],m.get('time'),*sorted([name_key(m['a']),name_key(m['b'])]))
  choices=seen.setdefault(key,[])
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
   if old is not None:
    # Check original observations in both providers, not just preceding rows.
    if any(r['id'] not in (old['id'],m['id']) and r.get('provider') in (old['provider'],m['provider']) and (badminton_exact_association(r,m) or badminton_exact_association(r,old)) for r in rows):old=None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if name_key(m['a'])==name_key(old['b']) and name_key(m['b'])==name_key(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    if '-basketball-' in m['id'] and isinstance(m.get('halfScores'),list) and len(m['halfScores'])==2 and all(isinstance(p,list) and len(p)==2 for p in m['halfScores']):
     m['halfScores']=[p[::-1] for p in m['halfScores']]
     proof=(m.get('fieldEvidence') or {}).get('halfScores')
     if isinstance(proof,dict) and proof.get('basis')=='explicit_numbered_regulation_and_final':proof['sourceSidesReversed']=not proof.get('sourceSidesReversed',False)
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
    if badminton:
     # These IDs are ordered relative to the archived row, not the raw
     # provider order. Reverse inherited evidence along with the row.
     for proof in m.get('alsoReportedBy',[]):
      if isinstance(proof,dict) and isinstance(proof.get('teamIds'),list) and len(proof['teamIds'])==2:proof['teamIds']=proof['teamIds'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   if badminton:proofs=badminton_merge_proofs(old,m)
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    if not badminton:proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']}
    old.clear();old.update(m)
   elif '-basketball-' in m['id'] and BASKETBALL_FILL['exact_live_fallback'](old,m):
    # Both original provider sides must have a unique candidate; never
    # promote an ambiguous same-time fixture. Use original row identity
    # for the candidate count (team order may already have been reversed).
    def same_candidate(x,y):
     if x.get('provider')!=y.get('provider'):return False
     if BASKETBALL_FILL['exact'](x,y):return True
     return BASKETBALL_FILL['exact'](x,{**y,'a':y.get('b'),'b':y.get('a')})
    if all(sum(same_candidate(x,y) for x in rows)==1 for y in (old,m)):
     proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']}
     old.clear();old.update(m)
   elif old['status']=='completed' and old.get('winner') is None and m['status']=='completed' and m.get('winner') is not None:old['winner']=m['winner']
   if not badminton and m.get('countryBasis')=='league' and old.get('countryBasis')!='league' and m.get('country'):
    old.update(country=m['country'],countryBasis='league')
    if '-football-' in m['id']:
     old.get('fieldEvidence',{}).pop('country',None)
     evidence=m.get('fieldEvidence',{}).get('country') or FOOTBALL_FILL['proof'](m,'country')
     if FOOTBALL_FILL['valid_evidence'](evidence):old.setdefault('fieldEvidence',{})['country']=evidence
   if not badminton:
    for field in ['country','gender','discipline']:
     if not old.get(field) and m.get(field):old[field]=m[field]
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if isinstance(q,dict) and CONTEXT['BADMINTON_BINDING'](old,q)] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if (p.get('mappingConflict') or (p['provider'],p['source'])!=(old['provider'],old['source']))] if badminton else [p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_public_cooldown(previous,now):
 # Only this sport's AiScore board is affected. A denied access request
 # is not permission to try another endpoint, credential or host.
 if not isinstance(previous,dict) or previous.get('reason')!='http_403':return None
 try:
  denied=dt.datetime.fromisoformat(previous['deniedAt']);until=dt.datetime.fromisoformat(previous['retryAt'])
  if denied.tzinfo is None or until.tzinfo is None or denied>now or until-denied!=dt.timedelta(hours=6) or until<=now:return None
 except (KeyError,TypeError,ValueError):return None
 return {'reason':'http_403','deniedAt':denied.isoformat(),'retryAt':until.isoformat()}

def badminton_public_cooldown_update(previous,reports,now):
 active=badminton_public_cooldown(previous,now)
 for r in reports:
  if r.get('provider')!='AiScore' or r.get('date') is not None:continue
  if r.get('status')=='deferred':continue
  if r.get('status') in ('ok','partial') and not r.get('retainedObservation'):
   active=None
   continue
  error=r.get('error')
  if r.get('status') in ('failed','partial') and isinstance(error,str) and re.search(r'\bHTTP(?: Error)? 403\b',error):
   active={'reason':'http_403','deniedAt':now.isoformat(),'retryAt':(now+dt.timedelta(hours=6)).isoformat()}
 return active

def badminton_public_failure_status(error):
 # A locally deferred request is not a failed upstream connection.
 if isinstance(error,TimeoutError) and str(error).startswith((
  'Conservative source request budget reached',
  'Source frequency limit; retry after ',
  'Source returned HTTP 429; respecting Retry-After',
  'Deferred to next hourly update: time budget reached',
  'Page deferred to next hourly update')):
  return 'deferred'
 return 'failed'

def basketball_day_health(day,reports,rows):
 # Exact-date attempts only. AiScore has a date-less rolling board;
 # success requires an observed row on this Bangkok date.
 dated=('ESPN','Scores24','Betapilive')
 relevant=[r for r in reports if isinstance(r,dict) and ((r.get('provider') in dated and r.get('date')==day) or (r.get('provider')=='AiScore' and r.get('date') is None))]
 observed=sum(isinstance(r,dict) and r.get('provider')=='AiScore' and r.get('date')==day for r in rows)
 health=[];errors=[];good=False
 expected=[('ESPN',feed) for feed,_ in FEEDS['basketball']]+[('Scores24',None),('Betapilive',None),('AiScore',None)]
 for provider,feed in expected:
  matches=[r for r in relevant if r['provider']==provider and (provider!='ESPN' or r.get('feed')==feed)]
  state='not_checked';count=None
  if len(matches)>1:state='ambiguous_attempt'
  elif len(matches)==1:
   r=matches[0];state=r.get('status')
   if state not in ('ok','partial','failed','deferred'):state='unknown'
   if provider=='AiScore' and state in ('ok','partial') and not observed:state='no_date_observation'
   if state in ('ok','partial'):
    good=True
    count=observed if provider=='AiScore' else r.get('accepted',r.get('matches',r.get('events')))
    if type(count) is not int or count<0:count=None
   if state in ('failed','partial','deferred'):errors.append(r)
  health.append({'provider':provider,'feed':feed,'status':state,'reportedRows':count})
 # This is source-attempt availability, not a statement that cached
 # responses are fresh or that all worldwide competitions are covered.
 status='unavailable' if not good else 'ok' if all(r['status']=='ok' for r in health) else 'partial'
 return status,errors,health

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
 # BWF export totals describe the import window, not each daily board.
 # Only use this date's selected observations and actual source timestamp.
 relevant=[({**r,'matches':r['byDate'].get(day,{}).get('matches',0),'checkedAt':r['byDate'].get(day,{}).get('checkedAt')} if r.get('provider')=='BWF import' and isinstance(r.get('byDate'),dict) else r) for r in relevant]
 def is_board(r):
  if r.get('scope')=='exact_fixture_detail':return False
  return r.get('date')==day or r.get('provider') in observed
 good=any(r.get('status') in ('ok','partial') and is_board(r) for r in relevant)
 errors=[r for r in relevant if r.get('status') in ('failed','partial','deferred')]
 status='unavailable' if not good else 'partial' if errors else 'ok'
 return status,errors,relevant

def badminton_write_days(days,today,sample,reports,rows):
 # A skipped D+2 board should not overwrite its previous date status or
 # archive timestamp just because the shared hourly window includes it.
 result=set(days)
 if sample is None:return result
 displaced=today+dt.timedelta(days=2)
 if sample!=displaced:
  # A date-specific successful/partial fixture feed or newly observed
  # fixture still justifies a snapshot update on the displaced date.
  status,_,_=badminton_day_health(displaced.isoformat(),reports,rows)
  if status=='unavailable' and not any(r.get('date')==displaced.isoformat() for r in rows):
   result.discard(displaced)
 if any(r.get('provider')=='Scores24' and r.get('date')==sample.isoformat() and r.get('status') in ('ok','partial') for r in reports):
  result.add(sample)
 # A verified fixture observed across the local midnight boundary can
 # belong to a different date than its board. Keep its actual Bangkok day.
 for r in rows:
  if r.get('provider')!='Scores24':continue
  try:d=dt.date.fromisoformat(r['date'])
  except (KeyError,ValueError,TypeError):continue
  if today<=d<=today+dt.timedelta(days=14):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(15)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  count=report.get('matches')
  if type(count) is int and (status=='ok' and count>=0 or status=='partial' and count>0):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=count
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_source_history(previous,reports,today,checked):
 # A quota deferral must not erase the last usable observation. Keep this
 # separate from current source health; retained fixtures are not fresh.
 allowed={'Scores24','SportsAPI','Betapilive','AiScore','Badminton API','BWF import'}
 scopes={'board','yesterday UTC results only','yesterday_result_detail','exact_fixture_detail'}
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 distant={(today+dt.timedelta(days=n)).isoformat() for n in range(8,15)}
 def in_scope(provider,scope,day):
  return day in dates|{None} or provider=='Scores24' and scope=='board' and day in distant
 old=previous if isinstance(previous,dict) else {}
 result={}
 for key,value in old.items():
  if not isinstance(value,dict) or value.get('provider') not in allowed or value.get('scope') not in scopes or not in_scope(value.get('provider'),value.get('scope'),value.get('date')):continue
  result[key]=copy.deepcopy(value)
 for r in reports:
  provider=r.get('provider');day=r.get('date');scope=r.get('scope') or 'board'
  if provider not in allowed or scope not in scopes or not in_scope(provider,scope,day):continue
  status=r.get('status')
  if status not in ('ok','partial','failed','deferred','not_configured'):continue
  key='|'.join((provider,day or '-',scope))
  entry=result.setdefault(key,{'provider':provider,'date':day,'scope':scope})
  entry.update(attemptedAt=checked,status=status)
  # A deferred or failed call, or a partial response with no accepted
  # rows, is never a new usable observation.
  count=r.get('matches')
  if status in ('ok','partial') and not r.get('retainedObservation') and type(count) is int and (count>0 or status=='ok' and scope=='board' and day is not None and count==0):
   stamp=r.get('checkedAt') or checked
   try:
    instant=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
    limit=dt.datetime.fromisoformat(checked.replace('Z','+00:00'))
    if instant.tzinfo is None or limit.tzinfo is None or instant>limit+dt.timedelta(minutes=10):continue
    prior=entry.get('lastUsableAt')
    if prior and instant<dt.datetime.fromisoformat(prior.replace('Z','+00:00')):continue
   except (TypeError,ValueError,AttributeError):continue
   entry.update(lastUsableAt=stamp,lastUsableRows=count,lastUsableStatus=status)
 return dict(sorted(result.items()))

def badminton_beta_page_history(previous,reports,today,checked):
 # Preserve bounded exact-date ordering hints across deferred/failed runs.
 # These are not current board health or proof that an old page is fresh.
 days={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 def hint(r):
  if not isinstance(r,dict):return None
  n=r.get('pagesExpected')
  if type(n) is not int or not 1<=n<=100:return None
  proofs=r.get('pageProofs')
  if not isinstance(proofs,list) or not proofs:return None
  safe=[];seen=set()
  for p in proofs:
   if not isinstance(p,dict) or type(p.get('page')) is not int or not 1<=p['page']<=n or p['page'] in seen or type(p.get('retainedObservation')) is not bool:return None
   seen.add(p['page']);safe.append({'page':p['page'],'retainedObservation':p['retainedObservation']})
  if 1 not in seen:return None
  order=r.get('followupPageOrder')
  if not isinstance(order,list) or not all(type(v) is int for v in order) or sorted(order)!=list(range(2,n+1)):order=list(range(2,n+1))
  return {'pagesExpected':n,'pageProofs':safe,'followupPageOrder':order}
 output={}
 if isinstance(previous,dict):
  for day,r in previous.items():
   if day in days:
    h=hint(r)
    if h is not None:output[day]={**h,'lastBoardAttemptAt':r.get('lastBoardAttemptAt')}
 for r in reports:
  if not isinstance(r,dict) or r.get('provider')!='Betapilive' or r.get('date') not in days or r.get('status') not in ('ok','partial'):continue
  h=hint(r)
  if h is not None:output[r['date']]={**h,'lastBoardAttemptAt':checked}
 return dict(sorted(output.items()))

def football_upcoming_demand(doc,today,now):
 # Use recent retained aggregate evidence, never raw odds or source identities.
 # Only dates with missing canonical coverage can influence equal-age slots.
 if not isinstance(doc,dict) or doc.get('sport')!='football':return {}
 try:checked=dt.datetime.fromisoformat(doc['checkedAt'].replace('Z','+00:00'))
 except (KeyError,TypeError,ValueError,AttributeError):return {}
 if not checked.tzinfo or not 0<=(now-checked).total_seconds()<=6*3600:return {}
 report=doc.get('dateCoverage')
 if not isinstance(report,dict) or report.get('timezone')!='Asia/Bangkok' or report.get('referenceDate')!=checked.astimezone(TZ).date().isoformat():return {}
 rows=report.get('byDate')
 if not isinstance(rows,dict):return {}
 out={}
 for n in (*range(2,31),*range(91,121)):
  date=today+dt.timedelta(days=n);r=rows.get(date.isoformat())
  if not isinstance(r,dict) or not isinstance(r.get('states'),dict):continue
  states=r['states'];counts=[states.get(k,0) for k in ('matched','supplemental','review_only','unmatched')]
  total=r.get('total')
  if type(total) is not int or total<=0 or any(type(v) is not int or v<0 for v in counts) or sum(counts)!=total:continue
  out[date]=counts[2]+counts[3]
 return out

def football_missing_board_demand(mapping,report,today,now,folder):
 # Replay is only an ordering hint from the same retained source snapshot.
 # Recheck local file presence; a newly written board invalidates the hint.
 if not isinstance(mapping,dict) or not isinstance(report,dict):return {}
 replay=report.get('footballRetainedReplay')
 if not isinstance(replay,dict) or replay.get('mode')!='retained_identity_replay_only' or replay.get('sourceCheckedAt')!=mapping.get('checkedAt'):return {}
 try:checked=dt.datetime.fromisoformat(replay['evaluatedAt'].replace('Z','+00:00'))
 except (KeyError,TypeError,ValueError,AttributeError):return {}
 if not checked.tzinfo or not 0<=(now-checked).total_seconds()<=6*3600:return {}
 demand=football_upcoming_demand(mapping,today,now)
 entries=replay.get('unresolvedDateInventory')
 if not isinstance(entries,list) or len(entries)>122:return {}
 out={};seen=set()
 for row in entries:
  if not isinstance(row,dict):continue
  try:day=dt.date.fromisoformat(row['date'])
  except (KeyError,TypeError,ValueError):continue
  if day in seen:return {}
  seen.add(day)
  missing=row.get('sameDateBoardMissing',0);available=row.get('sameDateBoardAvailable',0);total=row.get('unresolved')
  if any(type(v) is not int or v<0 for v in (missing,available,total)) or missing+available!=total:continue
  if missing and total<=demand.get(day,0) and not (folder/(day.isoformat()+'.json.gz')).exists():out[day]=missing
 return out

def football_upcoming_jobs(jobs,today,ahead,now,observations=None,demand=None,missing_boards=None):
 # Reuse one existing ESPN scoreboard slot; D0/D1 and other providers
 # stay in place. Rotate by least recently attempted exact board date.
 if ahead!=2:return jobs,None
 original=next((j for j in jobs if j[0:3]==('espn','football','soccer/all') and j[4]==today+dt.timedelta(days=2)),None)
 if original is None:return jobs,None
 cycle=int(now.timestamp()//3600)%6
 candidates=[today+dt.timedelta(days=2+(cycle+n)%6) for n in range(6)]
 old=observations if isinstance(observations,dict) else {}
 def attempted(day,field='attemptedAt'):
  try:
   t=dt.datetime.fromisoformat(old[day.isoformat()][field].replace('Z','+00:00'))
   return t.timestamp() if t.tzinfo and t<=now else float('-inf')
  except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return float('-inf')
 # Keep the near week current first. Once every near board has been tried,
 # spend at most one rotating slot per four hours on a more distant board.
 distant=[today+dt.timedelta(days=n) for n in (14,30,*range(8,14),*range(15,30))]
 near_attempts=[attempted(day) for day in candidates]
 # Once the near week and both existing milestones have usable observations,
 # use at most one of the existing slots per 24 h to sample D+60 or D+90.
 # Yesterday's D+60 becomes today's D+59, so consult actual sampled dates.
 deep=[today+dt.timedelta(days=n) for n in (60,90)]
 prior_deep=[today+dt.timedelta(days=n) for n in range(31,121)]
 deep_due=(min(near_attempts)>=now.timestamp()-12*3600
           and all(attempted(day,'lastUsableAt')!=float('-inf') for day in distant[:2])
           and max(map(attempted,prior_deep))<=now.timestamp()-24*3600)
 if deep_due:
  # Pick the milestone least recently sampled, even as the date rolls over.
  def last_milestone(day):
   horizon=(day-today).days
   return max((attempted(d) for d in prior_deep if isinstance(old.get(d.isoformat()),dict) and old[d.isoformat()].get('sampledHorizonDays')==horizon),default=float('-inf'))
  # Sample an exact source-demand date beyond D+90 only after both
  # normal deep milestones have been attempted within the last 7 days.
  # Reuse the same daily deep slot, with a 7-day per-date cooldown.
  far=[d for d,v in (demand.items() if isinstance(demand,dict) else []) if isinstance(d,dt.date) and 91<=(d-today).days<=120 and type(v) is int and v>0 and attempted(d)<=now.timestamp()-7*86400]
  if far and all(last_milestone(d)>=now.timestamp()-7*86400 for d in deep):
   candidates=[min(far,key=lambda d:(attempted(d),-demand[d],d))]
  else:candidates=[min(deep,key=last_milestone)]
 elif all(t!=float('-inf') for t in near_attempts) and max(map(attempted,distant))<=now.timestamp()-4*3600:
  candidates=distant
 # Keep oldest-attempt priority and milestone guarantees. Only break ties
 # among equally due ordinary dates by verified unresolved source counts.
 demand=demand if isinstance(demand,dict) else {}
 def priority(date):
  offset=(date-today).days
  milestone=0 if candidates==distant and offset in (14,30) else 1
  missing=demand.get(date,0)
  if type(missing) is not int or missing<0:missing=0
  absent=(missing_boards or {}).get(date,0) if isinstance(missing_boards,dict) else 0
  if type(absent) is not int or absent<0:absent=0
  return attempted(date),milestone,-absent,-missing
 selected=min(candidates,key=priority)
 result=list(jobs);result[result.index(original)]=(*original[:4],selected)
 return result,selected

def football_upcoming_observations(previous,reports,today,checked):
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(2,121)}
 result={d:copy.deepcopy(v) for d,v in (previous.items() if isinstance(previous,dict) else []) if d in dates and isinstance(v,dict)}
 for r in reports:
  day=r.get('date')
  if r.get('provider')!='ESPN' or r.get('feed')!='soccer/all' or day not in dates:continue
  entry=result.setdefault(day,{})
  entry.update(attemptedAt=checked,status=r.get('status'),sampledHorizonDays=(dt.date.fromisoformat(day)-today).days)
  if r.get('status') in ('ok','partial'):
   entry.update(lastUsableAt=checked,lastAccepted=r.get('accepted'))
 return result

def football_future_rows(rows,days,today,prior_dates):
 # Only exact dated ESPN observations may extend the normal write window.
 # Do not publish empty, failed, or inferred far-date snapshots.
 base={d.isoformat() for d in days}
 result=[];extra=set()
 seen={}
 for r in rows:
  if isinstance(r,dict) and r.get('id') and r.get('date'):
   seen.setdefault(r['id'],set()).add(r['date'])
 for r in rows:
  if r.get('date') in base:
   result.append(r);continue
  try:
   day=dt.date.fromisoformat(r['date']);t=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
  except (KeyError,ValueError,TypeError,AttributeError):continue
  mid=r.get('id');date=day.isoformat()
  if not (today<day<=today+dt.timedelta(days=120) and r.get('provider')=='ESPN' and isinstance(mid,str) and re.fullmatch(r'espn-football-[0-9]+',mid) and t.tzinfo and t.astimezone(TZ).date()==day and r.get('status')=='scheduled'):continue
  ids=[str(r.get(k,'')).strip() for k in ('aId','bId')]
  names=[r.get(k) for k in ('a','b')]
  if not all(re.fullmatch(r'[1-9][0-9]*',tid) for tid in ids) or ids[0]==ids[1]:continue
  if not all(isinstance(name,str) and name.strip().casefold() not in ('','tbd','tba','unknown','to be determined','to be announced') for name in names):continue
  if r.get('sourceConflicts') or r.get('kickoffConfirmed') is False or ('time' in r and not r['time']):continue
  if (day-today).days>90 and (r.get('kickoffConfirmed') is not True or r.get('time')!=t.astimezone(TZ).strftime('%H:%M')):continue
  if seen.get(mid)!= {date} or prior_dates.get(mid,set())-{date}:continue
  result.append(r);extra.add(day)
 return result,extra

def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None,extended=False):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7 and bounded D+8..D+14,
 # keeping D0/D+1 and history.
 # Full/manual wider windows remain unchanged. Do not add a request.
 if ahead!=2:return jobs,None
 original=('scores24','badminton',None,None,today+dt.timedelta(days=2))
 if original not in jobs:return jobs,None
 # Prefer dates never checked, then the least recently attempted date.
 # Repeated manual runs or skipped hourly schedules must not repeatedly
 # select the same offset. A failed attempt also consumes its turn.
 cycle=int(now.timestamp()//3600)%6
 candidates=[today+dt.timedelta(days=2+(cycle+n)%6) for n in range(6)]
 records=observations if isinstance(observations,dict) else {}
 def last_attempt(day):
  entry=records.get(day.isoformat())
  if not isinstance(entry,dict):return float('-inf')
  try:
   stamp=dt.datetime.fromisoformat(entry['attemptedAt'].replace('Z','+00:00'))
   if stamp.tzinfo is None or stamp>now:return float('-inf')
   return stamp.timestamp()
  except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return float('-inf')
 selected=min(candidates,key=last_attempt)
 # Reuse a single existing slot for distant dates only when every near
 # date has had a recent attempt. Never sacrifice today's or tomorrow's
 # board. A failed attempt consumes its turn; do not bypass host limits.
 if extended and all(now.timestamp()-last_attempt(d)<=8*3600 for d in candidates):
  distant=[today+dt.timedelta(days=8+(int(now.timestamp()//3600)+n)%7) for n in range(7)]
  if all(now.timestamp()-last_attempt(d)>=6*3600 for d in distant):
   selected=min(distant,key=last_attempt)
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
def volleyball_page_hints(previous,reports,today,now):
 # Retain only minimal exact-date ordering hints, not a claim of fresh rows.
 # A budget deferral or 429 on page 1 must not erase the last usable report.
 days={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 result={}
 def accept(day,report,stamp):
  if not isinstance(day,str) or day not in days or not isinstance(report,dict):return
  try:t=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
  except (TypeError,ValueError,AttributeError):return
  if t.tzinfo is None or not 0<=(now-t).total_seconds()<=172800:return
  pages=report.get('pagesExpected')
  proofs=report.get('pageProofs')
  if type(pages) is not int or not 1<=pages<=100 or not isinstance(proofs,list):return
  clean=[{'page':p['page'],'retainedObservation':p.get('retainedObservation') is not False} for p in proofs if isinstance(p,dict) and type(p.get('page')) is int and 1<=p['page']<=pages]
  if not any(p['page']==1 for p in clean) or len({p['page'] for p in clean})!=len(clean):return
  order=report.get('followupPageOrder')
  if not isinstance(order,list) or any(type(p) is not int for p in order) or sorted(order)!=list(range(2,pages+1)):order=[]
  if day in result and dt.datetime.fromisoformat(result[day]['observedAt'])>t:return
  result[day]={'pagesExpected':pages,'pageProofs':clean,'followupPageOrder':order,'observedAt':t.isoformat()}
 for day,r in (previous.items() if isinstance(previous,dict) else ()):
  if isinstance(r,dict):accept(day,r,r.get('observedAt'))
 for report in reports:
  if not isinstance(report,dict) or report.get('provider')!='Betapilive' or report.get('status') not in ('ok','partial'):continue
  day=report.get('date')
  if not isinstance(day,str):continue
  accept(day,report,report.get('checkedAt'))
 return result

def basketball_page_demand(previous,reports,today,now):
 # Carry bounded exact-date *source* shortfalls independently of fixture
 # coverage. A failed attempt does not erase a previously measured gap.
 hints=volleyball_page_hints(previous,reports,today,now)
 old=previous if isinstance(previous,dict) else {}
 for day,hint in hints.items():
  candidates=[]
  prior=old.get(day)
  if isinstance(prior,dict) and prior.get('observedAt')==hint['observedAt']:
   candidates.append(prior.get('advertisedShortfall'))
  for report in reports:
   if not isinstance(report,dict) or report.get('provider')!='Betapilive' or report.get('date')!=day or report.get('status') not in ('ok','partial'):continue
   observed=BASKETBALL_FILL['instant'](report.get('checkedAt'))
   if not observed or observed.isoformat()!=hint['observedAt']:continue
   if report.get('pagesExpected')!=hint['pagesExpected'] or report.get('pagesLoaded')!=len(hint['pageProofs']):continue
   n,c=report.get('advertisedMatches'),report.get('matches')
   if type(n) is int and type(c) is int and 0<=c<=n<=100000:candidates.append(n-c)
  valid={v for v in candidates if type(v) is int and 0<=v<=100000}
  if len(valid)==1:hint['advertisedShortfall']=valid.pop()
 return hints


def badminton_fallback_order(jobs,today,now,cooldown,history):
 # During a confirmed AiScore denial, bring the existing Scores24
 # current board into the independent first wave instead of letting the
 # deferred AiScore placeholder occupy a worker. Never add a job.
 if not cooldown:return jobs,{'active':False,'prioritizedDates':[]}
 anchor=('ai','badminton',None,None,None)
 current=('scores24','badminton',None,None,today)
 if anchor not in jobs or current not in jobs:return jobs,{'active':False,'prioritizedDates':[]}
 # Always prioritize today; tomorrow gets the next existing place if
 # its last usable exact board is missing or older than two hours.
 tomorrow=today+dt.timedelta(days=1)
 next_job=('scores24','badminton',None,None,tomorrow)
 history=history if isinstance(history,dict) else {}
 fresh=False
 try:
  entry=history['Scores24|'+tomorrow.isoformat()+'|board']
  stamp=dt.datetime.fromisoformat(entry['lastUsableAt'].replace('Z','+00:00'))
  fresh=(stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<dt.timedelta(hours=2) and entry.get('lastUsableStatus')=='ok')
 except (KeyError,TypeError,ValueError,AttributeError):pass
 promote=[current]
 if not fresh and next_job in jobs:promote.append(next_job)
 ordered=[j for j in jobs if j not in promote]
 pos=ordered.index(anchor)
 ordered[pos:pos]=promote
 return ordered,{'active':True,'reason':'aiscore_access_denied','prioritizedDates':[j[4].isoformat() for j in promote],'policy':'reorder_existing_scores24_boards_only'}

def basketball_beta_history_priority(jobs,today,folder,stamp=None,page_hints=None):
 # Reorder only existing basketball historical Betapilive slots within
 # the recent two-day recovery window. Prioritize overdue scheduled
 # rows first, then completed results missing periods. Never displace another sport,
 # today's board or an upcoming date, and never create a new request.
 positions=[i for i,j in enumerate(jobs) if j[0]=='beta' and j[1]=='basketball' and 1<=(today-j[4]).days<=2]
 gaps={}
 # Explicit observation time keeps demand deterministic for replay.
 stamp=stamp or dt.datetime.now(TZ)
 for i in positions:
  day=jobs[i][4];key=day.isoformat()
  try:board=read(folder/(key+'.json.gz'))
  except (OSError,ValueError,TypeError,EOFError):continue
  if not isinstance(board,dict) or board.get('sport')!='basketball' or board.get('date')!=key or not isinstance(board.get('matches'),list):continue
  rows=board['matches'];ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
  count=overdue=0
  for row in rows:
   if not isinstance(row,dict) or row.get('provider')!='Betapilive' or row.get('date')!=key or not isinstance(row.get('id'),str) or ids[row['id']]!=1 or row.get('periodScoreConflict') or row.get('halfScoreConflict'):continue
   start=BASKETBALL_FILL['instant'](row.get('start'))
   if row.get('status')=='scheduled' and not row.get('sourceConflicts') and start and start.astimezone(TZ).date()==day and start<stamp:overdue+=1
   score=BASKETBALL_FILL['final'](row)
   if score is not None and BASKETBALL_FILL['periods'](row,score) is None:count+=1
  hint=(page_hints or {}).get(key,{})
  shortfall=hint.get('advertisedShortfall') if isinstance(hint,dict) else None
  gaps[day]=(overdue,count,shortfall if type(shortfall) is int and 0<=shortfall<=100000 else None)
 # Missing measurements must not be interpreted as zero gaps.
 if len(gaps)!=len(positions):return list(jobs)
 ordered=list(jobs)
 # Use source shortfall only when every competing date has a measurement.
 comparable=all(v[2] is not None for v in gaps.values())
 preferred=sorted((jobs[i] for i in positions),key=lambda j:(-gaps[j[4]][0],-gaps[j[4]][2] if comparable else 0,-gaps[j[4]][1]))
 for i,j in zip(positions,preferred):ordered[i]=j
 return ordered

def current_beta_wave(jobs,today,fetch,pool):
 # Complete each sport's current-day board (including follow-up pages)
 # before any other date can compete for the shared hourly Beta budget.
 # Keep the first four independent public jobs running concurrently.
 # No extra requests, new workers, or changes to provider limits.
 current=[j for j in jobs if j[0]=='beta' and j[4]==today]
 if not current:
  yield from pool.map(fetch,jobs);return
 rest=[j for j in jobs if not (j[0]=='beta' and j[4]==today)]
 early=[j for j in rest if j[0]!='beta'][:max(0,8-len(current))]
 remaining=list(rest)
 for job in early:remaining.remove(job)
 wave=[pool.submit(fetch,j) for j in current]
 independent=[pool.submit(fetch,j) for j in early]
 for future in wave:yield future.result()
 # Submit the original remaining work as soon as all current boards
 # finish, even if an independent early job is still running.
 later=pool.map(fetch,remaining)
 for future in independent:yield future.result()
 yield from later

def refresh(center=None,back=3,ahead=7,seconds=150):
 now=dt.datetime.now(TZ);today=dt.date.fromisoformat(center) if center else now.date();checked=now.isoformat();deadline=time.monotonic()+seconds;days=[today+dt.timedelta(days=i) for i in range(-back,ahead+1)];context_state=CONTEXT['read_state']();state=read(OUT/'index.json') if (OUT/'index.json').exists() else {'sports':{}};jobs=[];results={k:[] for k in FEEDS};reports={k:[] for k in FEEDS}
 # Interleave providers and dates, giving today's/tomorrow's coverage first priority.
 source_days=[days[0]-dt.timedelta(days=1),*days];source_days.sort(key=lambda d:(abs((d-today).days),d))
 # Give each sport's first current-day Betapilive board a worker before
 # other dates and pagination compete for the shared 8-request/hour budget.
 # No change to the provider's quota, cache, or Retry-After policy.
 for sport in FEEDS:jobs.append(('beta',sport,None,None,today))
 for sport in FEEDS:jobs.append(('ai',sport,None,None,None))
 for day in source_days:
  for sport,feeds in FEEDS.items():
   if day!=today:jobs.append(('beta',sport,None,None,day))
   jobs.append(('scores24',sport,None,None,day))
   for feed,label in feeds:jobs.append(('espn',sport,feed,label,day))
 football_demand={};football_missing_boards={}
 try:
  football_mapping=read(ROOT/'data/moviodds-mapping/football.json')
  football_demand=football_upcoming_demand(football_mapping,today,now)
  football_missing_boards=football_missing_board_demand(football_mapping,read(ROOT/'dist/odds-history/free-quota-plan.json'),today,now,OUT/'football')
 except (OSError,ValueError,TypeError,AttributeError):pass
 jobs,football_sample_day=football_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('football',{}).get('upcomingEspnObservations'),football_demand,football_missing_boards)
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'),extended=True)
 # Reuse only the prior exact-sport/date board report as an ordering
 # hint; it does not authorize new calls or certify current page contents.
 beta_prior={}
 previous_bad=state['sports'].get('badminton',{})
 ai_cooldown=badminton_public_cooldown(previous_bad.get('publicAiScoreCooldown'),now)
 jobs,badminton_fallback=badminton_fallback_order(jobs,today,now,ai_cooldown,previous_bad.get('sourceObservationHistory'))
 for date,hint in badminton_beta_page_history(previous_bad.get('betaPageHistory'),previous_bad.get('sources',[]),today,state.get('updatedAt') or checked).items():
  beta_prior[('badminton',date)]=hint
 volleyball_old=state['sports'].get('volleyball',{})
 volleyball_beta_prior=volleyball_page_hints(volleyball_old.get('betaPaginationHints'),volleyball_old.get('sources',[]),today,now)
 for date,hint in volleyball_beta_prior.items():beta_prior[('volleyball',date)]=hint
 basketball_old=state['sports'].get('basketball',{})
 basketball_beta_prior=basketball_page_demand(basketball_old.get('betaPaginationHints'),basketball_old.get('sources',[]),today,now)
 jobs=basketball_beta_history_priority(jobs,today,OUT/'basketball',now,basketball_beta_prior)
 for date,hint in basketball_beta_prior.items():beta_prior[('basketball',date)]=hint
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':
    if sport=='badminton' and ai_cooldown:
     return sport,[],{'provider':'AiScore','date':None,'status':'deferred','scope':'board','matches':0,'error':'Access denied cooldown; retry after '+ai_cooldown['retryAt'],'cooldownReason':ai_cooldown['reason']}
    rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':
    if sport in ('volleyball','badminton','basketball'):rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline,previous=beta_prior.get((sport,day.isoformat())))
    else:rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url=espn_scoreboard_url(feed,day);doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):
     rows,rejected=ncaa_scoreboard_rows(doc,feed,label,checked)
    else:
     rows=[];rejected=[]
     for event in events:
      try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
      except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
    if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):
     report['requestedGroup']=50
     report['coverageScope']='NCAA Division I requested; not all divisions or guaranteed complete'
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'feed':feed,'status':badminton_public_failure_status(e) if sport=='badminton' else 'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 # Read only the existing in-window archive, not a new source. A historical
 # gap can borrow the rotating third date slot on every third hour.
 retained_games={}
 if offset%3==0:
  for n in far:
   if n>=0:continue
   day=(today+dt.timedelta(days=n)).isoformat()
   try:
    p=OUT/'badminton'/(day+'.json.gz')
    if p.exists():
     doc=read(p)
     if doc.get('sport')=='badminton' and doc.get('date')==day:retained_games[day]=doc.get('matches',[])
   except (OSError,ValueError,TypeError,AttributeError,KeyError):pass
 history_priority=SPORTSAPI['historical_game_priority'](list(retained_games),retained_games,offset,today.isoformat())
 rotation=(offset-offset//3-1) if offset%3 else offset//3
 third=history_priority or ((today+dt.timedelta(days=far[rotation%len(far)])).isoformat() if far else None)
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1) if today+dt.timedelta(days=n) in days]
 if third:optional_days.append(third)
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline,priority_date=history_priority)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(current_beta_wave(jobs,today,fetch,pool),1):
    results[sport].extend(rows);reports[sport].append(report)
    if i%40==0:print('Sports source checks',i,'/',len(jobs),flush=True)
  for provider,job in [('SportsAPI',sa_job),('Badminton API',ba_job)]:
   try:
    rows,checks=job.result()
    results['badminton'].extend(rows)
    reports['badminton'].extend(checks if isinstance(checks,list) else [checks])
   except Exception as exc:
    reports['badminton'].append({'provider':provider,'date':None,'status':'failed','matches':0,'error':type(exc).__name__})
 # Authorized export is optional. It never marks an unavailable feed as successful.
 bwf,bwf_report=BWF_IMPORT['load'](ROOT/'data/badminton-order-of-play.json',now)
 # Do not reinsert a rescheduled source ID on another day without reconciling
 # the existing archive. Surface the conflict instead of duplicating it.
 # Only badminton can publish the additional sampled date, and only if
 # its public board actually returned a usable response. Rows crossing
 # Bangkok midnight can also be retained within the seven-day horizon.
 badminton_days=badminton_write_days(days,today,badminton_sample_day,reports['badminton'],results['badminton'])
 existing_dates={}
 bwf_days=BWF_IMPORT['import_days'](set(days)|badminton_days,today,bwf)
 # Scan the bounded archive window, including aliases on canonical rows.
 # No additional network requests or changes to the shared board schedule.
 if bwf:
  scan_days=bwf_days|{today+dt.timedelta(days=n) for n in range(-7,BWF_IMPORT['FUTURE_HORIZON_DAYS']+1)}
  try:
   for day in sorted(scan_days):
    p=OUT/'badminton'/(day.isoformat()+'.json.gz')
    if p.exists():BWF_IMPORT['archive_dates'](read(p),day.isoformat(),existing_dates)
  except (OSError,ValueError,TypeError,KeyError,AttributeError):
   bwf_report.update(status='partial',archiveScopeDeferred=len(bwf))
   bwf_report.setdefault('rejected',[]).append({'error':'Archive scope unavailable; official import deferred'})
   bwf=[]
 bwf,bwf_report=BWF_IMPORT['scope_rows'](bwf,{d.isoformat() for d in bwf_days},existing_dates,bwf_report)
 bwf_report['parsedMatches']+=bwf_report.get('archiveScopeDeferred',0)
 bwf_report['authorizedFutureHorizonDays']=BWF_IMPORT['FUTURE_HORIZON_DAYS']
 for row in bwf:
  results['badminton'].append(row)
  badminton_days.add(dt.date.fromisoformat(row['date']))
 reports['badminton'].append(bwf_report)
 # Preserve exact far-date ESPN observations without touching other sports.
 try:cev_finals=read(ROOT/'data/volleyball-cev-official-rounds-20261202.json')
 except (OSError,ValueError):cev_finals={}
 football_prior_dates={}
 for offset in range(-7,121):
  date=(today+dt.timedelta(days=offset)).isoformat();p=OUT/'football'/(date+'.json.gz')
  if p.exists():
   for r in read(p).get('matches',[]):
    if r.get('provider')=='ESPN':football_prior_dates.setdefault(r['id'],set()).add(date)
 results['football'],football_extra=football_future_rows(results['football'],days,today,football_prior_dates)
 # Optional providers have already completed in their independent workers.
 try:badminton_calendar=read(BADMINTONAPI['CALENDAR'])
 except (OSError,ValueError):badminton_calendar={}
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else sorted(set(days)|football_extra) if sport=='football' else days:
   path=OUT/sport/(day.isoformat()+'.json.gz');previous=read(path) if path.exists() else {'matches':[]};matches={m['id']:m for m in previous['matches']}
   for row in results[sport]:
    if row['date']!=day.isoformat():continue
    prior=matches.get(row['id'])
    if sport=='badminton' and prior:
     disputed=badminton_retain_final(prior,row)
     if disputed is not None:
      matches[row['id']]=disputed
      continue
    if prior and row.get('provider')=='BWF import' and BWF_IMPORT['stamp'](prior['checkedAt'])>=BWF_IMPORT['stamp'](row['checkedAt']):continue
    if sport=='basketball' and prior and BASKETBALL_FILL['stale_same_source_observation'](prior,row):continue
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      if sport=='badminton' and field=='alsoReportedBy':row[field]=badminton_archive_links(row,prior)
      else:row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and (proof.get('provider')=='API-Basketball' or (field=='halfScores' and proof.get('basis')=='explicit_numbered_regulation_and_final')):continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider') in ('VolleyballAPI','CEV','Lega Pallavolo Serie A','Turkish Volleyball Federation','Czech Volleyball Federation'):continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider') in ('VolleyballAPI','CEV','Lega Pallavolo Serie A','Turkish Volleyball Federation','Czech Volleyball Federation'):continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
      VOLLEYBALL_RETAIN['retain_native_sets'](row,prior)
     if (sport not in ('basketball','badminton','volleyball') and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   if sport=='basketball':
    for fixture in clean:BASKETBALL_FILL['espn_regulation_halves'](fixture)
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='basketball':
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=basketball_day_health(day.isoformat(),reports[sport],results[sport])
   if sport=='badminton':
    doc['categoryRecovery']=badminton_category_recovery(clean,dt.datetime.now(dt.timezone.utc))
    doc['tournamentCalendarCoverage']=BADMINTONAPI['enrich_fixture_calendar'](clean,badminton_calendar,dt.datetime.now(dt.timezone.utc))
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['initialAliasReview']=badminton_initial_review(clean)
    doc['doublesOrderReview']=badminton_doubles_order_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='volleyball':
    doc['volleyballCevFinalRecovery']=VOLLEYBALL_RETAIN['apply_cev_finals'](clean,cev_finals,day.isoformat(),now)
    doc['volleyballCvfMetadataRecovery']=VOLLEYBALL_RETAIN['apply_cvf_metadata'](clean,day.isoformat(),now)
   if sport=='football' and day in football_extra:
    doc['connectionStatus']='partial'
    doc['coverage']='ESPN observed upcoming fixtures only; other providers not checked for this date'
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':
    available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
    available[day.isoformat()]['initialAliasReviewPairs']=doc['initialAliasReview']['uniqueReviewPairs']
    available[day.isoformat()]['doublesOrderReviewPairs']=doc['doublesOrderReview']['uniqueReviewPairs']
    available[day.isoformat()]['tournamentCalendarCoverage']=doc['tournamentCalendarCoverage']
    available[day.isoformat()]['categoryRecovery']=doc['categoryRecovery']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='football':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   if today in days:state['sports'][sport]['coverage']=read(OUT/'football'/(today.isoformat()+'.json.gz')).get('coverage',doc['coverage'])
   state['sports'][sport]['upcomingEspnObservations']=football_upcoming_observations(old.get('upcomingEspnObservations'),reports[sport],today,checked)
   if football_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':football_sample_day.isoformat(),'horizonDays':120,'policy':'one_existing_espn_scoreboard_slot','missingBoardDemand':football_missing_boards.get(football_sample_day,0),'unresolvedSourceDemand':football_demand.get(football_sample_day,0)}
  if sport=='volleyball':
   state['sports'][sport]['betaPaginationHints']=volleyball_page_hints(volleyball_beta_prior,reports[sport],today,dt.datetime.now(TZ))
  if sport=='basketball':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['betaPaginationHints']=basketball_page_demand(basketball_beta_prior,reports[sport],today,dt.datetime.now(TZ))
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['historicalGameRecoveryPriority']={'date':history_priority,'policy':'one_existing_optional_board_slot_every_third_hour','attemptedAt':checked,'boardStatus':next((r.get('status') for r in reports[sport] if history_priority and r.get('provider')=='SportsAPI' and r.get('date')==history_priority),'not_checked')}
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
   state['sports'][sport]['sourceObservationHistory']=badminton_source_history(old.get('sourceObservationHistory'),reports[sport],today,checked)
   state['sports'][sport]['publicAiScoreCooldown']=badminton_public_cooldown_update(old.get('publicAiScoreCooldown'),reports[sport],now)
   state['sports'][sport]['publicFallbackPriority']={**badminton_fallback,'checkedAt':checked}
   prior_hints=badminton_beta_page_history(old.get('betaPageHistory'),old.get('sources',[]),today,state.get('updatedAt') or checked)
   state['sports'][sport]['betaPageHistory']=badminton_beta_page_history(prior_hints,reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':14,'nearHorizonDays':7,'minimumDistantAttemptIntervalHours':6,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,v,re.I)
  if code:
   gender,discipline={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}[code[1].upper()]
   v=v[:code.start()].strip()
  else:
   suffix=re.search(r'[,.]\s*(men|women|mixed)
 key=identity(v)
 return (key,gender,discipline) if with_category else key
def badminton_category_recovery(rows,now):
 # Fill only missing fields from an explicit terminal source title, never
 # from a player's name, the tournament's gender mix or a guessed default.
 audit={'genderFilled':0,'disciplineFilled':0,'conflictingRows':0,'unverifiedRows':0}
 missing=lambda v:v is None or isinstance(v,str) and v.strip().casefold() in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
 for row in rows:
  key,gender,discipline=badminton_competition_key(row.get('competition'),with_category=True)
  claims={'gender':gender,'discipline':discipline}
  if not key or not any(claims.values()):continue
  if any(value and not missing(row.get(field)) and (not isinstance(row[field],str) or row[field].strip().casefold()!=value) for field,value in claims.items()) or (gender=='mixed' and (discipline=='singles' or row.get('discipline')=='singles')) or (discipline=='singles' and row.get('gender')=='mixed'):
   audit['conflictingRows']+=1;continue
  gaps=[field for field,value in claims.items() if value and missing(row.get(field))]
  if not gaps:continue
  proofs=row.get('fieldEvidence',{})
  if row.get('sourceConflicts') or not isinstance(proofs,dict) or any(field in proofs for field in gaps) or not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','provider','source','checkedAt')):
   audit['unverifiedRows']+=1;continue
  if any(isinstance(p,dict) and p.get('mappingConflict') and p.get('provider')==row['provider'] and p.get('source')==row['source'] for p in row.get('alsoReportedBy',[]) or []):
   audit['unverifiedRows']+=1;continue
  try:
   stamp=dt.datetime.fromisoformat(row['checkedAt'].replace('Z','+00:00'))
   if stamp.tzinfo is None or stamp>now:raise ValueError('Invalid timestamp')
  except (TypeError,ValueError,AttributeError):
   audit['unverifiedRows']+=1;continue
  for field in gaps:
   row[field]=claims[field]
   row.setdefault('fieldEvidence',{})[field]={k:row[k] for k in ('provider','source','checkedAt')}
   row['fieldEvidence'][field].update(sourceMatchId=row['id'],associationBasis='explicit_source_competition_category')
   audit[field+'Filled']+=1
 return audit
def badminton_exact_association(a,b):
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(badminton_name_key(r.get(k)) for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not badminton_competition_key(a.get('competition')) or badminton_competition_key(a.get('competition'))!=badminton_competition_key(b.get('competition')):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 def categories(r):
  _,gender,discipline=badminton_competition_key(r.get('competition'),with_category=True)
  explicit={'gender':gender,'discipline':discipline}
  return {k:{x for x in (category(r.get(k)),explicit[k]) if x} for k in explicit}
 ca,cb=categories(a),categories(b)
 return all(len(ca[k]|cb[k])<=1 for k in ca)
def badminton_prior_compatible(row,prior):
 # A source ID alone does not prove that previously recovered metadata,
 # participant aliases and quotes still belong to the observed tournament.
 if row.get('sourceConflicts') or prior.get('sourceConflicts'):return False
 if not all(isinstance(row.get(k),str) and row[k].strip() and row[k]==prior.get(k) for k in ('id','provider','source','aId','bId')):return False
 if not badminton_exact_association(row,prior):return False
 if any(row.get(k)!=prior.get(k) for k in ('a','b')):return False
 for key in ('sourceTournamentId','sourceLeagueId'):
  a,b=row.get(key),prior.get(key)
  if (a not in (None,'') or b not in (None,'')) and a!=b:return False
 return True
def badminton_merge_proofs(*rows):
 # Reconcile archive and current observations, even without cross-provider dedup.
 proofs={}
 def add_proof(p):
  if not isinstance(p,dict) or not p.get('provider') or not p.get('source'):return
  k=(p['provider'],p['source']);existing=proofs.get(k)
  if existing is None:existing={}
  fields=('sourceMatchId','sourceLeagueId','sourceTournamentId')
  old_ids=existing.get('teamIds');new_ids=p.get('teamIds')
  old_ids=old_ids if isinstance(old_ids,list) and len(old_ids)==2 else [None,None]
  new_ids=new_ids if isinstance(new_ids,list) and len(new_ids)==2 else [None,None]
  if existing.get('mappingConflict') or p.get('mappingConflict') or any(existing.get(field) and p.get(field) and existing[field]!=p[field] for field in fields) or any(a and b and a!=b for a,b in zip(old_ids,new_ids)):
   proofs[k]={'provider':k[0],'source':k[1],'checkedAt':existing.get('checkedAt') or p.get('checkedAt'),'mappingConflict':True}
   return
  merged=copy.deepcopy(existing or p)
  for field in fields+('associationBasis','checkedAt'):
   if not merged.get(field) and p.get(field):merged[field]=p[field]
  if any(old_ids+new_ids):merged['teamIds']=[a or b for a,b in zip(old_ids,new_ids)]
  proofs[k]=merged
 for row in rows:
  for p in row.get('alsoReportedBy',[]):add_proof(p)
  add_proof({'provider':row['provider'],'source':row['source'],'checkedAt':row['checkedAt'],'sourceMatchId':row['id'],'teamIds':[row.get('aId'),row.get('bId')],'associationBasis':'exact_kickoff_and_explicit_name_format','sourceLeagueId':row.get('sourceLeagueId'),'sourceTournamentId':row.get('sourceTournamentId')})
 return proofs

def badminton_archive_links(row,*prior):
 return [p for p in badminton_merge_proofs(*prior,row).values() if p.get('mappingConflict') or (p['provider'],p['source'])!=(row['provider'],row['source'])]

def badminton_reported_sources(row):
 # A previously merged row can already represent another provider.
 return {row.get('provider')}|{p.get('provider') for p in row.get('alsoReportedBy',[]) if isinstance(p,dict)}
def badminton_can_merge(a,b):
 if not badminton_exact_association(a,b) or a.get('sourceConflicts') or b.get('sourceConflicts'):return False
 # Avoid merging distinct fixtures from a source already represented.
 # A repeated observation of the identical source URL is safe.
 for r,s in ((a,b),(b,a)):
  if s.get('provider') in badminton_reported_sources(r):
   if r.get('provider')==s.get('provider'):return False
   # Board URLs can be shared by different fixtures. Require an explicit,
   # non-conflicting archived match ID before reusing a provider binding.
   links=[p for p in r.get('alsoReportedBy',[]) if isinstance(p,dict) and p.get('provider')==s.get('provider') and p.get('source')==s.get('source')]
   if len(links)!=1 or links[0].get('mappingConflict') or not s.get('id') or links[0].get('sourceMatchId')!=s['id']:return False
   proof=links[0]
   # A repeated provider fixture ID is not sufficient if its explicit
   # participant or competition binding has changed. Compare side IDs
   # in the archived canonical orientation, never across providers.
   archived=proof.get('teamIds')
   current=[s.get('aId'),s.get('bId')]
   if badminton_name_key(r.get('a'))==badminton_name_key(s.get('b')):current=current[::-1]
   if isinstance(archived,list) and len(archived)==2 and any(x not in (None,'') and y not in (None,'') and x!=y for x,y in zip(archived,current)):return False
   if any(proof.get(k) not in (None,'') and s.get(k) not in (None,'') and proof[k]!=s[k] for k in ('sourceLeagueId','sourceTournamentId')):return False
 return True

def badminton_initial_review(rows):
 # Candidate discovery only. The explicit surname + first initial format
 # is useful for triage but does not establish a permanent player identity.
 def forms(value):
  if not isinstance(value,str) or any(c in value for c in '/+&'):return set()
  v=value.strip()
  short=re.fullmatch(r'(.+?)\s+([^\W\d_])\.',v,re.UNICODE)
  if short:
   return {(identity(short[1]),identity(short[2]),'short')}
  if v.count(',')==1:
   surname,given=[s.strip() for s in v.split(',')]
  elif ',' not in v and len(v.split())>=2:
   given,surname=v.rsplit(None,1)
  else:return set()
  if not surname or not given or not given[0].isalpha() or len(given.split()[0].rstrip('.'))<2:return set()
  return {(identity(surname),identity(given[0]),'full')}
 def match_name(a,b):
  if badminton_name_key(a)==badminton_name_key(b) and badminton_name_key(a):return 'exact'
  if any(x[:2]==y[:2] and x[2]!=y[2] for x in forms(a) for y in forms(b)):return 'initial'
  return None
 buckets=collections.defaultdict(list)
 for r in rows:
  if r.get('sourceConflicts') or r.get('gender')=='mixed' or r.get('discipline')=='doubles':continue
  if r.get('status') in ('cancelled','canceled','postponed','withdrawn','unconfirmed'):continue
  if any(isinstance(p,dict) and p.get('mappingConflict') for p in r.get('alsoReportedBy',[]) or []):continue
  if any(not isinstance(r.get(k),str) or not r[k].strip() for k in ('id','provider','date','start','a','b','competition')):continue
  try:
   start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
   if start.tzinfo is None:continue
  except (TypeError,ValueError):continue
  competition=badminton_competition_key(r['competition'])
  if not competition:continue
  buckets[(r['date'],start,competition)].append(r)
 candidates=[];counts=collections.Counter()
 for group in buckets.values():
  for i,a in enumerate(group):
   for b in group[i+1:]:
    if a['provider']==b['provider'] or b['provider'] in badminton_reported_sources(a) or a['provider'] in badminton_reported_sources(b):continue
    # Require explicit singles evidence; exact association also checks title
    # category contradictions, including unknown structured category fields.
    if not any(r.get('discipline')=='singles' or re.search(r'(?:[,.]\s*|\s+)(?:(?:men|women)\s+)?singles$',r['competition'].strip(),re.I) for r in (a,b)):continue
    if a['id']==b['id']:continue
    # Reuse exact association's category and kickoff guard independently
    # of the candidate name spelling, without changing either source row.
    if not badminton_exact_association(a,dict(b,a=a['a'],b=a['b'])):continue
    aligned=[]
    for reverse in (False,True):
     sides=('b','a') if reverse else ('a','b')
     signals=[match_name(a[k],b[j]) for k,j in zip(('a','b'),sides)]
     if all(signals) and 'initial' in signals:aligned.append(reverse)
    if len(aligned)!=1:continue
    reverse=aligned[0]
    candidates.append({'matchIds':[a['id'],b['id']],'providers':[a['provider'],b['provider']],'reversed':reverse,'reason':'surname_initial_review_only'})
    counts[(a['id'],b['provider'])]+=1;counts[(b['id'],a['provider'])]+=1
 unique=[p for p in candidates if counts[(p['matchIds'][0],p['providers'][1])]==counts[(p['matchIds'][1],p['providers'][0])]==1]
 return {'candidatePairs':len(candidates),'uniqueReviewPairs':len(unique),'ambiguousPairs':len(candidates)-len(unique),'examples':unique[:50],'truncated':len(unique)>50,'policy':'review_only_no_automatic_alias_or_merge'}
def badminton_doubles_order_review(rows):
 # Review only explicit two-member labels with a slash or plus separator.
 # Reordering partners is not proof of a cross-provider player ID mapping.
 def pair(v):
  if not isinstance(v,str):return None
  parts=re.split(r'\s*[/+]\s*',v.strip())
  if len(parts)!=2 or any(not p.strip() or '&' in p for p in parts):return None
  # Single tokens and initial-only labels cannot establish full identity.
  if any(len(p.split())<2 or any(len(t.rstrip('.'))<2 for t in p.split()) for p in parts):return None
  keys=tuple(sorted(badminton_name_key(p) for p in parts))
  return keys if all(keys) and len(set(keys))==2 else None
 buckets=collections.defaultdict(list)
 for row in rows:
  if row.get('discipline')!='doubles' or row.get('status') in ('cancelled','canceled','withdrawn','postponed','unconfirmed') or row.get('sourceConflicts'):continue
  if any(isinstance(p,dict) and p.get('mappingConflict') for p in row.get('alsoReportedBy',[]) or []):continue
  if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','provider','date','start','competition','a','b')):continue
  a,b=pair(row['a']),pair(row['b'])
  if not a or not b or set(a)&set(b):continue
  try:
   stamp=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
   if stamp.tzinfo is None:continue
  except (TypeError,ValueError):continue
  comp=badminton_competition_key(row['competition'])
  if not comp:continue
  buckets[(row['date'],stamp,comp,tuple(sorted((a,b))))].append((row,a,b))
 candidates=[];counts=collections.Counter()
 for group in buckets.values():
  for i,(a,aa,ab) in enumerate(group):
   for b,ba,bb in group[i+1:]:
    if a['id']==b['id'] or a['provider'] in badminton_reported_sources(b) or b['provider'] in badminton_reported_sources(a):continue
    if badminton_exact_association(a,b):continue
    if not badminton_exact_association(a,dict(b,a=a['a'],b=a['b'])):continue
    reversed_sides=aa==bb and ab==ba
    if not reversed_sides and not (aa==ba and ab==bb):continue
    candidates.append({'matchIds':[a['id'],b['id']],'providers':[a['provider'],b['provider']],'reversed':reversed_sides,'reason':'explicit_pair_member_order_review_only'})
    counts[(a['id'],b['provider'])]+=1;counts[(b['id'],a['provider'])]+=1
 unique=[p for p in candidates if counts[(p['matchIds'][0],p['providers'][1])]==counts[(p['matchIds'][1],p['providers'][0])]==1]
 return {'candidatePairs':len(candidates),'uniqueReviewPairs':len(unique),'ambiguousPairs':len(candidates)-len(unique),'examples':unique[:50],'truncated':len(unique)>50,'policy':'review_only_no_automatic_pair_alias_or_merge'}

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(badminton_name_key(r.get(k)) for k in ('a','b'))
  if all(names) and names[0]!=names[1]:buckets[tuple(names)].append(r)
 total=0;examples=[]
 for group in buckets.values():
  for i,a in enumerate(group):
   for b in group[i+1:]:
    if a.get('provider')==b.get('provider'):continue
    try:
     x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
     if x.tzinfo is None or y.tzinfo is None or abs((x-y).total_seconds())>1800:continue
    except (ValueError,TypeError,KeyError,AttributeError):continue
    if any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline')):continue
    total+=1
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':badminton_competition_key(a.get('competition'))==badminton_competition_key(b.get('competition')),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
 return {'candidatePairs':total,'examples':examples,'truncated':total>len(examples),'policy':'review_only_no_fuzzy_merge'}

BASKETBALL_FILL=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
FOOTBALL_FILL=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
def deduplicate(rows):
 # Merge only exact ordered participant names and exact kickoff, with compatible known gender.
 # League title translations cannot create an extra fixture for the same two teams.
 if any('-football-' in str(r.get('id','')) for r in rows):
  rows=copy.deepcopy(rows)
  FOOTBALL_FILL['recover'](rows)
 result=[];seen={}
 for original in sorted(rows,key=lambda m:(m['provider'] in ('BWF import','SportsAPI','Badminton API'),m['provider']!='ESPN',m['id'])):
  m=copy.deepcopy(original)
  if '-basketball-' in m['id']:BASKETBALL_FILL['explicit_category'](m)
  badminton='-badminton-' in m['id']
  if badminton:m['alsoReportedBy']=badminton_archive_links(m)
  name_key=badminton_name_key if badminton else identity
  key=(m['date'],m.get('time'),*sorted([name_key(m['a']),name_key(m['b'])]))
  choices=seen.setdefault(key,[])
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
   if old is not None:
    # Check original observations in both providers, not just preceding rows.
    if any(r['id'] not in (old['id'],m['id']) and r.get('provider') in (old['provider'],m['provider']) and (badminton_exact_association(r,m) or badminton_exact_association(r,old)) for r in rows):old=None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if name_key(m['a'])==name_key(old['b']) and name_key(m['b'])==name_key(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    if '-basketball-' in m['id'] and isinstance(m.get('halfScores'),list) and len(m['halfScores'])==2 and all(isinstance(p,list) and len(p)==2 for p in m['halfScores']):
     m['halfScores']=[p[::-1] for p in m['halfScores']]
     proof=(m.get('fieldEvidence') or {}).get('halfScores')
     if isinstance(proof,dict) and proof.get('basis')=='explicit_numbered_regulation_and_final':proof['sourceSidesReversed']=not proof.get('sourceSidesReversed',False)
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
    if badminton:
     # These IDs are ordered relative to the archived row, not the raw
     # provider order. Reverse inherited evidence along with the row.
     for proof in m.get('alsoReportedBy',[]):
      if isinstance(proof,dict) and isinstance(proof.get('teamIds'),list) and len(proof['teamIds'])==2:proof['teamIds']=proof['teamIds'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   if badminton:proofs=badminton_merge_proofs(old,m)
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    if not badminton:proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']}
    old.clear();old.update(m)
   elif '-basketball-' in m['id'] and BASKETBALL_FILL['exact_live_fallback'](old,m):
    # Both original provider sides must have a unique candidate; never
    # promote an ambiguous same-time fixture. Use original row identity
    # for the candidate count (team order may already have been reversed).
    def same_candidate(x,y):
     if x.get('provider')!=y.get('provider'):return False
     if BASKETBALL_FILL['exact'](x,y):return True
     return BASKETBALL_FILL['exact'](x,{**y,'a':y.get('b'),'b':y.get('a')})
    if all(sum(same_candidate(x,y) for x in rows)==1 for y in (old,m)):
     proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']}
     old.clear();old.update(m)
   elif old['status']=='completed' and old.get('winner') is None and m['status']=='completed' and m.get('winner') is not None:old['winner']=m['winner']
   if not badminton and m.get('countryBasis')=='league' and old.get('countryBasis')!='league' and m.get('country'):
    old.update(country=m['country'],countryBasis='league')
    if '-football-' in m['id']:
     old.get('fieldEvidence',{}).pop('country',None)
     evidence=m.get('fieldEvidence',{}).get('country') or FOOTBALL_FILL['proof'](m,'country')
     if FOOTBALL_FILL['valid_evidence'](evidence):old.setdefault('fieldEvidence',{})['country']=evidence
   if not badminton:
    for field in ['country','gender','discipline']:
     if not old.get(field) and m.get(field):old[field]=m[field]
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if isinstance(q,dict) and CONTEXT['BADMINTON_BINDING'](old,q)] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if (p.get('mappingConflict') or (p['provider'],p['source'])!=(old['provider'],old['source']))] if badminton else [p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_public_cooldown(previous,now):
 # Only this sport's AiScore board is affected. A denied access request
 # is not permission to try another endpoint, credential or host.
 if not isinstance(previous,dict) or previous.get('reason')!='http_403':return None
 try:
  denied=dt.datetime.fromisoformat(previous['deniedAt']);until=dt.datetime.fromisoformat(previous['retryAt'])
  if denied.tzinfo is None or until.tzinfo is None or denied>now or until-denied!=dt.timedelta(hours=6) or until<=now:return None
 except (KeyError,TypeError,ValueError):return None
 return {'reason':'http_403','deniedAt':denied.isoformat(),'retryAt':until.isoformat()}

def badminton_public_cooldown_update(previous,reports,now):
 active=badminton_public_cooldown(previous,now)
 for r in reports:
  if r.get('provider')!='AiScore' or r.get('date') is not None:continue
  if r.get('status')=='deferred':continue
  if r.get('status') in ('ok','partial') and not r.get('retainedObservation'):
   active=None
   continue
  error=r.get('error')
  if r.get('status') in ('failed','partial') and isinstance(error,str) and re.search(r'\bHTTP(?: Error)? 403\b',error):
   active={'reason':'http_403','deniedAt':now.isoformat(),'retryAt':(now+dt.timedelta(hours=6)).isoformat()}
 return active

def badminton_public_failure_status(error):
 # A locally deferred request is not a failed upstream connection.
 if isinstance(error,TimeoutError) and str(error).startswith((
  'Conservative source request budget reached',
  'Source frequency limit; retry after ',
  'Source returned HTTP 429; respecting Retry-After',
  'Deferred to next hourly update: time budget reached',
  'Page deferred to next hourly update')):
  return 'deferred'
 return 'failed'

def basketball_day_health(day,reports,rows):
 # Exact-date attempts only. AiScore has a date-less rolling board;
 # success requires an observed row on this Bangkok date.
 dated=('ESPN','Scores24','Betapilive')
 relevant=[r for r in reports if isinstance(r,dict) and ((r.get('provider') in dated and r.get('date')==day) or (r.get('provider')=='AiScore' and r.get('date') is None))]
 observed=sum(isinstance(r,dict) and r.get('provider')=='AiScore' and r.get('date')==day for r in rows)
 health=[];errors=[];good=False
 expected=[('ESPN',feed) for feed,_ in FEEDS['basketball']]+[('Scores24',None),('Betapilive',None),('AiScore',None)]
 for provider,feed in expected:
  matches=[r for r in relevant if r['provider']==provider and (provider!='ESPN' or r.get('feed')==feed)]
  state='not_checked';count=None
  if len(matches)>1:state='ambiguous_attempt'
  elif len(matches)==1:
   r=matches[0];state=r.get('status')
   if state not in ('ok','partial','failed','deferred'):state='unknown'
   if provider=='AiScore' and state in ('ok','partial') and not observed:state='no_date_observation'
   if state in ('ok','partial'):
    good=True
    count=observed if provider=='AiScore' else r.get('accepted',r.get('matches',r.get('events')))
    if type(count) is not int or count<0:count=None
   if state in ('failed','partial','deferred'):errors.append(r)
  health.append({'provider':provider,'feed':feed,'status':state,'reportedRows':count})
 # This is source-attempt availability, not a statement that cached
 # responses are fresh or that all worldwide competitions are covered.
 status='unavailable' if not good else 'ok' if all(r['status']=='ok' for r in health) else 'partial'
 return status,errors,health

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
 # BWF export totals describe the import window, not each daily board.
 # Only use this date's selected observations and actual source timestamp.
 relevant=[({**r,'matches':r['byDate'].get(day,{}).get('matches',0),'checkedAt':r['byDate'].get(day,{}).get('checkedAt')} if r.get('provider')=='BWF import' and isinstance(r.get('byDate'),dict) else r) for r in relevant]
 def is_board(r):
  if r.get('scope')=='exact_fixture_detail':return False
  return r.get('date')==day or r.get('provider') in observed
 good=any(r.get('status') in ('ok','partial') and is_board(r) for r in relevant)
 errors=[r for r in relevant if r.get('status') in ('failed','partial','deferred')]
 status='unavailable' if not good else 'partial' if errors else 'ok'
 return status,errors,relevant

def badminton_write_days(days,today,sample,reports,rows):
 # A skipped D+2 board should not overwrite its previous date status or
 # archive timestamp just because the shared hourly window includes it.
 result=set(days)
 if sample is None:return result
 displaced=today+dt.timedelta(days=2)
 if sample!=displaced:
  # A date-specific successful/partial fixture feed or newly observed
  # fixture still justifies a snapshot update on the displaced date.
  status,_,_=badminton_day_health(displaced.isoformat(),reports,rows)
  if status=='unavailable' and not any(r.get('date')==displaced.isoformat() for r in rows):
   result.discard(displaced)
 if any(r.get('provider')=='Scores24' and r.get('date')==sample.isoformat() and r.get('status') in ('ok','partial') for r in reports):
  result.add(sample)
 # A verified fixture observed across the local midnight boundary can
 # belong to a different date than its board. Keep its actual Bangkok day.
 for r in rows:
  if r.get('provider')!='Scores24':continue
  try:d=dt.date.fromisoformat(r['date'])
  except (KeyError,ValueError,TypeError):continue
  if today<=d<=today+dt.timedelta(days=14):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(15)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  count=report.get('matches')
  if type(count) is int and (status=='ok' and count>=0 or status=='partial' and count>0):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=count
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_source_history(previous,reports,today,checked):
 # A quota deferral must not erase the last usable observation. Keep this
 # separate from current source health; retained fixtures are not fresh.
 allowed={'Scores24','SportsAPI','Betapilive','AiScore','Badminton API','BWF import'}
 scopes={'board','yesterday UTC results only','yesterday_result_detail','exact_fixture_detail'}
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 distant={(today+dt.timedelta(days=n)).isoformat() for n in range(8,15)}
 def in_scope(provider,scope,day):
  return day in dates|{None} or provider=='Scores24' and scope=='board' and day in distant
 old=previous if isinstance(previous,dict) else {}
 result={}
 for key,value in old.items():
  if not isinstance(value,dict) or value.get('provider') not in allowed or value.get('scope') not in scopes or not in_scope(value.get('provider'),value.get('scope'),value.get('date')):continue
  result[key]=copy.deepcopy(value)
 for r in reports:
  provider=r.get('provider');day=r.get('date');scope=r.get('scope') or 'board'
  if provider not in allowed or scope not in scopes or not in_scope(provider,scope,day):continue
  status=r.get('status')
  if status not in ('ok','partial','failed','deferred','not_configured'):continue
  key='|'.join((provider,day or '-',scope))
  entry=result.setdefault(key,{'provider':provider,'date':day,'scope':scope})
  entry.update(attemptedAt=checked,status=status)
  # A deferred or failed call, or a partial response with no accepted
  # rows, is never a new usable observation.
  count=r.get('matches')
  if status in ('ok','partial') and not r.get('retainedObservation') and type(count) is int and (count>0 or status=='ok' and scope=='board' and day is not None and count==0):
   stamp=r.get('checkedAt') or checked
   try:
    instant=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
    limit=dt.datetime.fromisoformat(checked.replace('Z','+00:00'))
    if instant.tzinfo is None or limit.tzinfo is None or instant>limit+dt.timedelta(minutes=10):continue
    prior=entry.get('lastUsableAt')
    if prior and instant<dt.datetime.fromisoformat(prior.replace('Z','+00:00')):continue
   except (TypeError,ValueError,AttributeError):continue
   entry.update(lastUsableAt=stamp,lastUsableRows=count,lastUsableStatus=status)
 return dict(sorted(result.items()))

def badminton_beta_page_history(previous,reports,today,checked):
 # Preserve bounded exact-date ordering hints across deferred/failed runs.
 # These are not current board health or proof that an old page is fresh.
 days={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 def hint(r):
  if not isinstance(r,dict):return None
  n=r.get('pagesExpected')
  if type(n) is not int or not 1<=n<=100:return None
  proofs=r.get('pageProofs')
  if not isinstance(proofs,list) or not proofs:return None
  safe=[];seen=set()
  for p in proofs:
   if not isinstance(p,dict) or type(p.get('page')) is not int or not 1<=p['page']<=n or p['page'] in seen or type(p.get('retainedObservation')) is not bool:return None
   seen.add(p['page']);safe.append({'page':p['page'],'retainedObservation':p['retainedObservation']})
  if 1 not in seen:return None
  order=r.get('followupPageOrder')
  if not isinstance(order,list) or not all(type(v) is int for v in order) or sorted(order)!=list(range(2,n+1)):order=list(range(2,n+1))
  return {'pagesExpected':n,'pageProofs':safe,'followupPageOrder':order}
 output={}
 if isinstance(previous,dict):
  for day,r in previous.items():
   if day in days:
    h=hint(r)
    if h is not None:output[day]={**h,'lastBoardAttemptAt':r.get('lastBoardAttemptAt')}
 for r in reports:
  if not isinstance(r,dict) or r.get('provider')!='Betapilive' or r.get('date') not in days or r.get('status') not in ('ok','partial'):continue
  h=hint(r)
  if h is not None:output[r['date']]={**h,'lastBoardAttemptAt':checked}
 return dict(sorted(output.items()))

def football_upcoming_demand(doc,today,now):
 # Use recent retained aggregate evidence, never raw odds or source identities.
 # Only dates with missing canonical coverage can influence equal-age slots.
 if not isinstance(doc,dict) or doc.get('sport')!='football':return {}
 try:checked=dt.datetime.fromisoformat(doc['checkedAt'].replace('Z','+00:00'))
 except (KeyError,TypeError,ValueError,AttributeError):return {}
 if not checked.tzinfo or not 0<=(now-checked).total_seconds()<=6*3600:return {}
 report=doc.get('dateCoverage')
 if not isinstance(report,dict) or report.get('timezone')!='Asia/Bangkok' or report.get('referenceDate')!=checked.astimezone(TZ).date().isoformat():return {}
 rows=report.get('byDate')
 if not isinstance(rows,dict):return {}
 out={}
 for n in (*range(2,31),*range(91,121)):
  date=today+dt.timedelta(days=n);r=rows.get(date.isoformat())
  if not isinstance(r,dict) or not isinstance(r.get('states'),dict):continue
  states=r['states'];counts=[states.get(k,0) for k in ('matched','supplemental','review_only','unmatched')]
  total=r.get('total')
  if type(total) is not int or total<=0 or any(type(v) is not int or v<0 for v in counts) or sum(counts)!=total:continue
  out[date]=counts[2]+counts[3]
 return out

def football_missing_board_demand(mapping,report,today,now,folder):
 # Replay is only an ordering hint from the same retained source snapshot.
 # Recheck local file presence; a newly written board invalidates the hint.
 if not isinstance(mapping,dict) or not isinstance(report,dict):return {}
 replay=report.get('footballRetainedReplay')
 if not isinstance(replay,dict) or replay.get('mode')!='retained_identity_replay_only' or replay.get('sourceCheckedAt')!=mapping.get('checkedAt'):return {}
 try:checked=dt.datetime.fromisoformat(replay['evaluatedAt'].replace('Z','+00:00'))
 except (KeyError,TypeError,ValueError,AttributeError):return {}
 if not checked.tzinfo or not 0<=(now-checked).total_seconds()<=6*3600:return {}
 demand=football_upcoming_demand(mapping,today,now)
 entries=replay.get('unresolvedDateInventory')
 if not isinstance(entries,list) or len(entries)>122:return {}
 out={};seen=set()
 for row in entries:
  if not isinstance(row,dict):continue
  try:day=dt.date.fromisoformat(row['date'])
  except (KeyError,TypeError,ValueError):continue
  if day in seen:return {}
  seen.add(day)
  missing=row.get('sameDateBoardMissing',0);available=row.get('sameDateBoardAvailable',0);total=row.get('unresolved')
  if any(type(v) is not int or v<0 for v in (missing,available,total)) or missing+available!=total:continue
  if missing and total<=demand.get(day,0) and not (folder/(day.isoformat()+'.json.gz')).exists():out[day]=missing
 return out

def football_upcoming_jobs(jobs,today,ahead,now,observations=None,demand=None,missing_boards=None):
 # Reuse one existing ESPN scoreboard slot; D0/D1 and other providers
 # stay in place. Rotate by least recently attempted exact board date.
 if ahead!=2:return jobs,None
 original=next((j for j in jobs if j[0:3]==('espn','football','soccer/all') and j[4]==today+dt.timedelta(days=2)),None)
 if original is None:return jobs,None
 cycle=int(now.timestamp()//3600)%6
 candidates=[today+dt.timedelta(days=2+(cycle+n)%6) for n in range(6)]
 old=observations if isinstance(observations,dict) else {}
 def attempted(day,field='attemptedAt'):
  try:
   t=dt.datetime.fromisoformat(old[day.isoformat()][field].replace('Z','+00:00'))
   return t.timestamp() if t.tzinfo and t<=now else float('-inf')
  except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return float('-inf')
 # Keep the near week current first. Once every near board has been tried,
 # spend at most one rotating slot per four hours on a more distant board.
 distant=[today+dt.timedelta(days=n) for n in (14,30,*range(8,14),*range(15,30))]
 near_attempts=[attempted(day) for day in candidates]
 # Once the near week and both existing milestones have usable observations,
 # use at most one of the existing slots per 24 h to sample D+60 or D+90.
 # Yesterday's D+60 becomes today's D+59, so consult actual sampled dates.
 deep=[today+dt.timedelta(days=n) for n in (60,90)]
 prior_deep=[today+dt.timedelta(days=n) for n in range(31,121)]
 deep_due=(min(near_attempts)>=now.timestamp()-12*3600
           and all(attempted(day,'lastUsableAt')!=float('-inf') for day in distant[:2])
           and max(map(attempted,prior_deep))<=now.timestamp()-24*3600)
 if deep_due:
  # Pick the milestone least recently sampled, even as the date rolls over.
  def last_milestone(day):
   horizon=(day-today).days
   return max((attempted(d) for d in prior_deep if isinstance(old.get(d.isoformat()),dict) and old[d.isoformat()].get('sampledHorizonDays')==horizon),default=float('-inf'))
  # Sample an exact source-demand date beyond D+90 only after both
  # normal deep milestones have been attempted within the last 7 days.
  # Reuse the same daily deep slot, with a 7-day per-date cooldown.
  far=[d for d,v in (demand.items() if isinstance(demand,dict) else []) if isinstance(d,dt.date) and 91<=(d-today).days<=120 and type(v) is int and v>0 and attempted(d)<=now.timestamp()-7*86400]
  if far and all(last_milestone(d)>=now.timestamp()-7*86400 for d in deep):
   candidates=[min(far,key=lambda d:(attempted(d),-demand[d],d))]
  else:candidates=[min(deep,key=last_milestone)]
 elif all(t!=float('-inf') for t in near_attempts) and max(map(attempted,distant))<=now.timestamp()-4*3600:
  candidates=distant
 # Keep oldest-attempt priority and milestone guarantees. Only break ties
 # among equally due ordinary dates by verified unresolved source counts.
 demand=demand if isinstance(demand,dict) else {}
 def priority(date):
  offset=(date-today).days
  milestone=0 if candidates==distant and offset in (14,30) else 1
  missing=demand.get(date,0)
  if type(missing) is not int or missing<0:missing=0
  absent=(missing_boards or {}).get(date,0) if isinstance(missing_boards,dict) else 0
  if type(absent) is not int or absent<0:absent=0
  return attempted(date),milestone,-absent,-missing
 selected=min(candidates,key=priority)
 result=list(jobs);result[result.index(original)]=(*original[:4],selected)
 return result,selected

def football_upcoming_observations(previous,reports,today,checked):
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(2,121)}
 result={d:copy.deepcopy(v) for d,v in (previous.items() if isinstance(previous,dict) else []) if d in dates and isinstance(v,dict)}
 for r in reports:
  day=r.get('date')
  if r.get('provider')!='ESPN' or r.get('feed')!='soccer/all' or day not in dates:continue
  entry=result.setdefault(day,{})
  entry.update(attemptedAt=checked,status=r.get('status'),sampledHorizonDays=(dt.date.fromisoformat(day)-today).days)
  if r.get('status') in ('ok','partial'):
   entry.update(lastUsableAt=checked,lastAccepted=r.get('accepted'))
 return result

def football_future_rows(rows,days,today,prior_dates):
 # Only exact dated ESPN observations may extend the normal write window.
 # Do not publish empty, failed, or inferred far-date snapshots.
 base={d.isoformat() for d in days}
 result=[];extra=set()
 seen={}
 for r in rows:
  if isinstance(r,dict) and r.get('id') and r.get('date'):
   seen.setdefault(r['id'],set()).add(r['date'])
 for r in rows:
  if r.get('date') in base:
   result.append(r);continue
  try:
   day=dt.date.fromisoformat(r['date']);t=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
  except (KeyError,ValueError,TypeError,AttributeError):continue
  mid=r.get('id');date=day.isoformat()
  if not (today<day<=today+dt.timedelta(days=120) and r.get('provider')=='ESPN' and isinstance(mid,str) and re.fullmatch(r'espn-football-[0-9]+',mid) and t.tzinfo and t.astimezone(TZ).date()==day and r.get('status')=='scheduled'):continue
  ids=[str(r.get(k,'')).strip() for k in ('aId','bId')]
  names=[r.get(k) for k in ('a','b')]
  if not all(re.fullmatch(r'[1-9][0-9]*',tid) for tid in ids) or ids[0]==ids[1]:continue
  if not all(isinstance(name,str) and name.strip().casefold() not in ('','tbd','tba','unknown','to be determined','to be announced') for name in names):continue
  if r.get('sourceConflicts') or r.get('kickoffConfirmed') is False or ('time' in r and not r['time']):continue
  if (day-today).days>90 and (r.get('kickoffConfirmed') is not True or r.get('time')!=t.astimezone(TZ).strftime('%H:%M')):continue
  if seen.get(mid)!= {date} or prior_dates.get(mid,set())-{date}:continue
  result.append(r);extra.add(day)
 return result,extra

def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None,extended=False):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7 and bounded D+8..D+14,
 # keeping D0/D+1 and history.
 # Full/manual wider windows remain unchanged. Do not add a request.
 if ahead!=2:return jobs,None
 original=('scores24','badminton',None,None,today+dt.timedelta(days=2))
 if original not in jobs:return jobs,None
 # Prefer dates never checked, then the least recently attempted date.
 # Repeated manual runs or skipped hourly schedules must not repeatedly
 # select the same offset. A failed attempt also consumes its turn.
 cycle=int(now.timestamp()//3600)%6
 candidates=[today+dt.timedelta(days=2+(cycle+n)%6) for n in range(6)]
 records=observations if isinstance(observations,dict) else {}
 def last_attempt(day):
  entry=records.get(day.isoformat())
  if not isinstance(entry,dict):return float('-inf')
  try:
   stamp=dt.datetime.fromisoformat(entry['attemptedAt'].replace('Z','+00:00'))
   if stamp.tzinfo is None or stamp>now:return float('-inf')
   return stamp.timestamp()
  except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return float('-inf')
 selected=min(candidates,key=last_attempt)
 # Reuse a single existing slot for distant dates only when every near
 # date has had a recent attempt. Never sacrifice today's or tomorrow's
 # board. A failed attempt consumes its turn; do not bypass host limits.
 if extended and all(now.timestamp()-last_attempt(d)<=8*3600 for d in candidates):
  distant=[today+dt.timedelta(days=8+(int(now.timestamp()//3600)+n)%7) for n in range(7)]
  if all(now.timestamp()-last_attempt(d)>=6*3600 for d in distant):
   selected=min(distant,key=last_attempt)
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
def volleyball_page_hints(previous,reports,today,now):
 # Retain only minimal exact-date ordering hints, not a claim of fresh rows.
 # A budget deferral or 429 on page 1 must not erase the last usable report.
 days={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 result={}
 def accept(day,report,stamp):
  if not isinstance(day,str) or day not in days or not isinstance(report,dict):return
  try:t=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
  except (TypeError,ValueError,AttributeError):return
  if t.tzinfo is None or not 0<=(now-t).total_seconds()<=172800:return
  pages=report.get('pagesExpected')
  proofs=report.get('pageProofs')
  if type(pages) is not int or not 1<=pages<=100 or not isinstance(proofs,list):return
  clean=[{'page':p['page'],'retainedObservation':p.get('retainedObservation') is not False} for p in proofs if isinstance(p,dict) and type(p.get('page')) is int and 1<=p['page']<=pages]
  if not any(p['page']==1 for p in clean) or len({p['page'] for p in clean})!=len(clean):return
  order=report.get('followupPageOrder')
  if not isinstance(order,list) or any(type(p) is not int for p in order) or sorted(order)!=list(range(2,pages+1)):order=[]
  if day in result and dt.datetime.fromisoformat(result[day]['observedAt'])>t:return
  result[day]={'pagesExpected':pages,'pageProofs':clean,'followupPageOrder':order,'observedAt':t.isoformat()}
 for day,r in (previous.items() if isinstance(previous,dict) else ()):
  if isinstance(r,dict):accept(day,r,r.get('observedAt'))
 for report in reports:
  if not isinstance(report,dict) or report.get('provider')!='Betapilive' or report.get('status') not in ('ok','partial'):continue
  day=report.get('date')
  if not isinstance(day,str):continue
  accept(day,report,report.get('checkedAt'))
 return result

def basketball_page_demand(previous,reports,today,now):
 # Carry bounded exact-date *source* shortfalls independently of fixture
 # coverage. A failed attempt does not erase a previously measured gap.
 hints=volleyball_page_hints(previous,reports,today,now)
 old=previous if isinstance(previous,dict) else {}
 for day,hint in hints.items():
  candidates=[]
  prior=old.get(day)
  if isinstance(prior,dict) and prior.get('observedAt')==hint['observedAt']:
   candidates.append(prior.get('advertisedShortfall'))
  for report in reports:
   if not isinstance(report,dict) or report.get('provider')!='Betapilive' or report.get('date')!=day or report.get('status') not in ('ok','partial'):continue
   observed=BASKETBALL_FILL['instant'](report.get('checkedAt'))
   if not observed or observed.isoformat()!=hint['observedAt']:continue
   if report.get('pagesExpected')!=hint['pagesExpected'] or report.get('pagesLoaded')!=len(hint['pageProofs']):continue
   n,c=report.get('advertisedMatches'),report.get('matches')
   if type(n) is int and type(c) is int and 0<=c<=n<=100000:candidates.append(n-c)
  valid={v for v in candidates if type(v) is int and 0<=v<=100000}
  if len(valid)==1:hint['advertisedShortfall']=valid.pop()
 return hints


def badminton_fallback_order(jobs,today,now,cooldown,history):
 # During a confirmed AiScore denial, bring the existing Scores24
 # current board into the independent first wave instead of letting the
 # deferred AiScore placeholder occupy a worker. Never add a job.
 if not cooldown:return jobs,{'active':False,'prioritizedDates':[]}
 anchor=('ai','badminton',None,None,None)
 current=('scores24','badminton',None,None,today)
 if anchor not in jobs or current not in jobs:return jobs,{'active':False,'prioritizedDates':[]}
 # Always prioritize today; tomorrow gets the next existing place if
 # its last usable exact board is missing or older than two hours.
 tomorrow=today+dt.timedelta(days=1)
 next_job=('scores24','badminton',None,None,tomorrow)
 history=history if isinstance(history,dict) else {}
 fresh=False
 try:
  entry=history['Scores24|'+tomorrow.isoformat()+'|board']
  stamp=dt.datetime.fromisoformat(entry['lastUsableAt'].replace('Z','+00:00'))
  fresh=(stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<dt.timedelta(hours=2) and entry.get('lastUsableStatus')=='ok')
 except (KeyError,TypeError,ValueError,AttributeError):pass
 promote=[current]
 if not fresh and next_job in jobs:promote.append(next_job)
 ordered=[j for j in jobs if j not in promote]
 pos=ordered.index(anchor)
 ordered[pos:pos]=promote
 return ordered,{'active':True,'reason':'aiscore_access_denied','prioritizedDates':[j[4].isoformat() for j in promote],'policy':'reorder_existing_scores24_boards_only'}

def basketball_beta_history_priority(jobs,today,folder,stamp=None,page_hints=None):
 # Reorder only existing basketball historical Betapilive slots within
 # the recent two-day recovery window. Prioritize overdue scheduled
 # rows first, then completed results missing periods. Never displace another sport,
 # today's board or an upcoming date, and never create a new request.
 positions=[i for i,j in enumerate(jobs) if j[0]=='beta' and j[1]=='basketball' and 1<=(today-j[4]).days<=2]
 gaps={}
 # Explicit observation time keeps demand deterministic for replay.
 stamp=stamp or dt.datetime.now(TZ)
 for i in positions:
  day=jobs[i][4];key=day.isoformat()
  try:board=read(folder/(key+'.json.gz'))
  except (OSError,ValueError,TypeError,EOFError):continue
  if not isinstance(board,dict) or board.get('sport')!='basketball' or board.get('date')!=key or not isinstance(board.get('matches'),list):continue
  rows=board['matches'];ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
  count=overdue=0
  for row in rows:
   if not isinstance(row,dict) or row.get('provider')!='Betapilive' or row.get('date')!=key or not isinstance(row.get('id'),str) or ids[row['id']]!=1 or row.get('periodScoreConflict') or row.get('halfScoreConflict'):continue
   start=BASKETBALL_FILL['instant'](row.get('start'))
   if row.get('status')=='scheduled' and not row.get('sourceConflicts') and start and start.astimezone(TZ).date()==day and start<stamp:overdue+=1
   score=BASKETBALL_FILL['final'](row)
   if score is not None and BASKETBALL_FILL['periods'](row,score) is None:count+=1
  hint=(page_hints or {}).get(key,{})
  shortfall=hint.get('advertisedShortfall') if isinstance(hint,dict) else None
  gaps[day]=(overdue,count,shortfall if type(shortfall) is int and 0<=shortfall<=100000 else None)
 # Missing measurements must not be interpreted as zero gaps.
 if len(gaps)!=len(positions):return list(jobs)
 ordered=list(jobs)
 # Use source shortfall only when every competing date has a measurement.
 comparable=all(v[2] is not None for v in gaps.values())
 preferred=sorted((jobs[i] for i in positions),key=lambda j:(-gaps[j[4]][0],-gaps[j[4]][2] if comparable else 0,-gaps[j[4]][1]))
 for i,j in zip(positions,preferred):ordered[i]=j
 return ordered

def current_beta_wave(jobs,today,fetch,pool):
 # Complete each sport's current-day board (including follow-up pages)
 # before any other date can compete for the shared hourly Beta budget.
 # Keep the first four independent public jobs running concurrently.
 # No extra requests, new workers, or changes to provider limits.
 current=[j for j in jobs if j[0]=='beta' and j[4]==today]
 if not current:
  yield from pool.map(fetch,jobs);return
 rest=[j for j in jobs if not (j[0]=='beta' and j[4]==today)]
 early=[j for j in rest if j[0]!='beta'][:max(0,8-len(current))]
 remaining=list(rest)
 for job in early:remaining.remove(job)
 wave=[pool.submit(fetch,j) for j in current]
 independent=[pool.submit(fetch,j) for j in early]
 for future in wave:yield future.result()
 # Submit the original remaining work as soon as all current boards
 # finish, even if an independent early job is still running.
 later=pool.map(fetch,remaining)
 for future in independent:yield future.result()
 yield from later

def refresh(center=None,back=3,ahead=7,seconds=150):
 now=dt.datetime.now(TZ);today=dt.date.fromisoformat(center) if center else now.date();checked=now.isoformat();deadline=time.monotonic()+seconds;days=[today+dt.timedelta(days=i) for i in range(-back,ahead+1)];context_state=CONTEXT['read_state']();state=read(OUT/'index.json') if (OUT/'index.json').exists() else {'sports':{}};jobs=[];results={k:[] for k in FEEDS};reports={k:[] for k in FEEDS}
 # Interleave providers and dates, giving today's/tomorrow's coverage first priority.
 source_days=[days[0]-dt.timedelta(days=1),*days];source_days.sort(key=lambda d:(abs((d-today).days),d))
 # Give each sport's first current-day Betapilive board a worker before
 # other dates and pagination compete for the shared 8-request/hour budget.
 # No change to the provider's quota, cache, or Retry-After policy.
 for sport in FEEDS:jobs.append(('beta',sport,None,None,today))
 for sport in FEEDS:jobs.append(('ai',sport,None,None,None))
 for day in source_days:
  for sport,feeds in FEEDS.items():
   if day!=today:jobs.append(('beta',sport,None,None,day))
   jobs.append(('scores24',sport,None,None,day))
   for feed,label in feeds:jobs.append(('espn',sport,feed,label,day))
 football_demand={};football_missing_boards={}
 try:
  football_mapping=read(ROOT/'data/moviodds-mapping/football.json')
  football_demand=football_upcoming_demand(football_mapping,today,now)
  football_missing_boards=football_missing_board_demand(football_mapping,read(ROOT/'dist/odds-history/free-quota-plan.json'),today,now,OUT/'football')
 except (OSError,ValueError,TypeError,AttributeError):pass
 jobs,football_sample_day=football_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('football',{}).get('upcomingEspnObservations'),football_demand,football_missing_boards)
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'),extended=True)
 # Reuse only the prior exact-sport/date board report as an ordering
 # hint; it does not authorize new calls or certify current page contents.
 beta_prior={}
 previous_bad=state['sports'].get('badminton',{})
 ai_cooldown=badminton_public_cooldown(previous_bad.get('publicAiScoreCooldown'),now)
 jobs,badminton_fallback=badminton_fallback_order(jobs,today,now,ai_cooldown,previous_bad.get('sourceObservationHistory'))
 for date,hint in badminton_beta_page_history(previous_bad.get('betaPageHistory'),previous_bad.get('sources',[]),today,state.get('updatedAt') or checked).items():
  beta_prior[('badminton',date)]=hint
 volleyball_old=state['sports'].get('volleyball',{})
 volleyball_beta_prior=volleyball_page_hints(volleyball_old.get('betaPaginationHints'),volleyball_old.get('sources',[]),today,now)
 for date,hint in volleyball_beta_prior.items():beta_prior[('volleyball',date)]=hint
 basketball_old=state['sports'].get('basketball',{})
 basketball_beta_prior=basketball_page_demand(basketball_old.get('betaPaginationHints'),basketball_old.get('sources',[]),today,now)
 jobs=basketball_beta_history_priority(jobs,today,OUT/'basketball',now,basketball_beta_prior)
 for date,hint in basketball_beta_prior.items():beta_prior[('basketball',date)]=hint
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':
    if sport=='badminton' and ai_cooldown:
     return sport,[],{'provider':'AiScore','date':None,'status':'deferred','scope':'board','matches':0,'error':'Access denied cooldown; retry after '+ai_cooldown['retryAt'],'cooldownReason':ai_cooldown['reason']}
    rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':
    if sport in ('volleyball','badminton','basketball'):rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline,previous=beta_prior.get((sport,day.isoformat())))
    else:rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url=espn_scoreboard_url(feed,day);doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):
     rows,rejected=ncaa_scoreboard_rows(doc,feed,label,checked)
    else:
     rows=[];rejected=[]
     for event in events:
      try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
      except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
    if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):
     report['requestedGroup']=50
     report['coverageScope']='NCAA Division I requested; not all divisions or guaranteed complete'
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'feed':feed,'status':badminton_public_failure_status(e) if sport=='badminton' else 'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 # Read only the existing in-window archive, not a new source. A historical
 # gap can borrow the rotating third date slot on every third hour.
 retained_games={}
 if offset%3==0:
  for n in far:
   if n>=0:continue
   day=(today+dt.timedelta(days=n)).isoformat()
   try:
    p=OUT/'badminton'/(day+'.json.gz')
    if p.exists():
     doc=read(p)
     if doc.get('sport')=='badminton' and doc.get('date')==day:retained_games[day]=doc.get('matches',[])
   except (OSError,ValueError,TypeError,AttributeError,KeyError):pass
 history_priority=SPORTSAPI['historical_game_priority'](list(retained_games),retained_games,offset,today.isoformat())
 rotation=(offset-offset//3-1) if offset%3 else offset//3
 third=history_priority or ((today+dt.timedelta(days=far[rotation%len(far)])).isoformat() if far else None)
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1) if today+dt.timedelta(days=n) in days]
 if third:optional_days.append(third)
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline,priority_date=history_priority)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(current_beta_wave(jobs,today,fetch,pool),1):
    results[sport].extend(rows);reports[sport].append(report)
    if i%40==0:print('Sports source checks',i,'/',len(jobs),flush=True)
  for provider,job in [('SportsAPI',sa_job),('Badminton API',ba_job)]:
   try:
    rows,checks=job.result()
    results['badminton'].extend(rows)
    reports['badminton'].extend(checks if isinstance(checks,list) else [checks])
   except Exception as exc:
    reports['badminton'].append({'provider':provider,'date':None,'status':'failed','matches':0,'error':type(exc).__name__})
 # Authorized export is optional. It never marks an unavailable feed as successful.
 bwf,bwf_report=BWF_IMPORT['load'](ROOT/'data/badminton-order-of-play.json',now)
 # Do not reinsert a rescheduled source ID on another day without reconciling
 # the existing archive. Surface the conflict instead of duplicating it.
 # Only badminton can publish the additional sampled date, and only if
 # its public board actually returned a usable response. Rows crossing
 # Bangkok midnight can also be retained within the seven-day horizon.
 badminton_days=badminton_write_days(days,today,badminton_sample_day,reports['badminton'],results['badminton'])
 existing_dates={}
 bwf_days=BWF_IMPORT['import_days'](set(days)|badminton_days,today,bwf)
 # Scan the bounded archive window, including aliases on canonical rows.
 # No additional network requests or changes to the shared board schedule.
 if bwf:
  scan_days=bwf_days|{today+dt.timedelta(days=n) for n in range(-7,BWF_IMPORT['FUTURE_HORIZON_DAYS']+1)}
  try:
   for day in sorted(scan_days):
    p=OUT/'badminton'/(day.isoformat()+'.json.gz')
    if p.exists():BWF_IMPORT['archive_dates'](read(p),day.isoformat(),existing_dates)
  except (OSError,ValueError,TypeError,KeyError,AttributeError):
   bwf_report.update(status='partial',archiveScopeDeferred=len(bwf))
   bwf_report.setdefault('rejected',[]).append({'error':'Archive scope unavailable; official import deferred'})
   bwf=[]
 bwf,bwf_report=BWF_IMPORT['scope_rows'](bwf,{d.isoformat() for d in bwf_days},existing_dates,bwf_report)
 bwf_report['parsedMatches']+=bwf_report.get('archiveScopeDeferred',0)
 bwf_report['authorizedFutureHorizonDays']=BWF_IMPORT['FUTURE_HORIZON_DAYS']
 for row in bwf:
  results['badminton'].append(row)
  badminton_days.add(dt.date.fromisoformat(row['date']))
 reports['badminton'].append(bwf_report)
 # Preserve exact far-date ESPN observations without touching other sports.
 try:cev_finals=read(ROOT/'data/volleyball-cev-official-rounds-20261202.json')
 except (OSError,ValueError):cev_finals={}
 football_prior_dates={}
 for offset in range(-7,121):
  date=(today+dt.timedelta(days=offset)).isoformat();p=OUT/'football'/(date+'.json.gz')
  if p.exists():
   for r in read(p).get('matches',[]):
    if r.get('provider')=='ESPN':football_prior_dates.setdefault(r['id'],set()).add(date)
 results['football'],football_extra=football_future_rows(results['football'],days,today,football_prior_dates)
 # Optional providers have already completed in their independent workers.
 try:badminton_calendar=read(BADMINTONAPI['CALENDAR'])
 except (OSError,ValueError):badminton_calendar={}
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else sorted(set(days)|football_extra) if sport=='football' else days:
   path=OUT/sport/(day.isoformat()+'.json.gz');previous=read(path) if path.exists() else {'matches':[]};matches={m['id']:m for m in previous['matches']}
   for row in results[sport]:
    if row['date']!=day.isoformat():continue
    prior=matches.get(row['id'])
    if sport=='badminton' and prior:
     disputed=badminton_retain_final(prior,row)
     if disputed is not None:
      matches[row['id']]=disputed
      continue
    if prior and row.get('provider')=='BWF import' and BWF_IMPORT['stamp'](prior['checkedAt'])>=BWF_IMPORT['stamp'](row['checkedAt']):continue
    if sport=='basketball' and prior and BASKETBALL_FILL['stale_same_source_observation'](prior,row):continue
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      if sport=='badminton' and field=='alsoReportedBy':row[field]=badminton_archive_links(row,prior)
      else:row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and (proof.get('provider')=='API-Basketball' or (field=='halfScores' and proof.get('basis')=='explicit_numbered_regulation_and_final')):continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider') in ('VolleyballAPI','CEV','Lega Pallavolo Serie A','Turkish Volleyball Federation','Czech Volleyball Federation'):continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider') in ('VolleyballAPI','CEV','Lega Pallavolo Serie A','Turkish Volleyball Federation','Czech Volleyball Federation'):continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
      VOLLEYBALL_RETAIN['retain_native_sets'](row,prior)
     if (sport not in ('basketball','badminton','volleyball') and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   if sport=='basketball':
    for fixture in clean:BASKETBALL_FILL['espn_regulation_halves'](fixture)
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='basketball':
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=basketball_day_health(day.isoformat(),reports[sport],results[sport])
   if sport=='badminton':
    doc['categoryRecovery']=badminton_category_recovery(clean,dt.datetime.now(dt.timezone.utc))
    doc['tournamentCalendarCoverage']=BADMINTONAPI['enrich_fixture_calendar'](clean,badminton_calendar,dt.datetime.now(dt.timezone.utc))
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['initialAliasReview']=badminton_initial_review(clean)
    doc['doublesOrderReview']=badminton_doubles_order_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='volleyball':
    doc['volleyballCevFinalRecovery']=VOLLEYBALL_RETAIN['apply_cev_finals'](clean,cev_finals,day.isoformat(),now)
    doc['volleyballCvfMetadataRecovery']=VOLLEYBALL_RETAIN['apply_cvf_metadata'](clean,day.isoformat(),now)
   if sport=='football' and day in football_extra:
    doc['connectionStatus']='partial'
    doc['coverage']='ESPN observed upcoming fixtures only; other providers not checked for this date'
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':
    available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
    available[day.isoformat()]['initialAliasReviewPairs']=doc['initialAliasReview']['uniqueReviewPairs']
    available[day.isoformat()]['doublesOrderReviewPairs']=doc['doublesOrderReview']['uniqueReviewPairs']
    available[day.isoformat()]['tournamentCalendarCoverage']=doc['tournamentCalendarCoverage']
    available[day.isoformat()]['categoryRecovery']=doc['categoryRecovery']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='football':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   if today in days:state['sports'][sport]['coverage']=read(OUT/'football'/(today.isoformat()+'.json.gz')).get('coverage',doc['coverage'])
   state['sports'][sport]['upcomingEspnObservations']=football_upcoming_observations(old.get('upcomingEspnObservations'),reports[sport],today,checked)
   if football_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':football_sample_day.isoformat(),'horizonDays':120,'policy':'one_existing_espn_scoreboard_slot','missingBoardDemand':football_missing_boards.get(football_sample_day,0),'unresolvedSourceDemand':football_demand.get(football_sample_day,0)}
  if sport=='volleyball':
   state['sports'][sport]['betaPaginationHints']=volleyball_page_hints(volleyball_beta_prior,reports[sport],today,dt.datetime.now(TZ))
  if sport=='basketball':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['betaPaginationHints']=basketball_page_demand(basketball_beta_prior,reports[sport],today,dt.datetime.now(TZ))
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['historicalGameRecoveryPriority']={'date':history_priority,'policy':'one_existing_optional_board_slot_every_third_hour','attemptedAt':checked,'boardStatus':next((r.get('status') for r in reports[sport] if history_priority and r.get('provider')=='SportsAPI' and r.get('date')==history_priority),'not_checked')}
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
   state['sports'][sport]['sourceObservationHistory']=badminton_source_history(old.get('sourceObservationHistory'),reports[sport],today,checked)
   state['sports'][sport]['publicAiScoreCooldown']=badminton_public_cooldown_update(old.get('publicAiScoreCooldown'),reports[sport],now)
   state['sports'][sport]['publicFallbackPriority']={**badminton_fallback,'checkedAt':checked}
   prior_hints=badminton_beta_page_history(old.get('betaPageHistory'),old.get('sources',[]),today,state.get('updatedAt') or checked)
   state['sports'][sport]['betaPageHistory']=badminton_beta_page_history(prior_hints,reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':14,'nearHorizonDays':7,'minimumDistantAttemptIntervalHours':6,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,v,re.I)
   if suffix:gender=suffix[1].lower();v=v[:suffix.start()].strip()
 key=identity(v)
 return (key,gender,discipline) if with_category else key
def badminton_category_recovery(rows,now):
 # Fill only missing fields from an explicit terminal source title, never
 # from a player's name, the tournament's gender mix or a guessed default.
 audit={'genderFilled':0,'disciplineFilled':0,'conflictingRows':0,'unverifiedRows':0}
 missing=lambda v:v is None or isinstance(v,str) and v.strip().casefold() in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
 for row in rows:
  key,gender,discipline=badminton_competition_key(row.get('competition'),with_category=True)
  claims={'gender':gender,'discipline':discipline}
  if not key or not any(claims.values()):continue
  if any(value and not missing(row.get(field)) and (not isinstance(row[field],str) or row[field].strip().casefold()!=value) for field,value in claims.items()) or (gender=='mixed' and (discipline=='singles' or row.get('discipline')=='singles')) or (discipline=='singles' and row.get('gender')=='mixed'):
   audit['conflictingRows']+=1;continue
  gaps=[field for field,value in claims.items() if value and missing(row.get(field))]
  if not gaps:continue
  proofs=row.get('fieldEvidence',{})
  if row.get('sourceConflicts') or not isinstance(proofs,dict) or any(field in proofs for field in gaps) or not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','provider','source','checkedAt')):
   audit['unverifiedRows']+=1;continue
  if any(isinstance(p,dict) and p.get('mappingConflict') and p.get('provider')==row['provider'] and p.get('source')==row['source'] for p in row.get('alsoReportedBy',[]) or []):
   audit['unverifiedRows']+=1;continue
  try:
   stamp=dt.datetime.fromisoformat(row['checkedAt'].replace('Z','+00:00'))
   if stamp.tzinfo is None or stamp>now:raise ValueError('Invalid timestamp')
  except (TypeError,ValueError,AttributeError):
   audit['unverifiedRows']+=1;continue
  for field in gaps:
   row[field]=claims[field]
   row.setdefault('fieldEvidence',{})[field]={k:row[k] for k in ('provider','source','checkedAt')}
   row['fieldEvidence'][field].update(sourceMatchId=row['id'],associationBasis='explicit_source_competition_category')
   audit[field+'Filled']+=1
 return audit
def badminton_exact_association(a,b):
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(badminton_name_key(r.get(k)) for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not badminton_competition_key(a.get('competition')) or badminton_competition_key(a.get('competition'))!=badminton_competition_key(b.get('competition')):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 def categories(r):
  _,gender,discipline=badminton_competition_key(r.get('competition'),with_category=True)
  explicit={'gender':gender,'discipline':discipline}
  return {k:{x for x in (category(r.get(k)),explicit[k]) if x} for k in explicit}
 ca,cb=categories(a),categories(b)
 return all(len(ca[k]|cb[k])<=1 for k in ca)
def badminton_prior_compatible(row,prior):
 # A source ID alone does not prove that previously recovered metadata,
 # participant aliases and quotes still belong to the observed tournament.
 if row.get('sourceConflicts') or prior.get('sourceConflicts'):return False
 if not all(isinstance(row.get(k),str) and row[k].strip() and row[k]==prior.get(k) for k in ('id','provider','source','aId','bId')):return False
 if not badminton_exact_association(row,prior):return False
 if any(row.get(k)!=prior.get(k) for k in ('a','b')):return False
 for key in ('sourceTournamentId','sourceLeagueId'):
  a,b=row.get(key),prior.get(key)
  if (a not in (None,'') or b not in (None,'')) and a!=b:return False
 return True
def badminton_merge_proofs(*rows):
 # Reconcile archive and current observations, even without cross-provider dedup.
 proofs={}
 def add_proof(p):
  if not isinstance(p,dict) or not p.get('provider') or not p.get('source'):return
  k=(p['provider'],p['source']);existing=proofs.get(k)
  if existing is None:existing={}
  fields=('sourceMatchId','sourceLeagueId','sourceTournamentId')
  old_ids=existing.get('teamIds');new_ids=p.get('teamIds')
  old_ids=old_ids if isinstance(old_ids,list) and len(old_ids)==2 else [None,None]
  new_ids=new_ids if isinstance(new_ids,list) and len(new_ids)==2 else [None,None]
  if existing.get('mappingConflict') or p.get('mappingConflict') or any(existing.get(field) and p.get(field) and existing[field]!=p[field] for field in fields) or any(a and b and a!=b for a,b in zip(old_ids,new_ids)):
   proofs[k]={'provider':k[0],'source':k[1],'checkedAt':existing.get('checkedAt') or p.get('checkedAt'),'mappingConflict':True}
   return
  merged=copy.deepcopy(existing or p)
  for field in fields+('associationBasis','checkedAt'):
   if not merged.get(field) and p.get(field):merged[field]=p[field]
  if any(old_ids+new_ids):merged['teamIds']=[a or b for a,b in zip(old_ids,new_ids)]
  proofs[k]=merged
 for row in rows:
  for p in row.get('alsoReportedBy',[]):add_proof(p)
  add_proof({'provider':row['provider'],'source':row['source'],'checkedAt':row['checkedAt'],'sourceMatchId':row['id'],'teamIds':[row.get('aId'),row.get('bId')],'associationBasis':'exact_kickoff_and_explicit_name_format','sourceLeagueId':row.get('sourceLeagueId'),'sourceTournamentId':row.get('sourceTournamentId')})
 return proofs

def badminton_archive_links(row,*prior):
 return [p for p in badminton_merge_proofs(*prior,row).values() if p.get('mappingConflict') or (p['provider'],p['source'])!=(row['provider'],row['source'])]

def badminton_reported_sources(row):
 # A previously merged row can already represent another provider.
 return {row.get('provider')}|{p.get('provider') for p in row.get('alsoReportedBy',[]) if isinstance(p,dict)}
def badminton_can_merge(a,b):
 if not badminton_exact_association(a,b) or a.get('sourceConflicts') or b.get('sourceConflicts'):return False
 # Avoid merging distinct fixtures from a source already represented.
 # A repeated observation of the identical source URL is safe.
 for r,s in ((a,b),(b,a)):
  if s.get('provider') in badminton_reported_sources(r):
   if r.get('provider')==s.get('provider'):return False
   # Board URLs can be shared by different fixtures. Require an explicit,
   # non-conflicting archived match ID before reusing a provider binding.
   links=[p for p in r.get('alsoReportedBy',[]) if isinstance(p,dict) and p.get('provider')==s.get('provider') and p.get('source')==s.get('source')]
   if len(links)!=1 or links[0].get('mappingConflict') or not s.get('id') or links[0].get('sourceMatchId')!=s['id']:return False
   proof=links[0]
   # A repeated provider fixture ID is not sufficient if its explicit
   # participant or competition binding has changed. Compare side IDs
   # in the archived canonical orientation, never across providers.
   archived=proof.get('teamIds')
   current=[s.get('aId'),s.get('bId')]
   if badminton_name_key(r.get('a'))==badminton_name_key(s.get('b')):current=current[::-1]
   if isinstance(archived,list) and len(archived)==2 and any(x not in (None,'') and y not in (None,'') and x!=y for x,y in zip(archived,current)):return False
   if any(proof.get(k) not in (None,'') and s.get(k) not in (None,'') and proof[k]!=s[k] for k in ('sourceLeagueId','sourceTournamentId')):return False
 return True

def badminton_initial_review(rows):
 # Candidate discovery only. The explicit surname + first initial format
 # is useful for triage but does not establish a permanent player identity.
 def forms(value):
  if not isinstance(value,str) or any(c in value for c in '/+&'):return set()
  v=value.strip()
  short=re.fullmatch(r'(.+?)\s+([^\W\d_])\.',v,re.UNICODE)
  if short:
   return {(identity(short[1]),identity(short[2]),'short')}
  if v.count(',')==1:
   surname,given=[s.strip() for s in v.split(',')]
  elif ',' not in v and len(v.split())>=2:
   given,surname=v.rsplit(None,1)
  else:return set()
  if not surname or not given or not given[0].isalpha() or len(given.split()[0].rstrip('.'))<2:return set()
  return {(identity(surname),identity(given[0]),'full')}
 def match_name(a,b):
  if badminton_name_key(a)==badminton_name_key(b) and badminton_name_key(a):return 'exact'
  if any(x[:2]==y[:2] and x[2]!=y[2] for x in forms(a) for y in forms(b)):return 'initial'
  return None
 buckets=collections.defaultdict(list)
 for r in rows:
  if r.get('sourceConflicts') or r.get('gender')=='mixed' or r.get('discipline')=='doubles':continue
  if r.get('status') in ('cancelled','canceled','postponed','withdrawn','unconfirmed'):continue
  if any(isinstance(p,dict) and p.get('mappingConflict') for p in r.get('alsoReportedBy',[]) or []):continue
  if any(not isinstance(r.get(k),str) or not r[k].strip() for k in ('id','provider','date','start','a','b','competition')):continue
  try:
   start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
   if start.tzinfo is None:continue
  except (TypeError,ValueError):continue
  competition=badminton_competition_key(r['competition'])
  if not competition:continue
  buckets[(r['date'],start,competition)].append(r)
 candidates=[];counts=collections.Counter()
 for group in buckets.values():
  for i,a in enumerate(group):
   for b in group[i+1:]:
    if a['provider']==b['provider'] or b['provider'] in badminton_reported_sources(a) or a['provider'] in badminton_reported_sources(b):continue
    # Require explicit singles evidence; exact association also checks title
    # category contradictions, including unknown structured category fields.
    if not any(r.get('discipline')=='singles' or re.search(r'(?:[,.]\s*|\s+)(?:(?:men|women)\s+)?singles$',r['competition'].strip(),re.I) for r in (a,b)):continue
    if a['id']==b['id']:continue
    # Reuse exact association's category and kickoff guard independently
    # of the candidate name spelling, without changing either source row.
    if not badminton_exact_association(a,dict(b,a=a['a'],b=a['b'])):continue
    aligned=[]
    for reverse in (False,True):
     sides=('b','a') if reverse else ('a','b')
     signals=[match_name(a[k],b[j]) for k,j in zip(('a','b'),sides)]
     if all(signals) and 'initial' in signals:aligned.append(reverse)
    if len(aligned)!=1:continue
    reverse=aligned[0]
    candidates.append({'matchIds':[a['id'],b['id']],'providers':[a['provider'],b['provider']],'reversed':reverse,'reason':'surname_initial_review_only'})
    counts[(a['id'],b['provider'])]+=1;counts[(b['id'],a['provider'])]+=1
 unique=[p for p in candidates if counts[(p['matchIds'][0],p['providers'][1])]==counts[(p['matchIds'][1],p['providers'][0])]==1]
 return {'candidatePairs':len(candidates),'uniqueReviewPairs':len(unique),'ambiguousPairs':len(candidates)-len(unique),'examples':unique[:50],'truncated':len(unique)>50,'policy':'review_only_no_automatic_alias_or_merge'}
def badminton_doubles_order_review(rows):
 # Review only explicit two-member labels with a slash or plus separator.
 # Reordering partners is not proof of a cross-provider player ID mapping.
 def pair(v):
  if not isinstance(v,str):return None
  parts=re.split(r'\s*[/+]\s*',v.strip())
  if len(parts)!=2 or any(not p.strip() or '&' in p for p in parts):return None
  # Single tokens and initial-only labels cannot establish full identity.
  if any(len(p.split())<2 or any(len(t.rstrip('.'))<2 for t in p.split()) for p in parts):return None
  keys=tuple(sorted(badminton_name_key(p) for p in parts))
  return keys if all(keys) and len(set(keys))==2 else None
 buckets=collections.defaultdict(list)
 for row in rows:
  if row.get('discipline')!='doubles' or row.get('status') in ('cancelled','canceled','withdrawn','postponed','unconfirmed') or row.get('sourceConflicts'):continue
  if any(isinstance(p,dict) and p.get('mappingConflict') for p in row.get('alsoReportedBy',[]) or []):continue
  if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','provider','date','start','competition','a','b')):continue
  a,b=pair(row['a']),pair(row['b'])
  if not a or not b or set(a)&set(b):continue
  try:
   stamp=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
   if stamp.tzinfo is None:continue
  except (TypeError,ValueError):continue
  comp=badminton_competition_key(row['competition'])
  if not comp:continue
  buckets[(row['date'],stamp,comp,tuple(sorted((a,b))))].append((row,a,b))
 candidates=[];counts=collections.Counter()
 for group in buckets.values():
  for i,(a,aa,ab) in enumerate(group):
   for b,ba,bb in group[i+1:]:
    if a['id']==b['id'] or a['provider'] in badminton_reported_sources(b) or b['provider'] in badminton_reported_sources(a):continue
    if badminton_exact_association(a,b):continue
    if not badminton_exact_association(a,dict(b,a=a['a'],b=a['b'])):continue
    reversed_sides=aa==bb and ab==ba
    if not reversed_sides and not (aa==ba and ab==bb):continue
    candidates.append({'matchIds':[a['id'],b['id']],'providers':[a['provider'],b['provider']],'reversed':reversed_sides,'reason':'explicit_pair_member_order_review_only'})
    counts[(a['id'],b['provider'])]+=1;counts[(b['id'],a['provider'])]+=1
 unique=[p for p in candidates if counts[(p['matchIds'][0],p['providers'][1])]==counts[(p['matchIds'][1],p['providers'][0])]==1]
 return {'candidatePairs':len(candidates),'uniqueReviewPairs':len(unique),'ambiguousPairs':len(candidates)-len(unique),'examples':unique[:50],'truncated':len(unique)>50,'policy':'review_only_no_automatic_pair_alias_or_merge'}

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(badminton_name_key(r.get(k)) for k in ('a','b'))
  if all(names) and names[0]!=names[1]:buckets[tuple(names)].append(r)
 total=0;examples=[]
 for group in buckets.values():
  for i,a in enumerate(group):
   for b in group[i+1:]:
    if a.get('provider')==b.get('provider'):continue
    try:
     x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
     if x.tzinfo is None or y.tzinfo is None or abs((x-y).total_seconds())>1800:continue
    except (ValueError,TypeError,KeyError,AttributeError):continue
    if any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline')):continue
    total+=1
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':badminton_competition_key(a.get('competition'))==badminton_competition_key(b.get('competition')),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
 return {'candidatePairs':total,'examples':examples,'truncated':total>len(examples),'policy':'review_only_no_fuzzy_merge'}

BASKETBALL_FILL=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
FOOTBALL_FILL=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
def deduplicate(rows):
 # Merge only exact ordered participant names and exact kickoff, with compatible known gender.
 # League title translations cannot create an extra fixture for the same two teams.
 if any('-football-' in str(r.get('id','')) for r in rows):
  rows=copy.deepcopy(rows)
  FOOTBALL_FILL['recover'](rows)
 result=[];seen={}
 for original in sorted(rows,key=lambda m:(m['provider'] in ('BWF import','SportsAPI','Badminton API'),m['provider']!='ESPN',m['id'])):
  m=copy.deepcopy(original)
  if '-basketball-' in m['id']:BASKETBALL_FILL['explicit_category'](m)
  badminton='-badminton-' in m['id']
  if badminton:m['alsoReportedBy']=badminton_archive_links(m)
  name_key=badminton_name_key if badminton else identity
  key=(m['date'],m.get('time'),*sorted([name_key(m['a']),name_key(m['b'])]))
  choices=seen.setdefault(key,[])
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
   if old is not None:
    # Check original observations in both providers, not just preceding rows.
    if any(r['id'] not in (old['id'],m['id']) and r.get('provider') in (old['provider'],m['provider']) and (badminton_exact_association(r,m) or badminton_exact_association(r,old)) for r in rows):old=None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if name_key(m['a'])==name_key(old['b']) and name_key(m['b'])==name_key(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    if '-basketball-' in m['id'] and isinstance(m.get('halfScores'),list) and len(m['halfScores'])==2 and all(isinstance(p,list) and len(p)==2 for p in m['halfScores']):
     m['halfScores']=[p[::-1] for p in m['halfScores']]
     proof=(m.get('fieldEvidence') or {}).get('halfScores')
     if isinstance(proof,dict) and proof.get('basis')=='explicit_numbered_regulation_and_final':proof['sourceSidesReversed']=not proof.get('sourceSidesReversed',False)
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
    if badminton:
     # These IDs are ordered relative to the archived row, not the raw
     # provider order. Reverse inherited evidence along with the row.
     for proof in m.get('alsoReportedBy',[]):
      if isinstance(proof,dict) and isinstance(proof.get('teamIds'),list) and len(proof['teamIds'])==2:proof['teamIds']=proof['teamIds'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   if badminton:proofs=badminton_merge_proofs(old,m)
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    if not badminton:proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']}
    old.clear();old.update(m)
   elif '-basketball-' in m['id'] and BASKETBALL_FILL['exact_live_fallback'](old,m):
    # Both original provider sides must have a unique candidate; never
    # promote an ambiguous same-time fixture. Use original row identity
    # for the candidate count (team order may already have been reversed).
    def same_candidate(x,y):
     if x.get('provider')!=y.get('provider'):return False
     if BASKETBALL_FILL['exact'](x,y):return True
     return BASKETBALL_FILL['exact'](x,{**y,'a':y.get('b'),'b':y.get('a')})
    if all(sum(same_candidate(x,y) for x in rows)==1 for y in (old,m)):
     proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']}
     old.clear();old.update(m)
   elif old['status']=='completed' and old.get('winner') is None and m['status']=='completed' and m.get('winner') is not None:old['winner']=m['winner']
   if not badminton and m.get('countryBasis')=='league' and old.get('countryBasis')!='league' and m.get('country'):
    old.update(country=m['country'],countryBasis='league')
    if '-football-' in m['id']:
     old.get('fieldEvidence',{}).pop('country',None)
     evidence=m.get('fieldEvidence',{}).get('country') or FOOTBALL_FILL['proof'](m,'country')
     if FOOTBALL_FILL['valid_evidence'](evidence):old.setdefault('fieldEvidence',{})['country']=evidence
   if not badminton:
    for field in ['country','gender','discipline']:
     if not old.get(field) and m.get(field):old[field]=m[field]
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if isinstance(q,dict) and CONTEXT['BADMINTON_BINDING'](old,q)] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if (p.get('mappingConflict') or (p['provider'],p['source'])!=(old['provider'],old['source']))] if badminton else [p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_public_cooldown(previous,now):
 # Only this sport's AiScore board is affected. A denied access request
 # is not permission to try another endpoint, credential or host.
 if not isinstance(previous,dict) or previous.get('reason')!='http_403':return None
 try:
  denied=dt.datetime.fromisoformat(previous['deniedAt']);until=dt.datetime.fromisoformat(previous['retryAt'])
  if denied.tzinfo is None or until.tzinfo is None or denied>now or until-denied!=dt.timedelta(hours=6) or until<=now:return None
 except (KeyError,TypeError,ValueError):return None
 return {'reason':'http_403','deniedAt':denied.isoformat(),'retryAt':until.isoformat()}

def badminton_public_cooldown_update(previous,reports,now):
 active=badminton_public_cooldown(previous,now)
 for r in reports:
  if r.get('provider')!='AiScore' or r.get('date') is not None:continue
  if r.get('status')=='deferred':continue
  if r.get('status') in ('ok','partial') and not r.get('retainedObservation'):
   active=None
   continue
  error=r.get('error')
  if r.get('status') in ('failed','partial') and isinstance(error,str) and re.search(r'\bHTTP(?: Error)? 403\b',error):
   active={'reason':'http_403','deniedAt':now.isoformat(),'retryAt':(now+dt.timedelta(hours=6)).isoformat()}
 return active

def badminton_public_failure_status(error):
 # A locally deferred request is not a failed upstream connection.
 if isinstance(error,TimeoutError) and str(error).startswith((
  'Conservative source request budget reached',
  'Source frequency limit; retry after ',
  'Source returned HTTP 429; respecting Retry-After',
  'Deferred to next hourly update: time budget reached',
  'Page deferred to next hourly update')):
  return 'deferred'
 return 'failed'

def basketball_day_health(day,reports,rows):
 # Exact-date attempts only. AiScore has a date-less rolling board;
 # success requires an observed row on this Bangkok date.
 dated=('ESPN','Scores24','Betapilive')
 relevant=[r for r in reports if isinstance(r,dict) and ((r.get('provider') in dated and r.get('date')==day) or (r.get('provider')=='AiScore' and r.get('date') is None))]
 observed=sum(isinstance(r,dict) and r.get('provider')=='AiScore' and r.get('date')==day for r in rows)
 health=[];errors=[];good=False
 expected=[('ESPN',feed) for feed,_ in FEEDS['basketball']]+[('Scores24',None),('Betapilive',None),('AiScore',None)]
 for provider,feed in expected:
  matches=[r for r in relevant if r['provider']==provider and (provider!='ESPN' or r.get('feed')==feed)]
  state='not_checked';count=None
  if len(matches)>1:state='ambiguous_attempt'
  elif len(matches)==1:
   r=matches[0];state=r.get('status')
   if state not in ('ok','partial','failed','deferred'):state='unknown'
   if provider=='AiScore' and state in ('ok','partial') and not observed:state='no_date_observation'
   if state in ('ok','partial'):
    good=True
    count=observed if provider=='AiScore' else r.get('accepted',r.get('matches',r.get('events')))
    if type(count) is not int or count<0:count=None
   if state in ('failed','partial','deferred'):errors.append(r)
  health.append({'provider':provider,'feed':feed,'status':state,'reportedRows':count})
 # This is source-attempt availability, not a statement that cached
 # responses are fresh or that all worldwide competitions are covered.
 status='unavailable' if not good else 'ok' if all(r['status']=='ok' for r in health) else 'partial'
 return status,errors,health

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
 # BWF export totals describe the import window, not each daily board.
 # Only use this date's selected observations and actual source timestamp.
 relevant=[({**r,'matches':r['byDate'].get(day,{}).get('matches',0),'checkedAt':r['byDate'].get(day,{}).get('checkedAt')} if r.get('provider')=='BWF import' and isinstance(r.get('byDate'),dict) else r) for r in relevant]
 def is_board(r):
  if r.get('scope')=='exact_fixture_detail':return False
  return r.get('date')==day or r.get('provider') in observed
 good=any(r.get('status') in ('ok','partial') and is_board(r) for r in relevant)
 errors=[r for r in relevant if r.get('status') in ('failed','partial','deferred')]
 status='unavailable' if not good else 'partial' if errors else 'ok'
 return status,errors,relevant

def badminton_write_days(days,today,sample,reports,rows):
 # A skipped D+2 board should not overwrite its previous date status or
 # archive timestamp just because the shared hourly window includes it.
 result=set(days)
 if sample is None:return result
 displaced=today+dt.timedelta(days=2)
 if sample!=displaced:
  # A date-specific successful/partial fixture feed or newly observed
  # fixture still justifies a snapshot update on the displaced date.
  status,_,_=badminton_day_health(displaced.isoformat(),reports,rows)
  if status=='unavailable' and not any(r.get('date')==displaced.isoformat() for r in rows):
   result.discard(displaced)
 if any(r.get('provider')=='Scores24' and r.get('date')==sample.isoformat() and r.get('status') in ('ok','partial') for r in reports):
  result.add(sample)
 # A verified fixture observed across the local midnight boundary can
 # belong to a different date than its board. Keep its actual Bangkok day.
 for r in rows:
  if r.get('provider')!='Scores24':continue
  try:d=dt.date.fromisoformat(r['date'])
  except (KeyError,ValueError,TypeError):continue
  if today<=d<=today+dt.timedelta(days=14):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(15)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  count=report.get('matches')
  if type(count) is int and (status=='ok' and count>=0 or status=='partial' and count>0):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=count
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_source_history(previous,reports,today,checked):
 # A quota deferral must not erase the last usable observation. Keep this
 # separate from current source health; retained fixtures are not fresh.
 allowed={'Scores24','SportsAPI','Betapilive','AiScore','Badminton API','BWF import'}
 scopes={'board','yesterday UTC results only','yesterday_result_detail','exact_fixture_detail'}
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 distant={(today+dt.timedelta(days=n)).isoformat() for n in range(8,15)}
 def in_scope(provider,scope,day):
  return day in dates|{None} or provider=='Scores24' and scope=='board' and day in distant
 old=previous if isinstance(previous,dict) else {}
 result={}
 for key,value in old.items():
  if not isinstance(value,dict) or value.get('provider') not in allowed or value.get('scope') not in scopes or not in_scope(value.get('provider'),value.get('scope'),value.get('date')):continue
  result[key]=copy.deepcopy(value)
 for r in reports:
  provider=r.get('provider');day=r.get('date');scope=r.get('scope') or 'board'
  if provider not in allowed or scope not in scopes or not in_scope(provider,scope,day):continue
  status=r.get('status')
  if status not in ('ok','partial','failed','deferred','not_configured'):continue
  key='|'.join((provider,day or '-',scope))
  entry=result.setdefault(key,{'provider':provider,'date':day,'scope':scope})
  entry.update(attemptedAt=checked,status=status)
  # A deferred or failed call, or a partial response with no accepted
  # rows, is never a new usable observation.
  count=r.get('matches')
  if status in ('ok','partial') and not r.get('retainedObservation') and type(count) is int and (count>0 or status=='ok' and scope=='board' and day is not None and count==0):
   stamp=r.get('checkedAt') or checked
   try:
    instant=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
    limit=dt.datetime.fromisoformat(checked.replace('Z','+00:00'))
    if instant.tzinfo is None or limit.tzinfo is None or instant>limit+dt.timedelta(minutes=10):continue
    prior=entry.get('lastUsableAt')
    if prior and instant<dt.datetime.fromisoformat(prior.replace('Z','+00:00')):continue
   except (TypeError,ValueError,AttributeError):continue
   entry.update(lastUsableAt=stamp,lastUsableRows=count,lastUsableStatus=status)
 return dict(sorted(result.items()))

def badminton_beta_page_history(previous,reports,today,checked):
 # Preserve bounded exact-date ordering hints across deferred/failed runs.
 # These are not current board health or proof that an old page is fresh.
 days={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 def hint(r):
  if not isinstance(r,dict):return None
  n=r.get('pagesExpected')
  if type(n) is not int or not 1<=n<=100:return None
  proofs=r.get('pageProofs')
  if not isinstance(proofs,list) or not proofs:return None
  safe=[];seen=set()
  for p in proofs:
   if not isinstance(p,dict) or type(p.get('page')) is not int or not 1<=p['page']<=n or p['page'] in seen or type(p.get('retainedObservation')) is not bool:return None
   seen.add(p['page']);safe.append({'page':p['page'],'retainedObservation':p['retainedObservation']})
  if 1 not in seen:return None
  order=r.get('followupPageOrder')
  if not isinstance(order,list) or not all(type(v) is int for v in order) or sorted(order)!=list(range(2,n+1)):order=list(range(2,n+1))
  return {'pagesExpected':n,'pageProofs':safe,'followupPageOrder':order}
 output={}
 if isinstance(previous,dict):
  for day,r in previous.items():
   if day in days:
    h=hint(r)
    if h is not None:output[day]={**h,'lastBoardAttemptAt':r.get('lastBoardAttemptAt')}
 for r in reports:
  if not isinstance(r,dict) or r.get('provider')!='Betapilive' or r.get('date') not in days or r.get('status') not in ('ok','partial'):continue
  h=hint(r)
  if h is not None:output[r['date']]={**h,'lastBoardAttemptAt':checked}
 return dict(sorted(output.items()))

def football_upcoming_demand(doc,today,now):
 # Use recent retained aggregate evidence, never raw odds or source identities.
 # Only dates with missing canonical coverage can influence equal-age slots.
 if not isinstance(doc,dict) or doc.get('sport')!='football':return {}
 try:checked=dt.datetime.fromisoformat(doc['checkedAt'].replace('Z','+00:00'))
 except (KeyError,TypeError,ValueError,AttributeError):return {}
 if not checked.tzinfo or not 0<=(now-checked).total_seconds()<=6*3600:return {}
 report=doc.get('dateCoverage')
 if not isinstance(report,dict) or report.get('timezone')!='Asia/Bangkok' or report.get('referenceDate')!=checked.astimezone(TZ).date().isoformat():return {}
 rows=report.get('byDate')
 if not isinstance(rows,dict):return {}
 out={}
 for n in (*range(2,31),*range(91,121)):
  date=today+dt.timedelta(days=n);r=rows.get(date.isoformat())
  if not isinstance(r,dict) or not isinstance(r.get('states'),dict):continue
  states=r['states'];counts=[states.get(k,0) for k in ('matched','supplemental','review_only','unmatched')]
  total=r.get('total')
  if type(total) is not int or total<=0 or any(type(v) is not int or v<0 for v in counts) or sum(counts)!=total:continue
  out[date]=counts[2]+counts[3]
 return out

def football_missing_board_demand(mapping,report,today,now,folder):
 # Replay is only an ordering hint from the same retained source snapshot.
 # Recheck local file presence; a newly written board invalidates the hint.
 if not isinstance(mapping,dict) or not isinstance(report,dict):return {}
 replay=report.get('footballRetainedReplay')
 if not isinstance(replay,dict) or replay.get('mode')!='retained_identity_replay_only' or replay.get('sourceCheckedAt')!=mapping.get('checkedAt'):return {}
 try:checked=dt.datetime.fromisoformat(replay['evaluatedAt'].replace('Z','+00:00'))
 except (KeyError,TypeError,ValueError,AttributeError):return {}
 if not checked.tzinfo or not 0<=(now-checked).total_seconds()<=6*3600:return {}
 demand=football_upcoming_demand(mapping,today,now)
 entries=replay.get('unresolvedDateInventory')
 if not isinstance(entries,list) or len(entries)>122:return {}
 out={};seen=set()
 for row in entries:
  if not isinstance(row,dict):continue
  try:day=dt.date.fromisoformat(row['date'])
  except (KeyError,TypeError,ValueError):continue
  if day in seen:return {}
  seen.add(day)
  missing=row.get('sameDateBoardMissing',0);available=row.get('sameDateBoardAvailable',0);total=row.get('unresolved')
  if any(type(v) is not int or v<0 for v in (missing,available,total)) or missing+available!=total:continue
  if missing and total<=demand.get(day,0) and not (folder/(day.isoformat()+'.json.gz')).exists():out[day]=missing
 return out

def football_upcoming_jobs(jobs,today,ahead,now,observations=None,demand=None,missing_boards=None):
 # Reuse one existing ESPN scoreboard slot; D0/D1 and other providers
 # stay in place. Rotate by least recently attempted exact board date.
 if ahead!=2:return jobs,None
 original=next((j for j in jobs if j[0:3]==('espn','football','soccer/all') and j[4]==today+dt.timedelta(days=2)),None)
 if original is None:return jobs,None
 cycle=int(now.timestamp()//3600)%6
 candidates=[today+dt.timedelta(days=2+(cycle+n)%6) for n in range(6)]
 old=observations if isinstance(observations,dict) else {}
 def attempted(day,field='attemptedAt'):
  try:
   t=dt.datetime.fromisoformat(old[day.isoformat()][field].replace('Z','+00:00'))
   return t.timestamp() if t.tzinfo and t<=now else float('-inf')
  except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return float('-inf')
 # Keep the near week current first. Once every near board has been tried,
 # spend at most one rotating slot per four hours on a more distant board.
 distant=[today+dt.timedelta(days=n) for n in (14,30,*range(8,14),*range(15,30))]
 near_attempts=[attempted(day) for day in candidates]
 # Once the near week and both existing milestones have usable observations,
 # use at most one of the existing slots per 24 h to sample D+60 or D+90.
 # Yesterday's D+60 becomes today's D+59, so consult actual sampled dates.
 deep=[today+dt.timedelta(days=n) for n in (60,90)]
 prior_deep=[today+dt.timedelta(days=n) for n in range(31,121)]
 deep_due=(min(near_attempts)>=now.timestamp()-12*3600
           and all(attempted(day,'lastUsableAt')!=float('-inf') for day in distant[:2])
           and max(map(attempted,prior_deep))<=now.timestamp()-24*3600)
 if deep_due:
  # Pick the milestone least recently sampled, even as the date rolls over.
  def last_milestone(day):
   horizon=(day-today).days
   return max((attempted(d) for d in prior_deep if isinstance(old.get(d.isoformat()),dict) and old[d.isoformat()].get('sampledHorizonDays')==horizon),default=float('-inf'))
  # Sample an exact source-demand date beyond D+90 only after both
  # normal deep milestones have been attempted within the last 7 days.
  # Reuse the same daily deep slot, with a 7-day per-date cooldown.
  far=[d for d,v in (demand.items() if isinstance(demand,dict) else []) if isinstance(d,dt.date) and 91<=(d-today).days<=120 and type(v) is int and v>0 and attempted(d)<=now.timestamp()-7*86400]
  if far and all(last_milestone(d)>=now.timestamp()-7*86400 for d in deep):
   candidates=[min(far,key=lambda d:(attempted(d),-demand[d],d))]
  else:candidates=[min(deep,key=last_milestone)]
 elif all(t!=float('-inf') for t in near_attempts) and max(map(attempted,distant))<=now.timestamp()-4*3600:
  candidates=distant
 # Keep oldest-attempt priority and milestone guarantees. Only break ties
 # among equally due ordinary dates by verified unresolved source counts.
 demand=demand if isinstance(demand,dict) else {}
 def priority(date):
  offset=(date-today).days
  milestone=0 if candidates==distant and offset in (14,30) else 1
  missing=demand.get(date,0)
  if type(missing) is not int or missing<0:missing=0
  absent=(missing_boards or {}).get(date,0) if isinstance(missing_boards,dict) else 0
  if type(absent) is not int or absent<0:absent=0
  return attempted(date),milestone,-absent,-missing
 selected=min(candidates,key=priority)
 result=list(jobs);result[result.index(original)]=(*original[:4],selected)
 return result,selected

def football_upcoming_observations(previous,reports,today,checked):
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(2,121)}
 result={d:copy.deepcopy(v) for d,v in (previous.items() if isinstance(previous,dict) else []) if d in dates and isinstance(v,dict)}
 for r in reports:
  day=r.get('date')
  if r.get('provider')!='ESPN' or r.get('feed')!='soccer/all' or day not in dates:continue
  entry=result.setdefault(day,{})
  entry.update(attemptedAt=checked,status=r.get('status'),sampledHorizonDays=(dt.date.fromisoformat(day)-today).days)
  if r.get('status') in ('ok','partial'):
   entry.update(lastUsableAt=checked,lastAccepted=r.get('accepted'))
 return result

def football_future_rows(rows,days,today,prior_dates):
 # Only exact dated ESPN observations may extend the normal write window.
 # Do not publish empty, failed, or inferred far-date snapshots.
 base={d.isoformat() for d in days}
 result=[];extra=set()
 seen={}
 for r in rows:
  if isinstance(r,dict) and r.get('id') and r.get('date'):
   seen.setdefault(r['id'],set()).add(r['date'])
 for r in rows:
  if r.get('date') in base:
   result.append(r);continue
  try:
   day=dt.date.fromisoformat(r['date']);t=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
  except (KeyError,ValueError,TypeError,AttributeError):continue
  mid=r.get('id');date=day.isoformat()
  if not (today<day<=today+dt.timedelta(days=120) and r.get('provider')=='ESPN' and isinstance(mid,str) and re.fullmatch(r'espn-football-[0-9]+',mid) and t.tzinfo and t.astimezone(TZ).date()==day and r.get('status')=='scheduled'):continue
  ids=[str(r.get(k,'')).strip() for k in ('aId','bId')]
  names=[r.get(k) for k in ('a','b')]
  if not all(re.fullmatch(r'[1-9][0-9]*',tid) for tid in ids) or ids[0]==ids[1]:continue
  if not all(isinstance(name,str) and name.strip().casefold() not in ('','tbd','tba','unknown','to be determined','to be announced') for name in names):continue
  if r.get('sourceConflicts') or r.get('kickoffConfirmed') is False or ('time' in r and not r['time']):continue
  if (day-today).days>90 and (r.get('kickoffConfirmed') is not True or r.get('time')!=t.astimezone(TZ).strftime('%H:%M')):continue
  if seen.get(mid)!= {date} or prior_dates.get(mid,set())-{date}:continue
  result.append(r);extra.add(day)
 return result,extra

def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None,extended=False):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7 and bounded D+8..D+14,
 # keeping D0/D+1 and history.
 # Full/manual wider windows remain unchanged. Do not add a request.
 if ahead!=2:return jobs,None
 original=('scores24','badminton',None,None,today+dt.timedelta(days=2))
 if original not in jobs:return jobs,None
 # Prefer dates never checked, then the least recently attempted date.
 # Repeated manual runs or skipped hourly schedules must not repeatedly
 # select the same offset. A failed attempt also consumes its turn.
 cycle=int(now.timestamp()//3600)%6
 candidates=[today+dt.timedelta(days=2+(cycle+n)%6) for n in range(6)]
 records=observations if isinstance(observations,dict) else {}
 def last_attempt(day):
  entry=records.get(day.isoformat())
  if not isinstance(entry,dict):return float('-inf')
  try:
   stamp=dt.datetime.fromisoformat(entry['attemptedAt'].replace('Z','+00:00'))
   if stamp.tzinfo is None or stamp>now:return float('-inf')
   return stamp.timestamp()
  except (KeyError,ValueError,TypeError,AttributeError,OverflowError):return float('-inf')
 selected=min(candidates,key=last_attempt)
 # Reuse a single existing slot for distant dates only when every near
 # date has had a recent attempt. Never sacrifice today's or tomorrow's
 # board. A failed attempt consumes its turn; do not bypass host limits.
 if extended and all(now.timestamp()-last_attempt(d)<=8*3600 for d in candidates):
  distant=[today+dt.timedelta(days=8+(int(now.timestamp()//3600)+n)%7) for n in range(7)]
  if all(now.timestamp()-last_attempt(d)>=6*3600 for d in distant):
   selected=min(distant,key=last_attempt)
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
def volleyball_page_hints(previous,reports,today,now):
 # Retain only minimal exact-date ordering hints, not a claim of fresh rows.
 # A budget deferral or 429 on page 1 must not erase the last usable report.
 days={(today+dt.timedelta(days=n)).isoformat() for n in range(-7,8)}
 result={}
 def accept(day,report,stamp):
  if not isinstance(day,str) or day not in days or not isinstance(report,dict):return
  try:t=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
  except (TypeError,ValueError,AttributeError):return
  if t.tzinfo is None or not 0<=(now-t).total_seconds()<=172800:return
  pages=report.get('pagesExpected')
  proofs=report.get('pageProofs')
  if type(pages) is not int or not 1<=pages<=100 or not isinstance(proofs,list):return
  clean=[{'page':p['page'],'retainedObservation':p.get('retainedObservation') is not False} for p in proofs if isinstance(p,dict) and type(p.get('page')) is int and 1<=p['page']<=pages]
  if not any(p['page']==1 for p in clean) or len({p['page'] for p in clean})!=len(clean):return
  order=report.get('followupPageOrder')
  if not isinstance(order,list) or any(type(p) is not int for p in order) or sorted(order)!=list(range(2,pages+1)):order=[]
  if day in result and dt.datetime.fromisoformat(result[day]['observedAt'])>t:return
  result[day]={'pagesExpected':pages,'pageProofs':clean,'followupPageOrder':order,'observedAt':t.isoformat()}
 for day,r in (previous.items() if isinstance(previous,dict) else ()):
  if isinstance(r,dict):accept(day,r,r.get('observedAt'))
 for report in reports:
  if not isinstance(report,dict) or report.get('provider')!='Betapilive' or report.get('status') not in ('ok','partial'):continue
  day=report.get('date')
  if not isinstance(day,str):continue
  accept(day,report,report.get('checkedAt'))
 return result

def basketball_page_demand(previous,reports,today,now):
 # Carry bounded exact-date *source* shortfalls independently of fixture
 # coverage. A failed attempt does not erase a previously measured gap.
 hints=volleyball_page_hints(previous,reports,today,now)
 old=previous if isinstance(previous,dict) else {}
 for day,hint in hints.items():
  candidates=[]
  prior=old.get(day)
  if isinstance(prior,dict) and prior.get('observedAt')==hint['observedAt']:
   candidates.append(prior.get('advertisedShortfall'))
  for report in reports:
   if not isinstance(report,dict) or report.get('provider')!='Betapilive' or report.get('date')!=day or report.get('status') not in ('ok','partial'):continue
   observed=BASKETBALL_FILL['instant'](report.get('checkedAt'))
   if not observed or observed.isoformat()!=hint['observedAt']:continue
   if report.get('pagesExpected')!=hint['pagesExpected'] or report.get('pagesLoaded')!=len(hint['pageProofs']):continue
   n,c=report.get('advertisedMatches'),report.get('matches')
   if type(n) is int and type(c) is int and 0<=c<=n<=100000:candidates.append(n-c)
  valid={v for v in candidates if type(v) is int and 0<=v<=100000}
  if len(valid)==1:hint['advertisedShortfall']=valid.pop()
 return hints


def badminton_fallback_order(jobs,today,now,cooldown,history):
 # During a confirmed AiScore denial, bring the existing Scores24
 # current board into the independent first wave instead of letting the
 # deferred AiScore placeholder occupy a worker. Never add a job.
 if not cooldown:return jobs,{'active':False,'prioritizedDates':[]}
 anchor=('ai','badminton',None,None,None)
 current=('scores24','badminton',None,None,today)
 if anchor not in jobs or current not in jobs:return jobs,{'active':False,'prioritizedDates':[]}
 # Always prioritize today; tomorrow gets the next existing place if
 # its last usable exact board is missing or older than two hours.
 tomorrow=today+dt.timedelta(days=1)
 next_job=('scores24','badminton',None,None,tomorrow)
 history=history if isinstance(history,dict) else {}
 fresh=False
 try:
  entry=history['Scores24|'+tomorrow.isoformat()+'|board']
  stamp=dt.datetime.fromisoformat(entry['lastUsableAt'].replace('Z','+00:00'))
  fresh=(stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<dt.timedelta(hours=2) and entry.get('lastUsableStatus')=='ok')
 except (KeyError,TypeError,ValueError,AttributeError):pass
 promote=[current]
 if not fresh and next_job in jobs:promote.append(next_job)
 ordered=[j for j in jobs if j not in promote]
 pos=ordered.index(anchor)
 ordered[pos:pos]=promote
 return ordered,{'active':True,'reason':'aiscore_access_denied','prioritizedDates':[j[4].isoformat() for j in promote],'policy':'reorder_existing_scores24_boards_only'}

def basketball_beta_history_priority(jobs,today,folder,stamp=None,page_hints=None):
 # Reorder only existing basketball historical Betapilive slots within
 # the recent two-day recovery window. Prioritize overdue scheduled
 # rows first, then completed results missing periods. Never displace another sport,
 # today's board or an upcoming date, and never create a new request.
 positions=[i for i,j in enumerate(jobs) if j[0]=='beta' and j[1]=='basketball' and 1<=(today-j[4]).days<=2]
 gaps={}
 # Explicit observation time keeps demand deterministic for replay.
 stamp=stamp or dt.datetime.now(TZ)
 for i in positions:
  day=jobs[i][4];key=day.isoformat()
  try:board=read(folder/(key+'.json.gz'))
  except (OSError,ValueError,TypeError,EOFError):continue
  if not isinstance(board,dict) or board.get('sport')!='basketball' or board.get('date')!=key or not isinstance(board.get('matches'),list):continue
  rows=board['matches'];ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
  count=overdue=0
  for row in rows:
   if not isinstance(row,dict) or row.get('provider')!='Betapilive' or row.get('date')!=key or not isinstance(row.get('id'),str) or ids[row['id']]!=1 or row.get('periodScoreConflict') or row.get('halfScoreConflict'):continue
   start=BASKETBALL_FILL['instant'](row.get('start'))
   if row.get('status')=='scheduled' and not row.get('sourceConflicts') and start and start.astimezone(TZ).date()==day and start<stamp:overdue+=1
   score=BASKETBALL_FILL['final'](row)
   if score is not None and BASKETBALL_FILL['periods'](row,score) is None:count+=1
  hint=(page_hints or {}).get(key,{})
  shortfall=hint.get('advertisedShortfall') if isinstance(hint,dict) else None
  gaps[day]=(overdue,count,shortfall if type(shortfall) is int and 0<=shortfall<=100000 else None)
 # Missing measurements must not be interpreted as zero gaps.
 if len(gaps)!=len(positions):return list(jobs)
 ordered=list(jobs)
 # Use source shortfall only when every competing date has a measurement.
 comparable=all(v[2] is not None for v in gaps.values())
 preferred=sorted((jobs[i] for i in positions),key=lambda j:(-gaps[j[4]][0],-gaps[j[4]][2] if comparable else 0,-gaps[j[4]][1]))
 for i,j in zip(positions,preferred):ordered[i]=j
 return ordered

def current_beta_wave(jobs,today,fetch,pool):
 # Complete each sport's current-day board (including follow-up pages)
 # before any other date can compete for the shared hourly Beta budget.
 # Keep the first four independent public jobs running concurrently.
 # No extra requests, new workers, or changes to provider limits.
 current=[j for j in jobs if j[0]=='beta' and j[4]==today]
 if not current:
  yield from pool.map(fetch,jobs);return
 rest=[j for j in jobs if not (j[0]=='beta' and j[4]==today)]
 early=[j for j in rest if j[0]!='beta'][:max(0,8-len(current))]
 remaining=list(rest)
 for job in early:remaining.remove(job)
 wave=[pool.submit(fetch,j) for j in current]
 independent=[pool.submit(fetch,j) for j in early]
 for future in wave:yield future.result()
 # Submit the original remaining work as soon as all current boards
 # finish, even if an independent early job is still running.
 later=pool.map(fetch,remaining)
 for future in independent:yield future.result()
 yield from later

def refresh(center=None,back=3,ahead=7,seconds=150):
 now=dt.datetime.now(TZ);today=dt.date.fromisoformat(center) if center else now.date();checked=now.isoformat();deadline=time.monotonic()+seconds;days=[today+dt.timedelta(days=i) for i in range(-back,ahead+1)];context_state=CONTEXT['read_state']();state=read(OUT/'index.json') if (OUT/'index.json').exists() else {'sports':{}};jobs=[];results={k:[] for k in FEEDS};reports={k:[] for k in FEEDS}
 # Interleave providers and dates, giving today's/tomorrow's coverage first priority.
 source_days=[days[0]-dt.timedelta(days=1),*days];source_days.sort(key=lambda d:(abs((d-today).days),d))
 # Give each sport's first current-day Betapilive board a worker before
 # other dates and pagination compete for the shared 8-request/hour budget.
 # No change to the provider's quota, cache, or Retry-After policy.
 for sport in FEEDS:jobs.append(('beta',sport,None,None,today))
 for sport in FEEDS:jobs.append(('ai',sport,None,None,None))
 for day in source_days:
  for sport,feeds in FEEDS.items():
   if day!=today:jobs.append(('beta',sport,None,None,day))
   jobs.append(('scores24',sport,None,None,day))
   for feed,label in feeds:jobs.append(('espn',sport,feed,label,day))
 football_demand={};football_missing_boards={}
 try:
  football_mapping=read(ROOT/'data/moviodds-mapping/football.json')
  football_demand=football_upcoming_demand(football_mapping,today,now)
  football_missing_boards=football_missing_board_demand(football_mapping,read(ROOT/'dist/odds-history/free-quota-plan.json'),today,now,OUT/'football')
 except (OSError,ValueError,TypeError,AttributeError):pass
 jobs,football_sample_day=football_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('football',{}).get('upcomingEspnObservations'),football_demand,football_missing_boards)
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'),extended=True)
 # Reuse only the prior exact-sport/date board report as an ordering
 # hint; it does not authorize new calls or certify current page contents.
 beta_prior={}
 previous_bad=state['sports'].get('badminton',{})
 ai_cooldown=badminton_public_cooldown(previous_bad.get('publicAiScoreCooldown'),now)
 jobs,badminton_fallback=badminton_fallback_order(jobs,today,now,ai_cooldown,previous_bad.get('sourceObservationHistory'))
 for date,hint in badminton_beta_page_history(previous_bad.get('betaPageHistory'),previous_bad.get('sources',[]),today,state.get('updatedAt') or checked).items():
  beta_prior[('badminton',date)]=hint
 volleyball_old=state['sports'].get('volleyball',{})
 volleyball_beta_prior=volleyball_page_hints(volleyball_old.get('betaPaginationHints'),volleyball_old.get('sources',[]),today,now)
 for date,hint in volleyball_beta_prior.items():beta_prior[('volleyball',date)]=hint
 basketball_old=state['sports'].get('basketball',{})
 basketball_beta_prior=basketball_page_demand(basketball_old.get('betaPaginationHints'),basketball_old.get('sources',[]),today,now)
 jobs=basketball_beta_history_priority(jobs,today,OUT/'basketball',now,basketball_beta_prior)
 for date,hint in basketball_beta_prior.items():beta_prior[('basketball',date)]=hint
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':
    if sport=='badminton' and ai_cooldown:
     return sport,[],{'provider':'AiScore','date':None,'status':'deferred','scope':'board','matches':0,'error':'Access denied cooldown; retry after '+ai_cooldown['retryAt'],'cooldownReason':ai_cooldown['reason']}
    rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':
    if sport in ('volleyball','badminton','basketball'):rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline,previous=beta_prior.get((sport,day.isoformat())))
    else:rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url=espn_scoreboard_url(feed,day);doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):
     rows,rejected=ncaa_scoreboard_rows(doc,feed,label,checked)
    else:
     rows=[];rejected=[]
     for event in events:
      try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
      except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
    if feed in ('basketball/mens-college-basketball','basketball/womens-college-basketball'):
     report['requestedGroup']=50
     report['coverageScope']='NCAA Division I requested; not all divisions or guaranteed complete'
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'feed':feed,'status':badminton_public_failure_status(e) if sport=='badminton' else 'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 # Read only the existing in-window archive, not a new source. A historical
 # gap can borrow the rotating third date slot on every third hour.
 retained_games={}
 if offset%3==0:
  for n in far:
   if n>=0:continue
   day=(today+dt.timedelta(days=n)).isoformat()
   try:
    p=OUT/'badminton'/(day+'.json.gz')
    if p.exists():
     doc=read(p)
     if doc.get('sport')=='badminton' and doc.get('date')==day:retained_games[day]=doc.get('matches',[])
   except (OSError,ValueError,TypeError,AttributeError,KeyError):pass
 history_priority=SPORTSAPI['historical_game_priority'](list(retained_games),retained_games,offset,today.isoformat())
 rotation=(offset-offset//3-1) if offset%3 else offset//3
 third=history_priority or ((today+dt.timedelta(days=far[rotation%len(far)])).isoformat() if far else None)
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1) if today+dt.timedelta(days=n) in days]
 if third:optional_days.append(third)
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline,priority_date=history_priority)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(current_beta_wave(jobs,today,fetch,pool),1):
    results[sport].extend(rows);reports[sport].append(report)
    if i%40==0:print('Sports source checks',i,'/',len(jobs),flush=True)
  for provider,job in [('SportsAPI',sa_job),('Badminton API',ba_job)]:
   try:
    rows,checks=job.result()
    results['badminton'].extend(rows)
    reports['badminton'].extend(checks if isinstance(checks,list) else [checks])
   except Exception as exc:
    reports['badminton'].append({'provider':provider,'date':None,'status':'failed','matches':0,'error':type(exc).__name__})
 # Authorized export is optional. It never marks an unavailable feed as successful.
 bwf,bwf_report=BWF_IMPORT['load'](ROOT/'data/badminton-order-of-play.json',now)
 # Do not reinsert a rescheduled source ID on another day without reconciling
 # the existing archive. Surface the conflict instead of duplicating it.
 # Only badminton can publish the additional sampled date, and only if
 # its public board actually returned a usable response. Rows crossing
 # Bangkok midnight can also be retained within the seven-day horizon.
 badminton_days=badminton_write_days(days,today,badminton_sample_day,reports['badminton'],results['badminton'])
 existing_dates={}
 bwf_days=BWF_IMPORT['import_days'](set(days)|badminton_days,today,bwf)
 # Scan the bounded archive window, including aliases on canonical rows.
 # No additional network requests or changes to the shared board schedule.
 if bwf:
  scan_days=bwf_days|{today+dt.timedelta(days=n) for n in range(-7,BWF_IMPORT['FUTURE_HORIZON_DAYS']+1)}
  try:
   for day in sorted(scan_days):
    p=OUT/'badminton'/(day.isoformat()+'.json.gz')
    if p.exists():BWF_IMPORT['archive_dates'](read(p),day.isoformat(),existing_dates)
  except (OSError,ValueError,TypeError,KeyError,AttributeError):
   bwf_report.update(status='partial',archiveScopeDeferred=len(bwf))
   bwf_report.setdefault('rejected',[]).append({'error':'Archive scope unavailable; official import deferred'})
   bwf=[]
 bwf,bwf_report=BWF_IMPORT['scope_rows'](bwf,{d.isoformat() for d in bwf_days},existing_dates,bwf_report)
 bwf_report['parsedMatches']+=bwf_report.get('archiveScopeDeferred',0)
 bwf_report['authorizedFutureHorizonDays']=BWF_IMPORT['FUTURE_HORIZON_DAYS']
 for row in bwf:
  results['badminton'].append(row)
  badminton_days.add(dt.date.fromisoformat(row['date']))
 reports['badminton'].append(bwf_report)
 # Preserve exact far-date ESPN observations without touching other sports.
 try:cev_finals=read(ROOT/'data/volleyball-cev-official-rounds-20261202.json')
 except (OSError,ValueError):cev_finals={}
 football_prior_dates={}
 for offset in range(-7,121):
  date=(today+dt.timedelta(days=offset)).isoformat();p=OUT/'football'/(date+'.json.gz')
  if p.exists():
   for r in read(p).get('matches',[]):
    if r.get('provider')=='ESPN':football_prior_dates.setdefault(r['id'],set()).add(date)
 results['football'],football_extra=football_future_rows(results['football'],days,today,football_prior_dates)
 # Optional providers have already completed in their independent workers.
 try:badminton_calendar=read(BADMINTONAPI['CALENDAR'])
 except (OSError,ValueError):badminton_calendar={}
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else sorted(set(days)|football_extra) if sport=='football' else days:
   path=OUT/sport/(day.isoformat()+'.json.gz');previous=read(path) if path.exists() else {'matches':[]};matches={m['id']:m for m in previous['matches']}
   for row in results[sport]:
    if row['date']!=day.isoformat():continue
    prior=matches.get(row['id'])
    if sport=='badminton' and prior:
     disputed=badminton_retain_final(prior,row)
     if disputed is not None:
      matches[row['id']]=disputed
      continue
    if prior and row.get('provider')=='BWF import' and BWF_IMPORT['stamp'](prior['checkedAt'])>=BWF_IMPORT['stamp'](row['checkedAt']):continue
    if sport=='basketball' and prior and BASKETBALL_FILL['stale_same_source_observation'](prior,row):continue
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      if sport=='badminton' and field=='alsoReportedBy':row[field]=badminton_archive_links(row,prior)
      else:row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and (proof.get('provider')=='API-Basketball' or (field=='halfScores' and proof.get('basis')=='explicit_numbered_regulation_and_final')):continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider') in ('VolleyballAPI','CEV','Lega Pallavolo Serie A','Turkish Volleyball Federation','Czech Volleyball Federation'):continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider') in ('VolleyballAPI','CEV','Lega Pallavolo Serie A','Turkish Volleyball Federation','Czech Volleyball Federation'):continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
      VOLLEYBALL_RETAIN['retain_native_sets'](row,prior)
     if (sport not in ('basketball','badminton','volleyball') and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   if sport=='basketball':
    for fixture in clean:BASKETBALL_FILL['espn_regulation_halves'](fixture)
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='basketball':
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=basketball_day_health(day.isoformat(),reports[sport],results[sport])
   if sport=='badminton':
    doc['categoryRecovery']=badminton_category_recovery(clean,dt.datetime.now(dt.timezone.utc))
    doc['tournamentCalendarCoverage']=BADMINTONAPI['enrich_fixture_calendar'](clean,badminton_calendar,dt.datetime.now(dt.timezone.utc))
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['initialAliasReview']=badminton_initial_review(clean)
    doc['doublesOrderReview']=badminton_doubles_order_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='volleyball':
    doc['volleyballCevFinalRecovery']=VOLLEYBALL_RETAIN['apply_cev_finals'](clean,cev_finals,day.isoformat(),now)
    doc['volleyballCvfMetadataRecovery']=VOLLEYBALL_RETAIN['apply_cvf_metadata'](clean,day.isoformat(),now)
   if sport=='football' and day in football_extra:
    doc['connectionStatus']='partial'
    doc['coverage']='ESPN observed upcoming fixtures only; other providers not checked for this date'
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':
    available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
    available[day.isoformat()]['initialAliasReviewPairs']=doc['initialAliasReview']['uniqueReviewPairs']
    available[day.isoformat()]['doublesOrderReviewPairs']=doc['doublesOrderReview']['uniqueReviewPairs']
    available[day.isoformat()]['tournamentCalendarCoverage']=doc['tournamentCalendarCoverage']
    available[day.isoformat()]['categoryRecovery']=doc['categoryRecovery']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='football':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   if today in days:state['sports'][sport]['coverage']=read(OUT/'football'/(today.isoformat()+'.json.gz')).get('coverage',doc['coverage'])
   state['sports'][sport]['upcomingEspnObservations']=football_upcoming_observations(old.get('upcomingEspnObservations'),reports[sport],today,checked)
   if football_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':football_sample_day.isoformat(),'horizonDays':120,'policy':'one_existing_espn_scoreboard_slot','missingBoardDemand':football_missing_boards.get(football_sample_day,0),'unresolvedSourceDemand':football_demand.get(football_sample_day,0)}
  if sport=='volleyball':
   state['sports'][sport]['betaPaginationHints']=volleyball_page_hints(volleyball_beta_prior,reports[sport],today,dt.datetime.now(TZ))
  if sport=='basketball':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['betaPaginationHints']=basketball_page_demand(basketball_beta_prior,reports[sport],today,dt.datetime.now(TZ))
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['historicalGameRecoveryPriority']={'date':history_priority,'policy':'one_existing_optional_board_slot_every_third_hour','attemptedAt':checked,'boardStatus':next((r.get('status') for r in reports[sport] if history_priority and r.get('provider')=='SportsAPI' and r.get('date')==history_priority),'not_checked')}
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
   state['sports'][sport]['sourceObservationHistory']=badminton_source_history(old.get('sourceObservationHistory'),reports[sport],today,checked)
   state['sports'][sport]['publicAiScoreCooldown']=badminton_public_cooldown_update(old.get('publicAiScoreCooldown'),reports[sport],now)
   state['sports'][sport]['publicFallbackPriority']={**badminton_fallback,'checkedAt':checked}
   prior_hints=badminton_beta_page_history(old.get('betaPageHistory'),old.get('sources',[]),today,state.get('updatedAt') or checked)
   state['sports'][sport]['betaPageHistory']=badminton_beta_page_history(prior_hints,reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':14,'nearHorizonDays':7,'minimumDistantAttemptIntervalHours':6,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
