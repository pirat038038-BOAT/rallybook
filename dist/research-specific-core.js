// Profile facts are always from the selected side. Compile only confirmed observations.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const P=node?require('./research-player-core'):root.ResearchPlayer;
const S=node?require('./research-situations'):root.ResearchSituations;
const own=(o,k)=>Object.hasOwn(o,k),num=Number.isFinite;
const serviceKeys=['aces','doubleFaults','servicePoints','firstServeIn','firstServeWon','secondServeWon','serviceGames','holds','breakPointsFaced','breakPointsSaved','returnPoints','returnWon','returnGames','breaks','breakPoints'];
const court={aces:'เอซ',doubleFaults:'ดับเบิลฟอลต์',servicePoints:'แต้มเสิร์ฟทั้งหมด',firstServeIn:'เสิร์ฟแรกลง',
 firstServeWon:'แต้มชนะจากเสิร์ฟแรก',secondServeWon:'แต้มชนะจากเสิร์ฟสอง',serviceGames:'เกมเสิร์ฟทั้งหมด',holds:'รักษาเกมเสิร์ฟได้',
 breakPointsFaced:'เบรกพอยต์ที่เผชิญ',breakPointsSaved:'เบรกพอยต์ที่ป้องกัน',returnPoints:'แต้มรับเสิร์ฟทั้งหมด',returnWon:'แต้มรับเสิร์ฟที่ชนะ',
 returnGames:'เกมรับทั้งหมด',breaks:'เกมที่เบรกได้',breakPoints:'เบรกพอยต์ที่ได้',breaksConverted:'เปลี่ยนเบรกพอยต์เป็นเกมสำเร็จ'};
const serve={serveWon:'แต้มชนะขณะเสิร์ฟ',serveTotal:'แต้มเสิร์ฟทั้งหมด',receiveWon:'แต้มชนะขณะรับ',receiveTotal:'แต้มรับทั้งหมด'};
const fight={knockdownsFor:'จำนวนการทำให้คู่ชกโดนนับ',knockdownsAgainst:'จำนวนครั้งที่โดนนับ',
 roundsWon:'ยกชนะคะแนน',roundsScored:'ยกที่มีผลคะแนน',firstDown:'โดนนับก่อน (SELF/OPP/NONE)',stance:'การยืนมวย',oppStance:'การยืนมวยคู่ชก',weapon:'อาวุธหลัก'};
