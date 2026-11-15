"""Use exact cached player profiles to fill genuine small local portraits."""
import concurrent.futures,datetime as dt,gzip,hashlib,io,json,pathlib,re,time,urllib.parse,urllib.request
from lxml import html
from PIL import Image,ImageOps
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'player-portraits.json.gz'
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def enrich(limit=80,seconds=55):
 start=time.monotonic();records=read(OUT) if OUT.exists() else {};known={};candidates={}
 for f in ['men','women']:
  for p in read(D/'singles-data'/(f+'.json.gz'))['players']:
   if p.get('photo'):known[p['url']]=p['photo']
   candidates[p['url']]=p.get('rank') or 99999
 di=read(D/'doubles-data/index.json.gz')
 for p in di['players'].values():candidates.setdefault(p['url'],p.get('ranking',{}).get('rank') or 99999)
 known.update({u:p['path'] for u,p in json.loads((D/'doubles-data/portraits.json').read_text())['players'].items()});coverage={p.stem[-64:]:p for p in pathlib.Path('/tmp/rally-coverage-cache').glob('*.html')};jobs=[]
 for url,rank in sorted(candidates.items(),key=lambda x:x[1]):
  if url in known or url in records:continue
  digest=hashlib.sha256(url.encode()).hexdigest();paths=[pathlib.Path('/tmp/rally-physical-cache')/(digest+'.html'),pathlib.Path('/tmp/rally-doubles-profiles')/(digest+'.html'),coverage.get(digest)]
  file=next((p for p in paths if p and p.exists()),None)
  if file:jobs.append((url,file))
 def worker(job):
  url,file=job
  try:
   doc=html.fromstring(file.read_bytes());boxes=doc.xpath('//table[contains(@class,"plDetail")]')
   if len(boxes)!=1:return None
   identity=boxes[0].xpath('.//h3//a[contains(@href,"/player/")]/@href')
   if identity and urllib.parse.urljoin(url,identity[0]).split('?')[0].rstrip('/')!=url.rstrip('/'):return None
   images=boxes[0].xpath('.//img[contains(@src,"/res/img/player/")]/@src')
   if not images:return None
   source=urllib.parse.urljoin(url,images[0]);response=urllib.request.urlopen(source,timeout=8);body=response.read(2000001)
   if not response.headers.get('Content-Type','').startswith('image/') or len(body)>2000000:return None
   image=Image.open(io.BytesIO(body));image=ImageOps.fit(image.convert('RGB'),(96,112));target=D/'portraits/rankings'/(digest[:20]+'.webp');target.parent.mkdir(exist_ok=True);image.save(target,'WEBP',quality=76,method=6)
   return url,{'path':str(target.relative_to(D)),'source':source,'profileSource':url,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
  except Exception:return None
 downloaded=0
 for offset in range(0,len(jobs),40):
  if downloaded>=limit or time.monotonic()-start>=seconds:break
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for result in pool.map(worker,jobs[offset:offset+min(40,limit-downloaded)]):
    if result:records[result[0]]=result[1];downloaded+=1
  temp=OUT.with_suffix('.tmp');temp.write_bytes(gzip.compress(json.dumps(records,separators=(',',':')).encode(),mtime=0));temp.replace(OUT)
 print(json.dumps({'added':downloaded,'verifiedAdditionalPortraits':len(records),'cachedProfilesEligible':len(jobs)}),flush=True);return records
if __name__=='__main__':enrich(800,200)
