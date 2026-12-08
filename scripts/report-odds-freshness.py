"""Audit actual odds observations separately from successful fixture downloads."""
import datetime as dt,gzip,json,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';TZ=ZoneInfo('Asia/Bangkok')
SPORTS=('tennis','football','basketball','volleyball','badminton')
MARKETS=('1x2','doubleChance','moneyline','handicap','totals','setHandicap','gameHandicap','correctScore','oddEven')
def read(p,default):
 if not p.exists():return default
 b=p.read_bytes();return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def instant(v):
 try:
  t=dt.datetime.fromisoformat(v)
  return t if t.tzinfo is not None else None
 except (ValueError,TypeError):return None
def norm(v):return str(v or '').strip().lower().replace('-','_').replace(' ','_')
HISTORICAL={'opening','previous','open','close','closing','final'}
def historical(r):return any(norm(r.get(k)) in HISTORICAL for k in ('phase','stage'))
def observation_is_current(r):return norm(r.get('observationBasis'))!='last_price_change'
def named_book(r):
 v=r.get('bookmaker')
 # Keep the audit consistent with the source recovery eligibility policy.
 return v.strip().casefold() if isinstance(v,str) and v.strip().casefold() not in ('','ไม่ระบุ bookmaker','unknown','not disclosed','not_disclosed','n/a','-') else None
def valid_id(v):return isinstance(v,str) and bool(v.strip()) or type(v) is int
def quote_stage(r):
 phase,stage=norm(r.get('phase')),norm(r.get('stage'))
 live={'live','inplay','in_play'};pre={'prematch','pre_match','pre_game','pregame'}
 l=phase in live or stage in live or r.get('inPlay') is True
 p=phase in pre or stage in pre or r.get('inPlay') is False
 return 'unknown' if l==p else 'inplay' if l else 'prematch'
def fresh_live_ids(fixture,sport,now):
 latest={}
 for r in fixture.get('matches',[]):
  if sport=='tennis':
   if not isinstance(r,list) or len(r)<=16 or not isinstance(r[16],dict):continue
   mid,status,stamp=r[0],r[5],r[16].get('checkedAt')
  else:
   if not isinstance(r,dict):continue
   mid,status,stamp=r.get('id'),r.get('status'),r.get('checkedAt')
  t=instant(stamp)
  if not valid_id(mid) or not t or not 0<=(now-t).total_seconds()<=3600:continue
  previous=latest.get(mid)
  if previous is None or t>previous[0]:latest[mid]=(t,{status=='live'})
  elif t==previous[0]:previous[1].add(status=='live')
 return {mid for mid,(_,states) in latest.items() if states=={True}}
def inplay_summary(records,ids,live_ids,now,archive_present):
 stages={k:0 for k in ('inplay','prematch','unknown')}
 live=[];seen=set()
 for r in records:
  if not isinstance(r,dict):continue
  t=instant(r.get('checkedAt'));price=r.get('price')
  if type(price) not in (int,float) or not 1<price<100000 or not t or t>now or not valid_id(r.get('matchId')) or r.get('market') not in MARKETS:continue
  key=json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(',',':'))
  if key in seen:continue
  seen.add(key)
  stage=quote_stage(r);stages[stage]+=1
  if stage=='inplay' and not historical(r):live.append((r,t))
 fresh=[(r,t) for r,t in live if observation_is_current(r) and (now-t).total_seconds()<=3600]
 fresh_ids={r['matchId'] for r,t in fresh}
 covered=fresh_ids & live_ids
 markets={}
 for market in MARKETS:
  rows=[(r,t) for r,t in live if r['market']==market]
  recent=[(r,t) for r,t in fresh if r['market']==market]
  books={named_book(r) for r,t in recent if named_book(r)}
  markets[market]={'recordedQuotes':len(rows),'freshQuotes':len(recent),'freshMatches':len({r['matchId'] for r,t in recent}),'freshNamedBookmakers':len(books)}
 return {'archivePresent':archive_present,'stageRecords':stages,'inplayCurrentObservations':len(live),'freshQuotes':len(fresh),'freshMatches':len(fresh_ids),'freshPrimaryMatches':len(fresh_ids & ids),'freshNonPrimaryMatches':len(fresh_ids-ids),'freshLiveFixtureMatches':len(live_ids),'freshLiveFixturesWithInplayOdds':len(covered),'freshLiveFixtureCoveragePct':round(100*len(covered)/len(live_ids),2) if archive_present and live_ids else None,'coverageTargetPct':80,'markets':markets}
# Complete, comparable prices must be observed together at one named bookmaker.
# Do not combine opening/closing, different lines, periods, sources or snapshots.
REQUIRED_SELECTIONS={'moneyline':{'a','b'},'1x2':{'a','x','b'},'doubleChance':{'1x','12','x2'},'handicap':{'a','b'},'totals':{'over','under'},'setHandicap':{'a','b'},'gameHandicap':{'a','b'},'oddEven':{'odd','even'}}
def conflicting_phase(r):
 phase,stage=norm(r.get('phase')),norm(r.get('stage'))
 live={'live','inplay','in_play'};pre={'prematch','pre_match','pre_game','pregame'}
 return (phase in live or stage in live or r.get('inPlay') is True) and (phase in pre or stage in pre or r.get('inPlay') is False)

def complete_groups(values,market):
 required=REQUIRED_SELECTIONS.get(market)
 if required is None:return None
 groups={}
 for r,t in values:
  book=named_book(r);price=r.get('price')
  if not book or not isinstance(r.get('selection'),str) or type(price) not in (int,float) or not 1<price<100000 or r.get('identityVerified') is False or historical(r) or not observation_is_current(r):continue
  sel=r['selection'].strip().casefold()
  if sel not in required:continue
  dimensions=(r.get('period'),r.get('unit'),r.get('line'),r.get('source'),r.get('provider'),r.get('sourceMatchId'),r.get('observationBasis'))
  if not dimensions[0] or not dimensions[1]:continue
  if market in ('handicap','totals','setHandicap','gameHandicap') and dimensions[2] in (None,''):continue
  # A contradictory explicit phase is not an unknown legacy observation.
  if conflicting_phase(r):continue
  key=(r['matchId'],book,t,quote_stage(r),json.dumps(dimensions,sort_keys=True,ensure_ascii=False))
  groups.setdefault(key,{}).setdefault(sel,set()).add(price)
 return groups

def complete_fresh_matches(values,market,now):
 required=REQUIRED_SELECTIONS.get(market)
 if required is None:return None
 groups=complete_groups([(r,t) for r,t in values if 0<=(now-t).total_seconds()<=3600],market)
 return {key[0] for key,sides in groups.items() if required<=sides.keys() and all(len(p)==1 for p in sides.values())}

def summarize(records,ids,now):
 rows={m:[] for m in MARKETS}
 for r in records:
  if not isinstance(r,dict) or not valid_id(r.get('matchId')) or r.get('matchId') not in ids or r.get('market') not in MARKETS:continue
  price=r.get('price');t=instant(r.get('checkedAt'))
  if not isinstance(price,(int,float)) or not 1<price<100000 or not t or t>now:continue
  # Historical opening and previous prices are not new current observations.
  if historical(r) or not observation_is_current(r):continue
  rows[r['market']].append((r,t))
 result={}
 for m,values in rows.items():
  fresh=[(r,t) for r,t in values if (now-t).total_seconds()<=3600]
  known=lambda r:bool(named_book(r))
  groups=complete_groups(fresh,m)
  conflicts={key[0] for key,sides in (groups or {}).items() if any(len(p)>1 for p in sides.values())}
  complete=complete_fresh_matches(fresh,m,now)
  coverage=round(100*len(complete)/len(ids),2) if complete is not None and ids else None
  result[m]={'matchesWithRecordedPrices':len({r['matchId'] for r,t in values}),
   'matchesWithFreshPrices':len({r['matchId'] for r,t in fresh}),
   'matchesWithFreshNamedBookmaker':len({r['matchId'] for r,t in fresh if known(r)}),
   'freshQuoteRecords':len(fresh),
   'matchesWithConflictingFreshQuotes':len(conflicts) if groups is not None else None,
   'matchesWithCompleteFreshPrices':len(complete) if complete is not None else None,
   'completeFreshCoveragePct':coverage,
   'completeFreshCoverageTargetPct':80,
   'completeFreshCoverageStatus':'not_measured' if coverage is None else 'meets_target' if coverage>=80 else 'below_target',
   'latestObservedAt':max((t for r,t in values),default=now).isoformat() if values else None,
   'status':'fresh' if fresh else 'stale' if values else 'no_verified_current_prices'}
 return result
