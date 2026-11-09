"""Audit all archived matches and preserve evidence/identity before publication."""
import collections,datetime as dt,gzip,io,json,pathlib,re,runpy,subprocess,tarfile,os
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/daily';S=runpy.run_path(str(ROOT/'scripts/explorer-data.py'));TZ=ZoneInfo('Asia/Bangkok')
def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
def atomic(path,body):
 t=path.with_name(path.name+'.tmp');t.write_bytes(body);os.replace(t,path)
VERIFIED_RESULTS={r['id']:r for r in json.loads((ROOT/'scripts/verified-daily-results.json').read_text())}
def apply_verified_evidence(row,date,rules=None):
 rules=rules if rules is not None else [VERIFIED_RESULTS.get(row[0])]
 for rule in rules:
  if rule is None:continue
  if row[0]!=rule['id'] or date!=rule['date']:continue
  keys=row[3:5];expected=rule['participantKeys']
  if keys!=expected and keys!=expected[::-1]:continue
  pairs=[[int(a),int(b)] for a,b in re.findall(r'(\d+)-(\d+)',row[7] or '')]
  expected_pairs=rule['setScores'] if keys==expected else [pair[::-1] for pair in rule['setScores']]
  if pairs!=expected_pairs:continue
  winner=keys.index(rule['winnerKey'])+1 if rule['winnerKey'] else None
  row[5]=rule['status'];row[6]=winner
  if len(row)<17:row.extend([None]*(17-len(row)))
  proof=row[16] or {};proof.update(statusCode=S['STATUS_CODES'][rule['status']],primarySource=rule['source'],checkedAt=rule['verifiedAt'],reason=rule['reason'],participantKeys=keys)
  row[16]=proof
  if rule.get('ranks'):
   ranks=list(row[13] or []);ranks=(ranks+[None,None])[:2]
   for side,key in enumerate(keys):
    if key in rule['ranks']:ranks[side]=rule['ranks'][key]
   row[13]=ranks;proof['rankingSource']=rule['source'];proof['rankingDate']=rule['date']
  return {'id':row[0],'status':row[5],'winner':row[6],'source':rule['source'],'verifiedAt':rule['verifiedAt']}
 return None

def published_rank_for_day(player,date,today):
 rank=player.get('rank')
 return rank if date==today==player.get('rankDate') and isinstance(rank,int) and rank>0 else None

