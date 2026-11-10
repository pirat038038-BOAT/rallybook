"""Cache portraits from exact individual profile pages; never guess photo identity."""
import concurrent.futures,gzip,hashlib,json,pathlib,urllib.request,urllib.parse,datetime,runpy,sys
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';OUT=D/'doubles-data/portraits.json';CACHE=pathlib.Path('/tmp/rally-doubles-profiles');CACHE.mkdir(exist_ok=True)
def refresh(network=None):
 index=json.loads(gzip.decompress((D/'doubles-data/index.json.gz').read_bytes()));prior=json.loads(OUT.read_text()) if OUT.exists() else {'players':{}};records=prior['players'];network=(prior.get('checkedAt','')[:10]!=datetime.datetime.now(datetime.timezone.utc).date().isoformat()) if network is None else network;physical=runpy.run_path(str(ROOT/'scripts/refresh-physical-profiles.py'))['parse'];fields=json.loads((D/'physical-profiles.js').read_text().split('=',1)[1].rstrip(';\n'))
 def get(p):
  url=p['url'];digest=hashlib.sha256(url.encode()).hexdigest();cached=sorted(pathlib.Path('/tmp/rally-coverage-cache').glob('*-'+digest+'.html'));file=CACHE/(digest+'.html')
  try:
   if not file.exists():
    if cached:file.write_bytes(cached[-1].read_bytes())
    elif network and p.get('ranking') and 0<p['ranking']['rank']<=100:file.write_bytes(urllib.request.urlopen(url,timeout=12).read())
    else:return None
   doc=html.fromstring(file.read_bytes());boxes=doc.xpath('//table[contains(@class,"plDetail")]');images=boxes[0].xpath('.//img[contains(@src,"/res/img/player/")]/@src') if len(boxes)==1 else []
   bio=physical(file.read_bytes(),url).get(url,{})
   if not images:return url,None,bio
   source=urllib.parse.urljoin(url,images[0]);ext=pathlib.Path(urllib.parse.urlparse(source).path).suffix.lower()
   if ext not in ['.jpeg','.jpg','.png','.webp']:return url,None,bio
   target=D/'portraits/doubles'/(p['id']+ext);target.parent.mkdir(exist_ok=True)
   if not target.exists():
    r=urllib.request.urlopen(source,timeout=12);body=r.read(2000001)
    if not r.headers.get('Content-Type','').startswith('image/') or len(body)>2000000:raise ValueError('Invalid image')
    target.write_bytes(body)
   return url,{'path':str(target.relative_to(D)),'source':source,'profileSource':url},bio
  except Exception:return None
 with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
  for item in pool.map(get,index['players'].values()):
   if not item:continue
   url,photo,bio=item
   if photo:records[url]=photo
   if bio:fields['profiles'].setdefault(url,{}).update(bio)
 OUT.write_text(json.dumps({'checkedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'players':records},ensure_ascii=False,separators=(',',':')))
 (D/'physical-profiles.js').write_text('window.rallyPhysicalProfiles='+json.dumps(fields,ensure_ascii=False,separators=(',',':'))+';\n');print('Verified doubles portraits:',len(records),flush=True)
if __name__=='__main__':refresh(True if '--network' in sys.argv else None)
