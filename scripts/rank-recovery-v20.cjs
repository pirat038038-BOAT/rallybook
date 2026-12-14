/* V20: local recovery planner. Only previously retrieved, trusted-source
   snapshots are candidates. Never modifies the original archive or dist. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),crypto=require('node:crypto');
const categories=['men-singles','women-singles','men-doubles','women-doubles'];
const validDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(Date.parse(d)).toISOString().slice(0,10)===d;
const rankOK=n=>Number.isSafeInteger(n)&&n>0;
function sourceOK(v){try{const u=new URL(v);return u.protocol==='https:'&&!u.username&&!u.password}catch{return false}}
function candidateRows(s,category,date){
 if(!s||s.gender+'-'+s.discipline!==category||s.date!==date||s.complete!==true||!sourceOK(s.source)||!s.players||typeof s.players!=='object'||Array.isArray(s.players))return null;
 const rows=Object.entries(s.players).map(([key,row])=>[key,row?.rank]);
 return rows.length&&rows.every(([key,rank])=>sourceOK(key)&&rankOK(rank))?rows:null;
}
function planRecovery(archive,category,candidates){
 if(!categories.includes(category)||!validDate(archive?.today)||!Array.isArray(archive.expected)||!Array.isArray(archive.publications)||!archive.players||typeof archive.players!=='object')throw Error('Invalid archive/category');
 const dates=[...new Set(archive.expected.filter(d=>validDate(d)&&d<=archive.today))].sort(),pubs=new Map(),byDate=new Map(),existing=new Map();
 archive.publications.forEach((p,i)=>{const date=p?.[0];if(!pubs.has(date))pubs.set(date,[]);pubs.get(date).push({p,i})});
 for(const s of candidates){if(s?.gender+'-'+s?.discipline!==category||!validDate(s?.date)||s.date>archive.today)continue;if(!byDate.has(s.date))byDate.set(s.date,[]);byDate.get(s.date).push(s)}
 for(const [url,records] of Object.entries(archive.players)){
  if(!Array.isArray(records))throw Error('Malformed archived profile: '+url);
  for(const item of records){
   if(!Array.isArray(item)||item.length!==2||!Number.isSafeInteger(item[0])||item[0]<0||item[0]>=archive.publications.length||!rankOK(item[1]))throw Error('Malformed archived ranking: '+url);
   const [i,rank]=item;if(!existing.has(i))existing.set(i,new Map());
   const map=existing.get(i);if(map.has(url))throw Error('Duplicate archived reference: '+url);map.set(url,rank);
  }
 }
 const queue=[],ready=[],signature=rows=>JSON.stringify([...rows].sort((a,b)=>a[0].localeCompare(b[0])));
 for(const date of dates){
  const current=pubs.get(date)||[];
  if(current.length===1&&current[0].p[2]===true)continue;
  const row={category,date,status:'',existingRecords:current.length===1?(existing.get(current[0].i)?.size||0):0,candidates:0,source:null};
  queue.push(row);
  if(archive.calendarVerified!==true){row.status='calendar_unverified';continue}
  if(current.length>1){row.status='archive_conflict';continue}
  const raw=byDate.get(date)||[],valid=raw.map(s=>({s,rows:candidateRows(s,category,date)})).filter(v=>v.rows);
  row.candidates=valid.length;
  if(!valid.length){row.status=raw.length?'candidate_invalid':'candidate_missing';continue}
  const sig=signature(valid[0].rows);
  if(valid.some(v=>signature(v.rows)!==sig)){row.status='candidate_conflict';continue}
  const chosen=valid[0],map=new Map(chosen.rows),prior=current.length?existing.get(current[0].i)||new Map():new Map();
  if([...prior].some(([url,rank])=>map.get(url)!==rank)){row.status='would_change_verified_rank';continue}
  row.status=current.length?'ready_upgrade':'ready_missing';row.source=chosen.s.source;row.newRecords=map.size-prior.size;
  ready.push({date,snapshot:chosen.s});
 }
 return {category,asOf:archive.today,calendarVerified:archive.calendarVerified===true,expected:dates.length,queue,ready};
}
function readGzip(file){return JSON.parse(z.gunzipSync(fs.readFileSync(file)))}
function loadCandidates(dirs){const snapshots=[];for(const dir of dirs){for(const e of fs.readdirSync(dir,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){if(e.isFile()&&e.name.endsWith('.json.gz'))snapshots.push(readGzip(path.join(dir,e.name)))}}return snapshots}
function stageRecovery(plan,dir){
 const root=path.resolve(dir),dist=path.resolve(__dirname,'../dist');
 if(root===dist||root.startsWith(dist+path.sep))throw Error('Stage outside dist');
 fs.mkdirSync(root,{recursive:true});const real=fs.realpathSync(root),realDist=fs.existsSync(dist)?fs.realpathSync(dist):dist;
 if(real===realDist||real.startsWith(realDist+path.sep))throw Error('Stage outside dist');
 const files=plan.ready.map(({date,snapshot})=>({name:'recovery-'+plan.category+'-'+date+'.json.gz',body:z.gzipSync(Buffer.from(JSON.stringify(snapshot)))}));
 for(const f of files)if(fs.existsSync(path.join(real,f.name)))throw Error('Existing staged file: '+f.name);
 for(const f of files)fs.writeFileSync(path.join(real,f.name),f.body,{flag:'wx'});
 return files.map(f=>({file:f.name,sha256:crypto.createHash('sha256').update(f.body).digest('hex')}));
}
function main(){
 const [category,archivePath,...args]=process.argv.slice(2),at=args.indexOf('--stage-dir'),dirs=at<0?args:args.slice(0,at),stage=at<0?null:args[at+1];
 if(!categories.includes(category)||!archivePath||!dirs.length||(at>=0&&(!stage||args.length!==at+2)))throw Error('Usage: node scripts/rank-recovery-v20.cjs CATEGORY ARCHIVE.json.gz CANDIDATE_DIR [CANDIDATE_DIR...] [--stage-dir DIR]');
 const plan=planRecovery(readGzip(archivePath),category,loadCandidates(dirs));
 const {ready,...report}=plan;console.log(JSON.stringify({...report,readyCount:ready.length,staged:stage?stageRecovery(plan,stage):[]},null,2));
}
module.exports={planRecovery,stageRecovery};
if(require.main===module)main();