def tennis_winner_audit(records,ids,now):
 pairs={};conflicts=set()
 for r in records:
  if not isinstance(r,dict) or not valid_id(r.get('matchId')) or r['matchId'] not in ids:continue
  if r.get('market')!='moneyline' or r.get('period')!='match' or r.get('selection') not in ('A','B'):continue
  t=instant(r.get('checkedAt'));p=r.get('price');book=named_book(r)
  if not t or t>now or not book or type(p) not in (int,float) or not 1<p<100000 or historical(r) or not observation_is_current(r):continue
  provider=norm(r.get('provider')) or 'unknown'
  if not r.get('unit') or r.get('identityVerified') is False or conflicting_phase(r):continue
  dimensions=(r.get('source'),r.get('unit'),r.get('line'),r.get('sourceMatchId'),r.get('observationBasis'))
  key=(r['matchId'],provider,book,t,json.dumps(dimensions,sort_keys=True,ensure_ascii=False),quote_stage(r))
  pairs.setdefault(key,{}).setdefault(r['selection'],set()).add(p)
 conflicts={k[0] for k,v in pairs.items() if any(len(prices)>1 for prices in v.values())}
 complete={k for k,v in pairs.items() if v.keys()=={'A','B'} and all(len(prices)==1 for prices in v.values())}
 fresh={k for k in complete if (now-k[3]).total_seconds()<=3600}
 recorded_ids={k[0] for k in complete};fresh_ids={k[0] for k in fresh}
 providers={p:{k[0] for k in fresh if k[1]==p} for p in sorted({k[1] for k in pairs})}
 return {'matchesWithConflictingQuotes':len(conflicts),'gapReasons':winner_gap_reasons(pairs,ids,recorded_ids,fresh_ids),'fixtureCount':len(ids),'completeFreshMatches':len(fresh_ids),'completeStaleMatches':len(recorded_ids-fresh_ids),'missingCompleteMatches':len(ids-recorded_ids),'coveragePct':round(100*len(fresh_ids)/len(ids),2) if ids else None,'targetPct':80,'stretchTargetPct':91.2,'providers':{p:{'freshMatches':len(v),'exclusiveFreshMatches':len(v-set().union(*(other for name,other in providers.items() if name!=p)))} for p,v in providers.items()},'recoveryMatchIds':sorted(ids-fresh_ids,key=str)}
def winner_gap_reasons(pairs,ids,recorded_ids,fresh_ids):
 observed={k[0] for k in pairs}
 return {'noValidCurrentObservation':len(ids-observed),'partialOrUnpairedOnly':len(observed-recorded_ids),'completeButStale':len(recorded_ids-fresh_ids)}
def tennis_source_gap_audit(missing_ids,day,now,attempt):
 # Attribute current archive gaps only to exact IDs in a recent dated
 # source batch. An old or absent batch cannot explain a current gap.
 missing=set(missing_ids)
 counts={}
 groups={}
 identity_reasons={}
 identity_pages={}
 recovery_lanes={}
 dated=attempt.get('lastHourlyAttemptByFixtureDate',{}) if isinstance(attempt,dict) else {}
 batch=dated.get(day,{}) if isinstance(dated,dict) else {}
 if not isinstance(batch,dict):batch={}
 start=instant(batch.get('lastAttemptAt'));end=instant(batch.get('finishedAt'))
 audit=batch.get('audit')
 rows=audit.get('winnerFixtureOutcomes') if isinstance(audit,dict) else None
 valid_batch=bool(start and end and start<=end<=now and (now-end).total_seconds()<=3600 and isinstance(rows,dict) and rows)
 rolling=attempt.get('recentWinnerFixtureOutcomes',{}) if isinstance(attempt,dict) else {}
 rolling=rolling.get(day,{}) if isinstance(rolling,dict) else {}
 if not isinstance(rolling,dict):rolling={}
 known={'source_reports_zero','identity_rejected','complete_ab','partial_or_nonmatch_ab','advertised_but_unparsed','unconfirmed_no_quotes','rate_limited','access_denied','request_or_parse_error','conflicting_attempt'}
 for mid in sorted(missing,key=str):
  row=rows.get(mid) if valid_batch else None
  stamp=instant(row.get('checkedAt')) if isinstance(row,dict) else None
  if not stamp or not start<=stamp<=end or not 0<=(now-stamp).total_seconds()<=3600:row=None;stamp=None
  saved=rolling.get(mid)
  saved_stamp=instant(saved.get('checkedAt')) if isinstance(saved,dict) else None
  if saved_stamp and 0<=(now-saved_stamp).total_seconds()<=3600 and (not stamp or saved_stamp>=stamp):
   if stamp==saved_stamp and any(row.get(k)!=saved.get(k) for k in ('outcome','category','status','identityReason','identityPageStructure')):
    row={'outcome':'conflicting_attempt','category':'unknown','status':'unknown','checkedAt':saved_stamp.isoformat()}
   else:row=saved
   stamp=saved_stamp
  category='unknown';reason='no_recent_fixture_attempt'
  if isinstance(row,dict):
   if stamp and 0<=(now-stamp).total_seconds()<=3600:
    outcome=row.get('outcome')
    if isinstance(outcome,str) and outcome in known:
     reason='source_complete_archive_gap' if outcome=='complete_ab' else outcome
     label=row.get('category')
     if isinstance(label,str) and label:category=label
  counts[reason]=counts.get(reason,0)+1
  groups.setdefault(category,{}).setdefault(reason,[]).append(mid)
  # These are diagnostic work queues, not proof that another source has odds.
  if reason=='identity_rejected':
   detail=row.get('identityReason')
   detail=detail if isinstance(detail,str) and detail in ('scoreboard_missing','invalid_expected_identity','source_participant_missing','conflicting_or_incomplete_scoreboards','participant_set_mismatch') else 'unspecified'
   identity_reasons.setdefault(detail,[]).append(mid)
   if detail=='scoreboard_missing':
    shape=row.get('identityPageStructure')
    shape=shape if isinstance(shape,str) and shape in ('winner_cells_without_scoreboard','detail_table_without_scoreboard','winner_menu_without_scoreboard','no_recognized_match_structure') else 'unspecified'
    identity_pages.setdefault(shape,[]).append(mid)
   lane='verify_fixture_identity'
  elif reason=='source_reports_zero':lane='check_alternative_source'
  elif reason=='source_complete_archive_gap':lane='inspect_archive_pipeline'
  elif reason in ('advertised_but_unparsed','partial_or_nonmatch_ab'):lane='inspect_source_parser'
  elif reason in ('access_denied','rate_limited'):lane='respect_provider_backoff'
  else:lane='normal_retry'
  recovery_lanes.setdefault(lane,[]).append(mid)
 return {'missingMatches':len(missing),'recentBatchAvailable':valid_batch,
         'batchFinishedAt':batch.get('finishedAt') if valid_batch else None,
         'rollingEvidenceAvailable':any(isinstance(v,dict) and instant(v.get('checkedAt')) and 0<=(now-instant(v.get('checkedAt'))).total_seconds()<=3600 for v in rolling.values()),
         'reasonCounts':counts,
         'identityRejectReasons':{k:{'matches':len(v),'matchIds':v} for k,v in sorted(identity_reasons.items())},
         'missingScoreboardPageStructures':{k:{'matches':len(v),'matchIds':v} for k,v in sorted(identity_pages.items())},
         'recoveryLanes':{k:{'matches':len(v),'matchIds':v} for k,v in sorted(recovery_lanes.items())},
         'byCategory':{k:{reason:{'matches':len(v),'matchIds':v} for reason,v in sorted(reasons.items())} for k,reasons in sorted(groups.items())},
         'basis':'Current missing fresh A/B IDs matched to same-date exact source attempts within 60 minutes across hourly batches; zero offers are not permanent absence and complete source results are not counted as fresh archive quotes.'}

