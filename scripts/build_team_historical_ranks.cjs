'use strict';
// node scripts/build_team_historical_ranks.cjs [--write] [--root dist]
const sports=['football','basketball','volleyball'];
const time=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN;
const known=v=>v!=null&&!['','0','-1','-2','None'].includes(String(v));
function identity(r){
 if(!r||r.sourceConflicts||r.kickoffConfirmed===false||!Number.isFinite(time(r.start))||!known(r.id)||!known(r.aId)||!known(r.bId)||String(r.aId)===String(r.bId)||!r.provider||!r.competition||!r.date)return null;
 return JSON.stringify([String(r.id),r.provider,String(r.aId),String(r.bId),r.start,r.date,r.competition,r.country??null,r.gender??null,r.discipline??null]);
}
function validRank(s,start){
 if(!s||!Number.isSafeInteger(s.rank)||s.rank<1||!s.provider||!s.source||!s.season||!(s.league||s.scope))return false;
 const at=time(s.checkedAt),effective=s.effectiveAt==null?at:time(s.effectiveAt);
 return Number.isFinite(at)&&Number.isFinite(effective)&&effective<=at&&at<start;
}
function selectRank(candidates,start){
 const valid=candidates.filter(s=>validRank(s,start)).sort((a,b)=>time(b.checkedAt)-time(a.checkedAt));
 if(!valid.length)return null;
 const best=valid[0],scope=s=>JSON.stringify([s.provider,s.league??null,s.scope??null,s.season,s.group??null,s.conference??null,s.split??null]);
 if(valid.some(s=>time(s.checkedAt)===time(best.checkedAt)&&(s.rank!==best.rank||scope(s)!==scope(best))))return null;
 return Object.fromEntries(['rank','provider','source','season','league','scope','group','conference','split','checkedAt','effectiveAt'].filter(k=>best[k]!=null).map(k=>[k,best[k]]));
}
function buildOverlay(sport,history,daily,previous={}){
 if(!sports.includes(sport)||!Array.isArray(history)||!Array.isArray(daily))throw Error('Invalid archive input');
 const groups=new Map(),ids=new Map();
 function add(r){
  const key=identity(r);if(!key)return;
  const id=String(r.id),identities=ids.get(id)||new Set();identities.add(key);ids.set(id,identities);
  if(!groups.has(key))groups.set(key,{id,identity:key,start:time(r.start),ranks:[[],[]]});
  const g=groups.get(key);
  for(let side=0;side<2;side++)g.ranks[side].push(r.historicalRanks?.[side],r.standings?.[side],r.footballDataStandings?.[side]);
 }
 history.forEach(add);daily.forEach(add);
 const old=new Map((previous?.version===1&&previous.sport===sport&&Array.isArray(previous.entries)?previous.entries:[]).map(e=>[e.identity,e]));
 const entries=[];
 for(const g of groups.values()){
  if(ids.get(g.id).size!==1)continue;
  const prior=old.get(g.identity);
  const ranks=g.ranks.map((c,i)=>selectRank([...c,prior?.ranks?.[i]],g.start));
  if(ranks.some(Boolean))entries.push({id:g.id,identity:g.identity,ranks});
 }
 entries.sort((a,b)=>a.id.localeCompare(b.id));
 const index=new Map(entries.map(e=>[e.identity,e]));
 const completed=history.filter(r=>r.status==='completed'&&!r.sourceConflicts&&[1,2,'draw'].includes(r.winner)&&Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>v!=null));
 const seen=new Set();let total=0,rankA=0,rankB=0,both=0,unbound=0;
 for(const r of completed){
  if(seen.has(String(r.id)))continue;seen.add(String(r.id));total++;
  const key=identity(r),e=index.get(key);
  if(!key||ids.get(String(r.id))?.size!==1)unbound++;
  if(e?.ranks[0])rankA++;
  if(e?.ranks[1])rankB++;
  if(e?.ranks.every(Boolean))both++;
 }
 const pct=n=>total?Number((100*n/total).toFixed(2)):null;
 return {version:1,sport,entries,coverage:{completed:total,rankA,rankB,both,unbound,rankAPct:pct(rankA),rankBPct:pct(rankB),bothPct:pct(both),targetPct:90}};
}
function selfTest(){
 const s=(rank,checkedAt='2026-12-01T08:00:00Z')=>({rank,checkedAt,provider:'test',source:'https://example.com',league:'League',scope:'overall',season:'2026'});
 const r={id:'m1',provider:'test',aId:'1',bId:'2',a:'A',b:'B',start:'2026-12-01T12:00:00Z',date:'2026-12-01',competition:'League',country:'X',gender:'men',discipline:'teams',status:'completed',winner:1,score:[1,0]};
 const old={...r,status:'scheduled',standings:[s(4),s(8)]};
 const late={...r,standings:[s(1,'2026-12-01T13:00:00Z'),s(2,'2026-12-01T13:00:00Z')]};
 const a=buildOverlay('football',[late],[old]);
 const checks={
  preMatch:a.entries[0]?.ranks[0]?.rank===4&&a.coverage.both===1,
  rejectLate:buildOverlay('football',[late],[]).entries.length===0,
  retain:buildOverlay('football',[late],[],a).entries[0]?.ranks[1]?.rank===8,
  rejectChanged:buildOverlay('football',[late],[{...old,start:'2026-12-01T11:00:00Z'}]).entries.length===0,
  rejectReversed:buildOverlay('football',[late],[{...old,aId:'2',bId:'1'}]).entries.length===0,
  rejectConflict:buildOverlay('football',[late],[{...old,sourceConflicts:true}]).entries.length===0,
  rejectTie:selectRank([s(1),s(2)],time(r.start))===null,
  rejectFutureEffective:selectRank([{...s(3),effectiveAt:'2026-12-02T00:00:00Z'}],time(r.start))===null,
  threeSports:sports.every(sp=>buildOverlay(sp,[late],[old]).coverage.bothPct===100),
  missingNotZero:buildOverlay('basketball',[],[]).coverage.bothPct===null
 };
 if(Object.values(checks).some(v=>!v))throw Error(JSON.stringify(checks));
 return checks;
}
function main(args){
 const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
 if(args.includes('--self-test')){console.log(JSON.stringify(selfTest(),null,2));return}
 const rootArg=args.indexOf('--root'),root=rootArg>=0?args[rootArg+1]:'dist',write=args.includes('--write');
 if(!root)throw Error('Missing --root path');
 const read=p=>JSON.parse(z.gunzipSync(fs.readFileSync(p)).toString('utf8'));
 const rows=d=>{if(!Array.isArray(d?.matches))throw Error('Missing matches');return d.matches};
 let failed=false;
 for(const sport of sports){
  try{
   const dir=path.join(root,'sports-detail',sport),dailyDir=path.join(root,'sports-daily',sport),output=path.join(dir,'historical-ranks.json.gz');
   const hist=rows(read(path.join(dir,'history.json.gz'))),daily=[];
   let files=0;const errors=[];
   for(const name of fs.readdirSync(dailyDir).sort()){
    if(!/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(name))continue;
    try{for(const r of rows(read(path.join(dailyDir,name))))daily.push(r);files++}catch(e){errors.push(name+': '+e.message)}
   }
   const prev=fs.existsSync(output)?read(output):{};
   const result=buildOverlay(sport,hist,daily,prev);
   console.log(JSON.stringify({sport,mode:write?'write':'dry-run',files,errors,entries:result.entries.length,...result.coverage}));
   if(errors.length){failed=true;continue}
   if(write){const tmp=output+'.tmp';fs.writeFileSync(tmp,z.gzipSync(JSON.stringify(result)));fs.renameSync(tmp,output)}
  }catch(e){console.error(sport+': '+e.message);failed=true}
 }
 if(failed)process.exitCode=1;
}
if(typeof module!=='undefined')module.exports={identity,validRank,selectRank,buildOverlay,selfTest};
if(typeof require!=='undefined'&&require.main===module)main(process.argv.slice(2));
