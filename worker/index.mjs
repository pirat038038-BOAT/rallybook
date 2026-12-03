// Same Rallybook Site: static fallback plus atomically activated, durable data updates.
const ORIGIN = 'https://rallybook-wta-th.primebead25.chatgpt.site';
const REPO = 'pirat038038-BOAT/rallybook';
const WORKFLOW = REPO + '/.github/workflows/hourly-tennis-data.yml@refs/heads/main';
const ISSUER = 'https://token.actions.githubusercontent.com';
const PREFIX = 'rallybook-v1/';
const encoder = new TextEncoder();
let jwksCache;
const json = (value, status = 200) => new Response(JSON.stringify(value), {status, headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store'}});
function fail(message, status = 400) { throw Object.assign(new Error(message), {status}); }
function bytes64(s) { return Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')), c => c.charCodeAt(0)); }
async function hash(bytes) { return [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map(n=>n.toString(16).padStart(2,'0')).join(''); }
function validPath(p) { return typeof p === 'string' && p.length < 240 && /^[a-zA-Z0-9_\-/ .]+$/.test(p) && !p.startsWith('/') && !p.split('/').some(s=>!s || s==='.' || s==='..' || s.startsWith('.')) && !/^(server|client|api)\//.test(p) && /\.(json|json\.gz|js|css|html|svg|png|webp|jpg|jpeg|ico|woff2?)$/.test(p); }
async function authorize(request) {
  const token = request.headers.get('authorization')?.match(/^Bearer (\S+)$/)?.[1];
  if (!token || token.length > 20000) fail('GitHub Actions identity required',401);
  let head, claims, parts;
  try { parts=token.split('.'); if(parts.length!==3) throw 0; head=JSON.parse(new TextDecoder().decode(bytes64(parts[0])));claims=JSON.parse(new TextDecoder().decode(bytes64(parts[1]))); } catch { fail('Invalid identity token',401); }
  const now=Math.floor(Date.now()/1000);
  if(head.alg!=='RS256' || !head.kid || claims.iss!==ISSUER || claims.aud!==ORIGIN || claims.repository!==REPO || String(claims.repository_id)!=='1447144751' || String(claims.repository_owner_id)!=='352953036' || claims.ref!=='refs/heads/main' || claims.workflow_ref!==WORKFLOW || !['schedule','workflow_dispatch','push'].includes(claims.event_name) || !Number.isFinite(claims.exp) || claims.exp<=now || !Number.isFinite(claims.nbf) || claims.nbf>now+30 || !Number.isFinite(claims.iat) || claims.iat>now+30 || now-claims.iat>900 || !/^\d+$/.test(String(claims.run_id)) || !/^\d+$/.test(String(claims.run_attempt))) fail('Identity is not an authorized main-branch updater',403);
  if(!jwksCache || jwksCache.until<Date.now()) {
    const r=await fetch(ISSUER+'/.well-known/jwks',{signal:AbortSignal.timeout(10000)});
    if(!r.ok) fail('Identity provider unavailable',503);
    jwksCache={keys:(await r.json()).keys,until:Date.now()+3600000};
  }
  let jwk=jwksCache.keys.find(k=>k.kid===head.kid && k.kty==='RSA');
  if(!jwk){jwksCache=null;fail('Identity signing key not available; retry',503);}
  const key=await crypto.subtle.importKey('jwk',jwk,{name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'},false,['verify']);
  if(!await crypto.subtle.verify('RSASSA-PKCS1-v1_5',key,bytes64(parts[2]),encoder.encode(parts[0]+'.'+parts[1]))) fail('Invalid identity signature',403);
  return claims;
}
async function read(bucket,key) {const object=await bucket.get(PREFIX+key);return object?{value:await object.json(),etag:object.etag}:null;}
async function pointer(bucket) {return await read(bucket,'current.json');}
async function manifest(bucket,p) {return p?(await read(bucket,'manifests/'+p.value.revision+'.json'))?.value:null;}
async function body(request,limit=8*1024*1024) {
  if(Number(request.headers.get('content-length'))>limit)fail('Request too large',413);
  const reader=request.body?.getReader();if(!reader)fail('JSON body required');
  const chunks=[];let size=0;
  while(true){const v=await reader.read();if(v.done)break;size+=v.value.length;if(size>limit){await reader.cancel();fail('Request too large',413);}chunks.push(v.value);}
  const bytes=new Uint8Array(size);let offset=0;for(const c of chunks){bytes.set(c,offset);offset+=c.length;}
  try{return JSON.parse(new TextDecoder().decode(bytes));}catch{fail('Invalid JSON');}
}
async function session(bucket,id,c) {
  if(!/^\d+-\d+-[a-f0-9]{16}$/.test(id))fail('Invalid upload session');
  const s=(await read(bucket,'sessions/'+id+'/start.json'))?.value;
  if(!s || s.runId!==String(c.run_id) || s.attempt!==String(c.run_attempt) || s.expiresAt<Date.now()) fail('Upload session expired or belongs to another run',409);
  return s;
}
function mime(path) {
  if(path.endsWith('.json.gz'))return 'application/gzip';
  return ({json:'application/json; charset=utf-8',js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',html:'text/html; charset=utf-8',svg:'image/svg+xml',png:'image/png',webp:'image/webp',jpg:'image/jpeg',jpeg:'image/jpeg',ico:'image/x-icon',woff:'font/woff',woff2:'font/woff2'})[path.split('.').pop()]||'application/octet-stream';
}
async function api(request,env,url) {
  if(!env.BUCKET)fail('Durable storage is not bound',503);
  if(request.method==='GET' && ['/api/updates/status','/api/updates/manifest'].includes(url.pathname)) {
    const p=await pointer(env.BUCKET);
    if(url.pathname.endsWith('manifest'))return json({revision:p?.value.revision||null,files:(await manifest(env.BUCKET,p))?.files||{}});
    return json({engine:'github-actions',repository:REPO,branch:'main',cadence:'17 * * * * (UTC)',workRequired:false,status:p?'active':'awaiting-first-sync',...p?.value,stale:!p||Date.now()-Date.parse(p.value.activatedAt)>3*3600000});
  }
  if(request.method!=='POST')fail('Not found',404);
  const c=await authorize(request),b=await body(request);
  if(url.pathname==='/api/updates/start') {
    if(!/^[a-f0-9]{40}$/.test(b.commit||''))fail('Full Git commit required');
    const p=await pointer(env.BUCKET);
    if(b.parent!==(p?.value.revision||null))fail('Published data changed; restart from current manifest',409);
    const revision=String(c.run_id)+'-'+String(c.run_attempt)+'-'+crypto.randomUUID().replaceAll('-','').slice(0,16);
    const s={revision,parent:b.parent,parentEtag:p?.etag||null,commit:b.commit,runId:String(c.run_id),attempt:String(c.run_attempt),createdAt:new Date().toISOString(),expiresAt:Date.now()+3600000};
    await env.BUCKET.put(PREFIX+'sessions/'+revision+'/start.json',JSON.stringify(s));return json(s);
  }
  const s=await session(env.BUCKET,b.revision,c);
  if(url.pathname==='/api/updates/batch') {
    if(!Number.isInteger(b.index)||b.index<0||b.index>=512||!Array.isArray(b.files)||!b.files.length||b.files.length>40)fail('Invalid batch');
    const entries={},seen=new Set();
    // Validate every byte before any write. Hash paths are immutable and only become visible at activation.
    const decoded=[];
    for(const f of b.files){if(!validPath(f.path)||seen.has(f.path)||!/^[a-f0-9]{64}$/.test(f.sha256||'')||typeof f.base64!=='string')fail('Invalid asset');seen.add(f.path);let bytes;try{bytes=bytes64(f.base64);}catch{fail('Invalid asset bytes');}if(bytes.length>6*1024*1024||await hash(bytes)!==f.sha256)fail('Asset checksum mismatch');decoded.push([f,bytes]);}
    for(let i=0;i<decoded.length;i+=6) await Promise.all(decoded.slice(i,i+6).map(async ([f,bytes])=>{await env.BUCKET.put(PREFIX+'blobs/'+f.sha256,bytes,{httpMetadata:{contentType:mime(f.path)},customMetadata:{sha256:f.sha256}});entries[f.path]={sha256:f.sha256,size:bytes.length};}));
    await env.BUCKET.put(PREFIX+'sessions/'+s.revision+'/batch-'+b.index+'.json',JSON.stringify(entries));return json({index:b.index,count:decoded.length});
  }
  if(url.pathname==='/api/updates/activate') {
    if(!Number.isInteger(b.batches)||b.batches<0||b.batches>512||!Number.isInteger(b.fileCount)||b.fileCount<0)fail('Invalid activation');
    const p=await pointer(env.BUCKET);
    if(p?.value.revision===s.revision)return json(p.value);
    if((p?.value.revision||null)!==s.parent)fail('Another snapshot was published; restart upload',409);
    if(p && (BigInt(s.runId)<BigInt(p.value.runId)||(s.runId===p.value.runId&&Number(s.attempt)<Number(p.value.attempt))))fail('An older run cannot replace current data',409);
    const current=await manifest(env.BUCKET,p);if(p&&!current)fail('Current manifest unavailable',503);
    const files={...current?.files},seen=new Set();
    for(let i=0;i<b.batches;i++){const part=await read(env.BUCKET,'sessions/'+s.revision+'/batch-'+i+'.json');if(!part)fail('Incomplete upload; current snapshot retained',409);for(const [path,value] of Object.entries(part.value)){if(seen.has(path))fail('Duplicate path across batches');seen.add(path);files[path]=value;}}
    if(seen.size!==b.fileCount)fail('Uploaded file count does not match',409);
    if(!b.proof || !/^\d{4}-\d{2}-\d{2}$/.test(b.proof.verifiedThrough||'')||!Number.isFinite(Date.parse(b.proof.sourceUpdatedAt)))fail('Verified data provenance required');
    if(p?.value.proof?.verifiedThrough>b.proof.verifiedThrough)fail('Verified source date cannot go backwards',409);
    await env.BUCKET.put(PREFIX+'manifests/'+s.revision+'.json',JSON.stringify({files}));
    const activated={revision:s.revision,parent:s.parent,commit:s.commit,runId:s.runId,attempt:s.attempt,activatedAt:new Date().toISOString(),changedFiles:seen.size,retainedOverrides:Object.keys(files).length,proof:b.proof,runUrl:'https://github.com/'+REPO+'/actions/runs/'+s.runId};
    const saved=await env.BUCKET.put(PREFIX+'current.json',JSON.stringify(activated),{onlyIf:p?{etagMatches:p.etag}:{etagDoesNotMatch:'*'}});
    if(!saved)fail('Concurrent publication won; restart upload',409);
    return json(activated);
  }
  fail('Not found',404);
}
async function serve(request,env,url) {
  if(!['GET','HEAD'].includes(request.method))return new Response('Method not allowed',{status:405});
  let path;try{path=decodeURIComponent(url.pathname).replace(/^\//,'');}catch{return new Response('Not found',{status:404});}
  if(!path)path='index.html';else if(path.endsWith('/'))path+='index.html';else if(!path.split('/').pop().includes('.'))path+='.html';
  if(path==='rallybook-connect-r357.zip' && env.ASSETS) {
    const asset=new URL(request.url);asset.pathname='/rallybook-connect-r357.zip';
    return env.ASSETS.fetch(new Request(asset,request));
  }
  if(!validPath(path))return new Response('Not found',{status:404});
  if(env.BUCKET){
    const p=await pointer(env.BUCKET),m=await manifest(env.BUCKET,p),entry=m?.files?.[path];
    if(p&&!m)fail('Published manifest unavailable; retry',503);
    if(entry){const object=await env.BUCKET.get(PREFIX+'blobs/'+entry.sha256);if(!object)fail('Published data unavailable; retry',503);const headers={'content-type':mime(path),'cache-control':'no-cache, must-revalidate','etag':'"'+entry.sha256+'"','x-rallybook-revision':p.value.revision,'x-content-type-options':'nosniff'};if(request.headers.get('if-none-match')===headers.etag)return new Response(null,{status:304,headers});return new Response(request.method==='HEAD'?null:object.body,{headers});}
  }
  if(!env.ASSETS)fail('Static asset binding unavailable',503);
  const target=new URL(request.url);target.pathname='/'+path;
  const response=await env.ASSETS.fetch(new Request(target,request));
  const headers=new Headers(response.headers);headers.set('cache-control','no-cache, must-revalidate');return new Response(response.body,{status:response.status,headers});
}
export {authorize,validPath,hash};
export default {async fetch(request,env){try{const url=new URL(request.url);if(url.pathname.startsWith('/api/data/')){url.pathname=url.pathname.slice('/api/data'.length);return await serve(request,env,url);}return await (url.pathname.startsWith('/api/updates/')?api(request,env,url):serve(request,env,url));}catch(e){return json({error:e.status?e.message:'Storage or upstream temporarily unavailable; prior data retained'},e.status||503);}}};
