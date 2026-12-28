// Offline integration. Exercise the deploy-time Python writer and the real
// Worker router under both range-capable and range-ignoring asset bindings.
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {readFileSync, mkdtempSync, rmSync, existsSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import worker from '../worker/independent.mjs'

const cwd = fileURLToPath(new URL('..',import.meta.url))
const base = mkdtempSync(join(tmpdir(),'rb-archive-'))
const prepare = String.raw`
from pathlib import Path
import gzip, runpy, json, shutil, sys
m=runpy.run_path('scripts/prepare-independent.py')
root=Path(sys.argv[1])
original=root/'dist'
public=root/'staged'
paths=[]
for n in range(720):
 stem='tt-'+str(n) if n%2 else 'wta-2026-104-RS'+str(n)
 rel='set-details/matches/'+stem+'.json.gz'
 dest=original/rel
 dest.parent.mkdir(parents=True,exist_ok=True)
 dest.write_bytes(gzip.compress(json.dumps({'id':stem,'n':n}).encode(),mtime=0))
 paths.append('dist/'+rel)
for name in m['REQUIRED']:
 dest=original/name
 dest.parent.mkdir(parents=True,exist_ok=True)
 dest.write_text('fixture')
 paths.append('dist/'+name)
# Force multiple numbered parts and simulate exceeding the pre-pack limit.
g=m['inventory'].__globals__
g['ASSET_LIMIT']=len(paths)-30
g['PACK_LIMIT']=1400
files,_=m['inventory'](root,paths)
plan=m['set_plan'](files)
assert plan==m['set_plan'](dict(reversed(list(files.items()))))
assert any(len(parts)>1 for parts in plan.values())
g['PACK_LIMIT']=m['PACK_LIMIT']
shutil.copytree(original,public)
summary,samples=m['stage_set_archive'](public,plan)
assert len(samples)==2 and summary['saved']>30
assert summary['members']>500 and summary['members']-summary['assets']==summary['saved']
assert sum(f.is_file() for f in public.rglob('*'))==len(paths)-summary['saved']
assert len(list(original.rglob('*.json.gz')))>=720
# Make sure the cap cannot be skipped for an oversized physical release.
g['ASSET_LIMIT']=1
try:m['inventory'](root,paths)
except ValueError as err:assert '20,000' in str(err)
else:raise AssertionError('Expected file limit')
packed=[n[5:] for n in paths[:720] if not (public/n[5:]).exists()]
standalone=[n[5:] for n in paths[:720] if (public/n[5:]).exists()]
print(json.dumps([packed,standalone]))
`
try {
 const [packed,standalone]=JSON.parse(execFileSync('python3',['-c',prepare,base],{cwd,encoding:'utf8'}))
 let ignoreRange=false,corrupt=false,wrongOffset=false,badIndex=false
 const env={ASSETS:{async fetch(request){
   const path=new URL(request.url).pathname
   if(path==='/center/program.html')return new Response('program')
   const target=join(base,'staged',path)
   if(!existsSync(target))return new Response('missing',{status:404})
   let bytes=readFileSync(target)
   if(badIndex&&path.endsWith('.json')){
    const entries=JSON.parse(bytes)
    for(const entry of Object.values(entries))entry[1]=-1
    return Response.json(entries)
   }
   if(path.endsWith('.bin')){
    const [,a,b]=/^bytes=(\d+)-(\d+)$/.exec(request.headers.get('range'))
    if(corrupt)bytes[+a]^=1
    if(!ignoreRange)return new Response(bytes.subarray(+a,+b+1),{status:206,
     headers:{'content-range':'bytes '+(wrongOffset?+a+1:a)+'-'+b+'/'+bytes.length}})
   }
   return new Response(bytes)
 }}}
 const read=(name,headers={},method='GET')=>worker.fetch(new Request('https://rallybook-sports.example.workers.dev/'+name,{method,headers}),env)
 const body=async res=>Buffer.from(await res.arrayBuffer())
 const config=JSON.parse(readFileSync(join(cwd,'wrangler.independent.json')))
 assert(config.assets.run_worker_first.includes('/set-details/matches/*'))
 for(const hub of ['overview','watch']){
  assert.equal(await (await read('sports-center.html?sport=FB&hub='+hub)).text(),'program')
 }
 for(const name of standalone){
  assert.deepEqual(await body(await read('api/data/'+name)),readFileSync(join(base,'dist',name)))
 }
 for(const [i,name] of packed.entries()){
  ignoreRange=(i%3)===1
  const raw=readFileSync(join(base,'dist',name))
  const response=await read((i%2?'api/data/':'')+name+'?cache=123')
  assert.equal(response.status,200,name)
  assert.equal(response.headers.get('content-type'),'application/gzip')
  assert.deepEqual(await body(response),raw,name)
 }
 const name=packed.at(-1)
 const raw=readFileSync(join(base,'dist',name))
 const head=await read(name,{},'HEAD')
 assert.equal(head.status,200)
 assert.equal(head.headers.get('content-length'),String(raw.length))
 assert.equal((await body(head)).length,0)
 assert.equal((await read(name,{'If-None-Match':head.headers.get('etag')})).status,304)
 for(const fallback of [true,false]){
  ignoreRange=fallback
  const part=await read('api/data/'+name,{range:'bytes=3-10'})
  assert.equal(part.status,206)
  assert.equal(part.headers.get('content-range'),'bytes 3-10/'+raw.length)
  assert.deepEqual(await body(part),raw.subarray(3,11))
  assert.deepEqual(await body(await read(name,{range:'bytes=-8'})),raw.subarray(-8))
  assert.equal((await read(name,{range:'bytes=999-'})).status,416)
  corrupt=true
  assert.equal((await read(name)).status,503)
  corrupt=false
 }
 badIndex=true
 assert.equal((await read(name)).status,503)
 badIndex=false
 wrongOffset=true
 assert.equal((await read(name)).status,503)
 assert.equal((await read('set-details/matches/tt-999999.json.gz')).status,404)
 assert.equal((await read('_rb-set-v1/tt-1.json')).status,404)
 assert.equal((await read('api/data/_rb-set-v1/tt-1.json')).status,404)
 console.log('PASS set archive packing, exact bytes for '+packed.length+' members, routing, integrity, conditional GET, HEAD and Range.')
} finally {
 rmSync(base,{recursive:true,force:true})
}
