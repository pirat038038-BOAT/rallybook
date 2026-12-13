"""Optional Badminton API free yesterday-results fallback.
Official documented endpoint; never invent times, scores, players or odds.
"""
import datetime as dt,hashlib,json,os,pathlib,re,urllib.request,urllib.error,urllib.parse
import runpy
from email.utils import parsedate_to_datetime
LIFECYCLE=runpy.run_path(str(pathlib.Path(__file__).with_name('api-lifecycle.py')))
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
URL='https://api.badmintonapi.com/v1/results/yesterday'
PROVIDER='Badminton API'
CATEGORIES={'MS':('men','singles',1),'WS':('women','singles',1),'MD':('men','doubles',2),'WD':('women','doubles',2),'XD':('mixed','doubles',2)}
def player_name(value):
 if not isinstance(value,str):return ''
 name=' '.join(value.split())
 if not 3<=len(name)<=100 or not any(c.isalpha() for c in name) or any(c in name for c in '/\\<>') or name.casefold() in ('unknown','bye','tbd','tba','not available','n/a','null','none','ไม่ระบุ','ไม่มีข้อมูล'):return ''
 return name
def validated_result(x):
 sets=x['sets'];games=x['games'];winner=x['winner']
 if type(winner) is not int or winner not in (1,2) or not isinstance(sets,list) or len(sets)!=2 or any(type(v) is not int for v in sets) or sets[winner-1]!=2 or sets[2-winner] not in (0,1):raise ValueError('Invalid result')
 if not isinstance(games,list) or len(games) not in (2,3):raise ValueError('Missing complete game scores')
 wins=[0,0]
 for g in games:
  if not isinstance(g,list) or len(g)!=2 or any(type(v) is not int or v<0 for v in g) or max(wins)==2:raise ValueError('Invalid game')
  hi,lo=max(g),min(g)
  if not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):raise ValueError('Invalid game')
  wins[int(g[1]>g[0])]+=1
 if wins!=sets:raise ValueError('Game/result disagreement')
 return sets,games,winner

def normalize(x,now):
 if not isinstance(x,dict):raise ValueError('Invalid result row shape')
 if x.get('status')!='finished' or x.get('team_event') is not False:raise ValueError('Not a confirmed individual event')
 mid=x['id']
 if not isinstance(mid,str) or not re.fullmatch(r'ev_[A-Za-z0-9_-]{1,80}',mid):raise ValueError('Invalid event id')
 category=x['discipline']
 if not isinstance(category,str):raise ValueError('Invalid discipline type')
 gender,discipline,n=CATEGORIES[category]
 raw_start=x['start']
 if not isinstance(raw_start,str):raise ValueError('Invalid start type')
 start=dt.datetime.fromisoformat(raw_start.replace('Z','+00:00'))
 if start.tzinfo is None or start>now:raise ValueError('Missing actual scheduled start instant')
 start=start.astimezone(TZ)
 def side(v):
  if not isinstance(v,dict):raise ValueError('Invalid side shape')
  p=v['players']
  if not isinstance(p,list) or len(p)!=n:raise ValueError('Invalid side count')
  ids=[];names=[]
  for person in p:
   if not isinstance(person,dict):raise ValueError('Invalid participant shape')
   i,name=person['id'],person['name']
   if not isinstance(i,str) or not re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',i) or not player_name(name):raise ValueError('Missing participant identity')
   ids.append(i);names.append(player_name(name))
  if len(set(ids))!=n:raise ValueError('Repeated participant')
  return ids,names
 ai,an=side(x['side1']);bi,bn=side(x['side2'])
 if set(ai)&set(bi):raise ValueError('Overlapping participants')
 tour=x['tournament']
 if not isinstance(tour,dict):raise ValueError('Invalid tournament shape')
 name=tour['name']
 if not isinstance(name,str) or not name.strip() or not isinstance(tour['id'],str) or not re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',tour['id']):raise ValueError('Unknown tournament')
 sets,games,winner=validated_result(x)
 return dict(id='badmintonapi-badminton-'+mid,provider=PROVIDER,source='https://api.badmintonapi.com/v1/events/'+mid,checkedAt=now.isoformat(),date=start.date().isoformat(),time=start.strftime('%H:%M'),start=start.isoformat(),a=' / '.join(an),b=' / '.join(bn),aId='+'.join(sorted(ai)),bId='+'.join(sorted(bi)),competition=name,sourceTournamentId=tour['id'],sourcePlayers=sorted([{'id':i,'name':n} for i,n in zip(ai+bi,an+bn)],key=lambda p:p['id']),gender=gender,discipline=discipline,country='',round='',status='completed',statusDetail='finished',score=list(map(str,sets)),winner=winner,periodScores=[[str(g[i]) for g in games] for i in (0,1)],prices=[None,None],priceQuotes=[],sourceContexts=[])
def participant_shapes(x):
 # Fixed type buckets only; do not expose names, IDs or upstream keys.
 counts={}
 for key in ('side1','side2'):
  side=x.get(key) if isinstance(x,dict) else None
  players=side.get('players') if isinstance(side,dict) else None
  if not isinstance(players,list):continue
  for p in players:
   kind='object' if isinstance(p,dict) else 'string' if isinstance(p,str) else 'null' if p is None else 'boolean' if isinstance(p,bool) else 'number' if isinstance(p,(int,float)) else 'array' if isinstance(p,list) else 'other'
   counts[kind]=counts.get(kind,0)+1
 return counts

def result_tournament_id(tour):
 # A stable provider tournament ID is enough to CHECK an independently
 # fetched detail, not enough to publish an unverified tournament name.
 if isinstance(tour,dict):
  name=tour.get('name')
  if name not in (None,'') and (not isinstance(name,str) or not name.strip()):return None
  ident=tour.get('id')
 else:ident=tour
 return ident if isinstance(ident,str) and re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',ident) else None

def detail_participant_reference(p):
 # Only a stable provider ID may stand in for a missing name. An explicit
 # invalid name is not repaired, and an ID string is never treated as a name.
 if isinstance(p,dict):
  ident=p.get('id');name=p.get('name')
  if not isinstance(ident,str) or not re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',ident):return None
  if name not in (None,'') and not player_name(name):return None
  return (ident,player_name(name))
 if isinstance(p,str):
  if re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',p):return (p,'')
  if player_name(p):return (None,player_name(p))
 return None

def detail_tournament_label(tour):
 # A human-readable title can corroborate an independently fetched event,
 # but is never a provider ID or a standalone calendar/player binding.
 if not isinstance(tour,str) or any(c in tour for c in '\r\n\t/\\<>'):return None
 label=' '.join(tour.split()).casefold()
 if not 5<=len(label)<=160 or label.startswith(('tr_','ev_','pl_')) or label in ('not available','not disclosed','unknown tournament','unknown event','no data','not applicable','ไม่มีข้อมูล','ไม่ระบุ'):return None
 if sum(any(c.isalpha() for c in word) for word in label.split())<2:return None
 return label

def detail_eligibility(x,now,days):
 # Fixed reason labels only; never report raw player names, IDs or values.
 if not isinstance(x,dict):return 'row_shape'
 if x.get('status')!='finished' or x.get('team_event') is not False:return 'not_individual_finished'
 if not isinstance(x.get('id'),str) or not re.fullmatch(r'ev_[A-Za-z0-9_-]{1,80}',x['id']):return 'event_id'
 category=x.get('discipline')
 if not isinstance(category,str) or category not in CATEGORIES:return 'discipline'
 try:stamp=dt.datetime.fromisoformat(x['start'].replace('Z','+00:00'))
 except (KeyError,ValueError,TypeError,AttributeError):return 'start_format'
 if stamp.tzinfo is None:return 'start_timezone'
 if stamp.astimezone(dt.timezone.utc).date()!=now.astimezone(dt.timezone.utc).date()-dt.timedelta(days=1):return 'outside_yesterday_utc'
 if stamp.astimezone(TZ).date().isoformat() not in days:return 'outside_local_window'
 try:sides=[x[k]['players'] for k in ('side1','side2')]
 except (KeyError,TypeError,AttributeError):return 'side_shape'
 n=CATEGORIES[category][2]
 if not all(isinstance(p,list) and len(p)==n for p in sides):return 'side_count'
 try:validated_result(x)
 except KeyError:return 'missing_score_field'
 except (TypeError,AttributeError):return 'invalid_score_type'
 except ValueError as e:
  return {'Invalid result':'invalid_match_score','Missing complete game scores':'incomplete_games','Invalid game':'invalid_game_score','Game/result disagreement':'game_result_disagreement'}.get(str(e),'invalid_score_value')
 tour=x.get('tournament')
 if not result_tournament_id(tour) and not detail_tournament_label(tour):return 'tournament_identity'
 incomplete_tournament=not isinstance(tour,dict) or tour.get('name') in (None,'')
 incomplete_player=any(isinstance(v,str) or isinstance(v,dict) and v.get('name') in (None,'') for p in sides for v in p)
 if not incomplete_tournament and not incomplete_player:return 'no_string_participant'
 refs=[detail_participant_reference(v) for p in sides for v in p]
 if any(v is None for v in refs):return 'participant_identity'
 ids=[v[0] for v in refs if v[0] is not None]
 if len(ids)!=len(set(ids)):return 'participant_identity'
 return 'eligible'

def detail_candidate(x,now,days):
 return detail_eligibility(x,now,days)=='eligible'

def detail_attempt_key(row):
 # Persist only a hash of the provider event ID, never the raw candidate.
 return hashlib.sha256(row['id'].encode('utf-8')).hexdigest()

def detail_attempt_selection(candidates,attempts,now):
 # Give never-attempted events priority; retry failures only after six hours.
 # The global two-hour slot cooldown remains independent.
 valid={}
 for key,value in attempts.items():
  try:
   if not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{64}',key):continue
   stamp=dt.datetime.fromisoformat(value)
   if stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<dt.timedelta(days=1):valid[key]=stamp
  except (TypeError,ValueError):continue
 eligible=[]
 for row in candidates:
  key=detail_attempt_key(row);stamp=valid.get(key)
  if stamp is None or now-stamp>=dt.timedelta(hours=6):eligible.append((stamp.timestamp() if stamp else 0,key,row))
 eligible.sort(key=lambda item:(item[0],item[1]))
 retained={k:v.isoformat() for k,v in sorted(valid.items(),key=lambda item:item[1],reverse=True)[:1000]}
 return eligible[0][2] if eligible else None,retained,len(eligible)

def detail_shape_counts(detail):
 # Fixed categories only: never expose raw provider values or arbitrary keys.
 counts={}
 for key in ('side1','side2'):
  side=detail.get(key) if isinstance(detail,dict) else None
  players=side.get('players') if isinstance(side,dict) else None
  if not isinstance(players,list):counts['invalid_side_container']=counts.get('invalid_side_container',0)+1;continue
  for p in players:
   ref=detail_participant_reference(p)
   kind=('object_id_and_name' if ref[1] else 'object_id_only') if isinstance(p,dict) and ref else 'invalid_object' if isinstance(p,dict) else ('provider_player_id' if ref[0] else 'name_string') if isinstance(p,str) and ref else 'invalid_string' if isinstance(p,str) else 'other_type'
   counts[kind]=counts.get(kind,0)+1
 tour=detail.get('tournament') if isinstance(detail,dict) else None
 tour_shape='object_id_and_name' if isinstance(tour,dict) and result_tournament_id(tour) and tour.get('name') else 'provider_id_reference' if result_tournament_id(tour) else 'title_candidate' if detail_tournament_label(tour) else 'other'
 return {'participantTypes':counts,'tournamentShape':tour_shape}

def recover_result_detail(original,payload,now,days,reference=None,diagnostics=None,tournament_cache=None):
 # The documented individual-event endpoint is free for yesterday.
 # Accept only a complete, independently normalized result for the same
 # source event with matching time, tournament, category, and game scores.
 observed=dt.datetime.fromisoformat(payload['meta']['as_of'].replace('Z','+00:00'))
 if observed.tzinfo is None or observed>now+dt.timedelta(seconds=15) or now-observed>dt.timedelta(hours=2):raise ValueError('Unverified detail timestamp')
 detail=payload['data']
 if diagnostics is not None:diagnostics.update(detail_shape_counts(detail))
 # Resolve exact stable provider IDs only, using the existing validated
 # reference index. Never associate a name-only detail with a search hit.
 detail,proofs=resolve_reference_players(detail,reference or {})
 # Detail may also supply an exact tournament ID with no name. Resolve
 # only independently observed, unique provider calendar editions.
 detail,tournament_proof=tournament_reference(detail,tournament_cache,observed)
 if diagnostics is not None:
  diagnostics['tournamentReferenceResolved']=tournament_proof is not None
  diagnostics['referenceResolvedParticipants']=len(proofs)
 row=normalize(detail,observed)
 if tournament_proof:row['tournamentIdentityEvidence']=tournament_proof
 if proofs:row['playerIdentityEvidence']=sorted(proofs,key=lambda p:(p['side'],p['id']))
 if not detail_candidate(original,now,days) or row['date'] not in days:raise ValueError('Unverified detail scope')
 if any(original.get(k)!=detail.get(k) for k in ('id','discipline','status','team_event','sets','games','winner')):raise ValueError('Conflicting detail result')
 original_tour=original.get('tournament')
 original_id=result_tournament_id(original_tour)
 if original_id is not None:
  if original_id!=detail['tournament']['id']:raise ValueError('Conflicting detail tournament')
  # A supplied title is an independent claim, even with a matching ID.
  # Do not silently replace a contradictory explicit or calendar title.
  if isinstance(original_tour,dict) and original_tour.get('name') not in (None,''):
   title=lambda v:' '.join(v.split()).casefold()
   if title(original_tour['name'])!=title(detail['tournament']['name']):raise ValueError('Conflicting detail tournament')
 else:
  label=detail_tournament_label(original_tour)
  if not label or label!=detail_tournament_label(detail['tournament']['name']):raise ValueError('Conflicting detail tournament')
  if tournament_proof:
   row['tournamentIdentityEvidence']=dict(tournament_proof,sourceMatchId=row['id'],associationBasis='exact_event_detail_id_calendar_title_and_result')
  else:
   row['tournamentIdentityEvidence']={'provider':PROVIDER,'source':row['source'],'checkedAt':row['checkedAt'],'sourceMatchId':row['id'],'sourceTournamentId':row['sourceTournamentId'],'associationBasis':'exact_event_detail_id_title_and_result'}
 if dt.datetime.fromisoformat(original['start'].replace('Z','+00:00'))!=dt.datetime.fromisoformat(detail['start'].replace('Z','+00:00')):raise ValueError('Conflicting detail start')
 for k in ('side1','side2'):
  # Match each explicit member in the same side exactly to an ID or
  # complete name; require a unique one-to-one association, not initials.
  remaining=list(detail[k]['players'])
  for p in original[k]['players']:
   ref=detail_participant_reference(p)
   if ref is None:raise ValueError('Conflicting detail participant')
   ident,name=ref
   if ident is not None:
    matches=[v for v in remaining if ident==v['id'] and (not name or name==player_name(v['name']))]
   else:
    matches=[v for v in remaining if name.casefold()==player_name(v['name']).casefold()]
   if len(matches)!=1:raise ValueError('Conflicting detail participant')
   remaining.remove(matches[0])
 # Validate original score types too (Python otherwise equates bool and int).
 normalize(dict(original,side1=detail['side1'],side2=detail['side2'],tournament=detail['tournament']),observed)
 row['fieldEvidence']={k:{'provider':PROVIDER,'source':row['source'],'checkedAt':row['checkedAt'],'sourceMatchId':row['id']} for k in ('periodScores','discipline','gender')}
 return row

