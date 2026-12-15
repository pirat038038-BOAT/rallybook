// Read-only audit: same saved database, current vs baseline lookup code.
// Usage: node scripts/audit-daily-career-high-local.cjs --baseline-ref <git-ref> --details
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8');
function loadLookup(readCode){
 const context=vm.createContext({window:{},Intl,Date});
 vm.runInContext(readCode('dist/career-high-resolver.js'),context);
 const daily=readCode('dist/daily.js'),start=daily.indexOf('function careerHighURL('),end=daily.indexOf('function dailyCareerHighCoverageHTML(',start);
 if(start<0||end<0)throw Error('Daily lookup entry points missing');
 vm.runInContext(daily.slice(start,end)+';window.auditLookup={dailyCareerHigh,buildCareerHighWtaIndex}',context);
 return context.window.auditLookup;
}
// CORE START
const states=['confirmed','archiveOnly','review','storedButUnresolved','historyCandidate','noStoredRank','unlinked'];
function audit(api,data,registry,history){
 const index=api.buildCareerHighWtaIndex(data);
 const ranked=Object.fromEntries(Object.entries(history.types||{}).map(([k,v])=>[k,new Set(v.players||[])]));
 const counts={},rows=[];let checked=0;
 for(const [id,p] of Object.entries(registry.players||{})){
  if(!p||p.members?.length)continue;
  checked++;
  for(const kind of ['singles','doubles']){
   const gender=['men','women'].includes(p.gender)?p.gender:'unknown',type=gender+'-'+kind;
   const c=counts[type]??={slots:0,...Object.fromEntries(states.map(s=>[s,0]))};
   c.slots++;
   const raw=String(p.url||p.explorerUrl||p.profileUrl||'').split('?')[0].replace(/\/?$/,'/');
   const url=/^https:\/\/www\.tennisexplorer\.com\/player\/[^/#]+\/$/.test(raw)?raw:'';
   const value=url?api.dailyCareerHigh(p,kind,data,index):null;
   const sources=url?[[ 'WTA',index[url]],['ATP',data.atpPlayers?.[url]],['TennisExplorer',data.explorerPlayers?.[url]],['archive',data.archiveBestPlayers?.[url]]].filter(([,r])=>Number.isSafeInteger(r?.records?.[kind]?.rank)&&r.records[kind].rank>0&&r.records[kind].rank<=100000).map(([source,r])=>({source,rank:r.records[kind].rank})):[];
   const state=!url?'unlinked':value?value.needsReview?'review':value.confirmed?'confirmed':'archiveOnly':sources.length?'storedButUnresolved':ranked[type]?.has(url)?'historyCandidate':'noStoredRank';
   c[state]++;
   rows.push({id,kind,type,name:p.name||'',url,state,rank:value?.rank??null,source:value?.source??null,storedSources:sources});
  }
 }
 for(const c of Object.values(counts)){
  const available=c.confirmed+c.archiveOnly+c.review;
  if(states.reduce((n,s)=>n+c[s],0)!==c.slots)throw Error('Coverage accounting mismatch');
  c.available=available;c.availablePct=c.slots?Math.round(available/c.slots*10000)/100:null;
  c.confirmedPct=c.slots?Math.round(c.confirmed/c.slots*10000)/100:null;
  c.storedLinkPct=available+c.storedButUnresolved?Math.round(available/(available+c.storedButUnresolved)*10000)/100:null;
 }
 return {checkedRegistryEntries:checked,sourceCheckedAt:data.combinedCoverage?.checkedAt||null,scope:'upcoming registry individual entries; both disciplines separately; historical candidates are not recovered ranks',byType:counts,rows};
}
function compare(before,after){
 const key=r=>JSON.stringify([r.id,r.kind]);
 const prev=new Map(before.rows.map(r=>[key(r),r]));
 if(prev.size!==before.rows.length||after.rows.length!==prev.size)throw Error('Different or duplicate audit populations');
 const changes=[],seen=new Set(),transitions={};let confirmedGain=0,confirmedLoss=0,availableGain=0,availableLoss=0;
 const available=r=>['confirmed','archiveOnly','review'].includes(r.state);
 for(const r of after.rows){
  const k=key(r),b=prev.get(k);
  if(!b||seen.has(k)||b.type!==r.type)throw Error('Different or duplicate audit populations');
  seen.add(k);
  if(b.state!=='confirmed'&&r.state==='confirmed')confirmedGain++;
  if(b.state==='confirmed'&&r.state!=='confirmed')confirmedLoss++;
  if(!available(b)&&available(r))availableGain++;
  if(available(b)&&!available(r))availableLoss++;
  if(b.state!==r.state||b.rank!==r.rank||b.source!==r.source){
   const transition=b.state+' -> '+r.state;
   transitions[transition]=(transitions[transition]||0)+1;
   changes.push({...r,beforeState:b.state,beforeRank:b.rank,beforeSource:b.source});
  }
 }
 return {slots:after.rows.length,confirmedGain,confirmedLoss,availableGain,availableLoss,transitions,changes};
}
// CORE END
function selfTest(){
 const url='https://www.tennisexplorer.com/player/test-a/',other='https://www.tennisexplorer.com/player/test-b/';
 const registry={players:{a:{name:'A',url,gender:'women'},b:{name:'B',url:other,gender:'women'},c:{name:'C',gender:'women'},pair:{members:['a','b']}}};
 const data={explorerPlayers:{[url]:{records:{singles:{rank:15}}}}},history={types:{'women-doubles':{players:[other]}}};
 const api=v=>({buildCareerHighWtaIndex:()=>({}),dailyCareerHigh:(p,k)=>p.url===url&&k==='singles'?v:null});
 const before=audit(api(null),data,registry,history),after=audit(api({confirmed:true,rank:15,source:'TennisExplorer'}),data,registry,history);
 assert.equal(after.checkedRegistryEntries,3);
 assert.equal(before.byType['women-singles'].storedButUnresolved,1);
 assert.equal(before.byType['women-doubles'].historyCandidate,1);
 assert.equal(after.byType['women-singles'].confirmed,1);
 assert.equal(after.byType['women-singles'].unlinked,1);
 assert.equal(compare(before,after).confirmedGain,1);
 assert.equal(compare(before,after).availableGain,1);
 assert.equal(compare(after,before).confirmedLoss,1);
 assert.equal(compare(after,before).availableLoss,1);
 assert.throws(()=>compare(before,{rows:after.rows.slice(1)}),/Different/);
 assert.equal(compare(after,after).changes.length,0);
 console.log('PASS DB v5: population, stored gaps, history candidates, unlinked, gain/loss and no-change comparison');
}
function main(){
 if(process.argv.slice(2).join(' ')==='--self-test'){selfTest();return}
 const args=process.argv.slice(2),details=args.includes('--details'),i=args.indexOf('--baseline-ref'),ref=i<0?null:args[i+1];
 if(i>=0&&(!ref||ref.startsWith('-')))throw Error('Provide a baseline git ref');
 if(args.some((a,n)=>a!=='--details'&&a!=='--baseline-ref'&&!(i>=0&&n===i+1)))throw Error('Unknown audit argument');
 const data=JSON.parse(read('dist/career-high.json')),registry=JSON.parse(read('dist/daily/upcoming-registry.json')),history=JSON.parse(read('dist/ranking-history.json'));
 const current=audit(loadLookup(read),data,registry,history),{rows,...summary}=current;
 if(ref){
  const sha=execFileSync('git',['rev-parse','--verify','--end-of-options',ref+'^{commit}'],{cwd:root,encoding:'utf8'}).trim();
  const prior=audit(loadLookup(p=>execFileSync('git',['show',sha+':'+p],{cwd:root,encoding:'utf8',maxBuffer:16*1024*1024})),data,registry,history);
  const {changes,...delta}=compare(prior,current);
  summary.baseline={sha,byType:prior.byType,...delta,...(details?{changes}:{})};
 }
 if(details)summary.gaps=rows.filter(r=>r.state!=='confirmed');
 console.log('TENNIS_DAILY_CAREER_HIGH_LOCAL_AUDIT '+JSON.stringify(summary));
}
if(require.main===module)main();
module.exports={audit,compare};
