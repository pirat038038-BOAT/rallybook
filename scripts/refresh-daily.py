"""Reconcile fresh TennisExplorer results, audit all years, then publish together.
Historical/cache states are never proof of a fresh result. lxml is required.
"""
import time,urllib.error
import concurrent.futures,datetime as dt,gzip,hashlib,json,os,pathlib,re,runpy,subprocess,sys,urllib.request
from zoneinfo import ZoneInfo
from functools import lru_cache
from lxml import html,etree
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/daily';TZ=ZoneInfo('Asia/Bangkok')
S=runpy.run_path(str(ROOT/'scripts/explorer-data.py'));BASE=S['BASE'];NOW=dt.datetime.now(TZ);TODAY=NOW.date();STAMP=NOW.isoformat()
def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
def atomic(path,body):
 temp=path.with_name(path.name+'.tmp');temp.write_bytes(body);os.replace(temp,path)
def fetch(url):
 error=None
 for attempt in range(3):
  try:
   req=urllib.request.Request(url,headers={'Cache-Control':'no-cache','Pragma':'no-cache'})
   with urllib.request.urlopen(req,timeout=22) as response:return response.read()
  except (OSError,ValueError) as e:
   error=e
   # Do not retry permanent HTTP errors or rate limits in parallel.
   if isinstance(e,urllib.error.HTTPError) and e.code not in (408,500,502,503,504):break
   if isinstance(e,ValueError):break
   if attempt<2:
    delay=2**attempt
    if isinstance(e,urllib.error.HTTPError):
     retry=e.headers.get('Retry-After','') if e.headers else ''
     if retry:
      if not retry.isdecimal() or int(retry)>30:break
      delay=max(delay,int(retry))
    time.sleep(delay)
 raise RuntimeError(str(error)) from error

def listing_priority(dates,today):
 # Today, tomorrow, remaining future dates, then newest historical dates.
 return sorted(dates,key=lambda day:(day<today,abs((day-today).days)))

def listing_failure_kind(error):
 # Classify only safe exception metadata, not URLs, bodies or credentials.
 cause=error.__cause__ or error
 if isinstance(cause,urllib.error.HTTPError):
  return 'http_'+str(cause.code)
 if isinstance(cause,urllib.error.URLError):
  reason=cause.reason
  return 'network_timeout' if isinstance(reason,TimeoutError) else 'network_error'
 if isinstance(cause,TimeoutError):return 'network_timeout'
 if isinstance(cause,ValueError) and str(cause)=='No verified dated match rows':
  return 'no_verified_rows'
 return 'parse_or_source_error'

def listing_shape_kind(shape):
 # An empty result is not proof of no matches. Distinguish layout, date
 # and row rejection without exposing provider HTML or guessing dates.
 if not shape:return 'response_unavailable'
 if not shape.get('resultTables'):return 'no_result_tables'
 if not shape.get('datedTables'):return 'no_verified_table_date'
 if not shape.get('requestedDateTables'):return 'requested_date_not_present'
 if not shape.get('matchRows'):return 'no_match_rows'
 if not shape.get('requestedDateRows'):return 'rows_rejected_or_other_date'
 return 'dated_rows_present'

def listing_empty_allowed(day,today,shape):
 # Future zero rows require an explicitly dated empty result table.
 # A generic landing page, wrong date or rejected rows is not an empty board.
 return (day>today and shape.get('requestedDateTables',0)>0
         and shape.get('matchRows')==0 and shape.get('requestedDateRows')==0)

def listing_outage_summary(proofs,failures):
 # Hash equality is diagnostic only; do not store provider response bodies.
 groups={}
 for p in failures:
  digest=p.get('sha256')
  if isinstance(digest,str) and re.fullmatch(r'[0-9a-f]{64}',digest):
   groups.setdefault(digest,set()).add(p['sourceDate'])
 return {'verifiedPages':sum(p.get('matches',0)>0 for p in proofs),
         'verifiedEmptyFuturePages':sum(p.get('matches')==0 for p in proofs),
         'failedPages':len(failures),
         'failedDates':[{'date':p['sourceDate'],'kind':p['failureKind'],'shape':p['listingShapeKind']} for p in failures],
         'identicalFailedResponseDateGroups':[sorted(v) for v in groups.values() if len(v)>1],
         'priorityRetryEvidence':[{'date':p['sourceDate'],
                                   'initialShape':p['firstInvalidResponse'].get('listingShapeKind'),
                                   'initialSha256':p['firstInvalidResponse'].get('sha256'),
                                   'finalSha256':p.get('sha256'),
                                   'sameResponse':bool(p.get('sha256') and p.get('sha256')==p['firstInvalidResponse'].get('sha256')),
                                   'recovered':p in proofs and not bool(p.get('error'))}
                                  for p in [*proofs,*failures] if isinstance(p.get('firstInvalidResponse'),dict)],
         'archiveRetained':True,'alternativeSourcePublicationAuthorized':False,
         'fallbackAssessment':{'TennisMyLife':{'scope':'recorded_result_reconciliation','freshFixtureListingVerified':False},
                               'stored_native_history':{'scope':'recorded_result_reconciliation','freshFixtureListingVerified':False},
                               'reason':'Historical result evidence cannot establish current or future fixture completeness'}}

def overdue(date,time,now=NOW):
 if time:
  try:return now-dt.datetime.fromisoformat(date+'T'+time).replace(tzinfo=TZ)>dt.timedelta(hours=6)
  except ValueError:return True
 return date<now.date().isoformat()
def key(url):return url.removeprefix(BASE).strip('/')
def retain_dated_event_metadata(fresh,dated,latest):
 # A later day with an incomplete edition record must not erase an
 # earlier day's already recovered surface or prize/currency/source.
 # Preserve field bundles rather than mixing a value with another source.
 def compatible(e):
  return isinstance(e,dict) and e.get('url')==fresh.get('url') and e.get('gender')==fresh.get('gender')
 dated=dated if compatible(dated) else {}
 latest=latest if compatible(latest) and '/utr-' not in fresh.get('url','') else {}
 merged={**fresh,**{k:v for k,v in latest.items() if v is not None}}
 if fresh.get('eventIdentity')=='unlinked_source_group':return merged
 def surface_ok(e):
  return e.get('surface') in ('HARD','CLAY','GRASS','CARPET','MIXED') and not (e.get('surface')=='HARD' and e.get('venue')=='I' and not e.get('surfaceSource'))
 def prize_ok(e):
  v=e.get('prize')
  return type(v) in (int,float) and 0<v<1e9 and e.get('currency') in ('USD','EUR','GBP','AUD','CAD','CHF','JPY','CNY')
 for check,fields in ((surface_ok,('surface','surfaceSource','surfaceCheckedAt')),(prize_ok,('prize','currency','prizeSource','metadataSource','prizeCheckedAt'))):
  source=next((e for e in (dated,fresh,latest) if check(e)),None)
  if source is None:continue
  for k in fields:
   if source.get(k) is not None:merged[k]=source[k]
   else:merged.pop(k,None)
 # Venue is independent of surface, but a conflicting explicit court
 # must not lend its venue to the chosen court. Preserve the complete
 # venue provenance bundle across partial same-edition refreshes.
 court=merged.get('surface') if surface_ok(merged) else None
 def venue_ok(e):
  if e.get('venue') not in ('I','O'):return False
  other=e.get('surface')
  if court and other in ('HARD','CLAY','GRASS','CARPET','MIXED') and other!=court:return False
  return True
 venue_record=next((e for e in (dated,fresh,latest) if venue_ok(e)),None)
 for k in ('venue','venueSource','venueCheckedAt'):
  if venue_record is not None and venue_record.get(k) is not None:merged[k]=venue_record[k]
  else:merged.pop(k,None)
 # Retry timing is an observation, not proof of a field value.
 stamps=[]
 for e in (dated,fresh,latest):
  try:
   t=dt.datetime.fromisoformat(e.get('metadataAttemptAt',''))
   if t.tzinfo and t<=NOW:stamps.append(t)
  except (TypeError,ValueError):pass
 if stamps:merged['metadataAttemptAt']=max(stamps).isoformat()
 else:merged.pop('metadataAttemptAt',None)
 return merged

def restore_verified_round(record,prior):
 if not prior or record.get('round') or prior[9] not in ('Q1','Q2','Q3','Q4','QUAL','JUNIOR'):return
 if prior[12]!=record['sourceDate'] or prior[2].split('?')[0].strip('/')!=key(record['tournament']['url']).split('?')[0].strip('/'):return
 if set(prior[3:5])!={key(p['url']) for p in record['players']}:return
 record['round']=prior[9]
 if record['status']=='unconfirmed' and not any(record.get('evidence',{}).get(k) in ('RETIRED','WALKOVER') for k in ('listingUnconfirmedTerminalStatus','detailUnconfirmedTerminalStatus')):
  status,winner=S['observed_status'](record['resultSummary'],record['setScores'],S['best_of'](record['tournament'],record['discipline'],record['round']))
  record.update(status=status,winner=winner);record['evidence']['statusCode']=S['STATUS_CODES'][status]

