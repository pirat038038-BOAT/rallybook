"""Public HTML sports lists: parse serialized data, never run source scripts."""
import concurrent.futures,datetime as dt,gzip,hashlib,json,math,pathlib,re,runpy,threading,time,urllib.request,urllib.error,urllib.parse,email.utils
from lxml import html
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];N=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'));TZ=ZoneInfo('Asia/Bangkok');AI='https://www.aiscore.com';BETA='https://stats.betapilive.com';SPORT_IDS={'football':1,'basketball':3,'volleyball':6,'badminton':16};AI_IDS={'football':1,'basketball':2,'volleyball':10,'badminton':24};HTTP_LIMIT=threading.BoundedSemaphore(8);CACHE=pathlib.Path('/tmp/rally-expanded-sports');CACHE.mkdir(exist_ok=True)
SOURCE_STATE=ROOT/'data/sports-source-backoff.json';SOURCE_LOCK=threading.Lock();BETA_WIRE_LOCK=threading.Lock();SOURCE_ERRORS={}
def source_state():return json.loads(SOURCE_STATE.read_text()) if SOURCE_STATE.exists() else {}
def save_source_state(state):
 temp=SOURCE_STATE.with_suffix('.tmp');temp.write_text(json.dumps(state,separators=(',',':')));temp.replace(SOURCE_STATE)
def public_retry_deadline(raw,now,previous=0):
 # A missing, malformed, non-finite or expired Retry-After is not
 # permission to resume. Preserve the longest valid concurrent pause.
 until=now+3600
 if isinstance(raw,str) and raw.strip():
  try:
   candidate=now+float(raw)
   if math.isfinite(candidate) and candidate>now:until=candidate
  except (ValueError,OverflowError):
   try:
    stamp=email.utils.parsedate_to_datetime(raw)
    if stamp.tzinfo is not None:
     candidate=stamp.timestamp()
     if math.isfinite(candidate) and candidate>now:until=candidate
   except (ValueError,TypeError,OverflowError,OSError):pass
 if type(previous) in (int,float) and math.isfinite(previous):until=max(until,previous)
 return until

def request(url):
 cache=CACHE/(hashlib.sha256(url.encode()).hexdigest()+'.html.gz');host=urllib.parse.urlparse(url).netloc;is_beta=host==urllib.parse.urlparse(BETA).netloc
 # Serialize Betapilive wire access across sports, including the guard
 # check. A queued page must see the preceding response's Retry-After
 # before reserving or sending a request. Other hosts remain concurrent.
 def guarded_request():
  now=time.time()
  def retained(error):
   SOURCE_ERRORS[url]=error
   if cache.exists():return gzip.decompress(cache.read_bytes()),dt.datetime.fromtimestamp(cache.stat().st_mtime,TZ).isoformat()
   raise TimeoutError(error)
  with SOURCE_LOCK:
   state=source_state();record=state.get(host,{})
   if record.get('retryAfter',0)>now:return retained('Source frequency limit; retry after '+dt.datetime.fromtimestamp(record['retryAfter'],TZ).isoformat())
   source_day=re.search(r'/((?:20\d\d)-\d\d-\d\d)(?:\?|$)',url)
   historical=bool(source_day and source_day[1]<(dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=1)).isoformat())
   ttl=86400 if is_beta and historical else 900 if is_beta else 120
   if cache.exists() and now-cache.stat().st_mtime<ttl:return gzip.decompress(cache.read_bytes()),dt.datetime.fromtimestamp(cache.stat().st_mtime,TZ).isoformat()
   if is_beta:
    if now-record.get('windowStart',0)>=3600:record={'windowStart':now,'requests':0}
    if record.get('requests',0)>=8:return retained('Conservative source request budget reached; deferred to next hour')
    record['requests']=record.get('requests',0)+1;state[host]=record;save_source_state(state)
  try:
   with HTTP_LIMIT:
    with urllib.request.urlopen(url,timeout=10) as response:body=response.read(5000001)
  except urllib.error.HTTPError as e:
   if e.code==429:
    raw=e.headers.get('Retry-After') if e.headers else None
    with SOURCE_LOCK:
     state=source_state();record=state.get(host,{})
     record['retryAfter']=public_retry_deadline(raw,time.time(),record.get('retryAfter',0))
     state[host]=record;save_source_state(state)
    return retained('Source returned HTTP 429; respecting Retry-After')
   if cache.exists():return retained('Source temporarily unavailable: HTTP '+str(e.code))
   raise
  if len(body)>5000000:raise ValueError('Source page too large')
  cache.write_bytes(gzip.compress(body,compresslevel=1,mtime=0));SOURCE_ERRORS.pop(url,None);return body,dt.datetime.now(TZ).isoformat()
 if is_beta:
  with BETA_WIRE_LOCK:return guarded_request()
 return guarded_request()

def text(node):return ' '.join(node.text_content().split())
def gender(league):return 'mixed' if re.search(r'\bmixed\b|\bXD\b',league,re.I) else 'women' if re.search(r'\bwomen(?:s)?\b|\bfemale\b|\bW[DS]\b',league,re.I) else 'men' if re.search(r'\bmen(?:s)?\b|\bmale\b|\bM[DS]\b',league,re.I) else ''
def outcome(sport,status,scores,explicit=None):
 if status!='completed':return status,None
 if any(not isinstance(v,int) or v<0 for v in scores):return 'unconfirmed',None
 if scores[0]==scores[1]:return ('completed','draw') if sport=='football' and explicit not in (1,2) else ('completed',explicit) if sport=='football' else ('unconfirmed',None)
 winner=1 if scores[0]>scores[1] else 2
 if explicit in (1,2) and winner!=explicit:return 'unconfirmed',None
 return status,winner

