"""Bounded public league tables and winner prices; preserve dated source evidence."""
import argparse,concurrent.futures,datetime as dt,gzip,hashlib,json,math,pathlib,re,runpy,time,urllib.request,urllib.error,urllib.parse,threading,email.utils
from zoneinfo import ZoneInfo
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'sports-daily';C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'));A=runpy.run_path(str(ROOT/'scripts/aiscore-context.py'));P=runpy.run_path(str(ROOT/'scripts/scores24-markets.py'));TZ=ZoneInfo('Asia/Bangkok');CACHE=pathlib.Path('/tmp/rally-sports-context');CACHE.mkdir(exist_ok=True);FETCH_LOCK=threading.Lock();SOURCE_BACKOFF=ROOT/'data/sports-source-backoff.json'
RANKS=runpy.run_path(str(ROOT/'scripts/football-rank-history.py'))
RECOVERY=runpy.run_path(str(ROOT/'scripts/daily-column-recovery.py'))
FOOTBALL_TABLE_DEMAND=runpy.run_path(str(ROOT/'scripts/football-domestic-table-demand.py'))
VOLLEYBALL_FILL=runpy.run_path(str(ROOT/'scripts/volleyball-native-board-fill.py'))
BASKETBALL_FILL=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
def read(p):
 b=p.read_bytes();return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def save(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);body=json.dumps({k:v for k,v in x.items() if not k.startswith('_')},ensure_ascii=False,separators=(',',':')).encode();tmp=p.with_suffix('.tmp');tmp.write_bytes(gzip.compress(body,mtime=0) if p.suffix=='.gz' else body);tmp.replace(p)
def retry_after_deadline(value,now):
 # Never let malformed, non-finite, negative or already expired headers disable the pause.
 # Preserve valid future HTTP-date/delta-seconds, including longer provider instructions.
 fallback=now+3600
 if not isinstance(value,str) or not value.strip():return fallback
 try:
  delay=float(value)
  until=now+delay
  if math.isfinite(until) and delay>0:return until
  return fallback
 except (ValueError,OverflowError):
  try:
   stamp=email.utils.parsedate_to_datetime(value)
   if stamp.tzinfo is None:return fallback
   until=stamp.timestamp()
   return until if math.isfinite(until) and until>now else fallback
  except (ValueError,TypeError,OverflowError,OSError):return fallback

def extend_host_backoff(limits,host,until):
 # Concurrent 429 responses must not shorten an already recorded Retry-After.
 record=limits.setdefault(host,{})
 old=record.get('retryAfter',0)
 if isinstance(old,(int,float)) and not isinstance(old,bool) and math.isfinite(old):
  until=max(until,old)
 record['retryAfter']=until
 return until

def source_access_pause(host,code,retry_after,now):
 # A forbidden Scores24 enrichment request is an access denial, not an
 # empty odds market. Pause this host's enrichment requests for at least
 # one hour, honoring longer provider instructions. Never change endpoint,
 # headers or credentials in an attempt to bypass the denial.
 if code==403 and host=='scores24.live':return max(now+3600,retry_after_deadline(retry_after,now))
 if code==429:return retry_after_deadline(retry_after,now)
 return None

def market_failure_reason(error):
 message=str(error or '')
 if message.startswith('HTTP Error 403:'):return 'access_forbidden'
 if message.startswith('HTTP Error 429:'):return 'rate_limited'
 if message.startswith('Source Retry-After is active'):return 'source_backoff'
 if 'deferred by time budget' in message.lower():return 'time_budget'
 return 'request_failed'

def fetch(url,ttl=1800):
 p=CACHE/(hashlib.sha256(url.encode()).hexdigest()+'.gz')
 if p.exists() and time.time()-p.stat().st_mtime<ttl:return gzip.decompress(p.read_bytes()),dt.datetime.fromtimestamp(p.stat().st_mtime,TZ).isoformat()
 host=urllib.parse.urlparse(url).netloc
 with FETCH_LOCK:
  limits=json.loads(SOURCE_BACKOFF.read_text())if SOURCE_BACKOFF.exists()else {}
  if limits.get(host,{}).get('retryAfter',0)>time.time():raise TimeoutError('Source Retry-After is active; retaining previous evidence')
 try:
  with urllib.request.urlopen(url,timeout=9)as r:body=r.read(10000001)
 except urllib.error.HTTPError as error:
  until=source_access_pause(host,error.code,error.headers.get('Retry-After'),time.time())
  if until is not None:
   with FETCH_LOCK:
    limits=json.loads(SOURCE_BACKOFF.read_text())if SOURCE_BACKOFF.exists()else {}
    extend_host_backoff(limits,host,until)
    temp=SOURCE_BACKOFF.with_suffix('.tmp');temp.write_text(json.dumps(limits,separators=(',',':'),allow_nan=False));temp.replace(SOURCE_BACKOFF)
  raise
 if len(body)>10000000:raise ValueError('Source response too large')
 p.write_bytes(gzip.compress(body,compresslevel=1,mtime=0));return body,dt.datetime.now(TZ).isoformat()
def queries(body):
 m=re.search(rb'window\.__REACT_QUERY_STATE__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)',body)
 if not m:raise ValueError('No public match hydration')
 return json.loads(json.loads(m[1].decode()))['queries']
def odds_page(body,sport,day,url,checked,rejected=None,price_audit=None):
 wanted=[];accepted={};conflicts=set();audits={}
 for q in queries(body):
  key=q['queryKey'][0]
  if key.get('_id')!='sportLeagues':continue
  if key.get('path',{}).get('sportSlug')!=S['SLUG'][sport]:continue
  dates=key.get('query',{}).get('date_between[]',[])
  if len(dates)!=2 or any(not d.startswith(day+' ')for d in dates):continue
  for group in q['state']['data']['data']:
   for m in group.get('matches',[]):
    try:
     row=S['normalize'](m,group['league'],sport,checked)
     audit={}
     if sport=='badminton':
      row['priceQuotes']=S['badminton_board_quotes'](m,row,url,checked,audit) if price_audit is not None else S['badminton_board_quotes'](m,row,url,checked)
     elif sport in ('volleyball','basketball'):
      # Same conservative, explicit W1/W2 same-bookmaker parsing as badminton;
      # the row already passed the volleyball-specific identity validator.
      row['priceQuotes']=S['badminton_board_quotes'](m,row,url,checked,audit,sport=sport)
     else:row['priceQuotes']=C['score24_quotes'](m,url,checked)
     if sport in ('badminton','volleyball','basketball'):
      ident=row['id']
      if ident in conflicts:raise ValueError('Conflicting '+sport+' odds-board fixture ID')
      if ident in accepted and accepted[ident]!=row:
       accepted.pop(ident);conflicts.add(ident)
       raise ValueError('Conflicting '+sport+' odds-board fixture ID')
      accepted[ident]=row;audits[ident]=audit
     else:wanted.append(row)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
     if sport not in ('badminton','volleyball','basketball') or rejected is None:raise
     # A rejected basketball observation with a usable event ID may be
     # a corrupted duplicate of an accepted row. Quarantine the ID in
     # both orders rather than keeping the first apparently valid version.
     if sport=='basketball' and isinstance(m,dict) and isinstance(m.get('id'),(str,int)) and not isinstance(m.get('id'),bool) and str(m['id']).strip():
      ident='scores24-basketball-'+str(m['id'])
      accepted.pop(ident,None);conflicts.add(ident)
     rejected.append({'id':str(m.get('id','')) if isinstance(m,dict) else '', 'error':str(exc)})
  if sport in ('badminton','volleyball','basketball') and price_audit is not None:
   for ident in accepted:
    for k,n in audits[ident].items():price_audit[k]=price_audit.get(k,0)+n
   price_audit['acceptedFixtures']=len(accepted)
   price_audit['conflictingFixtureIds']=len(conflicts)
   price_audit['policy']='accepted_odds_board_rows_only_no_inferred_prices'
  return list(accepted.values()) if sport in ('badminton','volleyball','basketball') else wanted
 raise ValueError('Requested odds sport/day not confirmed')