def audit():
 now=dt.datetime.now(TZ);stamp=now.isoformat();index=json.loads((OUT/'index.json').read_text());documents={};all_ids=set();issues=[];corrected=[];pending=collections.Counter();stats=collections.Counter();dated_ranks_updated=0;future={'women':{},'men':{}};evidence_corrections=[]
 registry=json.loads((OUT/'upcoming-registry.json').read_text());identities={};roster_status=json.loads((ROOT/'dist/roster-status.json').read_text())
 for gender,file,decl in [('women','players.js','players'),('men','male-data.js','malePlayers')]:
  match=re.search(r'const '+decl+r'=(.*?);(?:\n|$)',(ROOT/'dist'/file).read_text())
  for p in json.loads(match[1]):
   for url in [p.get('explorerUrl'),p.get('profileUrl')]:
    if str(url).startswith(S['BASE']+'/player/'):
     identities[url.removeprefix(S['BASE']).strip('/')]=(p,gender)
 for file in sorted((OUT/'dates').glob('*.json.gz')):
  data=json.loads(gzip.decompress(file.read_bytes()));before=encode(data);date=data['date']
  for row in data['matches']:
   correction=apply_verified_evidence(row,date)
   if correction:evidence_corrections.append(correction)
   assert row[0] not in all_ids,'Duplicate ID across dates: '+row[0]
   all_ids.add(row[0]);stats['matches']+=1
   assert all(isinstance(data['players'].get(k,{}).get('name'),str) and data['players'][k]['name'].strip() for k in row[3:5]),'Missing participant name: '+row[0]
   assert row[6] in (None,1,2) and len(row[8])==2
   assert all(v is None or isinstance(v,(int,float)) and v>1 for v in row[8])
   proof=row[16] if len(row)>16 and row[16] else {}
   if proof.get('participantKeys'):assert proof['participantKeys']==row[3:5],'A/B source identity mismatch'
   if proof.get('freshPrices'):
    for i,p in enumerate(proof['freshPrices']):
     if p is not None:assert row[8][i]==p,'Fresh price side mismatch'
   event=data['events'][row[2]];pairs=[[int(a),int(b)] for a,b in re.findall(r'(\d+)-(\d+)',row[7] or '')];men=(row[15] if len(row)>15 else event.get('gender'))=='men';bestof=5 if men and row[10]!='doubles' and 'qualification' not in event.get('url','') and any(s in event.get('title','').lower() for s in ['wimbledon','australian open','french open','us open']) else 3
   invalid_final=row[5]=='completed' and S['complete_score'](pairs,bestof)!=row[6]
   overdue=False
   if row[5] in ('live','scheduled','unconfirmed'):
    start=dt.datetime.fromisoformat(date+'T'+(row[1] or '23:59')).replace(tzinfo=TZ);overdue=now-start>dt.timedelta(hours=6)
   if invalid_final or overdue:
    if invalid_final or row[5]!='unconfirmed':corrected.append({'id':row[0],'date':date,'reason':'inconsistent historical final score' if invalid_final else 'more than six hours after start'})
    row[5]='unconfirmed';row[6]=None
    if len(row)<17:row.extend([None]*(17-len(row)))
    proof.update(statusCode='UNCONFIRMED',reason=proof.get('reason') or ('Historical final score is incomplete/inconsistent; fresh result evidence required' if invalid_final else 'Unverified more than six hours after start'));row[16]=proof
   if row[5]=='completed':assert row[6] in (1,2)
   if row[5]=='unconfirmed':pending[date]+=1
   stats[row[5]]+=1
   # Exact TennisExplorer URL identity only; unknown IDs remain source profile links.
   if date>=now.date().isoformat():
    for side,k in enumerate(row[3:5]):
     if k in identities:
      player,gender=identities[k];data['players'][k].update(id=player['id'],gender=gender)
      if player.get('rankDate') and player.get('rankDate')<=date:data['players'][k].update(rank=player.get('rank'),rankDate=player['rankDate'])
      day_rank=published_rank_for_day(player,date,now.date().isoformat())
      if day_rank is not None:
       ranks=(list(row[13] or [])+[None,None])[:2]
       if ranks[side]!=day_rank:dated_ranks_updated+=1
       ranks[side]=day_rank;row[13]=ranks
       if len(row)<17:row.extend([None]*(17-len(row)))
       rank_proof=row[16] or {};rank_proof.setdefault('matchDateRankings',{})[k]={'rank':day_rank,'date':date,'source':roster_status[gender]['source']};row[16]=rank_proof
      for attr in ['birthDate','country']:
       if not data['players'][k].get(attr) and player.get(attr):data['players'][k][attr]=player[attr]
    if row[5] in ('scheduled','live','unconfirmed'):
     for k in row[3:5]:
      player=data['players'][k];gender=player.get('gender') or event.get('gender')
      if player.get('id') and gender in future:future[gender].setdefault(str(player['id']),[]).append([date,row])
    registry['players'].update(data['players']);registry['events'].update(data['events'])
   assert row[2] in data['events']
  if before!=encode(data):data['updatedAt']=stamp;atomic(file,gzip.compress(encode(data),mtime=0))
  assert len(data['matches'])==index['dates'][date]['matches'];documents[date]=data
 # A plain current-day readback endpoint mirrors the compressed data; preserve old endpoints.
 for date,data in documents.items():
  plain=OUT/'dates'/(date+'.json')
  if date==now.date().isoformat() or plain.exists():atomic(plain,encode(data))
 # Compare complete source history with HEAD; IDs may move dates but never disappear.
 old_ids=set();old_dates=set();archive=subprocess.check_output(['git','archive','HEAD','dist/daily/dates'],cwd=ROOT)
 with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
  for member in tar:
   if member.isfile() and member.name.endswith('.json.gz'):
    data=json.loads(gzip.decompress(tar.extractfile(member).read()));old_dates.add(data['date']);old_ids.update(r[0] for r in data['matches'])
 assert old_dates<=set(documents) and old_ids<=all_ids,'Refusing to publish loss of history'
 reportpath=OUT/'reconciliation-report.json';report=json.loads(reportpath.read_text());report.update(archiveAuditAt=stamp,archiveValidation={'days':len(documents),'uniqueMatches':len(all_ids),'preservedPreviousMatches':len(old_ids),'removedMatches':0,'duplicates':0,'missingParticipantNames':0,'freshABMappingErrors':0,'currentDayRankCellsUpdated':dated_ranks_updated,'states':dict(stats),'pendingByDate':dict(sorted(pending.items())),'reclassifiedInvalidOrOverdue':corrected});report['unresolvedCount']=sum(pending.values());report['verifiedEvidenceCorrections']=evidence_corrections
 report['status']='updated_with_unresolved' if report['unresolvedCount'] else report['status']
 index['statusCodes']=S['STATUS_CODES'];index['updatedAt']=stamp;atomic(OUT/'index.json',encode(index));registry['asOf']=now.date().isoformat();registry['updatedAt']=stamp
 atomic(OUT/'upcoming-registry.json',encode(registry));atomic(OUT/'upcoming.json',encode(future));atomic(reportpath,encode(report))
 # Complete any verified supplemental record writes interrupted by provider time limits.
 statdir=ROOT/'dist/set-details';statindex=statdir/'index.json';si=json.loads(statindex.read_text());recovered=0
 for file in (statdir/'matches').glob('*.json'):
  r=json.loads(file.read_text())
  if r['id'] not in si['matches'] and r.get('periods') and len(r.get('names',[]))==2:si['matches'][r['id']]={k:v for k,v in r.items() if k!='periods'};recovered+=1
 if recovered:si['updatedAt']=stamp;atomic(statindex,encode(si))
 print(json.dumps({'archiveDays':len(documents),'uniqueMatches':len(all_ids),'historyRemoved':0,'missingNames':0,'reclassified':len(corrected),'pending':sum(pending.values()),'supplementalRecordsRecovered':recovered,'futurePlayers':{g:len(p) for g,p in future.items()}},ensure_ascii=False),flush=True)
 return report
if __name__=='__main__':audit()