def badminton_aiscore_result(row,match,link):
 # Public FT, winner marker, native status, aggregate and individual
 # games must agree. An awarded tie or a walkover isn't a played final.
 container=link.getparent()
 labels=container.xpath('./div[contains(concat(" ",normalize-space(@class)," ")," status ")]')
 label=text(labels[0]) if len(labels)==1 else ''
 row.update(status='unconfirmed',statusDetail=label,winner=None,score=[None,None],periodScores=[[],[]])
 ms=match.get('matchStatus')
 if type(ms) is not int or len(labels)!=1:return
 if ms in (2,3) and dt.datetime.fromisoformat(row['start'])>dt.datetime.fromisoformat(row['checkedAt']):return
 if re.search('postp|suspend',label,re.I):row['status']='postponed';return
 if re.search('cancel|abandon',label,re.I):row['status']='cancelled';return
 if re.search('retir|walk.?over|award|withdraw|forfeit',label,re.I):return
 board=match.get('bmScores')
 if not isinstance(board,dict):return
 if ms==1:
  if label in ('','-') and not board:row['status']='scheduled'
  return
 nodes=link.xpath('./span[contains(concat(" ",normalize-space(@class)," ")," t1 ")]')
 scores=board.get('ft')
 valid=lambda v:isinstance(v,list) and len(v)==2 and all(type(x) is int and 0<=x<=30 for x in v)
 if not valid(scores) or [str(x) for x in scores]!=[text(node) for node in nodes]:return
 if ms==2:
  if label!='FT' and max(scores)<=2:row.update(status='live',score=list(map(str,scores)))
  return
 if ms!=3 or label!='FT' or match.get('statusId')!=100 or max(scores) not in (2,3) or scores[0]==scores[1]:return
 winner=1 if scores[0]>scores[1] else 2
 if [i+1 for i,x in enumerate(nodes) if 'on' in (x.get('class') or '').split()]!=[winner]:return
 keys=['p'+str(i+1) for i in range(sum(scores))]
 if {k for k in board if re.fullmatch(r'p\d+',k)}!=set(keys):return
 games=[board[k] for k in keys]
 if not all(valid(game) for game in games):return
 # This league's native FT rows provide 15-point games. Do not apply
 # that scoring scheme to matches with an unrelated league label.
 targets={21}
 if row['competition'].startswith('China Badminton Super League, '):targets.add(15)
 wins=[0,0]
 for a,b in games:
  if max(wins)>=max(scores) or a==b:return
  wins[int(a<b)]+=1
  hi,lo=max(a,b),min(a,b)
  if not (max(scores)==2 and ((hi==15 and lo<=13) or (15<hi<=20 and hi-lo==2))):targets.discard(15)
  if not (hi==21 and lo<=19 or 21<hi<30 and hi-lo==2 or hi==30 and lo in (28,29)):targets.discard(21)
 if not targets or wins!=scores:return
 row.update(status='completed',score=list(map(str,scores)),winner=winner,periodScores=[list(x) for x in zip(*games)],
            gamePointTarget=targets.pop(),bestOf=max(scores)*2-1)

