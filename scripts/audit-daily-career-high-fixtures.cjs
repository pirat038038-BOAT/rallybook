// Read-only Daily fixture A/B audit; reuses the real browser lookup and unpacker.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),read=p=>fs.readFileSync(path.join(root,p),'utf8');
function load(readCode){
 const context=vm.createContext({window:{addEventListener(){}},document:{getElementById(){return null}},location:{search:''},setInterval(){},Intl,Date,URLSearchParams});
 vm.runInContext(readCode('dist/career-high-resolver.js'),context);
 const daily=readCode('dist/daily.js'),marker="window.addEventListener('rallybook:view'";
 const end=daily.indexOf(marker);
 if(end<0)throw Error('Daily audit entry point missing');
 vm.runInContext(daily.slice(0,end)+'window.auditDaily={unpack,dailyCareerHighCoverage,buildCareerHighWtaIndex};})();',context);
 return context.window.auditDaily;
}
// CORE START
function validDate(day){
 if(typeof day!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(day))return false;
 const date=new Date(day+'T00:00:00Z');
 return Number.isFinite(+date)&&date.toISOString().slice(0,10)===day;
}
function summarize(api,data,day,doc){
 if(!validDate(day)||doc.date!==day||!Array.isArray(doc.matches)||!doc.events||!doc.players)throw Error('Invalid date snapshot');
 const ids=new Set();
 for(const t of doc.matches){
  if(!Array.isArray(t)||typeof t[0]!=='string'||!t[0]||ids.has(t[0]))throw Error('Invalid or duplicate fixture ID');
  ids.add(t[0]);
 }
 const rows=doc.matches.map(t=>api.unpack(t,day,doc));
 const report=api.dailyCareerHighCoverage(rows,data,api.buildCareerHighWtaIndex(data));
 const t=report.total,expected=rows.reduce((n,r)=>n+(r.discipline==='doubles'?4:2),0);
 const available=t.confirmed+t.archiveOnly+t.review;
 if(t.matches!==rows.length||t.slots!==expected||available+t.missing+t.unlinked!==expected)throw Error('Fixture denominator mismatch');
 const byReason={},gaps=report.gapRows||null;
 if(gaps){
  for(const g of gaps){
   if(g.a+g.b!==g.slots||!Number.isSafeInteger(g.slots)||g.slots<1)throw Error('A/B gap mismatch');
   const reason=byReason[g.reason]??={slots:0,a:0,b:0,groups:0};
   reason.slots+=g.slots;reason.a+=g.a;reason.b+=g.b;reason.groups++;
  }
  if(Object.values(byReason).reduce((n,g)=>n+g.slots,0)!==expected-t.confirmed)throw Error('Gap accounting mismatch');
 }
 // Focus on visible blank slots first, but never treat archive-only as verified.
 const queue=gaps?gaps.filter(g=>g.url&&['stored_unresolved','no_saved_rank','archive_only','conflict'].includes(g.reason)).sort((a,b)=>{
  const p={stored_unresolved:0,no_saved_rank:1,conflict:2,archive_only:3};
  return p[a.reason]-p[b.reason]||b.slots-a.slots||a.name.localeCompare(b.name);
 }):null;
 return {date:day,fixtureUpdatedAt:doc.updatedAt||null,careerHighCheckedAt:data.combinedCoverage?.checkedAt||null,scope:'retained Daily date file only; excludes separately loaded supplemental odds fixtures; expected participant slots, not distinct players',total:t,byLevel:report.byLevel,byDiscipline:report.byDiscipline,byReason:gaps?byReason:null,queue};
}
function compare(before,after){
 if(before.date!==after.date||before.total.matches!==after.total.matches||before.total.slots!==after.total.slots)throw Error('Unequal fixture populations');
 const a=before.total,b=after.total;
 return {confirmedDelta:b.confirmed-a.confirmed,availableDelta:(b.confirmed+b.archiveOnly+b.review)-(a.confirmed+a.archiveOnly+a.review),missingDelta:b.missing-a.missing,unlinkedDelta:b.unlinked-a.unlinked,bothSidesConfirmedDelta:b.bothSidesConfirmed-a.bothSidesConfirmed,bothSidesAvailableDelta:b.bothSidesAvailable-a.bothSidesAvailable};
}
// CORE END
function selfTest(){
 const fake={unpack:t=>({id:t[0],discipline:t[10]}),buildCareerHighWtaIndex:()=>({}),dailyCareerHighCoverage:()=>({total:{matches:2,slots:6,confirmed:1,archiveOnly:1,review:0,missing:2,unlinked:2,bothSidesConfirmed:0,bothSidesAvailable:0},byLevel:[],byDiscipline:[],gapRows:[{name:'B',url:'b',reason:'archive_only',slots:1,a:0,b:1},{name:'A',url:'a',reason:'no_saved_rank',slots:2,a:1,b:1},{name:'Unknown',url:'',reason:'unlinked',slots:2,a:1,b:1}]})};
 const day='2026-12-15',t=(id,k)=>Object.assign(Array(11).fill(null),{0:id,10:k}),doc={date:day,matches:[t('1','singles'),t('2','doubles')],players:{},events:{}};
 const report=summarize(fake,{},day,doc);
 assert.equal(report.total.slots,6);assert.equal(report.byReason.no_saved_rank.a,1);assert.equal(report.queue[0].name,'A');assert.equal(report.queue.length,2);
 assert.equal(compare(report,report).availableDelta,0);
 assert.throws(()=>summarize(fake,{},day,{...doc,matches:[t('1','singles'),t('1','doubles')]}),/duplicate/);
 assert.throws(()=>summarize(fake,{},'2026-02-30',doc),/Invalid date/);
 assert.throws(()=>compare(report,{...report,date:'2026-12-16'}),/Unequal/);
 console.log('PASS DB v6: Daily denominator, gap priorities, A/B accounting, duplicate and invalid date rejection');
}
function main(){
 const args=process.argv.slice(2);
 if(args.length===1&&args[0]==='--self-test'){selfTest();return}
 const day=args[0],i=args.indexOf('--baseline-ref'),ref=i<0?null:args[i+1],details=args.includes('--details');
 if(!validDate(day)||i===0||(i>=0&&(!ref||ref.startsWith('-')))||args.some((a,n)=>n!==0&&a!=='--details'&&a!=='--baseline-ref'&&!(i>=0&&n===i+1)))throw Error('Usage: node scripts/audit-daily-career-high-fixtures.cjs YYYY-MM-DD [--baseline-ref ref] [--details]');
 const data=JSON.parse(read('dist/career-high.json')),doc=JSON.parse(read('dist/daily/dates/'+day+'.json'));
 const current=summarize(load(read),data,day,doc),{queue,...summary}=current;
 if(details)summary.queue=queue;
 if(ref){
  const sha=execFileSync('git',['rev-parse','--verify','--end-of-options',ref+'^{commit}'],{cwd:root,encoding:'utf8'}).trim();
  const prior=summarize(load(p=>execFileSync('git',['show',sha+':'+p],{cwd:root,encoding:'utf8',maxBuffer:16*1024*1024})),data,day,doc);
  summary.baseline={sha,total:prior.total,...compare(prior,current)};
 }
 console.log('TENNIS_DAILY_CAREER_HIGH_FIXTURES '+JSON.stringify(summary));
}
if(require.main===module)main();
module.exports={summarize,compare,load};
