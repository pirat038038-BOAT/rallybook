// Stage a version only, using the documented Worker Versions API.
// No deployment API, route mutation, secret reads or storage operations.
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {run as preflight} from './research-release-preflight.mjs';
const WORKER='rallybook-research-workspace';
const uuid=v=>typeof v==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);
const types=new Set(['plain_text','secret_text','d1','r2_bucket','json']);
export function buildCandidate(active,source,commit){
 if(!uuid(active?.id)||!Array.isArray(active.bindings)||!active.bindings.length)throw Error('Invalid active configuration');
 if(typeof source!=='string'||!source.trim()||Buffer.byteLength(source)>3_000_000||!/^[a-f0-9]{40}$/.test(commit??''))throw Error('Invalid bundle or commit');
 if(typeof active.compatibility_date!=='string'||!/^\d{4}-\d{2}-\d{2}(?:T00:00:00Z)?$/.test(active.compatibility_date))throw Error('Missing runtime date');
 const names=new Set(),bindings=active.bindings.map(b=>{
  if(!b||!/^[A-Za-z_][A-Za-z0-9_]*$/.test(b.name??'')||names.has(b.name)||!types.has(b.type))throw Error('Unsupported binding or duplicate');
  names.add(b.name);return {name:b.name,type:'inherit',version_id:active.id};
 });
 for(const [name,type] of [['RESEARCH_DB','d1'],['RESEARCH_BACKUP_BUCKET','r2_bucket'],['RESEARCH_API_TOKEN','secret_text']])if(!active.bindings.some(b=>b.name===name&&b.type===type))throw Error('Required binding absent');
 // This release supports a single ES-module Worker, no assets, Durable Objects, or migrations.
 if(active.assets||active.containers?.length||active.migrations||active.package_dependencies?.length)throw Error('Unsupported runtime resources');
 if(active.exports&&Object.entries(active.exports).some(([k,v])=>k!=='default'||v?.type!=='worker'||(v.state&&v.state!=='created')||v.cache?.enabled||v.cache?.cross_version_cache))throw Error('Unsupported exports');
 const flags=active.compatibility_flags??[];
 if(!Array.isArray(flags)||!flags.every(x=>typeof x==='string'))throw Error('Invalid runtime flags');
 const payload={deploy:false,main_module:'worker.mjs',bindings,compatibility_date:active.compatibility_date.slice(0,10),compatibility_flags:flags,annotations:{'workers/commit_sha':commit,'workers/message':'Research candidate (not deployed)'},modules:[{name:'worker.mjs',content_type:'application/javascript+module',content_base64:Buffer.from(source).toString('base64')}]};
 for(const key of ['limits','placement','usage_model','cache_options'])if(active[key]!=null)payload[key]=structuredClone(active[key]);
 return {payload,sha256:createHash('sha256').update(source).digest('hex'),bindingCount:bindings.length};
}
export async function stage(env,source,{fetcher=fetch,guard=preflight}={}){
 const account=env.CLOUDFLARE_ACCOUNT_ID,token=env.CLOUDFLARE_API_TOKEN;
 if(!/^[a-f0-9]{32}$/i.test(account??'')||!token)throw Error('Invalid credentials');
 const config={...env,RESEARCH_CANDIDATE_VERSION_ID:''};
 const before=await guard(config,fetcher);
 if(!before.ok||!uuid(before.activeVersion))throw Error('Preflight blocked');
 const root='https://api.cloudflare.com/client/v4/accounts/'+account+'/workers/workers/'+WORKER;
 async function request(path,body){
  const response=await fetcher(root+path,{method:body?'POST':'GET',redirect:'error',headers:{Authorization:'Bearer '+token,Accept:'application/json',...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(60000)});
  if(!response.ok)throw Error('Cloudflare request failed');const j=await response.json();if(j.success!==true||!j.result)throw Error('Invalid Cloudflare response');return j.result;
 }
 const active=await request('/versions/'+before.activeVersion);
 if(active.id!==before.activeVersion)throw Error('Active version mismatch');
 const {payload,sha256,bindingCount}=buildCandidate(active,source,env.GITHUB_SHA);
 const summary={activeVersion:active.id,sha256,bindingCount,mode:'PLAN_ONLY',candidateVersion:null};
 if(env.RESEARCH_UPLOAD_CANDIDATE!=='true')return summary;
 const fresh=await guard(config,fetcher);
 if(!fresh.ok||fresh.activeVersion!==active.id)throw Error('Configuration changed before upload');
 // Explicit opt-in creates an inactive version, inheriting from the exact active version.
 const candidate=await request('/versions',payload);
 if(!uuid(candidate.id)||candidate.id===active.id)throw Error('Unexpected candidate response');
 // Do not retry a POST with unknown outcome. Log only validated IDs; manual inspection on failure.
 const checked=await guard({...config,RESEARCH_CANDIDATE_VERSION_ID:candidate.id},fetcher);
 return {...summary,mode:'STAGED_NOT_DEPLOYED',candidateVersion:candidate.id,verified:checked.ok&&checked.activeVersion===active.id};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{const source=await readFile(process.argv[2],'utf8');const r=await stage(process.env,source);console.log(JSON.stringify(r,null,2));if(r.verified===false)process.exitCode=1}catch{console.error('STAGING BLOCKED OR UNCONFIRMED. No deployment requested. Inspect versions before retry; never print API bodies.');process.exitCode=1}
}
