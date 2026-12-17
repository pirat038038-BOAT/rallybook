// Exercise the standalone Daily reader with a fixed Bangkok midnight. No external I/O.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../dist/daily.js'),'utf8');
const marker="window.addEventListener('rallybook:view'";
const exposed=source.replace(marker,'window.refreshTest={bangkokDay,dailyRolloverDue,dailySupplementRows,liveTennisDailySummary,dailySupplementSignature,progressivelyLoadDaily};'+marker);
const before=Date.parse('2026-12-31T16:58:00Z'),after=Date.parse('2026-12-31T17:01:00Z');
const day='2027-01-01',stamp=new Date(before).toISOString();
function load(search=''){
 const elements={'daily-date':{value:'2026-12-31'},'section-select':{value:'history'}};
 const context={window:{addEventListener(){}},document:{getElementById:id=>elements[id]},
  location:{search},Intl,URLSearchParams,Date,setInterval(){}};
 vm.runInNewContext(exposed,context);
 return context.window.refreshTest;
}
const api=load();
const row={id:'lta-tennis-1',date:day,provider:'LiveTennisAPI',a:'A',b:'B',competition:'Test',
 checkedAt:stamp,status:'scheduled',start:'2027-01-01T03:00:00+07:00',time:'03:00'};
const doc={schema:1,date:day,sport:'tennis',provider:'LiveTennisAPI',scope:{endpoint:'/fixtures'},checkedAt:stamp,matches:[row]};
const live=(file,previous=[],now=after)=>api.dailySupplementRows([null,file],day,previous,now);
async function checkRefresh(){
 assert.equal(api.bangkokDay(before),'2026-12-31');
 assert.equal(api.bangkokDay(after),day);
 assert(!api.dailyRolloverDue(before));
 assert(api.dailyRolloverDue(after));
 assert(!load('?day=2026-12-31').dailyRolloverDue(after));
 const previous=live(doc);
 assert.equal(previous.length,1);
 assert(api.liveTennisDailySummary(previous,before).includes('ตารางล่วงหน้า'));
 assert(api.liveTennisDailySummary(previous,after).includes('รอข้อมูลรอบวันนี้'));
 const changed={...previous[0],round:'QF'};
 assert.notEqual(api.dailySupplementSignature(previous),api.dailySupplementSignature([changed]));
 const revision=t=>({...doc,checkedAt:t,matches:[{...row,checkedAt:t,id:'lta-tennis-2'}]});
 for(const bad of [null,{...doc,matches:[]},{...doc,provider:'Other'},{...doc,scope:{}},{...doc,date:'2026-12-31'},
     {...doc,matches:[row,row]},...[{time:'10:00'},{date:'2027-01-02'},{provider:'Other'},{checkedAt:null},{a:''},{id:'other'}]
      .map(change=>({...doc,matches:[{...row,...change}]})),revision('2026-12-31T17:02:00Z')]){
  assert.equal(live(bad).length,0);
  const kept=live(bad,previous);
  assert.equal(kept.length,1);
  assert.equal(kept[0].id,row.id);
  assert.equal(kept[0].verification.checkedAt,stamp);
  assert(api.liveTennisDailySummary(kept,after).includes('แสดงข้อมูลเดิม'));
 }
 assert.equal(live(revision('2026-12-31T16:30:00Z'),previous)[0].id,row.id);
 assert.equal(previous[0].verification.retained,undefined);
 assert.equal(api.dailySupplementRows([null,null],'2027-01-02',previous,after).length,0);
 const recovered=live(revision('2026-12-31T17:00:00Z'),previous);
 assert.equal(recovered[0].id,'lta-tennis-2');
 assert(!api.liveTennisDailySummary(recovered,after).includes('รอข้อมูลรอบวันนี้'));
 const publications=[];
 await api.progressivelyLoadDaily({primary:Promise.reject(Error('unavailable')),overlay:Promise.resolve([null,doc])},
  true,(data,overlays,done)=>publications.push([data.primaryUnavailable,overlays[1],done]),()=>true);
 assert.deepEqual(publications,[[true,doc,true]]);
 console.log('PASS Tennis Daily midnight, manual dates, independent sources, timestamp and retention checks');
}
module.exports=checkRefresh;
if(require.main===module)checkRefresh().catch(error=>{console.error(error);process.exitCode=1});