def badminton_aiscore_board(payload,doc,checked):
 # Native badminton rows differ from the other sports on the same site.
 # Pair anchors contain no href ID. The native pair registry, both member
 # IDs, exact two-part DOM names and match URL must bind to the same sides.
 def ident(v):
  if not isinstance(v,str) or not re.fullmatch('[a-z0-9]{15}',v):raise ValueError('Invalid AiScore ID')
  return v
 def registry(items):
  result={}
  for item in items:
   key=ident(item['id'])
   if key in result and result[key]!=item:raise ValueError('Ambiguous AiScore registry ID')
   result[key]=item
  return result
 teams=registry(payload.get('teams',[]));leagues=registry(payload.get('competitions',[]))
 countries={c['id']:c['name'] for c in payload.get('countries',[])}
 links={}
 for node in doc.xpath('//a[contains(@href,"/match-")]'):
  key=node.get('href').rstrip('/').split('/')[-1]
  links[key]=node if key not in links else None
 rows=[];rejected=[];ties=[];counts={};matches=payload['matches'];ids={}
 for m in matches:
  if isinstance(m,dict) and isinstance(m.get('id'),str):ids[m['id']]=ids.get(m['id'],0)+1
 for m in matches:
  mid=m.get('id') if isinstance(m,dict) else None
  try:
   if type(m.get('matchTime')) is not int or m['matchTime']<=0:raise ValueError('Invalid native kickoff')
   start=dt.datetime.fromtimestamp(m['matchTime'],TZ);day=start.date().isoformat()
   counts[day]=counts.get(day,0)+1
   if ids[ident(mid)]!=1:raise ValueError('Repeated AiScore event ID')
   comp=leagues[ident(m['competition']['id'])];league=comp['name']
   if not isinstance(league,str) or not league.strip() or [x['id'] for x in comp['matches']].count(mid)!=1:
    raise ValueError('Unconfirmed competition binding')
   link=links.get(mid)
   if link is None or not re.fullmatch('/badminton/match-[a-z0-9-]+/'+mid,link.get('href')):
    raise ValueError('Unconfirmed native badminton match URL')
   sides=[m['homeTeam'],m['awayTeam']];a,b=[teams[ident(side['id'])] for side in sides]
   if any(type(obj.get('sportId')) is not int or obj['sportId']!=AI_IDS['badminton'] for obj in (m,comp,a,b)):
    raise ValueError('Wrong badminton sport ID')
   if a['id']==b['id']:raise ValueError('Repeated badminton participant')
   disc={s.lower() for s in re.findall(r'\b(singles|doubles)\b',league,re.I)}
   if not disc and league=='China Badminton Super League' and comp['id']=='9gklz8c021et37x':
    ties.append(dict(id=mid,discipline='teams',date=day));continue
   if len(disc)!=1:raise ValueError('Unknown badminton discipline')
   discipline=disc.pop();g=gender(league)
   if (g=='mixed' and discipline=='singles' or
       len(set(re.findall(r'\b(?:men|women|mixed)\b',league.lower())))>1):raise ValueError('Conflicting badminton category')
   row=dict(id='aiscore-badminton-'+mid,date=day,time=start.strftime('%H:%M'),start=start.isoformat(),
            aId=a['id'],bId=b['id'],competition=league,country=countries.get(comp.get('country',{}).get('id'),''),
            countryBasis='league',gender=g,discipline=discipline,categoryBasis='explicit_native_competition',
            sourceLeagueId=comp['id'],provider='AiScore',checkedAt=checked,source=AI+link.get('href'),prices=[None,None])
   members=set();names=set()
   for key,side,obj,cls in zip(('a','b'),sides,(a,b),('home','away')):
    anchors=link.getparent().xpath('./div[contains(concat(" ",normalize-space(@class)," ")," '+cls+' ")]/a')
    if len(anchors)!=1 or text(anchors[0])!=obj['name']:raise ValueError('Unconfirmed participant name')
    name=row[key]=obj['name'];parts=[x.strip() for x in name.split('/')]
    if any(x.casefold() in ('','-','unknown','tba','tbd','bye','n/a') or x.casefold() in names for x in parts):
     raise ValueError('Unconfirmed badminton participants')
    names.update(x.casefold() for x in parts)
    href=anchors[0].get('href','')
    if discipline=='singles':
     if obj.get('isDouble') or side.get('doubleTeams') or len(parts)!=1 or not re.fullmatch('/badminton/player-[a-z0-9-]+/'+obj['id'],href):
      raise ValueError('Unconfirmed singles ID')
    else:
     member_ids=[ident(x['id']) for x in side['doubleTeams']]
     if (obj.get('isDouble') is not True or href!='javascript:;' or len(parts)!=2 or len({x.casefold() for x in parts})!=2
         or len(member_ids)!=2 or len(set(member_ids))!=2 or set(member_ids)&(members|{a['id'],b['id']})):
      raise ValueError('Unconfirmed doubles members')
     for player,part in zip(member_ids,parts):
      if player in teams and (teams[player]['name']!=part or teams[player].get('isDouble') or teams[player].get('sportId')!=24):
       raise ValueError('Doubles member conflicts with native player ID')
     members.update(member_ids);row[key+'MemberIds']=member_ids
   badminton_aiscore_result(row,m,link)
   rows.append(row)
  except (KeyError,TypeError,ValueError,AttributeError,IndexError,OverflowError,OSError) as exc:
   rejected.append(dict(id=mid,error=str(exc) if isinstance(exc,ValueError) else 'Missing or invalid native field'))
 # A repeated player or pair ID must retain its identity across the whole
 # observation. Quarantine all conflicting rows, independent of input order.
 identities={};ambiguous=set()
 for row in rows:
  if row['discipline']!='doubles':continue
  for key in ('a','b'):
   ids=row[key+'MemberIds'];names=[n.strip() for n in row[key].split('/')]
   for identifier,value in [(row[key+'Id'],tuple(sorted(ids))),*zip(ids,names)]:
    if identities.setdefault(identifier,value)!=value:ambiguous.add(identifier)
 if ambiguous:
  kept=[]
  for row in rows:
   if ambiguous.intersection([row['aId'],row['bId'],*row.get('aMemberIds',[]),*row.get('bMemberIds',[])]):
    rejected.append(dict(id=row['id'].split('-')[-1],error='Conflicting member or pair ID across board'))
   else:kept.append(row)
  rows=kept
 if any(not row['gender'] and row['competition'].startswith('China Badminton Super League, ') for row in rows):
  club=runpy.run_path(str(ROOT/'scripts/badminton-club-results.py'))
  stages=club['stage_index'](dt.datetime.now(TZ))
  for row in rows:club['apply_stage'](row,stages)
 report=dict(provider='AiScore',sourceSportId=24,status='partial' if rejected or ties else 'ok',
             events=len(rows),matches=len(rows),received=len(matches),receivedByDay=counts,validated=len(rows),
             listedMatches=len(matches),rejected=rejected,teamTies=ties,identicalDuplicates=0,
             source=AI+'/en/today-matches/badminton',checkedAt=checked,coverage='Public individual events only, team ties excluded')
 return rows,report

