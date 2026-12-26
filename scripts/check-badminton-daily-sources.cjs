'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),zlib=require('node:zlib');
const context={window:{},Date,URL,URLSearchParams,Intl};
vm.createContext(context);
vm.runInContext(fs.readFileSync('dist/sports-daily.js','utf8'),context);
const S=context.window.RallybookSports;
const date='2026-12-10',now=Date.parse('2026-12-26T12:10:00+07:00'),checkedAt='2026-12-26T11:00:00+07:00';
const op={provider:'OddsPapi',date:'2026-12-26',checkedAt,start:'2026-12-26T15:00:00+07:00',time:'15:00',supplemental:true,
 source:'https://oddspapi.io/en/docs/get-fixtures',id:'op-badminton-12',sourceMatchId:'12',a:'Anne',b:'Bea',aId:'op-1',bId:'op-2',competition:'Open WS',status:'scheduled',hasOdds:true};
const fallback=matches=>S.badmintonFallback({sport:'badminton',provider:'OddsPapi',checkedAt,matches},op.date,now);
assert.equal(fallback([op]).length,1);
assert.equal(fallback([op])[0].prices[0],null);
assert.equal(fallback([{...op,status:'live'}])[0].status,'unconfirmed');
assert.equal(fallback([op,{...op,id:'op-badminton-13',sourceMatchId:'13',aId:op.bId,bId:op.aId}]).length,0);
for(const patch of [{date},{source:'https://wrong.invalid/'},{sourceConflicts:true},{provider:'Unknown'},{checkedAt:'2026-12-26T18:00:00Z'}])assert.equal(fallback([{...op,...patch}]).length,0);
const mo={...op,provider:'MoviOdds',source:'https://moviodds.com/odds?sport=badminton',status:'live',
 sourceSignature:{home:op.a,away:op.b,league:op.competition,kickoffUtc:op.start}};
assert.equal(S.badmintonOverlayView(mo,now).gender,'women');
assert.equal(S.badmintonOverlayView(mo,now).status,'unconfirmed');
assert.equal(S.badmintonOverlayView({...mo,a:'Another name'},now).gender,undefined);
assert.equal(S.badmintonOverlayView({...mo,gender:'men'},now).discipline,undefined);
const m={id:'scores24-badminton-44',aId:'1',bId:'2',date,start:date+'T13:00:00+07:00',provider:'Scores24',
 a:'Anne',b:'Bea',source:'https://scores24.live/en/badminton/m-10-12-2026-anne-bea',competition:'Cup',prices:[null,null],status:'completed'};
const a={market:'moneyline',period:'match',unit:'winner',line:'',bookmaker:'bet365',provider:m.provider,source:m.source,
 phase:'source_display',selection:'A',price:1.5,checkedAt:date+'T12:30:00+07:00',matchId:m.id,sourceMatchId:'44',identityVerified:true,a:m.a,b:m.b};
const b={...a,selection:'B',price:2.2};
const snapshot=JSON.stringify(m);
const recover=(records,rows=[m],when=now)=>S.badmintonArchivePairs(rows,{sport:'badminton',date,records},date,when);
const pair=recover([b,a,a]).get(m.id);
assert.equal(pair.prices.join('/'),'1.5/2.2');
assert.equal(recover([a,b],[m],Date.parse(m.start)+120000).size,0);
assert.equal(recover([a,b],[m,m]).size,0);
assert.equal(recover([a,b,{...b,price:2.3}]).size,0);
assert.equal(recover([a,b],[{...m,prices:[1.6,null]}]).size,0);
assert.equal(recover([a,b],[{...m,sourceConflicts:true}]).size,0);
for(const patch of [{bookmaker:'other'},{checkedAt:m.start},{checkedAt:date+'T12:00:00Z'},{checkedAt:date+'T12:31:00+07:00'},
 {price:0},{a:'Someone else'},{identityVerified:false},{conflict:true},{sourceMatchId:'1'},{stage:'inplay'},{line:1},{market:'handicap'}])
 assert.equal(recover([a,{...b,...patch}]).size,0,JSON.stringify(patch));
