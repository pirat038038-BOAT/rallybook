/* Read-only stored basketball daily-board coverage; shares the displayed UI rules. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),vm=require('node:vm'),assert=require('node:assert/strict');
const ROOT=path.resolve(__dirname,'..');
const c={window:{},Intl,Date,Set,URLSearchParams};vm.createContext(c);
for(const f of ['hub-core.js','sports-daily.js'])vm.runInContext(fs.readFileSync(path.join(ROOT,'dist',f),'utf8'),c);
const S=c.window.RallybookSports;
function bangkokDate(now){
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(now));
 return ['year','month','day'].map(k=>parts.find(p=>p.type===k).value).join('-');
}
function validDate(day){return typeof day==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(day)&&Number.isFinite(Date.parse(day))&&new Date(day).toISOString().slice(0,10)===day;}
function audit(board,day,now=Date.now()){
 if(!validDate(day)||!Number.isFinite(now)||!board||board.sport!=='basketball'||board.date!==day||!Array.isArray(board.matches))throw Error('invalid board scope');
 const seen=new Set(),providers=new Map();
 for(const r of board.matches){
  if(!r||r.date!==day||typeof r.id!=='string'||!r.id.trim()||seen.has(r.id))throw Error('invalid or duplicate board row');
  seen.add(r.id);
  const p=typeof r.provider==='string'&&r.provider.trim()?r.provider:'unknown';
  if(!providers.has(p))providers.set(p,[]);
  providers.get(p).push(r);
 }
 function cols(rows){
  const fields=new Map(S.dailyMissingColumns(rows,'basketball',now).map(f=>[f.name,{name:f.name,eligible:f.eligible,missing:f.missing}]));
  const add=(name,ok)=>{const f=fields.get(name)||{name,eligible:0,missing:0};f.eligible++;if(!ok)f.missing++;fields.set(name,f);};
  const count=v=>Number.isSafeInteger(v)&&v>=0;
  for(const r of rows){
   if(r.status!=='completed'||r.sourceConflicts||r.discipline==='ebasketball')continue;
   const p=r.periodScores,format=r.halfScoreBasis;
   const pair=i=>Array.isArray(p)&&p.length===2&&p.every(a=>Array.isArray(a)&&count(a[i]));
   const total=Array.isArray(p)&&p.length===2&&p.every(a=>Array.isArray(a)&&a.every(count))&&p[0].length===p[1].length&&p[0].length>0;
   add('คะแนนรายช่วง (ผลจบ)',!!total);
   if(r.periodScoreBasis==='provider_slots_unverified_format')continue;
   if(format==='verified_quarter_sum'){for(let i=0;i<4;i++)add('Q'+(i+1),pair(i));}
   if(format==='reported_halves'){for(let i=0;i<2;i++)add('H'+(i+1),pair(i));}
  }
  return [...fields.values()].map(f=>({...f,available:f.eligible-f.missing,coveragePct:f.eligible?Math.round(10000*(f.eligible-f.missing)/f.eligible)/100:null})).sort((a,b)=>b.missing-a.missing||a.name.localeCompare(b.name));
 }
 const columns=cols(board.matches),groups=[...providers].sort(([a],[b])=>a.localeCompare(b)).map(([provider,rows])=>({provider,rows:rows.length,columns:cols(rows)}));
 for(const col of columns){for(const k of ['eligible','missing','available'])assert.equal(groups.reduce((n,g)=>n+(g.columns.find(f=>f.name===col.name)?.[k]||0),0),col[k]);}
 const at=Date.parse(board.attemptedAt);
 return {status:'observed_board',date:day,checkedAt:new Date(now).toISOString(),boardAttemptedAt:Number.isFinite(at)&&at<=now?new Date(at).toISOString():null,rows:seen.size,columns,providers:groups,scope:'stored_canonical_board_only_excludes_browser_overlays',worldwideCoveragePct:null,requestsAttempted:0};
}
function read(day,now=Date.now()){
 if(!validDate(day))throw Error('invalid date');
 return audit(JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(ROOT,'dist/sports-daily/basketball',day+'.json.gz')),{maxOutputLength:32000000})),day,now);
}
function selfTest(){
 const date='2026-12-08',now=Date.parse(date+'T14:00:00Z'),r={id:'a',date,provider:'ESPN',status:'completed',a:'A',b:'B',score:[80,72],periodScores:[[20,20,20,20],[18,18,18,18]],halfScoreBasis:'verified_quarter_sum'};
 const half={...r,id:'b',provider:'Scores24',periodScores:[[40,40],[36,36]],halfScoreBasis:'reported_halves'};
 const unknown={...r,id:'c',periodScoreBasis:'provider_slots_unverified_format'};
 const scheduled={...r,id:'d',status:'scheduled'};
 const bad={...r,id:'e',periodScores:[[20,20,null,20],[18,18,18,18]]};
 const board={sport:'basketball',date,matches:[r,half,unknown,scheduled,bad]},before=JSON.stringify(board);
 const report=audit(board,date,now),col=name=>report.columns.find(f=>f.name===name);
 assert.equal(report.rows,5);assert.equal(col('Q1').eligible,2);assert.equal(col('Q3').available,1);assert.equal(col('H1').eligible,1);assert.equal(col('คะแนนรายช่วง (ผลจบ)').available,3);assert.equal(report.requestsAttempted,0);assert.equal(JSON.stringify(board),before);
 assert.throws(()=>audit({...board,matches:[r,r]},date,now));assert.throws(()=>audit(board,'2026-12-07',now));assert.throws(()=>audit({...board,matches:[{...r,date:'2026-12-07'}]},date,now));
 console.log('PASS basketball stored column audit: provider totals, verified quarter/half eligibility, null scores, duplicates and no writes');
}
module.exports={audit,read,bangkokDate,selfTest};
if(require.main===module){
 try{if(process.argv[2]==='--self-test')selfTest();else console.log(JSON.stringify(read(process.argv[2]||bangkokDate(Date.now()))));}
 catch(e){console.error('Basketball audit failed: '+e.message);process.exitCode=1;}
}