def aiscore_extract(body,sport,checked):
 doc=html.fromstring(body);title=' '.join(doc.xpath('//title/text()')).lower()
 if sport not in title or 'error' in title:raise ValueError('Sport/page identity not confirmed')
 scripts=doc.xpath('//script[contains(text(),"window.__NUXT__")]')
 if len(scripts)!=1:raise ValueError('Missing unique Nuxt hydration')
 obj=N['decode'](scripts[0].text);payload=obj['data'][0].get('matchesData',{});data=payload.get('matches',[])
 if sport=='badminton' and not isinstance(payload.get('matches'),list):raise ValueError('Missing badminton fixture list')
 declared=re.search(r'Total:\s*(\d+)\s*Matches',text(doc),re.I)
 if not declared or int(declared[1])!=len(data):raise ValueError('Visible/hydrated fixture count differs')
 if sport=='badminton':return badminton_aiscore_board(payload,doc,checked)
 teams={p['id']:p for p in payload.get('teams',[])};competitions={c['id']:c for c in payload.get('competitions',[])};countries={str(c['id']):c['name'] for c in payload.get('countries',[])};links={a.get('href').rstrip('/').split('/')[-1]:a for a in doc.xpath('//a[contains(@href,"/match-")]')};rows=[];rejected=[];league_links={a.get('href').rstrip('/').split('/')[-1]:AI+a.get('href') for a in doc.xpath('//a[contains(@href,"tournament-")]') if (a.get('href') or '').startswith('/')}
 for m in data:
  try:
   if sport in AI_IDS and m['sportId']!=AI_IDS[sport]:raise ValueError('Sport ID mismatch')
   a,b=[teams[m[k]['id']] for k in ['homeTeam','awayTeam']]
   if a['id']==b['id']:raise ValueError('Duplicate participant')
   link=links[m['id']];container=link.getparent();dom_a=container.xpath('./div[contains(concat(" ",normalize-space(@class)," ")," home ")]/a');dom_b=container.xpath('./div[contains(concat(" ",normalize-space(@class)," ")," away ")]/a')
   if len(dom_a)!=1 or len(dom_b)!=1 or dom_a[0].get('href').rstrip('/').split('/')[-1]!=a['id'] or dom_b[0].get('href').rstrip('/').split('/')[-1]!=b['id']:raise ValueError('Visible participant IDs do not match hydration')
   status_nodes=container.xpath('./div[contains(concat(" ",normalize-space(@class)," ")," status ")]');label=text(status_nodes[0]) if status_nodes else '';ms=m.get('matchStatus');status='postponed' if re.search('postp|suspend',label,re.I) else 'cancelled' if re.search('cancel|abandon',label,re.I) else 'completed' if ms==3 and label in ['FT','AET','PEN'] else 'live' if ms==2 else 'scheduled' if ms==1 else 'unconfirmed';scores_nodes=link.xpath('./span[contains(concat(" ",normalize-space(@class)," ")," t1 ")]');scores=[int(text(x)) if text(x).isdigit() else None for x in scores_nodes];scores=scores if len(scores)==2 and status in ['completed','live'] else [None,None];marked=[i+1 for i,x in enumerate(scores_nodes) if 'on' in (x.get('class') or '').split()];status,winner=outcome(sport,status,scores,marked[0] if len(marked)==1 else None);start=dt.datetime.fromtimestamp(m['matchTime'],dt.timezone.utc).astimezone(TZ);comp=competitions[m['competition']['id']];periods=[[],[]]
   vb=m.get('vbScores',{});parts=[v for k,v in sorted(vb.items()) if re.fullmatch(r'p\d+',k) and isinstance(v,list) and len(v)==2]
   if parts and vb.get('pt')==scores:periods=[[v[i] for v in parts] for i in range(2)]
   if sport=='basketball' and status in ['completed','live'] and sum(m.get('homeScores',[]))==scores[0] and sum(m.get('awayScores',[]))==scores[1]:periods=[m['homeScores'],m['awayScores']]
   rows.append({'id':'aiscore-'+sport+'-'+m['id'],'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':start.isoformat(),'a':text(dom_a[0]),'b':text(dom_b[0]),'aId':a['id'],'bId':b['id'],'competition':comp['name'],'country':countries.get(str(comp.get('country',{}).get('id')),''),'countryBasis':'league','gender':gender(comp['name']),'discipline':'teams' if sport!='badminton' else 'doubles' if re.search('doubles',comp['name'],re.I) else '','status':status,'statusDetail':label,'score':[str(v) if v is not None else None for v in scores],'winner':winner,'periodScores':periods,'prices':[None,None],'source':AI+link.get('href'),'provider':'AiScore','checkedAt':checked,'sourceContexts':[{'provider':'AiScore','teamIds':[a['id'],b['id']],'leagueId':comp['id'],'leagueName':comp['name'],'gender':gender(comp['name']),'tableKey':'AiScore|'+sport+'|'+comp['id'],'leagueURL':league_links[comp['id']],'source':AI+link.get('href')}] if comp['id'] in league_links else []})
  except (KeyError,TypeError,ValueError,IndexError) as e:rejected.append({'id':str(m.get('id')),'error':str(e)})
 return rows,{'provider':'AiScore','status':'partial' if rejected else 'ok','events':len(rows),'listedMatches':len(data),'rejected':rejected,'source':AI+'/en/today-matches/'+sport,'checkedAt':checked,'coverage':'All fixtures in the public today list, not a worldwide guarantee'}
def aiscore_fetch(sport):
 url=AI+'/en/today-matches/'+sport;body,checked=request(url);rows,report=aiscore_extract(body,sport,checked);report['sourceHash']=hashlib.sha256(body).hexdigest()
 if sport=='badminton':
  report['matches']=len(rows)
  if url not in SOURCE_ERRORS:
   try:report['leaguePages']=runpy.run_path(str(ROOT/'scripts/badminton-club-pages.py'))['discover'](body)
   except ValueError:report['leaguePages']=[]
  if url in SOURCE_ERRORS:
   report['status']='partial';report['retainedObservation']=True
   report['error']=SOURCE_ERRORS[url]
 return rows,report

def beta_extract(body,sport,day,page=1):
 doc=html.fromstring(body);nodes=doc.xpath('//script[@id="__NUXT_DATA__" and @type="application/json"]')
 if len(nodes)!=1:raise ValueError('Missing public JSON hydration')
 obj=N['decode_graph'](json.loads(nodes[0].text));key=f'site-day-{SPORT_IDS[sport]}-{day}-{page}-en'
 if key not in obj['data']:raise ValueError('Requested sport/date/page not confirmed')
 data=obj['data'][key]
 if not isinstance(data.get('stages'),list):raise ValueError('Invalid public fixture groups')
 if sport=='badminton':
  if any(type(data.get(k)) is not int or data[k]<0 for k in ('gamesCount','pageCount')):
   raise ValueError('Invalid badminton board totals')
  if data['gamesCount'] and not data['pageCount']:raise ValueError('Missing badminton board pages')
  if any(not isinstance(g,dict) or not isinstance(g.get('games'),list) for g in data['stages']):
   raise ValueError('Missing badminton games')
 return data

