"""Project independently matched, current MoviOdds badminton winner pairs to daily board.
Read-only archive; no network. Never create fixtures, quotes, timestamps or mixed pairs.
"""
import collections,datetime as dt,gzip,json,pathlib,tempfile,runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TH=ZoneInfo('Asia/Bangkok')
QUALITY=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
def instant(v):
 try:
  t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
  return t.astimezone(dt.timezone.utc) if t.tzinfo else None
 except (ValueError,TypeError,AttributeError):return None
def valid(v):return type(v) in (int,float) and 1<v<100000
def binding(row):return {k:row.get(k) for k in ('id','aId','bId','start')}
def eligible_fixture(row,now):
 # The retained quote and external archive paths share the same gate.
 if row.get('status') not in ('scheduled','live') or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return False
 if not all(isinstance(v,str) and v.strip() and v.strip().casefold() not in ('none','null','0','-1','-2','unknown','tbd','tba') for v in binding(row).values()) or row['aId']==row['bId']:return False
 links=row.get('alsoReportedBy',[])
 if not isinstance(links,list) or any(not isinstance(x,dict) or x.get('mappingConflict') for x in links):return False
 start=instant(row.get('start'))
 return bool(start and (row['status']!='scheduled' or start>now))
def pairs(rows,records,now,diagnostics=None):
 rejected=collections.Counter();group_rejected=collections.Counter();ambiguous=0
 counts=collections.Counter(r.get('id') for r in rows)
 active={r['id']:r for r in rows if counts[r.get('id')]==1 and eligible_fixture(r,now)}
 groups=collections.defaultdict(lambda:collections.defaultdict(set));disputed=set()
 for q in records:
  if not isinstance(q,dict):rejected['invalid_record']+=1;continue
  if q.get('provider')!='MoviOdds' or q.get('market')!='moneyline' or q.get('unit')!='winner' or q.get('line') not in ('',None):rejected['other_provider_or_market']+=1;continue
  if q.get('observationBasis')!='market_polled_at':rejected['unverified_observation_basis']+=1;continue
  row=active.get(q.get('matchId'))
  if not row:rejected['no_eligible_fixture']+=1;continue
  if q.get('dailyBinding')!=binding(row) or (q.get('a'),q.get('b'))!=(row.get('a'),row.get('b')) or q.get('originalSupplementalMatchId'):rejected['identity_binding']+=1;continue
  start=instant(row.get('start'));t=instant(q.get('checkedAt'));download=instant(q.get('downloadedAt'));quoted=instant(q.get('quotedAt'))
  if not start or not t or not download or not quoted or not quoted<=t<=download<=now or not 0<=(now-t).total_seconds()<=3600:rejected['invalid_or_stale_time']+=1;continue
  phase=q.get('phase')
  if row['status']=='scheduled':
   if not now<start or phase!='source_display' or q.get('period')!='match':rejected['phase_mismatch']+=1;continue
   stage='prematch'
  else:
   if phase!='live' or q.get('period')!='match-inplay' or t<start:rejected['phase_mismatch']+=1;continue
   stage='live'
  if q.get('source')!='https://moviodds.com/odds?sport=badminton' or q.get('bookmaker')!='bet365' or not q.get('sourceMatchId') or not q.get('sourceSelectionId') or not q.get('sourceMarketGroupId') or any(str(q.get(k)).strip().lower() in ('none','null','0','unknown','') for k in ('sourceMatchId','sourceSelectionId','sourceMarketGroupId')):rejected['source_book_or_selection_identity']+=1;continue
  key=(row['id'],str(q['sourceMatchId']),str(q['sourceMarketGroupId']),t,download,stage)
  # A contradictory observation for the same exact source snapshot
  # invalidates the entire pair, even if a duplicate claims verification.
  if q.get('identityVerified') is False or q.get('sameBookmaker') is False or q.get('sourceConflicts') or q.get('conflict'):
   disputed.add(key);rejected['explicit_identity_conflict']+=1;continue
  if not QUALITY['phase_compatible'](row,q):disputed.add(key);rejected['phase_mismatch']+=1;continue
  if not valid(q.get('price')) or q.get('selection') not in ('A','B'):rejected['invalid_price_or_side']+=1;continue
  groups[key][q['selection']].add((q['price'],str(q['sourceSelectionId']),quoted))
 candidates=collections.defaultdict(list)
 for (mid,sid,group,t,download,stage),sides in groups.items():
  if (mid,sid,group,t,download,stage) in disputed:group_rejected['disputed_observation']+=1;continue
  if set(sides)!={'A','B'}:group_rejected['incomplete_pair']+=1;continue
  if any(len(v)!=1 for v in sides.values()):group_rejected['conflicting_side']+=1;continue
  a,b=[next(iter(sides[s])) for s in ('A','B')]
  if a[1]==b[1]:group_rejected['duplicate_selection_id']+=1;continue
  quote={'market':'match_winner','phase':stage,'stage':stage,'checkedAt':t.isoformat(),'provider':'MoviOdds','source':'https://moviodds.com/odds?sport=badminton','sameBookmaker':True,'identityVerified':True,'sourceMatchId':sid,'sourceMarketGroupId':group,'rowBinding':binding(active[mid]),'observationBasis':'market_polled_at','dailyArchiveBridge':True,'sides':[{'bookmaker':'bet365','price':v[0]} for v in (a,b)]}
  candidates[mid].append(quote)
 out={}
 for mid,quotes in candidates.items():
  latest=max(instant(q['checkedAt']) for q in quotes)
  newest=[q for q in quotes if instant(q['checkedAt'])==latest]
  if len({(q['sourceMatchId'],q['sourceMarketGroupId'],tuple(s['price'] for s in q['sides'])) for q in newest})==1:out[mid]=newest[0]
  else:ambiguous+=1
 if diagnostics is not None:diagnostics.update({'archiveRecords':len(records),'eligibleFixtures':len(active),'rejectedRecords':dict(rejected),'rejectedGroups':dict(group_rejected),'ambiguousFixtures':ambiguous,'candidateGroups':sum(len(v) for v in candidates.values())})
 return out
