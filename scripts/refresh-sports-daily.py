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
 return {**details,'id':'espn-'+sport+'-'+event['id'],'date':start.date().isoformat(),'time':start.strftime('%H:%M') if competition.get('timeValid',True) else None,'start':stamp,'a':home['team']['displayName'],'b':away['team']['displayName'],'aId':home['id'],'bId':away['id'],'competition':league,'countryBasis':'venue','country':competition.get('venue',{}).get('address',{}).get('country') or event.get('venue',{}).get('address',{}).get('country') or '', 'gender':'women' if re.search(r'women|NCAAW|หญิง|Liga F|Vrouwen|Première Ligue',league,re.I) else 'men' if re.search(r"men['’]s|NCAAM|ชาย|National Basketball Association",league,re.I) else '', 'status':status,'statusDetail':competition.get('status',{}).get('type',{}).get('detail',''),'score':scores,'winner':winner,'periodScores':[[p.get('displayValue',p.get('value')) for p in team.get('linescores',[])] for team in (home,away)],'prices':[None,None],'source':next((l['href'] for l in event.get('links',[]) if l.get('href','').startswith('https://www.espn.com/')),'https://www.espn.com/'),'provider':'ESPN','checkedAt':checked,'sourceContexts':contexts,'priceQuotes':CONTEXT['espn_quotes'](competition,source,checked,sport)}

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
  if not proofs or field not in proofs:return dict(evidence)
  proof=proofs[field]
  if not isinstance(proof,dict) or not all(isinstance(proof.get(k),str) and proof[k].strip() for k in ('provider','source','checkedAt')) or not valid_stamp(proof['checkedAt']):return None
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
 # A comma explicitly denotes surname, given names. Do not infer missing
 # initials, reorder unmarked names or split a doubles label.
 if not isinstance(value,str):return ''
 v=value.strip()
 if v.count(',')==1 and '/' not in v and '+' not in v and '&' not in v:
  surname,given=(x.strip() for x in v.split(','))
  if surname and given and all(len(x.rstrip('.'))>1 for x in given.split()):
   v=given+' '+surname
 return identity(v)