def beta_volleyball_native_gender(a,b,league):
 # Require explicit agreement from both participants; do not guess from names.
 def decode(v):
  return {'male':'men','female':'women','m':'men','f':'women','men':'men','women':'women'}.get(v.strip().casefold()) if isinstance(v,str) else None
 ga,gb=decode(a.get('gender')),decode(b.get('gender'))
 if not ga or ga!=gb:return None
 words=set(re.findall(r'\b(?:women|womens|men|mens|female|male|mixed)\b',league.casefold()))
 if not words<=({'women','womens','female'} if ga=='women' else {'men','mens','male'}):return None
 if gender(league) not in ('',ga):return None
 for team in (a,b):
  marker=re.search(r'\((women|w|men|m)\)\s*$',team['title'],re.I)
  if marker and {'women':'women','w':'women','men':'men','m':'men'}[marker.group(1).casefold()]!=ga:return None
 return ga

def beta_volleyball_numbered_round(stage,league):
 # Only an explicit numbered round at the end of the native stage title.
 # A league tier, season year, group, or game number is not a round.
 title=stage.get('title')
 if not isinstance(title,str) or title!=league or len(title)>200:return None
 found=re.findall(r'\bround\s+([1-9][0-9]{0,2})\b',title,re.I)
 if len(found)!=1:return None
 match=re.search(r'(?:\s[-–—]\s|:\s+)round\s+([1-9][0-9]{0,2})\s*$|\s\(round\s+([1-9][0-9]{0,2})\)\s*$',title,re.I)
 if not match or (match[1] or match[2])!=found[0]:return None
 return 'Round '+found[0]

def football_explicit_round(value,allow_suffix=False):
 # Accept explicit round labels only; do not infer league tier or season.
 if not isinstance(value,str) or len(value)>200:return None
 v=value.strip()
 if allow_suffix:
  found=re.search(r'(?:\s[-–—]\s|:\s+)([^:]+)$|\s\(([^()]+)\)$',v)
  if not found:return None
  prefix=v[:found.start()]
  if re.search(r'\b(?:round|matchweek|matchday|quarter.final|semi.final|finals?)\b',prefix,re.I):return None
  v=(found[1] or found[2]).strip()
 m=re.fullmatch(r'(round|matchweek|matchday|league stage matchday|group stage matchday)\s+([1-9][0-9]?)',v,re.I)
 if m:return m[1].capitalize()+' '+m[2]
 m=re.fullmatch(r'round of (16|32|64)',v,re.I)
 if m:return 'Round of '+m[1]
 return {'quarter-finals':'Quarter-finals','quarterfinals':'Quarter-finals','semi-finals':'Semi-finals','semifinals':'Semi-finals','final':'Final','third-place play-off':'Third-place play-off'}.get(v.casefold())

def beta_football_round(game,stage,league):
 title=stage.get('title')
 if title!=league:return None
 inner=game.get('stage')
 if isinstance(inner,dict) and inner.get('title') and inner['title']!=title:return None
 return football_explicit_round(title,allow_suffix=True)

