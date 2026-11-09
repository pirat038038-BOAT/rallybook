"""Fetch physical profile fields by exact TennisExplorer identity; retain unknowns."""
import concurrent.futures,datetime,hashlib,json,pathlib,re,urllib.request
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';CACHE=pathlib.Path('/tmp/rally-physical-cache');CACHE.mkdir(exist_ok=True)
def parse(body,url=None):
 doc=html.fromstring(body);boxes=doc.xpath('//table[contains(@class,"plDetail")]');out={}
 for box in boxes:
  links=box.xpath('.//h3//a[contains(@href,"/player/")]/@href');line=' '.join(box.text_content().split())
  record={};height=re.search(r'Height\s*/\s*Weight:\s*(\d{2,3})\s*cm',line);weight=re.search(r'(?:Height\s*/\s*Weight:.*?)\b(\d{2,3}(?:\.\d+)?)\s*kg',line);hand=re.search(r'Plays:\s*(left|right)\b',line,re.I)
  if height and 100<=int(height[1])<=250:record['heightCm']=int(height[1])
  if weight and 25<=float(weight[1])<=200:record['weightKg']=float(weight[1])
  if hand:record['hand']=hand[1].lower()
  identity='https://www.tennisexplorer.com'+links[0].split('?')[0].rstrip('/')+'/' if links else url
  if identity and record:out[identity]=record
 return out
if __name__=='__main__':
 urls=set()
 for file,key in [('players.js','players'),('male-data.js','malePlayers')]:
  obj={k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(DIST/file).read_text())}
  for suffix in ['','25']:
   urls.update(p.get('explorerUrl') or p.get('profileUrl') for p in obj[key+suffix] if 'tennisexplorer.com/player/' in (p.get('explorerUrl') or p.get('profileUrl','')))
 records={};failures=[]
 def fetch(url):
  try:
   digest=hashlib.sha256(url.encode()).hexdigest();cached=sorted(pathlib.Path('/tmp/rally-coverage-cache').glob('*-'+digest+'.html'));file=CACHE/(digest+'.html')
   if not file.exists():file.write_bytes(cached[-1].read_bytes() if cached else urllib.request.urlopen(url,timeout=15).read())
   return url,parse(file.read_bytes(),url)
  except Exception:return url,None
 with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
  for i,(url,record) in enumerate(pool.map(fetch,sorted(urls)),1):
   if record:records.update(record)
   else:failures.append(url)
   if i%300==0:print('Physical profiles',i,'/',len(urls),flush=True)
 (DIST/'physical-profiles.js').write_text('window.rallyPhysicalProfiles='+json.dumps({'checkedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'profiles':records},ensure_ascii=False,separators=(',',':'))+';\n')
 print(json.dumps({'profiles':len(records),'fields':{f:sum(f in p for p in records.values()) for f in ['heightCm','weightKg','hand']},'unavailable':len(failures)}),flush=True)