def tennis_alternate_source_audit(fixture,missing_ids,day,now,mapping):
 # Read-only audit of existing MoviOdds mappings. A verified link does not
 # establish a fresh complete pair, and review candidates never authorize one.
 missing=set(missing_ids)
 stamp=instant(mapping.get('checkedAt')) if isinstance(mapping,dict) else None
 recent=bool(stamp and 0<=(now-stamp).total_seconds()<=3600 and mapping.get('sport')=='tennis' and isinstance(mapping.get('sourceCatalog'),list) and isinstance(mapping.get('verified'),list))
 canonical={}
 for row in fixture.get('matches',[]):
  if not isinstance(row,list) or len(row)<12 or not valid_id(row[0]) or row[0] not in missing:continue
  start=instant(day+'T'+str(row[1])+':00+07:00') if row[11]=='Thailand' else None
  canonical.setdefault(row[0],[]).append(start)
 links={};sources={};catalog={}
 if recent:
  for item in mapping.get('sourceCatalog',[]) or []:
   if not isinstance(item,dict) or not isinstance(item.get('sourceMatchId'),str):continue
   catalog.setdefault(item['sourceMatchId'],[]).append(item)
  for item in mapping.get('verified',[]) or []:
   if not isinstance(item,dict):continue
   mid=item.get('matchId');sid=item.get('sourceMatchId')
   if not valid_id(mid) or not isinstance(sid,str) or not sid.isdecimal():continue
   links.setdefault(mid,[]).append(item)
   sources.setdefault(sid,set()).add(mid)
 groups={}
 for mid in sorted(missing,key=str):
  reason='no_recent_alternate_board'
  if recent:
   candidates=links.get(mid,[])
   clocks=canonical.get(mid,[])
   if len(clocks)!=1 or not clocks[0]:reason='unconfirmed_or_duplicate_fixture_start'
   elif not candidates:reason='no_verified_alternate_link'
   elif len(candidates)!=1:reason='ambiguous_alternate_link'
   else:
    item=candidates[0];sid=item['sourceMatchId'];entries=catalog.get(sid,[])
    if len(sources[sid])!=1 or len(entries)!=1:reason='ambiguous_alternate_link'
    else:
     # Match the collector's strict sub-minute rounding policy, while
     # requiring the two stored source timestamps to agree exactly.
     catalogue_start=instant(entries[0].get('kickoffUtc'))
     link_start=instant(item.get('kickoff'))
     if entries[0].get('state')!='matched' or entries[0].get('matchId')!=mid or not catalogue_start or catalogue_start!=link_start or abs((catalogue_start-clocks[0]).total_seconds())>=60 or catalogue_start.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()!=day:
      reason='alternate_link_evidence_mismatch'
     else:reason='verified_link_missing_fresh_archive_pair'
  groups.setdefault(reason,[]).append(mid)
 return {'missingMatches':len(missing),'recentBoardAvailable':recent,
         'checkedAt':mapping.get('checkedAt') if recent else None,
         'reasonCounts':{k:len(v) for k,v in sorted(groups.items())},
         'groups':{k:{'matches':len(v),'matchIds':v} for k,v in sorted(groups.items())},
         'basis':'Existing same-date MoviOdds verified mapping and confirmed canonical kickoff only; link evidence is not a quote or guaranteed availability. No source requests.'}

def tennis_alternate_review_evidence(missing_ids,day,now,mapping):
 # Advisory only: use retained review rows, never authorize a mapping
 # or infer a price from a similarity score. Keep one reason per fixture.
 missing=set(missing_ids)
 checked=instant(mapping.get('checkedAt')) if isinstance(mapping,dict) else None
 recent=bool(checked and 0<=(now-checked).total_seconds()<=3600 and mapping.get('sport')=='tennis' and isinstance(mapping.get('reviewOnly'),list))
 grouped={};details={}
 if recent:
  candidates={}
  for row in mapping['reviewOnly']:
   if not isinstance(row,dict) or row.get('status')!='review_only':continue
   sid=row.get('sourceMatchId');kick=instant(row.get('kickoff'));rr=row.get('candidates')
   if not isinstance(sid,str) or not sid.isdecimal() or not kick or not isinstance(rr,list):continue
   if kick.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()!=day:continue
   for c in rr:
    if not isinstance(c,dict) or not isinstance(c.get('matchId'),str) or c['matchId'] not in missing:continue
    start=instant(c.get('start'))
    if not start or start.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()!=day:continue
    reason='multiple_review_candidates' if len(rr)!=1 else 'kickoff_review_required' if abs((start-kick).total_seconds())>=60 else 'identity_review_required' if c.get('nameSimilarity')!=1 else 'competition_review_required' if c.get('sameLeague') is False else 'other_review_required'
    candidates.setdefault(c['matchId'],[]).append((sid,reason))
  for mid,rows in candidates.items():
   reason=rows[0][1] if len(rows)==1 else 'multiple_review_candidates'
   details[mid]=reason
 for mid in sorted(missing,key=str):
  reason=details.get(mid,'no_review_candidate' if recent else 'no_recent_review_board')
  grouped.setdefault(reason,[]).append(mid)
 return {'missingMatches':len(missing),'recentReviewBoardAvailable':recent,'checkedAt':mapping.get('checkedAt') if recent else None,
         'groups':{k:{'matches':len(v),'matchIds':v} for k,v in sorted(grouped.items())},
         'reasonCounts':{k:len(v) for k,v in sorted(grouped.items())},
         'basis':'Retained same-day review candidates only; similarity is not verified identity; no source requests or price acceptance.'}