def beta_normalize(game,stage,sport,checked):
 if game['sportId']!=SPORT_IDS[sport]:raise ValueError('Wrong sport')
 a,b=game['home'],game['away']
 if not a.get('id') or not b.get('id') or a['id']==b['id'] or not a.get('title') or not b.get('title'):raise ValueError('Unverified A/B identity')
 if sport in ('badminton','volleyball','basketball'):
  if not isinstance(game.get('id'),str) or not game['id'].strip() or not isinstance(game.get('slug'),str) or not game['slug'].strip():raise ValueError('Unverified '+sport+' match identity')
  for side in (a,b):
   if not isinstance(side.get('id'),(str,int)) or isinstance(side['id'],bool) or not str(side['id']).strip() or not isinstance(side.get('title'),str) or side['title'].strip().casefold() in ('','unknown','n/a','-','tbd','tba','null','none','bye','ไม่ระบุ','ไม่มีข้อมูล'):raise ValueError('Unverified '+sport+' participant')
  if str(a['id'])==str(b['id']):raise ValueError('Duplicate '+sport+' participant')
  if type(game.get('startsAt')) not in (int,float):raise ValueError('Invalid '+sport+' kickoff')
 start=dt.datetime.fromtimestamp(game['startsAt'],dt.timezone.utc).astimezone(TZ);raw=game['status'];status={'finished':'completed','scheduled':'scheduled','live':'live','in_progress':'live','postponed':'postponed','cancelled':'cancelled','canceled':'cancelled','interrupted':'unconfirmed'}.get(raw,'unconfirmed');scores=[game.get('scoreHome'),game.get('scoreAway')] if status in ['completed','live'] else [None,None];status,winner=outcome(sport,status,scores,game.get('winner'));league=stage.get('title') or game['stage']['title'];disc='doubles' if sport=='badminton' and re.search('doubles|mixed',league,re.I) else 'teams' if sport!='badminton' else ''
 if sport=='badminton' and status=='completed' and (not all(type(v) is int for v in scores) or sorted(scores) not in ([0,2],[1,2]) or isinstance(game.get('winner'),bool)):
  status='unconfirmed';winner=None
 row={'id':'betapilive-'+sport+'-'+game['id'],'date':start.date().isoformat(),'time':start.strftime('%H:%M'),'start':start.isoformat(),'a':a['title'],'b':b['title'],'aId':a['id'],'bId':b['id'],'competition':league,'country':stage.get('tournament',{}).get('country',{}).get('title',''),'countryBasis':'league','gender':gender(league),'discipline':disc,'status':status,'statusDetail':raw,'score':[str(v) if v is not None else None for v in scores],'winner':winner,'periodScores':[[],[]],'prices':[None,None],'source':BETA+'/'+sport+'/match/'+game['slug']+'-'+game['id'],'provider':'Betapilive','checkedAt':checked}
 if sport=='badminton':
  # Native explicit category labels only. Do not infer singles from a
  # participant's display name, or doubles from the word "mixed" alone.
  words=set(re.findall(r'\b(?:singles|doubles)\b',league,re.I))
  disciplines={v.casefold() for v in words}
  codes=set(v.upper() for v in re.findall(r'\b(?:MS|WS|MD|WD|XD)\b',league,re.I))
  code_map={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}
  gender_words=set()
  for label in re.findall(r'\b(?:men|mens|male|women|womens|female|mixed)\b',league,re.I):
   gender_words.add({'mens':'men','male':'men','womens':'women','female':'women'}.get(label.casefold(),label.casefold()))
  for code in codes:
   g,d=code_map[code];gender_words.add(g);disciplines.add(d)
  # Exact textual fields on the native match/stage, when present, can
  # supplement labels. Numeric enums and generic type fields are not decoded.
  native_claims=0
  for obj in (game,stage,game.get('stage')):
   if not isinstance(obj,dict):continue
   for field,allowed,target in (('discipline',{'singles':'singles','doubles':'doubles'},disciplines),
     ('gender',{'men':'men','women':'women','mixed':'mixed','male':'men','female':'women'},gender_words)):
    value=obj.get(field)
    value=allowed.get(value.strip().casefold()) if isinstance(value,str) else None
    if value:target.add(value);native_claims+=1
   value=obj.get('category')
   code=value.strip().upper() if isinstance(value,str) else ''
   if code in code_map:
    g,d=code_map[code];gender_words.add(g);disciplines.add(d);native_claims+=1
  inner=game.get('stage')
  stage_conflict=isinstance(inner,dict) and bool(inner.get('title')) and inner['title']!=league
  if len(gender_words)>1 or len(disciplines)>1 or stage_conflict or (gender_words=={'mixed'} and disciplines=={'singles'}):
   # Keep the fixture but quarantine category evidence.
   row['gender']='';row['discipline']='';row['categoryBasis']='conflicting_native_stage_category'
  else:
   row['gender']=next(iter(gender_words),'')
   row['discipline']=next(iter(disciplines),'')
   if row['gender'] or row['discipline']:row['categoryBasis']='explicit_native_match_or_stage_fields' if native_claims else 'explicit_native_stage_category'
   # Both participants must explicitly agree; only supplement gender for
   # an independently identified singles event. Never infer a pair's gender.
   if row['discipline']=='singles':
    decode=lambda v: {'male':'men','female':'women','m':'men','f':'women','men':'men','women':'women'}.get(v.strip().casefold()) if isinstance(v,str) else None
    ga,gb=decode(a.get('gender')),decode(b.get('gender'))
    if ga and gb:
     if ga!=gb or row['gender'] not in ('',ga):
      row['gender']='';row['discipline']='';row['categoryBasis']='conflicting_native_participant_gender'
     elif not row['gender']:
      row['gender']=ga;row['genderBasis']='both_explicit_native_participant_gender_fields'
 if sport=='badminton':
  # Only explicit textual round fields from the exact native match/stage.
  # Never decode numeric round IDs, infer bracket size or parse event titles.
  def round_label(value):
   if isinstance(value,dict):value=value.get('name')
   if not isinstance(value,str) or len(value)>80:return None
   v=' '.join(value.strip().casefold().split())
   aliases={'final':'Final','quarter-final':'Quarter-final','quarter-finals':'Quarter-final',
    'quarterfinal':'Quarter-final','quarterfinals':'Quarter-final','semi-final':'Semi-final',
    'semi-finals':'Semi-final','semifinal':'Semi-final','semifinals':'Semi-final',
    'qualification':'Qualification','qualifying':'Qualification','group stage':'Group stage'}
   if v in aliases:return aliases[v]
   m=re.fullmatch(r'round of (16|32|64|128)',v)
   if m:return 'Round of '+m[1]
   m=re.fullmatch(r'(round|qualification round|qualifying round) ([1-9][0-9]?)',v)
   if m:return ('Round' if m[1]=='round' else 'Qualification round')+' '+m[2]
   return None
  claims=[];unsupported=False
  if not stage_conflict and not str(row.get('categoryBasis','')).startswith('conflicting_native_'):
   for obj in (game,stage,inner):
    if not isinstance(obj,dict):continue
    for field in ('round','roundName'):
     value=obj.get(field)
     if value is None or value=='':continue
     label=round_label(value)
     if label is None:unsupported=True
     else:claims.append(label)
   if len(set(claims))>1:
    row['roundBasis']='conflicting_native_round_fields'
   elif claims and not unsupported:
    row['round']=claims[0];row['roundBasis']='explicit_native_round_fields'
    row.setdefault('fieldEvidence',{})['round']={'provider':'Betapilive','source':row['source'],
      'checkedAt':checked,'sourceMatchId':row['id'],'basis':row['roundBasis']}
 if sport=='basketball':
  inner=game.get('stage');season=stage.get('seasonTitle')
  years=re.fullmatch(r'(20[0-9]{2})[/-](20[0-9]{2})',str(season))
  if (years and int(years[2])==int(years[1])+1 and str(start.year) in years.groups()
      and isinstance(inner,dict) and re.fullmatch('[a-f0-9]{24}',str(stage.get('id')))
      and all(inner.get(k)==stage.get(k) for k in ('id','title','seasonTitle'))
      and stage.get('title')==league and stage.get('tournament',{}).get('stageId')==stage['id']):
   row['season']=season
   row['fieldEvidence']={'season':dict(provider='Betapilive',source=row['source'],sourceMatchId=row['id'],
       sourceTeamIds=[row['aId'],row['bId']],start=row['start'],checkedAt=checked,competition=league,
       stageId=stage['id'],season=season,basis='matching_event_and_board_season')}
 if sport=='volleyball' and not row['gender']:
  explicit=beta_volleyball_native_gender(a,b,league)
  if explicit:
   row['gender']=explicit;row['genderBasis']='both_explicit_native_team_gender_fields'
 if sport=='football':
  round_name=beta_football_round(game,stage,league)
  if round_name:
   row['round']=round_name
   row['roundBasis']='explicit_native_stage_title_suffix'
 if sport=='volleyball':
  round_name=beta_volleyball_numbered_round(stage,league)
  if round_name:
   row['round']=round_name
   row['roundBasis']='explicit_numbered_native_stage_title'
 return row

