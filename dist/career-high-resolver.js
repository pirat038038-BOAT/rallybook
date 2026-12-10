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
function resolve(p,discipline,data,wtaIndex=indexFor(data)){
 const TODAY=bangkokDate.format(new Date());
 const url=careerHighURL(p?.url||p?.explorerUrl||p?.profileUrl),name=careerHighName(p?.name),kind=discipline;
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
 const best=evidence[0];
 const dateValid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d&&d<=TODAY;
 const archiveEvidence=evidence.find(e=>!e.confirmed);
 const observed=archiveEvidence?.rank.rank===best.rank.rank?archiveEvidence.rank:
   archiveEvidence?.rank.rank<best.rank.rank?null:
   best.rank.observedHigh||(explorer?.records?.[kind]?.rank===best.rank.rank&&matches(explorer,explorer.tour)&&explorer.source===url?explorer.records[kind].observedHigh:null);
 const observedDate=observed?.rank===best.rank.rank&&dateValid(observed.date)?observed.date:null;
 const date=dateValid(best.rank.date)?best.rank.date:observedDate;
 return {rank:best.rank.rank,source:best.source,confirmed:best.confirmed,date,dateObserved:!best.confirmed||!dateValid(best.rank.date)&&!!observedDate,checkedAt:best.record.checkedAt||null};
}

window.RallybookCareerHigh={resolve,buildCareerHighWtaIndex,url:careerHighURL};
})();
