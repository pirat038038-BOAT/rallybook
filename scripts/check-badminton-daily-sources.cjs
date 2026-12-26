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
const a={market:'moneyline',period:'match',unit:'winner',line:'',bookmaker:'ไม่ระบุ Bookmaker',provider:m.provider,source:m.source,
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
for(const patch of [{bookmaker:'bet365'},{checkedAt:m.start},{checkedAt:date+'T12:00:00Z'},{checkedAt:date+'T12:31:00+07:00'},
 {price:0},{a:'Someone else'},{identityVerified:false},{conflict:true},{sourceMatchId:'1'},{stage:'inplay'},{line:1},{market:'handicap'}])
 assert.equal(recover([a,{...b,...patch}]).size,0,JSON.stringify(patch));
assert.equal(JSON.stringify(m),snapshot);
assert(!S.badmintonFreshPair({...m,badmintonArchivePair:pair},now));
const html=S.table([{...m,badmintonArchivePair:pair}],'badminton');
assert.match(html,/ราคาย้อนหลัง/);assert.match(html,/ไม่ระบุ Bookmaker/);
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
  const rows=board.matches,extra=S.badmintonArchivePairs(rows,archive,d,now);
  const before=rows.filter(x=>x.priceInfo&&x.prices?.length===2&&x.prices.every(p=>Number.isFinite(p)&&p>1)).length;
  for(const item of extra.values())sources[item.provider]=(sources[item.provider]||0)+1;
  assert(before+extra.size<=rows.length);all+=rows.length;prior+=before;added+=extra.size;
  console.log(d,rows.length,before,extra.size,before+extra.size);
 }
 console.log(JSON.stringify({all,prior,added,total:prior+added,sources}));
}