def detail_failure_reason(exc):
 # Only fixed categories, not arbitrary exception messages or payload values.
 if isinstance(exc,urllib.error.HTTPError):return 'http_error'
 if isinstance(exc,KeyError):return 'missing_detail_field'
 if isinstance(exc,(TypeError,AttributeError)):return 'invalid_detail_field_type'
 if isinstance(exc,ValueError):
  return {'Unverified detail timestamp':'unverified_timestamp','Unverified detail scope':'scope_mismatch','Conflicting detail result':'result_mismatch','Conflicting detail tournament':'tournament_mismatch','Conflicting detail start':'start_mismatch','Conflicting detail participant':'participant_mismatch','Invalid participant shape':'detail_participant_shape','Missing participant identity':'detail_participant_identity','Invalid result row shape':'detail_row_shape','Missing complete game scores':'detail_missing_games','Invalid game':'detail_invalid_game','Game/result disagreement':'detail_game_result_mismatch','Invalid result':'detail_invalid_result'}.get(str(exc),'invalid_detail_value')
 if isinstance(exc,OSError):return 'connection_error'
 return 'detail_unavailable'

def player_reference_index(cache,now):
 # A search hit is not a verified alias for the search query. However, the
 # provider's own explicitly reported stable ID can identify its own player.
 # Never bind by matching the query string, name or search score alone.
 index={};conflicts=set()
 if not isinstance(cache,dict) or cache.get('schema')!=1 or not isinstance(cache.get('playerSearch'),dict):return {}
 for entry in cache['playerSearch'].values():
  if not isinstance(entry,dict) or entry.get('source')!=SEARCH_URL or entry.get('bindingStatus')!='unverified_candidates' or not isinstance(entry.get('candidates'),list):continue
  try:
   stamp=dt.datetime.fromisoformat(entry['checkedAt'])
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(days=7):continue
  except (KeyError,TypeError,ValueError):continue
  for p in entry['candidates']:
   if not isinstance(p,dict):continue
   ident=p.get('id');name=player_name(p.get('name'))
   if not isinstance(ident,str) or not re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',ident) or not name:continue
   if ident in conflicts:continue
   if ident in index and index[ident]['name']!=name:
    conflicts.add(ident);index.pop(ident);continue
   if ident not in index or stamp>dt.datetime.fromisoformat(index[ident]['checkedAt']):
    index[ident]={'id':ident,'name':name,'source':SEARCH_URL,'checkedAt':stamp.isoformat()}
 return index

def resolve_reference_players(x,reference):
 # Resolve only exact provider IDs (strings or ID-only objects), and
 # require complete identity on both sides before normalizing the result.
 if not isinstance(x,dict):return x,[]
 sides={};proofs=[]
 for key in ('side1','side2'):
  v=x.get(key)
  if not isinstance(v,dict) or not isinstance(v.get('players'),list):return x,[]
  players=[]
  for p in v['players']:
   identity=detail_participant_reference(p)
   ident=identity[0] if identity and not identity[1] else None
   if ident is not None and ident in reference:
    ref=reference[ident]
    players.append({'id':ident,'name':ref['name']})
    proofs.append(dict(ref,side=key,associationBasis='exact_provider_player_id'))
   else:players.append(p)
  sides[key]=dict(v,players=players)
 return dict(x,**sides),proofs

def normalize_with_reference(x,now,reference):
 prepared,proofs=resolve_reference_players(x,reference)
 row=normalize(prepared,now)
 if proofs:row['playerIdentityEvidence']=sorted(proofs,key=lambda p:(p['side'],p['id']))
 return row

