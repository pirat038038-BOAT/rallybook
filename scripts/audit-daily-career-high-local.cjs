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
const exceptions=Object.fromEntries(Object.entries(history.types||{}).map(([k,v])=>[k,new Set(v.exceptionPlayers||[])]));
const counts={};let checked=0;
const normalizeURL=context.window.RallybookCareerHigh.url;
function missingReason(url,type,hasStored){
 if(!url)return 'unlinked';
 if(hasStored)return 'storedButUnresolved';
 if(ranked[type]?.has(url))return 'historyCandidate';
 if(exceptions[type]?.has(url))return 'historyExceptionCandidate';
 if(!ranked[type])return 'unknownTour';
 return 'noStoredRank';
}
if(missingReason('', 'men-singles',false)!=='unlinked'||missingReason('x','unknown-singles',true)!=='storedButUnresolved'||missingReason('x','unknown-singles',false)!=='unknownTour')throw Error('Missing reason guard failed');
for(const p of Object.values(registry.players||{})){
 if(p.members?.length)continue;
 checked++;
 for(const kind of ['singles','doubles']){
  const type=(['men','women'].includes(p.gender)?p.gender:'unknown')+'-'+kind;
  const c=counts[type]??={slots:0,confirmed:0,archiveOnly:0,review:0,storedButUnresolved:0,historyCandidate:0,historyExceptionCandidate:0,unlinked:0,unknownTour:0,noStoredRank:0};
  c.slots++;
  const value=api.dailyCareerHigh(p,kind,data,index);
  if(value){c[value.needsReview?'review':value.confirmed?'confirmed':'archiveOnly']++;continue}
  const url=normalizeURL(p.url||p.explorerUrl||p.profileUrl);
  const hasStored=!!url&&[index[url],data.atpPlayers?.[url],data.explorerPlayers?.[url],data.archiveBestPlayers?.[url]].some(r=>Number.isSafeInteger(r?.records?.[kind]?.rank)&&r.records[kind].rank>0);
  c[missingReason(url,type,hasStored)]++;

 }
}
for(const c of Object.values(counts)){
 const available=c.confirmed+c.archiveOnly+c.review;
 if(available+c.storedButUnresolved+c.historyCandidate+c.historyExceptionCandidate+c.unlinked+c.unknownTour+c.noStoredRank!==c.slots)throw Error('Coverage accounting mismatch');
 c.missing=c.slots-available;
 c.targetSlots=Math.ceil(c.slots*.9);
 c.confirmedShortfall=Math.max(0,c.targetSlots-c.confirmed);
 c.confirmedPct=c.slots?Math.round(c.confirmed/c.slots*10000)/100:null;
 c.available=available;c.availablePct=c.slots?Math.round(available/c.slots*10000)/100:null;
 c.storedLinkPct=available+c.storedButUnresolved?Math.round(available/(available+c.storedButUnresolved)*10000)/100:null;
}
const total={};
for(const key of ['slots','confirmed','archiveOnly','review','storedButUnresolved','historyCandidate','historyExceptionCandidate','unlinked','unknownTour','noStoredRank','missing','available']){
 total[key]=Object.values(counts).reduce((sum,c)=>sum+c[key],0);
}
total.confirmedPct=total.slots?Math.round(total.confirmed/total.slots*10000)/100:null;
total.availablePct=total.slots?Math.round(total.available/total.slots*10000)/100:null;
total.targetSlots=Math.ceil(total.slots*.9);
total.confirmedShortfall=Math.max(0,total.targetSlots-total.confirmed);
total.storedLinkPct=total.available+total.storedButUnresolved?Math.round(total.available/(total.available+total.storedButUnresolved)*10000)/100:null;
console.log('TENNIS_DAILY_CAREER_HIGH_LOCAL_AUDIT '+JSON.stringify({checkedRegistryEntries:checked,sourceCheckedAt:data.combinedCoverage?.checkedAt||null,scope:'upcoming registry individual entries; both disciplines separately; historical and exception candidates are not recovered ranks; unknown tour and missing identity separated',total,byType:counts}));