def volleyball_followup_order(pages, previous=None):
 # Page 1 is always fetched first to validate the current board size.
 order=list(range(2,pages+1))
 if not isinstance(previous,dict) or previous.get('pagesExpected')!=pages:return order
 proofs=previous.get('pageProofs')
 fresh={p['page'] for p in proofs if isinstance(p,dict) and type(p.get('page')) is int and p.get('retainedObservation') is False} if isinstance(proofs,list) else set()
 last=previous.get('followupPageOrder')
 # Rotate ties across actual completed board reports, not additional calls.
 if isinstance(last,list) and all(type(p) is int for p in last) and len(last)==len(order) and sorted(last)==order and last:
  order=last[1:]+last[:1]
 return sorted(order,key=lambda p:p in fresh)

# Candidate field labels only: these are NOT confirmed Betapilive schema.
# Never publish payload values, IDs, dynamic keys or assume numeric ordering.
BETA_BASKETBALL_PERIOD_CANDIDATES=('periods','periodScores','scores','scoresByPeriod','quarterScores','quarters','scorePeriods','homeScores','awayScores','scoreHomePeriods','scoreAwayPeriods','scoreHomeByPeriod','scoreAwayByPeriod','scoreHomeQ1','scoreAwayQ1','scoreHomeQuarter1','scoreAwayQuarter1','halfScores','overtime','statistics')

def beta_basketball_period_evidence(observations):
 # One accepted completed fixture per ID; observations are ephemeral.
 # A field being present does not establish its meaning or completeness.
 counts={};candidate_rows=0
 for game in observations.values():
  seen=False
  for key in BETA_BASKETBALL_PERIOD_CANDIDATES:
   if key not in game or game[key] is None:continue
   v=game[key]
   if isinstance(v,(list,dict,str)) and not v:continue
   shape='list' if isinstance(v,list) else 'object' if isinstance(v,dict) else 'string' if isinstance(v,str) else 'number' if type(v) in (int,float) else 'other'
   shapes=counts.setdefault(key,{})
   shapes[shape]=shapes.get(shape,0)+1;seen=True
  candidate_rows+=int(seen)
 return {'scope':'accepted_completed_board_rows','completedRows':len(observations),'candidateRows':candidate_rows,
         'noCandidateRows':len(observations)-candidate_rows,'candidateFieldShapes':counts,
         'status':'schema_review_only' if candidate_rows else 'no_candidate_observed' if observations else 'no_completed_observations','verifiedQuarterRows':0}

# Only aggregate presence of fixed candidate labels; do not interpret unknown
# schemas as regulation scores or persist raw provider payloads.
BETA_VOLLEYBALL_PERIOD_CANDIDATES=('periods','periodScores','sets','setScores','scoresBySet','scoresByPeriod','scoreSets','homeScores','awayScores','scoreHomeSets','scoreAwaySets','scoreHomeBySet','scoreAwayBySet','statistics')

def beta_volleyball_period_evidence(observations):
 counts={};candidate_rows=0
 for game in observations.values():
  seen=False
  for key in BETA_VOLLEYBALL_PERIOD_CANDIDATES:
   if key not in game or game[key] is None:continue
   v=game[key]
   if isinstance(v,(list,dict,str)) and not v:continue
   shape='list' if isinstance(v,list) else 'object' if isinstance(v,dict) else 'string' if isinstance(v,str) else 'number' if type(v) in (int,float) else 'other'
   shapes=counts.setdefault(key,{})
   shapes[shape]=shapes.get(shape,0)+1;seen=True
  candidate_rows+=int(seen)
 return {'scope':'accepted_completed_board_rows','completedRows':len(observations),'candidateRows':candidate_rows,
         'noCandidateRows':len(observations)-candidate_rows,'candidateFieldShapes':counts,
         'status':'schema_review_only' if candidate_rows else 'no_candidate_observed' if observations else 'no_completed_observations','verifiedSetRows':0}

