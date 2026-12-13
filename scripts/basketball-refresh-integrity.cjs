/* Compare identical fixture identities across a refresh. No provider calls. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const A=require('./basketball-daily-column-audit.cjs');
const ROOT=path.resolve(__dirname,'..');
function capture(days,now=Date.now(),reader=A.read){
 return {schema:1,checkedAt:new Date(now).toISOString(),days:days.map(date=>{
  try{const r=reader(date,now,ROOT,true);if(!Array.isArray(r.fixtureCells))throw Error('no cells');return {date,status:'observed',fixtures:r.fixtureCells};}
  catch(e){return {date,status:'unavailable',fixtures:[]};}
 })};
}
function compare(before,after){
 const totals={retained:0,recovered:0,lost:0,stillMissing:0,newlyEligible:0,noLongerEligible:0};
 const report={schema:1,sport:'basketball',scope:'same_fixture_identity_and_eligible_cells_before_after',beforeAt:before.checkedAt,checkedAt:after.checkedAt,days:[],requestsAttempted:0};
 const identity=r=>JSON.stringify(['provider','aId','bId','start','competition','country','gender','discipline'].map(k=>r[k]));
 const known=v=>['string','number'].includes(typeof v)&&!['','0','-1','-2','null','undefined','none','unknown'].includes(String(v).trim().toLowerCase());
 const valid=r=>!r.conflicted&&typeof r.id==='string'&&r.id&&r.provider&&known(r.aId)&&known(r.bId)&&String(r.aId)!==String(r.bId)&&typeof r.start==='string'&&Number.isFinite(Date.parse(r.start));
 const index=rs=>{const m=new Map();for(const r of rs){if(m.has(r.id))throw Error('duplicate fixture');m.set(r.id,r)}return m};
 for(const b of before.days){
  const a=after.days.find(d=>d.date===b.date);
  if(b.status!=='observed'||a?.status!=='observed'){report.days.push({date:b.date,status:'not_comparable'});continue}
  const old=index(b.fixtures),cur=index(a.fixtures),fields=new Map();
  const d={date:b.date,status:'compared',beforeFixtures:old.size,afterFixtures:cur.size,matchedFixtures:0,removedFixtures:0,newFixtures:0,identityReview:0};
  for(const [id,r] of old){
   const n=cur.get(id);
   if(!n){d.removedFixtures++;continue}
   if(!valid(r)||!valid(n)||identity(r)!==identity(n)){d.identityReview++;continue}
   d.matchedFixtures++;
   const f1=new Map(r.fields.map(f=>[f.name,f])),f2=new Map(n.fields.map(f=>[f.name,f]));
   for(const name of new Set([...f1.keys(),...f2.keys()])){
    const x=f1.get(name),y=f2.get(name);
    if(!x?.eligible&&!y?.eligible)continue;
    const f=fields.get(name)||{name,retained:0,recovered:0,lost:0,stillMissing:0,newlyEligible:0,noLongerEligible:0};
    const key=!x?.eligible?'newlyEligible':!y?.eligible?'noLongerEligible':x.available?(y.available?'retained':'lost'):(y.available?'recovered':'stillMissing');
    f[key]++;totals[key]++;fields.set(name,f);
   }
  }
  d.newFixtures=[...cur.keys()].filter(id=>!old.has(id)).length;
  d.fields=[...fields.values()].sort((x,y)=>y.lost-x.lost||y.stillMissing-x.stillMissing||x.name.localeCompare(y.name));
  report.days.push(d);
 }
 report.totals=totals;report.comparedDays=report.days.filter(d=>d.status==='compared').length;
 report.note='Freshness can expire with time; lost means availability decreased, not proof of deleted source evidence. New/removed/changed fixtures are separate.';
 return report;
}
function selfTest(){
 const r={id:'m',provider:'ESPN',aId:'1',bId:'2',start:'2026-12-13T12:00:00Z',fields:[{name:'rank',eligible:1,available:0},{name:'price',eligible:1,available:1}]};
 const n={...r,fields:[{name:'rank',eligible:1,available:1},{name:'price',eligible:1,available:0},{name:'score',eligible:1,available:1}]};
 const doc=fixtures=>({days:[{date:'2026-12-13',status:'observed',fixtures}]});
 const result=compare(doc([r]),doc([n]));
 assert.equal(result.totals.recovered,1);assert.equal(result.totals.lost,1);assert.equal(result.totals.newlyEligible,1);
 assert.equal(compare(doc([r]),doc([{...n,bId:'3'}])).days[0].identityReview,1);
 assert.equal(compare(doc([r]),doc([])).days[0].removedFixtures,1);
 assert.equal(compare(doc([]),doc([r])).days[0].newFixtures,1);
 assert.equal(compare(doc([r]),{days:[]}).comparedDays,0);
 assert.equal(compare(doc([r]),doc([{...r,conflicted:true}])).days[0].identityReview,1);
 console.log('PASS basketball refresh integrity');
}
module.exports={capture,compare,selfTest};
if(require.main===module){
 const [mode,file,...days]=process.argv.slice(2);
 if(mode==='--self-test')selfTest();
 else if(mode==='--capture'){
  if(!file||!days.length||new Set(days).size!==days.length||days.some(d=>!/^\d{4}-\d{2}-\d{2}$/.test(d)))throw Error('invalid snapshot arguments');
  fs.writeFileSync(file,JSON.stringify(capture(days)));
 }else if(mode==='--compare'){
  const before=JSON.parse(fs.readFileSync(file,'utf8')),after=capture(before.days.map(d=>d.date));
  const report=compare(before,after),out=path.join(ROOT,'dist/basketball-api/refresh-integrity.json');
  fs.mkdirSync(path.dirname(out),{recursive:true});fs.writeFileSync(out+'.tmp',JSON.stringify(report));fs.renameSync(out+'.tmp',out);
  console.log('BASKETBALL_REFRESH_INTEGRITY '+JSON.stringify({comparedDays:report.comparedDays,totals:report.totals}));
 }else throw Error('invalid mode');
}
