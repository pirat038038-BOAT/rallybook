// Read-only career-high coverage audit for the retained upcoming registry.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8');
const context=vm.createContext({window:{},Intl,Date});
vm.runInContext(read('dist/career-high-resolver.js'),context);
const daily=read('dist/daily.js'),start=daily.indexOf('function careerHighURL('),end=daily.indexOf('function dailyCareerHighCoverageHTML(',start);
if(start<0||end<0)throw Error('Daily lookup entry points missing');
vm.runInContext(daily.slice(start,end)+';window.auditLookup={dailyCareerHigh,buildCareerHighWtaIndex}',context);
const api=context.window.auditLookup;
const data=JSON.parse(read('dist/career-high.json')),registry=JSON.parse(read('dist/daily/upcoming-registry.json')),history=JSON.parse(read('dist/ranking-history.json'));
const index=api.buildCareerHighWtaIndex(data);
const ranked=Object.fromEntries(Object.entries(history.types||{}).map(([k,v])=>[k,new Set(v.players||[])]));
const counts={};let checked=0;
for(const p of Object.values(registry.players||{})){
 if(p.members?.length)continue;
 checked++;
 for(const kind of ['singles','doubles']){
  const type=(['men','women'].includes(p.gender)?p.gender:'unknown')+'-'+kind;
  const c=counts[type]??={slots:0,confirmed:0,archiveOnly:0,review:0,storedButUnresolved:0,historyCandidate:0,noStoredRank:0};
  c.slots++;
  const value=api.dailyCareerHigh(p,kind,data,index);
  if(value){c[value.needsReview?'review':value.confirmed?'confirmed':'archiveOnly']++;continue}
  const hasStored=[index[p.url],data.atpPlayers?.[p.url],data.explorerPlayers?.[p.url],data.archiveBestPlayers?.[p.url]].some(r=>Number.isSafeInteger(r?.records?.[kind]?.rank)&&r.records[kind].rank>0);
  if(hasStored)c.storedButUnresolved++;
  else if(ranked[type]?.has(p.url))c.historyCandidate++;
  else c.noStoredRank++;
 }
}
for(const c of Object.values(counts)){
 const available=c.confirmed+c.archiveOnly+c.review;
 if(available+c.storedButUnresolved+c.historyCandidate+c.noStoredRank!==c.slots)throw Error('Coverage accounting mismatch');
 c.available=available;c.availablePct=c.slots?Math.round(available/c.slots*10000)/100:null;
 c.storedLinkPct=available+c.storedButUnresolved?Math.round(available/(available+c.storedButUnresolved)*10000)/100:null;
}
console.log('TENNIS_DAILY_CAREER_HIGH_LOCAL_AUDIT '+JSON.stringify({checkedRegistryEntries:checked,sourceCheckedAt:data.combinedCoverage?.checkedAt||null,scope:'upcoming registry individual entries; both disciplines separately; historical candidates are not recovered ranks',byType:counts}));
