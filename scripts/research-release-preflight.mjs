// Read-only release guard. Node 22+. Never logs API responses or binding values.
import {pathToFileURL} from 'node:url';
const WORKER='rallybook-research-workspace';
const BUCKET='rallybook-research-backups';
const ORIGIN='https://rallybook-research-workspace.pirat038038.workers.dev';
const TEAM='dawn-star-d2ce.cloudflareaccess.com';
const FLAGS=['RESEARCH_API_ENABLED','RESEARCH_CONSOLE_ENABLED','RESEARCH_BACKUP_ENABLED','RESEARCH_INTEGRITY_AUDIT_ENABLED'];
const CRONS=['15 20 * * *','45 20 * * *'];
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const bindingList=v=>v?.resources?.bindings;
function same(a,b){return JSON.stringify(canonical(a))===JSON.stringify(canonical(b))}
function canonical(v){return Array.isArray(v)?v.map(canonical):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v}
function bindingMap(v){const list=bindingList(v);if(!Array.isArray(list)||list.some(b=>!b||typeof b.name!=='string'||typeof b.type!=='string'))return null;const m=new Map(list.map(b=>[b.name,b]));return m.size===list.length?m:null}
function activeVersion(deployments){const v=deployments?.deployments?.[0]?.versions;if(!Array.isArray(v)||v.length!==1||v[0].percentage!==100||!UUID.test(v[0].version_id??''))throw Error('Single active version required');return v[0].version_id}
function accessProtected(access){try{const u=new URL(access.location);return [302,303,307,308].includes(access.status)&&u.protocol==='https:'&&u.hostname===TEAM&&!u.port&&!u.username&&!u.password&&u.pathname.startsWith('/cdn-cgi/access/login/')}catch{return false}}
export function evaluate({version,subdomain,schedules,access,dbId}){
 const checks=[],check=(name,ok)=>checks.push({name,ok:ok===true});
 const map=bindingMap(version);check('Unique valid bindings',!!map);
 for(const name of FLAGS){const b=map?.get(name);check(name,b?.type==='plain_text'&&b.text==='1')}
 const db=map?.get('RESEARCH_DB');check('D1 binding',UUID.test(dbId??'')&&db?.type==='d1'&&(db.database_id??db.id)===dbId);
 const r2=map?.get('RESEARCH_BACKUP_BUCKET');check('R2 binding',r2?.type==='r2_bucket'&&r2.bucket_name===BUCKET);
 check('Token stored as secret',map?.get('RESEARCH_API_TOKEN')?.type==='secret_text');
 check('Production URL enabled',subdomain?.enabled===true);
 check('Preview URLs disabled',subdomain?.previews_enabled===false);
 const actual=Array.isArray(schedules?.schedules)?schedules.schedules.map(s=>s.cron):[];
 check('Exact current backup and integrity schedules',same([...actual].sort(),[...CRONS].sort()));
 check('Anonymous console protected by expected Access login',accessProtected(access?.console??{}));
 check('Anonymous API protected by expected Access login',accessProtected(access?.api??{}));
 return checks;
}
// Compare candidate configuration, not code. Secret values are never available via this read API.
export function compareVersions(current,candidate){
 const checks=[],check=(name,ok)=>checks.push({name,ok:ok===true});
 const a=bindingMap(current),b=bindingMap(candidate);
 check('Candidate binding names and types match',!!a&&!!b&&a.size===b.size&&[...a].every(([name,x])=>b.get(name)?.type===x.type));
 check('Candidate non-secret binding metadata matches',!!a&&!!b&&[...a].every(([name,x])=>x.type==='secret_text'||same(x,b.get(name))));
 check('Candidate secret names and types match (not secret values)',!!a&&!!b&&[...a].filter(([,x])=>x.type==='secret_text').every(([n])=>b.get(n)?.type==='secret_text'));
 const sa=current?.resources?.script_runtime,sb=candidate?.resources?.script_runtime;
 check('Candidate compatibility/runtime metadata matches',!!sa&&!!sb&&same(sa,sb));
 return checks;
}
export async function run(env=process.env,fetcher=fetch){
 const account=env.CLOUDFLARE_ACCOUNT_ID,token=env.CLOUDFLARE_API_TOKEN,dbId=env.RESEARCH_D1_DATABASE_ID,candidate=env.RESEARCH_CANDIDATE_VERSION_ID||'';
 if(!/^[a-f0-9]{32}$/i.test(account??'')||!token||!UUID.test(dbId??'')||(candidate&&!UUID.test(candidate)))throw Error('Invalid configuration');
 const base='https://api.cloudflare.com/client/v4/accounts/'+account+'/workers/scripts/'+WORKER;
 async function get(path){
  const res=await fetcher(base+path,{method:'GET',redirect:'error',headers:{Authorization:'Bearer '+token,Accept:'application/json'},signal:AbortSignal.timeout(20000)});
  if(!res.ok)throw Error('API read failed');const j=await res.json();if(j.success!==true||!j.result)throw Error('Invalid API response');return j.result;
 }
 async function probe(path){const r=await fetcher(ORIGIN+path,{method:'GET',redirect:'manual',credentials:'omit',signal:AbortSignal.timeout(20000)});return {status:r.status,location:r.headers.get('location')}}
 const active=activeVersion(await get('/deployments'));
 const [version,subdomain,schedules,console,api]=await Promise.all([get('/versions/'+active),get('/subdomain'),get('/schedules'),probe('/research-workspace'),probe('/api/research/workspace')]);
 if(version.id!==active)throw Error('Version mismatch');
 const checks=evaluate({version,subdomain,schedules,access:{console,api},dbId});
 if(candidate){
  const next=await get('/versions/'+candidate);if(next.id!==candidate||candidate===active)throw Error('Candidate must be a distinct version');
  checks.push(...compareVersions(version,next));
 }
 const [last,sub2,sch2]=await Promise.all([get('/deployments'),get('/subdomain'),get('/schedules')]);
 checks.push({name:'Active version stable',ok:activeVersion(last)===active},{name:'URL settings and schedules stable',ok:same(subdomain,sub2)&&same(schedules,sch2)});
 return {activeVersion:active,candidateVersion:candidate||null,checks,ok:checks.every(c=>c.ok)};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{const r=await run();console.log('Active version: '+r.activeVersion);if(r.candidateVersion)console.log('Candidate version: '+r.candidateVersion);for(const c of r.checks)console.log((c.ok?'PASS ':'FAIL ')+c.name);console.log(r.ok?'READ-ONLY GUARD PASS (not deployment approval)':'RELEASE BLOCKED');process.exitCode=r.ok?0:1}catch{console.error('RELEASE BLOCKED: configuration, permission, network or unexpected response. No changes made.');process.exitCode=1}
}