def tournament_reference(row,cache,now):
 # A summary may contain a stable tournament reference rather than a
 # complete object. Resolve only an explicit same-provider ID, never a
 # name-only match, and only against a unique current calendar edition.
 if not isinstance(row,dict) or not isinstance(cache,dict) or cache.get('schema')!=1:return row,None
 raw=row.get('tournament')
 if isinstance(raw,dict):
  if raw.get('name') not in (None,''):return row,None
  ident=raw.get('id')
 else:ident=raw
 if not isinstance(ident,str) or not re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',ident):return row,None
 try:
  start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
  if start.tzinfo is None or start>now:return row,None
  day=start.astimezone(TZ).date()
 except (KeyError,ValueError,TypeError,AttributeError):return row,None
 seasons=cache.get('seasons')
 if not isinstance(seasons,dict):return row,None
 matches=[]
 for season in seasons.values():
  if not isinstance(season,dict) or not isinstance(season.get('events'),list):continue
  matches.extend(e for e in season['events'] if isinstance(e,dict) and e.get('id')=='badmintonapi-'+ident)
 if len(matches)!=1:return row,None
 e=matches[0]
 try:
  stamp=dt.datetime.fromisoformat(e['observedAt'])
  if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24):return row,None
  if e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar' or e.get('retainedPrevious') is not False or e.get('dateStatus')!='confirmed_range':return row,None
  if not calendar_date(e['from'])<=day<=calendar_date(e['to']):return row,None
  name=e['name']
  if not isinstance(name,str) or not name.strip():return row,None
 except (KeyError,TypeError,ValueError,AttributeError):return row,None
 proof={'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'sourceTournamentId':ident,'associationBasis':'exact_provider_tournament_id_and_confirmed_date_range'}
 return dict(row,tournament={'id':ident,'name':name.strip()}),proof

def collect(now,days,fetch=None,enabled=None,detail_candidates=None,player_reference=None,tournament_cache=None):
 key=os.environ.get('BADMINTONAPI_FREE_KEY','')
 approved=os.environ.get('BADMINTONAPI_PUBLICATION_APPROVED')=='true'
 if enabled is None:enabled=bool(key.strip()) and approved
 report={'provider':PROVIDER,'date':None,'matches':0,'source':URL,'scope':'yesterday UTC results only'}
 if not enabled:return [],dict(report,status='not_configured',configuration={'credentialPresent':bool(key.strip()),'publicationApproved':approved})
 def network():
  if not LIFECYCLE['request_allowed']('badmintonapi',os.environ,dt.datetime.now(dt.timezone.utc)):
   raise Deferred('Lifecycle policy deferred request')
  req=urllib.request.Request(URL,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
  with urllib.request.urlopen(req,timeout=7) as res:body=res.read(5000001)
  if len(body)>5000000:raise ValueError('Response too large')
  return json.loads(body)
 try:
  p=(fetch or network)();data=p['data'];meta=p['meta']
  if not isinstance(data,list) or not isinstance(meta,dict):raise ValueError('Wrong response schema')
  observed=dt.datetime.fromisoformat(meta['as_of'].replace('Z','+00:00'))
  if observed.tzinfo is None or observed>now+dt.timedelta(seconds=15) or now-observed>dt.timedelta(hours=2):raise ValueError('Response timestamp not current')
 except Deferred as e:return [],dict(report,status='deferred',error=str(e))
 except urllib.error.HTTPError as e:return [],dict(report,status='failed',error='HTTP '+str(e.code))
 except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:return [],dict(report,status='failed',error=type(e).__name__)
 rows={};conflicts=set();rejected=0;outside=0;reasons={};seen_counts={};shapes={};string_types={}
 prepared=[tournament_reference(x,tournament_cache,observed) for x in data]
 tournament_shapes={}
 for x in data:
  raw=x.get('tournament') if isinstance(x,dict) else None
  if isinstance(raw,dict):
   kind='object_with_id_and_name' if isinstance(raw.get('id'),str) and re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',raw['id']) and isinstance(raw.get('name'),str) and raw['name'].strip() else 'object_with_id_only' if isinstance(raw.get('id'),str) and re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',raw['id']) and raw.get('name') in (None,'') else 'other_object'
  else:kind='provider_tournament_id' if isinstance(raw,str) and re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',raw) else 'detail_title_candidate' if detail_tournament_label(raw) else 'other_string' if isinstance(raw,str) else 'missing_or_null' if raw is None else 'other_type'
  tournament_shapes[kind]=tournament_shapes.get(kind,0)+1
 for x,tournament_proof in prepared:
  try:
   row=normalize_with_reference(x,observed,player_reference) if player_reference else normalize(x,observed)
   mid=row['id']
   if tournament_proof:row['tournamentIdentityEvidence']=tournament_proof
   if row['date'] not in days:outside+=1
   if mid in conflicts:raise ValueError('Conflicting ID')
   # Different recovery provenance is not a different match observation.
   # Require every substantive normalized field to match, then prefer
   # the directly supplied identities over cached reconstructions.
   evidence_keys={'tournamentIdentityEvidence','playerIdentityEvidence'}
   comparable=lambda r:{k:v for k,v in r.items() if k not in evidence_keys}
   if mid in rows and comparable(rows[mid])!=comparable(row):
    # Quarantine every observation for this ID, including prior exact repeats.
    # The conflicting new row is counted by the exception handler below.
    conflicts.add(mid);rows.pop(mid)
    prior=seen_counts.pop(mid);rejected+=prior
    reasons['conflicting_source_id']=reasons.get('conflicting_source_id',0)+prior
    raise ValueError('Conflicting ID')
   if mid in rows:
    # Preserve the proof of whichever reconstruction remains necessary.
    for k in evidence_keys:
     if k not in rows[mid] or k not in row:row.pop(k,None)
   rows[mid]=row;seen_counts[mid]=seen_counts.get(mid,0)+1
  except (ValueError,TypeError,KeyError,AttributeError) as e:
   rejected+=1
   # Report only a fixed vocabulary, never raw upstream values or errors.
   reason='malformed_field'
   if isinstance(e,KeyError):
    field=e.args[0] if e.args else None
    reason={'discipline':'missing_or_unknown_discipline','start':'missing_start','tournament':'missing_tournament','side1':'missing_side','side2':'missing_side','sets':'missing_match_score','games':'missing_game_scores','winner':'missing_winner','players':'missing_players','id':'missing_id','name':'missing_name'}.get(field,'missing_or_unknown_field') if isinstance(field,str) else 'missing_or_unknown_field'
   elif isinstance(e,ValueError):
    reason={'Not a confirmed individual event':'not_confirmed_individual_event','Invalid event id':'invalid_event_id','Missing actual scheduled start instant':'unverified_start','Invalid side count':'invalid_side_count','Missing participant identity':'invalid_participant_identity','Repeated participant':'repeated_participant','Overlapping participants':'overlapping_participants','Unknown tournament':'invalid_tournament','Invalid result':'invalid_match_result','Missing complete game scores':'missing_or_incomplete_games','Invalid game':'invalid_game_score','Game/result disagreement':'game_result_disagreement','Invalid result row shape':'invalid_row_shape','Invalid discipline type':'invalid_discipline_type','Invalid start type':'invalid_start_type','Invalid side shape':'invalid_side_shape','Invalid participant shape':'invalid_participant_shape','Invalid tournament shape':'invalid_tournament_shape','Conflicting ID':'conflicting_source_id'}.get(str(e),'invalid_field_value')
   reasons[reason]=reasons.get(reason,0)+1
   if reason=='invalid_participant_shape':
    for kind,count in participant_shapes(x).items():shapes[kind]=shapes.get(kind,0)+count
    for side in ('side1','side2'):
     v=x.get(side) if isinstance(x,dict) else None
     if not isinstance(v,dict) or not isinstance(v.get('players'),list):continue
     for p in v['players']:
      if isinstance(p,str):
       kind='provider_player_id' if re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',p) else 'other_string'
       string_types[kind]=string_types.get(kind,0)+1
 # Detect duplicates even when one observation lies outside the requested days.
 if detail_candidates is not None:
  # Do not recover a rejected source ID when another observation exists.
  counts={}
  for x in data:
   if isinstance(x,dict) and isinstance(x.get('id'),str):counts[x['id']]=counts.get(x['id'],0)+1
  eligibility={}
  for x,_ in prepared:
   ident=x.get('id') if isinstance(x,dict) else None
   if isinstance(ident,str) and 'badmintonapi-badminton-'+ident in rows:continue
   reason='duplicate_event_observation' if isinstance(ident,str) and counts[ident]!=1 else detail_eligibility(x,observed,days)
   if reason=='eligible':detail_candidates.append(x)
   eligibility[reason]=eligibility.get(reason,0)+1
  report['detailEligibilityReasons']=dict(sorted(eligibility.items()))
  report['namedTournamentDetailCandidates']=sum(bool(detail_tournament_label(x.get('tournament'))) for x in detail_candidates)
 accepted=[r for r in rows.values() if r['date'] in days]
 incomplete=bool(meta.get('next_cursor')) or (type(meta.get('total')) is int and meta['total']>len(data)) or (type(meta.get('total_pages')) is int and meta['total_pages']>1)
 return accepted,dict(report,status='partial' if rejected or incomplete else 'ok',matches=len(accepted),received=len(data),rejected=rejected,rejectionReasons=dict(sorted(reasons.items())),rejectedParticipantTypes=dict(sorted(shapes.items())),rejectedParticipantStringTypes=dict(sorted(string_types.items())),referenceRecoveredMatches=sum(bool(r.get('playerIdentityEvidence')) for r in accepted),tournamentReferenceShapes=dict(sorted(tournament_shapes.items())),tournamentReferenceResolvedObservations=sum(p is not None for _,p in prepared),tournamentReferenceRecoveredMatches=sum(bool(r.get('tournamentIdentityEvidence')) for r in accepted),detailCandidateMatches=len(detail_candidates) if detail_candidates is not None else None,conflictingIds=len(conflicts),paginationIncomplete=incomplete,outsideWindow=outside,checkedAt=observed.isoformat())


# Free results and calendar share a conservative persistent local UTC quota.
ROOT=pathlib.Path(__file__).resolve().parents[1]
CALENDAR=ROOT/'dist/badminton-season-calendar.json'
LEDGER=ROOT/'data/badmintonapi-free-quota.json'
CALENDAR_URL='https://api.badmintonapi.com/v1/calendar'
FREE_CAP=45
def read_json(path,default):
 return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default
def save_json(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8');tmp.replace(path)
class Deferred(Exception):pass
def quota_state(path,now):
 day=now.astimezone(dt.timezone.utc).date().isoformat()
 state=read_json(path,{'date':day,'attempts':0})
 if not isinstance(state,dict) or type(state.get('attempts')) is not int or state['attempts']<0 or not isinstance(state.get('date'),str) or dt.date.fromisoformat(state['date'])>dt.date.fromisoformat(day):raise ValueError('Invalid quota ledger')
 until=None
 if 'cooldownUntil' in state:
  until=dt.datetime.fromisoformat(state['cooldownUntil'])
  if until.tzinfo is None:raise ValueError('Invalid cooldown timezone')
 return day,state,until
def reserve(path,now,paced=False):
 day,state,until=quota_state(path,now)
 if until is not None and until>now:raise Deferred('Provider cooldown until '+until.isoformat())
 count=state['attempts'] if state['date']==day else 0
 if count>=FREE_CAP:raise Deferred('Local free daily quota reserved')
 # Persist the UTC-hour usage as well as the daily total. Frequent manual
 # or shared refreshes cannot exhaust tomorrow's remaining hourly allocation.
 hour=now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H')
 hourly=state.get('hourAttempts',0) if state.get('hour')==hour else 0
 if type(hourly) is not int or hourly<0:raise ValueError('Invalid hourly quota ledger')
 if paced:
  ceiling=FREE_CAP*(now.astimezone(dt.timezone.utc).hour+1)//24
  if count>=ceiling:raise Deferred('Local paced daily quota reserved for later hours')
  if hourly>=2:raise Deferred('Local hourly request limit reached')
 save_json(path,{'date':day,'attempts':count+1,'hour':hour,'hourAttempts':hourly+1})
 return count+1
def record_backoff(path,now,retry_after=None,daily_exhausted=False):
 day,state,previous=quota_state(path,now)
 until=now+dt.timedelta(hours=2)
 if daily_exhausted:
  until=max(until,dt.datetime.combine(now.astimezone(dt.timezone.utc).date()+dt.timedelta(days=1),dt.time.min,tzinfo=dt.timezone.utc))
 if isinstance(retry_after,str):
  try:
   hinted=now+dt.timedelta(seconds=int(retry_after)) if retry_after.isdecimal() else parsedate_to_datetime(retry_after)
   if hinted.tzinfo is not None:until=max(until,hinted)
  except (ValueError,TypeError,OverflowError):pass
 if previous is not None:until=max(previous,until)
 record={'date':day,'attempts':state['attempts'] if state['date']==day else 0,'cooldownUntil':until.astimezone(dt.timezone.utc).isoformat()}
 if state['date']==day and 'hour' in state:record.update(hour=state['hour'],hourAttempts=state.get('hourAttempts',0))
 save_json(path,record)
 return until
def calendar_date(value):
 if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('Calendar requires actual dates')
 return dt.date.fromisoformat(value)
def calendar_events(payload,year,now):
 meta=payload['meta'];data=payload['data']
 observed=dt.datetime.fromisoformat(meta['as_of'].replace('Z','+00:00'))
 if observed.tzinfo is None or observed>now or now-observed>dt.timedelta(hours=2) or not isinstance(data,list):raise ValueError('Calendar response not current')
 # The free collector cannot assume it can retrieve all subsequent pages.
 # Accept independently validated entries, but never claim complete coverage.
 incomplete=bool(meta.get('next_cursor')) or (type(meta.get('total')) is int and meta['total']>len(data)) or (type(meta.get('total_pages')) is int and meta['total_pages']>1)
 rows={};rejected=0;conflicts=set();reasons={}
 for raw in data:
  try:
   mid=raw['id'];name=raw['name']
   if not isinstance(mid,str) or not re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',mid) or not isinstance(name,str) or not name.strip():raise ValueError('Invalid calendar identity')
   # The documented endpoint permits an unknown end or no dates at all.
   # Preserve metadata independently, but never count an uncertain interval
   # as an active tournament or generate a fictitious end date.
   start=calendar_date(raw['start']) if raw.get('start') not in (None,'') else None
   end=calendar_date(raw['end']) if raw.get('end') not in (None,'') else None
   if start and start.year!=year:raise ValueError('Wrong season')
   if end and end.year not in (year,year+1):raise ValueError('Wrong season end')
   if start and end and (end<start or (end-start).days>60):raise ValueError('Invalid calendar interval')
   status=raw.get('status')
   if status not in ('finished','in_progress','upcoming','unknown'):raise ValueError('Invalid calendar status')
   event={'id':'badmintonapi-'+mid,'name':name.strip(),'from':start.isoformat() if start else None,'to':end.isoformat() if end else None,'dateStatus':'confirmed_range' if start and end else 'incomplete_dates','country':raw.get('country') if isinstance(raw.get('country'),str) else '', 'city':raw.get('city') if isinstance(raw.get('city'),str) else '', 'level':raw.get('level') if raw.get('level') in ('senior','junior','para') else '', 'status':status,'source':'https://badmintonapi.com/documentation/calendar','provider':PROVIDER,'aliases':[name.strip()]}
   if isinstance(raw.get('series'),str):event['series']=raw['series']
   if type(raw.get('elevation_m')) in (int,float) and -500<=raw['elevation_m']<=9000:event['elevationM']=raw['elevation_m']
   if type(raw.get('prize_money')) is int and raw['prize_money']>=0:event['prizeMoney']=raw['prize_money']
   venue=raw.get('venue')
   if isinstance(venue,dict) and isinstance(venue.get('name'),str):event['venue']=venue['name']
   if mid in conflicts:raise ValueError('Duplicate tournament ID')
   if mid in rows and rows[mid]!=event:conflicts.add(mid);rows.pop(mid);raise ValueError('Conflicting tournament ID')
   rows[mid]=event
  except (KeyError,TypeError,ValueError,AttributeError) as e:
   rejected+=1;reason=str(e) if isinstance(e,ValueError) and str(e) in ('Invalid calendar identity','Wrong season','Wrong season end','Invalid calendar interval','Calendar requires actual dates','Invalid calendar status','Duplicate tournament ID','Conflicting tournament ID') else type(e).__name__
   reasons[reason]=reasons.get(reason,0)+1
 events=sorted(rows.values(),key=lambda e:(e['from'] or '9999-12-31',e['id']))
 for event in events:event['observedAt']=observed.isoformat();event['retainedPrevious']=False
 return {'checkedAt':observed.isoformat(),'events':events,'rejected':rejected,'rejectionReasons':reasons,'received':len(data),'paginationIncomplete':incomplete,'conflictingIds':len(conflicts),'incompleteDates':sum(e['dateStatus']!='confirmed_range' for e in events)}
CATALOG_URLS={'countries':'https://api.badmintonapi.com/v1/countries','series':'https://api.badmintonapi.com/v1/series'}
def catalog_entries(payload,kind,now):
 meta=payload['meta'];data=payload['data']
 observed=dt.datetime.fromisoformat(meta['as_of'].replace('Z','+00:00'))
 if observed.tzinfo is None or observed>now or now-observed>dt.timedelta(hours=6,minutes=5) or not isinstance(data,list):raise ValueError('Catalog response timestamp or schema invalid')
 if meta.get('next_cursor') or (type(meta.get('total')) is int and meta['total']>len(data)) or (type(meta.get('total_pages')) is int and meta['total_pages']>1):raise ValueError('Incomplete reference catalog')
 result={}
 def count(v):return type(v) is int and v>=0
 for raw in data:
  ident=raw['code' if kind=='countries' else 'series'];name=raw['name']
  if not isinstance(ident,str) or not re.fullmatch(r'[A-Z]{3}' if kind=='countries' else r'[a-z0-9][a-z0-9_-]{0,120}',ident) or not isinstance(name,str) or not name.strip():raise ValueError('Invalid catalog identity')
  row={'id':ident,'name':name.strip()}
  fields=('players','active_players','first_year','titles') if kind=='countries' else ('first_year','last_year','editions')
  for field in fields:
   value=raw.get(field)
   if value is not None:
    if not count(value):raise ValueError('Invalid catalog statistic')
    row[field]=value
  if kind=='countries':
   if row.get('active_players',0)>row.get('players',float('inf')):raise ValueError('Invalid country counts')
   by=raw.get('titles_by_discipline')
   if by is not None:
    if not isinstance(by,dict) or any(k not in CATEGORIES or not count(v) for k,v in by.items()):raise ValueError('Invalid title counts')
    row['titles_by_discipline']=by
  elif raw.get('level') in ('senior','junior','para'):row['level']=raw['level']
  if 'first_year' in row and 'last_year' in row and row['first_year']>row['last_year']:raise ValueError('Invalid year range')
  if ident in result and result[ident]!=row:raise ValueError('Conflicting catalog ID')
  result[ident]=row
 if not result:raise ValueError('Empty reference catalog')
 return {'checkedAt':observed.isoformat(),'source':CATALOG_URLS[kind],'status':'ok','entries':sorted(result.values(),key=lambda r:r['id'])}
SEARCH_URL='https://api.badmintonapi.com/v1/search'
def search_names(rows):
 # Only individual names, never split a pair label into guessed players.
 result={}
 for r in rows:
  if r.get('sourceConflicts') or r.get('supplemental') or r.get('status') not in ('scheduled','live','completed'):continue
  if r.get('discipline')=='singles':names=[r.get('a'),r.get('b')]
  elif r.get('discipline')=='doubles' and r.get('provider')==PROVIDER:
   members=r.get('sourcePlayers')
   ids=[str(r.get(k) or '').split('+') for k in ('aId','bId')]
   expected={v for group in ids for v in group}
   if any(len(group)!=2 for group in ids) or len(expected)!=4 or not isinstance(members,list) or len(members)!=4 or not all(isinstance(m,dict) and isinstance(m.get('id'),str) and re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',m['id']) and player_name(m.get('name')) for m in members) or {m['id'] for m in members}!=expected:continue
   names=[m['name'] for m in members]
  else:continue
  for value in names:
   name=player_name(value)
   if name:result.setdefault(name.casefold(),name)
 return sorted(result.values(),key=str.casefold)
def choose_player_query(names,cache,now,attempts=None):
 candidates=[];attempts=attempts or {}
 for name in sorted({n for n in names if isinstance(n,str)},key=str.casefold):
  if not 3<=len(name)<=100:continue
  try:
   attempted=dt.datetime.fromisoformat(attempts[name.casefold()])
   if attempted.tzinfo is not None and dt.timedelta(0)<=now-attempted<dt.timedelta(hours=6):continue
  except (KeyError,TypeError,ValueError):pass
  old=cache.get(name.casefold(),{})
  try:
   stamp=dt.datetime.fromisoformat(old['checkedAt'])
   if stamp.tzinfo is None or stamp>now:raise ValueError('Invalid stamp')
   if now-stamp<dt.timedelta(days=7 if old.get('candidates') else 1):continue
   candidates.append((stamp.timestamp(),name.casefold(),name))
  except (KeyError,TypeError,ValueError):candidates.append((0,name.casefold(),name))
 return min(candidates)[2] if candidates else None
def player_search(payload,query,now):
 meta=payload['meta'];data=payload['data']
 stamp=dt.datetime.fromisoformat(meta['as_of'].replace('Z','+00:00'))
 if stamp.tzinfo is None or stamp>now or now-stamp>dt.timedelta(hours=2) or not isinstance(data,list) or len(data)>10:raise ValueError('Invalid search response')
 candidates={}
 for x in data:
  mid=x.get('id');name=x.get('name');country=x.get('country');score=x.get('score')
  if x.get('kind')!='player' or not isinstance(mid,str) or not re.fullmatch(r'pl_[A-Za-z0-9_-]{1,80}',mid) or not isinstance(name,str) or not name.strip() or len(name)>200 or type(score) not in (int,float) or not 30<=score<=100:raise ValueError('Invalid search candidate')
  if country is not None and (not isinstance(country,str) or not re.fullmatch(r'[A-Z]{3}',country)):raise ValueError('Invalid candidate country')
  row={'id':mid,'name':name.strip(),'country':country,'score':score}
  if mid in candidates and candidates[mid]!=row:raise ValueError('Conflicting player search ID')
  candidates[mid]=row
 return {'query':query,'checkedAt':stamp.isoformat(),'candidates':sorted(candidates.values(),key=lambda r:(-r['score'],r['id'])),'source':SEARCH_URL,'bindingStatus':'unverified_candidates'}
def recover_calendar_country(rows,cache,now):
 # Same provider tournament ID, exact normalized event name and observed date
 # interval only. Legacy/retained calendar records cannot establish new fields.
 events={}
 for season in cache.get('seasons',{}).values():
  if not isinstance(season,dict):continue
  for e in season.get('events',[]):
   if isinstance(e,dict) and isinstance(e.get('id'),str):events.setdefault(e['id'],[]).append(e)
 filled=0
 for row in rows:
  if row.get('provider')!=PROVIDER or row.get('country') or row.get('sourceConflicts'):continue
  ident=row.get('sourceTournamentId')
  if not isinstance(ident,str):continue
  candidates=events.get('badmintonapi-'+ident,[])
  if len(candidates)!=1:continue
  e=candidates[0]
  try:
   stamp=dt.datetime.fromisoformat(e['observedAt'])
   if stamp.tzinfo is None or stamp>now or now-stamp>dt.timedelta(hours=24):continue
   if e.get('retainedPrevious') is not False or e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar':continue
   if not calendar_date(e['from'])<=calendar_date(row['date'])<=calendar_date(e['to']):continue
   if ' '.join(e['name'].split()).casefold()!=' '.join(row['competition'].split()).casefold():continue
   country=e.get('country')
   if not isinstance(country,str) or not re.fullmatch(r'[A-Z]{3}',country) or country in ('UNK','TBD','NIL'):continue
  except (ValueError,TypeError,KeyError,AttributeError):continue
  row['country']=country;row['countryBasis']='provider_tournament_calendar'
  row.setdefault('fieldEvidence',{})['country']={'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'sourceTournamentId':ident,'sourceMatchId':row['id']}
  filled+=1
 return filled
def calendar_categoryless_title(value):
 # Only known terminal category labels, not words inside the event title.
 if not isinstance(value,str):return ''
 title=' '.join(value.split()).casefold()
 # Preserve the explicit season while removing a delimited category before it.
 title=re.sub(r'[,\.]\s*(?:ms|ws|md|wd|xd|(?:men|women|mixed)[,.]?\s+(?:singles|doubles))\s+((?:19|20)\d{2})
 title=re.sub(r'[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)$','',title)
 return ' '.join(title.split())

def calendar_title(value,year):
 # Strip the explicit matching season before OR after category removal.
 # A different explicit edition year is never discarded for association.
 title=calendar_categoryless_title(value)
 title=re.sub(r'^'+str(year)+r'\s+','',title)
 title=re.sub(r'\s+'+str(year)+r'$','',title)
 return ' '.join(title.split())

def calendar_edition_parts(value):
 # Used for diagnostics only. A same-series title in a different year
 # is not evidence that the source fixture belongs to this edition.
 title=calendar_categoryless_title(value)
 tokens=title.split()
 if not tokens:return '',None
 years=[int(x) for x in (tokens[0],tokens[-1]) if re.fullmatch(r'(?:19|20)\d{2}',x)]
 if len(set(years))!=1:return title,None
 year=years[0]
 return calendar_title(value,year),year

def edition_review_evidence(disputed,rows,now):
 # Review only: even a unique independent order-of-play match is not
 # sufficient to silently rewrite the source edition or merge identities.
 approved_source=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-order-of-play.py')))['approved_source']
 def fixture_key(r):
  try:
   day=calendar_date(r['date'])
   start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
   if start.tzinfo is None or start.astimezone(TZ).date()!=day or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False:return None
   if r.get('status') in ('cancelled','postponed','unconfirmed'):return None
   if any(not isinstance(p,dict) or p.get('mappingConflict') for p in r.get('alsoReportedBy',[]) or []):return None
   category=(r.get('gender'),r.get('discipline'))
   if category not in {v[:2] for v in CATEGORIES.values()}:return None
   n=2 if category[1]=='doubles' else 1
   sides=[]
   for k in ('a','b'):
    names=r[k].split('/')
    if len(names)!=n:return None
    names=[' '.join(x.casefold().split()) for x in names]
    if any(not player_name(x) or len(x.split())<2 or any(len(t.rstrip('.'))<2 for t in x.split()) for x in names):return None
    if len(set(names))!=n:return None
    sides.append(tuple(sorted(names)))
   if set(sides[0])&set(sides[1]):return None
   return (day,start,category,tuple(sorted(sides)))
  except (KeyError,TypeError,ValueError,AttributeError):return None
 official={}
 for r in rows:
  if r.get('provider')!='BWF import' or r.get('status')!='scheduled':continue
  p=r.get('tournamentCalendar')
  if not isinstance(p,dict):continue
  try:
   approved_source(r['source'])
   stamp=dt.datetime.fromisoformat(r['checkedAt'])
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24):continue
   if not all(isinstance(r.get(k),str) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',r[k]) for k in ('sourceEventId','sourceMatchId')):continue
   if r['id']!='bwf-badminton-'+r['sourceEventId']+'-'+r['sourceMatchId']:continue
   if CATEGORIES.get(r.get('category'),())[:2]!=(r.get('gender'),r.get('discipline')):continue
  except (KeyError,TypeError,ValueError,AttributeError):continue
  key=fixture_key(r)
  if key is not None:official.setdefault((key,p['id']),[]).append(r)
 stats={'disputedRows':len(disputed),'uniqueOfficialCandidates':0,'ambiguousOfficialCandidates':0,'noOfficialCandidate':0,'insufficientFixtureEvidence':0,'examples':[],'automaticCorrections':0}
 for row,events in disputed:
  key=fixture_key(row)
  if key is None:stats['insufficientFixtureEvidence']+=1;continue
  candidates=[r for eid in {e[0] for e in events} for r in official.get((key,eid),[])]
  if len(candidates)!=1:
   stats['ambiguousOfficialCandidates' if candidates else 'noOfficialCandidate']+=1;continue
  stats['uniqueOfficialCandidates']+=1
  if len(stats['examples'])<50:
   candidate=candidates[0]
   stats['examples'].append({'fixtureId':row['id'],'officialFixtureId':candidate['id'],'officialSource':candidate['source'],'calendarId':candidate['tournamentCalendar']['id'],'date':row['date'],'basis':'exact_full_names_kickoff_category_review_only'})
 return stats

def enrich_fixture_calendar(rows,cache,now):
 # Tournament-level evidence only. No player alias, match identity, prize
 # currency inference, or change to the canonical fixture's source IDs.
 result={'matched':0,'venue':0,'prizeMoney':0,'hostCountry':0,'ambiguous':0,'countryConflict':0,'staleOrUnverified':0,'unmatched':0,'editionYearConflict':0,'nativeIdDisambiguated':0,'countryFilled':0}
 reviews={};disputed=[]
 result['retainedFreshProof']=0
 # An unavailable cache is not a contradictory calendar observation.
 # Reuse only a still-fresh, independently revalidated attached proof
 # when neither relevant season has any cache entry at all.
 quality=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-data-quality.py')))
 cache=cache if isinstance(cache,dict) and cache.get('schema')==1 else {}
 seasons=cache.get('seasons',{})
 seasons=seasons if isinstance(seasons,dict) else {}
 catalog=cache.get('catalogs',{})
 countries=catalog.get('countries',{}) if isinstance(catalog,dict) else {}
 country_names={}
 try:
  stamp=dt.datetime.fromisoformat(countries['checkedAt'])
  if countries.get('source')==CATALOG_URLS['countries'] and countries.get('status')=='ok' and stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(days=7):
   for c in countries['entries']:
    if isinstance(c,dict) and isinstance(c.get('id'),str) and re.fullmatch(r'[A-Z]{3}',c['id']) and isinstance(c.get('name'),str) and c['name'].strip():
     country_names.setdefault(c['id'],set()).add(c['name'].strip())
 except (KeyError,TypeError,ValueError,AttributeError):country_names={}
 for row in rows:
  # Re-evaluate previously attached calendar evidence on every refresh.
  previous=row.pop('tournamentCalendar',None)
  if row.get('sourceConflicts') or any(isinstance(p,dict) and p.get('mappingConflict') for p in row.get('alsoReportedBy',[]) or []):
   result['staleOrUnverified']+=1;continue
  try:day=calendar_date(row['date'])
  except (KeyError,TypeError,ValueError):result['unmatched']+=1;continue
  if previous and not row.get('supplemental') and not any(str(y) in seasons for y in (day.year-1,day.year)):
   verified=quality['calendar_proof'](dict(row,tournamentCalendar=previous),now)
   # Preserve original observation time and only the known calendar
   # schema. In particular never infer a prize currency.
   if verified and isinstance(verified,dict):
    saved={k:verified[k] for k in ('id','name','from','to','provider','source','checkedAt','associationBasis') if k in verified}
    for k in ('city','venue','series','level','hostCountry'):
     if isinstance(verified.get(k),str) and verified[k].strip():saved[k]=verified[k]
    code=verified.get('hostCountryCode')
    if isinstance(code,str) and re.fullmatch(r'[A-Z]{3}',code) and code not in ('UNK','TBD','NIL'):
     saved['hostCountryCode']=code;result['hostCountry']+=1
    amount=verified.get('prizeMoney')
    if isinstance(amount,dict) and type(amount.get('amount')) is int and amount['amount']>=0 and amount.get('currency') is None:
     saved['prizeMoney']={'amount':amount['amount'],'currency':None};result['prizeMoney']+=1
    if saved.get('venue'):result['venue']+=1
    row['tournamentCalendar']=saved;result['matched']+=1;result['retainedFreshProof']+=1
    continue
  title=calendar_title(row.get('competition'),day.year)
  candidates=[];edition_conflict=False;edition_evidence=[]
  base_title,explicit_year=calendar_edition_parts(row.get('competition'))
  for year in (day.year-1,day.year):
   season=seasons.get(str(year),{})
   if not isinstance(season,dict):continue
   for e in season.get('events',[]):
    if not isinstance(e,dict) or not title:continue
    try:
     if not calendar_date(e['from'])<=day<=calendar_date(e['to']):continue
    except (KeyError,TypeError,ValueError):continue
    event_title=calendar_title(e.get('name'),year)
    if (explicit_year is None or explicit_year==year) and event_title==calendar_title(row.get('competition'),year):candidates.append(e)
    elif explicit_year is not None and explicit_year!=year and base_title and event_title==base_title:
     # Diagnostic only; confirm actual calendar provenance and date evidence.
     try:
      stamp=dt.datetime.fromisoformat(e['observedAt'])
      if stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24) and e.get('retainedPrevious') is False and e.get('provider')==PROVIDER and e.get('source')=='https://badmintonapi.com/documentation/calendar' and e.get('dateStatus')=='confirmed_range' and re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',e['id']):
       edition_conflict=True
       edition_evidence.append((e['id'],e['name'],e['from'],e['to'],year))
     except (KeyError,TypeError,ValueError,AttributeError):pass
  # A native exact tournament ID may disambiguate otherwise identical
  # labels/date ranges; it must never override a conflicting edition year.
  native=row.get('sourceTournamentId')
  if len(candidates)>1 and row.get('provider')==PROVIDER and isinstance(native,str) and re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',native):
   exact=[e for e in candidates if e.get('id')=='badmintonapi-'+native]
   if len(exact)==1:candidates=exact;result['nativeIdDisambiguated']+=1
  if len(candidates)!=1:
   result['ambiguous' if len(candidates)>1 else 'unmatched']+=1
   if not candidates and edition_conflict:
    result['editionYearConflict']+=1
    disputed.append((row,edition_evidence))
    # Keep the disputed source label and candidate proof separate. Never
    # publish candidate metadata as a verified match association.
    key=(str(row.get('provider') or 'unknown'),str(row.get('competition') or ''),explicit_year,tuple(sorted(set(edition_evidence))))
    entry=reviews.setdefault(key,{'provider':key[0],'fixtureLabel':key[1],'fixtureYear':explicit_year,'matches':0,'firstDate':day.isoformat(),'lastDate':day.isoformat(),'candidates':[{'id':a,'name':b,'from':c,'to':d,'season':y} for a,b,c,d,y in key[3]],'sampleMatchIds':[]})
    entry['matches']+=1;entry['firstDate']=min(entry['firstDate'],day.isoformat());entry['lastDate']=max(entry['lastDate'],day.isoformat())
    if len(entry['sampleMatchIds'])<5 and isinstance(row.get('id'),str):entry['sampleMatchIds'].append({'id':row['id'],'date':day.isoformat()})
   continue
  e=candidates[0]
  try:
   stamp=dt.datetime.fromisoformat(e['observedAt'])
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24) or e.get('retainedPrevious') is not False or e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar' or e.get('dateStatus')!='confirmed_range' or not re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',e['id']):raise ValueError('Unverified tournament')
   if row.get('provider')==PROVIDER and row.get('sourceTournamentId') and e['id']!='badmintonapi-'+row['sourceTournamentId']:raise ValueError('Conflicting tournament ID')
  except (KeyError,TypeError,ValueError,AttributeError):
   result['staleOrUnverified']+=1;continue
  code=e.get('country')
  names=country_names.get(code,set()) if isinstance(code,str) else set()
  host=next(iter(names)) if len(names)==1 else None
  current=row.get('country')
  current=current.strip().casefold() if isinstance(current,str) else ''
  if current not in ('','world','international','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') and (not isinstance(code,str) or current not in {code.casefold(),*(n.casefold() for n in names)}):
   result['countryConflict']+=1;continue
  proof={'id':e['id'],'name':e['name'],'from':e['from'],'to':e['to'],'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'associationBasis':'exact_event_title_season_and_confirmed_date_range'}
  if isinstance(code,str) and re.fullmatch(r'[A-Z]{3}',code) and code not in ('UNK','TBD','NIL'):
   proof['hostCountryCode']=code
   if host:proof['hostCountry']=host
   result['hostCountry']+=1
   # Only a missing country may inherit the uniquely associated fresh
   # tournament host. Keep generic World and explicit source claims intact.
   # Record the calendar observation, not a fabricated match observation.
   proofs=row.get('fieldEvidence',{})
   missing=current in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
   if missing and isinstance(proofs,dict) and 'country' not in proofs and isinstance(row.get('id'),str) and row['id'].strip():
    row['country']=code
    row['countryBasis']='verified_tournament_host'
    row.setdefault('fieldEvidence',{})['country']={'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'sourceTournamentId':e['id'].removeprefix('badmintonapi-'),'sourceMatchId':row['id'],'associationBasis':proof['associationBasis']}
    result['countryFilled']+=1
  for k in ('city','venue','series','level'):
   if isinstance(e.get(k),str) and e[k].strip():proof[k]=e[k].strip()
  if proof.get('venue'):result['venue']+=1
  if type(e.get('prizeMoney')) is int and e['prizeMoney']>=0:
   # Calendar docs give the recorded integer, not its currency.
   proof['prizeMoney']={'amount':e['prizeMoney'],'currency':None};result['prizeMoney']+=1
  row['tournamentCalendar']=proof;result['matched']+=1
 ordered=sorted(reviews.values(),key=lambda r:(-r['matches'],r['provider'],r['fixtureLabel']))
 result['editionReviewGroupCount']=len(ordered)
 result['editionReview']=ordered[:50]
 result['editionEvidenceReview']=edition_review_evidence(disputed,rows,now) if disputed else {'disputedRows':0,'uniqueOfficialCandidates':0,'ambiguousOfficialCandidates':0,'noOfficialCandidate':0,'insufficientFixtureEvidence':0,'examples':[],'automaticCorrections':0}
 return result

def prioritize_result_detail(cache,now,candidate,attempts):
 # Yesterday results expire, unlike reference catalogs. Allow a bounded
 # priority slot only while the current season has recent usable evidence.
 # A real detail attempt yields priority back to calendar/catalog for 4h.
 if candidate is None:return False
 try:
  last=dt.datetime.fromisoformat(attempts['result_detail'])
  if last.tzinfo is not None and dt.timedelta(0)<=now-last<dt.timedelta(hours=4):return False
 except (KeyError,ValueError,TypeError):pass
 try:
  season=cache['seasons'][str(now.astimezone(TZ).year)]
  checked=dt.datetime.fromisoformat(season['checkedAt'])
  if checked.tzinfo is None or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=12):return False
  if season.get('status') not in ('ok','partial'):return False
  for e in season['events']:
   if not isinstance(e,dict) or e.get('retainedPrevious') is not False or e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar':continue
   try:
    stamp=dt.datetime.fromisoformat(e['observedAt'])
    if stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=12):return True
   except (KeyError,ValueError,TypeError):continue
 except (KeyError,TypeError,ValueError,AttributeError):return False
 return False

def collect_free(now,days,calendar_path=CALENDAR,ledger_path=LEDGER,request=None,player_names=()):
 key=os.environ.get('BADMINTONAPI_FREE_KEY','')
 if request is None and (not key.strip() or os.environ.get('BADMINTONAPI_PUBLICATION_APPROVED')!='true'):
  rows,report=collect(now,days);return rows,[report]
 remaining=None;minute=None;blocked=False
 def network(url,on_reserved=None):
  nonlocal remaining,minute,blocked
  if blocked or remaining is not None and remaining<=0 or minute is not None and minute<=0:raise Deferred('Provider quota unavailable')
  if not LIFECYCLE['request_allowed']('badmintonapi',os.environ,dt.datetime.now(dt.timezone.utc)):
   raise Deferred('Lifecycle policy deferred request')
  reserve(ledger_path,dt.datetime.now(dt.timezone.utc),paced=True)
  if on_reserved is not None:on_reserved()
  req=urllib.request.Request(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=7) as res:
    for h,field in [('X-Quota-Remaining','daily'),('X-RateLimit-Remaining','minute')]:
     v=res.headers.get(h)
     if isinstance(v,str) and v.isdecimal():
      if field=='daily':remaining=int(v)
      else:minute=int(v)
    body=res.read(5000001)
   if remaining==0:record_backoff(ledger_path,dt.datetime.now(dt.timezone.utc),daily_exhausted=True)
   if len(body)>5000000:raise ValueError('Response too large')
   return json.loads(body)
  except urllib.error.HTTPError as e:
   if e.code in (401,403,429):blocked=True
   if e.code==429:
    try:record_backoff(ledger_path,dt.datetime.now(dt.timezone.utc),e.headers.get('Retry-After') if e.headers else None,daily_exhausted=bool(e.headers and e.headers.get('X-Quota-Remaining')=='0'))
    except (OSError,ValueError,TypeError):raise Deferred('Provider rate limit; unable to persist cooldown') from None
   raise
 get=request or network
 def optional_get(url,mark):
  # A locally deferred request must not start an endpoint retry cooldown.
  # Once reserved, record before I/O even if the provider returns an error.
  if request is not None:
   mark();return request(url)
  return network(url,on_reserved=mark)
 candidates=[]
 try:
  reference_cache=read_json(calendar_path,{'schema':1})
  reference=player_reference_index(reference_cache,now)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):reference_cache={};reference={}
 try:rows,report=collect(now,days,fetch=lambda:get(URL),enabled=True,detail_candidates=candidates,player_reference=reference,tournament_cache=reference_cache)
 except Deferred as e:rows,report=[],{'provider':PROVIDER,'date':None,'scope':'yesterday UTC results only','status':'deferred','matches':0,'error':str(e)}
 reports=[report]
 report['referencePlayerIds']=len(reference)
 report['detailRecoveryStatus']='eligible' if candidates else 'no_eligible_candidates' if report.get('status') in ('ok','partial') else 'results_unavailable'
 # Do not mark an optional endpoint attempted when the provider has already
 # declared the budget exhausted. Preserve all stored reference observations.
 if request is None and (blocked or remaining==0 or minute==0):
  if candidates:report['detailRecoveryStatus']='provider_budget_deferred'
  reports.append({'provider':PROVIDER,'scope':'reference_catalog','date':None,'status':'deferred','matches':0,'error':'Provider request budget unavailable'})
  try:
   cache=read_json(calendar_path,{'schema':1,'seasons':{}})
   report['calendarCountryFilled']=recover_calendar_country(rows,cache,dt.datetime.now(dt.timezone.utc))
  except (OSError,ValueError,TypeError,KeyError,AttributeError):report['calendarCountryStatus']='unavailable'
  return rows,reports
 # Calendar is metadata only. Cache each season for six hours; at most one
 # year request per run. Preserve prior data on errors or incomplete refresh.
 try:
  cache=read_json(calendar_path,{'schema':1,'seasons':{}})
  if cache.get('schema')!=1 or not isinstance(cache.get('seasons'),dict):raise ValueError('Invalid calendar cache')
  years=[now.astimezone(TZ).year,now.astimezone(TZ).year+1]
  # Persist attempts independently from successful observations. An unavailable
  # optional endpoint must not monopolize the second free request each hour.
  attempts=cache.setdefault('optionalAttempts',{})
  if not isinstance(attempts,dict):raise ValueError('Invalid optional retry cache')
  allowed_scopes={f'calendar:{y}' for y in years}|{f'catalog:{k}' for k in CATALOG_URLS}|{'result_detail'}
  detail_attempts=cache.get('resultDetailAttempts',{})
  if not isinstance(detail_attempts,dict):raise ValueError('Invalid detail retry cache')
  candidate,detail_attempts,eligible_count=detail_attempt_selection(candidates,detail_attempts,now)
  report['detailEligibleUncooledMatches']=eligible_count
  for scope in list(attempts):
   if scope not in allowed_scopes:attempts.pop(scope)
  def retry_ready(scope):
   try:
    t=dt.datetime.fromisoformat(attempts[scope]);return t.tzinfo is None or t>now or now-t>=dt.timedelta(hours=2)
   except (KeyError,ValueError,TypeError):return True
  def record_attempt(scope):
   attempts[scope]=now.isoformat();save_json(calendar_path,cache)
  def due(year):
   if not retry_ready(f'calendar:{year}'):return False
   old=cache['seasons'].get(str(year),{})
   try:t=dt.datetime.fromisoformat(old['checkedAt']);return t.tzinfo is None or now-t>=dt.timedelta(hours=6) or t>now
   except (KeyError,ValueError,TypeError):return True
  # On every other hour give a due next-season request first chance.
  # Otherwise a failing current-season response can starve next year.
  order=years if int(now.timestamp()//3600)%2==0 else years[::-1]
  detail_priority=retry_ready('result_detail') and prioritize_result_detail(cache,now,candidate,attempts)
  report['boundedDetailPriority']=detail_priority
  year=None if detail_priority else next((y for y in order if due(y)),None)
  if year is not None and report['status'] in ('ok','partial'):
   if candidates:report['detailRecoveryStatus']='calendar_priority'
   q=calendar_events(optional_get(CALENDAR_URL+'?'+urllib.parse.urlencode({'year':year}),lambda:record_attempt(f'calendar:{year}')),year,dt.datetime.now(dt.timezone.utc) if request is None else now)
   partial=bool(q['rejected'] or q['paginationIncomplete'] or not q['events'])
   old=cache['seasons'].get(str(year),{})
   q['retainedConflictCount']=0
   q['retainedRegressionCount']=0
   if partial:
    # A partial board cannot silently replace a prior observed identity,
    # erase known dates or promote old evidence to a fresh observation.
    retained={e['id']:dict(e,retainedPrevious=True) for e in old.get('events',[]) if isinstance(e,dict) and e.get('id')}
    for e in q['events']:
     prev=retained.get(e['id'])
     if prev and prev.get('observedAt') and prev.get('provider')==PROVIDER and prev.get('source')==e.get('source'):
      fields=('name','from','to','country','city','level','series','venue')
      known=[k for k in fields if prev.get(k) not in (None,'')]
      if any(e.get(k) not in (None,'') and e[k]!=prev[k] for k in known):
       q['retainedConflictCount']+=1
       continue
      if any(e.get(k) in (None,'') for k in known):
       q['retainedRegressionCount']+=1
       continue
     retained[e['id']]=e
    q['events']=sorted(retained.values(),key=lambda e:(e.get('from') or '9999-12-31',e['id']))
   q['incompleteDates']=sum(not e.get('from') or not e.get('to') for e in q['events'])
   q['retainedCount']=sum(e.get('retainedPrevious') is True for e in q['events'])
   q['status']='partial' if partial else 'ok'
   cache['seasons'][str(year)]=q;cache['seasons']={str(y):cache['seasons'][str(y)] for y in years if str(y) in cache['seasons']}
   save_json(calendar_path,cache)
   reports.append({'provider':PROVIDER,'scope':'season_calendar','date':None,'status':q['status'],'matches':0,'year':year,'events':len(q['events']),'received':q['received'],'paginationIncomplete':q['paginationIncomplete'],'conflictingIds':q['conflictingIds'],'incompleteDates':q['incompleteDates'],'rejected':q['rejected'],'rejectionReasons':q['rejectionReasons'],'source':CALENDAR_URL,'retainedPrevious':partial,'retainedCount':q['retainedCount'],'retainedConflictCount':q['retainedConflictCount'],'retainedRegressionCount':q['retainedRegressionCount']})
  elif year is None and report['status'] in ('ok','partial'):
   catalogs=cache.setdefault('catalogs',{})
   if not isinstance(catalogs,dict):raise ValueError('Invalid reference cache')
   def catalog_due(kind):
    if not retry_ready(f'catalog:{kind}'):return False
    try:
     stamp=dt.datetime.fromisoformat(catalogs[kind]['checkedAt']);return stamp.tzinfo is None or now-stamp>=dt.timedelta(days=1) or stamp>now
    except (KeyError,ValueError,TypeError):return True
   kind=None if detail_priority else next((k for k in CATALOG_URLS if catalog_due(k)),None)
   if kind:
    try:
     if candidates:report['detailRecoveryStatus']='catalog_priority'
     q=catalog_entries(optional_get(CATALOG_URLS[kind],lambda:record_attempt(f'catalog:{kind}')),kind,dt.datetime.now(dt.timezone.utc) if request is None else now)
     catalogs[kind]=q;save_json(calendar_path,cache)
     reports.append({'provider':PROVIDER,'scope':'reference_catalog','catalog':kind,'date':None,'status':'ok','matches':0,'entries':len(q['entries']),'source':CATALOG_URLS[kind]})
    except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
     reports.append({'provider':PROVIDER,'scope':'reference_catalog','catalog':kind,'date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':CATALOG_URLS[kind],'error':type(e).__name__})
   elif candidate is not None and retry_ready('result_detail'):
    # Use the same optional slot; record the individual attempt before I/O.
    try:
     def mark_detail():
      detail_attempts[detail_attempt_key(candidate)]=now.isoformat()
      cache['resultDetailAttempts']=dict(sorted(detail_attempts.items(),key=lambda item:item[1],reverse=True)[:1000])
      record_attempt('result_detail')
     detail_diagnostics={}
     report['detailResponseShape']=detail_diagnostics
     row=recover_result_detail(candidate,optional_get('https://api.badmintonapi.com/v1/events/'+candidate['id'],mark_detail),dt.datetime.now(dt.timezone.utc) if request is None else now,days,reference,detail_diagnostics,cache)
     rows.append(row)
     report['detailRecoveryStatus']='recovered';report['detailRecoveredMatches']=1
     reports.append({'provider':PROVIDER,'scope':'yesterday_result_detail','date':row['date'],'status':'ok','matches':1,'source':URL,'candidateMatches':len(candidates)})
    except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
     report['detailRecoveryStatus']='request_deferred' if isinstance(e,Deferred) else 'detail_not_verified'
     report['detailFailureReason']='request_deferred' if isinstance(e,Deferred) else detail_failure_reason(e)
     reports.append({'provider':PROVIDER,'scope':'yesterday_result_detail','date':None,'status':'deferred' if isinstance(e,Deferred) else 'partial','matches':0,'source':URL,'candidateMatches':len(candidates),'error':'HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else type(e).__name__})
   else:
    if candidates:report['detailRecoveryStatus']='retry_cooldown' if not retry_ready('result_detail') else 'event_retry_cooldown'
    search=cache.setdefault('playerSearch',{})
    if not isinstance(search,dict):raise ValueError('Invalid player search cache')
    player_attempts=cache.setdefault('playerSearchAttempts',{})
    if not isinstance(player_attempts,dict):raise ValueError('Invalid player retry cache')
    # Keep failures separate from successful observations; prune expired entries.
    for k,stamp in list(player_attempts.items()):
     try:
      t=dt.datetime.fromisoformat(stamp)
      if t.tzinfo is None or not dt.timedelta(0)<=now-t<dt.timedelta(days=1):player_attempts.pop(k)
     except (ValueError,TypeError):player_attempts.pop(k)
    name=choose_player_query([*player_names,*search_names(rows)],search,now,player_attempts)
    if name:
     try:
      def mark_player():
       player_attempts[name.casefold()]=now.isoformat()
       cache['playerSearchAttempts']=dict(sorted(player_attempts.items(),key=lambda kv:kv[1],reverse=True)[:2000]);save_json(calendar_path,cache)
      q=player_search(optional_get(SEARCH_URL+'?'+urllib.parse.urlencode({'q':name,'kind':'player','limit':10}),mark_player),name,dt.datetime.now(dt.timezone.utc) if request is None else now)
      search[name.casefold()]=q
      cache['playerSearch']=dict(sorted(search.items(),key=lambda kv:kv[1].get('checkedAt',''),reverse=True)[:2000]);save_json(calendar_path,cache)
      reports.append({'provider':PROVIDER,'scope':'player_search','date':None,'status':'ok','matches':0,'candidates':len(q['candidates']),'cachedQueries':len(cache['playerSearch']),'source':SEARCH_URL,'bindingStatus':'unverified_candidates'})
     except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
      reports.append({'provider':PROVIDER,'scope':'player_search','date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':SEARCH_URL,'error':type(e).__name__})
 except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
  reports.append({'provider':PROVIDER,'scope':'season_calendar','date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':CALENDAR_URL,'error':type(e).__name__})
 try:
  cache=read_json(calendar_path,{'schema':1,'seasons':{}})
  if cache.get('schema')==1 and isinstance(cache.get('seasons'),dict):
   report['calendarCountryFilled']=recover_calendar_country(rows,cache,dt.datetime.now(dt.timezone.utc) if request is None else now)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):
  report['calendarCountryStatus']='unavailable'
 return rows,reports
,r' \1',title)
 title=re.sub(r'(?:[,.]\s*|\s+)(?:(?:men|women|mixed)[,.]?\s+)?(?:singles|doubles)
 title=re.sub(r'[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)$','',title)
 return ' '.join(title.split())

def calendar_title(value,year):
 # Strip the explicit matching season before OR after category removal.
 # A different explicit edition year is never discarded for association.
 title=calendar_categoryless_title(value)
 title=re.sub(r'^'+str(year)+r'\s+','',title)
 title=re.sub(r'\s+'+str(year)+r'$','',title)
 return ' '.join(title.split())

def calendar_edition_parts(value):
 # Used for diagnostics only. A same-series title in a different year
 # is not evidence that the source fixture belongs to this edition.
 title=calendar_categoryless_title(value)
 tokens=title.split()
 if not tokens:return '',None
 years=[int(x) for x in (tokens[0],tokens[-1]) if re.fullmatch(r'(?:19|20)\d{2}',x)]
 if len(set(years))!=1:return title,None
 year=years[0]
 return calendar_title(value,year),year

def edition_review_evidence(disputed,rows,now):
 # Review only: even a unique independent order-of-play match is not
 # sufficient to silently rewrite the source edition or merge identities.
 approved_source=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-order-of-play.py')))['approved_source']
 def fixture_key(r):
  try:
   day=calendar_date(r['date'])
   start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
   if start.tzinfo is None or start.astimezone(TZ).date()!=day or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False:return None
   if r.get('status') in ('cancelled','postponed','unconfirmed'):return None
   if any(not isinstance(p,dict) or p.get('mappingConflict') for p in r.get('alsoReportedBy',[]) or []):return None
   category=(r.get('gender'),r.get('discipline'))
   if category not in {v[:2] for v in CATEGORIES.values()}:return None
   n=2 if category[1]=='doubles' else 1
   sides=[]
   for k in ('a','b'):
    names=r[k].split('/')
    if len(names)!=n:return None
    names=[' '.join(x.casefold().split()) for x in names]
    if any(not player_name(x) or len(x.split())<2 or any(len(t.rstrip('.'))<2 for t in x.split()) for x in names):return None
    if len(set(names))!=n:return None
    sides.append(tuple(sorted(names)))
   if set(sides[0])&set(sides[1]):return None
   return (day,start,category,tuple(sorted(sides)))
  except (KeyError,TypeError,ValueError,AttributeError):return None
 official={}
 for r in rows:
  if r.get('provider')!='BWF import' or r.get('status')!='scheduled':continue
  p=r.get('tournamentCalendar')
  if not isinstance(p,dict):continue
  try:
   approved_source(r['source'])
   stamp=dt.datetime.fromisoformat(r['checkedAt'])
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24):continue
   if not all(isinstance(r.get(k),str) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',r[k]) for k in ('sourceEventId','sourceMatchId')):continue
   if r['id']!='bwf-badminton-'+r['sourceEventId']+'-'+r['sourceMatchId']:continue
   if CATEGORIES.get(r.get('category'),())[:2]!=(r.get('gender'),r.get('discipline')):continue
  except (KeyError,TypeError,ValueError,AttributeError):continue
  key=fixture_key(r)
  if key is not None:official.setdefault((key,p['id']),[]).append(r)
 stats={'disputedRows':len(disputed),'uniqueOfficialCandidates':0,'ambiguousOfficialCandidates':0,'noOfficialCandidate':0,'insufficientFixtureEvidence':0,'examples':[],'automaticCorrections':0}
 for row,events in disputed:
  key=fixture_key(row)
  if key is None:stats['insufficientFixtureEvidence']+=1;continue
  candidates=[r for eid in {e[0] for e in events} for r in official.get((key,eid),[])]
  if len(candidates)!=1:
   stats['ambiguousOfficialCandidates' if candidates else 'noOfficialCandidate']+=1;continue
  stats['uniqueOfficialCandidates']+=1
  if len(stats['examples'])<50:
   candidate=candidates[0]
   stats['examples'].append({'fixtureId':row['id'],'officialFixtureId':candidate['id'],'officialSource':candidate['source'],'calendarId':candidate['tournamentCalendar']['id'],'date':row['date'],'basis':'exact_full_names_kickoff_category_review_only'})
 return stats

def enrich_fixture_calendar(rows,cache,now):
 # Tournament-level evidence only. No player alias, match identity, prize
 # currency inference, or change to the canonical fixture's source IDs.
 result={'matched':0,'venue':0,'prizeMoney':0,'hostCountry':0,'ambiguous':0,'countryConflict':0,'staleOrUnverified':0,'unmatched':0,'editionYearConflict':0,'nativeIdDisambiguated':0,'countryFilled':0}
 reviews={};disputed=[]
 result['retainedFreshProof']=0
 # An unavailable cache is not a contradictory calendar observation.
 # Reuse only a still-fresh, independently revalidated attached proof
 # when neither relevant season has any cache entry at all.
 quality=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-data-quality.py')))
 cache=cache if isinstance(cache,dict) and cache.get('schema')==1 else {}
 seasons=cache.get('seasons',{})
 seasons=seasons if isinstance(seasons,dict) else {}
 catalog=cache.get('catalogs',{})
 countries=catalog.get('countries',{}) if isinstance(catalog,dict) else {}
 country_names={}
 try:
  stamp=dt.datetime.fromisoformat(countries['checkedAt'])
  if countries.get('source')==CATALOG_URLS['countries'] and countries.get('status')=='ok' and stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(days=7):
   for c in countries['entries']:
    if isinstance(c,dict) and isinstance(c.get('id'),str) and re.fullmatch(r'[A-Z]{3}',c['id']) and isinstance(c.get('name'),str) and c['name'].strip():
     country_names.setdefault(c['id'],set()).add(c['name'].strip())
 except (KeyError,TypeError,ValueError,AttributeError):country_names={}
 for row in rows:
  # Re-evaluate previously attached calendar evidence on every refresh.
  previous=row.pop('tournamentCalendar',None)
  if row.get('sourceConflicts') or any(isinstance(p,dict) and p.get('mappingConflict') for p in row.get('alsoReportedBy',[]) or []):
   result['staleOrUnverified']+=1;continue
  try:day=calendar_date(row['date'])
  except (KeyError,TypeError,ValueError):result['unmatched']+=1;continue
  if previous and not row.get('supplemental') and not any(str(y) in seasons for y in (day.year-1,day.year)):
   verified=quality['calendar_proof'](dict(row,tournamentCalendar=previous),now)
   # Preserve original observation time and only the known calendar
   # schema. In particular never infer a prize currency.
   if verified and isinstance(verified,dict):
    saved={k:verified[k] for k in ('id','name','from','to','provider','source','checkedAt','associationBasis') if k in verified}
    for k in ('city','venue','series','level','hostCountry'):
     if isinstance(verified.get(k),str) and verified[k].strip():saved[k]=verified[k]
    code=verified.get('hostCountryCode')
    if isinstance(code,str) and re.fullmatch(r'[A-Z]{3}',code) and code not in ('UNK','TBD','NIL'):
     saved['hostCountryCode']=code;result['hostCountry']+=1
    amount=verified.get('prizeMoney')
    if isinstance(amount,dict) and type(amount.get('amount')) is int and amount['amount']>=0 and amount.get('currency') is None:
     saved['prizeMoney']={'amount':amount['amount'],'currency':None};result['prizeMoney']+=1
    if saved.get('venue'):result['venue']+=1
    row['tournamentCalendar']=saved;result['matched']+=1;result['retainedFreshProof']+=1
    continue
  title=calendar_title(row.get('competition'),day.year)
  candidates=[];edition_conflict=False;edition_evidence=[]
  base_title,explicit_year=calendar_edition_parts(row.get('competition'))
  for year in (day.year-1,day.year):
   season=seasons.get(str(year),{})
   if not isinstance(season,dict):continue
   for e in season.get('events',[]):
    if not isinstance(e,dict) or not title:continue
    try:
     if not calendar_date(e['from'])<=day<=calendar_date(e['to']):continue
    except (KeyError,TypeError,ValueError):continue
    event_title=calendar_title(e.get('name'),year)
    if (explicit_year is None or explicit_year==year) and event_title==calendar_title(row.get('competition'),year):candidates.append(e)
    elif explicit_year is not None and explicit_year!=year and base_title and event_title==base_title:
     # Diagnostic only; confirm actual calendar provenance and date evidence.
     try:
      stamp=dt.datetime.fromisoformat(e['observedAt'])
      if stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24) and e.get('retainedPrevious') is False and e.get('provider')==PROVIDER and e.get('source')=='https://badmintonapi.com/documentation/calendar' and e.get('dateStatus')=='confirmed_range' and re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',e['id']):
       edition_conflict=True
       edition_evidence.append((e['id'],e['name'],e['from'],e['to'],year))
     except (KeyError,TypeError,ValueError,AttributeError):pass
  # A native exact tournament ID may disambiguate otherwise identical
  # labels/date ranges; it must never override a conflicting edition year.
  native=row.get('sourceTournamentId')
  if len(candidates)>1 and row.get('provider')==PROVIDER and isinstance(native,str) and re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',native):
   exact=[e for e in candidates if e.get('id')=='badmintonapi-'+native]
   if len(exact)==1:candidates=exact;result['nativeIdDisambiguated']+=1
  if len(candidates)!=1:
   result['ambiguous' if len(candidates)>1 else 'unmatched']+=1
   if not candidates and edition_conflict:
    result['editionYearConflict']+=1
    disputed.append((row,edition_evidence))
    # Keep the disputed source label and candidate proof separate. Never
    # publish candidate metadata as a verified match association.
    key=(str(row.get('provider') or 'unknown'),str(row.get('competition') or ''),explicit_year,tuple(sorted(set(edition_evidence))))
    entry=reviews.setdefault(key,{'provider':key[0],'fixtureLabel':key[1],'fixtureYear':explicit_year,'matches':0,'firstDate':day.isoformat(),'lastDate':day.isoformat(),'candidates':[{'id':a,'name':b,'from':c,'to':d,'season':y} for a,b,c,d,y in key[3]],'sampleMatchIds':[]})
    entry['matches']+=1;entry['firstDate']=min(entry['firstDate'],day.isoformat());entry['lastDate']=max(entry['lastDate'],day.isoformat())
    if len(entry['sampleMatchIds'])<5 and isinstance(row.get('id'),str):entry['sampleMatchIds'].append({'id':row['id'],'date':day.isoformat()})
   continue
  e=candidates[0]
  try:
   stamp=dt.datetime.fromisoformat(e['observedAt'])
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24) or e.get('retainedPrevious') is not False or e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar' or e.get('dateStatus')!='confirmed_range' or not re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',e['id']):raise ValueError('Unverified tournament')
   if row.get('provider')==PROVIDER and row.get('sourceTournamentId') and e['id']!='badmintonapi-'+row['sourceTournamentId']:raise ValueError('Conflicting tournament ID')
  except (KeyError,TypeError,ValueError,AttributeError):
   result['staleOrUnverified']+=1;continue
  code=e.get('country')
  names=country_names.get(code,set()) if isinstance(code,str) else set()
  host=next(iter(names)) if len(names)==1 else None
  current=row.get('country')
  current=current.strip().casefold() if isinstance(current,str) else ''
  if current not in ('','world','international','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') and (not isinstance(code,str) or current not in {code.casefold(),*(n.casefold() for n in names)}):
   result['countryConflict']+=1;continue
  proof={'id':e['id'],'name':e['name'],'from':e['from'],'to':e['to'],'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'associationBasis':'exact_event_title_season_and_confirmed_date_range'}
  if isinstance(code,str) and re.fullmatch(r'[A-Z]{3}',code) and code not in ('UNK','TBD','NIL'):
   proof['hostCountryCode']=code
   if host:proof['hostCountry']=host
   result['hostCountry']+=1
   # Only a missing country may inherit the uniquely associated fresh
   # tournament host. Keep generic World and explicit source claims intact.
   # Record the calendar observation, not a fabricated match observation.
   proofs=row.get('fieldEvidence',{})
   missing=current in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
   if missing and isinstance(proofs,dict) and 'country' not in proofs and isinstance(row.get('id'),str) and row['id'].strip():
    row['country']=code
    row['countryBasis']='verified_tournament_host'
    row.setdefault('fieldEvidence',{})['country']={'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'sourceTournamentId':e['id'].removeprefix('badmintonapi-'),'sourceMatchId':row['id'],'associationBasis':proof['associationBasis']}
    result['countryFilled']+=1
  for k in ('city','venue','series','level'):
   if isinstance(e.get(k),str) and e[k].strip():proof[k]=e[k].strip()
  if proof.get('venue'):result['venue']+=1
  if type(e.get('prizeMoney')) is int and e['prizeMoney']>=0:
   # Calendar docs give the recorded integer, not its currency.
   proof['prizeMoney']={'amount':e['prizeMoney'],'currency':None};result['prizeMoney']+=1
  row['tournamentCalendar']=proof;result['matched']+=1
 ordered=sorted(reviews.values(),key=lambda r:(-r['matches'],r['provider'],r['fixtureLabel']))
 result['editionReviewGroupCount']=len(ordered)
 result['editionReview']=ordered[:50]
 result['editionEvidenceReview']=edition_review_evidence(disputed,rows,now) if disputed else {'disputedRows':0,'uniqueOfficialCandidates':0,'ambiguousOfficialCandidates':0,'noOfficialCandidate':0,'insufficientFixtureEvidence':0,'examples':[],'automaticCorrections':0}
 return result

def prioritize_result_detail(cache,now,candidate,attempts):
 # Yesterday results expire, unlike reference catalogs. Allow a bounded
 # priority slot only while the current season has recent usable evidence.
 # A real detail attempt yields priority back to calendar/catalog for 4h.
 if candidate is None:return False
 try:
  last=dt.datetime.fromisoformat(attempts['result_detail'])
  if last.tzinfo is not None and dt.timedelta(0)<=now-last<dt.timedelta(hours=4):return False
 except (KeyError,ValueError,TypeError):pass
 try:
  season=cache['seasons'][str(now.astimezone(TZ).year)]
  checked=dt.datetime.fromisoformat(season['checkedAt'])
  if checked.tzinfo is None or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=12):return False
  if season.get('status') not in ('ok','partial'):return False
  for e in season['events']:
   if not isinstance(e,dict) or e.get('retainedPrevious') is not False or e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar':continue
   try:
    stamp=dt.datetime.fromisoformat(e['observedAt'])
    if stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=12):return True
   except (KeyError,ValueError,TypeError):continue
 except (KeyError,TypeError,ValueError,AttributeError):return False
 return False

