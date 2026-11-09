"""Resolve pending singles using explicit finished results from the original history.
Match source profile URLs, ordered set scores, a bounded event date and one winner.
No winner is inferred from an overdue fixture or an unfinished set.
"""
import urllib.parse,collections,datetime as dt,gzip,json,pathlib,re,runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';OUT=DIST/'daily'
complete=runpy.run_path(str(ROOT/'scripts/explorer-data.py'))['complete_score']
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def declarations(p):return {k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',p.read_text())}
def pairs(score):return tuple((int(a),int(b)) for a,b in re.findall(r'(?<!\d)(\d+)-(\d+)(?!\d)',score))
def match_result(row,source,gender,event):
 """A normal result must have a complete score; a RET flag is explicit evidence."""
 if source not in ('TennisMyLife','stored_native_history'):return None
 if row[9]=='R':return 'retired'
 qualifying=bool(re.fullmatch(r'Q[1-4]',row[4] or ''))
 bestof=5 if gender=='men' and event.get('level')=='Grand Slam' and not qualifying else 3
 score=pairs(row[8]);winner=complete([list(p) for p in score],bestof)
 return 'completed' if winner==1 else None # Stored history scores are winner-oriented.
def reconcile():
 country_codes=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
 country=lambda value:country_codes.get(re.sub(r'[^a-z]','',str(value or '').casefold()))
 def category(level,title=''):
  text=(str(level)+' '+str(title)).casefold()
  if 'grand slam' in text:return 'slam'
  if 'challenger' in text or 'wta 125' in text:return 'challenger'
  if 'itf' in text or 'wtt' in text:return 'itf'
  return None
 candidates=collections.defaultdict(dict);now=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat()
 for gender,filename,key,eventfile,eventkey in [('men','male-data.js','malePlayers','male-data.js','maleEvents'),('women','players.js','players','events.js','events')]:
  obj=declarations(DIST/filename);events=declarations(DIST/eventfile)
  for year,suffix,folder in [(2025,'25','men/2025/matches' if gender=='men' else '2025/matches'),(2026,'','men/2026/matches' if gender=='men' else 'matches')]:
   urls={str(p['id']):p.get('explorerUrl') or p.get('profileUrl') for p in obj[key+suffix] if str(p.get('explorerUrl') or p.get('profileUrl','')).startswith('https://www.tennisexplorer.com/player/')}
   for file in (DIST/folder).glob('*.json'):
    for pid,record in json.loads(file.read_bytes()).items():
     if pid not in urls:continue
     for row in record['rows']:
      if str(row[10]) not in urls:continue
      provider=row[19] if len(row)>19 else None
      if provider is None:provider='stored_native_history'
      if provider not in ('TennisMyLife','stored_native_history'):continue
      event=events[eventkey+suffix].get(row[13],{});status=match_result(row,provider,gender,event);score=pairs(row[8])
      if not status or not score:continue
      order=tuple(sorted((urls[pid],urls[str(row[10])])));winner=urls[pid] if row[7] else urls[str(row[10])]
      canonical=score if winner==order[0] else tuple((b,a) for a,b in score)
      candidate_key=(gender,order,canonical);identity=(row[0],row[13],row[4],winner,status)
      candidates[candidate_key][identity]={'date':row[16] or row[0],'exactDate':bool(row[16]),'eventKey':row[13],'round':row[4],'eventURL':event.get('url'),'eventTitle':row[2],'host':event.get('host'),'level':event.get('level'),'rawScore':row[8],'winner':winner,'status':status,'provider':provider,'source':(event.get('resultsSource') or 'https://stats.tennismylife.org/tennis-match-database') if provider=='TennisMyLife' else 'https://rallybook-wta-th.primebead25.chatgpt.site/index.html?'+urllib.parse.urlencode({'section':'history','tour':gender,**({'myear':year,'mmode':'single','ma':pid} if gender=='men' else {'year':year,'mode':'single','a':pid}),'match':row[13]+':'+str(row[1])})}
 corrections=[];verified=[];states=collections.Counter();pending=collections.Counter()
 for file in sorted((OUT/'dates').glob('*.json.gz')):
  doc=json.loads(gzip.decompress(file.read_bytes()));changed=False
  for row in doc['matches']:
   if row[5]=='unconfirmed' and row[10]=='singles' and pairs(row[7]):
    event=doc['events'][row[2]];gender=(row[15] if len(row)>15 else None) or event.get('gender');urls=[doc['players'][k]['url'] for k in row[3:5]];order=tuple(sorted(urls));score=pairs(row[7]);canonical=score if urls[0]==order[0] else tuple((b,a) for a,b in score)
    options=[]
    for candidate in candidates.get((gender,order,canonical),{}).values():
     source_url=(candidate.get('eventURL') or '').split('?')[0].rstrip('/');daily_url=event['url'].split('?')[0].rstrip('/')
     if 'tennisexplorer.com/' in source_url:
      if source_url!=daily_url:continue
     else:
      city=lambda title:re.sub(r'[^a-z]','',re.sub(r'\b(challenger|ITF|WTA|ATP)\b','',str(title),flags=re.I).casefold())
      if city(candidate['eventTitle'])!=city(event['title']):continue
     tiebreaks=lambda score:re.findall(r'\d+-\d+(?:\((\d+)\))?',score)
     if any(a and b and a!=b for a,b in zip(tiebreaks(candidate['rawScore']),tiebreaks(row[7]))):continue
     source_country=country(candidate.get('host'));target_country=country(event.get('country') or event.get('hostName'))
     if source_country and target_country and source_country!=target_country:continue
     source_category=category(candidate.get('level'));target_category=category(event.get('level'))
     if source_category and target_category and source_category!=target_category:continue
     delta=(dt.date.fromisoformat(doc['date'])-dt.date.fromisoformat(candidate['date'])).days
     span=13 if source_category=='slam' or '1000' in str(candidate.get('level')) else 6
     earliest=-7 if re.fullmatch(r'Q[1-4]',candidate['round'] or '') else -1
     if (-1<=delta<=1 if candidate['exactDate'] else earliest<=delta<=span):options.append(candidate)
    if len(options)==1:
     proof=options[0];winner=urls.index(proof['winner'])+1;row[5]=proof['status'];row[6]=winner
     if re.fullmatch(r'Q[1-4]',proof['round'] or ''):row[9]=proof['round']
     while len(row)<17:row.append(None)
     row[16]={**(row[16] or {}),'statusCode':'RETIRED' if proof['status']=='retired' else 'FINISHED','primarySource':proof['source'],'recordedResultVerification':{**proof,'provider':proof['provider'],'checkedAt':now,'method':'unique source URLs, exact ordered set scores, independent winner and event-date validation'}}
     corrections.append({'date':doc['date'],'id':row[0],'status':row[5],'winner':winner,'source':proof['source']});changed=True
   evidence=row[16] if len(row)>16 and isinstance(row[16],dict) else {};recorded=evidence.get('recordedResultVerification') or evidence.get('independentResult')
   if recorded:verified.append({'date':doc['date'],'id':row[0],'status':row[5],'winner':row[6],'provider':recorded.get('provider'),'source':recorded.get('source')})
   states[row[5]]+=1
   if row[5]=='unconfirmed':pending[doc['date']]+=1
  if changed:
   body=encode(doc).encode();file.write_bytes(gzip.compress(body,mtime=0));plain=file.with_suffix('')
   if plain.exists():plain.write_bytes(body)
 reportpath=OUT/'reconciliation-report.json';report=json.loads(reportpath.read_text());report['recordedResultCorrections']=verified;report['recordedResultCheckedAt']=now;report.pop('independentResultCorrections',None);report.pop('independentResultCheckedAt',None);report['unresolvedCount']=sum(pending.values());report.setdefault('archiveValidation',{}).update(states=dict(states),pendingByDate=dict(pending));reportpath.write_text(encode(report))
 print(encode({'newlyRecoveredFromRecordedResults':len(corrections),'totalRecordedResultVerifications':len(verified),'remainingUnconfirmed':sum(pending.values())}),flush=True)
 return corrections
if __name__=='__main__':reconcile()
