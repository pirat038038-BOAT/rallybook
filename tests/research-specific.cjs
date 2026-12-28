const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {gunzipSync}=require('node:zlib');
const P=require('../dist/research-player-core');
const K=require('../dist/research-specific-core');
const db=JSON.parse(gunzipSync(fs.readFileSync(require.resolve('../dist/research-specific-evidence.json.gz'))));
const row=(score,options={})=>({id:'1',date:'2025-04-01',ak:'a',bk:'b',a:'A',b:'B',provider:'tests',league:'Example',home:'a',score,periods:[],quotes:[],...options});
const match=(s,score,options={},flip=false,period='ft')=>P.orient(row(score,options),flip?'b':'a',s,period);
function metric(a,name){const m=a.metrics.find(m=>m.label===name);assert.ok(m,name);return m}
test('all 19 profiles expose input schemas and evidence with coherent orientation',()=>{
 for(const s of P.sports){
  assert.ok(Object.keys(K.fields(s)).length);
  const x=match(s,[2,1],{},true);
  const a=K.analyze(s,[x]);
  assert.equal(a.total,1);assert.ok(a.metrics.length>=4);
  assert.equal(a.proof[0].result,'l');
  for(const m of a.metrics){
   assert.equal(m.rows.length,m.count);
   assert.ok(m.value===null||Number.isFinite(m.value));
   assert.ok(m.unit!=='%'||m.value>=0&&m.value<=100);
  }
 }
});
test('service statistics pool counts, keep genuine zeroes, and exclude unknowns',()=>{
 const games=[0,1,2].map(i=>match('tennis',[2,0],{id:i,periods:[[7,6],[6,1]]}));
 const data=[{holds:1,serviceGames:1,aces:0},{holds:2,serviceGames:5,aces:4},{}];
 const a=K.analyze('tennis',games,e=>data[e.r.id]);
 assert.equal(metric(a,'รักษาเกมเสิร์ฟ · Hold').value,50);
 assert.equal(metric(a,'เอซเฉลี่ย').value,2);
 assert.equal(metric(a,'เปลี่ยนเบรกพอยต์เป็นเกม').value,null);
 assert.equal(metric(a,'ชนะเซตที่จบ 7–6 หรือ 6–7').d,3);
});
test('ordered football goals, first scorer and minute bins use the selected team and full-time score',()=>{
 const s='football',e=match(s,[2,1],{periods:[[0,1],[2,0]]},true,'h1');
 const a=K.analyze(s,[e],()=>({goalsFor:'15',goalsAgainst:'46|90',xG:1.2,xGA:1.7}));
 assert.equal(metric(a,'นาที 1–15 · ยิงได้').value,1);
 assert.equal(metric(a,'นาที 76–90 · เสีย').value,1);
 assert.equal(metric(a,'ชนะหลังยิงได้ก่อน').value,0);
 assert.equal(metric(a,'ผลต่าง xG · ไม่ระบุโมเดล').value,-.5);
 assert.equal(metric(K.analyze(s,[e]),'เสียประตูก่อน').value,null);
 assert.equal(metric(K.analyze(s,[e],()=>({goalsFor:'15',goalsAgainst:'15|70'})),'ยิงได้ก่อน').value,null);
});
test('badminton late rallies are not invented from a 22–20 result',()=>{
 const e=match('badminton',[2,0],{periods:[[22,20],[21,18]]});
 const a=K.analyze('badminton',[e]);
 assert.equal(metric(a,'ชนะเกมที่ถึง 20–20').value,100);
 assert.equal(metric(a,'ชนะรายแต้มตั้งแต่ 18–18').value,null);
});
test('validation rejects impossible supplemental data and contradictory final scores',()=>{
 for(const [s,fields]of [
  ['football',{goalsFor:'5|22',goalsAgainst:'-'}],['football',{goalsFor:'91',goalsAgainst:'1'}],
  ['football',{goalsFor:'25|2',goalsAgainst:'10'}],['football',{goalsFor:'25|20',goalsAgainst:'-'}],
  ['tennis',{servicePoints:20,firstServeIn:15,doubleFaults:2,secondServeWon:4}],
  ['tennis',{holds:'4',serviceGames:'1'}],['chess',{moves:-1}],['chess',{opening:[]}],['badminton',{deuceWon:3}],
  ['mma',{takedowns:6,attempts:5}],['mma',{fightSeconds:23,controlSeconds:26}],['snooker',{centuries:2,fifties:1}],
  ['baseball',{earnedRuns:3}],['mma',{toString:1}],['snooker',{decider:2}],['tabletennis',{deuceWon:1,deucePoints:0}]
 ])assert.throws(()=>K.validate(s,fields,match(s,[2,1])));
 assert.deepEqual(K.validate('football',{goalsFor:'5|34',goalsAgainst:'20',firstGoal:'self',xG:'0.1'},match('football',[2,1])),
  {goalsFor:'5|34',goalsAgainst:'20',firstGoal:'SELF',xG:.1});
});
test('MMA result and reach comparisons use only known winning methods and complete measurements',()=>{
 const items=['Decision - Split','KO/TKO','SUB',null,'KO/TKO'].map((method,i)=>match('mma',null,{method,id:i,outcome:i===4?'l':'w'}));
 const a=K.analyze('mma',items,e=>e.r.id===1?{reachCm:170,oppReachCm:172}:{reachCm:175});
 assert.equal(metric(a,'สัดส่วนชัยชนะ · KO/TKO').d,3);
 assert.equal(metric(a,'สัดส่วนชัยชนะ · Submission').n,1);
 assert.equal(metric(a,'สัดส่วนชัยชนะ · ชนะคะแนน').n,1);
 assert.equal(metric(a,'ระยะเอื้อมได้เปรียบ').value,-2);
});
test('the paired ATP supplement matches the archive and conserves break and service totals',()=>{
 assert.ok(Object.keys(db.tennis).length>1000);
 for(const [id,[date,a,b,score]]of Object.entries(db.tennis)){
  const pick=flip=>K.supplement('tennis',match('tennis',score,{id,date,a,b,provider:'dissfya · ATP'},flip),db);
  const w=pick(false),l=pick(true);
  assert.equal(w.returnGames,l.serviceGames);
  assert.equal(w.breaks,l.serviceGames-l.holds);
  assert.equal(w.servicePoints,l.returnPoints);
  assert.equal(w.firstServeWon+w.secondServeWon,l.returnPoints-l.returnWon);
 }
});
test('national timeline checks exact names and reverses sides',()=>{
 assert.ok(Object.keys(db.football).length>10000);
 const [id,[a,b,x,y]]=Object.entries(db.football).find(([,r])=>r[2].length&&r[3].length);
 const e=match('football',[x.length,y.length],{id,a,b,provider:'martj42 · ทีมชาติชาย'},true);
 assert.equal(K.supplement('football',e,db).goalsFor,y.join('|'));
 e.r.a='not the team';assert.deepEqual(K.supplement('football',e,db),{});
});
test('first goal overrides conflicting event timing without merging incompatible observations',()=>{
 const e=match('football',[1,1],{provider:'martj42 · men'});
 const a=K.analyze('football',[e],()=>({firstGoal:'OPP'}),{football:{1:['A','B',[7],[31]]}});
 assert.equal(a.issues,1);
 assert.equal(metric(a,'เสียประตูก่อน').value,100);
 assert.equal(metric(a,'นาที 1–15 · ยิงได้').count,0);
});
