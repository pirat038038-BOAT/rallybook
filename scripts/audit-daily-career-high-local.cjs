// Read-only career-high coverage audit. No external providers or player data exports.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8');
const context=vm.createContext({window:{},Intl,Date});
vm.runInContext(read('dist/career-high-resolver.js'),context);
const daily=read('dist/daily.js'),start=daily.indexOf('function careerHighURL('),end=daily.indexOf('function dailyCareerHighCoverageHTML(',start);
if(start<0||end<0)throw Error('Daily lookup entry points missing');
vm.runInContext(daily.slice(start,end)+';window.auditLookup={dailyCareerHigh,buildCareerHighWtaIndex}',context);
const api=context.window.auditLookup,resolver=context.window.RallybookCareerHigh;
const data=JSON.parse(read('dist/career-high.json')),registry=JSON.parse(read('dist/daily/upcoming-registry.json')),history=JSON.parse(read('dist/ranking-history.json'));
const index=api.buildCareerHighWtaIndex(data);
const ranked=Object.fromEntries(Object.entries(history.types||{}).map(([k,v])=>[k,new Set(v.players||[])]));
const validTour=t=>['men','women'].includes(t);
const linked=p=>typeof resolver.profileURL==='function'?resolver.profileURL(p,data):resolver.url(p?.url);
const isTeam=(key,p)=>key.startsWith('doubles-team/')||String(p.url||'').includes('/doubles-team/')||Array.isArray(p.members);
const people=new Map(),teams={withMembers:0,withoutMembers:0,memberSlots:0,missingMemberSlots:0,unlinkedMemberSlots:0,duplicateLinkedMemberSlots:0,newLinkedMembers:0};
const teamRecovery={teamsWithNoMembers:0,candidateSlots:0,recoveredSlots:0,confirmed:0,archiveOnly:0,review:0,stillMissing:0,teamsFullyRecoverable:0,teamsPartlyRecoverable:0};
let individualEntries=0;
for(const [key,p] of Object.entries(registry.players||{})){
 if(isTeam(key,p))continue;
 individualEntries++;
 people.set(linked(p)||'entry:'+key,p);
}
for(const [key,p] of Object.entries(registry.players||{})){
 if(!isTeam(key,p))continue;
 const members=Array.isArray(p.members)?p.members.slice(0,2):[];
 teams[members.length?'withMembers':'withoutMembers']++;
 teams.missingMemberSlots+=2-members.length;
 if(!members.length){
  teamRecovery.teamsWithNoMembers++;
  teamRecovery.candidateSlots+=2;
  const recovered=typeof resolver.savedTeamMembers==='function'&&p.url==='https://www.tennisexplorer.com/'+key+'/'?resolver.savedTeamMembers(p,data,index,p.gender):[];
  let n=0;
  for(const m of recovered){
   if(!m)continue;
   const value=api.dailyCareerHigh(m,'doubles',data,index);
   if(!value)continue;
   n++;teamRecovery[value.needsReview?'review':value.confirmed?'confirmed':'archiveOnly']++;
  }
  teamRecovery.recoveredSlots+=n;teamRecovery.stillMissing+=2-n;
  if(n===2)teamRecovery.teamsFullyRecoverable++;
  else if(n===1)teamRecovery.teamsPartlyRecoverable++;
 }
 teams.memberSlots+=members.length;
 for(const m of members){
  if(!m||typeof m!=='object'){teams.unlinkedMemberSlots++;continue}
  const player={...m,gender:validTour(m.gender)?m.gender:validTour(p.gender)?p.gender:null};
  const url=linked(player);
  if(!url){teams.unlinkedMemberSlots++;continue}
  if(people.has(url)){teams.duplicateLinkedMemberSlots++;continue}
  people.set(url,player);teams.newLinkedMembers++;
 }
}
const empty=()=>({slots:0,confirmed:0,archiveOnly:0,review:0,storedButUnresolved:0,historyCandidate:0,noStoredRank:0,unlinked:0});
const counts={},total=empty();
for(const p of people.values()){
 for(const kind of ['singles','doubles']){
  const type=(validTour(p.gender)?p.gender:'unknown')+'-'+kind;
  const c=counts[type]??=empty();
  const value=api.dailyCareerHigh(p,kind,data,index),url=linked(p);
  let state;
  if(value)state=value.needsReview?'review':value.confirmed?'confirmed':'archiveOnly';
  else if(!url)state='unlinked';
  else if([index[url],data.atpPlayers?.[url],data.explorerPlayers?.[url],data.archiveBestPlayers?.[url]].some(r=>Number.isSafeInteger(r?.records?.[kind]?.rank)&&r.records[kind].rank>0))state='storedButUnresolved';
  else if((validTour(p.gender)?[p.gender]:['men','women']).some(t=>ranked[t+'-'+kind]?.has(url)))state='historyCandidate';
  else state='noStoredRank';
  for(const g of [c,total]){g.slots++;g[state]++}
 }
}
for(const c of [...Object.values(counts),total]){
 const available=c.confirmed+c.archiveOnly+c.review;
 if(available+c.storedButUnresolved+c.historyCandidate+c.noStoredRank+c.unlinked!==c.slots)throw Error('Coverage accounting mismatch');
 c.available=available;c.availablePct=c.slots?Math.round(available/c.slots*10000)/100:null;
 c.confirmedPct=c.slots?Math.round(c.confirmed/c.slots*10000)/100:null;
 c.storedLinkPct=available+c.storedButUnresolved?Math.round(available/(available+c.storedButUnresolved)*10000)/100:null;
 c.target90Slots=Math.ceil(c.slots*.9);c.shortfall90Available=Math.max(0,c.target90Slots-available);c.shortfall90Confirmed=Math.max(0,c.target90Slots-c.confirmed);
}
if(teams.memberSlots!==teams.unlinkedMemberSlots+teams.duplicateLinkedMemberSlots+teams.newLinkedMembers)throw Error('Team accounting mismatch');
if(total.slots!==people.size*2)throw Error('Player accounting mismatch');
console.log('TENNIS_DAILY_CAREER_HIGH_LOCAL_AUDIT '+JSON.stringify({checkedRegistryEntries:individualEntries,uniqueAuditedProfiles:people.size,registryAsOf:registry.asOf||null,sourceCheckedAt:data.combinedCoverage?.checkedAt||null,scope:'Retained upcoming registry; linked individual profiles deduplicated by URL, unresolved individual entries kept separate; both disciplines audited separately, not daily match slots; unknown team members counted separately; historical candidates are not recovered ranks',teams,teamRecovery:{...teamRecovery,scope:'registry-only recovery preview; individual rank display requires verified fixture evidence, not a count of published matches'},total,byType:counts}));