def retain_verified_terminal(record,prior):
 """A pending listing cannot erase an already verified result for the same match."""
 if not prior or record['status'] not in ('scheduled','live','unconfirmed','postponed') or prior[5] not in ('completed','retired','walkover'):return False
 # A newly observed explicit terminal marker is not an ordinary pending
 # regression. Conflicting terminal states must remain under review.
 for field in ('listingUnconfirmedTerminalStatus','detailUnconfirmedTerminalStatus'):
  hint=record.get('evidence',{}).get(field)
  if hint in ('RETIRED','WALKOVER') and hint!=S['STATUS_CODES'][prior[5]]:return False
 keys=[key(p['url']) for p in record['players']]
 if record['id']!=prior[0] or len(set(keys))!=2 or set(keys)!=set(prior[3:5]) or record['sourceDate']!=prior[12] or record['discipline']!=prior[10] or key(record['tournament']['url'])!=prior[2]:return False
 pairs=[[int(a),int(b)] for a,b in re.findall(r'(\d+)-(\d+)',prior[7] or '')]
 if prior[6] not in (1,2):return False
 if prior[5]=='completed' and S['complete_score'](pairs,S['best_of'](record['tournament'],record['discipline'],prior[9]))!=prior[6]:return False
 if prior[5]=='retired' and not (len(prior)>16 and prior[16] and prior[16].get('statusCode')=='RETIRED'):return False
 # Walkovers require a verified terminal status and winner, not a played
 # score or an inferred winner. Reject contradictory saved detail evidence.
 if prior[5]=='walkover':
  proof=prior[16] if len(prior)>16 and isinstance(prior[16],dict) else {}
  if proof.get('statusCode')!='WALKOVER' or prior[7] or ('detailExplicitWinner' in proof and proof['detailExplicitWinner']!=prior[6]):return False
  if record.get('score') or record.get('setScores'):return False
 reverse=keys!=prior[3:5]
 record.update(status=prior[5],winner=3-prior[6] if reverse else prior[6],score=re.sub(r'(\d+)-(\d+)',lambda m:m[2]+'-'+m[1],prior[7]) if reverse else prior[7],setScores=[p[::-1] if reverse else p for p in pairs])
 record['evidence'].update(statusCode=S['STATUS_CODES'][prior[5]],terminalPreservedFrom=prior[16] if len(prior)>16 else {},reason='Fresh pending listing cannot regress previously verified terminal result')
 return True

def previous_detail_attempt(record,prior,now):
 # Only carry retry timing across the same event, date, discipline and exact
 # participant IDs. A prior check is NOT evidence of a current result.
 if not prior or len(prior)<17 or not isinstance(prior[16],dict):return None
 if record['id']!=prior[0] or record['sourceDate']!=prior[12] or record['discipline']!=prior[10]:return None
 if key(record['tournament']['url'])!=prior[2] or set(key(p['url']) for p in record['players'])!=set(prior[3:5]):return None
 proof=prior[16]
 # Use the newest valid observation, not the first populated legacy field.
 # A newer successful detail check must not be bypassed by an older attempt.
 stamps=[]
 for value in (proof.get('detailAttemptAt'),proof.get('detailCheckedAt')):
  try:
   t=dt.datetime.fromisoformat(value)
   if t.tzinfo is not None and t<=now:stamps.append(t)
  except (TypeError,ValueError):pass
 return max(stamps,default=None)

def normalize_unverified_terminal(record):
 # A source retirement/walkover marker without an explicit winner is
 # useful status evidence, but not a verified result. Keep it retryable.
 if record.get('status') not in ('retired','walkover') or record.get('winner') in (1,2):return False
 record['evidence']['listingUnconfirmedTerminalStatus']=S['STATUS_CODES'][record['status']]
 record.update(status='unconfirmed',winner=None)
 record['evidence']['statusCode']='UNCONFIRMED'
 return True

def unresolved_detail_candidates(fresh,old,now):
 # Preserve verified terminal evidence first; do not waste the limited
 # detail budget on pending listings that cannot invalidate a known result.
 jobs=[];preserved=0
 for r in fresh.values():
  if r['status'] not in ('scheduled','live','unconfirmed'):continue
  # Explicit source terminal markers with missing winner evidence need
  # recovery even before the six-hour overdue threshold or known start.
  terminal_hint=r['status']=='unconfirmed' and r.get('evidence',{}).get('listingUnconfirmedTerminalStatus') in ('RETIRED','WALKOVER')
  if not terminal_hint and not overdue(r['date'],r['time'],now):continue
  previous=old.get(r['id'])
  if previous and previous[0]==r['date'] and retain_verified_terminal(r,previous[1]):
   preserved+=1
  else:jobs.append(r)
 return jobs,preserved

def detail_listing_fingerprint(record):
 # Only source-observed listing fields; exclude observation time and
 # retained/detail-derived score evidence. A changed listing can reset
 # the extended wait, not the mandatory one-hour minimum.
 fields=(record['date'],record['sourceDate'],record['time'],record['status'],
         record.get('score'),record.get('setScores'),record.get('resultSummary'),
         record.get('round'),record.get('evidence',{}).get('listingUnconfirmedTerminalStatus'),key(record['tournament']['url']),
         [key(p['url']) for p in record['players']],record['discipline'])
 return hashlib.sha256(encode(fields)).hexdigest()

def detail_retry_minutes(record,previous,now):
 if not previous or previous[0]!=record['date'] or record['date']>=now.date().isoformat():return 60
 if previous_detail_attempt(record,previous[1],now) is None:return 60
 proof=previous[1][16]
 if proof.get('detailLastOutcome')=='still_unresolved' and proof.get('detailListingFingerprint')==detail_listing_fingerprint(record):
  return 180
 return 60