const schema={
 football:{firstGoal:'ฝ่ายที่ยิงลูกแรก (SELF/OPP/NONE)',goalsFor:'นาทีที่ยิงได้ 1–90 คั่นด้วย | หรือ - เมื่อไม่มี',goalsAgainst:'นาทีที่เสีย 1–90 คั่นด้วย | หรือ - เมื่อไม่มี',
 xG:'xG ของทีม',xGA:'xG ของคู่แข่ง',xgSource:'ชื่อโมเดล xG',shots:'ยิงทั้งหมด',onTarget:'ยิงตรงกรอบเฉลี่ยต่อนัด'},
 tennis:court,
 badminton:{...serve,lateWon:'แต้มที่ชนะตั้งแต่ 18–18',latePoints:'แต้มที่เล่นตั้งแต่ 18–18'},
 tabletennis:{...serve,deuceWon:'แต้มที่ชนะตั้งแต่ 10–10',deucePoints:'แต้มที่เล่นตั้งแต่ 10–10'},
 snooker:{centuries:'จำนวนเบรก 100+',fifties:'จำนวนเบรก 50+ รวม 100+',longestBreak:'เบรกสูงสุด',closingWins:'เฟรมที่ปิดได้สำเร็จ',closingChances:'เฟรมที่ฝ่ายนี้ทำเบรก 50+ ก่อน',decider:'มีเฟรมตัดสิน (0/1)'},
 chess:{opening:'ชื่อการเปิดเกม',clock:'รูปแบบเวลา เช่น Rapid',moves:'จำนวนตาเดิน'},
 mma:{takedowns:'เทกดาวน์สำเร็จ',attempts:'พยายามเทกดาวน์',controlSeconds:'เวลาคุมเกม วินาที',fightSeconds:'เวลาต่อสู้ วินาที',strikes:'โจมตีสำคัญเข้าเป้า',strikeAttempts:'พยายามโจมตีสำคัญ',stance:'การยืนสู้',oppStance:'การยืนสู้คู่แข่ง'},
 boxing:fight,muaythai:fight,
 futsal:{flyGoals:'ประตูที่ทำได้เมื่อใช้ผู้รักษาประตูบิน',flyConceded:'ประตูที่เสียเมื่อใช้ผู้รักษาประตูบิน',flyMinutes:'นาทีที่ใช้ผู้รักษาประตูบิน'},
 basketball:{possessions:'จำนวนการครองบอล',oppPossessions:'การครองบอลคู่แข่ง'},
 volleyball:serve,beachvolleyball:{...serve,partner:'ชื่อคู่เล่น'},
 baseball:{earnedRuns:'รันที่เสียแบบ Earned',outs:'เอาต์ที่บันทึก (จำนวนเต็ม)'},
 hockey:{powerGoals:'ประตูตอนผู้เล่นมากกว่า',powerOpportunities:'โอกาสตอนผู้เล่นมากกว่า'},
 americanfootball:{redZoneTD:'ทัชดาวน์จากเรดโซน',redZoneTrips:'จำนวนชุดบุกที่เข้าเรดโซน'},
 handball:{suspensionGoals:'ประตูที่ทำได้ขณะถูกพักผู้เล่น',suspensionAgainst:'ประตูที่เสียขณะถูกพักผู้เล่น',suspensionMinutes:'นาทีที่ถูกพักผู้เล่น'},
 rugby:{entries22:'จำนวนครั้งที่เข้าเขต 22 เมตร',points22:'แต้มที่ทำได้จากการเข้าเขต 22 เมตร'},
 cricket:{deathRuns:'รันช่วงท้าย',deathBalls:'ลูกถูกกติกาช่วงท้าย',deathWickets:'เสียวิกเก็ตช่วงท้าย'}
};
const fields=s=>own(schema,s)?{...schema[s]}:{};
const texts=new Set(['weapon','stance','oppStance','xgSource','opening','clock','partner']);
const decimal=new Set(['xG','xGA','flyMinutes','suspensionMinutes','possessions','oppPossessions']);
const pairs=[['onTarget','shots'],['firstServeIn','servicePoints'],['firstServeWon','firstServeIn'],['doubleFaults','servicePoints'],
 ['aces','servicePoints'],['holds','serviceGames'],['breakPointsSaved','breakPointsFaced'],['returnWon','returnPoints'],['breaks','returnGames'],
 ['breaks','breakPoints'],['breaksConverted','breakPoints'],['serveWon','serveTotal'],['receiveWon','receiveTotal'],
 ['lateWon','latePoints'],['deuceWon','deucePoints'],['centuries','fifties'],['closingWins','closingChances'],['roundsWon','roundsScored'],
 ['takedowns','attempts'],['controlSeconds','fightSeconds'],['strikes','strikeAttempts'],['powerGoals','powerOpportunities'],['redZoneTD','redZoneTrips']];