def stored_pair(row,now):
 # Recover only a complete, explicitly bound, fresh pair already on this
 # exact fixture. Do not promote loose legacy quotes or historical prices.
 if not eligible_fixture(row,now):return None
 start=instant(row.get('start'))
 candidates=[]
 for q in row.get('priceQuotes',[]) or []:
  if not isinstance(q,dict) or q.get('provider') not in ('Scores24','MoviOdds') or 'rowBinding' not in q:continue
  if not QUALITY['row_binding_matches'](row,q) or QUALITY['quote_state'](q,now)!='fresh' or not QUALITY['phase_compatible'](row,q):continue
  stage='live' if row['status']=='live' else 'prematch'
  if q.get('stage')!=stage or q.get('sameBookmaker') is not True:continue
  stamp=instant(q['checkedAt'])
  if stage=='live' and stamp<start:continue
  candidates.append(q)
 if not candidates:return None
 newest=max(instant(q['checkedAt']) for q in candidates)
 same=[q for q in candidates if instant(q['checkedAt'])==newest]
 keys={(q['provider'],q.get('source'),tuple((v['bookmaker'],v['price']) for v in q['sides'])) for q in same}
 return same[0] if len(keys)==1 else None

def apply(doc,archive,now):
 if doc.get('sport')!='badminton' or (archive is not None and (archive.get('sport')!='badminton' or doc.get('date')!=archive.get('date'))):raise ValueError('Snapshot identity mismatch')
 archive_available=archive is not None
 records=archive['records'] if archive_available else []
 # Exclude repeated IDs across the entire document, even when one row
 # has a conflicting date. Never project a pair onto a different date.
 rows=[r for r in doc['matches'] if isinstance(r,dict)]
 counts=collections.Counter(r.get('id') for r in rows)
 eligible=[r for r in rows if r.get('date')==doc['date'] and counts[r.get('id')]==1 and eligible_fixture(r,now)]
 before=sum(QUALITY['selected_quote_state'](r,now)=='fresh' for r in eligible)
 diagnostics={};recovered=pairs(eligible,records,now,diagnostics);changed=0;retained=0;updated=filled=refreshed=0
 diagnostics['duplicateFixtureIds']=sum(v>1 for v in counts.values())
 stored_recovered=0;updated_providers=collections.Counter();candidate_ids=set(recovered)
 for row in rows:
  if row.get('date')!=doc['date'] or counts[row.get('id')]!=1:continue
  q=recovered.get(row.get('id'))
  # Existing canonical quote history is an independent recovery path.
  saved=stored_pair(row,now)
  if saved and (not q or instant(saved['checkedAt'])>instant(q['checkedAt'])):
   q=saved
   from_stored=True
  else:from_stored=False
  if not q:continue
  candidate_ids.add(row['id'])
  old=row.get('priceInfo');old=old if isinstance(old,dict) else {};t=instant(old.get('checkedAt'))
  # Keep a newer selected observation only when the same quality validator
  # accepts its source, binding, displayed pair, phase and observation time.
  verified=QUALITY['selected_quote_state'](row,now) in ('fresh','stale')
  compatible=QUALITY['phase_compatible'](row,old)
  quotes=row.get('priceQuotes');quotes=quotes if isinstance(quotes,list) else []
  if q not in quotes:
   row['priceQuotes']=[x for x in quotes if not (isinstance(x,dict) and x.get('dailyArchiveBridge') is True and x.get('provider')=='MoviOdds' and x.get('stage')==q['stage'])]+[q];changed+=1
  if verified and compatible and t and instant(q['checkedAt'])<=t<=now and old.get('observationBasis')!='last_price_change':retained+=1;continue
  if row.get('priceInfo')!=q or row.get('prices')!=[x['price'] for x in q['sides']]:
   row['priceInfo']=q;row['prices']=[x['price'] for x in q['sides']];row['priceCheck']={'status':'ok','source':q['source'],'checkedAt':q['checkedAt']};changed+=1;updated+=1
   updated_providers[q['provider']]+=1
   if from_stored:stored_recovered+=1
   if verified and compatible:refreshed+=1
   else:filled+=1
 after=sum(QUALITY['selected_quote_state'](r,now)=='fresh' for r in eligible)
 n=len(eligible);target=(9*n+9)//10
 coverage=dict(eligible=n,before=before,after=after,beforePct=round(100*before/n,2) if n else None,afterPct=round(100*after/n,2) if n else None,targetCount=target,additionalTo90=max(0,target-after),targetMet=after>=target if n else None)
 return {'archiveAvailable':archive_available,'verifiedPairCoverage':coverage,'eligiblePairs':len(recovered),'changes':changed,'newerRetained':retained,'updatedMatches':updated,'storedPairRecovered':stored_recovered,'candidateMatches':len(candidate_ids),'updatedByProvider':dict(updated_providers),'filledMatches':filled,'refreshedMatches':refreshed,'priceDiagnostics':diagnostics}
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def main():
 now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TH).date();health={'checkedAt':now.isoformat(),'dates':{}}
 for n in range(3):
  day=(today+dt.timedelta(days=n)).isoformat()
  daily=ROOT/'dist/sports-daily/badminton'/(day+'.json.gz');archive=ROOT/'dist/odds-history/badminton'/(day+'.json.gz')
  if not daily.exists():
   health['dates'][day]={'status':'daily_missing'};continue
  doc=read(daily);result=apply(doc,read(archive) if archive.exists() else None,now)
  if result['changes']:
   blob=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
   with tempfile.NamedTemporaryFile(dir=daily.parent,delete=False) as f:
    p=pathlib.Path(f.name);f.write(blob)
   try:p.replace(daily)
   finally:p.unlink(missing_ok=True)
  health['dates'][day]={'status':'checked' if result['archiveAvailable'] else 'archive_missing_stored_quotes_checked','fixtures':len(doc['matches']),**result}
  print(json.dumps({'date':day,**result}),flush=True)
 report=ROOT/'dist/sports-daily/badminton-archive-bridge-health.json';tmp=report.with_suffix('.tmp')
 tmp.write_text(json.dumps(health,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(report)
if __name__=='__main__':
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer') as acquired:
  if acquired:main()
  else:print('Skipped: another sports writer is active',flush=True)