def collect_free(now,days,calendar_path=CALENDAR,ledger_path=LEDGER,request=None,player_names=()):
 key=os.environ.get('BADMINTONAPI_FREE_KEY','')
 if request is None and (not key.strip() or os.environ.get('BADMINTONAPI_PUBLICATION_APPROVED')!='true'):
  rows,report=collect(now,days);return rows,[report]
 remaining=None;minute=None;blocked=False
 def network(url,on_reserved=None):
  nonlocal remaining,minute,blocked
  if blocked or remaining is not None and remaining<=0 or minute is not None and minute<=0:raise Deferred('Provider quota unavailable')
  if not LIFECYCLE['request_allowed']('badmintonapi',os.environ,dt.datetime.now(dt.timezone.utc)):
   raise Deferred('Lifecycle policy deferred request')
  reserve(ledger_path,dt.datetime.now(dt.timezone.utc),paced=True)
  if on_reserved is not None:on_reserved()
  req=urllib.request.Request(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=7) as res:
    for h,field in [('X-Quota-Remaining','daily'),('X-RateLimit-Remaining','minute')]:
     v=res.headers.get(h)
     if isinstance(v,str) and v.isdecimal():
      if field=='daily':remaining=int(v)
      else:minute=int(v)
    body=res.read(5000001)
   if remaining==0:record_backoff(ledger_path,dt.datetime.now(dt.timezone.utc),daily_exhausted=True)
   if len(body)>5000000:raise ValueError('Response too large')
   return json.loads(body)
  except urllib.error.HTTPError as e:
   if e.code in (401,403,429):blocked=True
   if e.code==429:
    try:record_backoff(ledger_path,dt.datetime.now(dt.timezone.utc),e.headers.get('Retry-After') if e.headers else None,daily_exhausted=bool(e.headers and e.headers.get('X-Quota-Remaining')=='0'))
    except (OSError,ValueError,TypeError):raise Deferred('Provider rate limit; unable to persist cooldown') from None
   raise
 get=request or network
 def optional_get(url,mark):
  # A locally deferred request must not start an endpoint retry cooldown.
  # Once reserved, record before I/O even if the provider returns an error.
  if request is not None:
   mark();return request(url)
  return network(url,on_reserved=mark)
 candidates=[]
 try:
  reference_cache=read_json(calendar_path,{'schema':1})
  reference=player_reference_index(reference_cache,now)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):reference_cache={};reference={}
 try:rows,report=collect(now,days,fetch=lambda:get(URL),enabled=True,detail_candidates=candidates,player_reference=reference,tournament_cache=reference_cache)
 except Deferred as e:rows,report=[],{'provider':PROVIDER,'date':None,'scope':'yesterday UTC results only','status':'deferred','matches':0,'error':str(e)}
 reports=[report]
 report['referencePlayerIds']=len(reference)
 report['detailRecoveryStatus']='eligible' if candidates else 'no_eligible_candidates' if report.get('status') in ('ok','partial') else 'results_unavailable'
 # Do not mark an optional endpoint attempted when the provider has already
 # declared the budget exhausted. Preserve all stored reference observations.
 if request is None and (blocked or remaining==0 or minute==0):
  if candidates:report['detailRecoveryStatus']='provider_budget_deferred'
  reports.append({'provider':PROVIDER,'scope':'reference_catalog','date':None,'status':'deferred','matches':0,'error':'Provider request budget unavailable'})
  try:
   cache=read_json(calendar_path,{'schema':1,'seasons':{}})
   report['calendarCountryFilled']=recover_calendar_country(rows,cache,dt.datetime.now(dt.timezone.utc))
  except (OSError,ValueError,TypeError,KeyError,AttributeError):report['calendarCountryStatus']='unavailable'
  return rows,reports
 # Calendar is metadata only. Cache each season for six hours; at most one
 # year request per run. Preserve prior data on errors or incomplete refresh.
 try:
  cache=read_json(calendar_path,{'schema':1,'seasons':{}})
  if cache.get('schema')!=1 or not isinstance(cache.get('seasons'),dict):raise ValueError('Invalid calendar cache')
  years=[now.astimezone(TZ).year,now.astimezone(TZ).year+1]
  # Persist attempts independently from successful observations. An unavailable
  # optional endpoint must not monopolize the second free request each hour.
  attempts=cache.setdefault('optionalAttempts',{})
  if not isinstance(attempts,dict):raise ValueError('Invalid optional retry cache')
  allowed_scopes={f'calendar:{y}' for y in years}|{f'catalog:{k}' for k in CATALOG_URLS}|{'result_detail'}
  detail_attempts=cache.get('resultDetailAttempts',{})
  if not isinstance(detail_attempts,dict):raise ValueError('Invalid detail retry cache')
  candidate,detail_attempts,eligible_count=detail_attempt_selection(candidates,detail_attempts,now)
  report['detailEligibleUncooledMatches']=eligible_count
  for scope in list(attempts):
   if scope not in allowed_scopes:attempts.pop(scope)
  def retry_ready(scope):
   try:
    t=dt.datetime.fromisoformat(attempts[scope]);return t.tzinfo is None or t>now or now-t>=dt.timedelta(hours=2)
   except (KeyError,ValueError,TypeError):return True
  def record_attempt(scope):
   attempts[scope]=now.isoformat();save_json(calendar_path,cache)
  def due(year):
   if not retry_ready(f'calendar:{year}'):return False
   old=cache['seasons'].get(str(year),{})
   try:t=dt.datetime.fromisoformat(old['checkedAt']);return t.tzinfo is None or now-t>=dt.timedelta(hours=6) or t>now
   except (KeyError,ValueError,TypeError):return True
  # On every other hour give a due next-season request first chance.
  # Otherwise a failing current-season response can starve next year.
  order=years if int(now.timestamp()//3600)%2==0 else years[::-1]
  detail_priority=retry_ready('result_detail') and prioritize_result_detail(cache,now,candidate,attempts)
  report['boundedDetailPriority']=detail_priority
  year=None if detail_priority else next((y for y in order if due(y)),None)
  if year is not None and report['status'] in ('ok','partial'):
   if candidates:report['detailRecoveryStatus']='calendar_priority'
   q=calendar_events(optional_get(CALENDAR_URL+'?'+urllib.parse.urlencode({'year':year}),lambda:record_attempt(f'calendar:{year}')),year,dt.datetime.now(dt.timezone.utc) if request is None else now)
   partial=bool(q['rejected'] or q['paginationIncomplete'] or not q['events'])
   old=cache['seasons'].get(str(year),{})
   q['retainedConflictCount']=0
   q['retainedRegressionCount']=0
   if partial:
    # A partial board cannot silently replace a prior observed identity,
    # erase known dates or promote old evidence to a fresh observation.
    retained={e['id']:dict(e,retainedPrevious=True) for e in old.get('events',[]) if isinstance(e,dict) and e.get('id')}
    for e in q['events']:
     prev=retained.get(e['id'])
     if prev and prev.get('observedAt') and prev.get('provider')==PROVIDER and prev.get('source')==e.get('source'):
      fields=('name','from','to','country','city','level','series','venue')
      known=[k for k in fields if prev.get(k) not in (None,'')]
      if any(e.get(k) not in (None,'') and e[k]!=prev[k] for k in known):
       q['retainedConflictCount']+=1
       continue
      if any(e.get(k) in (None,'') for k in known):
       q['retainedRegressionCount']+=1
       continue
     retained[e['id']]=e
    q['events']=sorted(retained.values(),key=lambda e:(e.get('from') or '9999-12-31',e['id']))
   q['incompleteDates']=sum(not e.get('from') or not e.get('to') for e in q['events'])
   q['retainedCount']=sum(e.get('retainedPrevious') is True for e in q['events'])
   q['status']='partial' if partial else 'ok'
   cache['seasons'][str(year)]=q;cache['seasons']={str(y):cache['seasons'][str(y)] for y in years if str(y) in cache['seasons']}
   save_json(calendar_path,cache)
   reports.append({'provider':PROVIDER,'scope':'season_calendar','date':None,'status':q['status'],'matches':0,'year':year,'events':len(q['events']),'received':q['received'],'paginationIncomplete':q['paginationIncomplete'],'conflictingIds':q['conflictingIds'],'incompleteDates':q['incompleteDates'],'rejected':q['rejected'],'rejectionReasons':q['rejectionReasons'],'source':CALENDAR_URL,'retainedPrevious':partial,'retainedCount':q['retainedCount'],'retainedConflictCount':q['retainedConflictCount'],'retainedRegressionCount':q['retainedRegressionCount']})
  elif year is None and report['status'] in ('ok','partial'):
   catalogs=cache.setdefault('catalogs',{})
   if not isinstance(catalogs,dict):raise ValueError('Invalid reference cache')
   def catalog_due(kind):
    if not retry_ready(f'catalog:{kind}'):return False
    try:
     stamp=dt.datetime.fromisoformat(catalogs[kind]['checkedAt']);return stamp.tzinfo is None or now-stamp>=dt.timedelta(days=1) or stamp>now
    except (KeyError,ValueError,TypeError):return True
   kind=None if detail_priority else next((k for k in CATALOG_URLS if catalog_due(k)),None)
   if kind:
    try:
     if candidates:report['detailRecoveryStatus']='catalog_priority'
     q=catalog_entries(optional_get(CATALOG_URLS[kind],lambda:record_attempt(f'catalog:{kind}')),kind,dt.datetime.now(dt.timezone.utc) if request is None else now)
     catalogs[kind]=q;save_json(calendar_path,cache)
     reports.append({'provider':PROVIDER,'scope':'reference_catalog','catalog':kind,'date':None,'status':'ok','matches':0,'entries':len(q['entries']),'source':CATALOG_URLS[kind]})
    except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
     reports.append({'provider':PROVIDER,'scope':'reference_catalog','catalog':kind,'date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':CATALOG_URLS[kind],'error':type(e).__name__})
   elif candidate is not None and retry_ready('result_detail'):
    # Use the same optional slot; record the individual attempt before I/O.
    try:
     def mark_detail():
      detail_attempts[detail_attempt_key(candidate)]=now.isoformat()
      cache['resultDetailAttempts']=dict(sorted(detail_attempts.items(),key=lambda item:item[1],reverse=True)[:1000])
      record_attempt('result_detail')
     detail_diagnostics={}
     report['detailResponseShape']=detail_diagnostics
     row=recover_result_detail(candidate,optional_get('https://api.badmintonapi.com/v1/events/'+candidate['id'],mark_detail),dt.datetime.now(dt.timezone.utc) if request is None else now,days,reference,detail_diagnostics,cache)
     rows.append(row)
     report['detailRecoveryStatus']='recovered';report['detailRecoveredMatches']=1
     reports.append({'provider':PROVIDER,'scope':'yesterday_result_detail','date':row['date'],'status':'ok','matches':1,'source':URL,'candidateMatches':len(candidates)})
    except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
     report['detailRecoveryStatus']='request_deferred' if isinstance(e,Deferred) else 'detail_not_verified'
     report['detailFailureReason']='request_deferred' if isinstance(e,Deferred) else detail_failure_reason(e)
     reports.append({'provider':PROVIDER,'scope':'yesterday_result_detail','date':None,'status':'deferred' if isinstance(e,Deferred) else 'partial','matches':0,'source':URL,'candidateMatches':len(candidates),'error':'HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else type(e).__name__})
   else:
    if candidates:report['detailRecoveryStatus']='retry_cooldown' if not retry_ready('result_detail') else 'event_retry_cooldown'
    search=cache.setdefault('playerSearch',{})
    if not isinstance(search,dict):raise ValueError('Invalid player search cache')
    player_attempts=cache.setdefault('playerSearchAttempts',{})
    if not isinstance(player_attempts,dict):raise ValueError('Invalid player retry cache')
    # Keep failures separate from successful observations; prune expired entries.
    for k,stamp in list(player_attempts.items()):
     try:
      t=dt.datetime.fromisoformat(stamp)
      if t.tzinfo is None or not dt.timedelta(0)<=now-t<dt.timedelta(days=1):player_attempts.pop(k)
     except (ValueError,TypeError):player_attempts.pop(k)
    name=choose_player_query([*player_names,*search_names(rows)],search,now,player_attempts)
    if name:
     try:
      def mark_player():
       player_attempts[name.casefold()]=now.isoformat()
       cache['playerSearchAttempts']=dict(sorted(player_attempts.items(),key=lambda kv:kv[1],reverse=True)[:2000]);save_json(calendar_path,cache)
      q=player_search(optional_get(SEARCH_URL+'?'+urllib.parse.urlencode({'q':name,'kind':'player','limit':10}),mark_player),name,dt.datetime.now(dt.timezone.utc) if request is None else now)
      search[name.casefold()]=q
      cache['playerSearch']=dict(sorted(search.items(),key=lambda kv:kv[1].get('checkedAt',''),reverse=True)[:2000]);save_json(calendar_path,cache)
      reports.append({'provider':PROVIDER,'scope':'player_search','date':None,'status':'ok','matches':0,'candidates':len(q['candidates']),'cachedQueries':len(cache['playerSearch']),'source':SEARCH_URL,'bindingStatus':'unverified_candidates'})
     except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
      reports.append({'provider':PROVIDER,'scope':'player_search','date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':SEARCH_URL,'error':type(e).__name__})
 except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
  reports.append({'provider':PROVIDER,'scope':'season_calendar','date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':CALENDAR_URL,'error':type(e).__name__})
 try:
  cache=read_json(calendar_path,{'schema':1,'seasons':{}})
  if cache.get('schema')==1 and isinstance(cache.get('seasons'),dict):
   report['calendarCountryFilled']=recover_calendar_country(rows,cache,dt.datetime.now(dt.timezone.utc) if request is None else now)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):
  report['calendarCountryStatus']='unavailable'
 return rows,reports
,'',title)
 title=re.sub(r'[,.]\s*(?:men|women|mixed|ms|ws|md|wd|xd)$','',title)
 return ' '.join(title.split())

def calendar_title(value,year):
 # Strip the explicit matching season before OR after category removal.
 # A different explicit edition year is never discarded for association.
 title=calendar_categoryless_title(value)
 title=re.sub(r'^'+str(year)+r'\s+','',title)
 title=re.sub(r'\s+'+str(year)+r'$','',title)
 return ' '.join(title.split())

def calendar_edition_parts(value):
 # Used for diagnostics only. A same-series title in a different year
 # is not evidence that the source fixture belongs to this edition.
 title=calendar_categoryless_title(value)
 tokens=title.split()
 if not tokens:return '',None
 years=[int(x) for x in (tokens[0],tokens[-1]) if re.fullmatch(r'(?:19|20)\d{2}',x)]
 if len(set(years))!=1:return title,None
 year=years[0]
 return calendar_title(value,year),year

def edition_review_evidence(disputed,rows,now):
 # Review only: even a unique independent order-of-play match is not
 # sufficient to silently rewrite the source edition or merge identities.
 approved_source=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-order-of-play.py')))['approved_source']
 def fixture_key(r):
  try:
   day=calendar_date(r['date'])
   start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
   if start.tzinfo is None or start.astimezone(TZ).date()!=day or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False:return None
   if r.get('status') in ('cancelled','postponed','unconfirmed'):return None
   if any(not isinstance(p,dict) or p.get('mappingConflict') for p in r.get('alsoReportedBy',[]) or []):return None
   category=(r.get('gender'),r.get('discipline'))
   if category not in {v[:2] for v in CATEGORIES.values()}:return None
   n=2 if category[1]=='doubles' else 1
   sides=[]
   for k in ('a','b'):
    names=r[k].split('/')
    if len(names)!=n:return None
    names=[' '.join(x.casefold().split()) for x in names]
    if any(not player_name(x) or len(x.split())<2 or any(len(t.rstrip('.'))<2 for t in x.split()) for x in names):return None
    if len(set(names))!=n:return None
    sides.append(tuple(sorted(names)))
   if set(sides[0])&set(sides[1]):return None
   return (day,start,category,tuple(sorted(sides)))
  except (KeyError,TypeError,ValueError,AttributeError):return None
 official={}
 for r in rows:
  if r.get('provider')!='BWF import' or r.get('status')!='scheduled':continue
  p=r.get('tournamentCalendar')
  if not isinstance(p,dict):continue
  try:
   approved_source(r['source'])
   stamp=dt.datetime.fromisoformat(r['checkedAt'])
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24):continue
   if not all(isinstance(r.get(k),str) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',r[k]) for k in ('sourceEventId','sourceMatchId')):continue
   if r['id']!='bwf-badminton-'+r['sourceEventId']+'-'+r['sourceMatchId']:continue
   if CATEGORIES.get(r.get('category'),())[:2]!=(r.get('gender'),r.get('discipline')):continue
  except (KeyError,TypeError,ValueError,AttributeError):continue
  key=fixture_key(r)
  if key is not None:official.setdefault((key,p['id']),[]).append(r)
 stats={'disputedRows':len(disputed),'uniqueOfficialCandidates':0,'ambiguousOfficialCandidates':0,'noOfficialCandidate':0,'insufficientFixtureEvidence':0,'examples':[],'automaticCorrections':0}
 for row,events in disputed:
  key=fixture_key(row)
  if key is None:stats['insufficientFixtureEvidence']+=1;continue
  candidates=[r for eid in {e[0] for e in events} for r in official.get((key,eid),[])]
  if len(candidates)!=1:
   stats['ambiguousOfficialCandidates' if candidates else 'noOfficialCandidate']+=1;continue
  stats['uniqueOfficialCandidates']+=1
  if len(stats['examples'])<50:
   candidate=candidates[0]
   stats['examples'].append({'fixtureId':row['id'],'officialFixtureId':candidate['id'],'officialSource':candidate['source'],'calendarId':candidate['tournamentCalendar']['id'],'date':row['date'],'basis':'exact_full_names_kickoff_category_review_only'})
 return stats

def enrich_fixture_calendar(rows,cache,now):
 # Tournament-level evidence only. No player alias, match identity, prize
 # currency inference, or change to the canonical fixture's source IDs.
 result={'matched':0,'venue':0,'prizeMoney':0,'hostCountry':0,'ambiguous':0,'countryConflict':0,'staleOrUnverified':0,'unmatched':0,'editionYearConflict':0,'nativeIdDisambiguated':0,'countryFilled':0}
 reviews={};disputed=[]
 result['retainedFreshProof']=0
 # An unavailable cache is not a contradictory calendar observation.
 # Reuse only a still-fresh, independently revalidated attached proof
 # when neither relevant season has any cache entry at all.
 quality=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-data-quality.py')))
 cache=cache if isinstance(cache,dict) and cache.get('schema')==1 else {}
 seasons=cache.get('seasons',{})
 seasons=seasons if isinstance(seasons,dict) else {}
 catalog=cache.get('catalogs',{})
 countries=catalog.get('countries',{}) if isinstance(catalog,dict) else {}
 country_names={}
 try:
  stamp=dt.datetime.fromisoformat(countries['checkedAt'])
  if countries.get('source')==CATALOG_URLS['countries'] and countries.get('status')=='ok' and stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(days=7):
   for c in countries['entries']:
    if isinstance(c,dict) and isinstance(c.get('id'),str) and re.fullmatch(r'[A-Z]{3}',c['id']) and isinstance(c.get('name'),str) and c['name'].strip():
     country_names.setdefault(c['id'],set()).add(c['name'].strip())
 except (KeyError,TypeError,ValueError,AttributeError):country_names={}
 for row in rows:
  # Re-evaluate previously attached calendar evidence on every refresh.
  previous=row.pop('tournamentCalendar',None)
  if row.get('sourceConflicts') or any(isinstance(p,dict) and p.get('mappingConflict') for p in row.get('alsoReportedBy',[]) or []):
   result['staleOrUnverified']+=1;continue
  try:day=calendar_date(row['date'])
  except (KeyError,TypeError,ValueError):result['unmatched']+=1;continue
  if previous and not row.get('supplemental') and not any(str(y) in seasons for y in (day.year-1,day.year)):
   verified=quality['calendar_proof'](dict(row,tournamentCalendar=previous),now)
   # Preserve original observation time and only the known calendar
   # schema. In particular never infer a prize currency.
   if verified and isinstance(verified,dict):
    saved={k:verified[k] for k in ('id','name','from','to','provider','source','checkedAt','associationBasis') if k in verified}
    for k in ('city','venue','series','level','hostCountry'):
     if isinstance(verified.get(k),str) and verified[k].strip():saved[k]=verified[k]
    code=verified.get('hostCountryCode')
    if isinstance(code,str) and re.fullmatch(r'[A-Z]{3}',code) and code not in ('UNK','TBD','NIL'):
     saved['hostCountryCode']=code;result['hostCountry']+=1
    amount=verified.get('prizeMoney')
    if isinstance(amount,dict) and type(amount.get('amount')) is int and amount['amount']>=0 and amount.get('currency') is None:
     saved['prizeMoney']={'amount':amount['amount'],'currency':None};result['prizeMoney']+=1
    if saved.get('venue'):result['venue']+=1
    row['tournamentCalendar']=saved;result['matched']+=1;result['retainedFreshProof']+=1
    continue
  title=calendar_title(row.get('competition'),day.year)
  candidates=[];edition_conflict=False;edition_evidence=[]
  base_title,explicit_year=calendar_edition_parts(row.get('competition'))
  for year in (day.year-1,day.year):
   season=seasons.get(str(year),{})
   if not isinstance(season,dict):continue
   for e in season.get('events',[]):
    if not isinstance(e,dict) or not title:continue
    try:
     if not calendar_date(e['from'])<=day<=calendar_date(e['to']):continue
    except (KeyError,TypeError,ValueError):continue
    event_title=calendar_title(e.get('name'),year)
    if (explicit_year is None or explicit_year==year) and event_title==calendar_title(row.get('competition'),year):candidates.append(e)
    elif explicit_year is not None and explicit_year!=year and base_title and event_title==base_title:
     # Diagnostic only; confirm actual calendar provenance and date evidence.
     try:
      stamp=dt.datetime.fromisoformat(e['observedAt'])
      if stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24) and e.get('retainedPrevious') is False and e.get('provider')==PROVIDER and e.get('source')=='https://badmintonapi.com/documentation/calendar' and e.get('dateStatus')=='confirmed_range' and re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',e['id']):
       edition_conflict=True
       edition_evidence.append((e['id'],e['name'],e['from'],e['to'],year))
     except (KeyError,TypeError,ValueError,AttributeError):pass
  # A native exact tournament ID may disambiguate otherwise identical
  # labels/date ranges; it must never override a conflicting edition year.
  native=row.get('sourceTournamentId')
  if len(candidates)>1 and row.get('provider')==PROVIDER and isinstance(native,str) and re.fullmatch(r'tr_[A-Za-z0-9_-]{1,80}',native):
   exact=[e for e in candidates if e.get('id')=='badmintonapi-'+native]
   if len(exact)==1:candidates=exact;result['nativeIdDisambiguated']+=1
  if len(candidates)!=1:
   result['ambiguous' if len(candidates)>1 else 'unmatched']+=1
   if not candidates and edition_conflict:
    result['editionYearConflict']+=1
    disputed.append((row,edition_evidence))
    # Keep the disputed source label and candidate proof separate. Never
    # publish candidate metadata as a verified match association.
    key=(str(row.get('provider') or 'unknown'),str(row.get('competition') or ''),explicit_year,tuple(sorted(set(edition_evidence))))
    entry=reviews.setdefault(key,{'provider':key[0],'fixtureLabel':key[1],'fixtureYear':explicit_year,'matches':0,'firstDate':day.isoformat(),'lastDate':day.isoformat(),'candidates':[{'id':a,'name':b,'from':c,'to':d,'season':y} for a,b,c,d,y in key[3]],'sampleMatchIds':[]})
    entry['matches']+=1;entry['firstDate']=min(entry['firstDate'],day.isoformat());entry['lastDate']=max(entry['lastDate'],day.isoformat())
    if len(entry['sampleMatchIds'])<5 and isinstance(row.get('id'),str):entry['sampleMatchIds'].append({'id':row['id'],'date':day.isoformat()})
   continue
  e=candidates[0]
  try:
   stamp=dt.datetime.fromisoformat(e['observedAt'])
   if stamp.tzinfo is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24) or e.get('retainedPrevious') is not False or e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar' or e.get('dateStatus')!='confirmed_range' or not re.fullmatch(r'badmintonapi-tr_[A-Za-z0-9_-]{1,80}',e['id']):raise ValueError('Unverified tournament')
   if row.get('provider')==PROVIDER and row.get('sourceTournamentId') and e['id']!='badmintonapi-'+row['sourceTournamentId']:raise ValueError('Conflicting tournament ID')
  except (KeyError,TypeError,ValueError,AttributeError):
   result['staleOrUnverified']+=1;continue
  code=e.get('country')
  names=country_names.get(code,set()) if isinstance(code,str) else set()
  host=next(iter(names)) if len(names)==1 else None
  current=row.get('country')
  current=current.strip().casefold() if isinstance(current,str) else ''
  if current not in ('','world','international','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') and (not isinstance(code,str) or current not in {code.casefold(),*(n.casefold() for n in names)}):
   result['countryConflict']+=1;continue
  proof={'id':e['id'],'name':e['name'],'from':e['from'],'to':e['to'],'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'associationBasis':'exact_event_title_season_and_confirmed_date_range'}
  if isinstance(code,str) and re.fullmatch(r'[A-Z]{3}',code) and code not in ('UNK','TBD','NIL'):
   proof['hostCountryCode']=code
   if host:proof['hostCountry']=host
   result['hostCountry']+=1
   # Only a missing country may inherit the uniquely associated fresh
   # tournament host. Keep generic World and explicit source claims intact.
   # Record the calendar observation, not a fabricated match observation.
   proofs=row.get('fieldEvidence',{})
   missing=current in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
   if missing and isinstance(proofs,dict) and 'country' not in proofs and isinstance(row.get('id'),str) and row['id'].strip():
    row['country']=code
    row['countryBasis']='verified_tournament_host'
    row.setdefault('fieldEvidence',{})['country']={'provider':PROVIDER,'source':e['source'],'checkedAt':stamp.isoformat(),'sourceTournamentId':e['id'].removeprefix('badmintonapi-'),'sourceMatchId':row['id'],'associationBasis':proof['associationBasis']}
    result['countryFilled']+=1
  for k in ('city','venue','series','level'):
   if isinstance(e.get(k),str) and e[k].strip():proof[k]=e[k].strip()
  if proof.get('venue'):result['venue']+=1
  if type(e.get('prizeMoney')) is int and e['prizeMoney']>=0:
   # Calendar docs give the recorded integer, not its currency.
   proof['prizeMoney']={'amount':e['prizeMoney'],'currency':None};result['prizeMoney']+=1
  row['tournamentCalendar']=proof;result['matched']+=1
 ordered=sorted(reviews.values(),key=lambda r:(-r['matches'],r['provider'],r['fixtureLabel']))
 result['editionReviewGroupCount']=len(ordered)
 result['editionReview']=ordered[:50]
 result['editionEvidenceReview']=edition_review_evidence(disputed,rows,now) if disputed else {'disputedRows':0,'uniqueOfficialCandidates':0,'ambiguousOfficialCandidates':0,'noOfficialCandidate':0,'insufficientFixtureEvidence':0,'examples':[],'automaticCorrections':0}
 return result

def prioritize_result_detail(cache,now,candidate,attempts):
 # Yesterday results expire, unlike reference catalogs. Allow a bounded
 # priority slot only while the current season has recent usable evidence.
 # A real detail attempt yields priority back to calendar/catalog for 4h.
 if candidate is None:return False
 try:
  last=dt.datetime.fromisoformat(attempts['result_detail'])
  if last.tzinfo is not None and dt.timedelta(0)<=now-last<dt.timedelta(hours=4):return False
 except (KeyError,ValueError,TypeError):pass
 try:
  season=cache['seasons'][str(now.astimezone(TZ).year)]
  checked=dt.datetime.fromisoformat(season['checkedAt'])
  if checked.tzinfo is None or not dt.timedelta(0)<=now-checked<=dt.timedelta(hours=12):return False
  if season.get('status') not in ('ok','partial'):return False
  for e in season['events']:
   if not isinstance(e,dict) or e.get('retainedPrevious') is not False or e.get('provider')!=PROVIDER or e.get('source')!='https://badmintonapi.com/documentation/calendar':continue
   try:
    stamp=dt.datetime.fromisoformat(e['observedAt'])
    if stamp.tzinfo is not None and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=12):return True
   except (KeyError,ValueError,TypeError):continue
 except (KeyError,TypeError,ValueError,AttributeError):return False
 return False

