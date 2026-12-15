'use strict';
const A=require('../dist/basketball-center.js');
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const dateFormat=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'});
const BASIC=['วันแข่งขัน','เวลาแข่งขัน','ประเทศ','ลีก / ทัวร์นาเมนต์','ทีม A','ทีม B','สถานะ'];
const API_FIELDS=[...BASIC,'สกอร์','คะแนนรายช่วงตรงกับผลจบ'];
function field(name,eligible,available){
 if(!Number.isSafeInteger(eligible)||eligible<0||!Number.isSafeInteger(available)||available<0||available>eligible)throw Error('invalid field counts');
 return {name,eligible,available,missing:eligible-available,pct:eligible?Math.round(10000*available/eligible)/100:null,to90:Math.max(0,Math.ceil(eligible*9/10)-available)};
}
function apiCells(row,now){
 const nonempty=v=>typeof v==='string'&&v.trim().length>0;
 const values=[A.dateOk(row.date),Number.isFinite(Date.parse(row.start)),nonempty(row.country),nonempty(row.competition),nonempty(row.a),nonempty(row.b),['scheduled','live','completed','postponed','cancelled','abandoned','unconfirmed'].includes(row.status)];
 const cells=BASIC.map((name,i)=>field(name,1,Number(values[i])));
 const done=row.status==='completed'&&Date.parse(row.start)<=now;
 cells.push(field('สกอร์',Number(done),Number(done&&!!A.final(row))));
 cells.push(field('คะแนนรายช่วงตรงกับผลจบ',Number(done),Number(done&&!!A.verifiedPeriods(row))));
 return cells;
}
function merge(rows){
 const fields=new Map();
 for(const cells of rows)for(const f of cells){
  const prior=fields.get(f.name)||{eligible:0,available:0};
  prior.eligible+=f.eligible;prior.available+=f.available;fields.set(f.name,prior);
 }
 return [...fields].map(([name,f])=>field(name,f.eligible,f.available)).sort((a,b)=>b.to90-a.to90||a.name.localeCompare(b.name));
}
// Separate unmeasured fields from actual shortfalls. Never treat unavailable
// source-only ranks or prices as zero-valued observations.
const RECOVERY_FIELDS=['อันดับลีก A','อันดับลีก B','อันดับฤดูกาลก่อน A','อันดับฤดูกาลก่อน B','ราคา A','ราคา B','Win % A','Win % B','Q1','Q2','Q3','Q4','สกอร์','คะแนนรายช่วงตรงกับผลจบ'];
function recoveryQueue(days){
 const tasks=[],unmeasured=[];
 for(const day of days)for(const l of day.leagues){
  if(l.status!=='observed'||!Array.isArray(l.columns)||!l.rows)continue;
  for(const name of RECOVERY_FIELDS){
   const f=l.columns.find(c=>c.name===name);
   if(!f){unmeasured.push({date:day.date,leagueId:l.id,provider:l.provider,field:name,reason:'field_not_measured'});continue;}
   if(f.to90>0)tasks.push({date:day.date,leagueId:l.id,provider:l.provider,field:name,eligible:f.eligible,available:f.available,coveragePct:f.pct,additionalCellsTo90:f.to90});
  }
 }
 tasks.sort((a,b)=>b.additionalCellsTo90-a.additionalCellsTo90||a.date.localeCompare(b.date)||a.leagueId.localeCompare(b.leagueId)||a.field.localeCompare(b.field));
 return {basis:'measured_cell_shortfalls_not_request_counts',tasks,unmeasured,totalAdditionalCells:tasks.reduce((n,t)=>n+t.additionalCellsTo90,0)};
}
function buildPlan(master,read,audit,now=Date.now()){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length||!Number.isFinite(now))throw Error('invalid master');
 const today=dateFormat.format(new Date(now)),dates=[shift(today,-1),today,shift(today,1)],days=[];
 for(const date of dates){
  const entries=master.leagues.map(l=>({id:l.id,binding:A.sourceScope(l),rows:null,columns:null,status:'unmapped'}));
  const sources={};
  for(const kind of ['canonical','api']){
   const subset=entries.filter(l=>l.binding&&(l.binding.provider==='API-Basketball')===(kind==='api'));
   let board=null,report=null,byId=null;
   try{
    board=read(kind,date);
    if(board?.sport!=='basketball'||board.date!==date||!Array.isArray(board.matches)||board.matches.some(r=>!r||typeof r.id!=='string'||!r.id)||kind==='api'&&(board.provider!=='API-Basketball'||board.source!=='https://api-sports.io/sports/basketball'||board.sourceOnly!==true||!Number.isFinite(Date.parse(board.checkedAt))||Date.parse(board.checkedAt)>now))throw Error('invalid board');
    if(kind==='canonical'){
     let form=null,formStatus='missing';try{form=read('form',date);formStatus=form?'observed': 'missing'}catch{}
     report=audit(board,date,now,form,formStatus,true);
     if(!Array.isArray(report.fixtureCells)||report.fixtureCells.length!==board.matches.length)throw Error('missing cells');
     byId=new Map(report.fixtureCells.map(r=>[r.id,r]));
     if(byId.size!==board.matches.length)throw Error('duplicate cells');
    }
   }catch{sources[kind]={status:'unavailable_or_invalid',rows:null,matchedRows:null};for(const l of subset)l.status='archive_unavailable';continue;}
   const membership=new Map(),matches=new Map();
   for(const l of subset){
    const selected=A.leagueRows(board,master.leagues.find(x=>x.id===l.id),date);
    matches.set(l.id,selected);
    for(const r of selected)membership.set(r.id,(membership.get(r.id)||0)+1);
   }
   let matchedRows=0;
   for(const l of subset){
    const selected=matches.get(l.id).filter(r=>membership.get(r.id)===1);
    const cellRows=selected.map(r=>{
     if(kind==='api')return apiCells(r,now);
     const f=byId.get(r.id);
     if(!f||f.provider!==r.provider||f.start!==r.start||String(f.aId)!==String(r.aId)||String(f.bId)!==String(r.bId)||!Array.isArray(f.fields)||new Set(f.fields.map(x=>x.name)).size!==f.fields.length)throw Error('audit identity mismatch');
     return f.fields.map(x=>field(x.name,x.eligible,x.available));
    });
    l.rows=selected.length;matchedRows+=l.rows;l.columns=merge(cellRows);
    l.status=l.rows?'observed':'no_matching_rows';
    l.measurement=kind==='api'?'source_only_basic_fields':'canonical_display_audit';
    l.shortfall=l.columns.reduce((s,c)=>s+c.to90,0);
   }
   sources[kind]={status:'observed_board',rows:board.matches.length,matchedRows,unassignedRows:board.matches.length-matchedRows};
  }
  days.push({date,sources,leagues:entries.map(({binding,...l})=>({...l,provider:binding?.provider??null}))});
 }
 return {schema:1,sport:'basketball',basis:'priority_a_exact_native_daily_column_observations',checkedAt:new Date(now).toISOString(),target:90,days,recoveryQueue:recoveryQueue(days),sourceOnlyMeasuredFields:API_FIELDS,scope:'canonical_display_cells_and_separate_source_only_basic_fields',worldwideFixtureCoverage:null,requestsAttempted:0};
}
function selfTest(assert){
 const day='2026-12-14',now=Date.parse(day+'T05:00:00Z'),source='https://api-sports.io/sports/basketball';
 const l={id:'BB0001',gender:'women',binding:{provider:'API-Basketball',leagueId:'360',sourceCountry:'Europe',sourceNames:['EuroCup Women'],competitionType:'cup'}};
 const master={sport:'basketball',leagues:[l,...Array.from({length:118},(_,i)=>({id:'X'+i}))]};
 const row={id:'api-basketball-1',sourceMatchId:'1',provider:'API-Basketball',source,leagueId:'360',country:'Europe',competition:'EuroCup Women',competitionType:'cup',season:'2026-2027',aId:1,bId:2,a:'A',b:'B',date:day,start:day+'T10:00:00+07:00',status:'completed',score:[80,70],winner:1};
 const board={sport:'basketball',date:day,provider:'API-Basketball',source,sourceOnly:true,checkedAt:day+'T04:00:00Z',matches:[row]};
 const make=()=>buildPlan(master,(kind,d)=>{if(kind==='api'&&d===day)return board;throw Error('missing');},()=>{throw Error('unexpected audit')},now);
 const report=make(),v=report.days[1].leagues[0];
 const expanded=buildPlan({...master,leagues:[...master.leagues,{id:'NEW120'}]},()=>{throw Error('missing')},()=>null,now);
 assert.equal(expanded.days[1].leagues.length,120);assert.equal(expanded.days[1].leagues[119].status,'unmapped');
 assert.throws(()=>buildPlan({...master,leagues:[l,l]},()=>null,()=>null,now),/invalid master/);
 assert.equal(report.days.length,3);assert.equal(v.rows,1);assert.equal(v.columns.find(c=>c.name==='สกอร์').available,1);assert.equal(v.columns.find(c=>c.name==='คะแนนรายช่วงตรงกับผลจบ').to90,1);
 assert.equal(v.columns.some(c=>c.name==='ราคา A'),false);assert.equal(report.days[0].leagues[0].status,'archive_unavailable');assert.equal(report.days[0].leagues[0].columns,null);
 assert.equal(report.days[1].leagues[1].status,'unmapped');assert.equal(report.worldwideFixtureCoverage,null);
 assert.equal(report.recoveryQueue.tasks.length,1);assert.equal(report.recoveryQueue.totalAdditionalCells,1);
 assert.equal(report.recoveryQueue.tasks[0].field,'คะแนนรายช่วงตรงกับผลจบ');
 assert.ok(report.recoveryQueue.unmeasured.some(x=>x.field==='ราคา A'));
 assert.equal(recoveryQueue([{date:day,leagues:[{status:'archive_unavailable',columns:null}]}]).tasks.length,0);
 assert.equal(field('x',11,9).to90,1);assert.equal(field('x',0,0).pct,null);
 console.log('PASS Priority A daily column plan');
}
module.exports={buildPlan,selfTest,field,merge,recoveryQueue};
