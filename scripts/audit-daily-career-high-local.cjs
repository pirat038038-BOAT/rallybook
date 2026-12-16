// Read-only career-high coverage audit for the retained upcoming registry.
// --details emits unresolved registry entries for a recovery queue (stdout only).
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8');
function audit(data,registry,history,resolver,api,details=false){
 const index=api.buildCareerHighWtaIndex(data);
 const ranked=Object.fromEntries(Object.entries(history.types||{}).map(([k,v])=>[k,new Set((v.players||[]).map(p=>resolver.url(p)).filter(Boolean))]));
 // Inspect raw saved keys too: a collision must count as stored evidence needing
 // review even though the production resolver correctly refuses to use it.
 const raw=new Map();
 for(const section of ['atpPlayers','explorerPlayers','archiveBestPlayers']){
  for(const [key,record] of Object.entries(data[section]||{})){
   const url=resolver.url(key);if(!url)continue;
   if(!raw.has(url))raw.set(url,[]);
   raw.get(url).push(record);
  }
 }
 for(const record of Object.values(data.players||{})){
  const url=resolver.url(record?.explorerUrl);if(!url)continue;
  if(!raw.has(url))raw.set(url,[]);
  raw.get(url).push(record);
 }
 const empty=()=>({slots:0,confirmed:0,archiveOnly:0,review:0,storedButUnresolved:0,historyCandidate:0,noStoredRank:0,unlinked:0});
 const counts={},total=empty(),unresolved=[];let checked=0;
 for(const [key,p] of Object.entries(registry.players||{})){
  if(!p||key.startsWith('doubles-team/')||p.members?.length||String(p.url||'').includes('/doubles-team/'))continue;
  checked++;
  for(const kind of ['singles','doubles']){
   const type=(['men','women'].includes(p.gender)?p.gender:'unknown')+'-'+kind;
   const c=counts[type]??=empty(),url=[p.explorerUrl,p.url,p.profileUrl].map(resolver.url).find(Boolean)||'';
   const value=api.dailyCareerHigh(p,kind,data,index);
   const valid=r=>Number.isSafeInteger(r?.records?.[kind]?.rank)&&r.records[kind].rank>=1&&r.records[kind].rank<=100000;
   const stored=(raw.get(url)||[]).some(valid);
   let state=value?(value.needsReview?'review':value.confirmed?'confirmed':'archiveOnly'):
     !url?'unlinked':stored?'storedButUnresolved':ranked[type]?.has(url)?'historyCandidate':'noStoredRank';
   for(const t of [total,c]){t.slots++;t[state]++}
   if(details&&(!value||value.needsReview))unresolved.push({name:p.name||null,url:url||null,type,state});
  }
 }
 for(const c of [total,...Object.values(counts)]){
  const available=c.confirmed+c.archiveOnly+c.review;
  if(available+c.storedButUnresolved+c.historyCandidate+c.noStoredRank+c.unlinked!==c.slots)throw Error('Coverage accounting mismatch');
  c.confirmedPct=c.slots?Math.round(c.confirmed/c.slots*10000)/100:null;
  c.available=available;c.availablePct=c.slots?Math.round(available/c.slots*10000)/100:null;
  c.storedLinkPct=available+c.storedButUnresolved?Math.round(available/(available+c.storedButUnresolved)*10000)/100:null;
 }
 return {checkedRegistryEntries:checked,sourceCheckedAt:data.combinedCoverage?.checkedAt||null,scope:'upcoming registry individual entries; both disciplines separately; historical candidates are not recovered ranks',total,byType:counts,...(details?{unresolved}: {})};
}
module.exports={audit};
if(require.main===module){
 const context=vm.createContext({window:{},Intl,Date});
 vm.runInContext(read('dist/career-high-resolver.js'),context);
 const daily=read('dist/daily.js'),start=daily.indexOf('function careerHighURL('),end=daily.indexOf('function dailyCareerHighCoverageHTML(',start);
 if(start<0||end<0)throw Error('Daily lookup entry points missing');
 vm.runInContext(daily.slice(start,end)+';window.auditLookup={dailyCareerHigh,buildCareerHighWtaIndex}',context);
 const data=JSON.parse(read('dist/career-high.json')),registry=JSON.parse(read('dist/daily/upcoming-registry.json')),history=JSON.parse(read('dist/ranking-history.json'));
 console.log('TENNIS_DAILY_CAREER_HIGH_LOCAL_AUDIT '+JSON.stringify(audit(data,registry,history,context.window.RallybookCareerHigh,context.window.auditLookup,process.argv.includes('--details'))));
}
