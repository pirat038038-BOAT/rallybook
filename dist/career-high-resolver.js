(()=>{'use strict';
// Shared saved player-profile evidence; never makes a provider request.
function careerHighURL(value){const u=String(value||'').split('?')[0].replace(/\/?$/,'/');return /^https:\/\/www\.tennisexplorer\.com\/player\/[^/#]+\/$/.test(u)?u:''}
function careerHighName(value){return (String(value||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]).sort().join(' ')}
// Strong identity bridge for saved sources with abbreviated or variant names.
 // A non-exact name requires the same canonical URL (checked by the caller),
 // explicitly matching tour and both dates of birth; never use a global name search.
function compatibleSavedName(p,r,tour){
 if(careerHighName(p.name)===careerHighName(r.name))return true;
 if(!['men','women'].includes(p.gender)||p.gender!==tour||
    !p.birthDate||p.birthDate!==r.birthDate||!/^\d{4}-\d{2}-\d{2}$/.test(p.birthDate)||
    !Number.isFinite(Date.parse(p.birthDate+'T00:00:00Z'))||
    new Date(p.birthDate+'T00:00:00Z').toISOString().slice(0,10)!==p.birthDate)return false;
 const clean=v=>String(v||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/['’]/g,'').trim();
 const year=v=>clean(v).match(/\s*\((\d{4})\)$/)?.[1];
 if([year(p.name),year(r.name)].some(y=>y&&y!==p.birthDate.slice(0,4)))return false;
 const tokens=v=>clean(v).replace(/\s*\(\d{4}\)$/,'').match(/[\p{L}\p{N}]+/gu)||[];
 const remaining=(full,part)=>{
  const rest=[...full];for(const t of part){const i=rest.indexOf(t);if(i<0)return null;rest.splice(i,1)}return rest;
 };
 const a=tokens(p.name),b=tokens(r.name);
 if(a.length<2||b.length<2)return false;
 const initials=(short,full)=>{
  const m=clean(short).replace(/\s*\(\d{4}\)$/,'').match(/^(.+?)\s+(\p{L})\.$/u);
  if(!m)return false;
  const surname=tokens(m[1]),rest=remaining(full,surname);
  return surname.length>0&&!!rest&&rest.some(t=>t.length>1&&t.startsWith(m[2]));
 };
 // Do not treat two different initials as a middle-name omission.
 if(a.some(t=>t.length===1)||b.some(t=>t.length===1))
  return initials(p.name,b)||initials(r.name,a);
 return !!remaining(a,b)||!!remaining(b,a);
}
function buildCareerHighWtaIndex(data){
 const result=Object.create(null);
 for(const [key,r] of Object.entries(data?.players||{})){
  const url=careerHighURL(r?.explorerUrl),id=key.match(/^women:(\d+)$/)?.[1];
  if(!url||!id||r.provider!=='WTA'||!new RegExp('^https://www\\.wtatennis\\.com/players/'+id+'/[^/?#]+/stats$').test(r.source||''))continue;
  if(Object.prototype.hasOwnProperty.call(result,url))result[url]=null;
  else result[url]=r;
 }
 return result;
}
const indexes=new WeakMap();
const bangkokDate=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'});
function indexFor(data){if(!data||typeof data!=='object')return {};if(!indexes.has(data))indexes.set(data,buildCareerHighWtaIndex(data));return indexes.get(data)}
function resolve(p,discipline,data,wtaIndex=indexFor(data)){
 const TODAY=bangkokDate.format(new Date());
 const url=careerHighURL(p?.url||p?.explorerUrl||p?.profileUrl),name=careerHighName(p?.name),kind=discipline;
 if(!['singles','doubles'].includes(kind))return null;
 if(!url||!name)return null;
 const gender=['men','women'].includes(p.gender)?p.gender:null;
 const matches=(r,t)=>r&&(!gender||t===gender)&&(!p.birthDate||!r.birthDate||p.birthDate===r.birthDate)&&compatibleSavedName(p,r,t);
 const valid=r=>Number.isSafeInteger(r?.rank)&&r.rank>=1&&r.rank<=100000;
 const officialWta=wtaIndex[url],atp=data?.atpPlayers?.[url],explorer=data?.explorerPlayers?.[url],archive=data?.archiveBestPlayers?.[url];
 const evidence=[];
 if(matches(officialWta,'women')&&careerHighURL(officialWta.explorerUrl)===url&&valid(officialWta.records?.[kind]))evidence.push({record:officialWta,tour:'women',source:'WTA Official',rank:officialWta.records[kind],confirmed:true});
 if(atp?.provider==='ATP'&&atp.source===url&&atp.tour==='men'&&matches(atp,'men')&&valid(atp.records?.[kind]))evidence.push({record:atp,tour:'men',source:'ATP Official',rank:atp.records[kind],confirmed:true});
 if(explorer?.provider==='TennisExplorer'&&explorer.source===url&&['men','women'].includes(explorer.tour)&&matches(explorer,explorer.tour)&&valid(explorer.records?.[kind]))evidence.push({record:explorer,tour:explorer.tour,source:'TennisExplorer',rank:explorer.records[kind],confirmed:true});
 if(archive?.source===url&&['men','women'].includes(archive.tour)&&matches(archive,archive.tour)&&valid(archive.records?.[kind]))evidence.push({record:archive,tour:archive.tour,source:'คลังอันดับ',rank:archive.records[kind],confirmed:false});
 if(!evidence.length||new Set(evidence.map(e=>e.tour)).size!==1)return null;
 const confirmed=evidence.filter(e=>e.confirmed);
 const best=confirmed.length?confirmed.reduce((a,b)=>b.rank.rank<a.rank.rank?b:a):evidence[0];
 const dateValid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d&&d<=TODAY;
 const archiveEvidence=evidence.find(e=>!e.confirmed);
 const observed=archiveEvidence?.rank.rank===best.rank.rank?archiveEvidence.rank:
   archiveEvidence?.rank.rank<best.rank.rank?null:
   best.rank.observedHigh||evidence.find(e=>e.source==='TennisExplorer'&&e.rank.rank===best.rank.rank)?.rank.observedHigh;
 const observedDate=observed?.rank===best.rank.rank&&dateValid(observed.date)?observed.date:null;
 const date=dateValid(best.rank.date)?best.rank.date:observedDate;
 // Keep the profile's source-backed value distinct from the best observed historical rank.
 const archiveRank=archiveEvidence?.rank.rank??null,archiveDate=dateValid(archiveEvidence?.rank.date)?archiveEvidence.rank.date:null;
 const comparison=archiveRank===null?'no_archive':!best.confirmed?'archive_only':archiveRank<best.rank.rank?'archive_better':archiveRank===best.rank.rank?'matches':'archive_worse';
 const sourceDisagreement=new Set(confirmed.map(e=>e.rank.rank)).size>1;
 return {rank:best.rank.rank,source:best.source,confirmed:best.confirmed,date,dateObserved:!best.confirmed||!dateValid(best.rank.date)&&!!observedDate,checkedAt:best.rank.checkedAt||best.record.checkedAt||null,archiveRank,archiveDate,comparison,sourceDisagreement,needsReview:comparison==='archive_better'||sourceDisagreement};
}

// Latest ranks from the same directory records that populate the player profile.
function buildProfileRanks(men,women,doubles){
 const singles=new Map(),pairs=new Map();
 const insert=(map,p,t,rank,date,source)=>{
  const url=careerHighURL(p?.url),name=careerHighName(p?.name);
  if(!url||!name||!['men','women'].includes(t))return;
  const entry={name,tour:t,birthDate:p.birthDate||null,rank:Number.isSafeInteger(rank)&&rank>0?rank:null,date:date||null,source:source||null};
  if(map.has(url)){map.set(url,null);return}map.set(url,entry);
 };
 for(const [t,doc] of [['men',men],['women',women]]){
  if(doc?.tour!==t||!Array.isArray(doc.players))continue;
  for(const p of doc.players)if(p)insert(singles,p,t,p.rank,p.rankDate||doc.rankDate,p.rankSource||doc.source);
 }
 for(const p of Object.values(doubles?.players||{}))if(p)insert(pairs,p,p.gender,p.ranking?.rank,p.ranking?.date,p.ranking?.source);
 return {singles,doubles:pairs};
}
function profileRank(p,kind,index){
 const url=careerHighURL(p?.url),name=careerHighName(p?.name);
 if(!url||!name||!['singles','doubles'].includes(kind))return null;
 const r=index?.[kind]?.get(url),gender=['men','women'].includes(p.gender)?p.gender:null;
 if(!r||r.name!==name||(gender&&r.tour!==gender)||(p.birthDate&&r.birthDate&&p.birthDate!==r.birthDate)||!r.rank)return null;
 const date=r.date;
 if(typeof date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(date)||!Number.isFinite(Date.parse(date+'T00:00:00Z'))||new Date(date+'T00:00:00Z').toISOString().slice(0,10)!==date||date>bangkokDate.format(new Date()))return null;
 return r;
}
// Reuse stored snapshots; never query external providers for table display.
const snapshots=new Map(),pending=new Map(),lastAttempts=new Map();
function loadSaved(key,fetcher,valid,now=Date.now()){
 if(pending.has(key))return pending.get(key);
 const old=snapshots.get(key);
 if(lastAttempts.has(key)&&now-lastAttempts.get(key)>=0&&now-lastAttempts.get(key)<120000)return Promise.resolve(old||null);
 lastAttempts.set(key,now);
 const request=Promise.resolve().then(fetcher).then(data=>{if(!valid(data))throw Error('Invalid profile dataset');snapshots.set(key,data);return data}).catch(()=>old||null).finally(()=>pending.delete(key));
 pending.set(key,request);return request;
}
function validProfileData(d){return !!(d&&typeof d==='object'&&['players','atpPlayers','explorerPlayers','archiveBestPlayers'].some(k=>d[k]&&typeof d[k]==='object'&&Object.keys(d[k]).length))}
let compressedSeen=false;
async function readProfileData(read){
 try{
  const data=await read('career-high.json.gz');
  if(!validProfileData(data))throw Error('Invalid compressed profile');
  compressedSeen=true;return data;
 }catch(e){if(compressedSeen)throw e}
 const legacy=await read('career-high.json');
 if(!validProfileData(legacy))throw Error('Invalid legacy profile');
 return legacy;
}
window.RallybookCareerHigh={resolve,buildCareerHighWtaIndex,url:careerHighURL,buildProfileRanks,profileRank,loadSaved,readProfileData};
})();