def badminton_competition_key(value):
 # Only remove a trailing, explicit discipline/category label. Keep
 # tournament edition, geography, year and all other title words.
 if not isinstance(value,str):return ''
 v=re.sub(r'(?:[,.]\s*|\s+)(?:(?:men|women|mixed)(?:\s+|$))?(?:singles|doubles)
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
  v=str(r.get('competition') or '').strip().lower()
  title=re.search(r'(?:[,.]\s*|\s+)(?:(men|women|mixed)\s+)?(singles|doubles)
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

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
  name_key=badminton_name_key if badminton else identity
  key=(m['date'],m.get('time'),*sorted([name_key(m['a']),name_key(m['b'])]))
  choices=seen.setdefault(key,[])
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
   if old is not None:
    # A match must be unique in both providers' original input, not just
    # whichever candidates happen to have been processed so far.
    if any(r['id'] not in (old['id'],m['id']) and r.get('provider') in (old['provider'],m['provider']) and badminton_exact_association(r,m) for r in rows):old=None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if name_key(m['a'])==name_key(old['b']) and name_key(m['b'])==name_key(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   if badminton:proofs[(m['provider'],m['source'])].update(sourceMatchId=m['id'],teamIds=[m.get('aId'),m.get('bId')],associationBasis='exact_kickoff_and_explicit_name_format')
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,'',value.strip(),flags=re.I)
 v=re.sub(r'[,.]\s*mixed
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(identity(r.get(k) or '') for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not identity(a.get('competition') or '') or identity(a.get('competition') or '')!=identity(b.get('competition') or ''):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 return not any(category(a.get(k)) and category(b.get(k)) and category(a.get(k))!=category(b.get(k)) for k in ('gender','discipline'))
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,'',v,flags=re.I)
 return identity(v)
def badminton_exact_association(a,b):
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(identity(r.get(k) or '') for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not identity(a.get('competition') or '') or identity(a.get('competition') or '')!=identity(b.get('competition') or ''):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 return not any(category(a.get(k)) and category(b.get(k)) and category(a.get(k))!=category(b.get(k)) for k in ('gender','discipline'))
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,v)
  explicit={'gender':title[1] if title else 'mixed' if re.search(r'[,.]\s*mixed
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,'',value.strip(),flags=re.I)
 v=re.sub(r'[,.]\s*mixed
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(identity(r.get(k) or '') for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not identity(a.get('competition') or '') or identity(a.get('competition') or '')!=identity(b.get('competition') or ''):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 return not any(category(a.get(k)) and category(b.get(k)) and category(a.get(k))!=category(b.get(k)) for k in ('gender','discipline'))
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,'',v,flags=re.I)
 return identity(v)
def badminton_exact_association(a,b):
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(identity(r.get(k) or '') for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not identity(a.get('competition') or '') or identity(a.get('competition') or '')!=identity(b.get('competition') or ''):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 return not any(category(a.get(k)) and category(b.get(k)) and category(a.get(k))!=category(b.get(k)) for k in ('gender','discipline'))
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,v) else None,'discipline':title[2] if title else None}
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,'',value.strip(),flags=re.I)
 v=re.sub(r'[,.]\s*mixed
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(identity(r.get(k) or '') for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not identity(a.get('competition') or '') or identity(a.get('competition') or '')!=identity(b.get('competition') or ''):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 return not any(category(a.get(k)) and category(b.get(k)) and category(a.get(k))!=category(b.get(k)) for k in ('gender','discipline'))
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
,'',v,flags=re.I)
 return identity(v)
def badminton_exact_association(a,b):
 # Names, complete kickoff, competition and known category must agree.
 # No fuzzy matching or name-only binding. Unknown fields may be filled.
 if a.get('date')!=b.get('date') or not a.get('start') or not b.get('start'):return False
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (a,b)]
  if x.tzinfo is None or y.tzinfo is None or x!=y:return False
 except (ValueError,TypeError,AttributeError):return False
 names=lambda r:sorted(identity(r.get(k) or '') for k in ('a','b'))
 if names(a)!=names(b) or not all(names(a)) or len(set(names(a)))!=2:return False
 if not identity(a.get('competition') or '') or identity(a.get('competition') or '')!=identity(b.get('competition') or ''):return False
 def category(v):
  return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') else None
 return not any(category(a.get(k)) and category(b.get(k)) and category(a.get(k))!=category(b.get(k)) for k in ('gender','discipline'))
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
   if not any(p.get('provider')==s.get('provider') and p.get('source')==s.get('source') for p in r.get('alsoReportedBy',[]) if isinstance(p,dict)):return False
 return True

def badminton_duplicate_review(rows):
 # Review possible duplicates without fuzzy player aliases or changing IDs.
 # Same exact names + close kickoff is a review signal, never merge evidence.
 buckets=collections.defaultdict(list)
 for r in rows:
  names=sorted(identity(r.get(k) or '') for k in ('a','b'))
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
    if len(examples)<50:examples.append({'matchIds':sorted([a['id'],b['id']]),'kickoffDifferenceSeconds':int(abs((x-y).total_seconds())),'sameCompetition':identity(a.get('competition') or '')==identity(b.get('competition') or ''),'reason':'ambiguous_or_unmerged_exact' if badminton_exact_association(a,b) else 'competition_or_kickoff_mismatch'})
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
  key=(m['date'],m.get('time'),*sorted([identity(m['a']),identity(m['b'])]))
  choices=seen.setdefault(key,[])
  badminton='-badminton-' in m['id']
  if badminton:
   candidates=[x for x in choices if badminton_can_merge(x,m)]
   old=candidates[0] if len(candidates)==1 else None
  elif '-football-' in m['id'] and ('time' in m.get('fieldEvidence',{}) or any('time' in x.get('fieldEvidence',{}) for x in choices)):
   candidates=[x for x in choices if x['provider']!=m['provider'] and FOOTBALL_FILL['key'](m) is not None and FOOTBALL_FILL['key'](m)==FOOTBALL_FILL['key'](x) and FOOTBALL_FILL['compatible'](m,x)]
   old=candidates[0] if len(candidates)==1 else None
  else:
   old=next((x for x in choices if x['provider']!=m['provider'] and not (x.get('gender') and m.get('gender') and x['gender']!=m['gender'])),None)
  if old:
   if identity(m['a'])==identity(old['b']) and identity(m['b'])==identity(old['a']):
    m={**m,'a':old['a'],'b':old['b'],'aId':m.get('bId'),'bId':m.get('aId'),'score':m['score'][::-1],'periodScores':m.get('periodScores',[[],[]])[::-1],'prices':m.get('prices',[None,None])[::-1],'winner':3-m['winner'] if m.get('winner') in (1,2) else m.get('winner')}
    for ctx in m.get('sourceContexts',[]):ctx['teamIds']=ctx['teamIds'][::-1]
    for quote in m.get('priceQuotes',[]):
     CONTEXT['reverse_quote'](quote)
    if m.get('standings'):m['standings']=m['standings'][::-1]
   if badminton and badminton_exact_association(old,m) and sum(x['provider']!=m['provider'] and badminton_exact_association(x,m) for x in choices)==1:
    badminton_field_fill(old,m);badminton_field_fill(m,old)
   if '-basketball-' in m['id'] and BASKETBALL_FILL['exact'](old,m) and sum(x['provider']!=m['provider'] and BASKETBALL_FILL['exact'](x,m) for x in choices)==1:
    BASKETBALL_FILL['fill'](old,m);BASKETBALL_FILL['fill'](m,old)
   contexts=old.get('sourceContexts',[])+m.get('sourceContexts',[]);quotes=old.get('priceQuotes',[])+m.get('priceQuotes',[]);ranks=old.get('standings') or [None,None]
   proofs={(p['provider'],p['source']):p for p in old.get('alsoReportedBy',[])};proofs[(m['provider'],m['source'])]={'provider':m['provider'],'source':m['source'],'checkedAt':m['checkedAt']}
   conflict=old['status']=='completed' and m['status']=='completed' and old['score']!=m['score']
   if conflict:old.setdefault('sourceConflicts',[]).append({'provider':m['provider'],'score':m['score'],'source':m['source']});old['winner']=None
   elif m['status']=='completed' and old['status'] not in ['completed','cancelled']:
    proofs[(old['provider'],old['source'])]={'provider':old['provider'],'source':old['source'],'checkedAt':old['checkedAt']};old.clear();old.update(m)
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
   old['sourceContexts']=list({(c.get('provider'),c.get('providerMatchId'),c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values()) if badminton else list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in contexts}.values());old['priceQuotes']=[q for q in quotes if not q.get('rowBinding') or q['rowBinding']=={k:old.get(k) for k in ('id','aId','bId','start')}] if badminton else quotes;old['standings']=[a or b or c for a,b,c in zip(old.get('standings') or [None,None],ranks,m.get('standings') or [None,None])]
   old['alsoReportedBy']=[p for p in proofs.values() if p['source']!=old['source']];continue
  choices.append(m);result.append(m)
 for row in result:
  if '-football-' in row['id']:FOOTBALL_FILL['clean_evidence'](row)
  if row.get('sourceConflicts'):row['winner']=None
  CONTEXT['select_price'](row)
 return sorted(result,key=lambda m:(m['time'] or '99:99',m['id']))

def badminton_day_health(day,reports,rows):
 # A successful board for another day or a detail request is not proof
 # of today's schedule. Date-less sources qualify only with rows on this day.
 observed={r.get('provider') for r in rows if r.get('date')==day}
 relevant=[r for r in reports if r.get('date') in (None,day) and r.get('scope') not in ('season_calendar','reference_catalog','player_search')]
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
  if today<=d<=today+dt.timedelta(days=7):result.add(d)
 return result
def badminton_board_observations(previous,reports,today,checked):
 # Keep a bounded per-date observation ledger, distinct from the daily
 # archive write time. A skipped or failed board is not a fresh success.
 dates={(today+dt.timedelta(days=n)).isoformat() for n in range(8)}
 old=previous if isinstance(previous,dict) else {}
 result={d:copy.deepcopy(v) for d,v in old.items() if d in dates and isinstance(v,dict)}
 for report in reports:
  day=report.get('date')
  if report.get('provider')!='Scores24' or day not in dates:continue
  entry=result.setdefault(day,{})
  status=report.get('status')
  entry.update(attemptedAt=checked,status=status)
  if status in ('ok','partial'):
   entry['lastUsableAt']=checked
   entry['lastUsableStatus']=status
   entry['lastUsableRows']=report.get('matches')
  # Do not convert a failed attempt or an empty page into worldwide coverage.
 return dict(sorted(result.items()))
def badminton_upcoming_jobs(jobs,today,ahead,now,observations=None):
 # Hourly collection normally ends at D+2. Reuse that one badminton
 # public-board slot to sample D+2..D+7, keeping D0/D+1 and history.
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
 replacement=(*original[:4],selected)
 output=list(jobs);output.remove(original)
 # Put the rotating board immediately after the current badminton board,
 # before later dates exhaust the common time budget. Other jobs keep order.
 anchor=('scores24','badminton',None,None,today)
 pos=output.index(anchor)+1 if anchor in output else min(len(output),jobs.index(original))
 output.insert(pos,replacement)
 return output,selected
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
 jobs,badminton_sample_day=badminton_upcoming_jobs(jobs,today,ahead,now,state['sports'].get('badminton',{}).get('upcomingBoardObservations'))
 def fetch(job):
  provider,sport,feed,label,day=job;url=None
  try:
   if time.monotonic()>deadline:raise TimeoutError('Deferred to next hourly update: time budget reached')
   if provider=='ai':rows,report=EXPANDED['aiscore_fetch'](sport)
   elif provider=='beta':rows,report=EXPANDED['beta_fetch'](sport,day.isoformat(),deadline)
   elif provider=='scores24':rows,report=SCORES['fetch'](sport,day.isoformat(),checked)
   else:
    url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+day.strftime('%Y%m%d')+'&limit=1000';doc=get(url);events=doc.get('events')
    if not isinstance(events,list):raise ValueError('Invalid ESPN events')
    rows=[];rejected=[]
    for event in events:
     try:rows.append(normalize(event,sport,(doc.get('leagues') or [{}])[0].get('name') or label,checked,feed,(doc.get('leagues') or [{}])[0]))
     except (KeyError,TypeError,ValueError,IndexError)as e:rejected.append({'id':str(event.get('id','')),'error':str(e)})
    report={'provider':'ESPN','feed':feed,'date':day.isoformat(),'status':'partial'if rejected else 'ok','events':len(events),'accepted':len(rows),'rejected':rejected,'source':url}
   return sport,rows,report
  except Exception as e:return sport,[],{'provider':{'ai':'AiScore','beta':'Betapilive','scores24':'Scores24','espn':'ESPN'}[provider],'date':day.isoformat() if day else None,'status':'failed','error':str(e),'source':url}
 # Reserve independent workers for optional badminton providers. They have
 # their own bounded requests and share the existing overall refresh deadline.
 # This prevents the last public board task from starving their entire window.
 # Always keep today and tomorrow, then rotate other in-window dates.
 offset=int(now.timestamp()//3600)
 far=[n for n in (-1,-2,-3,2,3,4,5,6,7) if today+dt.timedelta(days=n) in days]
 optional_days=[(today+dt.timedelta(days=n)).isoformat() for n in (0,1,*([far[offset%len(far)]] if far else [])) if today+dt.timedelta(days=n) in days]
 # Use already retained public singles fixtures to seed one free player lookup
 # only when the calendar and reference catalogs have no due request.
 prior_names=[]
 try:
  prior_file=OUT/'badminton'/(today.isoformat()+'.json.gz')
  if prior_file.exists():prior_names=BADMINTONAPI['search_names'](read(prior_file).get('matches',[]))
 except (OSError,ValueError,TypeError,AttributeError):pass
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as optional:
  sa_job=optional.submit(SPORTSAPI['collect'],optional_days,deadline=deadline)
  ba_job=optional.submit(BADMINTONAPI['collect_free'],dt.datetime.now(TZ),{day.isoformat() for day in days},player_names=prior_names)
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for i,(sport,rows,report) in enumerate(pool.map(fetch,jobs),1):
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
 for day in sorted(set(days)|badminton_days):
  p=OUT/'badminton'/(day.isoformat()+'.json.gz')
  if p.exists():
   for row in read(p)['matches']:
    if row.get('provider')=='BWF import':existing_dates.setdefault(row['id'],set()).add(row['date'])
 for row in bwf:
  if row['id'] in existing_dates and existing_dates[row['id']]!={row['date']}:
   bwf_report.setdefault('rejected',[]).append({'matchId':row['id'],'error':'Rescheduled source ID requires archive reconciliation'})
   bwf_report['status']='partial'
  else:
   results['badminton'].append(row)
   if row.get('date') in {d.isoformat() for d in days}:badminton_days.add(dt.date.fromisoformat(row['date']))
 bwf_report['matches']=sum(r.get('provider')=='BWF import' for r in results['badminton'])
 reports['badminton'].append(bwf_report)
 # Optional providers have already completed in their independent workers.
 for sport in FEEDS:
  old=state['sports'].get(sport,{});available=dict(old.get('dates',{}));errors=[x for x in reports[sport] if x['status'] in ['failed','partial']]
  for day in sorted(badminton_days) if sport=='badminton' else days:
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
    if prior and prior['status']=='completed' and row['status'] in ('scheduled','unconfirmed','live'):continue
    if prior and all(prior.get(k)==row.get(k)for k in ['start','a','b','aId','bId']) and (sport!='badminton' or badminton_prior_compatible(row,prior)):
     for field in ['sourceContexts','priceQuotes','alsoReportedBy']:
      row[field]=prior.get(field,[])+row.get(field,[])
     if prior.get('standings'):row['standings']=prior['standings']
     if sport=='football':
      FOOTBALL_FILL['fill_prior'](row,prior)
     if sport=='basketball':
      BASKETBALL_FILL['fill'](row,prior)
      for field,proof in prior.get('fieldEvidence',{}).items():
       # API evidence must pass the strict fill path; never reattach rejected
       # evidence to a newly observed value just because it happens to agree.
       if isinstance(proof,dict) and proof.get('provider')=='API-Basketball':continue
       if row.get(field)==prior.get(field):row.setdefault('fieldEvidence',{})[field]=proof
     if sport=='badminton':
      badminton_field_fill(row,prior)
      # The strict recovery path above carries original evidence when filling
      # a gap; never overwrite current evidence with a previous observation.
     if sport=='volleyball':VOLLEYBALL_RETAIN['retain_metadata'](row,prior)
     for field in ('round','country','gender','discipline'):
      if sport=='badminton':continue
      if sport=='volleyball' and field!='country' and isinstance(prior.get('fieldEvidence'),dict) and isinstance(prior['fieldEvidence'].get(field),dict) and prior['fieldEvidence'][field].get('provider')=='VolleyballAPI':continue
      if sport=='basketball' and isinstance(prior.get('fieldEvidence',{}).get(field),dict) and prior['fieldEvidence'][field].get('provider')=='API-Basketball':continue
      if not row.get(field) and prior.get(field):row[field]=prior[field]
     if sport=='volleyball':
      old_proofs=prior.get('fieldEvidence')
      old_proofs=old_proofs if isinstance(old_proofs,dict) else {}
      pool_proof=old_proofs.get('pool')
      if not row.get('pool') and prior.get('pool') and not (isinstance(pool_proof,dict) and pool_proof.get('provider')=='VolleyballAPI'):row['pool']=prior['pool']
      for field,proof in old_proofs.items():
       if isinstance(proof,dict) and proof.get('provider')=='VolleyballAPI':continue
       if field in ('gender','discipline','round','pool') and row.get(field) and row.get(field)==prior.get(field) and isinstance(row.get('fieldEvidence',{}),dict):row.setdefault('fieldEvidence',{}).setdefault(field,proof)
      VOLLEYBALL_RETAIN['retain'](row,prior)
     if (sport not in ('basketball','badminton') and not (sport=='volleyball' and prior.get('volleyballResultRecovery')) and row['status']=='completed' and prior['status']=='completed' and row['score']==prior['score']
         and not any(row.get('periodScores') or []) and any(prior.get('periodScores') or [])):
      row['periodScores']=prior['periodScores']
    matches[row['id']]=row
   clean=[CONTEXT['apply'](r,context_state,sport) for r in deduplicate(list(matches.values()))]
   doc={'sport':sport,'date':day.isoformat(),'attemptedAt':checked,'matches':clean,'errors':errors,'coverage':'ESPN + Scores24 + AiScore + Betapilive'+('  + BWF import / SportsAPI (เมื่อได้รับอนุญาต)' if sport=='badminton' else '')+' · รวมทุกหน้าที่ดึงได้จากแต่ละแหล่ง ไม่รับรองว่าครบทุกลีกทั่วโลก','connectionStatus':'partial' if errors else 'ok','providerCounts':{p:sum(m['provider']==p for m in clean) for p in (['ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API'] if sport=='badminton' else ['ESPN','Scores24','AiScore','Betapilive'])}}
   if not any(r['status'] in ('ok','partial') and (r['provider']!='BWF import' or any(m.get('provider')=='BWF import' and m['date']==day.isoformat() for m in bwf)) and (r['provider']!='SportsAPI' or r.get('date')==day.isoformat() and r.get('scope')!='exact_fixture_detail') and (r['provider']!='Badminton API' or any(m.get('provider')=='Badminton API' and m['date']==day.isoformat() for m in results[sport])) for r in reports[sport]):doc['connectionStatus']='unavailable'
   if sport=='badminton':
    doc['duplicateReview']=badminton_duplicate_review(clean)
    doc['connectionStatus'],doc['errors'],doc['sourceHealth']=badminton_day_health(day.isoformat(),reports[sport],results[sport]);doc['orderOfPlayImport']={k:v for k,v in bwf_report.items() if k!='rejected'}
   if sport=='football':doc['recoveredFieldEvidenceCounts']={k:sum(k in r.get('fieldEvidence',{}) and bool(r.get(k)) and not r.get('sourceConflicts') for r in clean) for k in FOOTBALL_FILL['FIELDS']}
   save(path,doc);available[day.isoformat()]={'matches':len(doc['matches']),'checkedAt':checked,'connectionStatus':doc['connectionStatus']}
   if sport=='badminton':available[day.isoformat()]['duplicateReviewPairs']=doc['duplicateReview']['candidatePairs']
  state['sports'][sport]={'dates':available,'coverage':doc['coverage'],'connectionStatus':doc['connectionStatus'],'sources':reports[sport],'lastAttemptAt':checked}
  if sport=='badminton':
   state['sports'][sport]['connectionStatus']=available.get(today.isoformat(),{}).get('connectionStatus','unavailable')
   state['sports'][sport]['upcomingBoardObservations']=badminton_board_observations(old.get('upcomingBoardObservations'),reports[sport],today,checked)
  if sport=='badminton' and badminton_sample_day is not None:state['sports'][sport]['rotatingUpcomingBoard']={'date':badminton_sample_day.isoformat(),'horizonDays':7,'status':next((r.get('status') for r in reports[sport] if r.get('provider')=='Scores24' and r.get('date')==badminton_sample_day.isoformat()),'deferred'),'policy':'one_existing_public_board_slot'}
 state.update(updatedAt=checked,timezone='Asia/Bangkok');save(OUT/'index.json',state);print(json.dumps({s:{'matches':len({m['id'] for m in rows}),'errors':len([r for r in reports[s] if r['status']=='failed'])} for s,rows in results.items()}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--date');p.add_argument('--back',type=int,default=3);p.add_argument('--ahead',type=int,default=7);p.add_argument('--seconds',type=int,default=150);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.date,a.back,a.ahead,a.seconds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