def standings_page(body,sport,slug,url,checked):
 for q in queries(body):
  key=q['queryKey'][0]
  if key.get('_id')=='leaguesStandings' and key.get('path',{}).get('sportSlug')==S['SLUG'][sport] and key.get('path',{}).get('leagueSlug')==slug:return C['score24_standings'](q['state']['data']['data'],S['SLUG'][sport],slug,url,checked) if q['state']['data'].get('data') is not None else []
 raise ValueError('Requested league table not confirmed')
def signature(row):
 stamp=int(dt.datetime.fromisoformat(row['start'].replace('Z','+00:00')).timestamp());names=sorted([C['identity'](row['a']),C['identity'](row['b'])]);return (stamp,*names)
def basketball_board_target(m,candidates):
 # A second-rounded name signature is only a discovery index. An exact
 # existing native event binding plus matching kickoff, league and teams
 # is required to recover cross-provider fields from the odds board.
 if m.get('provider')!='Scores24' or m.get('sourceConflicts'):return None
 mid=m.get('id')
 if not isinstance(mid,str) or not mid.startswith('scores24-basketball-'):return None
 sid=mid.removeprefix('scores24-basketball-')
 own=m.get('sourceContexts',[])
 if len(own)!=1:return None
 c=own[0];ids=[str(m.get('aId')),str(m.get('bId'))]
 if ids[0]==ids[1] or any(v.lower() in ('','0','none','null','unknown','undefined','-1','-2') for v in ids):return None
 slug=c.get('leagueSlug');url=m.get('source')
 if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',slug) or c.get('tableKey')!='Scores24|basketball|'+slug or c.get('provider')!='Scores24' or str(c.get('providerMatchId'))!=sid or c.get('source')!=url or not isinstance(url,str) or not re.fullmatch(r'https://scores24\.live/en/basketball/m-[A-Za-z0-9-]+',url) or c.get('teamIds')!=ids or c.get('sourceTeamIds')!=ids:return None
 matches=[]
 for row in candidates:
  if row.get('sourceConflicts') or row.get('periodScoreConflict') or row.get('halfScoreConflict') or m.get('periodScoreConflict') or m.get('halfScoreConflict'):continue
  if row.get('provider') not in ('Scores24','ESPN','Betapilive','AiScore'):continue
  # Native event ID + ordered team IDs + exact kickoff/league are sufficient
  # for this provider's own event when gender is not disclosed. Cross-provider
  # recovery still requires explicit agreeing gender; never infer it here.
  native=row.get('provider')=='Scores24' and row.get('id')==mid and row.get('source')==url
  if any(not row.get(k) or not m.get(k) or C['identity'](row[k])!=C['identity'](m[k]) for k in ('country','competition','discipline')):continue
  rg,mg=row.get('gender'),m.get('gender')
  if rg and mg:
   if C['identity'](rg)!=C['identity'](mg):continue
  elif not native:continue
  for reverse in (False,True):
   oriented=dict(m,a=m['b'],b=m['a']) if reverse else m
   if not BASKETBALL_FILL['exact'](row,oriented):continue
   expected=ids[::-1] if reverse else ids
   links=[x for x in row.get('sourceContexts',[]) if isinstance(x,dict) and x.get('provider')=='Scores24' and str(x.get('providerMatchId'))==sid]
   if len(links)!=1:continue
   link=links[0]
   if any(link.get(k)!=c.get(k) for k in ('source','leagueSlug','tableKey','sourceTeamIds')) or link.get('teamIds')!=expected:continue
   if row.get('provider')=='Scores24' and (row.get('id')!=mid or [str(row.get('aId')),str(row.get('bId'))]!=expected):continue
   matches.append((row,reverse))
 return matches[0] if len(matches)==1 else None

def basketball_bound_board_quotes(row,m,reverse,state,now):
 # Only named same-bookmaker pairs from this exact existing event.
 # Retain original native side IDs and attach explicit canonical binding.
 if basketball_board_target(m,[row])!=(row,reverse):return 0
 if row.get('status') not in ('scheduled','live') or row.get('status')!=m.get('status'):return 0
 binding={k:row.get(k) for k in ('id','provider','aId','bId','start')}
 if not all(type(v) in (str,int) and str(v).strip() for v in binding.values()):return 0
 ids=[str(m['aId']),str(m['bId'])]
 quotes=[]
 for q in m.get('priceQuotes',[]):
  if not isinstance(q,dict) or q.get('provider')!='Scores24' or q.get('market')!='match_winner' or not C['badminton_verified_pair'](q) or q.get('sourceMatchId')!=m['id'].removeprefix('scores24-basketball-') or q.get('teamIds')!=ids or q.get('sourceTeamIds')!=ids:continue
  checked=BASKETBALL_FILL['instant'](q.get('checkedAt'))
  if not checked or checked>now or q.get('checkedAt')!=m.get('checkedAt'):continue
  if row['status']=='live' and q.get('phase')!='live' or row['status']=='scheduled' and q.get('phase')!='source_display':continue
  quote=json.loads(json.dumps(q))
  if reverse:C['reverse_quote'](quote)
  quote['rowBinding']=binding
  quotes.append(quote)
 if not quotes:return 0
 state.setdefault('offers',{})
 C['merge_offers'](state,row['id'],quotes)
 row['priceQuotes']=row.get('priceQuotes',[])+quotes
 return len(quotes)

