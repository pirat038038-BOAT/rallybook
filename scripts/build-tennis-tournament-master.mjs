#!/usr/bin/env node
// Build a static tournament archive from the same normalization functions as the UI.
// Node 20+, no dependencies. Run from repository root:
// node scripts/build-tennis-tournament-master.mjs
// A failed day prevents replacing the previous archive unless --allow-partial is explicit.
import fs from 'node:fs';
import path from 'node:path';
import { gunzipSync } from 'node:zlib';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const args=process.argv.slice(2);
if(args.some(a=>!['--self-test','--allow-partial','--staged'].includes(a)))throw new Error('Unknown argument');
const dist=args.includes('--staged')?path.join(root,'.rallybook-deploy','public'):path.join(root,'dist');
if(args.includes('--staged')&&(!fs.existsSync(dist)||fs.realpathSync(dist)!==dist))throw new Error('Invalid staging directory');
const html=fs.readFileSync(path.join(dist,'tennis-league-center.html'),'utf8');
const start=html.indexOf("'use strict';");
const end=html.indexOf("$('archive-load').onclick=loadArchive;");
if(start<0||end<=start)throw new Error('Tennis center normalization boundary changed; update builder before publishing');
const api=new Function(html.slice(start,end)+';return {unpack,unique,recordMaster,masterObserved,validArchive,editionFamilies,titleRecords,recordStats,recordIdentity,perfPlan,scanPerformance,performanceAppearances,perfAggregate,performanceChart,perfCSVText};')();
const readJSON=file=>{
 const bytes=fs.readFileSync(file);
 return JSON.parse((bytes[0]===31&&bytes[1]===139?gunzipSync(bytes):bytes).toString('utf8'));
};
const dateOK=d=>/^20\d{2}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(Date.parse(d)).toISOString().slice(0,10)===d;
function readDay(date){
 const base=path.join(dist,'daily','dates',date);
 let last;
 for(const suffix of ['.json','.json.gz']){
  try{return readJSON(base+suffix)}catch(e){last=e}
 }
 throw last;
}
function makeArchive(index,read,{allowPartial=false}={}){
 const dates=Object.keys(index?.dates||{}).sort();
 if(!dates.length||!dates.every(dateOK))throw new Error('Empty or invalid daily index');
 const days=new Map(),failedDays=[],mismatchedDays=[],conflictsByDay=[];
 for(const date of dates){
  try{
   const shard=read(date),raw=api.unpack(shard,date),u=api.unique(raw);
   api.recordMaster(days,u.rows,[date],dates.length);
   if(u.conflicts)conflictsByDay.push({date,count:u.conflicts});
   if(Number.isSafeInteger(index.dates[date]?.matches)&&index.dates[date].matches!==u.rows.length)mismatchedDays.push({date,index:index.dates[date].matches,normalized:u.rows.length});
  }catch(e){failedDays.push(date);process.stderr.write(date+': '+e.message+'\n')}
 }
 if(!days.size||failedDays.length&&!allowPartial)throw new Error('Archive not replaced: '+failedDays.length+' failed of '+dates.length+' days');
 const rows=api.masterObserved(days);
 const result={schema:1,generatedAt:new Date().toISOString(),indexAsOf:index.asOf||null,indexLastSuccessAt:index.lastSuccessAt||null,indexDays:dates.length,loadedDays:days.size,failedDays,mismatchedDays,conflictsByDay,rows};
 if(!api.validArchive(result))throw new Error('Generated archive failed UI schema validation');
 return result;
}
async function selfTest(){
 const date='2026-01-01',key='test/2026/atp-men',shard={events:{[key]:{title:'Test',country:'TH',level:'ATP 250',gender:'men',surface:'HARD',prize:1000,currency:'USD',prizeSource:'https://www.tennisexplorer.com/test/2026/atp-men/'}},players:{a:{name:'A'},b:{name:'B'}},matches:[['test-1','10:00',key,'a','b','completed',1,'2:0',[1.5,2.5],'F','singles','TH',date,[10,20],null,'men']]};
 const index={asOf:date,dates:{[date]:{matches:1}}},a=makeArchive(index,()=>shard);
 assert.equal(a.rows.length,1);assert.equal(a.rows[0].participants,2);assert.equal(a.rows[0].rankBest,10);assert.equal(a.rows[0].rankAverage,15);assert.equal(a.rows[0].prize.amount,1000);assert.equal(a.rows[0].finals[0].winner,'A');
 assert.throws(()=>makeArchive(index,()=>{throw new Error('missing')}),/not replaced/);
 const b=makeArchive({dates:{[date]:{matches:1},'2026-01-02':{matches:1}}},d=>{if(d!==date)throw new Error('missing');return shard},{allowPartial:true});
 assert.equal(b.loadedDays,1);assert.deepEqual(b.failedDays,['2026-01-02']);console.log('Tournament master self-test passed');
 // Verified player identity, cumulative counters, unknown data and schema compatibility.
 const verified={...shard,players:{'player/a':{name:'Same name',gender:'men',url:'https://www.tennisexplorer.com/player/a/'},'player/b':{name:'Same name',gender:'men',url:'https://www.tennisexplorer.com/player/b/'}},matches:[['test-2','10:00',key,'player/a','player/b','completed',2,'0:2',[1.5,2.5],'F','singles','TH',date,[10,20],null,'men']]};
 const v=makeArchive(index,()=>verified),r=v.rows[0],titles=api.titleRecords(api.editionFamilies(v.rows)),stats=api.recordStats(v.rows,'surface');
 assert.equal(titles.eligible,1);assert.equal(titles.rows.length,2);assert.equal(titles.rows[0].key,'player/b');assert.equal(titles.rows[0].titles,1);assert.equal(titles.rows[1].runners,1);
 assert.deepEqual(stats.rows,[['HARD',[1,1,1,1,1,1,1,1,1]]]);
 assert.equal(api.recordIdentity({...api.unpack(verified,date)[0],playerA:{url:'https://example.com/player/a/'}},1),null);
 assert.equal(api.titleRecords(api.editionFamilies([{...r,finals:[{...r.finals[0],winnerKey:null}]}])).missingIdentity,1);
 assert.equal(api.titleRecords(api.editionFamilies([{...r,finals:[r.finals[0],{...r.finals[0],id:'conflict'}]}])).eligible,0);
 assert.equal(api.validArchive({...v,rows:[{...r,breakdown:{...r.breakdown,surface:[['HARD',1,1,1,2,1,1,1,1,1]]}}]}),false);
 const {breakdown,...legacy}=r;assert.equal(api.validArchive({...v,rows:[legacy]}),true);assert.equal(api.recordStats([legacy],'surface').missing,1);
 console.log('Tournament records self-test passed');
 const family=api.editionFamilies(v.rows)[0],plan=api.perfPlan(family,'2026'),signal={aborted:false};
 const scan=await api.scanPerformance(index,plan,signal,()=>{},async file=>{if(file.endsWith('.json'))throw new Error('test gzip fallback');return verified});
 assert.equal(scan.ok,1);assert.equal(scan.rows.length,1);assert.equal(scan.conflicts,0);
 const app=api.performanceAppearances(scan.rows),players=api.perfAggregate(app.rows,'players');
 assert.equal(app.excluded,0);assert.equal(players[0].label,'player/b');assert.equal(players[0].w,1);assert.equal(players[0].rankUnderdog,1);assert.equal(players[0].ru,1);assert.equal(players[0].ou,1);assert.equal(players[1].l,1);
 assert.equal(api.performanceAppearances([{...scan.rows[0],playerB:null}]).excluded,1);
 const retired=api.performanceAppearances([{...scan.rows[0],status:'retired'}]);assert.equal(api.perfAggregate(retired.rows,'players')[0].d,0);
 assert.equal(api.performanceChart(app.rows.filter(x=>x.key==='player/b'),'B').includes('100%'),true);
 assert.equal(api.perfCSVText(['Name'],[['=1+1']]).includes("'=1+1"),true);
 const long=api.perfPlan({...family,rows:[{...r,last:'2026-06-01'}]},'');
 assert.deepEqual(long.windows.map(w=>w.length),[93,59]);
 const empty=await api.scanPerformance({dates:{}},plan,signal,()=>{},async()=>{throw Error('unexpected fetch')});assert.equal(empty.missing.length,1);assert.equal(empty.rows.length,0);
 const failed=await api.scanPerformance(index,plan,signal,()=>{},async()=>{throw Error('missing')});assert.equal(failed.failed.length,1);assert.equal(failed.ok,0);
 console.log('Tournament performance self-test passed');
}
if(args.includes('--self-test'))await selfTest();
else{
 const index=readJSON(path.join(dist,'daily','index.json'));
 const result=makeArchive(index,readDay,{allowPartial:args.includes('--allow-partial')});
 const output=path.join(dist,'daily','tournament-master.json'),tmp=output+'.tmp-'+process.pid;
 try{fs.writeFileSync(tmp,JSON.stringify(result)+'\n',{flag:'wx'});fs.renameSync(tmp,output)}finally{if(fs.existsSync(tmp))fs.unlinkSync(tmp)}
 console.log(JSON.stringify({output,indexDays:result.indexDays,loadedDays:result.loadedDays,failedDays:result.failedDays.length,records:result.rows.length,mismatchedDays:result.mismatchedDays.length,conflictsByDay:result.conflictsByDay.length}));
}
