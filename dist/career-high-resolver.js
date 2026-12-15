(()=>{'use strict';
// Shared saved player-profile evidence; never makes a provider request.
function careerHighURL(value){const u=String(value||'').split('?')[0].replace(/\/?$/,'/');return /^https:\/\/www\.tennisexplorer\.com\/player\/[^/#]+\/$/.test(u)?u:''}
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
// Recover a missing profile URL only from an unambiguous stored identity.
// Full name, exact birth date and tour are required; never guess from initials.
const identityIndexes=new WeakMap();
function identityKey(name,birthDate,tour){
 const n=careerHighName(name);
 if(!['men','women'].includes(tour)||n.split(' ').length<2||typeof birthDate!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(birthDate))return '';
 const d=new Date(birthDate+'T00:00:00Z');
 if(!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==birthDate||birthDate>bangkokDate.format(new Date()))return '';
 return JSON.stringify([n,birthDate,tour]);
}
function savedIdentityIndex(data){
 if(!data||typeof data!=='object')return new Map();
 if(identityIndexes.has(data))return identityIndexes.get(data);
 const map=new Map();
 const add=(url,r,tour)=>{
  const key=identityKey(r?.name,r?.birthDate,tour);
  if(!url||!key)return;
  if(!map.has(key))map.set(key,url);
  else if(map.get(key)!==url)map.set(key,null);
 };
 for(const [url,r] of Object.entries(indexFor(data)))if(r)add(url,r,'women');
 for(const [raw,r] of Object.entries(data.atpPlayers||{})){
  const url=careerHighURL(raw);
  if(r?.provider==='ATP'&&r.tour==='men'&&r.source===url)add(url,r,'men');
 }
 for(const [raw,r] of Object.entries(data.explorerPlayers||{})){
  const url=careerHighURL(raw);
  if(r?.provider==='TennisExplorer'&&r.source===url)add(url,r,r.tour);
 }
 for(const [raw,r] of Object.entries(data.archiveBestPlayers||{})){
  const url=careerHighURL(raw);
  if(r?.source===url)add(url,r,r.tour);
 }
 identityIndexes.set(data,map);
 return map;
}
function profileURL(p,data){
 const supplied=[p?.url,p?.explorerUrl,p?.profileUrl].filter(Boolean);
 const urls=[...new Set(supplied.map(careerHighURL).filter(Boolean))];
 if(urls.length===1)return urls[0];
 if(urls.length>1||supplied.length)return '';
 const key=identityKey(p?.name,p?.birthDate,p?.gender);
 return key?savedIdentityIndex(data).get(key)||'':'';
}

function resolve(p,discipline,data,wtaIndex=indexFor(data)){
 const TODAY=bangkokDate.format(new Date());
 const url=profileURL(p,data),name=careerHighName(p?.name),kind=discipline;
 if(!['singles','doubles'].includes(kind))return null;
 if(!url||!name)return null;
 const gender=['men','women'].includes(p.gender)?p.gender:null;
 const matches=(r,t)=>r&&careerHighName(r.name)===name&&(!gender||t===gender)&&(!p.birthDate||!r.birthDate||p.birthDate===r.birthDate);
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
   best.rank.observedHigh||(explorer?.records?.[kind]?.rank===best.rank.rank&&matches(explorer,explorer.tour)&&explorer.source===url?explorer.records[kind].observedHigh:null);
 const observedDate=observed?.rank===best.rank.rank&&dateValid(observed.date)?observed.date:null;
 const date=dateValid(best.rank.date)?best.rank.date:observedDate;
 // Keep the profile's source-backed value distinct from the best observed historical rank.
 const archiveRank=archiveEvidence?.rank.rank??null,archiveDate=dateValid(archiveEvidence?.rank.date)?archiveEvidence.rank.date:null;
 const comparison=archiveRank===null?'no_archive':!best.confirmed?'archive_only':archiveRank<best.rank.rank?'archive_better':archiveRank===best.rank.rank?'matches':'archive_worse';
 const sourceDisagreement=new Set(confirmed.map(e=>e.rank.rank)).size>1;
 return {rank:best.rank.rank,source:best.source,confirmed:best.confirmed,date,dateObserved:!best.confirmed||!dateValid(best.rank.date)&&!!observedDate,checkedAt:best.rank.checkedAt||best.record.checkedAt||null,archiveRank,archiveDate,comparison,sourceDisagreement,needsReview:comparison==='archive_better'||sourceDisagreement};
}

// A canonical TennisExplorer team key encodes two exact individual profile slugs.
// Recover rank-display identities only, not historical match ranks or team results.
function savedTeamMembers(team,data,wtaIndex=indexFor(data),gender){
 const url=String(team?.url||'');
 const m=/^https:\/\/www\.tennisexplorer\.com\/doubles-team\/([a-z0-9-]+)\/([a-z0-9-]+)\/$/.exec(url);
 if(!m||m[1]===m[2]||!team?.name||team.members?.length)return [];
 return m.slice(1).map(slug=>{
  const u='https://www.tennisexplorer.com/player/'+slug+'/';
  const w=wtaIndex[u],a=data?.atpPlayers?.[u],e=data?.explorerPlayers?.[u],h=data?.archiveBestPlayers?.[u];
  const records=[
   w?.provider==='WTA'&&careerHighURL(w.explorerUrl)===u?{r:w,tour:'women'}:null,
   a?.provider==='ATP'&&a.source===u&&a.tour==='men'?{r:a,tour:'men'}:null,
   e?.provider==='TennisExplorer'&&e.source===u?{r:e,tour:e.tour}:null,
   h?.source===u?{r:h,tour:h.tour}:null
  ].filter(x=>x&&['men','women'].includes(x.tour)&&careerHighName(x.r.name));
  if(!records.length||new Set(records.map(x=>x.tour)).size!==1||new Set(records.map(x=>careerHighName(x.r.name))).size!==1)return null;
  const {r,tour}=records[0],births=new Set(records.map(x=>x.r.birthDate).filter(Boolean));
  if(births.size>1||(['men','women'].includes(gender)&&gender!==tour)||(['men','women'].includes(team.gender)&&team.gender!==tour))return null;
  const player={url:u,name:r.name,gender:tour,birthDate:[...births][0]||null};
  return resolve(player,'doubles',data,wtaIndex)?player:null;
 });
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
window.RallybookCareerHigh={resolve,buildCareerHighWtaIndex,url:careerHighURL,profileURL,savedTeamMembers,buildProfileRanks,profileRank,loadSaved,readProfileData};
})();