def basketball_bound_result_fields(row,m,reverse,now):
 # Only recover reconciled final periods and verified regulation halves.
 # Keep canonical identity, status, final score and observation time.
 if row.get('provider')=='Scores24' or basketball_board_target(m,[row])!=(row,reverse):return []
 import copy
 source=copy.deepcopy(m)
 if reverse:
  source['a'],source['b']=source['b'],source['a']
  source['score']=source['score'][::-1]
  source['periodScores']=source.get('periodScores',[[],[]])[::-1]
  if source.get('winner') in (1,2):source['winner']=3-source['winner']
  if isinstance(source.get('halfScores'),list) and len(source['halfScores'])==2:
   source['halfScores']=[p[::-1] for p in source['halfScores']]
   proof=(source.get('fieldEvidence') or {}).get('halfScores')
   if isinstance(proof,dict):proof['sourceSidesReversed']=not proof.get('sourceSidesReversed',False)
 stamp=BASKETBALL_FILL['instant'](source.get('checkedAt'));start=BASKETBALL_FILL['instant'](source.get('start'))
 if not stamp or not start or not start<=stamp<=now:return []
 if BASKETBALL_FILL['final'](row) is None or BASKETBALL_FILL['final'](row)!=BASKETBALL_FILL['final'](source):return []
 if not BASKETBALL_FILL['verified_scores24_period_proof'](source):return []
 trial=copy.deepcopy(row)
 changed=BASKETBALL_FILL['fill'](trial,source)
 fields=[k for k in ('periodScores','halfScores') if k in changed]
 for k in fields:
  row[k]=trial[k];row.setdefault('fieldEvidence',{})[k]=trial['fieldEvidence'][k]
  if k=='periodScores' and reverse:row['fieldEvidence'][k]['sourceSidesReversed']=True
 if 'halfScores' in fields:row['halfScoreBasis']=trial['halfScoreBasis']
 return fields

def merge_badminton_board(m,docs,rows_by_signature,state,sport='badminton',allow_insert=True):
 """Recover fixtures from the already requested dated odds board without guessing aliases."""
 key=(sport,m['date'])
 if key not in docs:return 'outside_window'
 sig=signature(m);candidates=rows_by_signature.get(sig,[])
 # Source identity may already exist in another date or with corrected participants.
 all_rows=[r for (_,d),(p,doc) in docs.items() if doc.get('sport')==sport for r in doc['matches']]
 source_id=m['id'];original=m['sourceContexts'][0]
 def disputed(r):
  return bool(r.get('sourceConflicts') or any(isinstance(p,dict) and p.get('provider')=='Scores24' and p.get('mappingConflict') for p in r.get('alsoReportedBy',[]) or []))
 if disputed(m):return 'identity_conflict'
 def linked(r):
  return r.get('id')==source_id or any(x.get('provider')=='Scores24' and str(x.get('providerMatchId'))==str(original['providerMatchId']) for x in r.get('sourceContexts',[]))
 bound=[r for r in all_rows if linked(r)]
 if bound:
  if len(bound)!=1 or not any(bound[0] is r for r in candidates):return 'identity_conflict'
  row=bound[0]
 elif candidates:
  # A name-only cross-provider coincidence is not proof. Keep the existing
  # fixture, rather than creating a duplicate or attaching uncertain prices.
  return 'unbound_alias'
 elif not allow_insert:return 'unbound_fixture'
 else:
  row=m
  if sport=='badminton':
   # The direct board fixture already has source event and ordered side
   # IDs. Attach the same canonical binding used by the existing-row
   # path so a later unnamed exact-market response cannot erase it.
   binding={k:row.get(k) for k in ('id','provider','aId','bId','start')}
   quotes=[]
   for q in row.get('priceQuotes',[]):
    if not isinstance(q,dict) or row.get('status') not in ('scheduled','live') or not all(isinstance(v,str) and v.strip() for v in binding.values()):continue
    if q.get('provider')!='Scores24' or q.get('identityVerified') is not True or q.get('sourceMatchId')!=str(original.get('providerMatchId')):continue
    if q.get('teamIds')!=[str(row['aId']),str(row['bId'])] or q.get('sourceTeamIds')!=q['teamIds']:continue
    if 'rowBinding' in q and q['rowBinding']!=binding:continue
    quotes.append(dict(q,rowBinding=binding))
   row['priceQuotes']=quotes
   if quotes:C['merge_offers'](state,row['id'],quotes)
  docs[key][1]['matches'].append(row);rows_by_signature.setdefault(sig,[]).append(row)
  return 'fixture_recovered'
 def known_category(value):
  return isinstance(value,str) and value.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
 if disputed(row) or any((known_category(row.get(k)) and known_category(m.get(k)) if sport=='badminton' else row.get(k) and m.get(k)) and row[k]!=m[k] for k in ('gender','discipline')):return 'identity_conflict'
 # The signature index is a discovery aid, not full kickoff proof:
 # it rounds timestamps to whole seconds and does not include the local date.
 try:
  x,y=[dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')) for r in (row,m)]
  if x.tzinfo is None or y.tzinfo is None or x!=y or row.get('date')!=m.get('date'):return 'identity_conflict'
 except (KeyError,TypeError,ValueError,AttributeError):return 'identity_conflict'
 # Competition identifiers are provider-local; a conflicting recorded slug
 # must not attach a new quote to a prior fixture even with the same event ID.
 contexts=[c for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='Scores24' and str(c.get('providerMatchId'))==str(original.get('providerMatchId'))]
 if any(c.get('leagueSlug') and original.get('leagueSlug') and c['leagueSlug']!=original['leagueSlug'] for c in contexts):return 'identity_conflict'
 same=C['identity'](m['a'])==C['identity'](row['a']) and C['identity'](m['b'])==C['identity'](row['b'])
 reverse=C['identity'](m['a'])==C['identity'](row['b']) and C['identity'](m['b'])==C['identity'](row['a'])
 if same==reverse:return 'identity_conflict'
 expected=[str(m['aId']),str(m['bId'])]
 if reverse:expected.reverse()
 if row.get('id')==source_id:
  if [str(row.get('aId')),str(row.get('bId'))]!=expected:return 'identity_conflict'
 elif not any(x.get('provider')=='Scores24' and str(x.get('providerMatchId'))==str(original['providerMatchId']) and list(map(str,x.get('teamIds',[])))==expected for x in row.get('sourceContexts',[])):return 'identity_conflict'
 # The already downloaded Scores24 board also contains fixture/results data.
 # Reuse it only after the exact native binding above. Never promote a
 # terminal/disputed result or change the original observation timestamp.
 recovered=[]
 if sport=='badminton':
  def stamp(value):
   try:
    t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    return t if t.tzinfo is not None else None
   except (ValueError,TypeError,AttributeError):return None
  def present(v):
   return isinstance(v,str) and v.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
  incoming,prior=stamp(m.get('checkedAt')),stamp(row.get('checkedAt'))
  if incoming and prior and prior<=incoming<=dt.datetime.now(dt.timezone.utc) and present(m.get('source')) and m.get('provider')=='Scores24' and not m.get('periodScoreConflict') and not row.get('periodScoreConflict'):
   proof={'provider':'Scores24','source':m['source'],'checkedAt':m['checkedAt'],'sourceMatchId':source_id,'associationBasis':'exact_native_board_identity'}
   old_proofs=row.get('fieldEvidence',{})
   if isinstance(old_proofs,dict):
    for k in ('country','round','gender','discipline'):
     if not present(row.get(k)) and present(m.get(k)) and k not in old_proofs:
      row[k]=m[k]
      if k=='country':row['countryBasis']=m.get('countryBasis')
      row.setdefault('fieldEvidence',{})[k]=dict(proof);recovered.append(k)
    # Scores must be explicitly reported, regular best-of-three, with a
    # matching winner. Reverse sides only after ordered IDs were verified.
    score=m.get('score');winner=m.get('winner')
    ordinary=not any(word in str(m.get('statusDetail') or '').casefold() for word in ('retir','walkover','walk-over','walk over','withdraw','abandon','cancel','default','awarded'))
    if incoming>=y and m.get('status')=='completed' and ordinary and type(winner) is int and winner in (1,2) and isinstance(score,list) and len(score)==2 and all(str(v) in ('0','1','2') for v in score) and str(score[winner-1])=='2' and str(score[2-winner]) in ('0','1'):
     totals=list(map(str,score));win=winner
     parts=m.get('periodScores')
     if reverse:
      totals.reverse();win=3-win
      if isinstance(parts,list) and len(parts)==2:parts=parts[::-1]
     valid=False
     if isinstance(parts,list) and len(parts)==2 and all(isinstance(s,list) for s in parts) and len(parts[0])==len(parts[1]) and len(parts[0]) in (2,3):
      wins=[0,0];valid=True
      for a,b in zip(*parts):
       if not all(str(v).isdigit() and len(str(v))<=2 for v in (a,b)) or 2 in wins:valid=False;break
       a,b=int(a),int(b);hi,lo=max(a,b),min(a,b)
       if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):valid=False;break
       wins[int(b>a)]+=1
      valid=valid and list(map(str,wins))==totals and wins[win-1]==2
     blank_games=row.get('periodScores') in (None,[],[[],[]])
     if row.get('status')=='scheduled' and row.get('score') in (None,[],[None,None]) and row.get('winner') is None and blank_games and not any(k in old_proofs for k in ('status','score','winner','periodScores')):
      row.update(status='completed',statusDetail=m.get('statusDetail'),score=totals,winner=win)
      for k in ('status','score','winner'):
       row.setdefault('fieldEvidence',{})[k]=dict(proof);recovered.append(k)
     # Independently validated complete games may fill missing result fields
     # only if every already recorded total/winner and game prefix agrees.
     old_games=row.get('periodScores')
     prefix_ok=blank_games or (isinstance(old_games,list) and len(old_games)==2 and valid
      and all(isinstance(side,list) and len(side)<=len(full) and all(str(v)==str(w) for v,w in zip(side,full)) for side,full in zip(old_games,parts)))
     prior_score=row.get('score')
     totals_compatible=prior_score in (None,[]) or (isinstance(prior_score,list) and len(prior_score)==2 and all(v is None or str(v)==w for v,w in zip(prior_score,totals)))
     prior_winner=row.get('winner')
     target_regular=not any(word in str(row.get('statusDetail') or '').casefold() for word in ('retir','walkover','walk-over','walk over','withdraw','abandon','cancel','default','awarded'))
     if row.get('status')=='completed' and target_regular and valid and prefix_ok and totals_compatible and (prior_winner is None or type(prior_winner) is int and prior_winner==win):
      if prior_winner is None and 'winner' not in old_proofs:
       row['winner']=win;row.setdefault('fieldEvidence',{})['winner']=dict(proof);recovered.append('winner')
      if prior_score in (None,[]) or (isinstance(prior_score,list) and any(v is None for v in prior_score)):
       if 'score' not in old_proofs:
        row['score']=totals;row.setdefault('fieldEvidence',{})['score']=dict(proof);recovered.append('score')
     if row.get('status')=='completed' and target_regular and type(row.get('winner')) is int and row.get('winner')==win and list(map(str,row.get('score') or []))==totals and prefix_ok and valid and not (isinstance(old_games,list) and old_games==parts) and 'periodScores' not in old_proofs:
      row['periodScores']=json.loads(json.dumps(parts))
      row.setdefault('fieldEvidence',{})['periodScores']=dict(proof);recovered.append('periodScores')
 if sport=='volleyball':recovered=VOLLEYBALL_FILL['fill_bound'](row,m,reverse,dt.datetime.now(dt.timezone.utc))
 if row.get('status') not in ('scheduled','live') or m.get('status') not in ('scheduled','live'):return 'fields_recovered' if recovered else 'not_active'
 if sport in ('badminton','volleyball') and row.get('status')!=m.get('status'):return 'fields_recovered' if recovered else 'stage_mismatch'
 quotes=json.loads(json.dumps(m['priceQuotes']))
 for q in quotes:
  if reverse:C['reverse_quote'](q)
  q['rowBinding']={k:row.get(k) for k in ('id','provider','aId','bId','start')}
 if quotes:
  C['merge_offers'](state,row['id'],quotes);row['priceQuotes']=row.get('priceQuotes',[])+quotes
 return 'quotes_recovered' if quotes else 'fields_recovered' if recovered else 'no_complete_quote'
