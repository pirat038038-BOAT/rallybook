/* V27: audit existing snapshots for all four archives. No provider calls,
   no changes to snapshots, no stage or publish. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),assert=require('node:assert/strict');
const {planRecovery}=require('./rank-recovery-v20.cjs');
const categories=['men-singles','women-singles','men-doubles','women-doubles'];
function summarize(plans){
 const years=new Map(),dates=new Map(),summary=[];
 for(const p of plans){
  const statuses={},ready=p.queue.filter(r=>['ready_missing','ready_upgrade'].includes(r.status)).length;
  const complete=p.expected-p.queue.length,needed=p.calendarVerified&&p.expected?Math.max(0,Math.ceil(.9*p.expected)-complete):null;
  for(const r of p.queue){
   statuses[r.status]=(statuses[r.status]||0)+1;
   const year=r.date.slice(0,4),y=years.get(year)||{year,total:0,ready:0,categories:{}};
   y.total++;y.categories[p.category]=(y.categories[p.category]||0)+1;
   if(['ready_missing','ready_upgrade'].includes(r.status))y.ready++;
   years.set(year,y);
   const day=dates.get(r.date)||{date:r.date,items:[]};
   day.items.push({category:p.category,status:r.status,candidates:r.candidates,source:r.source});dates.set(r.date,day);
  }
  summary.push({category:p.category,asOf:p.asOf,expected:p.expected,complete,gaps:p.queue.length,ready,needed,remainingIfAllReady:needed===null?null:Math.max(0,needed-ready),statuses});
 }
 return {summary,years:[...years.values()].sort((a,b)=>a.year.localeCompare(b.year)),dates:[...dates.values()].sort((a,b)=>b.items.length-a.items.length||b.date.localeCompare(a.date))};
}
const read=file=>JSON.parse(z.gunzipSync(fs.readFileSync(file)));
function audit(root){
 const archiveDir=path.join(root,'dist','rank-chart-history'),archives=new Map(categories.map(key=>[key,read(path.join(archiveDir,key+'.json.gz'))]));
 // First find exact gaps; retain only matching original snapshots in memory.
 const initial=categories.map(key=>planRecovery(archives.get(key),key,[]));
 const wanted=new Set(initial.flatMap(p=>p.queue.map(r=>p.category+'|'+r.date)));
 const candidates=new Map(categories.map(k=>[k,[]])),inventory=[],errors=[];
 for(const relative of ['dist/daily/rankings','dist/official-ranking-history']){
  const dir=path.join(root,relative);
  const item={directory:relative,files:0,matchingGap:0,completeFlag:0,readErrors:0};inventory.push(item);
  if(!fs.existsSync(dir)){errors.push({file:relative,error:'directory_missing'});continue}
  for(const e of fs.readdirSync(dir,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))){
   if(!e.isFile()||!e.name.endsWith('.json.gz'))continue;
   item.files++;
   try{
    const s=read(path.join(dir,e.name)),key=s.gender+'-'+s.discipline;
    if(!wanted.has(key+'|'+s.date))continue;
    item.matchingGap++;if(s.complete===true)item.completeFlag++;
    candidates.get(key).push(s);
   }catch(err){item.readErrors++;errors.push({file:relative+'/'+e.name,error:String(err.message||err)})}
  }
 }
 const plans=categories.map(key=>planRecovery(archives.get(key),key,candidates.get(key)));
 return {...summarize(plans),inventory,errors};
}
function selfTest(){
 const base={asOf:'2026-01-01',expected:10,calendarVerified:true};
 const p=summarize([{...base,category:'men-singles',queue:[{date:'2025-01-06',status:'ready_missing'},{date:'2025-01-13',status:'candidate_missing'}]},{...base,category:'women-singles',queue:[{date:'2025-01-06',status:'candidate_invalid'}]}]);
 assert.equal(p.years[0].total,3);assert.equal(p.years[0].ready,1);assert.equal(p.dates.length,2);assert.equal(p.dates[0].items.length,2);assert.equal(p.summary[0].needed,1);assert.equal(p.summary[0].remainingIfAllReady,0);
 assert.equal(summarize([{...base,calendarVerified:false,category:'men-singles',queue:[]}]).summary[0].needed,null);
}
function main(){
 selfTest();
 if(process.argv.includes('--self-test')){console.log('PASS V27 gap audit aggregation');return}
 const report=audit(path.resolve(__dirname,'..'));
 console.log('V27_SUMMARY '+JSON.stringify(report.summary));
 console.log('V27_YEARS '+JSON.stringify(report.years));
 console.log('V27_INVENTORY '+JSON.stringify(report.inventory));
 console.log('V27_ERRORS '+JSON.stringify(report.errors));
 for(const d of report.dates)console.log('V27_GAP '+JSON.stringify(d));
 console.log('PASS V27 read-only source inventory; readiness is structural, not independently verified provenance');
}
module.exports={summarize,audit,selfTest};
if(require.main===module)main();
