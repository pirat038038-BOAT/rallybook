"""Recheck pending complete-score records against their primary match detail page.
The source must confirm participants, event, source date, score and format.
"""
import sys,collections,concurrent.futures,copy,datetime as dt,gzip,hashlib,json,pathlib,re,runpy,urllib.request
from lxml import html
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=ROOT/'dist/daily';RULES=runpy.run_path(str(ROOT/'scripts/explorer-data.py'));BASE=RULES['BASE'];NOW=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat()
CACHE=pathlib.Path('/tmp/rally-terminal-scores');CACHE.mkdir(exist_ok=True)
def canonical(u):return (u or '').split('?')[0].rstrip('/')+'/'
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def pairs(score):return [[int(a),int(b)] for a,b in re.findall(r'(\d+)-(\d+)',score or '')]
def verify(body,job):
 if isinstance(body,str):body=body.encode('utf-8')
 doc=html.fromstring(body);tables=doc.xpath('//table[contains(@class,"gDetail")]');head=doc.xpath('//h1/following-sibling::div[1]')
 if not tables or not head:raise ValueError('No verified detail scoreboard/context')
 context=' '.join(head[0].text_content().split());date=re.search(r'(\d\d)\.(\d\d)\.(20\d\d)',context)
 if not date or f'{date[3]}-{date[2]}-{date[1]}'!=job['sourceDate']:raise ValueError('Source date mismatch')
 eventlinks=head[0].xpath('.//a/@href')
 if not any(canonical(BASE+u if u.startswith('/') else u)==canonical(job['event']['url']) for u in eventlinks):raise ValueError('Tournament identity mismatch')
 cells=tables[0].xpath('.//th[contains(@class,"plName")]');score=tables[0].xpath('.//*[contains(@class,"gScore")]')
 if len(cells)!=2 or not score:raise ValueError('No two-sided participant scoreboard')
 source_sides=[{canonical(BASE+u if u.startswith('/') else u) for u in cell.xpath('.//a/@href')} for cell in cells];order=[]
 for person in job['players']:
  targets={canonical(person['url'])};members={canonical(m['url']) for m in person.get('members',[])}
  matches=[i for i,side in enumerate(source_sides) if side==targets or members and side==members]
  if len(matches)!=1:raise ValueError('Participant identity mismatch')
  order.append(matches[0])
 if len(set(order))!=2:raise ValueError('Ambiguous A/B order')
 original=score[0];summary=re.match(r'\s*(\d+)\s*:\s*(\d+)',original.text or '')
 if not summary:raise ValueError('No numeric result summary')
 clean=copy.deepcopy(original)
 for sup in clean.xpath('.//sup'):sup.drop_tree()
 source_pairs=pairs(' '.join(clean.text_content().split()).partition('(')[2]);oriented=[[pair[i] for i in order] for pair in source_pairs]
 if oriented!=pairs(job['score']):raise ValueError('Source score differs from recorded score')
 round=job.get('round');lower=context.casefold()
 if 'qualification' in lower:
  number=re.search(r'qualification\s*-\s*(\d+)',lower);round='Q'+number[1] if number and int(number[1])<=4 else 'QUAL'
 elif re.search(r'\b(juniors?|boys|girls)\b',lower):round='JUNIOR'
 bestof=RULES['best_of'](job['event'],job['discipline'],round);winner=RULES['complete_score'](oriented,bestof)
 results=[int(summary[1]),int(summary[2])];results=[results[i] for i in order]
 actual=[sum(pair[i]>pair[1-i] for pair in oriented) for i in [0,1]]
 if not winner or results!=actual:raise ValueError('Score does not prove a finished match in this format')
 return {'id':job['id'],'winner':winner,'round':round,'source':job['source'],'checkedAt':NOW,'sha256':hashlib.sha256(body).hexdigest(),'bestOf':bestof,'method':'primary detail identity/date/event/ordered-score and complete-format verification'}
def fetch(job):
 signature=hashlib.sha256(encode({'id':job['id'],'sourceDate':job['sourceDate'],'score':job['score'],'players':[canonical(p['url']) for p in job['players']],'event':canonical(job['event']['url']),'discipline':job['discipline']}).encode()).hexdigest()[:16]
 cache=CACHE/(job['id']+'-'+signature+'.json')
 if cache.exists():
  saved=json.loads(cache.read_text())
  if not saved.get('error') or saved.get('checkedAt','')[:10]==NOW[:10]:return saved
 try:
  body=urllib.request.urlopen(job['source'],timeout=18).read();result=verify(body,job)
 except Exception as e:result={'id':job['id'],'source':job['source'],'error':str(e),'checkedAt':NOW}
 cache.write_text(encode(result));return result
def refresh(recentOnly=False):
 jobs=[];files=sorted((OUT/'dates').glob('*.json.gz'))
 for file in files:
  doc=json.loads(gzip.decompress(file.read_bytes()))
  if recentOnly and doc['date']<(dt.date.fromisoformat(NOW[:10])-dt.timedelta(days=14)).isoformat():continue
  for row in doc['matches']:
   if row[5]!='unconfirmed' or not RULES['complete_score'](pairs(row[7]),3):continue
   jobs.append({'id':row[0],'source':BASE+'/match-detail/?id='+row[0].removeprefix('te-'),'sourceDate':row[12] or doc['date'],'event':{**doc['events'][row[2]],'gender':row[15] if len(row)>15 else doc['events'][row[2]].get('gender')},'discipline':row[10],'round':row[9],'score':row[7],'players':[doc['players'][key] for key in row[3:5]]})
 results={};errors=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  for i,result in enumerate(pool.map(fetch,jobs),1):
   if result.get('error'):errors.append(result)
   else:results[result['id']]=result
   if i%100==0:print('Primary finished-score checks',i,'/',len(jobs),'confirmed',len(results),flush=True)
 for file in files:
  doc=json.loads(gzip.decompress(file.read_bytes()));changed=False
  for row in doc['matches']:
   proof=results.get(row[0])
   if proof:
    row[5]='completed';row[6]=proof['winner'];row[9]=proof['round']
    while len(row)<17:row.append(None)
    row[16]={**(row[16] or {}),'statusCode':'FINISHED','primarySource':proof['source'],'terminalScoreVerification':proof};changed=True
  if changed:
   body=encode(doc).encode();file.write_bytes(gzip.compress(body,mtime=0));plain=file.with_suffix('')
   if plain.exists():plain.write_bytes(body)
 report={'checkedAt':NOW,'requested':len(jobs),'confirmed':len(results),'unresolved':errors};(OUT/'terminal-score-report.json').write_text(encode(report));print(encode({'requested':len(jobs),'confirmed':len(results),'unresolved':len(errors)}),flush=True)
 return report
if __name__=='__main__':refresh('--recent' in sys.argv)
