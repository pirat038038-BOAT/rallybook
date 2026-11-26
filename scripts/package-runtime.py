"""Package unchanged public assets with the runtime; never remove source/history."""
import pathlib,tarfile,json,io,sys,hashlib
root=pathlib.Path(__file__).resolve().parents[1]
out=pathlib.Path(sys.argv[1]).resolve()
manifest=json.loads((root/'.openai/hosting.json').read_text())
assert manifest['project_id']=='appgprj_6ae735c6d00c8191abe75e0c93e8693a' and 'static' not in manifest
with tarfile.open(out,'w:gz',format=tarfile.USTAR_FORMAT,compresslevel=1) as t:
 t.add(root/'.openai/hosting.json',arcname='.openai/hosting.json')
 t.add(root/'worker/index.mjs',arcname='dist/server/index.js')
 # Cloudflare Workers static assets, matching standard server build layout.
 metadata={'name':'rallybook','main':'index.js','compatibility_date':'2026-01-01','assets':{'directory':'../client','binding':'ASSETS','run_worker_first':True},'r2_buckets':[{'binding':'BUCKET','bucket_name':'rallybook-data'}]}
 raw=json.dumps(metadata).encode();entry=tarfile.TarInfo('dist/server/wrangler.json');entry.size=len(raw);t.addfile(entry,io.BytesIO(raw))
 for path in sorted((root/'dist').rglob('*')):
  if path.is_file():t.add(path,arcname='dist/client/'+str(path.relative_to(root/'dist')),recursive=False)
with tarfile.open(out) as t:
 files=t.getmembers();assert max(f.size for f in files)<25*1024*1024
 # tarfile reads padding and headers: final decompressed bytes are authoritative.
import gzip
with gzip.open(out,'rb') as f:
 size=0
 while chunk:=f.read(1048576):size+=len(chunk)
assert size<256*1024*1024,(size,'expanded tar exceeds limit')
print(json.dumps({'archive':str(out),'expandedBytes':size,'files':len(files),'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