def beta_fetch(sport,day,deadline=None,previous=None,*,first_page=None):
 base=BETA+'/'+sport+'/'+day;body,checked=first_page if first_page is not None else request(base);first=beta_extract(body,sport,day);pages=int(first['pageCount']);loaded={1:(first,checked)};failures=[]
 if pages>100:raise ValueError('Unexpected pagination bound')
 def next_page(page):
  try:
   if deadline and time.monotonic()>=deadline:raise TimeoutError('Page deferred to next hourly update')
   b,c=request(base+'?page='+str(page));return page,(beta_extract(b,sport,day,page),c),None
  except Exception as e:return page,None,str(e)
 def accept_page(result):
  page,data,error=result
  if error:failures.append({'page':page,'error':error})
  else:loaded[page]=data
 if sport in ('volleyball','badminton','basketball'):
  # Serialize only this board's follow-up pages so any Retry-After observed
  # on page 2 is respected before page 3 can reserve a request. Existing
  # cache, shared 8/hour cap and backoff remain authoritative.
  order=volleyball_followup_order(pages,previous)
  for page in order:accept_page(next_page(page))
 else:
  with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
   for result in pool.map(next_page,range(2,pages+1)):accept_page(result)
 rows={};rejected=[];page_proofs=[];conflicts=set();basketball_observations={};volleyball_observations={};repeats=0
 for page,(data,stamp) in sorted(loaded.items()):
  page_proofs.append({'page':page,'startIndex':data.get('startIndex'),'checkedAt':stamp})
  for group in data['stages']:
   for game in group['games']:
    try:
     row=beta_normalize(game,group['stage'],sport,stamp);ident=row['id']
     if sport in ('badminton','volleyball','basketball'):
      if ident in conflicts:raise ValueError('Conflicting '+sport+' source ID')
      if ident in rows:
       prior=rows[ident]
       if {k:v for k,v in prior.items() if k!='checkedAt'}!={k:v for k,v in row.items() if k!='checkedAt'}:
        rows.pop(ident);basketball_observations.pop(ident,None);volleyball_observations.pop(ident,None);conflicts.add(ident);raise ValueError('Conflicting '+sport+' source ID')
       # Keep the newer observation of identical content, never restamp it.
       if sport=='badminton':repeats+=1
       if prior['checkedAt']>=row['checkedAt']:continue
     rows[ident]=row
     if sport=='basketball':
      if row['status']=='completed':basketball_observations[ident]=game
      else:basketball_observations.pop(ident,None)
     if sport=='volleyball':
      if row['status']=='completed':volleyball_observations[ident]=game
      else:volleyball_observations.pop(ident,None)
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError,OSError) as e:
     if sport not in ('badminton','volleyball','basketball') and isinstance(e,(AttributeError,OverflowError,OSError)):raise
     # A malformed duplicate may contradict an accepted native event.
     # Keep the ID quarantined throughout this observation, not across
     # future clean boards; retain all independently valid fixtures.
     if sport in ('basketball','volleyball','badminton') and isinstance(game,dict) and isinstance(game.get('id'),str) and game['id'].strip():
      ident='betapilive-'+sport+'-'+game['id']
      rows.pop(ident,None);basketball_observations.pop(ident,None);volleyball_observations.pop(ident,None);conflicts.add(ident)
     rejected.append({'id':str(game.get('id')) if isinstance(game,dict) else '', 'error':str(e)})
 for url,error in list(SOURCE_ERRORS.items()):
  if url==base or url.startswith(base+'?'):failures.append({'source':url,'error':error})
 complete=not failures and not rejected and len(rows)==int(first['gamesCount'])
 report={'provider':'Betapilive','date':day,'status':'ok' if complete else 'partial','source':base,'matches':len(rows),'advertisedMatches':first['gamesCount'],'pagesExpected':pages,'pagesLoaded':len(loaded),'pageProofs':page_proofs,'errors':failures,'rejected':rejected,'coverage':'Every accessible dated public page; partial page/count failures are explicit'}
 if sport in ('badminton','volleyball','basketball'):
  # Keep actual page observation times, including retained cache pages.
  # A mixed-age board cannot claim every row was checked at refresh time.
  report['checkedAt']=min((p['checkedAt'] for p in page_proofs),key=lambda v:dt.datetime.fromisoformat(v.replace('Z','+00:00')))
  # A failed page with no retained body is missing, not cached.
  # Distinguish fresh partial coverage from a retained observation.
  for proof in page_proofs:
   page=proof['page'];url=base if page==1 else base+'?page='+str(page)
   proof['retainedObservation']=url in SOURCE_ERRORS
  report['retainedPages']=[p['page'] for p in page_proofs if p['retainedObservation']]
  report['missingPages']=[p for p in range(1,pages+1) if p not in loaded]
  report['retainedObservation']=bool(report['retainedPages'])
  report['missingPageCount']=len(report['missingPages'])
  report['pageCoveragePct']=round(100*len(loaded)/pages,2) if pages>0 else None
  advertised=first['gamesCount']
  report['advertisedRowShortfall']=max(0,advertised-len(rows)) if type(advertised) is int and advertised>=0 else None
  report['pageCoveragePolicy']='loaded_pages_not_worldwide_fixture_coverage'
  report['followupPageOrder']=order
 if sport=='badminton':
  report['received']=sum(len(group['games']) for data,_ in loaded.values() for group in data['stages'])
  report['validated']=report['received']-len(rejected)
  report['identicalDuplicates']=repeats
  report['conflictingIds']=report['validated']-len(rows)-repeats
  category_counts={}
  for row in rows.values():
   key=(row.get('gender'),row.get('discipline'))
   code={('men','singles'):'MS',('women','singles'):'WS',('men','doubles'):'MD',('women','doubles'):'WD',('mixed','doubles'):'XD'}.get(key,'unknown')
   category_counts[code]=category_counts.get(code,0)+1
  report['categoryEvidence']={'categories':category_counts,'explicitMatchOrStageFieldRows':sum(r.get('categoryBasis')=='explicit_native_match_or_stage_fields' for r in rows.values()),'participantGenderRecovered':sum(r.get('genderBasis')=='both_explicit_native_participant_gender_fields' for r in rows.values()),'categoryConflicts':sum(str(r.get('categoryBasis','')).startswith('conflicting_') for r in rows.values()),'scope':'accepted_provider_rows_only'}
  # Inspect the already decoded pages; never issue an additional request.
  # Optional diagnostics cannot prevent the existing board from refreshing.
  try:
   evidence=runpy.run_path(str(ROOT/'scripts/badminton-beta-refresh-evidence.py'))
   report['tournamentCategoryEvidence']=evidence['summarize'](rows,loaded,day,report['retainedPages'])
  except Exception:
   report['tournamentCategoryEvidence']={'status':'review_unavailable','requestsAttempted':0,'actualCategoriesWritten':0}
 if sport=='basketball':report['periodEvidence']=beta_basketball_period_evidence(basketball_observations)
 if sport=='volleyball':report['periodEvidence']=beta_volleyball_period_evidence(volleyball_observations)
 if sport in ('volleyball','basketball'):report['conflictingSourceIds']=len(conflicts)
 return list(rows.values()),report
