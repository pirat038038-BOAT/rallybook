// Read-only career-high coverage audit for the retained upcoming registry.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8');
const context=vm.createContext({window:{},Intl,Date});
vm.runInContext(read('dist/career-high-resolver.js'),context);
const daily=read('dist/daily.js'),start=daily.indexOf('function careerHighURL('),end=daily.indexOf('function dailyCareerHighCoverageHTML(',start);
if(start<0||end<0)throw Error('Daily lookup entry points missing');
vm.runInContext(daily.slice(start,end)+';window.auditLookup={dailyCareerHigh,buildCareerHighWtaIndex,careerHighSideMembers}',context);
const api=context.window.auditLookup;
const data=JSON.parse(read('dist/career-high.json')),registry=JSON.parse(read('dist/daily/upcoming-registry.json')),history=JSON.parse(read('dist/ranking-history.json'));
const index=api.buildCareerHighWtaIndex(data);
const ranked=Object.fromEntries(Object.entries(history.types||{}).map(([k,v])=>[k,new Set(v.players||[])]));
const exceptions=Object.fromEntries(Object.entries(history.types||{}).map(([k,v])=>[k,new Set(v.exceptionPlayers||[])]));
const counts={},publicationCandidates={};let checked=0;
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
for(const [key,p] of Object.entries(registry.players||{})){
 if(key.startsWith('doubles-team/')||p.members?.length)continue;
 checked++;
 for(const kind of ['singles','doubles']){
  const type=(['men','women'].includes(p.gender)?p.gender:'unknown')+'-'+kind;
  const c=counts[type]??={slots:0,confirmed:0,archiveOnly:0,review:0,storedButUnresolved:0,historyCandidate:0,historyExceptionCandidate:0,unlinked:0,unknownTour:0,noStoredRank:0};
  c.slots++;
  const value=api.dailyCareerHigh(p,kind,data,index);
  if(value){c[value.needsReview?'review':value.confirmed?'confirmed':'archiveOnly']++;continue}
  const url=normalizeURL(p.url||p.explorerUrl||p.profileUrl);
  const hasStored=!!url&&[index[url],data.atpPlayers?.[url],data.explorerPlayers?.[url],data.archiveBestPlayers?.[url]].some(r=>Number.isSafeInteger(r?.records?.[kind]?.rank)&&r.records[kind].rank>0);
  const reason=missingReason(url,type,hasStored);
  c[reason]++;
  if(reason==='historyCandidate'||reason==='historyExceptionCandidate'){
   (publicationCandidates[type]??=[]).push({url,reason});
  }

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
// Optional offline diagnostic: list membership alone is not positive ranking evidence.
// Keep this separate from hourly totals; CI may scan the retained publications.
function scanPublications(){
 const zlib=require('node:zlib');
 const result={};
 for(const [type,candidates] of Object.entries(publicationCandidates)){
  const [tour,kind]=type.split('-'),positive=new Set(),pubs=history.types[type]?.publications||{};
  const wanted=new Set(candidates.map(c=>c.url));
  let checked=0,skipped=0;
  for(const [date,entry] of Object.entries(pubs)){
   const route=tour==='men'?'atp-men':'wta-women';
   const base='https://www.tennisexplorer.com/ranking/'+route+'/';
   const sources=[base+'?date='+date+'&t='+kind,base+date.slice(0,4)+'/?date='+date+'&t='+kind];
   const expected='daily/rankings/'+date+'-'+type+'.json.gz';
   if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||date>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date())||entry.date!==date||entry.path!==expected||entry.provider!=='TennisExplorer'||entry.positiveOnly!==false||!sources.includes(entry.source)){skipped++;continue}
   let doc;try{doc=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root,'dist',expected))))}catch{skipped++;continue}
   if(doc.date!==date||doc.gender!==tour||doc.discipline!==kind||doc.complete!==true||doc.source!==entry.source||!doc.players||Object.keys(doc.players).length!==entry.count||entry.count<100||!Object.entries(doc.players).every(([url,row])=>normalizeURL(url)===url&&Number.isSafeInteger(row?.rank)&&row.rank>0&&row.rank<=100000)||!Object.values(doc.players).some(row=>row.rank===1)){skipped++;continue}
   checked++;
   for(const url of wanted)if(Object.hasOwn(doc.players,url))positive.add(url);
  }
  const groups={};
  for(const c of candidates){
   const g=groups[c.reason]??={slots:0,positiveRow:0,noPositiveInScanned:0,notScanned:0};
   g.slots++;
   g[positive.has(c.url)?'positiveRow':checked?'noPositiveInScanned':'notScanned']++;
  }
  result[type]={checkedPublications:checked,skippedPublications:skipped,groups};
 }
 return {scope:'retained indexed complete TennisExplorer publications only; positive URL row is not identity verification or career-high evidence; absence in scanned files does not establish never ranked',byType:result};
}
if(process.argv.includes('--scan-publications'))console.log('TENNIS_DAILY_HISTORY_EVIDENCE_AUDIT '+JSON.stringify(scanPublications()));
// Team records are not individual profiles. Report unresolved teams separately.
const teamRecovery={teamsWithoutMembers:0,memberSlots:0,linked:0,unlinked:0,confirmed:0,archiveOnly:0,review:0,linkedMissingRank:0,fullyLinkedTeams:0};
for(const [key,side] of Object.entries(registry.players||{})){
 if(!key.startsWith('doubles-team/')||side.members?.length)continue;
 teamRecovery.teamsWithoutMembers++;teamRecovery.memberSlots+=2;
 const members=api.careerHighSideMembers(key,side,registry.players,side.gender).careerHighMembers||[null,null];
 if(members.every(Boolean))teamRecovery.fullyLinkedTeams++;
 for(const p of members){
  if(!p){teamRecovery.unlinked++;continue}
  teamRecovery.linked++;
  const h=api.dailyCareerHigh(p,'doubles',data,index);
  teamRecovery[h?.needsReview?'review':h?.confirmed?'confirmed':h?'archiveOnly':'linkedMissingRank']++;
 }
}
if(teamRecovery.linked+teamRecovery.unlinked!==teamRecovery.memberSlots||teamRecovery.confirmed+teamRecovery.archiveOnly+teamRecovery.review+teamRecovery.linkedMissingRank!==teamRecovery.linked)throw Error('Team coverage accounting mismatch');
console.log('TENNIS_DAILY_CAREER_HIGH_LOCAL_AUDIT '+JSON.stringify({checkedRegistryEntries:checked,sourceCheckedAt:data.combinedCoverage?.checkedAt||null,scope:'upcoming registry individual entries, excluding doubles team records; both disciplines separately; historical and exception candidates are not recovered ranks; unknown tour and missing identity separated',total,byType:counts,teamRecovery}));