def tennis_combined_gap_queue(missing_ids,primary,alternate,review=None):
 # Read-only joint evidence: each missing fixture enters exactly one lane.
 # Missing or contradictory classifications never imply a provider has odds.
 missing=set(missing_ids)
 def index(groups):
  out={}
  for reason,entry in groups:
   if not isinstance(entry,dict) or not isinstance(entry.get('matchIds'),list):continue
   for mid in entry['matchIds']:
    if isinstance(mid,str) and mid in missing:out.setdefault(mid,set()).add(reason)
  return out
 p=index((reason,entry) for group in primary.get('byCategory',{}).values() for reason,entry in group.items())
 a=index(alternate.get('groups',{}).items())
 r=index(review.get('groups',{}).items()) if isinstance(review,dict) else {}
 lanes={};matrix={};review_by_lane={}
 def one(values):
  return next(iter(values)) if len(values)==1 else 'conflicting_classification' if values else 'unknown'
 for mid in sorted(missing,key=str):
  main=one(p.get(mid,set()));backup=one(a.get(mid,set()))
  row=matrix.setdefault(main,{})
  row[backup]=row.get(backup,0)+1
  if 'conflicting_classification' in (main,backup) or main=='conflicting_attempt':lane='review_conflicting_evidence'
  elif main=='source_complete_archive_gap' or backup=='verified_link_missing_fresh_archive_pair':lane='inspect_verified_archive_gap'
  elif main=='identity_rejected':lane='review_source_identity'
  elif backup=='unconfirmed_or_duplicate_fixture_start':lane='review_fixture_start'
  elif main in ('rate_limited','access_denied'):lane='respect_provider_backoff'
  elif main=='source_reports_zero' and backup=='no_verified_alternate_link':lane='review_alternate_source_identity'
  elif main=='no_recent_fixture_attempt':lane='normal_source_retry'
  elif main in ('advertised_but_unparsed','partial_or_nonmatch_ab'):lane='review_source_parser'
  else:lane='review_remaining_gap'
  lanes.setdefault(lane,[]).append(mid)
  if review is not None:
   reason=one(r.get(mid,set()))
   review_by_lane.setdefault(lane,{}).setdefault(reason,[]).append(mid)
 result={'missingMatches':len(missing),'bySourceReason':matrix,'lanes':{k:{'matches':len(v),'matchIds':v} for k,v in sorted(lanes.items())},
         'basis':'Exclusive diagnostic lanes from existing current-date source audits; no requests or inferred odds.'}
 if review is not None:
  result['alternateReviewByLane']={lane:{reason:{'matches':len(v),'matchIds':v} for reason,v in sorted(reasons.items())} for lane,reasons in sorted(review_by_lane.items())}
  result['alternateReviewBasis']='Advisory classification only; does not change recovery lanes, authorize mappings, or imply availability.'
 return result

def tennis_recovery_status_scope(fixture,missing_ids,queue):
 # Status is diagnostic only: terminal fixtures remain in the daily
 # coverage denominator, and unknown/conflicting status never implies active.
 missing=set(missing_ids)
 known={'scheduled','live','completed','retired','walkover','cancelled','postponed','unconfirmed'}
 states={mid:set() for mid in missing}
 for row in fixture.get('matches',[]):
  if not isinstance(row,list) or len(row)<6 or not valid_id(row[0]) or row[0] not in states:continue
  status=norm(row[5])
  states[row[0]].add(status if status in known else 'unknown')
 lane_index={mid:set() for mid in missing}
 for lane,entry in queue.get('lanes',{}).items():
  if not isinstance(entry,dict) or not isinstance(entry.get('matchIds'),list):continue
  for mid in entry['matchIds']:
   if valid_id(mid) and mid in missing:lane_index[mid].add(lane)
 scopes={};statuses={};by_lane={}
 for mid in sorted(missing,key=str):
  values=states[mid]
  status=next(iter(values)) if len(values)==1 else 'conflicting' if values else 'unknown'
  scope='active' if status in ('scheduled','live') else 'terminal' if status in ('completed','retired','walkover','cancelled') else 'status_review'
  lanes=lane_index[mid]
  lane=next(iter(lanes)) if len(lanes)==1 else 'conflicting_classification' if lanes else 'unknown'
  scopes.setdefault(scope,[]).append(mid)
  statuses.setdefault(status,[]).append(mid)
  by_lane.setdefault(lane,{}).setdefault(scope,[]).append(mid)
 def pack(groups):
  return {k:{'matches':len(v),'matchIds':v} for k,v in sorted(groups.items())}
 return {'missingMatches':len(missing),'byScope':pack(scopes),'byStatus':pack(statuses),
         'byLane':{k:pack(v) for k,v in sorted(by_lane.items())},
         'basis':'Diagnostic scope from current daily fixture status only; no change to daily denominator, collector eligibility or provider backoff. Active status alone is not permission to fetch.'}

def tennis_zero_offer_actions(primary,alternate,review,scope):
 # A recent explicit zero from the primary source is a temporary condition.
 # Separate active alternative-source opportunities from identity review and
 # terminal history. Never approve a mapping or authorize a source request.
 def index(groups):
  out={}
  for reason,entry in groups:
   if not isinstance(entry,dict) or not isinstance(entry.get('matchIds'),list):continue
   for mid in entry['matchIds']:
    if valid_id(mid):out.setdefault(mid,set()).add(reason)
  return out
 p=index((reason,entry) for group in primary.get('byCategory',{}).values() for reason,entry in group.items())
 a=index(alternate.get('groups',{}).items())
 r=index(review.get('groups',{}).items())
 s=index(scope.get('byScope',{}).items())
 zero={mid for mid,reasons in p.items() if reasons=={'source_reports_zero'}}
 groups={};by_scope={}
 def one(values):
  return next(iter(values)) if len(values)==1 else 'conflicting' if values else 'unknown'
 for mid in sorted(zero,key=str):
  status=one(s.get(mid,set()));backup=one(a.get(mid,set()));detail=one(r.get(mid,set()))
  if status=='terminal':action='retain_terminal_history'
  elif status!='active':action='verify_fixture_status'
  elif backup=='conflicting' or detail=='conflicting':action='review_conflicting_evidence'
  elif backup=='unconfirmed_or_duplicate_fixture_start':action='verify_fixture_start'
  elif backup=='verified_link_missing_fresh_archive_pair':action='inspect_verified_alternate_archive'
  elif backup in ('ambiguous_alternate_link','alternate_link_evidence_mismatch'):action='review_alternate_link'
  elif backup=='no_verified_alternate_link' and detail in ('competition_review_required','identity_review_required','kickoff_review_required','multiple_review_candidates','other_review_required'):action=detail
  elif backup=='no_verified_alternate_link' and detail=='no_review_candidate':action='no_current_alternate_candidate'
  else:action='insufficient_alternate_evidence'
  groups.setdefault(action,[]).append(mid)
  by_scope.setdefault(status,[]).append(mid)
 def pack(values):
  return {k:{'matches':len(v),'matchIds':v} for k,v in sorted(values.items())}
 return {'matches':len(zero),'actions':pack(groups),'byScope':pack(by_scope),
         'basis':'Current unambiguous primary zero-offer evidence only; advisory alternate recovery classification, not confirmed availability or permission to fetch.'}

def tennis_kickoff_gap_evidence(fixture,alternate,quality,day,now):
 # Join only current unresolved kickoff IDs to same-snapshot diagnostics.
 # A candidate clock is never a confirmed canonical kickoff.
 missing=set(alternate.get('groups',{}).get('unconfirmed_or_duplicate_fixture_start',{}).get('matchIds',[]))
 generated=instant(quality.get('generatedAt'))
 snapshot=instant(fixture.get('updatedAt'))
 quality_snapshot=instant(quality.get('snapshotUpdatedAt'))
 fresh=bool(quality.get('date')==day and snapshot and snapshot==quality_snapshot and generated and snapshot<=generated<=now and (now-generated).total_seconds()<=3600)
 catalogue=quality.get('untimedCatalogueReview',{})
 checked=instant(catalogue.get('checkedAt')) if isinstance(catalogue,dict) else None
 catalogue_fresh=bool(fresh and isinstance(catalogue,dict) and catalogue.get('batchValid') is True and checked and checked<=generated and 0<=(now-checked).total_seconds()<=3600)
 details={};reviews={};rows={}
 for row in fixture.get('matches',[]):
  if isinstance(row,list) and len(row)>=12 and valid_id(row[0]) and row[0] in missing:rows.setdefault(row[0],[]).append(row)
 def collect(target,reason,entries):
  if not isinstance(reason,str) or not isinstance(entries,list):return
  for entry in entries:
   if isinstance(entry,dict) and valid_id(entry.get('matchId')) and entry['matchId'] in missing:target.setdefault(entry['matchId'],[]).append(reason)
 if fresh:
  lanes=quality.get('missingStartReviewQueue',{}).get('matchesByLane',{})
  if isinstance(lanes,dict):
   for reason,entries in lanes.items():collect(details,reason,entries)
 if catalogue_fresh:
  for entry in catalogue.get('matches',[]):
   if isinstance(entry,dict):collect(reviews,entry.get('reason'),[entry])
 groups={}
 for mid in sorted(missing,key=str):
  matches=rows.get(mid,[])
  if len(matches)!=1:reason='duplicate_or_missing_canonical_row'
  elif not fresh:reason='no_current_fixture_quality'
  elif len(details.get(mid,[]))>1 or len(reviews.get(mid,[]))>1:reason='conflicting_review_evidence'
  elif details.get(mid)==['no_verified_detail_time']:
   review=reviews.get(mid,[])
   reason=review[0] if catalogue_fresh and len(review)==1 and review[0] in ('unique_pair_review_only','ambiguous_pair_review','missing_unambiguous_full_names','no_exact_pair_in_same_day_batch','gender_unconfirmed','source_draw_conflict','identity_conflict') else 'no_verified_detail_or_catalogue_time'
  elif details.get(mid):reason='detail_clock_review_required'
  else:reason='canonical_start_review_required'
  groups.setdefault(reason,[]).append(mid)
 return {'matches':len(missing),'sameSnapshotQualityAvailable':fresh,'recentCatalogueReviewAvailable':catalogue_fresh,
         'groups':{k:{'matches':len(v),'matchIds':v} for k,v in sorted(groups.items())},
         'basis':'Exact missing price IDs with unresolved canonical kickoff; only recent same-snapshot quality and catalogue evidence. Review only, no kickoff assignment, price import or additional requests.'}