def collect_free(now,days,calendar_path=CALENDAR,ledger_path=LEDGER,request=None,player_names=()):
 key=os.environ.get('BADMINTONAPI_FREE_KEY','')
 if request is None and (not key.strip() or os.environ.get('BADMINTONAPI_PUBLICATION_APPROVED')!='true'):
  rows,report=collect(now,days);return rows,[report]
 remaining=None;minute=None;blocked=False
 def network(url,on_reserved=None):
  nonlocal remaining,minute,blocked
  if blocked or remaining is not None and remaining<=0 or minute is not None and minute<=0:raise Deferred('Provider quota unavailable')
  if not LIFECYCLE['request_allowed']('badmintonapi',os.environ,dt.datetime.now(dt.timezone.utc)):
   raise Deferred('Lifecycle policy deferred request')
  reserve(ledger_path,dt.datetime.now(dt.timezone.utc),paced=True)
  if on_reserved is not None:on_reserved()
  req=urllib.request.Request(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=7) as res:
    for h,field in [('X-Quota-Remaining','daily'),('X-RateLimit-Remaining','minute')]:
     v=res.headers.get(h)
     if isinstance(v,str) and v.isdecimal():
      if field=='daily':remaining=int(v)
      else:minute=int(v)
    body=res.read(5000001)
   if remaining==0:record_backoff(ledger_path,dt.datetime.now(dt.timezone.utc),daily_exhausted=True)
   if len(body)>5000000:raise ValueError('Response too large')
   return json.loads(body)
  except urllib.error.HTTPError as e:
   if e.code in (401,403,429):blocked=True
   if e.code==429:
    try:record_backoff(ledger_path,dt.datetime.now(dt.timezone.utc),e.headers.get('Retry-After') if e.headers else None,daily_exhausted=bool(e.headers and e.headers.get('X-Quota-Remaining')=='0'))
    except (OSError,ValueError,TypeError):raise Deferred('Provider rate limit; unable to persist cooldown') from None
   raise
 get=request or network
 def optional_get(url,mark):
  # A locally deferred request must not start an endpoint retry cooldown.
  # Once reserved, record before I/O even if the provider returns an error.
  if request is not None:
   mark();return request(url)
  return network(url,on_reserved=mark)
 candidates=[]
 try:
  reference_cache=read_json(calendar_path,{'schema':1})
  reference=player_reference_index(reference_cache,now)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):reference_cache={};reference={}
 try:rows,report=collect(now,days,fetch=lambda:get(URL),enabled=True,detail_candidates=candidates,player_reference=reference,tournament_cache=reference_cache)
 except Deferred as e:rows,report=[],{'provider':PROVIDER,'date':None,'scope':'yesterday UTC results only','status':'deferred','matches':0,'error':str(e)}
 reports=[report]
 report['referencePlayerIds']=len(reference)
 report['detailRecoveryStatus']='eligible' if candidates else 'no_eligible_candidates' if report.get('status') in ('ok','partial') else 'results_unavailable'
 # Do not mark an optional endpoint attempted when the provider has already
 # declared the budget exhausted. Preserve all stored reference observations.
 if request is None and (blocked or remaining==0 or minute==0):
  if candidates:report['detailRecoveryStatus']='provider_budget_deferred'
  reports.append({'provider':PROVIDER,'scope':'reference_catalog','date':None,'status':'deferred','matches':0,'error':'Provider request budget unavailable'})
  try:
   cache=read_json(calendar_path,{'schema':1,'seasons':{}})
   report['calendarCountryFilled']=recover_calendar_country(rows,cache,dt.datetime.now(dt.timezone.utc))
  except (OSError,ValueError,TypeError,KeyError,AttributeError):report['calendarCountryStatus']='unavailable'
  return rows,reports
 # Calendar is metadata only. Cache each season for six hours; at most one
 # year request per run. Preserve prior data on errors or incomplete refresh.
 try:
  cache=read_json(calendar_path,{'schema':1,'seasons':{}})
  if cache.get('schema')!=1 or not isinstance(cache.get('seasons'),dict):raise ValueError('Invalid calendar cache')
  years=[now.astimezone(TZ).year,now.astimezone(TZ).year+1]
  # Persist attempts independently from successful observations. An unavailable
  # optional endpoint must not monopolize the second free request each hour.
  attempts=cache.setdefault('optionalAttempts',{})
  if not isinstance(attempts,dict):raise ValueError('Invalid optional retry cache')
  allowed_scopes={f'calendar:{y}' for y in years}|{f'catalog:{k}' for k in CATALOG_URLS}|{'result_detail'}
  detail_attempts=cache.get('resultDetailAttempts',{})
  if not isinstance(detail_attempts,dict):raise ValueError('Invalid detail retry cache')
  candidate,detail_attempts,eligible_count=detail_attempt_selection(candidates,detail_attempts,now)
  report['detailEligibleUncooledMatches']=eligible_count
  for scope in list(attempts):
   if scope not in allowed_scopes:attempts.pop(scope)
  def retry_ready(scope):
   try:
    t=dt.datetime.fromisoformat(attempts[scope]);return t.tzinfo is None or t>now or now-t>=dt.timedelta(hours=2)
   except (KeyError,ValueError,TypeError):return True
  def record_attempt(scope):
   attempts[scope]=now.isoformat();save_json(calendar_path,cache)
  def due(year):
   if not retry_ready(f'calendar:{year}'):return False
   old=cache['seasons'].get(str(year),{})
   try:t=dt.datetime.fromisoformat(old['checkedAt']);return t.tzinfo is None or now-t>=dt.timedelta(hours=6) or t>now
   except (KeyError,ValueError,TypeError):return True
  # On every other hour give a due next-season request first chance.
  # Otherwise a failing current-season response can starve next year.
  order=years if int(now.timestamp()//3600)%2==0 else years[::-1]
  detail_priority=retry_ready('result_detail') and prioritize_result_detail(cache,now,candidate,attempts)
  report['boundedDetailPriority']=detail_priority
  year=None if detail_priority else next((y for y in order if due(y)),None)
  if year is not None and report['status'] in ('ok','partial'):
   if candidates:report['detailRecoveryStatus']='calendar_priority'
   q=calendar_events(optional_get(CALENDAR_URL+'?'+urllib.parse.urlencode({'year':year}),lambda:record_attempt(f'calendar:{year}')),year,dt.datetime.now(dt.timezone.utc) if request is None else now)
   partial=bool(q['rejected'] or q['paginationIncomplete'] or not q['events'])
   old=cache['seasons'].get(str(year),{})
   q['retainedConflictCount']=0
   q['retainedRegressionCount']=0
   if partial:
    # A partial board cannot silently replace a prior observed identity,
    # erase known dates or promote old evidence to a fresh observation.
    retained={e['id']:dict(e,retainedPrevious=True) for e in old.get('events',[]) if isinstance(e,dict) and e.get('id')}
    for e in q['events']:
     prev=retained.get(e['id'])
     if prev and prev.get('observedAt') and prev.get('provider')==PROVIDER and prev.get('source')==e.get('source'):
      fields=('name','from','to','country','city','level','series','venue')
      known=[k for k in fields if prev.get(k) not in (None,'')]
      if any(e.get(k) not in (None,'') and e[k]!=prev[k] for k in known):
       q['retainedConflictCount']+=1
       continue
      if any(e.get(k) in (None,'') for k in known):
       q['retainedRegressionCount']+=1
       continue
     retained[e['id']]=e
    q['events']=sorted(retained.values(),key=lambda e:(e.get('from') or '9999-12-31',e['id']))
   q['incompleteDates']=sum(not e.get('from') or not e.get('to') for e in q['events'])
   q['retainedCount']=sum(e.get('retainedPrevious') is True for e in q['events'])
   q['status']='partial' if partial else 'ok'
   cache['seasons'][str(year)]=q;cache['seasons']={str(y):cache['seasons'][str(y)] for y in years if str(y) in cache['seasons']}
   save_json(calendar_path,cache)
   reports.append({'provider':PROVIDER,'scope':'season_calendar','date':None,'status':q['status'],'matches':0,'year':year,'events':len(q['events']),'received':q['received'],'paginationIncomplete':q['paginationIncomplete'],'conflictingIds':q['conflictingIds'],'incompleteDates':q['incompleteDates'],'rejected':q['rejected'],'rejectionReasons':q['rejectionReasons'],'source':CALENDAR_URL,'retainedPrevious':partial,'retainedCount':q['retainedCount'],'retainedConflictCount':q['retainedConflictCount'],'retainedRegressionCount':q['retainedRegressionCount']})
  elif year is None and report['status'] in ('ok','partial'):
   catalogs=cache.setdefault('catalogs',{})
   if not isinstance(catalogs,dict):raise ValueError('Invalid reference cache')
   def catalog_due(kind):
    if not retry_ready(f'catalog:{kind}'):return False
    try:
     stamp=dt.datetime.fromisoformat(catalogs[kind]['checkedAt']);return stamp.tzinfo is None or now-stamp>=dt.timedelta(days=1) or stamp>now
    except (KeyError,ValueError,TypeError):return True
   kind=None if detail_priority else next((k for k in CATALOG_URLS if catalog_due(k)),None)
   if kind:
    try:
     if candidates:report['detailRecoveryStatus']='catalog_priority'
     q=catalog_entries(optional_get(CATALOG_URLS[kind],lambda:record_attempt(f'catalog:{kind}')),kind,dt.datetime.now(dt.timezone.utc) if request is None else now)
     catalogs[kind]=q;save_json(calendar_path,cache)
     reports.append({'provider':PROVIDER,'scope':'reference_catalog','catalog':kind,'date':None,'status':'ok','matches':0,'entries':len(q['entries']),'source':CATALOG_URLS[kind]})
    except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
     reports.append({'provider':PROVIDER,'scope':'reference_catalog','catalog':kind,'date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':CATALOG_URLS[kind],'error':type(e).__name__})
   elif candidate is not None and retry_ready('result_detail'):
    # Use the same optional slot; record the individual attempt before I/O.
    try:
     def mark_detail():
      detail_attempts[detail_attempt_key(candidate)]=now.isoformat()
      cache['resultDetailAttempts']=dict(sorted(detail_attempts.items(),key=lambda item:item[1],reverse=True)[:1000])
      record_attempt('result_detail')
     detail_diagnostics={}
     report['detailResponseShape']=detail_diagnostics
     row=recover_result_detail(candidate,optional_get('https://api.badmintonapi.com/v1/events/'+candidate['id'],mark_detail),dt.datetime.now(dt.timezone.utc) if request is None else now,days,reference,detail_diagnostics,cache)
     rows.append(row)
     report['detailRecoveryStatus']='recovered';report['detailRecoveredMatches']=1
     reports.append({'provider':PROVIDER,'scope':'yesterday_result_detail','date':row['date'],'status':'ok','matches':1,'source':URL,'candidateMatches':len(candidates)})
    except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
     report['detailRecoveryStatus']='request_deferred' if isinstance(e,Deferred) else 'detail_not_verified'
     report['detailFailureReason']='request_deferred' if isinstance(e,Deferred) else detail_failure_reason(e)
     reports.append({'provider':PROVIDER,'scope':'yesterday_result_detail','date':None,'status':'deferred' if isinstance(e,Deferred) else 'partial','matches':0,'source':URL,'candidateMatches':len(candidates),'error':'HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else type(e).__name__})
   else:
    if candidates:report['detailRecoveryStatus']='retry_cooldown' if not retry_ready('result_detail') else 'event_retry_cooldown'
    search=cache.setdefault('playerSearch',{})
    if not isinstance(search,dict):raise ValueError('Invalid player search cache')
    player_attempts=cache.setdefault('playerSearchAttempts',{})
    if not isinstance(player_attempts,dict):raise ValueError('Invalid player retry cache')
    # Keep failures separate from successful observations; prune expired entries.
    for k,stamp in list(player_attempts.items()):
     try:
      t=dt.datetime.fromisoformat(stamp)
      if t.tzinfo is None or not dt.timedelta(0)<=now-t<dt.timedelta(days=1):player_attempts.pop(k)
     except (ValueError,TypeError):player_attempts.pop(k)
    name=choose_player_query([*player_names,*search_names(rows)],search,now,player_attempts)
    if name:
     try:
      def mark_player():
       player_attempts[name.casefold()]=now.isoformat()
       cache['playerSearchAttempts']=dict(sorted(player_attempts.items(),key=lambda kv:kv[1],reverse=True)[:2000]);save_json(calendar_path,cache)
      q=player_search(optional_get(SEARCH_URL+'?'+urllib.parse.urlencode({'q':name,'kind':'player','limit':10}),mark_player),name,dt.datetime.now(dt.timezone.utc) if request is None else now)
      search[name.casefold()]=q
      cache['playerSearch']=dict(sorted(search.items(),key=lambda kv:kv[1].get('checkedAt',''),reverse=True)[:2000]);save_json(calendar_path,cache)
      reports.append({'provider':PROVIDER,'scope':'player_search','date':None,'status':'ok','matches':0,'candidates':len(q['candidates']),'cachedQueries':len(cache['playerSearch']),'source':SEARCH_URL,'bindingStatus':'unverified_candidates'})
     except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
      reports.append({'provider':PROVIDER,'scope':'player_search','date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':SEARCH_URL,'error':type(e).__name__})
 except (Deferred,OSError,ValueError,KeyError,TypeError,AttributeError) as e:
  reports.append({'provider':PROVIDER,'scope':'season_calendar','date':None,'status':'deferred' if isinstance(e,Deferred) else 'failed','matches':0,'source':CALENDAR_URL,'error':type(e).__name__})
 try:
  cache=read_json(calendar_path,{'schema':1,'seasons':{}})
  if cache.get('schema')==1 and isinstance(cache.get('seasons'),dict):
   report['calendarCountryFilled']=recover_calendar_country(rows,cache,dt.datetime.now(dt.timezone.utc) if request is None else now)
 except (OSError,ValueError,TypeError,KeyError,AttributeError):
  report['calendarCountryStatus']='unavailable'
 return rows,reports