def merge_volleyball_board(m,docs,rows_by_signature,state):
 # Reuse the reviewed binding checks, but never create a fixture from an
 # odds-only board: aliases may differ across providers. Missing identities
 # are counted for review rather than attached to same-name rows.
 return merge_badminton_board(m,docs,rows_by_signature,state,sport='volleyball',allow_insert=False)

def badminton_exact_market_scope(docs,today,observations,target_sport='badminton'):
 # Separate the daily fixture denominator from batch bindings spanning
 # historical and future dates. Count each canonical row once, not each
 # source context. A response is not proof of a complete fresh price.
 result={}
 for (sport,day),(_,doc) in sorted(docs.items()):
  if sport!=target_sport:continue
  cohorts={k:{'fixtures':0,'withExactTarget':0,'reasonCounts':{}} for k in ('scheduled','live','other')}
  for row in doc['matches']:
   status=row.get('status');bucket=cohorts[status if status in ('scheduled','live') else 'other']
   bucket['fixtures']+=1
   key=(day,row['id'])
   reasons=observations.get(key,set())
   if not reasons:reason='not_targeted'
   else:
    bucket['withExactTarget']+=1
    reason=next(iter(reasons)) if len(reasons)==1 else 'multiple_binding_outcomes'
   counts=bucket['reasonCounts'];counts[reason]=counts.get(reason,0)+1
  result[day]={'scope':'today' if day==today.isoformat() else 'historical' if day<today.isoformat() else 'future','byStatus':cohorts}
 return {'policy':'unique_archive_rows_per_day_not_complete_price_coverage','dates':result}

