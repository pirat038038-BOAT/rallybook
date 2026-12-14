// Cross-check the Python summary against the JS analytics for all retained weeks.
// Usage: node scripts/check-tennis10-annual-summary.cjs <fresh-summary.json>
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../dist'),context={window:{}};
vm.createContext(context);
for(const file of ['rankings-view.js','ranking-analytics.js'])vm.runInContext(fs.readFileSync(path.join(root,file),'utf8'),context,{filename:file});
const {analyze}=context.window.RallybookRankingAnalytics;
const cache=new Map();
async function get(name){
 const file=path.resolve(root,name);
 if(!file.startsWith(root+path.sep))throw Error('Invalid archive path');
 if(cache.has(file))return cache.get(file);
 const raw=fs.readFileSync(file),doc=JSON.parse((file.endsWith('.gz')?zlib.gunzipSync(raw):raw).toString('utf8'));
 cache.set(file,doc);
 if(cache.size>16)cache.delete(cache.keys().next().value);
 return doc;
}
(async()=>{
 const summary=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),m=await get('ranking-history.json');
 assert.equal(summary.manifestBuiltAt,m.builtAt);assert.equal(summary.today,m.today);assert.equal(summary.validationRevision,3);
 const weeks=[...new Set(m.weeks)].sort(),report=[];
 assert.ok(weeks.length,'No archive weeks');
 for(const type of ['men-singles','women-singles','men-doubles','women-doubles','mixed']){
  const js=await analyze(get,{type,week:weeks.at(-1),limit:weeks.length}),py=summary.types[type].weeks;
  assert.equal(js.length,weeks.length);assert.equal(py.length,weeks.length);
  const totals={type,weeks:weeks.length,full:0,partial:0,unknown:0,dropouts:0,returns:0,entries:0};
  for(let i=0;i<weeks.length;i++){
   const a=js[i],b=py[i],label=type+' '+weeks[i];
   assert.equal(a.week,weeks[i],label);assert.equal(b.week,weeks[i],label);
   const status=a.verified?'complete':a.partial?'partial':'unknown';
   assert.equal(b.eventStatus,status,label+' event status');
   if(status==='complete')totals.full++;else if(status==='partial')totals.partial++;else totals.unknown++;
   for(const [k,j] of [['dropouts','out'],['returns','returns'],['entries','entries']]){
    assert.equal(b[k],a[j],label+' '+k);
    totals[k]+=a[j]??0;
   }
   if(status==='unknown')assert.equal(b.dropouts,null,label+' unknown is not zero');
  }
  const year=summary.types[type].periods.year;
  assert.equal(year.weeks,weeks.length);
  assert.equal(year.eventCompleteWeeks,totals.full);
  assert.equal(year.eventKnownWeeks,totals.full+totals.partial);
  assert.ok(year.uniqueDropouts===null||year.uniqueDropouts<=totals.dropouts);
  report.push(totals);
 }
 console.log(JSON.stringify({archiveDate:m.today,scope:'retained weeks; known event totals only; mixed uses individual doubles ranks',groups:report},null,2));
 if(process.env.GITHUB_STEP_SUMMARY){
  const cols=['type','weeks','full','partial','unknown','dropouts','returns','entries'];
  fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'## Annual ranking summary cross-check\n\nArchive date: '+m.today+'\n\n| '+cols.join(' | ')+' |\n| '+cols.map(()=> '---').join(' | ')+' |\n'+report.map(r=>'| '+cols.map(k=>r[k]).join(' | ')+' |').join('\n')+'\n\nAll event counts compared against fresh Python summary. Partial/unknown weeks are not complete coverage. No source requests or published data writes.\n');
 }
})().catch(e=>{console.error(e);process.exitCode=1});