assert.equal(JSON.stringify(m),snapshot);
assert(!S.badmintonFreshPair({...m,badmintonArchivePair:pair},now));
const html=S.table([{...m,badmintonArchivePair:pair}],'badminton');
assert.match(html,/ราคาย้อนหลัง/);assert.match(html,/bet365/);
for(const bookmaker of ['ไม่ระบุ Bookmaker','',null])assert.equal(recover([{...a,bookmaker},{...b,bookmaker}]).size,0);
assert.match(S.badmintonOddsPanel([],{sourceHealth:[]},date,{},now),/N\/A/);
assert.match(S.badmintonOddsPanel([{...m,badmintonArchivePair:pair}],{},date,{},now),/จากคลังเพิ่ม 1 คู่/);
console.log('PASS: scoped schedule fallback, stale live expiry, explicit draw, historical pairs isolated from current prices');
// Optional read-only replay. No hard-coded price or coverage target.
if(process.argv.includes('--replay')){
 let all=0,prior=0,added=0;const sources={};
 for(let i=5;i<=13;i++){
  const d='2026-12-'+String(i).padStart(2,'0');
  const get=dir=>{const path='dist/'+dir+'/badminton/'+d+'.json.gz';return fs.existsSync(path)?JSON.parse(zlib.gunzipSync(fs.readFileSync(path))):null};
  const board=get('sports-daily'),archive=get('odds-history');
  if(!board)continue;
  const view=S.badmintonDailyBoard({board,overlay:get('moviodds-daily'),archive,date:d,now}),rows=view.rows;
  assert.equal(rows.filter(r=>r.status==='live'||r.status==='scheduled').length,0);
  assert.equal(new Set(rows.map(r=>r.id)).size,rows.length);
  const extra=new Map(rows.filter(m=>m.badmintonArchivePair).map(m=>[m.id,m.badmintonArchivePair]));
  if(d===date){
   const metrics=S.metrics(rows,'badminton');
   assert.equal(metrics.unconfirmed,S.filter(rows,{sport:'badminton',status:'unconfirmed'}).length);
   assert.equal(metrics.other,S.filter(rows,{sport:'badminton',status:'other'}).length);
   for(const m of rows.filter(r=>r.status==='unconfirmed')){
    assert.equal(m.checkedAt,board.matches.find(r=>r.id===m.id)?.checkedAt??m.checkedAt);
    assert(!m.winner&&m.score.every(p=>p==null));
   }
  }
  const before=rows.filter(x=>x.priceInfo&&x.prices?.length===2&&x.prices.every(p=>Number.isFinite(p)&&p>1)).length;
  for(const item of extra.values())sources[item.provider]=(sources[item.provider]||0)+1;
  assert(before+extra.size<=rows.length);all+=rows.length;prior+=before;added+=extra.size;
  console.log(d,{primary:board.matches.length,visible:rows.length,daily:before,archive:extra.size,review:view.review.length});
 }
 console.log(JSON.stringify({all,prior,added,total:prior+added,sources}));
}
const board=matches=>({sport:'badminton',date:op.date,matches});
const primary={...m,date:op.date,start:op.start,competition:'Open XD',round:'QF',gender:'mixed',discipline:'doubles',
 a:'An Chen / Bea Lu',b:'Cara Som / Dan Lim',status:'scheduled',checkedAt};
const game={...op,competition:'Open XD',round:'QF',gender:'mixed',discipline:'doubles',category:'XD',
 a:'Dan Lim / Cara Som',b:'Bea Lu / An Chen'};
function projected(g,rows=[primary]){
 return S.badmintonDailyBoard({board:board(rows),backup:{...board([g]),provider:'OddsPapi',checkedAt},date:op.date,now});
}
assert.equal(projected(game).duplicates.length,1);
for(const patch of [{round:'SF'},{gender:'men'},{a:'Dan Lim'},{b:'Bea Lu / Else Name'},{start:op.date+'T15:20:00+07:00',time:'15:20'}])
 assert.equal(projected({...game,...patch}).review.length,1,JSON.stringify(patch));
const additional={...game,a:'Eve Ho / Fei Ji',b:'Gail Lin / Han Xu'};
const partial=projected(additional);
assert.equal(partial.rows.length,2);
assert.equal(projected(additional,partial.rows).rows.length,2);
assert(!partial.rows[1].priceInfo&&partial.rows[1].prices.every(p=>p===null));
const stale={...primary,status:'live',score:[1,0],periodScores:[[21],[12]],winner:1};
const expired=projected(game,[stale]).rows[0];
assert.equal(expired.status,'unconfirmed');assert.equal(expired.checkedAt,stale.checkedAt);
assert.equal(expired.winner,null);assert.equal(expired.periodScores[0].length,0);
assert.match(S.table([expired],'badminton'),/รอยืนยันผล/);
assert.equal(stale.status,'live');assert.equal(stale.winner,1);
const q={provider:'Scores24',source:m.source,sourceMatchId:'44',market:'match_winner',phase:'prematch',
 checkedAt:'2026-12-26T11:10:00+07:00',identityVerified:true,sameBookmaker:true,
 sides:[{price:1.7,bookmaker:'Book'},{price:2.1,bookmaker:'Book'}]};