function list(v){return v==='-'?[]:v.split('|').map(Number)}
function who(a,b){return !a.length&&!b.length?'NONE':!a.length?'OPP':!b.length?'SELF':a[0]===b[0]?null:a[0]<b[0]?'SELF':'OPP'}
function validate(s,obj,e){
 if(!own(schema,s)||!obj||typeof obj!=='object'||Array.isArray(obj))throw Error('ประเภทข้อมูลเฉพาะกีฬาไม่ถูกต้อง');
 const spec=schema[s],o={};
 const bad=k=>{throw Error('ตรวจ '+k+' · ค่าข้อมูลเฉพาะกีฬาขัดแย้งหรือผิดรูปแบบ')};
 for(const [k,raw]of Object.entries(obj)){
  if(!own(spec,k))bad(k);
  if(raw==null||raw==='')continue;
  if(!['number','string'].includes(typeof raw))bad(k);
  const v=String(raw).trim();if(!v)continue;
  if(texts.has(k)){
   if(v.length>120||/[\u0000-\u001f]/.test(v))bad(k);o[k]=v;
  }else if(k==='firstGoal'||k==='firstDown'){
   if(!['SELF','OPP','NONE'].includes(v.toUpperCase()))bad(k);
   o[k]=v.toUpperCase();
  }else if(k==='goalsFor'||k==='goalsAgainst'){
   if(v!=='-'&&!/^(?:[1-9]\d?)(?:\|[1-9]\d?){0,99}$/.test(v))bad(k);
   const mins=list(v);
   if(mins.some((x,i)=>x>90||i&&x<mins[i-1]))bad(k);
   o[k]=v;
  }else{
   if(!/^\d{1,7}(?:\.\d{1,6})?$/.test(v)||(!decimal.has(k)&&!Number.isInteger(+v))||+v>1e6||
    k==='decider'&&+v>1||k==='deathWickets'&&+v>10)bad(k);
   o[k]=+v;
  }
 }
 for(const [a,b]of pairs)if(num(o[a])&&num(o[b])&&o[a]>o[b])bad(a+' / '+b);
 if(num(o.servicePoints)&&num(o.firstServeIn)){
  if((o.doubleFaults||0)+(o.secondServeWon||0)>o.servicePoints-o.firstServeIn)bad('secondServeWon');
  if(o.aces>o.servicePoints-(o.doubleFaults||0))bad('aces');
 }
 if(num(o.breaks)&&num(o.breaksConverted)&&o.breaks!==o.breaksConverted)bad('breaksConverted');
 if(num(o.holds)&&num(o.serviceGames)&&num(o.breakPointsFaced)&&num(o.breakPointsSaved)&&o.serviceGames-o.holds!==o.breakPointsFaced-o.breakPointsSaved)bad('holds');
 if(o.goalsFor||o.goalsAgainst){
  if(!o.goalsFor||!o.goalsAgainst)bad('goalsFor / goalsAgainst');
  const a=list(o.goalsFor),b=list(o.goalsAgainst),first=who(a,b);
  if(first&&o.firstGoal&&o.firstGoal!==first)bad('firstGoal');
  if(e?.sc&&(e.sc[0]!==a.length||e.sc[1]!==b.length))bad('goalsFor / goalsAgainst');
 }
 if(e?.sc){
  const [a,b]=e.sc;
  if(o.firstGoal&&(o.firstGoal==='NONE'?a+b!==0:o.firstGoal==='SELF'?!a:!b))bad('firstGoal');
  if(o.earnedRuns>b||o.powerGoals>a||o.flyGoals>a||o.flyConceded>b||o.suspensionGoals>a||o.suspensionAgainst>b||o.points22>a)bad('score');
  if(s==='snooker'&&(o.closingChances>a+b||o.closingWins>a||o.decider===1&&Math.abs(a-b)!==1))bad('frames');
 }
 for(const [value,base]of [['flyGoals','flyMinutes'],['flyConceded','flyMinutes'],['suspensionGoals','suspensionMinutes'],['suspensionAgainst','suspensionMinutes'],['points22','entries22']]){
  if(o[value]>0&&o[base]===0)bad(base);
 }
 if(o.firstDown&&(o.firstDown==='SELF'&&o.knockdownsAgainst===0||o.firstDown==='OPP'&&o.knockdownsFor===0||o.firstDown==='NONE'&&(o.knockdownsFor>0||o.knockdownsAgainst>0)))bad('firstDown');
 return o;
}
function supplement(s,e,db){
 const r=e.r;
 if(!db||r.localArchive)return {};
 if(s==='football'&&r.provider.startsWith('martj42 · ')){
  const d=db.football?.[r.id];
  if(!d||r.a!==d[0]||r.b!==d[1])return {};
  const [a,b]=e.x.flip?[d[3],d[2]]:[d[2],d[3]];
  return validate(s,{goalsFor:a.join('|')||'-',goalsAgainst:b.join('|')||'-'},e);
 }
 if(s==='tennis'&&r.provider==='dissfya · ATP'){
  const d=db.tennis?.[r.id];
  if(!d||r.date!==d[0]||r.a!==d[1]||r.b!==d[2]||r.score?.join()!==d[3].join())return {};
  const stats=d[e.x.flip?5:4];
  if(stats.length!==serviceKeys.length)return {};
  return validate(s,Object.fromEntries(serviceKeys.map((k,i)=>[k,stats[i]])),e);
 }
 return {};
}
function finish(e){
 const v=String(e.r.method||'').split('·')[0].trim().toUpperCase();
 if(/^(?:KO|KNOCKOUT|TKO|TECHNICAL KNOCKOUT|KO\/TKO|TKO - DOCTOR'S STOPPAGE)$/.test(v))return 'KO/TKO';
 if(/^(?:SUB|SUBMISSION|TECHNICAL SUBMISSION)$/.test(v))return 'Submission';
 if(/^(?:UD|SD|MD|TD|PTS|DECISION|DECISION - (?:UNANIMOUS|SPLIT|MAJORITY)|(?:UNANIMOUS|SPLIT|MAJORITY|TECHNICAL) DECISION|WON ON POINTS(?:,.*)?)$/.test(v))return 'ชนะคะแนน';
 if(/^(?:DQ|DISQUALIFICATION|RTD|DRAW)$/.test(v))return 'อื่น ๆ';
 return null;
}
function side(e,key){
 const p=e.r.stats?.[key];
 return Array.isArray(p)&&p.length===2&&p.every(num)?e.x.flip?[p[1],p[0]]:p:null;
}
function prepared(s,items,getExtra,db){
 return items.map(item=>{
  const ft=P.orient(item.r,item.x.ak,s);
  if(!ft)return null;
  const extra=getExtra(item)||{};
  let verified={},issue='';
  try{verified=supplement(s,ft,db)}catch{issue='ข้อมูลเสริมไม่ตรงกับผลจบ'}
  const first=verified.goalsFor&&who(list(verified.goalsFor),list(verified.goalsAgainst));
  const conflict=(first&&extra.firstGoal&&first!==extra.firstGoal)||Object.keys(verified).some(k=>extra[k]!=null&&extra[k]!==verified[k]);
  if(conflict){verified={};issue='ใช้ค่าจากไฟล์แทนชุดเสริมที่ขัดแย้ง'}
  const x={...verified,...extra};
  if(s==='football'){
   if(x.goalsFor&&x.goalsAgainst){
    x.a=list(x.goalsFor);x.b=list(x.goalsAgainst);
    x.firstGoal=x.firstGoal||who(x.a,x.b);
   }else if(ft.sc&&ft.sc[0]*ft.sc[1]===0){
    x.firstGoal=x.firstGoal||(ft.sc[0]?'SELF':ft.sc[1]?'OPP':'NONE');
    if(!ft.sc[0]&&!ft.sc[1]){x.a=[];x.b=[]}
   }
  }
  return {e:ft,x,issue,supplemented:Object.keys(verified).length>0};
 }).filter(Boolean);
}
const sum=a=>a.reduce((v,n)=>v+n,0);
function analyze(s,items,getExtra=()=>null,db){
 const input=prepared(s,items,getExtra,db),metrics=[],groups=[];
 const ratio=(label,fn,scale=100,unit='%',note='')=>{
  const rows=[];
  let n=0,d=0;
  for(let i=0;i<input.length;i++){
   const {e,x}=input[i],v=fn(e,x);if(!v)continue;
   const [a,b]=v;
   if(!num(a)||!num(b)||b<=0||unit==='%'&&(a<0||a>b))continue;
   rows.push([i,a,b]);n+=a;d+=b;
  }
  metrics.push({label,n,d,count:rows.length,value:d?scale*n/d:null,unit,note,rows});
 };
 const rate=(label,fn,note)=>ratio(label,(e,x)=>{
  const y=fn(e,x);return typeof y==='boolean'?[+y,1]:null;
 },100,'%',note||'นับนัดเข้าเงื่อนไข');
 const avg=(label,key,unit='ต่อนัด',note='นัดที่มีข้อมูล')=>ratio(label,(e,x)=>[typeof key==='string'?x[key]:key(e,x),1],1,unit,note);
 const pair=(label,key,total,note=key+' / '+total)=>ratio(label,(e,x)=>[x[key],x[total]],100,'%',note);
 const winWhen=(label,fn)=>rate(label,(e,x)=>fn(e,x)?e.result==='w':null);
 const by=(label,fn)=>{
  const map=new Map();
  input.forEach(({e,x},i)=>{
   const k=fn(e,x);
   if(k==null||k===''||k==='unknown')return;
   if(!map.has(k))map.set(k,{title:P.label(String(k)),n:0,w:0,d:0,l:0,rows:[]});
   const v=map.get(k);v.n++;v[e.result]++;v.rows.push(i);
  });
  if(map.size)groups.push({label,bins:[...map.values()].sort((a,b)=>b.n-a.n||a.title.localeCompare(b.title))});
 };
 const perGame=(map,opp=false)=>{
  for(const [key,title] of Object.entries(map)){
   if(!input.some(({e})=>side(e,key)))continue;
   avg(title,e=>side(e,key)?.[0]);
   if(opp)avg(title+' · คู่แข่ง',e=>side(e,key)?.[1])
  }
 };
 const share=(label,k,total)=>ratio(label,e=>[side(e,k)?.[0],side(e,total)?.[0]]);
 if(s==='football'){
  perGame({Shots:'ยิง',Target:'ยิงตรงกรอบเฉลี่ยต่อนัด',Corners:'เตะมุม',Fouls:'ฟาวล์',Yellow:'ใบเหลือง',Red:'ใบแดง'},true);
  rate('ไม่เสียประตู',e=>e.sc&&e.sc[1]===0);
  rate('ทั้งสองทีมทำประตูได้ · BTTS',e=>e.sc&&Math.min(...e.sc)>0);
  rate('ยิงได้ก่อน',(_,x)=>x.firstGoal?x.firstGoal==='SELF':null,'รวม 0–0 และนัดที่ระบุฝ่ายยิงก่อนได้');
  rate('เสียประตูก่อน',(_,x)=>x.firstGoal?x.firstGoal==='OPP':null,'รวม 0–0 และนัดที่ระบุฝ่ายยิงก่อนได้');
  winWhen('ชนะหลังยิงได้ก่อน',(_,x)=>x.firstGoal==='SELF');
  winWhen('พลิกชนะหลังเสียประตูก่อน',(_,x)=>x.firstGoal==='OPP');
  by('ฝ่ายที่ยิงประตูแรก',(_,x)=>({SELF:'ทีมนี้',OPP:'คู่แข่ง',NONE:'ไม่มีประตู'})[x.firstGoal]);
  const models=new Set(input.filter(({x})=>num(x.xG)||num(x.xGA)).map(({x})=>x.xgSource||'ไม่ระบุโมเดล'));
  if(!models.size)models.add('ไม่ระบุโมเดล');
  for(const k of models){
   const same=x=>(x.xgSource||'ไม่ระบุโมเดล')===k;
   avg('xG · '+k,(_,x)=>same(x)?x.xG:null);
   avg('xGA · '+k,(_,x)=>same(x)?x.xGA:null);
   avg('ผลต่าง xG · '+k,(_,x)=>same(x)&&num(x.xG)&&num(x.xGA)?x.xG-x.xGA:null);
  }
  pair('ยิงตรงกรอบ','onTarget','shots');
  for(let i=0;i<90;i+=15)for(const [key,name]of [['a','ยิงได้'],['b','เสีย']]){
   avg('นาที '+(i+1)+'–'+(i+15)+' · '+name,(_,x)=>x[key]?.filter(n=>n>i&&n<=i+15).length,'ประตู/นัด','นัดที่มีนาทีครบ รวม 0–0');
  }
 }
 if(['tennis','tabletennis','badminton','volleyball','beachvolleyball'].includes(s)){
  const unit=['tabletennis','badminton'].includes(s)?'เกม':'เซต';
  const comeback=S.rules(s).find(v=>v.id.endsWith('-comeback'));
  // Sequence validation is delegated to an existing ordered match rule.
  const ordered=S.rules(s).find(v=>v.id.endsWith('-hold-lead'));
  for(const row of input){
   const e=row.e;
   const p=e.r.periods||[];
   if(!e.sc||!p.length||p.length!==e.sc[0]+e.sc[1])continue;
   const q=p.map(z=>e.x.flip?[z[1],z[0]]:z);
   if(q.some(([a,b])=>a===b)||q.filter(([a,b])=>a>b).length!==e.sc[0]||(q.at(-1)[0]>q.at(-1)[1])!==(e.result==='w'))continue;
   if(ordered&&comeback&&ordered.evaluate(e)===null&&comeback.evaluate(e)===null)continue;
   row.x.games=q;
  }
  const decided=(e,x)=>x.games&&Math.abs(e.sc[0]-e.sc[1])===1&&Math.min(...e.sc)>0;
  winWhen('ชนะหลังได้'+unit+'แรก',(_,x)=>x.games&&x.games[0][0]>x.games[0][1]);
  winWhen('พลิกชนะหลังเสีย'+unit+'แรก',(_,x)=>x.games&&x.games[0][0]<x.games[0][1]);
  winWhen('ชนะ'+unit+'ตัดสิน',decided);
  ratio('ชนะราย'+unit,(e,x)=>x.games?[e.sc[0],x.games.length]:null,100,'%','นับทุก'+unit+'ที่ทราบสกอร์ครบทั้งนัด');
  const tight=(label,fn)=>ratio(label,(_,x)=>{
   const rows=x.games?.filter(fn);
   return rows?[rows.filter(([a,b])=>a>b).length,rows.length]:null;
  },100,'%','นับทุก'+unit+'ที่เข้าเกณฑ์');
  if(s==='tennis'){
   tight('ชนะเซตที่จบ 7–6 หรือ 6–7',([a,b])=>Math.max(a,b)===7&&Math.min(a,b)===6);
   avg('เอซเฉลี่ย','aces');avg('ดับเบิลฟอลต์เฉลี่ย','doubleFaults');
   pair('เสิร์ฟแรกลง','firstServeIn','servicePoints');
   pair('แต้มชนะจากเสิร์ฟแรก','firstServeWon','firstServeIn');
   ratio('แต้มชนะจากเสิร์ฟสอง',(_,x)=>[x.secondServeWon,x.servicePoints-x.firstServeIn],100,'%','รวมดับเบิลฟอลต์ในฐานเสิร์ฟสอง');
   pair('รักษาเกมเสิร์ฟ · Hold','holds','serviceGames');
   pair('ป้องกันเบรกพอยต์','breakPointsSaved','breakPointsFaced');
   pair('ชนะแต้มรับเสิร์ฟ','returnWon','returnPoints');
   pair('เบรกเกมเสิร์ฟคู่แข่ง','breaks','returnGames');
   ratio('เปลี่ยนเบรกพอยต์เป็นเกม',(_,x)=>[x.breaksConverted??x.breaks,x.breakPoints]);
   by('พื้นคอร์ต',e=>e.r.surface);by('ในร่มหรือกลางแจ้ง',(_,x)=>x.indoor);
  }else{
   pair('ชนะแต้มเสิร์ฟ','serveWon','serveTotal');pair('ชนะแต้มรับ','receiveWon','receiveTotal');
   if(s==='badminton'){
    tight('ชนะเกมที่ถึง 20–20',p=>Math.min(...p)>=20);
    pair('ชนะรายแต้มตั้งแต่ 18–18','lateWon','latePoints');
   }else if(s==='tabletennis'){
    tight('ชนะเกมที่ถึง 10–10',p=>Math.min(...p)>=10);
    pair('ชนะรายแต้มช่วงดิวซ์','deuceWon','deucePoints');
   }else if(s==='beachvolleyball')by('คู่เล่น',(_,x)=>x.partner);
  }
 }
 if(s==='snooker'){
  ratio('สัดส่วนเฟรมที่ชนะ',e=>e.sc?[e.sc[0],sum(e.sc)]:null);
  avg('เบรก 100+ เฉลี่ย','centuries');avg('เบรก 50+ เฉลี่ย','fifties');avg('ค่าเฉลี่ยเบรกสูงสุด','longestBreak');
  pair('ปิดเฟรมเมื่อได้เบรก 50+ ก่อน','closingWins','closingChances');
  winWhen('ชนะเฟรมตัดสิน',(_,x)=>x.decider===1);
 }
 if(s==='chess'){
  avg('คะแนนหมากรุกเฉลี่ย',e=>e.result==='w'?1:e.result==='d'?.5:0);
  avg('จำนวนตาเดิน','moves');avg('Elo ตนเอง', (e,x)=>x.elo??side(e,'Elo')?.[0]);
  avg('Elo คู่แข่ง',(e,x)=>x.oppElo??side(e,'Elo')?.[1]);
  by('รูปแบบการเปิดเกม',(_,x)=>x.opening);by('เวลาคิด',(e,x)=>x.clock||e.r.method);
  by('สีหมาก',e=>e.role);
 }

 if(P.fights.includes(s)){
  const methods=s==='mma'?['KO/TKO','Submission','ชนะคะแนน']:['KO/TKO','ชนะคะแนน'];
  for(const k of methods)rate('สัดส่วนชัยชนะ · '+k,e=>e.result==='w'&&finish(e)?finish(e)===k:null,'จากไฟต์ชนะที่จำแนกวิธีตัดสินได้');
  avg('ยกที่จบไฟต์เฉลี่ย',e=>{
   const m=/^([1-9]\d?)(?:\s*\((\d{1,2}|\?)\))?(?:(?:,\s*|\s+)\d{1,2}:[0-5]\d)?$/.exec(String(e.r.round||'').trim());
   return !m||m[2]&&+m[2]<+m[1]?null:+m[1];
  },'ยก','เฉลี่ยเลขยก ไม่ใช่เวลาต่อสู้');
  avg('ระยะเอื้อมได้เปรียบ',(e,x)=>num(x.reachCm)&&num(x.oppReachCm)?x.reachCm-x.oppReachCm:null,'ซม.');
  by('การยืนสู้',(_,x)=>x.stance);by('การยืนของคู่แข่ง',(_,x)=>x.oppStance);by('เวที',(_,x)=>x.venue);
  by('รุ่นน้ำหนัก',e=>e.r.category);
  if(s==='mma'){
   pair('เทกดาวน์สำเร็จ','takedowns','attempts');
   pair('เวลาคุมเกม','controlSeconds','fightSeconds');pair('โจมตีสำคัญเข้าเป้า','strikes','strikeAttempts');
  }else{
   avg('ทำให้คู่ชกโดนนับ','knockdownsFor');avg('ฝ่ายตนโดนนับ','knockdownsAgainst');
   winWhen('พลิกชนะหลังโดนนับก่อน',(_,x)=>x.firstDown==='SELF');
   pair('ชนะยกที่มีคะแนน','roundsWon','roundsScored');
   by('อาวุธหลัก',(_,x)=>x.weapon);
  }
 }
 if(s==='basketball'){
  perGame({possessions:'ครองบอล',tov:'เสียการครองบอล'},true);
  share('ยิงลงจากการเล่น','fgm','fga');
  share('ยิงสามคะแนนลง','fg3_fgm','fg3_fga');
  ratio('เกมรุกต่อ 100 การครองบอล',(e,x)=>[e.sc?.[0],x.possessions],100,'แต้ม','ใช้แต้มและการครองบอลรวม');
  ratio('เกมรับต่อ 100 การครองบอลคู่แข่ง',(e,x)=>[e.sc?.[1],x.oppPossessions],100,'แต้ม','ใช้แต้มเสียและการครองบอลคู่แข่งรวม');
 }
 if(s==='futsal'){
  ratio('ประตูได้ขณะใช้ผู้รักษาประตูบิน',(_,x)=>[x.flyGoals,x.flyMinutes],10,'ต่อ 10 นาที');
  ratio('ประตูเสียขณะใช้ผู้รักษาประตูบิน',(_,x)=>[x.flyConceded,x.flyMinutes],10,'ต่อ 10 นาที');
 }
 if(s==='handball'){
  perGame({'2min penalties':'ถูกพัก 2 นาที','Yellow cards':'ใบเหลือง','Red cards':'ใบแดง'},true);
  ratio('ประตูได้ขณะถูกพักผู้เล่น',(_,x)=>[x.suspensionGoals,x.suspensionMinutes],2,'ต่อ 2 นาที');
  ratio('ประตูเสียขณะถูกพักผู้เล่น',(_,x)=>[x.suspensionAgainst,x.suspensionMinutes],2,'ต่อ 2 นาที');
 }
 if(s==='baseball'){
  perGame({hits:'ฮิต',homeRuns:'โฮมรัน',walks:'วอล์ก',strikeouts:'สไตรก์เอาต์'},true);
  ratio('ค่าเฉลี่ยการตี',e=>[side(e,'hits')?.[0],side(e,'atBats')?.[0]],1,'ฮิต/ครั้ง');
 }
 if(s==='hockey'){
  perGame({shotsOnGoal:'ยิงเข้ากรอบ',saves:'เซฟ',hits:'ปะทะ',blockedShots:'บล็อก',powerGoals:'ประตูเพาเวอร์เพลย์'},true);
  ratio('เซฟต่อการยิงตรงกรอบของคู่แข่ง',e=>[side(e,'saves')?.[0],side(e,'shotsOnGoal')?.[1]]);
 }
 if(s==='americanfootball'){
  perGame({passingYards:'ระยะขว้าง (หลา)',rushingYards:'ระยะวิ่ง (หลา)',passingTD:'ทัชดาวน์จากการขว้าง',rushingTD:'ทัชดาวน์จากการวิ่ง',interceptions:'ขว้างถูกตัด'},true);
  share('ขว้างสำเร็จ','completions','attempts');
 }
 if(s==='baseball')ratio('ERA · รันเสียแบบ Earned ต่อ 9 อินนิง',(_,x)=>[x.earnedRuns,x.outs],27,'รัน','ฐานนับเอาต์');
 if(s==='hockey')pair('ทำประตูเมื่อได้เปรียบผู้เล่น','powerGoals','powerOpportunities');
 if(s==='americanfootball')pair('ทัชดาวน์จากเรดโซน','redZoneTD','redZoneTrips');
 if(s==='rugby')perGame({'Tries':'ทรัย','Conversions':'เตะเปลี่ยน','Penalty goals':'ลูกโทษ','Drop goals':'ดรอปโกล',
  'Tackles':'แท็กเกิล','Missed tackles':'พลาดแท็กเกิล','Metres':'ระยะ (เมตร)','Passes':'ส่งบอล',
  'Yellow cards':'ใบเหลือง','Red cards':'ใบแดง','Scrums won':'ชนะสกรัม','Lineouts won':'ชนะไลน์เอาต์','Penalties conceded':'เสียลูกโทษ'},true);
 if(s==='rugby')for(const [key,label]of [['Possession (%)','ครองบอล'],['Possession H1 (%)','ครองบอลครึ่งแรก'],['Possession H2 (%)','ครองบอลครึ่งหลัง']]){
  if(input.some(({e})=>side(e,key)))for(const i of [0,1])avg(label+(i?' · คู่แข่ง':''),e=>side(e,key)?.[i],'%','เฉลี่ยเฉพาะนัดที่มีข้อมูล');
 }
 if(s==='rugby')ratio('แต้มจากการเข้าเขต 22 เมตร',(_,x)=>[x.points22,x.entries22],1,'แต้ม/ครั้ง');
 if(s==='cricket'){
  share('ลูกที่ไม่ได้รัน','dotBalls','legalBalls');
  ratio('รันต่อหกลูกในหกโอเวอร์แรก',e=>[side(e,'firstSixRuns')?.[0],side(e,'firstSixBalls')?.[0]],6,'รัน');
  ratio('รันต่อหกลูกช่วงท้าย',(_,x)=>[x.deathRuns,x.deathBalls],6,'รัน','จำนวนลูกถูกกติกา');
  avg('เสียวิกเก็ตช่วงท้าย','deathWickets');
  for(const [key,label]of [['Fours','สี่รัน'],['Sixes','หกรัน'],['Wickets lost','เสียวิกเก็ต']])avg('จำนวนครั้ง · '+label,e=>side(e,key)?.[0]);
 }
 if(!P.teams.includes(s)){
  by('มือถนัดของคู่แข่ง',(_,x)=>x.oppHand);by('สไตล์คู่แข่ง',(_,x)=>x.oppStyle);
  by('รอบ',e=>e.r.round);by('ระดับ',e=>e.r.level);
 }
 for(const rule of S.rules(s)){
  if(s==='football'&&['football-shutout','football-both-score'].includes(rule.id))continue;
  if(['tennis','badminton','tabletennis','volleyball','beachvolleyball'].includes(s)&&rule.id.endsWith('-comeback'))continue;
  rate(rule.title,e=>rule.evaluate(e),rule.basis);
 }
 const proof=input.map(({e,x,issue,supplemented})=>({id:e.r.id,date:e.r.date,opponent:e.other,league:e.r.league,score:e.sc,
  result:e.result,supplemented,issue,fields:Object.fromEntries(Object.entries(x).filter(([k])=>own(schema[s],k)))}));
 return {metrics,groups,proof,total:proof.length,supplemented:proof.filter(r=>r.supplemented).length,issues:proof.filter(r=>r.issue).length};
}
const api={analyze,fields,validate,supplement};
if(node)module.exports=api;else root.ResearchSpecificCore=api;
})(globalThis);