def refresh(seconds=130,recent=False,hourly_odds=False):
 start=time.monotonic();today=dt.datetime.now(TZ).date();state=C['read_state']();errors=[];docs={};table_jobs={};odds_jobs=[];rows_by_sport={};index=read(OUT/'index.json')
 for sport,meta in index['sports'].items():
  rows_by_sport[sport]={}
  days=sorted(meta['dates']);chosen=[d for d in days if not recent or today-dt.timedelta(days=2)<=dt.date.fromisoformat(d)<=today+dt.timedelta(days=7 if sport=='basketball' else 3)]
  for day in (chosen if recent else days):
   p=OUT/sport/(day+'.json.gz');doc=read(p);docs[(sport,day)]=(p,doc)
   for row in doc['matches']:
    rows_by_sport[sport].setdefault(signature(row),[]).append(row)
    if row.get('sourceContexts'):state.setdefault('contexts',{})[row['id']]={k:row.get(k)for k in ['aId','bId','start','sourceContexts']}
    for ctx in row.get('sourceContexts',[]):
     if ctx.get('tableKey') and ctx.get('tableEligible')is not False and (not recent or abs((dt.date.fromisoformat(day)-today).days)<=7):table_jobs[ctx['tableKey']]={'sport':sport,**ctx}
  # Keep the existing daily odds-board request window. Extended basketball
  # dates use exact-market and table enrichment within the shared budgets.
  for day in chosen:
   if recent and sport=='basketball' and dt.date.fromisoformat(day)>today+dt.timedelta(days=3):continue
   for source_day in [day,(dt.date.fromisoformat(day)-dt.timedelta(days=1)).isoformat()]:odds_jobs.append((sport,source_day))
 odds_jobs=sorted(set(odds_jobs),key=lambda j:(abs((dt.date.fromisoformat(j[1])-today).days),j))
 if hourly_odds:odds_jobs=RECOVERY['basketball_board_recovery_order'](odds_jobs,docs,today,state,dt.datetime.now(TZ),P['winner_coverage_gap'])
 badminton_board_health={}
 volleyball_board_health={}
 basketball_board_health={}
 def get_odds(job):
  sport,day=job;url='https://scores24.live/en/'+S['SLUG'][sport]+'/odds?date='+day
  try:
   if time.monotonic()-start>=seconds:raise TimeoutError('Odds check deferred by time budget')
   b,stamp=fetch(url,900 if day>=(today-dt.timedelta(days=2)).isoformat() else 86400);rejected=[];audit={} if sport in ('badminton','volleyball','basketball') else None
   rows=odds_page(b,sport,day,url,stamp,rejected,audit)
   report={'status':'partial' if rejected else 'ok','source':url,'checkedAt':stamp,'matches':len(rows),'rejected':rejected}
   if audit is not None:report['priceGapAudit']=audit
   return job,rows,report
  except Exception as e:return job,[],{'status':'failed','source':url,'error':str(e),'checkedAt':dt.datetime.now(TZ).isoformat()}
 for offset in range(0,len(odds_jobs),24):
  if time.monotonic()-start>=seconds:break
  with concurrent.futures.ThreadPoolExecutor(max_workers=6)as pool:
   for (sport,day),fresh,error in pool.map(get_odds,odds_jobs[offset:offset+24]):
    if error:
     checks=state.setdefault('oddsChecks',{});key=sport+'|'+day
     if sport=='basketball' and error.get('status')=='failed' and market_failure_reason(error.get('error')) in ('source_backoff','time_budget'):
      # A skipped request must not erase a previous observation or look like
      # a genuine new attempt. Preserve the original observation timestamp.
      prior=checks.get(key,{})
      if prior.get('status')=='deferred' and not prior.get('deferredAt'):prior={}
      checks[key]={**prior,'status':'deferred','deferredAt':error['checkedAt'],'deferredReason':market_failure_reason(error.get('error')),'source':error['source'],'attemptedAt':prior.get('attemptedAt') or prior.get('checkedAt')}
     elif sport=='basketball':
      checks[key]={**error,'attemptedAt':error['checkedAt']}
     else:checks[key]=error
     if error.get('status') in ('failed','partial'):errors.append(error)
    for m in fresh:
     for ctx in m['sourceContexts']:
      if ctx.get('tableKey') and (sport!='badminton' or ctx.get('tableEligible') is True):table_jobs[ctx['tableKey']]={'sport':sport,**ctx}
     if sport=='badminton':
      outcome=merge_badminton_board(m,docs,rows_by_sport[sport],state)
      badminton_board_health[outcome]=badminton_board_health.get(outcome,0)+1
      continue
     if sport=='volleyball':
      outcome=merge_volleyball_board(m,docs,rows_by_sport[sport],state)
      volleyball_board_health[outcome]=volleyball_board_health.get(outcome,0)+1
      continue
     if sport=='basketball':
      # Independently bound native evidence can supply missing fields from
      # the same already downloaded odds board, without extra requests.
      native=[r for r in rows_by_sport[sport].get(signature(m),[]) if r.get('id')==m.get('id') and r.get('date')==m.get('date')]
      if len(native)==1:
       fields=BASKETBALL_FILL['scores24_native_board_fields'](native[0],m,dt.datetime.now(TZ))
       for field in fields:basketball_board_health[field]=basketball_board_health.get(field,0)+1
      bound=basketball_board_target(m,rows_by_sport[sport].get(signature(m),[]))
      if bound:
       fields=basketball_bound_result_fields(bound[0],m,bound[1],dt.datetime.now(TZ))
       for field in fields:
        key='crossProvider_'+field
        basketball_board_health[key]=basketball_board_health.get(key,0)+1
       recovered=basketball_bound_board_quotes(bound[0],m,bound[1],state,dt.datetime.now(TZ))
       if recovered:basketball_board_health['verifiedPriceFixtures']=basketball_board_health.get('verifiedPriceFixtures',0)+1
      else:basketball_board_health['unboundPriceFixtures']=basketball_board_health.get('unboundPriceFixtures',0)+int(bool(m.get('priceQuotes')))
      continue
     for row in rows_by_sport[sport].get(signature(m),[]):
      if row.get('gender') and m.get('gender') and row['gender']!=m['gender']:continue
      quotes=json.loads(json.dumps(m['priceQuotes']));contexts=json.loads(json.dumps(m['sourceContexts']))
      if C['identity'](m['a'])!=C['identity'](row['a']):
       for q in quotes:q['sides']=q['sides'][::-1]
       for c in contexts:c['teamIds']=c['teamIds'][::-1]
      for quote in quotes:quote['teamIds']=list(contexts[0]['teamIds'])
      # Exact fixture proves price orientation; table application additionally checks league.
      row['sourceContexts']=list({(c.get('tableKey'),tuple(c.get('teamIds',[]))):c for c in row.get('sourceContexts',[])+contexts}.values());C['merge_offers'](state,row['id'],quotes);row['priceQuotes']=row.get('priceQuotes',[])+quotes
  print('Odds source days checked',min(offset+24,len(odds_jobs)),'/',len(odds_jobs),flush=True)
 # Public frontend market batches use provider identity, not a guessed match name.
 market_jobs=[];badminton_quarantine={};badminton_blocked=set()
 for sport,meta in index['sports'].items():
  targets={}
  for (kind,day),(path,doc)in docs.items():
   if kind!=sport or recent and not today-dt.timedelta(days=2)<=dt.date.fromisoformat(day)<=today+dt.timedelta(days=7):continue
   for row in doc['matches']:
    for ctx in row.get('sourceContexts',[]):
     if ctx.get('provider')!='Scores24' or not ctx.get('providerMatchId') or not ctx.get('sourceTeamIds'):continue
     slug=ctx['source'].rstrip('/').split('/m-',1)[-1];targets.setdefault(slug,[]).append((row,ctx))
  conflicts=P['target_conflicts'](targets)
  slugs=P['ordered_recovery_slugs'](targets,today,state,sport,dt.datetime.now(TZ)) if hourly_odds else P['ordered_slugs'](targets,today,state)
  if sport=='badminton':slugs,badminton_blocked,badminton_quarantine=P['badminton_market_quarantine'](targets,slugs,conflicts)
  for offset in range(0,len(slugs),40):market_jobs.append((sport,slugs[offset:offset+40],targets,conflicts))
 if hourly_odds:
  # Reserve a separate time budget for exact-match market batches; daily list
  # requests must not exhaust it. Interleave the four sports to avoid starvation.
  queues={sport:[job for job in market_jobs if job[0]==sport] for sport in index['sports']}
  market_jobs=[queue[i] for i in range(max((len(q) for q in queues.values()),default=0)) for queue in queues.values() if i<len(queue)]
  market_start=time.monotonic()
 def market_fetch(job):
  sport,slugs,targets,conflicts=job;url=P['BASE']
  try:
   url=P['request_url'](sport,slugs)
   if time.monotonic()-(market_start if hourly_odds else start)>=(120 if hourly_odds else seconds):raise TimeoutError('Public markets deferred by time budget')
   body,stamp=fetch(url,0 if hourly_odds else 900);data=json.loads(body).get('data')
   if not isinstance(data,list):raise ValueError('Invalid public market response')
   return job,data,stamp,None
  except Exception as e:return job,[],None,{'source':P['BASE'],'error':str(e)}
 market_health={sport:{'plannedSlugs':0,'responseSlugs':0,'verifiedQuotes':0,'statuses':{}} for sport in index['sports']}
 badminton_market_observations={key:{'ambiguous_identity'} for key in badminton_blocked}
 if 'badminton' in market_health:
  market_health['badminton']['identityQuarantine']=badminton_quarantine
  # Count blocked canonical fixture/date pairs separately from responses.
  # No marketChecks timestamp is manufactured for an unrequested target.
 volleyball_market_observations={}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:
  for job,data,stamp,error in pool.map(market_fetch,market_jobs):
   sport,slugs,targets,conflicts=job;health=market_health[sport]
   health['plannedSlugs']+=len(slugs)
   if error:
    errors.append(error)
    at=dt.datetime.now(TZ).isoformat()
    reason=market_failure_reason(error.get('error'))
    status='deferred' if reason in ('source_backoff','time_budget') else 'failed'
    for slug in slugs:
     for row,ctx in targets[slug]:
      checks=state.setdefault('marketChecks',{})
      if sport in ('badminton','volleyball','basketball') and status=='deferred':
       prior=checks.get(row['id'])
       # Legacy deferred entries did not distinguish skips from requests.
       if isinstance(prior,dict) and prior.get('status')=='deferred' and not prior.get('deferredAt'):prior=None
       checks[row['id']]=P['deferred_market_check'](prior,ctx['source'],at,reason)
      else:checks[row['id']]={'status':status,'source':ctx['source'],'checkedAt':at,'attemptedAt':at}
      if sport=='basketball':
       checks[row['id']]['priceGapReason']=reason
       gaps=health.setdefault('priceGapReasons',{});gaps[reason]=gaps.get(reason,0)+1
      if sport=='volleyball':
       gaps=health.setdefault('priceGapReasons',{});gaps[reason]=gaps.get(reason,0)+1
       volleyball_market_observations.setdefault((row['date'],row['id']),set()).add(reason)
      health['statuses'][status]=health['statuses'].get(status,0)+1
      if sport=='badminton':
       state['marketChecks'][row['id']]['priceGapReason']=reason
       gaps=health.setdefault('priceGapReasons',{});gaps[reason]=gaps.get(reason,0)+1
       badminton_market_observations.setdefault((row['date'],row['id']),set()).add(reason)
    continue
   health['responseSlugs']+=len({raw['slug'] for raw in data if isinstance(raw,dict) and isinstance(raw.get('slug'),str) and raw['slug'] in slugs})
   for row,ctx,q,check in P['resolve_batch'](data,sport,slugs,targets,stamp,conflicts):
    state.setdefault('marketChecks',{})[row['id']]=check
    status=check['status'];health['statuses'][status]=health['statuses'].get(status,0)+1
    if sport=='badminton':
     reason=check.get('priceGapReason','unclassified')
     gaps=health.setdefault('priceGapReasons',{});gaps[reason]=gaps.get(reason,0)+1
     badminton_market_observations.setdefault((row['date'],row['id']),set()).add(reason)
    if sport=='volleyball':
     reason=check.get('priceGapReason','unclassified')
     gaps=health.setdefault('priceGapReasons',{});gaps[reason]=gaps.get(reason,0)+1
     volleyball_market_observations.setdefault((row['date'],row['id']),set()).add(reason)
    if sport=='basketball':
     reason=check.get('priceGapReason','unclassified')
     gaps=health.setdefault('priceGapReasons',{});gaps[reason]=gaps.get(reason,0)+1
    if q:
     health['verifiedQuotes']+=1
     row['priceQuotes']=row.get('priceQuotes',[])+[q]
     if sport=='volleyball':
      retained=C['merge_volleyball_exact_offer'](state,row,q)
      health['retainedNamedBoardQuotes']=health.get('retainedNamedBoardQuotes',0)+retained
     elif sport=='badminton':
      retained=C['merge_badminton_exact_offer'](state,row,q)
      health['retainedNamedBoardQuotes']=health.get('retainedNamedBoardQuotes',0)+retained
     else:C['merge_offers'](state,row['id'],[q])
 if 'badminton' in market_health:market_health['badminton']['fixtureScope']=badminton_exact_market_scope(docs,today,badminton_market_observations)
 if 'volleyball' in market_health:market_health['volleyball']['fixtureScope']=badminton_exact_market_scope(docs,today,volleyball_market_observations,'volleyball')
 save(C['STATE'],state);print('Public exact-event market batches checked',len(market_jobs),flush=True)
 if hourly_odds:start=time.monotonic()
 # Explicit current NCAA/NBA tables also serve unique official school aliases across providers.
 for feed,year in [('basketball/nba',today.year+(today.month>=7)),('basketball/wnba',today.year),('basketball/mens-college-basketball',today.year+(today.month>=7)),('basketball/womens-college-basketball',today.year+(today.month>=7)),('volleyball/womens-college-volleyball',today.year),('volleyball/mens-college-volleyball',today.year)]:
  key='ESPN|'+feed+'|'+str(year);table_jobs.setdefault(key,{'provider':'ESPN','sport':feed.split('/')[0],'feed':feed,'seasonYear':year,'tableKey':key,'leagueName':{'nba':'NBA','wnba':'WNBA','mens-college-basketball':"Men's NCAA Basketball",'womens-college-basketball':"Women's NCAA Basketball",'womens-college-volleyball':"Women's NCAA Volleyball",'mens-college-volleyball':"Men's NCAA Volleyball"}[feed.split('/')[1]]})
 def table_fetch(item):
  key,ctx=item;sport=ctx['sport']
  if ctx['provider']=='ESPN':url='https://site.api.espn.com/apis/v2/sports/'+ctx['feed']+'/standings?season='+str(ctx['seasonYear'])+'&groups=50&limit=1000'
  elif ctx['provider']=='AiScore':url=ctx['leagueURL'].rstrip('/')+'/standings'
  elif ctx['provider']=='Scores24':url='https://scores24.live/en/'+S['SLUG'][sport]+'/l-'+ctx['leagueSlug']+'/standings'
  else:return key,None,None
  try:
   cached=state.get('tables',{}).get(key);last=state.get('tableChecks',{}).get(key,{})
   if cached and all('views'in r for r in cached.get('rows',[])) and cached.get('source')==url and (dt.datetime.now(TZ)-dt.datetime.fromisoformat(cached['checkedAt'])).total_seconds()<900:return key,cached,None
   if last.get('status')=='failed' and (dt.datetime.now(TZ)-dt.datetime.fromisoformat(last['checkedAt'])).total_seconds()<3600:return key,None,{'source':url,'error':last['error'],'checkedAt':last['checkedAt']}
   if time.monotonic()-start>=seconds:raise TimeoutError('Table check deferred by time budget')
   b,stamp=fetch(url,0 if cached and not all('views'in r for r in cached.get('rows',[])) else 900)
   if ctx['provider']=='AiScore':return key,A['standings_page'](b,sport,ctx,url,stamp),None
   rows=C['espn_standings'](json.loads(b),sport,url,stamp)if ctx['provider']=='ESPN' else standings_page(b,sport,ctx['leagueSlug'],url,stamp)
   if not rows and sport!='badminton':raise ValueError('No verified league-table rows')
   return key,{'sport':sport,'provider':ctx['provider'],'leagueName':(ctx['leagueName'] if 'college' in ctx.get('feed','') else json.loads(b).get('name',ctx['leagueName'])) if ctx['provider']=='ESPN' else ctx['leagueName'],'gender':'women' if 'womens-' in ctx.get('feed','') or '/wnba' in ctx.get('feed','') else 'men' if 'mens-' in ctx.get('feed','') or '/nba' in ctx.get('feed','') else None,'notApplicable':not rows,'rows':rows,'checkedAt':stamp,'source':url},None
  except Exception as e:return key,None,{'source':url,'error':str(e)}
 gap_scores=RECOVERY['table_priority'](docs,today)
 if hourly_odds:
  extra,football_scores=FOOTBALL_TABLE_DEMAND['plan'](docs,today,dt.datetime.now(TZ),table_jobs,checks=state.get('tableChecks',{}))
  table_jobs.update(extra)
  for key,score in football_scores.items():gap_scores[key]=max(gap_scores[key],score)
  print('Football reviewed domestic table demand:',len(football_scores),'candidate keys;',len(extra),'added jobs',flush=True)
 volleyball_today_scores=RECOVERY['volleyball_today_priority'](docs,today)
 basketball_today_scores,basketball_future_scores=RECOVERY['basketball_forward_lanes'](docs,today)
 if hourly_odds:print('Basketball active standings demand:',len(basketball_today_scores),'today league keys;',len(basketball_future_scores),'next 7 days league keys',flush=True)
 jobs=RECOVERY['ordered_jobs'](list(table_jobs.items()),gap_scores,state,volleyball_today_scores,basketball_today_scores,basketball_future_scores) if hourly_odds else sorted(table_jobs.items(),key=lambda i:(i[1]['provider']!='ESPN',i[0]))
 with concurrent.futures.ThreadPoolExecutor(max_workers=6)as pool:
  for j,(key,table,error) in enumerate(pool.map(table_fetch,jobs),1):
   if error:errors.append(error)
   state.setdefault('tableChecks',{})[key]={'status':'ok' if table else 'deferred' if 'budget' in str((error or {}).get('error','')).lower() else 'failed','checkedAt':table['checkedAt'] if table else (error or {}).get('checkedAt') or dt.datetime.now(TZ).isoformat(),'source':table['source'] if table else (error or {}).get('source'),'error':(error or {}).get('error')}
   if table:
    decision=RECOVERY['basketball_current_table_decision'](state['tables'].get(key),table,dt.datetime.now(TZ)) if table.get('sport')=='basketball' else 'replace'
    if decision=='replace':
     state['tables'][key]=table
     RANKS['capture'](state,key,table)
    else:
     state['tableChecks'][key].update(status=decision,attemptedAt=dt.datetime.now(TZ).isoformat(),sourceCheckedAt=table['checkedAt'],checkedAt=state['tables'][key]['checkedAt'])
   if j%8==0:save(C['STATE'],state);print('Standing tables checked',j,'/',len(jobs),flush=True)
 # Previous-season tables use a separate cache, never the current standings alias index.
 previous_path=ROOT/'data/previous-league-tables.json.gz'
 previous=read(previous_path) if previous_path.exists() else {}
 previous_checks=state.setdefault('previousTableChecks',{})
 prior_scores=RECOVERY['previous_targets'](docs,today,previous)
 basketball_active_prior_docs={(sport,day):(path,{**doc,'matches':[r for r in doc.get('matches',[]) if day==today.isoformat() or r.get('status')=='scheduled']})
  for (sport,day),(path,doc) in docs.items() if sport=='basketball' and today.isoformat()<=day<=(today+dt.timedelta(days=7)).isoformat()}
 basketball_active_prior=RECOVERY['previous_targets'](basketball_active_prior_docs,today,previous)
 prior_candidates=RECOVERY['basketball_prior_jobs'](docs,today,previous,jobs) if hourly_odds else []
 football_prior_scores={}
 if hourly_odds:
  football_prior_jobs,football_prior_scores=FOOTBALL_TABLE_DEMAND['prior_plan'](docs,today,dt.datetime.now(TZ),state['tables'],previous)
  prior_candidates=dict(prior_candidates)
  for key,ctx in football_prior_jobs.items():prior_candidates.setdefault(key,ctx)
  prior_candidates=list(prior_candidates.items())
  for key,score in football_prior_scores.items():prior_scores[key]=max(prior_scores[key],score)
 scores24_prior_jobs=RECOVERY['basketball_scores24_prior_queue'](docs,today,state['tables'],previous,previous_checks,dt.datetime.now(TZ)) if hourly_odds else []
 # Reserve at most one of the existing four prior-season league slots.
 prior_jobs=RECOVERY['prior_queue']([(k,c) for k,c in prior_candidates if prior_scores.get(k,0)>0],previous,previous_checks,dt.datetime.now(TZ),prior_scores,4-len(scores24_prior_jobs),basketball_active=basketball_active_prior) if hourly_odds else []
 def prior_fetch(job):
  key,ctx,year=job;url='https://site.api.espn.com/apis/v2/sports/'+ctx['feed']+'/standings?season='+str(year)+'&groups=50&limit=1000'
  try:
   b,stamp=fetch(url,86400);doc=json.loads(b);now=dt.datetime.now(TZ)
   status=RECOVERY['previous_status'](doc,year,now)
   rows=C['espn_standings'](doc,ctx['sport'],url,stamp) if status=='ok' else []
   table=RECOVERY['previous_table'](doc,ctx,year,rows,url,stamp,now) if status=='ok' else None
   return key,table,{'status':'ok' if table else 'no_verified_ranks' if status=='ok' else status,'source':url,'checkedAt':now.isoformat(),'sourceCheckedAt':stamp}
  except Exception as e:return key,None,{'status':'failed','source':url,'checkedAt':dt.datetime.now(TZ).isoformat(),'error':str(e)}
 if prior_jobs:
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   for key,table,check in pool.map(prior_fetch,prior_jobs):
    previous_checks[key]=check
    if table:previous[key]=table
 if scores24_prior_jobs:
  # Reuse the season-verified parser and host cooldown; no new credentials.
  previous_module=runpy.run_path(str(ROOT/'scripts/previous-league-tables.py'))
  for key in scores24_prior_jobs:
   try:
    incoming=previous_module['scores_previous'](key,state['tables'][key])
    decision=previous_module['basketball_previous_cache_decision'](key,previous.get(key),incoming,dt.datetime.now(TZ))
    if decision=='replace':previous[key]=incoming
    previous_checks[key]={'status':'ok' if decision=='replace' else decision,'source':state['tables'][key]['source'],'checkedAt':dt.datetime.now(TZ).isoformat()}
   except Exception as e:
    previous_checks[key]={'status':'failed','source':state['tables'][key]['source'],'checkedAt':dt.datetime.now(TZ).isoformat(),'error':str(e)}
 if prior_jobs or scores24_prior_jobs:save(previous_path,previous)
 save(C['STATE'],state);counts={};daily=read(OUT/'enrichment-health.json').get('dates',{}) if recent and (OUT/'enrichment-health.json').exists() else {}
 for (sport,day),(path,doc)in docs.items():
  before=RECOVERY['snapshot_counts'](doc['matches'],sport)
  for row in doc['matches']:C['apply'](row,state,sport)
  after=RECOVERY['snapshot_counts'](doc['matches'],sport)
  actual=[]
  for row in doc['matches']:
   actual.extend(r['checkedAt']for r in row.get('standings',[])if r and r.get('checkedAt'))
   if row.get('priceInfo',{}).get('checkedAt'):actual.append(row['priceInfo']['checkedAt'])
   if row.get('priceCheck',{} ) and row['priceCheck'].get('status')=='ok':actual.append(row['priceCheck']['checkedAt'])
  if not actual:
   for source_day in [day,(dt.date.fromisoformat(day)-dt.timedelta(days=1)).isoformat()]:
    check=state.get('oddsChecks',{}).get(sport+'|'+source_day,{})
    if check.get('status')=='ok':actual.append(check['checkedAt'])
  doc['enrichmentAttemptedAt']=dt.datetime.now(TZ).isoformat();doc['enrichedAt']=max(actual,key=lambda s:dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()) if actual else None;save(path,doc);c=counts.setdefault(sport,{k:0 for k in after})
  for k,v in after.items():c[k]+=v
  if sport=='badminton':
   # Reflect newly recovered fixtures in the daily index; do not fabricate a
   # successful fixture-provider refresh timestamp or overwrite partial status.
   doc['matches'].sort(key=lambda r:(r.get('time') or '99:99',r['id']))
   doc['providerCounts']={p:sum(r.get('provider')==p for r in doc['matches']) for p in ('ESPN','Scores24','AiScore','Betapilive','BWF import','SportsAPI','Badminton API')}
   index['sports'][sport]['dates'][day]['matches']=len(doc['matches'])
   save(path,doc)
  daily.setdefault(sport,{})[day]={**after,'sourceUpdatedAt':doc['attemptedAt'],'enrichedAt':doc['enrichedAt'],'contextRecoveryDelta':{'rankedSides':after['rankedSides']-before['rankedSides'],'pricedMatches':after['pricedMatches']-before['pricedMatches'],'missingStandingFields':after['missingStandingFields']-before['missingStandingFields']}}
 save(OUT/'index.json',index)
 report={'basketballNativeBoardRecovery':basketball_board_health,'volleyballOddsBoardRecovery':volleyball_board_health,'badmintonOddsBoardRecovery':badminton_board_health,'schemaVersion':2,'dates':daily,'checkedAt':dt.datetime.now(TZ).isoformat(),'coverage':counts,'tables':len(state['tables']),'exactMarketBatchHealth':market_health,'missingColumnRecovery':{'prioritizedTableKeys':sum(v>0 for v in gap_scores.values()),'volleyballTodayExactTableKeys':len(volleyball_today_scores),'volleyballTodayPriorityGapWeight':sum(volleyball_today_scores.values()),'basketballTodayExactTableKeys':len(basketball_today_scores),'basketballTodayPriorityGapWeight':sum(basketball_today_scores.values()),'basketballForwardExactTableKeys':len(basketball_future_scores),'basketballForwardPriorityGapWeight':sum(basketball_future_scores.values()),'basketballActivePriorTargetKeys':len(basketball_active_prior),'basketballCurrentTablesRetained':sum(v.get('status') in ('partial_retained','newer_cache_retained') for k,v in state.get('tableChecks',{}).items() if k in table_jobs and table_jobs[k].get('sport')=='basketball'),'footballDomesticPriorTargetKeys':len(football_prior_scores),'footballDomesticPriorWeightedSides':sum(football_prior_scores.values()),'footballDomesticPriorAttempts':sum(j[0] in football_prior_scores for j in prior_jobs),'footballDomesticPriorVerified':sum(j[0] in football_prior_scores and previous_checks.get(j[0],{}).get('status')=='ok' for j in prior_jobs),'previousSeasonAttempts':len(prior_jobs)+len(scores24_prior_jobs),'basketballScores24PriorAttempts':len(scores24_prior_jobs),'basketballScores24PriorVerified':sum(previous_checks.get(k,{}).get('status')=='ok' for k in scores24_prior_jobs),'previousSeasonVerified':sum(previous_checks.get(j[0],{}).get('status')=='ok' for j in prior_jobs),'previousSeasonTargetKeys':len(prior_scores),'previousSeasonTargetSides':sum(prior_scores.values()),'previousSeasonChecks':[{'tableKey':j[0],'requestedSeason':j[2],'targetSides':prior_scores[j[0]],'status':previous_checks.get(j[0],{}).get('status'),'checkedAt':previous_checks.get(j[0],{}).get('checkedAt'),'sourceCheckedAt':previous_checks.get(j[0],{}).get('sourceCheckedAt')} for j in prior_jobs]},'errors':errors};save(OUT/'enrichment-health.json',report);print(json.dumps(report,ensure_ascii=False),flush=True);return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=130);p.add_argument('--recent',action='store_true');p.add_argument('--hourly-odds',action='store_true');a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.seconds,a.recent,a.hourly_odds)
  else:print('Skipped: another sports writer is active; retained saved snapshots',flush=True)