const priced={...primary,prices:[1.7,2.1],priceInfo:q};
assert(S.badmintonFreshPair(priced,now));assert(!S.badmintonFreshPair(priced,now+1));
assert(S.badmintonDailyPair(priced,now+1));
for(const leg of [{checkedAt},{provider:'Other'},{sourceMatchId:'5'},{phase:'inplay'},{period:'set'},{market:'handicap'},{bookmaker:'unknown'},{selection:'A'}])
 assert(!S.badmintonDailyPair({...priced,priceInfo:{...q,sides:[q.sides[0],{...q.sides[1],...leg}]}},now));
const panel=S.badmintonSourcePanel({sourceHealth:[{provider:'A',date:op.date,status:'ok',matches:0,checkedAt:q.checkedAt},
 {provider:'B',status:'failed'},{provider:'C',status:'not_configured'},{provider:'D',status:'ok',matches:0,checkedAt:m.start}]},null,op.date,partial,now);
for(const message of ['ต้นทางตอบ 0 คู่','ดึงไม่สำเร็จ','ยังไม่ได้ตั้งค่า','ข้อมูลเก่า'])assert(panel.includes(message));
console.log('PASS: partial dates, swapped teams and members, original timestamps, price boundaries and observation states');

// Dated Scores24 markets require a verified ordered binding on both legs.
// The earlier kickoff is evidence for display only, never a live price.
{
 const source='https://scores24.live/en/badminton/odds?date='+date;
 const fixture={...m,statusDetail:'ended',checkedAt:date+'T15:00:00+07:00'};
 const binding={id:m.id,aId:m.aId,bId:m.bId,start:date+'T12:45:00+07:00',provider:m.provider};
 const previous={...m,start:binding.start,status:'scheduled',checkedAt:date+'T09:30:00+07:00',revision:'f'.repeat(40)};
 const row={...fixture,previousSchedule:previous};
 const legs=[a,b].map(q=>({...q,bookmaker:'Thunderpick',source,dailyBinding:binding}));
 const price=recover(legs,[row]).get(m.id);
 assert.equal(price.previousStart,binding.start);
 assert.equal(price.checkedAt,a.checkedAt);
 const displayed={...row,badmintonArchivePair:price};
 assert.equal(S.value(displayed,'priceB'),b.price);
 assert.match(S.table([displayed],'badminton'),/กำหนดเดิม/);
 assert.equal(S.badmintonFreshPair(displayed,now),false);
 assert.equal(recover(legs,[fixture]).size,0);
 for(const change of [{aId:'wrong'},{a:'wrong'},{category:'XD'},{round:'final'},{revision:'x'},
   {discipline:'doubles'},{start:m.start},{checkedAt:m.start},{sourceConflicts:true},{status:'completed'}]){
  assert.equal(recover(legs,[{...row,previousSchedule:{...previous,...change}}]).size,0,JSON.stringify(change));
 }
 for(const change of [{source:m.source},{source:source+'0'},{dailyBinding:null},{dailyBinding:{...binding,bId:'3'}},
   {dailyBinding:{...binding,start:m.start}},{checkedAt:binding.start},{bookmaker:'Unibet'},{identityVerified:false},
   {sourceMarketGroupId:'other'},{sourceMatchId:'22'},{inPlay:true},{phase:'live'}]){
  assert.equal(recover([legs[0],{...legs[1],...change}],[row]).size,0,JSON.stringify(change));
 }
 for(const start of [date+'T11:55:00+07:00',date+'T12:30:00+07:00']){
  const q=legs.map(x=>({...x,dailyBinding:{...binding,start}}));
  assert.equal(recover(q,[{...row,previousSchedule:{...previous,start}}]).size,0);
 }
 const walkover={...m,statusDetail:'walkover',score:[null,null],winner:1};
 const render=S.table([walkover],'badminton');
 assert.match(render,/data-export-outcome="A ชนะผ่าน \(W\/O\)"/);
 assert.match(render,/<b>—<\/b>/);
 assert.equal(recover([a,b],[walkover]).size,0);
}
console.log('PASS: exact historical schedules, source and bookmaker isolation, walkover outcome and blank scores');
{
 const walk={...m,statusDetail:'walkover',winner:1,score:[null,null],periodScores:[[],[]],resultEvidence:{
  provider:'Scores24',basis:'native_explicit_walkover',sourceStatusCode:'91',sourceWinner:2,reversed:true,
  sourceMatchId:m.id,source:m.source,historySource:m.source}};
 const metrics=Object.fromEntries(S.dailyMissingColumns([walk],'badminton',now).map(x=>[x.name,x]));
 assert.equal(metrics['ผู้ชนะ'].eligible,1);
 assert.equal(metrics['ผู้ชนะ'].missing,0);
 assert.equal(metrics['คะแนน'].eligible,0);
 assert.equal(metrics['คะแนนรายเกม'].eligible,0);
}