def recovery_comparison(previous,current):
 old=set(previous.get('fixtureIds',[]));new=set(current.get('fixtureIds',[]))
 common=old&new
 before=set(previous.get('recoveryMatchIds',[]))&common
 after=set(current.get('recoveryMatchIds',[]))&common
 return {'comparableMatches':len(common),'recovered':len(before-after),'regressed':len(after-before),'stillMissing':len(before&after),'newFixtures':len(new-old),'removedFixtures':len(old-new)}
def tennis_market_recovery(fixture,records,ids,now,archive_present):
 # Use the same complete-set evidence as the headline metrics. No extra
 # requests, no mixing books, lines or observation times.
 markets=('moneyline','totals','setHandicap','gameHandicap','oddEven')
 states={mid:set() for mid in ids}
 disciplines={mid:set() for mid in ids}
 categories={mid:set() for mid in ids}
 events=fixture.get('events') or {}
 if not isinstance(events,dict):events={}
 for row in fixture.get('matches',[]):
  if not isinstance(row,list) or len(row)<11 or not valid_id(row[0]) or row[0] not in ids:continue
  states[row[0]].add(str(row[5] or 'unknown'))
  disciplines[row[0]].add(str(row[10] or 'unknown'))
  event=events.get(row[2],{}) if isinstance(row[2],str) else {}
  if not isinstance(event,dict):event={}
  level=event.get('level')
  level=level.strip() if isinstance(level,str) and level.strip() else 'unknown'
  gender=row[15] if len(row)>15 else None
  gender=gender if gender in ('men','women','mixed') else 'unknown'
  draw=row[10] if row[10] in ('singles','doubles') else 'unknown'
  categories[row[0]].add((level,gender,draw))
 def buckets(mapping):
  result={}
  for mid,v in mapping.items():
   k=next(iter(v)) if len(v)==1 else 'conflicting' if v else 'unknown'
   result.setdefault(k,set()).add(mid)
  return result
 groups_by_status=buckets(states);groups_by_discipline=buckets(disciplines)
 category_groups={}
 for mid,scopes in categories.items():
  scope=next(iter(scopes)) if len(scopes)==1 else ('conflicting','unknown','unknown') if scopes else ('unknown','unknown','unknown')
  category_groups.setdefault(scope,set()).add(mid)
 result={}
 for market in markets:
  values=[]
  for r in records:
   if not isinstance(r,dict) or r.get('market')!=market or not valid_id(r.get('matchId')) or r['matchId'] not in ids:continue
   t=instant(r.get('checkedAt'))
   if t and t<=now:values.append((r,t))
  if not archive_present or not ids:
   result[market]={'status':'not_measured','coveragePct':None,'shortfallMatches':None}
   continue
  groups=complete_groups(values,market)
  required=REQUIRED_SELECTIONS[market]
  full={key for key,sides in groups.items() if required<=sides.keys() and all(len(p)==1 for p in sides.values())}
  recent={key for key in full if 0<=(now-key[2]).total_seconds()<=3600}
  observed={key[0] for key in groups}
  recorded={key[0] for key in full}
  fresh={key[0] for key in recent}
  def metrics(subset):
   n=len(subset);c=len(subset&fresh)
   return {'matches':n,'completeFreshMatches':c,'coveragePct':round(100*c/n,2) if n else None,
           'shortfallMatches':max(0,(80*n+99)//100-c) if n else None}
  def diagnostic(subset):
   return {**metrics(subset),'shortfallTo90':max(0,(90*len(subset)+99)//100-len(subset&fresh)),
           'gapReasons':{'noValidNamedObservation':len(subset-observed),'partialOrConflictingOnly':len(subset&(observed-recorded)),'completeButStale':len(subset&(recorded-fresh))}}
  # Provider/source is already part of the comparison dimensions. Count
  # fresh pairs by provider, not the number of quotes or bookmakers.
  providers={}
  for key in recent:
   dimensions=json.loads(key[4])
   provider=norm(dimensions[4]) or 'unknown'
   providers.setdefault(provider,set()).add(key[0])
  result[market]={**metrics(ids),'status':'meets_target' if len(fresh)*100>=80*len(ids) else 'below_target',
    'gapReasons':{'noValidNamedObservation':len(ids-observed),'partialOrConflictingOnly':len(observed-recorded),'completeButStale':len(recorded-fresh)},
    'byStatus':{k:metrics(v) for k,v in sorted(groups_by_status.items())},
    'byDiscipline':{k:diagnostic(v) for k,v in sorted(groups_by_discipline.items())},
    'byCategory':[{'level':k[0],'gender':k[1],'discipline':k[2],**diagnostic(v)} for k,v in sorted(category_groups.items(),key=lambda item:(-len(item[1]-fresh),item[0]))],
    'providers':{k:{'freshMatches':len(v),'exclusiveFreshMatches':len(v-set().union(*(other for name,other in providers.items() if name!=k)))} for k,v in sorted(providers.items())}}
 return result

def fixture_duplicate_audit(fixture):
 # Same event and unordered participant IDs are candidates, not proven duplicates.
 groups={};seen=set();repeated=set()
 for row in fixture.get('matches',[]):
  if not isinstance(row,list) or len(row)<5:continue
  mid,event,a,b=row[0],row[2],row[3],row[4]
  if mid in seen:repeated.add(mid)
  seen.add(mid)
  if a==b or a is None or b is None or event is None:continue
  key=(event,tuple(sorted((a,b),key=str)))
  groups.setdefault(key,set()).add(mid)
 candidates=[sorted(v,key=str) for v in groups.values() if len(v)>1]
 return {'repeatedFixtureIds':sorted(repeated,key=str),'candidateGroups':sorted(candidates,key=str),'candidateGroupCount':len(candidates),'candidateMatchCount':len(set().union(*(set(v) for v in candidates)))}
def primary_coverage_audit(fixture,sport,records,ids,now,market=None):
 # Use the same complete-set rule as the headline report. Every fixture ID
 # belongs to exactly one status bucket; conflicting duplicate statuses are
 # explicitly unknown rather than counted twice or silently resolved.
 market=market or ('1x2' if sport=='football' else 'moneyline')
 states={mid:set() for mid in ids}
 known={'scheduled','live','completed','retired','walkover','cancelled','postponed','unconfirmed'}
 for row in fixture.get('matches',[]):
  if sport=='tennis':
   if not isinstance(row,list) or len(row)<6:continue
   mid,status=row[0],row[5]
  else:
   if not isinstance(row,dict):continue
   mid,status=row.get('id'),row.get('status')
  if not valid_id(mid) or mid not in states:continue
  status=norm(status);states[mid].add(status if status in known else 'unknown')
 values=[]
 for row in records:
  if not isinstance(row,dict) or row.get('market')!=market or not valid_id(row.get('matchId')) or row['matchId'] not in ids:continue
  t=instant(row.get('checkedAt'));price=row.get('price')
  if not t or t>now or type(price) not in (int,float) or not 1<price<100000 or historical(row) or not observation_is_current(row):continue
  values.append((row,t))
 fresh=complete_fresh_matches(values,market,now) or set()
 buckets={}
 for mid,statuses in states.items():
  status=next(iter(statuses)) if len(statuses)==1 else 'conflicting' if len(statuses)>1 else 'unknown'
  buckets.setdefault(status,set()).add(mid)
 target=80
 def counts(group):
  n=len(group);c=len(group&fresh);required=(n*target+99)//100
  return {'matches':n,'completeFreshMatches':c,'coveragePct':round(100*c/n,2) if n else None,'targetPct':target,'shortfallMatches':max(0,required-c) if n else None}
 return {'market':market,'allFixtures':counts(ids),'byStatus':{k:counts(v) for k,v in sorted(buckets.items())},
  'activeFixtures':counts(buckets.get('scheduled',set())|buckets.get('live',set())),
  'basis':'All distinct daily IDs remain the official denominator; status and active subsets are diagnostic only. The minimum target is 80% for every sport; tennis stretch goals are separately reported.'}

def volleyball_archive_gap_audit(records,ids,now,archive_present,fixture=None):
 # Diagnostic partition only. Reuse the headline completeness rule.
 if not archive_present or not ids:return {'status':'not_measured','matches':len(ids),'archivePresent':archive_present}
 values=[]
 for r in records:
  if not isinstance(r,dict) or r.get('market')!='moneyline' or not valid_id(r.get('matchId')) or r['matchId'] not in ids:continue
  t=instant(r.get('checkedAt'));p=r.get('price')
  if not t or t>now or type(p) not in (int,float) or not 1<p<100000 or historical(r) or not observation_is_current(r):continue
  values.append((r,t))
 fresh=[(r,t) for r,t in values if (now-t).total_seconds()<=3600]
 complete=complete_fresh_matches(fresh,'moneyline',now)
 recorded={r['matchId'] for r,t in values}
 recent={r['matchId'] for r,t in fresh}
 named={r['matchId'] for r,t in fresh if named_book(r)}
 categories={'completeFresh':complete,'freshNamedIncomplete':named-complete,'freshUnnamedOnly':recent-named,'staleObservationOnly':recorded-recent,'noCurrentObservation':ids-recorded}
 result={'status':'measured','matches':len(ids),'archivePresent':True,'reasonCounts':{k:len(v) for k,v in categories.items()},'basis':'Unique daily IDs; same archive completeness rule as primary coverage. A fresh unnamed or incomplete observation is not a complete pair.'}
 if fixture is not None:
  # Each ID belongs to exactly one scope, even when duplicate rows disagree.
  scopes={mid:set() for mid in ids};states={mid:set() for mid in ids}
  def label(v):return v.strip() if isinstance(v,str) and v.strip() else 'unknown'
  for row in fixture.get('matches',[]):
   if not isinstance(row,dict) or not valid_id(row.get('id')) or row['id'] not in ids:continue
   mid=row['id']
   scopes[mid].add(tuple(label(row.get(k)) for k in ('country','competition','gender')))
   states[mid].add(norm(row.get('status')))
  groups={}
  for mid in ids:
   scope=next(iter(scopes[mid])) if len(scopes[mid])==1 else ('ambiguous','ambiguous','ambiguous') if scopes[mid] else ('unknown','unknown','unknown')
   groups.setdefault(scope,set()).add(mid)
  active={mid for mid,ss in states.items() if ss in ({'scheduled'},{'live'})}
  def metrics(group):
   n=len(group);c=len(group&complete)
   return {'matches':n,'completeFreshMatches':c,'coveragePct':round(100*c/n,2) if n else None,'shortfallTo90':max(0,(90*n+99)//100-c),'reasonCounts':{k:len(group&v) for k,v in categories.items()}}
  result['byCompetition']=[{'country':k[0],'competition':k[1],'gender':k[2],**metrics(v),'active':metrics(v&active)} for k,v in sorted(groups.items(),key=lambda item:(-len((item[1]&active)-complete),item[0]))]
  result['active']=metrics(active)
 return result

def badminton_price_reconciliation(fixture,records,now,archive_present,quality):
 # Compare like-for-like daily fixture IDs at this audit instant, not a
 # historical canonical denominator or a different report timestamp.
 import runpy
 Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
 rows=[r for r in fixture.get('matches',[]) if isinstance(r,dict) and valid_id(r.get('id'))]
 ids={r['id'] for r in rows}
 if not archive_present or not ids:
  return {'status':'not_measured','matches':len(ids),'archivePresent':archive_present}
 eligible={r['id'] for r in rows if r.get('status') in ('scheduled','live') and not r.get('sourceConflicts')}
 # Duplicated fixture IDs may still belong in the active denominator,
 # but must not qualify for verified display evidence through either row.
 counts={};by_id={};fixture_providers={}
 for r in rows:
  mid=r['id'];counts[mid]=counts.get(mid,0)+1;by_id[mid]=r
  provider=r.get('provider')
  fixture_providers.setdefault(mid,set()).add(provider.strip() if isinstance(provider,str) and provider.strip() else 'unknown')
 unique=[r for r in rows if r['id'] in eligible and counts[r['id']]==1]
 values=[]
 for r in records:
  if not isinstance(r,dict) or r.get('market')!='moneyline' or not valid_id(r.get('matchId')) or r['matchId'] not in ids:continue
  t=instant(r.get('checkedAt'))
  if t and t<=now:values.append((r,t))
 archive=complete_fresh_matches(values,'moneyline',now) or set()
 selected={r['id'] for r in unique if Q['selected_quote_state'](r,now)=='fresh'}
 # Raw board quote candidates must retain their own exact row binding.
 index=Q['daily_quote_index'](unique,{r['id']:r['id'] for r in unique},{r['id']:r for r in unique})
 all_board={r['id'] for r in unique if Q['fresh_state'](r,now,index.get(r['id'],()))=='fresh'}
 # Do not promote legacy archive groups into selected prices. The archive
 # audit accepts historical records without explicit identityVerified;
 # the board quality policy requires a positive verification.
 explicit=complete_fresh_matches([(r,t) for r,t in values if r.get('identityVerified') is True],'moneyline',now) or set()
 # Classify each unique active fixture once. Archive observations without
 # an accepted current pair remain distinct from an absent observation.
 observed={r['matchId'] for r,t in values}
 current_groups=complete_groups(values,'moneyline') or {}
 complete_ever={key[0] for key,sides in current_groups.items() if {'a','b'}<=sides.keys() and all(len(p)==1 for p in sides.values())}
 gap_reasons={k:0 for k in ('verified_current','duplicate_fixture','archive_only_current','verified_stale','unverified_or_incomplete','no_observation')}
 gap_rows=[];provider_gaps={}
 for mid in sorted(eligible,key=str):
  r=by_id[mid]
  state=Q['fresh_state'](r,now,index.get(mid,()))
  if counts[mid]!=1:reason='duplicate_fixture'
  elif mid in all_board:reason='verified_current'
  elif mid in archive:reason='archive_only_current'
  elif state=='stale' or mid in complete_ever:reason='verified_stale' if state=='stale' else 'unverified_or_incomplete'
  elif state=='unverified' or mid in observed or bool(r.get('priceQuotes')):reason='unverified_or_incomplete'
  else:reason='no_observation'
  gap_reasons[reason]+=1
  providers=fixture_providers[mid]
  provider=next(iter(providers)) if len(providers)==1 else 'ambiguous_provider'
  counts_for_provider=provider_gaps.setdefault(provider,{'activeMatches':0,**dict.fromkeys(gap_reasons,0)})
  counts_for_provider['activeMatches']+=1;counts_for_provider[reason]+=1
  if reason!='verified_current':gap_rows.append({'id':mid,'provider':provider,'reason':reason})
 # Explain the exact display bridge eligibility for archive-only active
 # fixtures. This is a read-only replay at the audit time, not a claim
 # that a prior bridge run attempted or rejected the same observation.
 archive_only_active=(archive-all_board)&eligible
 bridge_audit=[]
 if archive_only_active:
  bridge=runpy.run_path(str(ROOT/'scripts/sync-badminton-daily-odds.py'))
  by_match={mid:[] for mid in archive_only_active}
  for record in records:
   if isinstance(record,dict) and valid_id(record.get('matchId')) and record['matchId'] in by_match:by_match[record['matchId']].append(record)
  for mid in sorted(archive_only_active,key=str):
   if counts[mid]!=1:
    bridge_audit.append({'id':mid,'status':'duplicate_fixture'});continue
   row=by_id[mid]
   if row.get('date')!=fixture.get('date'):
    bridge_audit.append({'id':mid,'status':'date_mismatch'});continue
   diag={};pairs=bridge['pairs']([row],by_match[mid],now,diag)
   bridge_audit.append({'id':mid,'status':'eligible_now' if mid in pairs else 'not_eligible_now','diagnostics':diag})
 quality=quality if isinstance(quality,dict) and quality.get('asOf')==fixture.get('date') else {}
 q=quality.get('freshnessToday',{})
 return {'status':'measured','measuredAt':now.isoformat(),'matches':len(ids),'activeMatches':len(eligible),
  'archiveCompleteFresh':len(archive),'archiveExplicitIdentityCompleteFresh':len(explicit),
  'archiveWithoutExplicitPairIdentity':len(archive-explicit),'selectedBoardFresh':len(selected),
  'allVerifiedBoardFresh':len(all_board),'both':len(archive&all_board),
  'selectedBoardActiveCoveragePct':round(100*len(selected)/len(eligible),2) if eligible else None,
  'verifiedBoardActiveCoveragePct':round(100*len(all_board)/len(eligible),2) if eligible else None,
  'archiveActiveCoveragePct':round(100*len(archive&eligible)/len(eligible),2) if eligible else None,
  'archiveOnly':len(archive-all_board),'boardOnly':len(all_board-archive),
  'archiveOnlyActiveIds':sorted(archive_only_active,key=str),
  'archiveOnlyBridgeAudit':{'basis':'read_only_current_eligibility_not_previous_run_outcome','fixtures':bridge_audit},
  'archiveOnlyInactiveIds':sorted((archive-all_board)-eligible,key=str),
  'boardOnlyIds':sorted(all_board-archive,key=str),
  'activeFixtureGapReasons':gap_reasons,'activeFixtureGaps':gap_rows,
  'activeFixtureGapsByProvider':[{'provider':p,**v} for p,v in sorted(provider_gaps.items())],
  'canonicalQualitySnapshot':{'generatedAt':quality.get('generatedAt'),'eligible':q.get('eligible'),'fresh':q.get('fresh')},
  'basis':'Archive and raw daily board measured at the same instant; canonical history quality is a separate snapshot. Archive-only groups are not automatically eligible for display.'}

def badminton_source_availability(enrichment,backoff,now,day):
 # Diagnose source availability independently of actual quote freshness.
 # A skipped request is not an observation, and one host cannot explain
 # the absence of prices for every provider on the daily board.
 stamp=instant(enrichment.get('checkedAt')) if isinstance(enrichment,dict) else None
 current=bool(stamp and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=1) and stamp.astimezone(TZ).date().isoformat()==day)
 record=backoff.get('scores24.live',{}) if isinstance(backoff,dict) else {}
 until=None
 if isinstance(record,dict):
  value=record.get('retryAfter')
  if type(value) in (int,float):
   try:until=dt.datetime.fromtimestamp(value,TZ)
   except (ValueError,OverflowError,OSError):pass
 result={'source':'Scores24','measuredAt':now.isoformat(),'hostBackoffActive':bool(until and until>now),'retryAfter':until.isoformat() if until else None,'enrichmentCheckedAt':stamp.isoformat() if stamp else None,'todayExactMarketScope':None,'todayExactMarketReasons':None,'scopeStatus':'not_measured'}
 if not current:return result
 try:
  scope=enrichment['exactMarketBatchHealth']['badminton']['fixtureScope']['dates'][day]
  if scope.get('scope')!='today':return result
  active=[scope['byStatus'][status] for status in ('scheduled','live')]
  totals={'fixtures':0,'withExactTarget':0,'sourceBackoff':0,'timeBudget':0}
  reason_totals={}
  for row in active:
   n=row['fixtures'];target=row['withExactTarget'];reasons=row['reasonCounts']
   if type(n) is not int or type(target) is not int or not 0<=target<=n or not isinstance(reasons,dict):return result
   if any(type(v) is not int or v<0 for v in reasons.values()) or sum(reasons.values())!=n or reasons.get('not_targeted',0)!=n-target:return result
   for reason,count in reasons.items():
    if not isinstance(reason,str) or not reason or len(reason)>80 or not all(c.isascii() and (c.islower() or c.isdigit() or c=='_') for c in reason):return result
    reason_totals[reason]=reason_totals.get(reason,0)+count
   totals['fixtures']+=n;totals['withExactTarget']+=target
   totals['sourceBackoff']+=reasons.get('source_backoff',0)
   totals['timeBudget']+=reasons.get('time_budget',0)
  totals['notTargeted']=totals['fixtures']-totals['withExactTarget']
  result.update(todayExactMarketScope=totals,todayExactMarketReasons=dict(sorted(reason_totals.items())),scopeStatus='measured')
 except (KeyError,TypeError,AttributeError):pass
 return result

def primary_goal(sport,audit,fixture_present,archive_present):
 # Keep legacy 80% audit for older consumers. Project goals are evaluated
 # using the same exact counts; never classify an absent archive as zero.
 target=90 if sport=='tennis' else 80
 evidence=fixture_present and archive_present
 def goal(row):
  n=row['matches'];c=row['completeFreshMatches']
  required=(n*target+99)//100 if evidence and n else None
  return {'matches':n if fixture_present else None,
   'completeFreshMatches':c if evidence else None,
   'coveragePct':round(100*c/n,2) if required is not None else None,
   'requiredFreshMatches':required,'shortfallMatches':max(0,required-c) if required is not None else None,
   'status':'not_measured' if required is None else 'meets_target' if c>=required else 'below_target'}
 return {'targetPct':target,'market':audit['market'],'fixturePresent':fixture_present,'archivePresent':archive_present,
  'allFixtures':goal(audit['allFixtures']),'activeFixtures':goal(audit['activeFixtures']),
  'byStatus':{k:goal(v) for k,v in audit['byStatus'].items()}}

def football_market_goals(fixture,records,ids,now,fixture_present,archive_present):
 # Same strict complete-set eligibility and official daily denominator as
 # primary coverage. Active/live/scheduled subsets are diagnostics only.
 return {market:primary_goal('football',primary_coverage_audit(fixture,'football',records,ids,now,market),fixture_present,archive_present)
  for market in ('1x2','doubleChance','handicap','totals')}

def build():
 now=dt.datetime.now(TZ);day=now.date().isoformat()
 report={'date':day,'generatedAt':now.isoformat(),'targetIntervalMinutes':60,'sports':{},
  'note':'Actual price observations in the preceding 60 minutes, not fixture fetch or attempted market timestamps. Opening/previous/final quotes and explicitly marked last-price-change times are not counted as current. Complete fresh coverage requires all expected selections at one named bookmaker, same observation time, period, unit, line and source; denominator is all distinct daily fixture IDs, not worldwide fixtures or only active matches. Correct score completeness is not measured. Missing markets stay unknown. In-play coverage denominator is fresh fixtures explicitly reported live; numerator requires fresh explicitly tagged in-play odds, not worldwide coverage. No denominator or missing archive yields null.'}
 for sport in SPORTS:
  if sport=='tennis':
   fixture_path=D/'daily/dates'/(day+'.json.gz')
   fixture=read(fixture_path,{'matches':[]})
   ids={r[0] for r in fixture['matches']}
   tennis_fixture=fixture
  else:
   fixture_path=D/'sports-daily'/sport/(day+'.json.gz')
   fixture=read(fixture_path,{'matches':[]})
   ids={r['id'] for r in fixture['matches']}
  archive=D/'odds-history'/sport/(day+'.json.gz')
  history=read(archive,{'records':[]})
  markets=summarize(history['records'],ids,now)
  report['sports'][sport]={'matches':len(ids),'markets':markets,'inplay':inplay_summary(history['records'],ids,fresh_live_ids(fixture,sport,now),now,archive.exists())}
  report['sports'][sport]['primaryCoverageAudit']=primary_coverage_audit(fixture,sport,history['records'],ids,now)
  report['sports'][sport]['primaryCoverageGoal']=primary_goal(sport,report['sports'][sport]['primaryCoverageAudit'],fixture_path.is_file(),archive.is_file())
  if sport=='volleyball':
   report['sports'][sport]['archiveGapAudit']=volleyball_archive_gap_audit(history['records'],ids,now,archive.is_file(),fixture)
  if sport=='badminton':
   try:quality=read(D/'sports-detail/badminton/data-quality.json.gz',{})
   except (OSError,ValueError,TypeError):quality={}
   report['sports'][sport]['priceReconciliation']=badminton_price_reconciliation(fixture,history['records'],now,archive.exists(),quality)
   try:enrichment=read(D/'sports-daily/enrichment-health.json',{})
   except (OSError,ValueError,TypeError):enrichment={}
   try:backoff=read(ROOT/'data/sports-source-backoff.json',{})
   except (OSError,ValueError,TypeError):backoff={}
   report['sports'][sport]['sourceAvailability']=badminton_source_availability(enrichment,backoff,now,day)
  if sport=='football':
   report['sports'][sport]['marketCoverageGoals']=football_market_goals(fixture,history['records'],ids,now,fixture_path.is_file(),archive.is_file())
  if sport=='tennis':
   audit=tennis_winner_audit(history['records'],ids,now)
   categories={}
   for row in fixture['matches']:
    category=str(row[10] or 'unknown') if len(row)>10 else 'unknown'
    categories.setdefault(category,set()).add(row[0])
   missing=set(audit['recoveryMatchIds'])
   audit['byDiscipline']={k:{'matches':len(v),'completeFreshMatches':len(v-missing),'coveragePct':round(100*len(v-missing)/len(v),2)} for k,v in sorted(categories.items())}
   audit['requiredFreshMatches']=(80*len(ids)+99)//100
   audit['targetMet']=audit['completeFreshMatches']>=audit['requiredFreshMatches'] if ids else None
   audit['targetShortfallMatches']=max(0,audit['requiredFreshMatches']-audit['completeFreshMatches']) if ids else None
   audit['stretchRequiredFreshMatches']=(912*len(ids)+999)//1000
   audit['stretchTargetMet']=audit['completeFreshMatches']>=audit['stretchRequiredFreshMatches'] if ids else None
   audit['stretchShortfallMatches']=max(0,audit['stretchRequiredFreshMatches']-audit['completeFreshMatches']) if ids else None
   audit['duplicateAudit']=fixture_duplicate_audit(fixture)
   audit['fixtureIds']=sorted(ids,key=str)
   previous_path=D/'odds-history/update-health.json'
   try:previous=read(previous_path,{})
   except (ValueError,OSError):previous={}
   old=previous.get('sports',{}).get('tennis',{}).get('winnerAudit',{})
   if previous.get('date')==day and 'fixtureIds' in old:
    audit['recoveryComparison']=recovery_comparison(old,audit)
    audit['comparisonGeneratedAt']=previous.get('generatedAt')
   report['sports'][sport]['winnerAudit']=audit
   try:alternate_mapping=read(ROOT/'data/moviodds-mapping/tennis.json',{})
   except (OSError,ValueError,TypeError):alternate_mapping={}
   report['sports'][sport]['alternateSourceAudit']=tennis_alternate_source_audit(fixture,missing,day,now,alternate_mapping)
   report['sports'][sport]['alternateReviewEvidence']=tennis_alternate_review_evidence(missing,day,now,alternate_mapping)
   report['sports'][sport]['marketRecoveryAudit']=tennis_market_recovery(fixture,history['records'],ids,now,archive.exists())
 tennis=read(D/'markets/index.json',{})
 report['tennisAttempt']={k:tennis.get(k) for k in ['lastAttemptAt','finishedAt','refreshMode','eligibleThisRun','attemptedThisRun','failedThisRun','attemptedByDate','plannedThisRun','deferredThisRun','sourceBackoffUntil','hourlyEligibilityPolicy','sourceBackoffActive']}
 # Historical diagnostic only; do not count it as a current price observation.
 report['tennisAttempt']['lastNonemptyHourlyAttempt']=tennis.get('lastNonemptyHourlyAttempt')
 report['tennisAttempt']['lastHourlyAttemptByFixtureDate']=tennis.get('lastHourlyAttemptByFixtureDate',{})
 tennis_report=report['sports']['tennis']
 # Include rolling evidence in the actual report computation, but do not
 # duplicate the per-fixture map in the public attempt summary.
 tennis_report['sourceGapAudit']=tennis_source_gap_audit(tennis_report['winnerAudit']['recoveryMatchIds'],day,now,{**report['tennisAttempt'],'recentWinnerFixtureOutcomes':tennis.get('recentWinnerFixtureOutcomes',{})})
 tennis_report['combinedGapQueue']=tennis_combined_gap_queue(tennis_report['winnerAudit']['recoveryMatchIds'],tennis_report['sourceGapAudit'],tennis_report['alternateSourceAudit'],tennis_report['alternateReviewEvidence'])
 tennis_report['recoveryStatusScope']=tennis_recovery_status_scope(tennis_fixture,tennis_report['winnerAudit']['recoveryMatchIds'],tennis_report['combinedGapQueue'])
 tennis_report['zeroOfferActions']=tennis_zero_offer_actions(tennis_report['sourceGapAudit'],tennis_report['alternateSourceAudit'],tennis_report['alternateReviewEvidence'],tennis_report['recoveryStatusScope'])
 try:tennis_quality=read(D/'daily/tennis-match-quality.json',{})
 except (OSError,ValueError,TypeError):tennis_quality={}
 if not isinstance(tennis_quality,dict):tennis_quality={}
 tennis_report['kickoffGapEvidence']=tennis_kickoff_gap_evidence(tennis_fixture,tennis_report['alternateSourceAudit'],tennis_quality,day,now)
 p=D/'odds-history/update-health.json';p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(p)
 print(json.dumps(report,ensure_ascii=False),flush=True)
 return report
if __name__=='__main__':build()
