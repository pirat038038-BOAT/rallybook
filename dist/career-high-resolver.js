(()=>{'use strict';
// Shared saved player-profile evidence; never makes a provider request.
function careerHighURL(value){const u=String(value||'').trim().split(/[?#]/)[0].replace(/^https?:\/\/(?:www\.)?tennisexplorer\.com\//i,'https://www.tennisexplorer.com/').replace(/\/?$/,'/');return /^https:\/\/www\.tennisexplorer\.com\/player\/[^/#]+\/$/.test(u)?u:''}
function careerHighName(value){return (String(value||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]).sort().join(' ')}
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
// Canonicalize stored keys as well as fixture URLs. Ambiguous keys are rejected.
const savedIndexes=new WeakMap();
function savedRecord(data,section,value){
 const url=careerHighURL(value),records=data?.[section];
 if(!url||!records||typeof records!=='object')return null;
 let index=savedIndexes.get(records);
 if(!index){
  index=new Map();
  for(const [key,record] of Object.entries(records)){
   const canonical=careerHighURL(key);
   if(!canonical)continue;
   index.set(canonical,index.has(canonical)?null:record);
  }
  savedIndexes.set(records,index);
 }
 return index.get(url)||null;
}
function resolveExact(p,discipline,data,wtaIndex){
 const TODAY=bangkokDate.format(new Date());
 const url=[p?.explorerUrl,p?.url,p?.profileUrl].map(careerHighURL).find(Boolean)||'',name=careerHighName(p?.name),kind=discipline;
 if(!['singles','doubles'].includes(kind))return null;
 if(!url||!name)return null;
 const gender=['men','women'].includes(p.gender)?p.gender:null;
 const matches=(r,t)=>r&&careerHighName(r.name)===name&&(!gender||t===gender)&&(!p.birthDate||!r.birthDate||p.birthDate===r.birthDate);
 const valid=r=>Number.isSafeInteger(r?.rank)&&r.rank>=1&&r.rank<=100000;
 const officialWta=wtaIndex[url],atp=savedRecord(data,'atpPlayers',url),explorer=savedRecord(data,'explorerPlayers',url),archive=savedRecord(data,'archiveBestPlayers',url);
 const dateValid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d&&d<=TODAY;
 const evidence=[];
 if(matches(officialWta,'women')&&careerHighURL(officialWta.explorerUrl)===url&&valid(officialWta.records?.[kind]))evidence.push({record:officialWta,tour:'women',source:'WTA Official',rank:officialWta.records[kind],confirmed:true});
 if(atp?.provider==='ATP'&&careerHighURL(atp.source)===url&&atp.tour==='men'&&matches(atp,'men')&&valid(atp.records?.[kind]))evidence.push({record:atp,tour:'men',source:'ATP Official',rank:atp.records[kind],confirmed:true});
 if(explorer?.provider==='TennisExplorer'&&careerHighURL(explorer.source)===url&&['men','women'].includes(explorer.tour)&&matches(explorer,explorer.tour)&&valid(explorer.records?.[kind]))evidence.push({record:explorer,tour:explorer.tour,source:'TennisExplorer',rank:explorer.records[kind],confirmed:true});
 if(!archive?.identityConflict&&careerHighURL(archive?.source)===url&&['men','women'].includes(archive.tour)&&matches(archive,archive.tour)&&valid(archive.records?.[kind])&&(!archive.records[kind].date||dateValid(archive.records[kind].date)))evidence.push({record:archive,tour:archive.tour,source:'คลังอันดับ',rank:archive.records[kind],confirmed:false});
 if(!evidence.length||new Set(evidence.map(e=>e.tour)).size!==1)return null;
 const confirmed=evidence.filter(e=>e.confirmed);
 const best=confirmed[0]||evidence[0];
 const archiveEvidence=evidence.find(e=>!e.confirmed);
 const observed=archiveEvidence?.rank.rank===best.rank.rank?archiveEvidence.rank:
   archiveEvidence?.rank.rank<best.rank.rank?null:
   best.rank.observedHigh||(explorer?.records?.[kind]?.rank===best.rank.rank&&matches(explorer,explorer.tour)&&careerHighURL(explorer.source)===url?explorer.records[kind].observedHigh:null);
 const observedDate=observed?.rank===best.rank.rank&&dateValid(observed.date)?observed.date:null;
 const date=dateValid(best.rank.date)?best.rank.date:observedDate;
 // Keep the profile's source-backed value distinct from the best observed historical rank.
 const archiveRank=archiveEvidence?.rank.rank??null,archiveDate=dateValid(archiveEvidence?.rank.date)?archiveEvidence.rank.date:null;
 const comparison=archiveRank===null?'no_archive':!best.confirmed?'archive_only':archiveRank<best.rank.rank?'archive_better':archiveRank===best.rank.rank?'matches':'archive_worse';
 const sourceDisagreement=new Set(confirmed.map(e=>e.rank.rank)).size>1;
 return {rank:best.rank.rank,source:best.source,confirmed:best.confirmed,date,dateObserved:!best.confirmed||!dateValid(best.rank.date)&&!!observedDate,checkedAt:best.rank.checkedAt||best.record.checkedAt||null,archiveRank,archiveDate,archiveSource:archiveEvidence?.rank.source||null,comparison,sourceDisagreement,needsReview:comparison==='archive_better'||sourceDisagreement||!!archiveEvidence?.rank.conflictingObservation||(!!archive?.identityConflict&&matches(archive,archive.tour))};
}

// Fixtures may abbreviate given names or omit middle names. Use the exact
// saved player URL as the identity anchor; never search for a similar name globally.
function resolve(p,discipline,data,wtaIndex=indexFor(data)){
 const exact=resolveExact(p,discipline,data,wtaIndex);
 if(exact)return exact;
 const url=[p?.explorerUrl,p?.url,p?.profileUrl].map(careerHighURL).find(Boolean)||'';
 if(!url||!['singles','doubles'].includes(discipline))return null;
 const normalize=s=>String(s||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/['’]/g,'').trim();
 const year=s=>normalize(s).match(/\s*\((\d{4})\)$/)?.[1];
 const tokens=s=>normalize(s).replace(/\s*\(\d{4}\)$/,'').match(/[\p{L}\p{N}]+/gu)||[];
 const key=s=>tokens(s).sort().join(' ');
 // Multiset subtraction preserves repeated names and compound surnames.
 const remaining=(full,part)=>{
  const rest=[...full];
  for(const t of part){const i=rest.indexOf(t);if(i<0)return null;rest.splice(i,1)}
  return rest;
 };
 const wta=wtaIndex?.[url],atp=savedRecord(data,'atpPlayers',url),te=savedRecord(data,'explorerPlayers',url),archive=savedRecord(data,'archiveBestPlayers',url);
 const candidates=[
  wta?.provider==='WTA'&&careerHighURL(wta.explorerUrl)===url?{r:wta,tour:'women'}:null,
  atp?.provider==='ATP'&&careerHighURL(atp.source)===url&&atp.tour==='men'?{r:atp,tour:'men'}:null,
  te?.provider==='TennisExplorer'&&careerHighURL(te.source)===url?{r:te,tour:te.tour}:null,
  careerHighURL(archive?.source)===url?{r:archive,tour:archive.tour}:null
 ].filter(c=>c&&['men','women'].includes(c.tour)&&key(c.r.name));
 if(!candidates.length||new Set(candidates.map(c=>key(c.r.name))).size!==1||new Set(candidates.map(c=>c.tour)).size!==1)return null;
 const {r,tour}=candidates[0],births=new Set(candidates.map(c=>c.r.birthDate).filter(Boolean));
 if((['men','women'].includes(p.gender)&&p.gender!==tour)||births.size>1||(p.birthDate&&births.size&&!births.has(p.birthDate)))return null;
 const years=new Set([year(p.name),...candidates.map(c=>year(c.r.name))].filter(Boolean));
 const dob=p.birthDate||[...births][0];
 if(years.size>1||(years.size&&(!dob||!years.has(String(dob).slice(0,4)))))return null;
 const full=tokens(r.name),fixture=tokens(p.name);
 const alias=normalize(p.name).match(/^(.+?)\s+(\p{L})\.$/u);
 let compatible=false;
 if(alias){
  const surname=tokens(alias[1]),rest=remaining(full,surname);
  compatible=surname.length>0&&!!rest&&rest.some(t=>t.length>1&&t.startsWith(alias[2]));
 }else if(fixture.length>=2&&full.length>=2){
  // Two or more complete tokens, same URL, and no contradictory demographic evidence.
  // For omitted middle names require a known tour and DOB, not just a name overlap.
  compatible=key(p.name)===key(r.name)||(['men','women'].includes(p.gender)&&!!dob&&
   (!!remaining(full,fixture)||!!remaining(fixture,full)));
 }
 if(!compatible)return null;
 // The original resolver remains authoritative for source precedence and archive labels.
 // Different spellings of an otherwise identical saved name may be used by sources;
 // evaluate with the selected canonical name rather than manufacturing rank values.
 return resolveExact({...p,url,name:r.name,gender:tour},discipline,data,wtaIndex)||null;
}

// Latest ranks from the same directory records that populate the player profile.
function buildProfileRanks(men,women,doubles){
 const singles=new Map(),pairs=new Map();
 const insert=(map,p,t,rank,date,source)=>{
  const url=[p?.explorerUrl,p?.url,p?.profileUrl].map(careerHighURL).find(Boolean)||'',name=careerHighName(p?.name);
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
 const url=[p?.explorerUrl,p?.url,p?.profileUrl].map(careerHighURL).find(Boolean)||'',name=careerHighName(p?.name);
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
 const request=Promise.resolve().then(fetcher).then(data=>{
  if(!valid(data))throw Error('Invalid profile dataset');
  const prior=Date.parse(old?.combinedCoverage?.checkedAt||''),incoming=Date.parse(data?.combinedCoverage?.checkedAt||'');
  if(Number.isFinite(incoming)&&incoming>now)throw Error('Future profile snapshot');
  if(Number.isFinite(prior)&&(!Number.isFinite(incoming)||incoming<prior))return old;
  snapshots.set(key,data);
  return data;
 }).catch(()=>old||null).finally(()=>pending.delete(key));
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
function loadProfileData(read,now){
 return loadSaved('career-high-profile',()=>readProfileData(read),validProfileData,now);
}
window.RallybookCareerHigh={loadProfileData,resolve,buildCareerHighWtaIndex,url:careerHighURL,savedRecord,buildProfileRanks,profileRank,loadSaved,readProfileData};
})();