def select_detail_jobs(jobs,old,now,limit=20):
 # Rotate least recently attempted matches first; newer fixtures win ties.
 # Failed requests also cool down so repeated push runs cannot starve others.
 ready=[];cooldown=0;extended=0
 for r in jobs:
  previous=old.get(r['id'])
  # Do not carry cooldown across a moved Bangkok date even when the source
  # date, participants and tournament still match.
  t=previous_detail_attempt(r,previous[1],now) if previous and previous[0]==r['date'] else None
  wait=detail_retry_minutes(r,previous,now)
  if t is not None and now-t<dt.timedelta(minutes=wait):
   cooldown+=1
   if wait>60 and now-t>=dt.timedelta(minutes=60):extended+=1
   continue
  ready.append((t.timestamp() if t is not None else float('-inf'),-dt.date.fromisoformat(r['date']).toordinal(),r['time'] or '99:99',r['id'],r))
 ready.sort(key=lambda x:x[:4])
 # Reserve up to a quarter of the existing detail slots for today's
 # unconfirmed statuses. Do not bypass the overdue gate or cooldown.
 # Oldest-first order within both lanes preserves historical rotation.
 priority=[x for x in ready if x[4]['date']==now.date().isoformat() and x[4].get('status')=='unconfirmed'][:max(0,limit//4)]
 selected_ids={x[3] for x in priority}
 remaining=[x for x in ready if x[3] not in selected_ids]
 selected=priority+remaining[:max(0,limit-len(priority))]
 return [x[4] for x in selected],{'eligible':len(jobs),'cooldown':cooldown,'selected':len(selected),'deferredBudget':max(0,len(ready)-len(selected)),'limit':limit,'cooldownMinutes':60,'unchangedHistoricalCooldownMinutes':180,'extendedCooldown':extended,'currentUnconfirmedReserved':len(priority),'currentUnconfirmedSelected':sum(x[4]['date']==now.date().isoformat() and x[4].get('status')=='unconfirmed' for x in selected)}

def detail_outcome(record,error=None):
 # A successful HTTP response is not necessarily a recovered result.
 # Count only the terminal state established by the actual detail check.
 if error:
  return 'identity_rejected' if error.get('identityReason') else 'request_or_parse_failed'
 status=record.get('status')
 if status in ('completed','retired','walkover','cancelled','postponed'):
  if status in ('completed','retired','walkover') and record.get('winner') not in (1,2):return 'still_unresolved'
  return status
 return 'still_unresolved'

def detail_recovery_summary(attempts):
 by_date={};by_outcome={};by_category={}
 for attempt in attempts.values():
  outcome=attempt['outcome']
  for counts in (by_outcome,by_date.setdefault(attempt['date'],{}),by_category.setdefault(attempt['category'],{})):
   counts[outcome]=counts.get(outcome,0)+1
 return {'attempted':len(attempts),'outcomes':by_outcome,'byDate':dict(sorted(by_date.items())),'byCategory':by_category,
         'terminalRecovered':sum(by_outcome.get(s,0) for s in ('completed','retired','walkover','cancelled','postponed')),
         'basis':'Actual detail attempts only; listing refreshes and preserved prior results are excluded'}

def clean_name(name):return bool(isinstance(name,str) and name.strip().lower() not in ('','undefined','null','unknown','n/a') and not re.fullmatch(r'\d+\s*(?:ปี|years?|y/o)',name.strip(),re.I) and re.search(r'[^\W\d_]',name,re.UNICODE))
def retain_recovered_event(record,previous,events):
 if record['tournament'].get('eventIdentity')!='unlinked_source_group' or not previous:return False
 day,prior=previous
 if len(prior)<17 or not isinstance(prior[16],dict):return False
 proof=prior[16];event=events.get(prior[2],{})
 if (record['id']!=prior[0] or record['date']!=day or record['sourceDate']!=prior[12] or record['discipline']!=prior[10]
     or set(key(p['url']) for p in record['players'])!=set(prior[3:5])
     or proof.get('eventRecoverySource')!=record['source']
     or proof.get('eventRecoveryPreviousGroup')!=record['tournament'].get('sourceGroupLabel')
     or event.get('eventIdentity')!='detail_linked_edition'):return False
 record['tournament']=dict(event)
 for field in ('eventRecoverySource','eventRecoveryPreviousGroup','eventRecoveryMethod'):
  record['evidence'][field]=proof.get(field)
 record['evidence']['eventRecoveryRetained']=True
 return True

def recover_unlinked_event(record,doc,diagnostic=None):
 # Only inspect explicit tournament links in the identity-verified detail
 # page's heading/breadcrumb region. Other draw links or navigation do not
 # prove this match belongs to that edition. No inference from Futures label.
 def reject(reason):
  if diagnostic is not None:diagnostic['reason']=reason
  return False
 if record['tournament'].get('eventIdentity')!='unlinked_source_group':return reject('already_linked')
 # Breadcrumb classes can coexist with layout classes. Match whole tokens.
 links=doc.xpath('//h1//a[@href] | //h2//a[@href] | //*[contains(concat(" ",normalize-space(@class)," ")," breadcrumb ") or contains(concat(" ",normalize-space(@class)," ")," breadcrumbs ")]//a[@href]')
 candidates={};edition_links=0;dated_links=0;named_links=0
 for a in links:
  href=a.get('href','').strip()
  # Accept explicit same-origin absolute links, never arbitrary hosts,
  # redirect parameters, fragments or encoded path aliases.
  if href.startswith(BASE+'/'):href=href[len(BASE):]
  m=re.fullmatch(r'/([a-z0-9-]+)/(20[0-9]{2})/(atp-men|wta-women)/?(?:\?type=(single|double))?',href)
  if not m:continue
  edition_links+=1
  if m[2] not in {record['date'][:4],record['sourceDate'][:4]}:continue
  dated_links+=1
  # A draw-specific link must agree with the actual match format. An
  # explicit listing gender must also agree; generic Futures is unknown.
  declared=record['tournament'].get('gender')
  linked_gender='women' if m[3]=='wta-women' else 'men'
  if declared in ('men','women','mixed') and declared!=linked_gender:return reject('listing_gender_conflict')
  if m[4] and record.get('discipline')!=('singles' if m[4]=='single' else 'doubles'):return reject('edition_discipline_conflict')
  name=S['text'](a)
  if not clean_name(name):continue
  named_links+=1
  url=BASE+'/'+m[1]+'/'+m[2]+'/'+m[3]+'/'+('?type='+m[4] if m[4] else '')
  flags=a.xpath('.//span[contains(@class,"fl-")]/@class')
  flag=re.search(r'\bfl-([a-z]{2})\b',flags[0] if flags else '')
  e={'title':name,'url':url,'country':flag[1].upper() if flag else None,
     'gender':'women' if m[3]=='wta-women' else 'men',
     'level':'ITF' if 'ITF' in name.upper() else 'Challenger' if 'challenger' in name.lower() else 'unconfirmed',
     'surface':None,'prize':None,'currency':None,'eventIdentity':'detail_linked_edition'}
  e['level']=S['explicit_independent_level'](e) or e['level']
  # Some source edition headings use the official event code without the
  # word ITF. Accept only a leading, bounded code and compatible URL gender.
  # Do not classify bare city names, prize figures or generic Futures labels.
  # An explicit but unsupported numeric edition code must not fall back
  # to generic ITF classification merely because the prefix says ITF.
  raw_code=re.match(r'^(?:ITF\s+)?([MW][0-9]+)\b',name,re.I)
  code=re.match(r'^(?:ITF\s+)?(M(?:15|25)|W(?:15|25|35|40|50|60|75|80|100))\b(?=\s|[-:]|$)',name,re.I)
  if raw_code and not code:return reject('unsupported_edition_code')
  if code:
   expected='men' if code[1][0].upper()=='M' else 'women'
   # Contradictory explicit edition evidence cannot be ignored in favor
   # of another candidate on the same page.
   if expected!=e['gender']:return reject('edition_gender_conflict')
   if e['level']=='unconfirmed':e['level']='ITF'
   elif e['level']!='ITF':return reject('edition_level_conflict')
   e['itfEditionCode']=code[1].upper()
  # Explicit tour evidence is required for a generic Futures group.
  # URL gender alone does not establish tour level.
  if e['level']=='unconfirmed':continue
  prior_candidate=candidates.get(url)
  if prior_candidate and (prior_candidate['level']!=e['level'] or prior_candidate['gender']!=e['gender'] or (prior_candidate['country'] and e['country'] and prior_candidate['country']!=e['country'])):return reject('conflicting_edition_metadata')
  # Two different explicit codes for the same URL are conflicting evidence.
  if prior_candidate and prior_candidate.get('itfEditionCode') and e.get('itfEditionCode') and prior_candidate['itfEditionCode']!=e['itfEditionCode']:return reject('conflicting_edition_codes')
  # Repeated breadcrumbs must not discard previously explicit metadata.
  if prior_candidate and prior_candidate['country'] and not e['country']:e['country']=prior_candidate['country']
  if prior_candidate and prior_candidate.get('itfEditionCode') and not e.get('itfEditionCode'):
   e['itfEditionCode']=prior_candidate['itfEditionCode'];e['title']=prior_candidate['title']
  candidates[url]=e
 if len(candidates)>1:return reject('ambiguous_edition_links')
 if not candidates:
  return reject('no_edition_link' if not edition_links else 'edition_year_mismatch' if not dated_links else 'missing_edition_name' if not named_links else 'unconfirmed_tour_level')
 event=next(iter(candidates.values()))
 old=record['tournament']
 record['tournament']=event
 record['evidence'].update(eventRecoverySource=record['source'],eventRecoveryPreviousGroup=old.get('sourceGroupLabel'),eventRecoveryMethod='identity-verified match detail heading or breadcrumb link')
 if diagnostic is not None:diagnostic['reason']='recovered'
 return True

def enrich_explicit_itf_sublevel(event):
 # A linked, classified ITF edition may already carry its exact code in
 # the source title. Recover this without a new detail request. Never
 # promote an unlinked group or infer a code from prize amounts.
 if event.get('eventIdentity')=='unlinked_source_group' or event.get('level')!='ITF' or S['explicit_independent_level'](event):return False
 url=event.get('url')
 if not isinstance(url,str):return False
 m=re.fullmatch(r'https://www\.tennisexplorer\.com/[a-z0-9-]+/20[0-9]{2}/(atp-men|wta-women)/?(?:\?type=(?:single|double))?',url)
 if not m:return False
 title=event.get('title')
 if not isinstance(title,str):return False
 code=re.match(r'^(?:ITF\s+)?(M(?:15|25)|W(?:15|25|35|40|50|60|75|80|100))\b(?=\s|[-:]|$)',title.strip(),re.I)
 if not code:return False
 code=code[1].upper()
 gender='men' if code.startswith('M') else 'women'
 if event.get('gender')!=gender or m[1]!=('atp-men' if gender=='men' else 'wta-women'):return False
 if event.get('itfEditionCode') not in (None,'',code):return False
 if event.get('itfEditionCode')==code:return False
 event['itfEditionCode']=code
 event['itfEditionCodeSource']='explicit linked edition title'
 return True

def itf_sublevel_counts(docs):
 # Separate verified sublevel coverage from generic ITF totals. Do not
 # infer an edition code from prize money or a gender-incompatible label.
 totals={}
 for doc in docs:
  for row in doc['matches']:
   event=doc['events'][row[2]]
   if (S['explicit_independent_level'](event) or event.get('level'))!='ITF':continue
   code=event.get('itfEditionCode')
   gender=event.get('gender')
   if not isinstance(code,str) or not re.fullmatch(r'M(?:15|25)|W(?:15|25|35|40|50|60|75|80|100)',code) or gender!=('men' if code.startswith('M') else 'women'):
    code='unconfirmed'
   c=totals.setdefault(code,{'matches':0,'pricedAB':0,'formats':{}})
   c['matches']+=1
   prices=row[8]
   c['pricedAB']+=int(isinstance(prices,list) and len(prices)==2 and all(type(p) in (int,float) and 1<p<100000 for p in prices))
   format=row[10] or 'unknown'
   c['formats'][format]=c['formats'].get(format,0)+1
 return totals

def event_only_jobs(fresh,old,result_jobs,now,limit=4):
 # Give unlinked editions outside the result queue a small independent lane.
 # A failed or empty lookup is not a verified event and cools down for a day.
 excluded={r['id'] for r in result_jobs};ready=[];eligible=0;cooldown=0
 for r in fresh.values():
  if r['tournament'].get('eventIdentity')!='unlinked_source_group':continue
  # Preserve exact-fixture retry evidence even when this match enters the
  # result queue. Exclusion affects selection only, not saved evidence.
  previous=old.get(r['id']);stamp=None
  if previous and previous[0]==r['date']:
   prior=previous[1]
   if len(prior)>16 and isinstance(prior[16],dict) and prior[0]==r['id'] and prior[12]==r['sourceDate'] and prior[10]==r['discipline'] and prior[2]==key(r['tournament']['url']) and set(prior[3:5])=={key(p['url']) for p in r['players']}:
    for lane in ('eventOnly','eventDetail'):
     try:
      t=dt.datetime.fromisoformat(prior[16][lane+'AttemptAt'])
      if t.tzinfo is not None and t<=now:
       r['evidence'][lane+'AttemptAt']=t.isoformat()
       reason=prior[16].get(lane+'Reason')
       if isinstance(reason,str):r['evidence'][lane+'Reason']=reason
       if stamp is None or t>stamp:
        stamp=t;latest_reason=reason
     except (KeyError,TypeError,ValueError):pass
  if r['id'] in excluded:continue
  eligible+=1
  # A verified page lacking any edition link is unlikely to change within
  # a day. Rotate to untested fixtures first, and retry these in 72 hours.
  # Other errors and ambiguous evidence retain the existing 24-hour gate.
  wait=72 if stamp is not None and latest_reason=='no_edition_link' else 24
  if stamp is not None and now-stamp<dt.timedelta(hours=wait):cooldown+=1;continue
  ready.append((stamp.timestamp() if stamp else float('-inf'),-dt.date.fromisoformat(r['date']).toordinal(),r['id'],r))
 ready.sort(key=lambda x:x[:3])
 # Explore different exact source groups before spending multiple slots
 # on the same generic heading. A group is not an identified tournament.
 # Preserve oldest-first ordering within each group and fill spare slots.
 groups={};deferred=[];selected=[]
 def group_key(item):
  r=item[3];event=r['tournament']
  return (r['sourceDate'],event.get('sourceGroupPage') or '',event.get('sourceGroupLabel') or event.get('url') or '')
 for item in ready:
  g=group_key(item)
  if g not in groups:groups[g]=item
  else:deferred.append(item)
 # Reserve up to half the existing slots for distinct current-day
 # groups, while retaining older-date rotation for the remaining slots.
 # A source group remains a review hint, never proof of an edition.
 today=now.date().isoformat()
 current_groups={}
 for item in ready:
  if item[3]['date']==today:current_groups.setdefault(group_key(item),item)
 reserved=list(current_groups.values())[:min(limit,max(1,limit//2))] if limit>0 else []
 reserved_groups={group_key(x) for x in reserved}
 selected=reserved+[x for g,x in groups.items() if g not in reserved_groups][:max(0,limit-len(reserved))]
 # Preserve the original oldest-attempt ordering within the selected lanes.
 selected.sort(key=lambda x:x[:3])
 used={x[3]['id'] for x in selected}
 if len(selected)<limit:
  selected.extend(x for x in deferred if x[3]['id'] not in used)
  selected=selected[:limit]
 return [x[3] for x in selected],{'eligible':eligible,'cooldown':cooldown,'selected':len(selected),'limit':limit,'readyGroups':len(groups),'selectedGroups':len({group_key(x) for x in selected}),'deferredBudget':max(0,len(ready)-len(selected)),'todayReady':sum(x[3]['date']==today for x in ready),'todayReadyGroups':len(current_groups),'todayReservedGroups':len(reserved),'todaySelected':sum(x[3]['date']==today for x in selected)}

def event_only_attempt_record(record,original_event,recovered,error,reason):
 # Record the original source group, even when recovery replaces the event.
 # This audit describes actual attempts only; group identity is not proof.
 return {'id':record['id'],'date':record['date'],'sourceDate':record['sourceDate'],
         'source':record['source'],'sourceGroupPage':original_event.get('sourceGroupPage'),
         'sourceGroupLabel':original_event.get('sourceGroupLabel'),
         'outcome':'failed' if error is not None else 'recovered' if recovered else 'unresolved',
         'reason':reason,'recoveredEditionUrl':record['tournament']['url'] if recovered and error is None else None}

@lru_cache(maxsize=1)
def match_field_parser():
 return runpy.run_path(str(ROOT/'scripts/tennis-match-fields.py'))

def capture_detail_fields(record,body,observed):
 # Use the same strict identity/date parser as the existing odds-cache lane.
 # This is optional enrichment: a valid result need not include court fields.
 try:
  ks=[key(p['url']) for p in record['players']]
  row=[record['id'],record.get('time'),key(record['tournament']['url']),*ks,
       record['status'],record['winner'],record['score'],record['prices'],record.get('round'),
       record['discipline'],record['dateBasis'],record['sourceDate'],[],[],record['tournament'].get('gender'),{}]
  facts=match_field_parser()['parse_fields'](body,row,dict(zip(ks,record['players'])),observed)
  if facts:record['_freshDetailFields']=facts
 except (KeyError,ValueError,TypeError,IndexError,etree.ParserError):
  pass

def apply_fresh_detail_fields(row,record):
 facts=record.get('_freshDetailFields')
 if not facts:return False
 if facts.get('matchId')!=row[0] or facts.get('participants')!=row[3:5] or facts.get('sourceDate')!=row[12] or facts.get('discipline')!=row[10]:return False
 old=row[16].get('matchFields') or {}
 # Do not overwrite any retained contradictory field using this extra lane.
 if any(k in old and k in facts and old[k]!=facts[k] for k in ('surface','venue','round','startCandidateUtc')):return False
 merged=match_field_parser()['merge_match_fields'](old,facts)
 if merged is None or merged==old:return False
 row[16]['matchFields']=merged
 return True

def event_only_detail(record,diagnostic=None):
 # Verify participants exactly as in result recovery, but never alter
 # scores, winner, status, names or prices for an event-only lookup.
 body=fetch(record['source']);observed=dt.datetime.now(TZ).isoformat();doc=html.fromstring(body)
 parser=runpy.run_path(str(ROOT/'scripts/market-parser.py'))
 parser['sides'](doc,record['players'])
 capture_detail_fields(record,body,observed)
 return recover_unlinked_event(record,doc,diagnostic)

def verified_detail_score(cell,order,record):
 # Accept only a complete, explicitly delimited set-score list in the
 # identity-verified scoreboard. Reject ambiguous text, partial scores,
 # unsupported notation and disagreements with any listing score evidence.
 raw=S['text'](cell)
 m=re.fullmatch(r'\s*([0-5])\s*:\s*([0-5])\s*\(\s*((?:\d{1,2}\s*-\s*\d{1,2})(?:\s*,\s*\d{1,2}\s*-\s*\d{1,2})*)\s*\)\s*',raw)
 if not m:return None
 pairs=[[int(a),int(b)] for a,b in re.findall(r'(\d+)\s*-\s*(\d+)',m[3])]
 result=[m[1],m[2]]
 pairs=[[p[j] for j in order] for p in pairs]
 result=[result[j] for j in order]
 bestof=S['best_of'](record['tournament'],record['discipline'],record.get('round'))
 status,winner=S['observed_status'](result,pairs,bestof)
 if status!='completed' or winner not in (1,2):return None
 old=record.get('setScores') or []
 if old and old!=pairs:return None
 if not old and record.get('score'):return None
 return {'pairs':pairs,'summary':result,'winner':winner}

def explicit_detail_winner(table,cell,order):
 # Use only the explicit side index convention already used in the
 # source listing parser. No inference from odds, leading sets or styles.
 values=[]
 for node in (table,cell,*cell.xpath('ancestor::tr[1]')):
  if 'data-winner' in node.attrib:values.append(node.get('data-winner'))
 if not values or any(v not in ('1','2') for v in values) or len(set(values))!=1:return None
 return order.index(int(values[0])-1)+1

def detail(record):
 """Re-read match detail, with strict ordered participant identity validation."""
 body=fetch(record['source']);observed=dt.datetime.now(TZ).isoformat();doc=html.fromstring(body);table=doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," gDetail ")]')
 if not table:raise ValueError('No match detail scoreboard')
 parser=runpy.run_path(str(ROOT/'scripts/market-parser.py'))
 order,groups=parser['sides'](doc,record['players'])
 capture_detail_fields(record,body,observed)
 if record['tournament'].get('eventIdentity')=='unlinked_source_group':
  diagnostic={}
  recover_unlinked_event(record,doc,diagnostic)
  # Result detail already examined this exact fixture's edition evidence.
  # Share its retry clock with the separate event-only queue, not its stats.
  record['evidence']['eventDetailAttemptAt']=dt.datetime.now(TZ).isoformat()
  record['evidence']['eventDetailReason']=diagnostic.get('reason','unknown')
 table=table[0]
 # Every member is validated by exact profile URL before names, scores or winners change.
 for i,j in enumerate(order):
  names=[m['name'] for m in groups[j]]
  if names and all(clean_name(n) for n in names):record['players'][i]['name']=' / '.join(names)
 cells=table.xpath('.//*[contains(@class,"gScore")]')
 if not cells:raise ValueError('No detail score')
 cell=cells[0];summary=re.match(r'\s*(\d+)\s*:\s*(\d+)',cell.text or '')
 # Listing scores are retained unless a single verified scoreboard proves a complete, unambiguous result.
 result=[summary[1],summary[2]] if summary else ['', ''];result=[result[j] for j in order]
 markers=' '.join(cell.xpath('.//@title')+[cell.get('data-status','')])
 # Only a single scoreboard with a single score cell can supply this
 # new explicit winner proof; split doubles boards remain unchanged.
 explicit=explicit_detail_winner(table,cell,order) if len(doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," gDetail ")]'))==1 and len(cells)==1 else None
 status,winner=S['observed_status'](result,record['setScores'],S['best_of'](record['tournament'],record['discipline'],record.get('round')),markers)
 if status in ('retired','walkover') and explicit in (1,2):
  winner=explicit
  record['evidence']['detailExplicitWinner']=explicit
 # A terminal label without a verified winner must remain eligible for
 # detail recovery. Do not turn an unresolved fixture into a dead end.
 if status in ('retired','walkover') and winner not in (1,2):
  record['evidence']['detailUnconfirmedTerminalStatus']=S['STATUS_CODES'][status]
  status,winner='unconfirmed',None
 if status not in ('completed','retired','walkover','cancelled','postponed') and len(doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," gDetail ")]'))==1 and len(cells)==1 and not re.search(r'cancel|abandon|walkover|w/o|\bwo\b|retir|\bret\b|default|disqualif|postpon|reschedul|live|in.progress|playing',markers,re.I):
  verified=verified_detail_score(cell,order,record)
  if verified:
   status,winner='completed',verified['winner']
   result=verified['summary']
   if not record.get('setScores'):
    record['setScores']=verified['pairs']
    record['score']=' '.join(f'{a}-{b}' for a,b in verified['pairs'])
    record['evidence']['detailScoreRecovered']=True
 record['evidence'].update(detailSource=record['source'],detailCheckedAt=dt.datetime.now(TZ).isoformat(),detailStatus=S['STATUS_CODES'][status],detailResultSummary=result)
 if status in ('completed','retired','walkover','cancelled','postponed'):
  record.update(status=status,winner=winner);record['evidence']['statusCode']=S['STATUS_CODES'][status]
 elif record['evidence'].get('detailUnconfirmedTerminalStatus'):
  record.update(status='unconfirmed',winner=None);record['evidence']['statusCode']='UNCONFIRMED'
 return record

def update_freshness(index,proofs,stamp,today):
 # A successful historical page is not proof that today's listing is fresh.
 # Retain the last confirmed current-day snapshot on a partial outage.
 verified={p['sourceDate'] for p in proofs if isinstance(p.get('sourceDate'),str) and p.get('matches',0)>0 and not p.get('error')}
 index['lastAttemptAt']=stamp
 if today in verified:
  index.update(asOf=today,updatedAt=stamp,lastSuccessAt=stamp,verifiedThrough=today)
 index['currentSourceState']='verified' if today in verified else 'retained_unverified'
 return index

def source_failover_status(proofs,failures,dates,retained,today):
 # Date-scoped fallback is diagnostic, not permission to treat retained
 # fixtures, cached odds or an empty response as fresh source evidence.
 good={p['sourceDate']:p for p in proofs if isinstance(p.get('sourceDate'),str)}
 failed={p['sourceDate'] for p in failures if isinstance(p.get('sourceDate'),str)}
 result={}
 for day in sorted(dates):
  p=good.get(day,{})
  count=retained.get(day,0)
  if p.get('matches',0)>0 and not p.get('error'):
   state='verified'
  elif count:
   state='retained_unverified'
  else:
   state='unavailable'
  result[day]={'state':state,'verifiedListingMatches':p.get('matches',0),
               'retainedBoardMatches':count,'sourceError':day in failed}
 return {'todayState':result.get(today,{}).get('state','unavailable'),
         'dates':result,'basis':'Source dates versus Bangkok board inventory; retained counts are not fresh evidence. No cross-provider identities or results inferred.'}


def refresh_sports():
 # Each sport stage runs independently; a fixture timeout cannot suppress ranks/odds.
 for script,args,timeout in [('refresh-sports-daily.py',[],190),('refresh-sports-context.py',['--recent','--seconds','70'],160),('refresh-sports-odds-fallback.py',[],110),('refresh-sports-histories.py',[],100),('previous-league-tables.py',[],90),('build-sports-details.py',[],120),('build-odds-history.py',[],45),('refresh-football-rosters.py',[],65)]:
  try:
   result=subprocess.run([sys.executable,str(ROOT/'scripts'/script),*args],timeout=timeout,capture_output=True,text=True)
   print('MULTISPORT',script,result.returncode,result.stdout[-600:],result.stderr[-300:] if result.returncode else '',flush=True)
  except subprocess.TimeoutExpired:print('MULTISPORT',script,'timed out; retaining verified snapshots; next stage still runs',flush=True)

def listing_time_coverage(doc):
 # Diagnostic partitions only. Keep every fixture in the overall denominator.
 # Use explicit listing evidence, not a retained historical price.
 result={k:{'matches':0,'listingAB':0,'missingListingAB':0,'unknownEvidence':0} for k in ('knownStart','unknownStart')}
 for row in doc.get('matches',[]):
  if len(row)<2:continue
  key='knownStart' if isinstance(row[1],str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',row[1]) else 'unknownStart'
  counts=result[key];counts['matches']+=1
  evidence=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
  prices=evidence.get('freshPrices')
  if not isinstance(prices,list) or len(prices)!=2:counts['unknownEvidence']+=1
  elif all(type(p) in (int,float) and 1<p<100000 for p in prices):counts['listingAB']+=1
  else:counts['missingListingAB']+=1
 for counts in result.values():
  counts['listingCoveragePct']=round(100*counts['listingAB']/counts['matches'],2) if counts['matches'] else None
 return {'basis':'Source listing A/B evidence, not guaranteed current bookmaker quotes; unknown start fixtures remain included','totalMatches':sum(c['matches'] for c in result.values()),'groups':result}

def valid_start(value):
 return isinstance(value,str) and bool(re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',value))

def listing_pair_state(prices):
 if not isinstance(prices,list) or len(prices)!=2:return None
 return all(type(p) in (int,float) and 1<p<100000 for p in prices)

def level_counts(days):
 # Keep stored quotes and current source-listing observations separate.
 # Every match remains in the denominator even with invalid/missing data.
 totals={}
 for d in days:
  for r in d['matches']:
   event=d['events'][r[2]]
   level=S['explicit_independent_level'](event) or event.get('level') or 'unknown'
   c=totals.setdefault(level,{'matches':0,'pricedAB':0,'listingAB':0,'listingABMissing':0,'listingABUnknown':0,'storedABWithoutListingPair':0,'formats':{},'genders':{}})
   c['matches']+=1
   stored=listing_pair_state(r[8]) is True
   c['pricedAB']+=int(stored)
   proof=r[16] if len(r)>16 and isinstance(r[16],dict) else {}
   observed=listing_pair_state(proof.get('freshPrices'))
   c['listingAB' if observed is True else 'listingABMissing' if observed is False else 'listingABUnknown']+=1
   c['storedABWithoutListingPair']+=int(stored and observed is not True)
   format=r[10] or 'unknown';gender=r[15] or event.get('gender') or 'unknown'
   c['formats'][format]=c['formats'].get(format,0)+1
   c['genders'][gender]=c['genders'].get(gender,0)+1
 return totals

def listing_transitions(old,fresh):
 # Compare only re-observed exact match identities. Absent listings and
 # historical retained prices are not evidence of a state change.
 report={}
 for mid,r in fresh.items():
  prior=old.get(mid)
  d=report.setdefault(r['date'],{'observed':0,'comparable':0,'newMatch':0,'identityConflict':0,
    'startAnnounced':[],'startWithdrawn':[],'startChanged':[],'listingABAppeared':[],
    'listingABDisappeared':[],'listingABPreviouslyUnknown':[]})
  d['observed']+=1
  if prior is None:d['newMatch']+=1;continue
  previous_day,row=prior
  keys=[key(p['url']) for p in r['players']]
  if len(row)<16 or len(keys)!=2 or len(set(keys))!=2 or set(keys)!=set(row[3:5]) or r['discipline']!=row[10]:
   d['identityConflict']+=1;continue
  d['comparable']+=1
  earlier=valid_start(row[1]);current=valid_start(r.get('time'))
  if not earlier and current:d['startAnnounced'].append(mid)
  elif earlier and not current:d['startWithdrawn'].append(mid)
  elif earlier and current and (previous_day,row[1])!=(r['date'],r['time']):d['startChanged'].append(mid)
  proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
  before=listing_pair_state(proof.get('freshPrices'));after=listing_pair_state(r.get('prices'))
  if before is False and after is True:d['listingABAppeared'].append(mid)
  elif before is True and after is False:d['listingABDisappeared'].append(mid)
  elif before is None and after is True:d['listingABPreviouslyUnknown'].append(mid)
 for d in report.values():
  for k,v in d.items():
   if isinstance(v,list):v.sort()
 return {'basis':'Compared re-observed exact match IDs and participant sets only; listing A/B is not a verified current bookmaker market','dates':report}

def compatible_previous_listing_pair(row,prior,order):
 # Retain a whole earlier observation, never construct a pair out of two
 # different observations. The current single observed side must agree.
 current=row[8];old=prior[8]
 valid=lambda v:type(v) in (int,float) and 1<v<100000
 if not isinstance(current,list) or len(current)!=2 or sum(valid(v) for v in current)!=1 or sum(v is None for v in current)!=1:return None
 if not isinstance(old,list) or len(old)!=2 or not all(valid(v) for v in old):return None
 if row[1]!=prior[1] or row[11]!=prior[11] or row[11]!='Thailand':return None
 proof=prior[16] if len(prior)>16 and isinstance(prior[16],dict) else {}
 fresh=row[16]
 if proof.get('participantKeys')!=prior[3:5] or fresh.get('participantKeys')!=row[3:5] or proof.get('matchLocalDate')!=fresh.get('matchLocalDate'):return None
 if fresh.get('freshPrices')!=current:return None
 retained=proof.get('retainedListingPairEvidence')
 if proof.get('freshPrices')==old:
  observation={'matchId':prior[0],'participants':prior[3:5],'localDate':proof['matchLocalDate'],
               'sourceDate':prior[12],'time':prior[1],'discipline':prior[10],
               'prices':old,'source':proof.get('source'),'checkedAt':proof.get('checkedAt')}
 elif isinstance(retained,dict) and all(retained.get(k)==v for k,v in (
     ('matchId',prior[0]),('participants',prior[3:5]),('localDate',proof['matchLocalDate']),
     ('sourceDate',prior[12]),('time',prior[1]),('discipline',prior[10]),('prices',old),
     ('source',proof.get('source')),('checkedAt',proof.get('retainedListingPricesFrom')))):
  observation=retained
 else:return None
 try:
  date=dt.date.fromisoformat(row[12])
  source=BASE+'/matches/?type=all&year='+str(date.year)+'&month='+str(date.month)+'&day='+str(date.day)
  if proof.get('source')!=source or fresh.get('source')!=source:return None
  older=dt.datetime.fromisoformat(observation['checkedAt']);latest=dt.datetime.fromisoformat(proof['checkedAt']);newer=dt.datetime.fromisoformat(fresh['checkedAt'])
  if not older.tzinfo or not latest.tzinfo or not newer.tzinfo or not older<=latest<newer:return None
 except (KeyError,TypeError,ValueError):return None
 aligned=[old[j] for j in order]
 if any(v is not None and v!=aligned[i] for i,v in enumerate(current)):return None
 return aligned,observation['checkedAt'],{**observation,'participants':row[3:5],'prices':aligned}


def retain_match_metadata(row,previous):
 # Match-date rankings and listing quotes must not be reused after a
 # reschedule. Retain historical display prices only for the exact fixture
 # and both original local/source dates.
 if not previous:return
 previous_day,prior=previous
 if len(prior)<16 or len(row)<17 or row[0]!=prior[0] or row[2]!=prior[2] or row[10]!=prior[10] or len(set(row[3:5]))!=2 or set(row[3:5])!=set(prior[3:5]):return
 order=[prior[3:5].index(k) for k in row[3:5]]
 # A partial source pair must not be combined with a different observation
 # into a synthetic complete A/B pair. Keep old observations as a whole,
 # marking their timestamp separately from the current listing.
 same_dates=previous_day==row[16].get('matchLocalDate') and row[12]==prior[12]
 if same_dates and isinstance(row[8],list) and len(row[8])==2 and all(v is None for v in row[8]) and isinstance(prior[8],list) and len(prior[8])==2 and all(v is None or (type(v) in (int,float) and 1<v<100000) for v in prior[8]):
  row[8]=[prior[8][j] for j in order]
  if any(v is not None for v in row[8]):
   proof=prior[16] if len(prior)>16 and isinstance(prior[16],dict) else {}
   row[16]['retainedListingPricesFrom']=proof.get('retainedListingPricesFrom') or proof.get('checkedAt')
 elif same_dates:
  retained=compatible_previous_listing_pair(row,prior,order)
  if retained:
   row[8],row[16]['retainedListingPricesFrom'],row[16]['retainedListingPairEvidence']=retained
   row[16]['retainedListingPricesReason']='compatible_partial_listing_whole_prior_pair'
 # A listing placeholder is not a new round observation. Keep a recovered
 # edition round only within the dates and exact identity of its evidence.
 prior_proof=prior[16] if len(prior)>16 and isinstance(prior[16],dict) else {}
 round_proof=prior_proof.get('editionRoundEvidence')
 bound_round=bool(same_dates and isinstance(round_proof,dict) and round_proof.get('matchId')==row[0] and round_proof.get('participants')==prior[3:5] and round_proof.get('sourceDate')==row[12] and round_proof.get('localDate')==previous_day and round_proof.get('discipline')==row[10] and round_proof.get('round')==prior[9])
 if row[9] in (None,'','-') and prior[9] not in (None,'','-') and row[12]==prior[12] and (round_proof is None or bound_round):
  row[9]=prior[9]
 if bound_round and round_proof.get('round')==row[9] and row[9] not in (None,'','-'):
  row[16]['editionRoundEvidence']={**round_proof,'participants':row[3:5]}
 if same_dates:
  fields=(prior[16] or {}).get('matchFields') if len(prior)>16 and isinstance(prior[16],dict) else None
  if fields and fields.get('matchId')==row[0] and fields.get('sourceDate')==row[12] and fields.get('participants')==prior[3:5] and fields.get('discipline')==row[10]:
   row[16]['matchFields']={**fields,'participants':row[3:5]}
  prior_proof=prior[16] if len(prior)>16 and isinstance(prior[16],dict) else {}
  if prior_proof.get('catalogueTournamentConflict'):
   row[16]['catalogueTournamentConflict']=prior_proof['catalogueTournamentConflict']
  tournament=prior_proof.get('catalogueTournament') or {}
  if tournament.get('matchId')==row[0] and tournament.get('participants')==prior[3:5] and tournament.get('localDate')==previous_day and tournament.get('time')==row[1] and tournament.get('discipline')==row[10]:
   row[16]['catalogueTournament']={**tournament,'participants':row[3:5]}
  if prior_proof.get('utrLocationConflict'):
   row[16]['utrLocationConflict']=prior_proof['utrLocationConflict']
  location=prior_proof.get('utrLocation') or {}
  if location.get('matchId')==row[0] and location.get('participants')==prior[3:5] and location.get('localDate')==previous_day and location.get('time')==row[1] and location.get('discipline')==row[10]:
   row[16]['utrLocation']={**location,'participants':row[3:5]}
  for field in (13,14):
   if isinstance(prior[field],list) and len(prior[field])==2:row[field]=[prior[field][j] for j in order]

def listing_signature(record):
 # Compare only source-observed data; request timestamps are not match identity.
 return (record['sourceDate'],record['date'],record.get('time'),record.get('dateBasis'),
  key(record['tournament']['url']),tuple(key(p['url']) for p in record['players']),
  record['discipline'],record.get('round'),record['status'],record.get('winner'),
  record.get('score'),record.get('setScores'),record.get('resultSummary'),record.get('prices'))

def reconcile_listing_batches(batches):
 # No last-page-wins: contradictory sightings of an ID cannot replace archive
 # evidence or count as newly verified data. Exact repeats collapse harmlessly.
 grouped={}
 for rows in batches:
  for r in rows:grouped.setdefault(r['id'],[]).append(r)
 accepted={};conflicts=[];repeats=0
 for mid,rows in grouped.items():
  signature=listing_signature(rows[0])
  if any(listing_signature(r)!=signature for r in rows[1:]):
   conflicts.append({'id':mid,'sourceDates':sorted({r['sourceDate'] for r in rows}),'observations':len(rows)})
  else:
   accepted[mid]=rows[0];repeats+=len(rows)-1
 return accepted,{'conflicts':sorted(conflicts,key=lambda x:x['id']),'exactRepeats':repeats}

def refresh():
 if '--hourly-core' not in sys.argv:refresh_sports()
 index=json.loads((OUT/'index.json').read_text());original_dates=set(index['dates']);docs={};old={};players={};events={};before={};report={'startedAt':STAMP,'timezone':'Asia/Bangkok','sourceFailures':[],'detailFailures':[],'unresolved':[],'nameIssues':[],'duplicateIds':[],'sourcePages':[],'archiveDaysBefore':len(original_dates)}
 atomic(OUT/'last-attempt.json',encode({'startedAt':STAMP,'status':'running'}))
 # Audit every archive day, including older years. No archive cutoff or deletion.
 for file in sorted((OUT/'dates').glob('*.json.gz')):
  doc=json.loads(gzip.decompress(file.read_bytes()));date=doc['date'];docs[date]=doc;before[date]=encode(doc);players.update(doc['players']);events.update(doc['events'])
  ids=set();unique=[]
  for row in doc['matches']:
   if row[0] in ids:report['duplicateIds'].append({'date':date,'id':row[0]});continue
   ids.add(row[0]);unique.append(row);old[row[0]]=(date,row)
  doc['matches']=unique
 start=min(dt.date.fromisoformat(index['asOf']),TODAY-dt.timedelta(days=3))-dt.timedelta(days=1)
 dates={start+dt.timedelta(days=i) for i in range((TODAY-start).days+4)}
 def get_day(day):
  url=f'{BASE}/matches/?type=all&year={day.year}&month={day.month}&day={day.day}'
  shape={};digest=None;first_response=None
  try:
   body=fetch(url);digest=hashlib.sha256(body).hexdigest()
   rows=[r for r in S['parse_page'](body,day.isoformat(),diagnostics=shape) if r['sourceDate']==day.isoformat()]
   # A successful HTTP response can still be a generic or undated page.
   # Retry only priority dates once, with the same verified parser and URL.
   if day in (TODAY,TODAY+dt.timedelta(days=1)) and not rows and not listing_empty_allowed(day,TODAY,shape):
    first_response={'sha256':digest,'listingShapeKind':listing_shape_kind(shape),'listingShape':shape}
    time.sleep(2)
    shape={};digest=None
    body=fetch(url);digest=hashlib.sha256(body).hexdigest()
    rows=[r for r in S['parse_page'](body,day.isoformat(),diagnostics=shape) if r['sourceDate']==day.isoformat()]
   if not rows and not listing_empty_allowed(day,TODAY,shape):raise ValueError('No verified dated match rows')
   return day,rows,{'url':url,'sourceDate':day.isoformat(),'checkedAt':dt.datetime.now(TZ).isoformat(),'sha256':digest,'matches':len(rows),'listingShape':shape,'firstInvalidResponse':first_response}
  except Exception as e:return day,[],{'url':url,'sourceDate':day.isoformat(),'error':str(e),'failureKind':listing_failure_kind(e),'listingShapeKind':listing_shape_kind(shape),'listingShape':shape,'sha256':digest,'firstInvalidResponse':first_response}
 batches=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  # Submit current and upcoming dates before historical catch-up. Keep all dates.
  for day,rows,evidence in pool.map(get_day,listing_priority(dates,TODAY)):
   if evidence.get('error'):report['sourceFailures'].append(evidence)
   else:report['sourcePages'].append(evidence)
   batches.append(rows)
 fresh,report['listingIdentityAudit']=reconcile_listing_batches(batches)
 verified_counts={}
 for r in fresh.values():verified_counts[r['sourceDate']]=verified_counts.get(r['sourceDate'],0)+1
 for proof in report['sourcePages']:
  proof['rawMatches']=proof['matches'];proof['matches']=verified_counts.get(proof['sourceDate'],0)
 print('Fresh listing match IDs',len(fresh),'failed pages',len(report['sourceFailures']),'conflicting IDs',len(report['listingIdentityAudit']['conflicts']),flush=True)
 if report['sourceFailures']:
  failure_counts={}
  for failure in report['sourceFailures']:
   kind=failure['failureKind'];failure_counts[kind]=failure_counts.get(kind,0)+1
  print('Tennis listing failure categories:',json.dumps(failure_counts,sort_keys=True),flush=True)
  print('Tennis listing structural evidence:',json.dumps([{'date':f['sourceDate'],'kind':f['listingShapeKind'],'counts':f['listingShape']} for f in report['sourceFailures']],sort_keys=True),flush=True)
 report['listingOutageAssessment']=listing_outage_summary(report['sourcePages'],report['sourceFailures'])
 report['priorityListingCoverage']=[{'date':day.isoformat(),'verifiedMatches':verified_counts.get(day.isoformat(),0),'sourcePageVerified':any(p['sourceDate']==day.isoformat() and (p['matches']>0 or p.get('rawMatches')==0) for p in report['sourcePages']),'conflictingOrRejectedMatches':sum(max(0,p.get('rawMatches',0)-p['matches']) for p in report['sourcePages'] if p['sourceDate']==day.isoformat())} for day in (TODAY,TODAY+dt.timedelta(days=1))]
 print('Priority listing coverage:',json.dumps(report['priorityListingCoverage'],sort_keys=True),flush=True)
 if not fresh:
  error=RuntimeError('No verified fresh listing matches; existing archive retained')
  error.listingOutage=report['listingOutageAssessment']
  error.listingOutage['priorityListingCoverage']=report['priorityListingCoverage']
  print('Tennis listing outage:',json.dumps(error.listingOutage,sort_keys=True),flush=True)
  raise error
 report['listingUnconfirmedTerminal']=0
 for r in fresh.values():
  retain_recovered_event(r,old.get(r['id']),events)
  report['listingUnconfirmedTerminal']+=int(normalize_unverified_terminal(r))
 report['listingTransitions']=listing_transitions(old,fresh)
 # Detail recheck for unresolved/overdue records in refreshed source lists.
 jobs,preserved=unresolved_detail_candidates(fresh,old,NOW)
 report['detailAlreadyVerified']=preserved
 # Retain retry timing separately from score evidence when a listing is reread.
 for r in jobs:
  prior_attempt=old.get(r['id'])
  t=previous_detail_attempt(r,prior_attempt[1],NOW) if prior_attempt and prior_attempt[0]==r['date'] else None
  if t is not None:
   r['evidence']['detailAttemptAt']=t.isoformat()
   previous=old[r['id']]
   proof=previous[1][16]
   if previous[0]==r['date'] and proof.get('detailListingFingerprint')==detail_listing_fingerprint(r):
    r['evidence']['detailListingFingerprint']=proof['detailListingFingerprint']
    r['evidence']['detailLastOutcome']=proof.get('detailLastOutcome')
 event_jobs=[]
 if '--hourly-core' in sys.argv:
  event_jobs,report['eventOnlyPlan']=event_only_jobs(fresh,old,jobs,NOW)
  jobs,report['detailRetryPlan']=select_detail_jobs(jobs,old,NOW,limit=20-len(event_jobs))
 detail_attempts={}
 def check(r):
  r['evidence']['detailAttemptAt']=dt.datetime.now(TZ).isoformat()
  r['evidence']['detailListingFingerprint']=detail_listing_fingerprint(r)
  try:return detail(r),None
  except Exception as e:
   error={'id':r['id'],'url':r['source'],'error':str(e)}
   identity=getattr(e,'identity_evidence',None)
   if isinstance(identity,dict) and identity.get('reason'):error['identityReason']=identity['reason']
   return r,error
 with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
  for r,error in pool.map(check,jobs):
   if error:report['detailFailures'].append(error)
   outcome=detail_outcome(r,error)
   r['evidence']['detailLastOutcome']=outcome
   detail_attempts[r['id']]={'date':r['date'],'category':(r['tournament'].get('gender') or 'unconfirmed')+'-'+r['discipline'],'outcome':outcome}
   fresh[r['id']]=r
 report['eventOnlyRecovery']={'attempted':0,'recovered':0,'unresolved':0,'failed':0,'reasons':{},'attempts':[]}
 event_groups={r['id']:dict(r['tournament']) for r in event_jobs}
 def check_event(r):
  r['evidence']['eventOnlyAttemptAt']=dt.datetime.now(TZ).isoformat()
  diagnostic={}
  try:return r,event_only_detail(r,diagnostic),None,diagnostic.get('reason','unknown')
  except Exception as e:
   identity=getattr(e,'identity_evidence',None)
   return r,False,str(e),'identity_rejected' if isinstance(identity,dict) else 'request_or_parse_failed'
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  for r,recovered,error,reason in pool.map(check_event,event_jobs):
   stats=report['eventOnlyRecovery'];stats['attempted']+=1
   stats['reasons'][reason]=stats['reasons'].get(reason,0)+1
   stats['attempts'].append(event_only_attempt_record(r,event_groups[r['id']],recovered,error,reason))
   r['evidence']['eventOnlyReason']=reason
   if error is not None:
    stats['failed']+=1
    report['detailFailures'].append({'id':r['id'],'url':r['source'],'error':error,'purpose':'event-only'})
   else:stats['recovered' if recovered else 'unresolved']+=1
 report['detailRecovery']=detail_recovery_summary(detail_attempts)
 print('Overdue detail rechecks',len(jobs),'failed',len(report['detailFailures']),flush=True)
 report['eventRecovery']={'recoveredFromDetail':sum(bool(r['evidence'].get('eventRecoverySource')) and not r['evidence'].get('eventRecoveryRetained') for r in fresh.values()),'retainedFromPrior':sum(bool(r['evidence'].get('eventRecoveryRetained')) for r in fresh.values()),'remainingUnlinked':sum(r['tournament'].get('eventIdentity')=='unlinked_source_group' for r in fresh.values())}
 # Documented primary-source correction: retirement cannot be inferred from a partial score.
 correction=fresh.get('te-3364787')
 if correction and [key(p['url']) for p in correction['players']]==['player/khachanov','player/shapovalov'] and correction['setScores']==[[6,3],[6,7],[1,4]]:
  correction.update(status='retired',winner=1)
  correction['evidence'].update(statusCode='RETIRED',primarySource='https://www.tenniscanada.com/news/pro-tennis/2026/shapovalov-retires-in-paris-masters-opener',primaryVerifiedOn='2026-11-09',reason='Tennis Canada confirms Shapovalov retired and Khachanov advanced; partial score is not the winner evidence')
 # Remove only source-confirmed moved IDs from the old day; never delete match history.
 for doc in docs.values():doc['matches']=[r for r in doc['matches'] if r[0] not in fresh]
 report['detailFieldReuse']={'observations':sum(bool(r.get('_freshDetailFields')) for r in fresh.values()),'mergedMatches':0,'additionalFields':0}
 for r in fresh.values():
  date=r['date'];doc=docs.setdefault(date,{'date':date,'matches':[],'events':{},'players':{}});event=r['tournament'];ek=key(event['url']);doc['events'][ek]=retain_dated_event_metadata(event,doc['events'].get(ek),events.get(ek))
  ks=[key(p['url']) for p in r['players']];prior=old.get(r['id'],(None,None))[1]
  for k,p in zip(ks,r['players']):
   saved=dict(players.get(k,{}) or {});saved.update(url=p['url'])
   if event.get('gender') in ('men','women','mixed') or not saved.get('gender'):saved['gender']=event['gender']
   if not clean_name(saved.get('name')):saved['name']=p['name']
   if not clean_name(saved.get('name')):raise ValueError('Refusing to write match with missing source participant name: '+r['id'])
   doc['players'][k]=saved
  retain_verified_terminal(r,prior)
  restore_verified_round(r,prior)
  evidence=dict(r['evidence']);evidence['participantKeys']=ks;evidence['freshPrices']=list(r['prices']);evidence['matchLocalDate']=date
  row=[r['id'],r['time'],ek,*ks,r['status'],r['winner'],r['score'],r['prices'],r['round'],r['discipline'],r['dateBasis'],r['sourceDate'],[],[],event['gender'],evidence]
  retain_match_metadata(row,old.get(r['id']))
  prior_fields=set((row[16].get('matchFields') or {}).keys())
  if apply_fresh_detail_fields(row,r):
   report['detailFieldReuse']['mergedMatches']+=1
   report['detailFieldReuse']['additionalFields']+=len((set(row[16]['matchFields'])-prior_fields)&{'surface','venue','round','startCandidateUtc'})
  if row[5] in ('scheduled','live','unconfirmed') and overdue(date,row[1]):row[5]='unconfirmed';row[6]=None;row[16]['reason']='Start passed by more than 6 hours; fresh source/detail did not verify final state';row[16]['statusCode']='UNCONFIRMED'
  doc['matches'].append(row)
 # Repair archive names from exact saved profile identities only, and flag every old pending state.
 names={}
 for d in docs.values():
  for k,p in d['players'].items():
   if clean_name(p.get('name')):names[k]=p['name']
 for date,doc in docs.items():
  for row in doc['matches']:
   if len(row)<17:row.extend([None]*(17-len(row)))
   for side,k in enumerate(row[3:5]):
    p=doc['players'].setdefault(k,{'url':BASE+'/'+k+'/'})
    if not clean_name(p.get('name')) and k in names:p['name']=names[k]
    if not clean_name(p.get('name')):report['nameIssues'].append({'date':date,'id':row[0],'side':side+1,'key':k})
   if row[5] in ('scheduled','live','unconfirmed') and overdue(date,row[1]):
    row[5]='unconfirmed';row[6]=None
    evidence=row[16] or {};evidence.update(statusCode='UNCONFIRMED',reason=evidence.get('reason') or 'Overdue archive entry requires fresh source verification');row[16]=evidence
    report['unresolved'].append({'date':date,'id':row[0],'source':BASE+'/match-detail/?id='+row[0].removeprefix('te-'),'freshlyChecked':row[0] in fresh,'listingObservedThisRun':row[0] in fresh,'detailAttemptedThisRun':row[0] in detail_attempts,'detailOutcomeThisRun':detail_attempts.get(row[0],{}).get('outcome')})
   if row[5] in ('cancelled','postponed'):row[6]=None
   if row[6] not in (None,1,2):raise ValueError('Invalid winner '+row[0])
   if len(row[8])!=2 or any(v is not None and (not isinstance(v,(int,float)) or v<=1) for v in row[8]):raise ValueError('Invalid A/B odds '+row[0])
   if row[2] not in doc['events']:raise ValueError('Missing event '+row[0])
  if len(doc['matches'])!=len({r[0] for r in doc['matches']}):raise ValueError('Duplicate daily match ID')
 # Enrichment is useful but must not block the core result refresh on failing providers.
 changed_docs=[docs[day] for day in sorted({r['date'] for r in fresh.values()})]
 metadata=runpy.run_path(str(ROOT/'scripts/enrich-daily.py'))
 try:
  if '--fast' not in sys.argv:metadata['enrich'](changed_docs)
  # The normal scheduled workflow always passes --fast; enrich tournament
  # fields independently within a small source budget even on that path.
  report['tournamentMetadataRecovery']=metadata['hourly_metadata'](list(docs.values()),NOW)
 except Exception as e:report.setdefault('enrichmentErrors',[]).append(str(e))
 report['itfTitleCodeRecovery']={'eventDayRecords':0}
 for date,doc in docs.items():
  # Correct independent tour levels on stored event metadata without changing match IDs or results.
  for event in doc['events'].values():
   explicit=S['explicit_independent_level'](event)
   if explicit and event.get('level')!=explicit:
    event.setdefault('sourceLevel',event.get('level'));event['level']=explicit
   report['itfTitleCodeRecovery']['eventDayRecords']+=int(enrich_explicit_itf_sublevel(event))
  if before.get(date)!=encode(doc):
   doc.update(asOf=TODAY.isoformat(),updatedAt=STAMP);doc['matches'].sort(key=lambda r:(r[1] or '99:99',r[2],r[0]));atomic(OUT/'dates'/(date+'.json.gz'),gzip.compress(encode(doc),mtime=0))
  rows=doc['matches'];index['dates'][date]={'matches':len(rows),'priced':sum(listing_pair_state(r[8]) is True for r in rows),'tournaments':len({r[2] for r in rows})}
 # Count actual archived records by tour and format; a missing category is
 # not evidence of zero matches worldwide. No additional source calls.
 years=sorted({day[:4] for day in docs})
 level_report={'generatedAt':STAMP,'date':TODAY.isoformat(),'basis':'TennisExplorer retained dated match records only; pricedAB requires a valid stored pair; listingAB is the last recorded source listing pair, not guaranteed fresh; supplemental MoviOdds excluded; no worldwide coverage claim','today':level_counts([docs[TODAY.isoformat()]] if TODAY.isoformat() in docs else []),'todayListingTimeCoverage':listing_time_coverage(docs.get(TODAY.isoformat(),{})),'years':{y:level_counts([d for day,d in docs.items() if day.startswith(y)]) for y in years}}
 level_report['itfSublevels']={'basis':'Explicit gender-compatible ITF edition codes; all other ITF records remain unconfirmed','today':itf_sublevel_counts([docs[TODAY.isoformat()]] if TODAY.isoformat() in docs else []),'years':{y:itf_sublevel_counts([d for day,d in docs.items() if day.startswith(y)]) for y in years}}
 atomic(OUT/'level-coverage.json',encode(level_report))
 assert original_dates<=set(docs)
 update_freshness(index,report['sourcePages'],STAMP,TODAY.isoformat())
 report['sourceFailover']=source_failover_status(report['sourcePages'],report['sourceFailures'],
  [d.isoformat() for d in dates],{d:len(doc['matches']) for d,doc in docs.items()},TODAY.isoformat())
 index.update(timezone='Asia/Bangkok',dates=dict(sorted(index['dates'].items())))
 report.update(finishedAt=dt.datetime.now(TZ).isoformat(),freshMatches=len(fresh),overdueDetailsRechecked=len(jobs),archiveDaysAfter=len(docs),archiveMatches=sum(len(d['matches']) for d in docs.values()),today={'date':TODAY.isoformat(),'matches':len(docs.get(TODAY.isoformat(),{}).get('matches',[]))},status='partial' if report['sourceFailures'] or report['detailFailures'] or report['nameIssues'] or report['listingIdentityAudit']['conflicts'] else 'updated')
 atomic(OUT/'reconciliation-report.json',encode(report));atomic(OUT/'index.json',encode(index))
 print(json.dumps({k:report[k] for k in ['status','freshMatches','overdueDetailsRechecked','archiveDaysAfter','archiveMatches','today']},ensure_ascii=False),flush=True)
 if '--hourly-core' not in sys.argv:
  # Bounded career-high import uses explicit source ranks/dates and retains prior evidence.
  try:
   result=subprocess.run([sys.executable,str(ROOT/'scripts/refresh-career-high.py')],timeout=120,capture_output=True,text=True)
   print('CAREER HIGHS',result.returncode,result.stdout[-300:],flush=True)
  except subprocess.TimeoutExpired:print('Career highs timed out; retained verified data',flush=True)
 # Preserve the existing supplementary updaters; bound each so daily data can publish.
 if '--skip-supplemental' not in sys.argv and '--fast' not in sys.argv:
  report['supplementalResults']=[]
  for script in ['refresh-players.py','refresh-entries.py','refresh-set-details.py']:
   try:
    result=subprocess.run([sys.executable,str(ROOT/'scripts'/script)],timeout=100,capture_output=True,text=True)
    print(script,result.stdout[-1600:],flush=True)
    report['supplementalResults'].append({'script':script,'success':result.returncode==0,'summary':result.stdout[-1600:],'error':result.stderr[-400:] if result.returncode else None})
    if result.returncode:print('SUPPLEMENTAL UPDATE FAILED',script,result.stderr[-400:],flush=True)
   except subprocess.TimeoutExpired:
    report['supplementalResults'].append({'script':script,'success':False,'error':'Time budget exceeded; previously saved data retained'})
    print('SUPPLEMENTAL UPDATE INCOMPLETE',script,'time limit; retained prior data',flush=True)
 atomic(OUT/'reconciliation-report.json',encode(report))
 runpy.run_path(str(ROOT/'scripts/audit-daily.py'))['audit']()
 if '--hourly-core' in sys.argv:
  runpy.run_path(str(ROOT/'scripts/validate-import.py'))
  return report
 try:
  result=subprocess.run([sys.executable,str(ROOT/'scripts/refresh-current-doubles-rankings.py')],timeout=100,capture_output=True,text=True)
  print('CURRENT DOUBLES RANKS',result.returncode,result.stdout[-600:],flush=True)
 except subprocess.TimeoutExpired:print('Current doubles ranking source timed out; retained verified publications',flush=True)
 runpy.run_path(str(ROOT/'scripts/refresh-historical-rankings.py'))['apply']()
 runpy.run_path(str(ROOT/'scripts/reconcile-independent-results.py'))['reconcile']()
 if '--fast' not in sys.argv:runpy.run_path(str(ROOT/'scripts/verify-terminal-scores.py'))['refresh'](True)
 runpy.run_path(str(ROOT/'scripts/repair-coverage.py'))['repair'](False)
 runpy.run_path(str(ROOT/'scripts/sync-published-history.py'))['sync']()
 runpy.run_path(str(ROOT/'scripts/refresh-entries.py'))['refresh']()
 runpy.run_path(str(ROOT/'scripts/track-tournament-recordings.py'))['track']()
 runpy.run_path(str(ROOT/'scripts/validate-import.py'))
 runpy.run_path(str(ROOT/'scripts/finalize-coverage-report.py'))['finalize']()
 # Team data remains separate from singles. Optional metrics cannot block verified results.
 try:
  result=subprocess.run([sys.executable,str(ROOT/'scripts/refresh-official-event-stats.py'),'--recent'],timeout=100,capture_output=True,text=True)
  print('RECENT OFFICIAL STATS',result.returncode,result.stdout[-600:],result.stderr[-300:] if result.returncode else '',flush=True)
 except subprocess.TimeoutExpired:print('Recent official stats timed out; retained saved records',flush=True)
 runpy.run_path(str(ROOT/'scripts/build-doubles.py'))['build']()
 runpy.run_path(str(ROOT/'scripts/build-careers.py'))['build']()
 try:
  result=subprocess.run([sys.executable,str(ROOT/'scripts/refresh-singles-publications.py')],timeout=100,capture_output=True,text=True);print('SINGLES PUBLICATIONS',result.returncode,result.stdout[-600:],flush=True)
 except subprocess.TimeoutExpired:print('Singles publication check timed out; retained verified publications',flush=True)
 runpy.run_path(str(ROOT/'scripts/enrich-directory-hands.py'))['enrich']()
 try:
  result=subprocess.run([sys.executable,str(ROOT/'scripts/refresh-ranking-history.py')],timeout=90,capture_output=True,text=True);print('RANKING HISTORY',result.returncode,result.stdout[-500:],flush=True)
 except subprocess.TimeoutExpired:print('Ranking calendar check timed out; retained verified publications',flush=True)
 try:
  result=subprocess.run([sys.executable,'-c',"import runpy;runpy.run_path('scripts/enrich-ranking-portraits.py')['enrich']()"],cwd=ROOT,timeout=70,capture_output=True,text=True);print('RANKING PORTRAITS',result.returncode,result.stdout[-300:],flush=True)
 except subprocess.TimeoutExpired:print('Portrait refresh timed out; retained verified photos',flush=True)
 runpy.run_path(str(ROOT/'scripts/build-singles-directory.py'))['build']()
 try:
  result=subprocess.run([sys.executable,str(ROOT/'scripts/refresh-official-rank-movement.py')],timeout=55,capture_output=True,text=True);print('WTA MOVEMENT',result.returncode,result.stdout[-300:],flush=True)
 except subprocess.TimeoutExpired:print('Official movement refresh timed out; retained verified dated evidence',flush=True)
 runpy.run_path(str(ROOT/'scripts/build-ranking-history.py'))['build']()
 runpy.run_path(str(ROOT/'scripts/refresh-doubles-portraits.py'))['refresh']()
 runpy.run_path(str(ROOT/'scripts/bind-doubles-stats.py'))['bind']()
 runpy.run_path(str(ROOT/'scripts/compress-static-stats.py'))['compress']()
 try:
  result=subprocess.run([sys.executable,str(ROOT/'scripts/refresh-market-odds.py')],timeout=180,capture_output=True,text=True);print('BOOKMAKER MARKETS',result.returncode,result.stdout[-600:],flush=True)
 except subprocess.TimeoutExpired:print('Market refresh timed out; retained last verified bookmaker quotes',flush=True)
 runpy.run_path(str(ROOT/'scripts/build-odds-history.py'))['build']()
 runpy.run_path(str(ROOT/'scripts/write-update-health.py'))['build']()
 runpy.run_path(str(ROOT/'scripts/check-hosting-size.py'))
 return report
if __name__=='__main__':
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('daily-writer')as acquired:
  if not acquired:print('Skipped: another daily writer is active',flush=True);sys.exit(0)
  try:
   result=refresh();atomic(OUT/'last-attempt.json',encode({'startedAt':STAMP,'finishedAt':dt.datetime.now(TZ).isoformat(),'status':result['status'],'freshMatches':result['freshMatches'],'sourceFailures':len(result['sourceFailures'])}))
  except Exception as e:
   failure={'startedAt':STAMP,'finishedAt':dt.datetime.now(TZ).isoformat(),'status':'failed','error':str(e)}
   if isinstance(getattr(e,'listingOutage',None),dict):failure['listingOutage']=e.listingOutage
   atomic(OUT/'last-attempt.json',encode(failure));raise
