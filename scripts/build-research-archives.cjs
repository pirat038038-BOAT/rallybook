'use strict';
// Build the public catalogue against the same inputs and normalizers as the player view.
// No requests are made. Only the final catalogue is replaced, after all checks pass.
const fs=require('node:fs'),z=require('node:zlib'),path=require('node:path'),crypto=require('node:crypto');
const args=process.argv.slice(2);
const flag=k=>args.includes(k)?args[args.indexOf(k)+1]:null;
const root=path.resolve(require.main===module&&flag('--stage')||path.resolve(__dirname,'../dist'));
const mod=n=>require(path.join(root,'research-'+n));
globalThis.ResearchMarkets=mod('markets');
const C=mod('deep-core'),P=mod('player-core'),Q=mod('archive'),E=mod('player-extra'),T=mod('tennis-meta');
const digest=x=>crypto.createHash('sha256').update(x).digest('hex');
const now=()=>new Date(Date.now()+7*3600000).toISOString().slice(0,10);
function load(s,pack,fingerprints){
 const read=f=>{
  const source=fs.readFileSync(path.join(root,f+'.json.gz'));
  if(fingerprints)fingerprints[f]=digest(source);
  return JSON.parse(z.gunzipSync(source));
 };
 if(pack!=='main'){
  const d=Q.normalize(read('research-data/'+pack+'-'+s),s);
  if(s==='rugby'&&pack==='vig'){
   const squads=read('research-rugby-players'),rows=squads.rows;
   let linked=0;
   for(const game of d.rows){
    const pair=rows[game.id];if(!pair)continue;
    const people=new Set();
    if(pair.length!==2||!pair.every(Array.isArray))throw Error('Invalid rugby lineup');
    for(const person of pair.flat()){
     if(person.length!==9||typeof person[0]!=='string'||!person[0]||!person[1]||people.has(person[0])||
       !person.slice(2).every(n=>n===null||Number.isFinite(n)))throw Error('Invalid rugby statistics');
     people.add(person[0]);
    }
    if(!people.size)throw Error('Empty rugby lineup');
    linked++;
   }
   if(squads.schema!==1||!linked||linked!==Object.keys(rows).length)throw Error('Unmatched rugby game or player');
  }
  return d;
 }
 const extra=E.sports.includes(s),raw=read(extra?'center-feeds/EX-'+s:'research-data/deep-'+s);
 let d=extra?Q.enrich(E.adapt(raw,s),raw):C.normalize(raw,s);
 if(!extra)d.rows.forEach(r=>P.baseRow(r,s));
 if(['tennis','chess','badminton','football'].includes(s)){
  const add=read('research-data/player-'+s);
  if(s==='tennis')d.rows=T.merge(d.rows,add);
  else if(s==='football'){
   const international=C.normalize(add,s);
   if(!international.rows.length||international.invalid||!international.rows.every(r=>r.provider.startsWith('martj42 · ')))throw Error('Invalid international archive');
   d.rows.push(...international.rows);
  }else d=P.attachArchive(d,extra?E.adapt(add,s):C.normalize(add,s),add,s);
 }
 return d;
}
function calendar(rows){
 const days=[...new Set(rows.map(r=>r.date))].sort();
 const span=(a,b)=>Math.round((Date.parse(b)-Date.parse(a))/86400000);
 let gap=0,before=null,after=null;
 for(let i=1;i<days.length;i++){
  const delta=span(days[i-1],days[i])-1;
  if(delta>gap){gap=delta;before=days[i-1];after=days[i]}
 }
 return {start:days[0],end:days.at(-1),days:days.length,absent:span(days[0],days.at(-1))+1-days.length,gap,before,after};
}
function normalized(name){return String(name||'').normalize('NFC').trim().replace(/\s+/g,' ').toLowerCase()}
// Composite evidence, not fuzzy matching. Same date alone or matching scores never merge.
// Ignore ambiguous same-provider collisions, incompatible sex, phase and orientation.
function identityTracker(sport){
 const seen=new Map();
 function add(r,pack){
  const a=normalized(r.a),b=normalized(r.b),league=normalized(r.league);
  if(!r.start||!/(Z|[+-]\d\d:\d\d)$/i.test(r.start)||!Number.isFinite(Date.parse(r.start))||
     !r.score||!a||!b||a===b||!league||!r.discipline||r.discipline==='unknown')return;
  const rev=a>b,utc=new Date(r.start).toISOString();
  const id=JSON.stringify([sport,r.date,utc,league,r.discipline,rev?b:a,rev?a:b]);
  const home=r.home==='a'?a:r.home==='b'?b:r.home==='neutral'?'#neutral':'';
  const entry=[pack,r.provider,r.id,rev?[r.score[1],r.score[0]]:r.score,r.gender||'unknown',home];
  const group=seen.get(id);
  if(group)group.push(entry);else seen.set(id,[entry]);
 }
 function finish(){
  let links=0,overlap=0,review=0;
  const evidence=[];
  for(const [k,rows] of seen){
   if(rows.length<2)continue;
   const unique=i=>new Set(rows.map(r=>r[i]).filter(v=>v&&v!=='unknown')).size;
   const bad=unique(1)!==rows.length||unique(4)>1||unique(5)>1||
     new Set(rows.map(x=>JSON.stringify(x[3]))).size>1;
   if(bad)review++;
   else{links++;overlap+=rows.length-1}
   const [,date,time,league,discipline,a,b]=JSON.parse(k);
   const e={sport,key:digest(k).slice(0,24),date,time,league,discipline,a,b,review:bad,rows};
   evidence.push(e);
  }
  return {totals:{links,overlap,review},evidence};
 }
 return {add,finish};
}
// Reuse the actual screen's selection rules. An offer on a different line or at an
// unknown stage is not an opening. Choose the busiest usable example per source.
function pairedExample(bank,s,ids,types){
 let best=null;
 for(const [id,total] of [...ids].sort((a,b)=>b[1]-a[1])){
  if(best&&total<=best.n)break;
  const player=bank.players.get(id);
  for(const options of types.values()){
   const {market,phase,unit,period}=options;
   const odds={market,phase,unit,index:0};
   const direct=P.study(player,s,{period,odds,priced:true}).selected;
   const n=direct.filter(e=>Q.movement(e,s,odds)).length;
   if(n&&(!best||n>best.n))best={n,name:player.name,query:{team:id,period,phase,market:market+(unit?'-'+unit:''),pick:'0',priced:'1'}};
  }
 }
 return best;
}
function summary(doc,s,pack){
 const result=[];
 for(const b of P.build(doc.rows,s)){
  const markets=new Set(),stages=new Set(),examples={},pairs=new Map(),types=new Map();
  let observedTeam='',both=0,n=0,observations=0,reported=0,details=0; const links=new Set();
  for(const r of b.rows){
   if(r.periods.length)n++;
   if(r.stats&&Object.keys(r.stats).length||r.profileStats?.some(x=>x&&Object.keys(x).length))details++;
   if(!r.quotes.length)continue;
   let paired=false,observed=false,explicit=false;
   for(const q of r.quotes){
    markets.add(q.market);stages.add(q.phase);
    if(!examples[q.market])examples[q.market]={team:r.ak,period:q.period,market:q.market+(q.unit?'-'+q.unit:''),phase:q.phase};
    if(q.phase==='archiveLast'){
     observed ||= r.quotes.some(x=>x.phase==='archiveFirst'&&x.book===q.book&&x.market===q.market&&x.period===q.period&&
      (x.line??null)===(q.line??null)&&(x.unit??null)===(q.unit??null)&&Date.parse(x.observedAt)<Date.parse(q.observedAt));
    }
    if(!['archiveClose','close'].includes(q.phase))continue;
    const opening=r.quotes.find(x=>x.book===q.book&&x.market===q.market&&x.period===q.period&&
     (x.unit??null)===(q.unit??null)&&(x.line??null)===(q.line??null)&&
     x.prices.some((p,i)=>Number.isFinite(p)&&Number.isFinite(q.prices[i]))&&
     (q.phase==='close'?x.phase==='open'&&Date.parse(x.at)<Date.parse(q.at):['archiveOpen','archive'].includes(x.phase)));
    if(opening){
     paired=true;explicit ||= opening.phase!=='archive';links.add(q.market);
     const type={market:q.market,unit:q.unit??null,period:q.period,phase:opening.phase};
     types.set(JSON.stringify(type),type);
    }
   }
   if(observed){observations++;observedTeam||=r.ak}if(explicit)reported++;
   if(paired){
    both++;
    for(const id of [r.ak,r.bk])pairs.set(id,1+(pairs.get(id)||0));
   }
  }
  const candidate=b.players.get([...pairs].sort((a,b)=>b[1]-a[1])[0]?.[0])||b.list.filter(p=>p.priced).sort((a,b)=>b.priced-a.priced)[0]||b.list[0];
  const pairedLink=both?pairedExample(b,s,pairs,types):null;
  if(both&&!pairedLink)throw Error('No valid direct price pair for '+s+' '+b.name);
  result.push({pack,examples,provider:b.name,n:b.rows.length,priced:b.amount,periods:n,paired:both,observations,observedTeam,reported,details,pairMarkets:[...links].sort(),markets:[...markets].sort(),stages:[...stages].sort(),
   ...calendar(b.rows),sample:candidate.id,name:candidate.name,...(pairedLink?{pairedExample:pairedLink.query,pairedCount:pairedLink.n,pairedName:pairedLink.name}:{})});
 }
 return result;
}
function build(quality={},fingerprints={},evidence=[]){
 const out={};
 for(const s of P.sports){
  const inventory=out[s]=[],tracker=identityTracker(s),packs=[];
  for(const pack of ['main','extended','consensus','center','free','europe','americas','asia','clubuk','clubeu','league','egypt','vig']){
   if(pack!=='main'&&!fs.existsSync(path.join(root,'research-data',pack+'-'+s+'.json.gz')))continue;
   const d=load(s,pack,fingerprints),stats=summary(d,s,pack);
   if(!['main','extended','consensus','center'].includes(pack)&&[d.invalid,d.duplicates,d.badQuotes,d.badPeriods].some(Boolean))
    throw Error('Rejected archive entries '+pack+' '+s+' '+[d.invalid,d.duplicates,d.badQuotes,d.badPeriods].join('/'));
   if(!stats.length||stats.reduce((n,r)=>n+r.n,0)!==d.rows.length)throw Error(pack+' '+s+' rows do not reconcile');
   for(const r of d.rows)tracker.add(r,pack);
   inventory.push(...stats);
   const sums=['n','priced','periods','paired'].map(k=>stats.reduce((n,r)=>n+r[k],0));
   packs.push({pack,n:d.rows.length,invalid:d.invalid||0,duplicates:d.duplicates||0,badQuotes:d.badQuotes||0,badPeriods:d.badPeriods||0});
   console.log(s,pack,...sums,'rejected',d.invalid||0,d.badQuotes||0,d.badPeriods||0);
  }
  const identities=tracker.finish();
  quality[s]={...identities.totals,packs};
  for(const row of identities.evidence)evidence.push(row);
 }
 return out;
}
function render(index,quality,fingerprints,day){
 const hash=digest(JSON.stringify({index,quality,fingerprints})).slice(0,16);
 return '// Generated by scripts/build-research-archives.cjs\n'+
  'window.ResearchArchiveDate='+JSON.stringify(day)+';\n'+
  'window.ResearchArchiveVersion='+JSON.stringify(hash)+';\n'+
  'window.ResearchArchiveQuality='+JSON.stringify(quality)+';\n'+
  'window.ResearchArchiveIndex='+JSON.stringify(index)+';\n';
}
function run(){
 const dest=path.join(root,'research-archive-index.js'),old=fs.existsSync(dest)?fs.readFileSync(dest,'utf8'):'';
 const quality={},fingerprints={},evidence=[],index=build(quality,fingerprints,evidence);
 const when=old.match(/window.ResearchArchiveDate="(\d{4}-\d\d-\d\d)";/)?.[1];
 if(flag('--evidence'))fs.writeFileSync(flag('--evidence'),JSON.stringify(evidence,null,2)+'\n');
 const proof=path.join(root,'research-quality-evidence.json.gz');
 const body=JSON.stringify(evidence);
 fingerprints.evidence=digest(body);
 const next=render(index,quality,fingerprints,now());
 const version=next.match(/window.ResearchArchiveVersion="([0-9a-f]+)";/)[1];
 const json=JSON.stringify({version,evidence});
 let verified=false;
 try{verified=z.gunzipSync(fs.readFileSync(proof)).toString('utf8')===json}catch{}
 if(verified&&when&&render(index,quality,fingerprints,when)===old)return;
 if(args.includes('--check'))throw Error('Archive index and published inputs differ. Run node scripts/build-research-archives.cjs');
 const file=dest+'.'+process.pid+'.tmp';
 const sidecar=proof+'.'+process.pid+'.tmp';
 fs.writeFileSync(file,next,{flag:'wx'});
 fs.writeFileSync(sidecar,z.gzipSync(json,{level:8}),{flag:'wx'});
 fs.renameSync(sidecar,proof);
 fs.renameSync(file,dest);
}
if(require.main===module)run();
module.exports={build,summary,load,calendar,identityTracker,pairedExample,render};
