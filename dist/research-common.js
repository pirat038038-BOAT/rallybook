(function(root){
'use strict';
const P=root.ResearchPlayer,K=root.ResearchCommonCore;
const dayKeys=['coFromA','coToA','coFromB','coToB'];
const keys=['coMode','coId','coA','coB',...dayKeys,'coGap','coWeight','coRival','coType'];
const add=(p,t,text,cls)=>{
 const n=document.createElement(t);if(text!=null)n.textContent=text;
 if(cls)n.className=cls;p.append(n);return n;
};
const field=(p,label,key,tag='select')=>{
 const box=add(p,'label',label),x=add(box,tag);
 x.id=key;box.style.flex='1 1 155px';return x;
};
const options=(s,list,value)=>{
 s.replaceChildren(...list.map(([v,k])=>new Option(k,v)));
 if(list.some(([v])=>v===value))s.value=value;
};
const number=n=>Number.isFinite(n)?n.toLocaleString('en-US'):'—';
const dec=n=>Number.isFinite(n)?n.toFixed(2):'—';
const pct=n=>Number.isFinite(n)?n.toFixed(1)+'%':'—';
const score=s=>s?s.join('–'):'—';
const result=x=>({w:'ชนะ',d:'เสมอ',l:'แพ้'})[x]||'—';
const delta=([a,b])=>a.win==null||b.win==null?null:a.win-b.win;
const deltaName=x=>x==null?'ฐานไม่ครบสองฝั่ง':'อัตราชนะ A ลบ B '+(x>0?'+':'')+x.toFixed(1)+' จุดเปอร์เซ็นต์';
const action=(p,label,fn)=>{
 const x=add(p,'button',label,'ghost');x.type='button';x.onclick=fn;return x;
};
function card(p,title,rows,raw){
 const section=add(p,'div');section.style.cssText='display:grid;gap:7px;min-width:0;margin:15px 0';
 const row=add(section,'div',null,'row');
 add(row,'strong',title);add(row,'span',deltaName(delta(rows)),'hint');
 const grid=add(section,'div');grid.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));gap:8px';
 rows.forEach((s,i)=>{
  const box=add(grid,'div');
  box.style.cssText='background:#f0f7f4;border-radius:10px;padding:12px;min-width:0;overflow-wrap:anywhere';
  const side=add(box,'div',null,'row');
  add(side,'b',p.coSide[i]);
  add(side,'strong',pct(s.win)).style.cssText='font-size:21px;color:var(--teal)';
  if(!s.n){add(box,'small','ไม่มีนัดตรงเงื่อนไข');return}
  const t=raw?raw[i]:s;
  const track=add(box,'span',null,'track');
  const mark=add(track,'i');mark.style.width=s.win+'%';if(i)mark.style.background='#486f9a';
  add(box,'div',(raw?'คู่แข่ง '+number(s.n)+' ราย · ':'')+number(t.n)+' นัด').style.marginTop='6px';
  add(box,'div','ชนะ '+number(t.w)+' · เสมอ '+number(t.d)+' · แพ้ '+number(t.l));
  add(box,'small',(raw?'ถ่วงเท่ากัน':'สัดส่วน')+' '+[s.win,s.draw,s.loss].map(pct).join(' / '));
  add(box,'div','เฉลี่ยได้ '+dec(s.avg)+' · เสีย '+dec(s.conceded));
  add(box,'small',raw?'ฐานคะแนน '+s.scored+' รายจาก '+s.n+' ราย':'มีคะแนน '+number(t.points)+' จาก '+number(t.n)+' นัด');
 });
}
function render(host,c){
 host.replaceChildren();
 const {person,sport,bank,q}=c,o=c.options;
 const style='display:flex;align-items:end;flex-wrap:wrap;gap:9px;margin:10px 0';
 const group=p=>{const el=add(p,'div');el.style.cssText=style;return el};
 const container=add(host,'div');container.style.cssText='min-width:0;overflow-wrap:anywhere';
 const words=P.teams.includes(sport)?'ทีม':'ผู้เล่น';
 const roleSet=new Set(person.rows.map(r=>{
  if(r.home!=='a'&&r.home!=='b')return r.home;
  return (r.ak===person.id)===(r.home==='a')?'home':'away';
 }));
 const venues=['home','away','neutral'].filter(k=>roleSet.has(k));
 const courts=['HARD','CLAY','GRASS','CARPET'].filter(k=>person.rows.some(r=>r.surface===k));
 const modes=[];
 if(venues.length>=2)modes.push(['venue','เทียบสนามเหย้า เยือน หรือกลาง']);
 if(courts.length>=2)modes.push(['surface','เทียบพื้นคอร์ต']);
 if(sport==='chess')modes.push(['color','หมากขาวกับหมากดำ']);
 modes.push(['dates','เทียบสองช่วงวันที่']);
 const first=K.opener(sport);
 if(first&&(!q.period||q.period==='ft')&&person.rows.some(r=>r.periods?.length))modes.push(['start','เมื่อนำหรือตามหลัง'+first[1]]);
 if(bank.players.size>1)modes.push(['profiles','เทียบสอง'+words+' ในแหล่งเดียวกัน']);
 const rackets=['tennis','tabletennis','badminton'].includes(sport);
 const types=rackets&&!q.discipline?[...new Set(person.rows.map(r=>r.discipline||'unknown'))]
  .sort((a,b)=>Number(b==='singles')-Number(a==='singles')):[];
 const form=group(container);
 const mode=field(form,'เปรียบเทียบ','coMode');
 options(mode,modes,o.coMode);
 const type=types.length?field(form,'ประเภทการแข่งขัน','coType'):null;
 if(type)options(type,types.map(t=>[t,P.label(t)]),o.coType);
 function fresh(){
  for(const k of ['coA','coB','coId','coRival',...dayKeys])delete o[k];
 }
 const config=add(container,'div');
 const settings=group(container);
 const weight=field(settings,'วิธีนับต่อคู่แข่ง','coWeight');
 options(weight,[['latest','ล่าสุดฝั่งละ 1 นัด'],['equal','ทุกนัด ให้น้ำหนักคู่แข่งเท่ากัน']],o.coWeight);
 const days=field(settings,'ระยะห่างของนัดล่าสุด','coGap');
 options(days,['0','365','180','90','30','14','7'].map(d=>[d,d==='0'?'ไม่จำกัด':d+' วันหรือน้อยกว่า']),o.coGap);
 const output=add(container,'div');
 const status=add(container,'div',null,'hint');status.setAttribute('role','status');
 let a,peer,sideA,sideB,bounds;
 function study(p){
  const query={...q,last:''};
  if(type)query.discipline=type.value==='unknown'?'~':type.value;
  return (c.recompute?c.recompute(p,query):P.study(p,sport,query)).all;
 }
 function build(){
  config.replaceChildren();peer=null;sideA=null;sideB=null;bounds=null;
  a=study(person);
  const kind=mode.value;
  if(kind==='venue'||kind==='surface'||kind==='color'){
   const list=kind==='surface'?courts:kind==='venue'?venues:['white','black'];
   const choices=list.map(k=>[k,P.label(k)]);
   const line=group(config);
   sideA=field(line,'A','coA');options(sideA,choices,o.coA);
   sideB=field(line,'B','coB');options(sideB,choices,o.coB||list[1]);
   for(const input of [sideA,sideB])input.onchange=()=>{
    const next=input===sideA?sideB:sideA;
    if(next.value===input.value)next.value=list.find(x=>x!==input.value);
    change();
   };
   if((kind==='surface'&&q.surface)||(kind!=='surface'&&q.role))
    add(config,'p','ตัวกรองหลักจำกัดสนามหรือฝั่งอยู่ หากฐานไม่ครบ ให้ล้างตัวกรองนั้นในโปรไฟล์','hint');
  }
  if(kind==='dates'){
   const b=K.dates(a)||[];
   if(!b.length)add(config,'p','พบผลต่างวันที่ตรงเงื่อนไขไม่ถึง 2 วัน ลองขยายช่วงหลักหรือเลือกเทียบสองโปรไฟล์','hint');
   const names=['A เริ่ม','A ถึง','B เริ่ม','B ถึง'];
   const pairs=[group(config),group(config)];
   bounds=dayKeys.map((k,j)=>{
    const x=field(pairs[j>>1],names[j],k,'input');
    x.type='date';x.value=o[k]??b[j]??'';x.onchange=change;return x;
   });
   add(config,'p','ทั้งสองช่วงอยู่ภายในตัวกรองหลัก เลือกวันเริ่มและวันสุดท้ายแบบรวมวันต้นและปลาย','hint');
  }
  if(kind==='profiles'){
   const line=group(config),term=field(line,'ค้นหา'+words+' B ใน '+bank.name,'coSearch','input');
   term.type='search';term.autocomplete='off';term.placeholder='พิมพ์ชื่อเพื่อค้นหา';
   const select=field(line,'B · เลือกจากรายการ','coId');
   const help=add(config,'p',null,'hint');
   const optionsFor=()=>{
    const query=P.canonical(term.value);
    const list=[];let more=false;
    for(const p of bank.list){
     if(p.id===person.id||query&&!P.textMatch(p,query))continue;
     if(list.length>=60){more=true;break}
     list.push(p);
    }
    const ids=[...list];
    if(peer&&!ids.includes(peer))ids.unshift(peer);
    const name=p=>p.name+' · '+P.label(p.rows[0].gender)+' · '+P.label(p.rows[0].discipline)+' · '+number(p.rows.length)+' นัด';
    options(select,[['','เลือก'+words+' B'],...ids.map(p=>[p.id,(p===peer?'✓ ':'')+name(p)])],peer?.id||'');
    help.textContent=(!list.length?'ไม่พบชื่อที่ค้นหา · ':more?'แสดง 60 รายแรก · ':'')+'จำนวนในตัวเลือกเป็นยอดก่อนกรอง · การค้นหาจะไม่เปลี่ยนชุด B จนกว่าจะเลือกชื่อ';
   };
   peer=bank.players.get(o.coId);
   if(peer===person)peer=null;
   term.oninput=optionsFor;
   select.onchange=()=>{peer=bank.players.get(select.value);optionsFor();change()};
   optionsFor();
  }
 }
 function remember(){
  for(const k of keys)delete o[k];
  o.coMode=mode.value;o.coWeight=weight.value;
  if(type)o.coType=type.value;
  if(sideA){o.coA=sideA.value;o.coB=sideB.value}
  if(peer)o.coId=peer.id;
  if(bounds)bounds.forEach((input,i)=>{o[dayKeys[i]]=input.value});
  if(weight.value==='latest')o.coGap=days.value;
 }
 function change(){
  remember();draw();c.sync();
 }
 mode.onchange=()=>{fresh();build();change()};
 if(type)type.onchange=()=>{fresh();build();change()};
 weight.onchange=days.onchange=change;
 function draw(){
  delete c.report.common;
  days.closest('label').hidden=weight.value==='equal';
  output.replaceChildren();status.textContent='';
  if(mode.value==='profiles'&&!peer){
   status.textContent='กรุณาเลือก'+words+' B ที่มีรหัสต่างจาก A ในแหล่งเดียวกัน';
   return;
  }
  const opts={mode:mode.value,sport,actor:person.id,peer:peer?.id,left:sideA?.value,right:sideB?.value,
   bounds:bounds?.map(x=>x.value),last:q.last,weight:weight.value,days:weight.value==='latest'?days.value:'0'};
  let split;
  try{split=K.split(a,opts,peer?study(peer):[])}catch(e){status.textContent=e.message;return}
  const x=K.compare(...split.rows,opts);
  const labels=peer?[person.name,peer.name]:sideA?[P.label(opts.left),P.label(opts.right)]:bounds?
   [opts.bounds.slice(0,2).join(' ถึง '),opts.bounds.slice(2).join(' ถึง ')]:['นำหลัง'+first[1],'ตามหลัง'+first[1]];
  output.coSide=labels.map((v,i)=>(i?'B · ':'A · ')+v);
  const scope=[person.name,c.period,c.unit,q.last?'ย้อนหลังสูงสุด '+q.last+' นัดต่อฝั่ง':'ทุกนัดที่ตรงตัวกรอง',type?P.label(type.value):null].filter(Boolean);
  add(output,'p',scope.join(' · '),'hint');
  const detail='ก่อนจำกัดจำนวน A '+number(split.available[0])+' นัด · B '+number(split.available[1])+' นัด';
  add(output,'p',detail+(split.ignored?' · นอกสองกลุ่มหรือขาดข้อมูล '+number(split.ignored)+' นัด':''),'hint');
  card(output,'ภาพรวมตามเงื่อนไข',x.full);
  if(peer){
   add(output,'p','พบกันเองในตัวอย่าง A '+x.duels[0].length+' นัด · B '+x.duels[1].length+' นัด · รวมในภาพรวมแต่ไม่นับเป็นคู่แข่งร่วม จำนวนอาจต่างกันตามตัวกรอง','hint');
  }
  add(output,'div',null,'rule');
  add(output,'p','จับคู่รหัสคู่แข่งและประเภทการแข่งขันตรงกัน '+x.overlap+' ราย · ห่างเกินเกณฑ์ '+x.tooFar+' · ลำดับเวลาไม่ชัด '+x.ambiguous,'hint');
  if(x.paired.length){
   card(output,'คู่แข่งชุดเดียวกัน '+x.paired.length+' ราย',x.shared,x.balanced?x.raw:null);
   add(output,'p',x.balanced?'จำนวนจริงนับทุกนัด อัตราชนะ เสมอ แพ้ และคะแนนเฉลี่ยคำนวณแยกตามคู่แข่งก่อนเฉลี่ยเท่ากันทุกคน เฉพาะรายที่มีคะแนนใช้คำนวณค่าเฉลี่ยคะแนน':
    'เลือกครั้งล่าสุดฝั่งละนัดต่อคู่แข่งก่อนตรวจระยะห่าง ไม่สลับไปใช้นัดเก่าแทน','hint');
   add(output,'p',(x.paired.length<10?'ตัวอย่างน้อย · ':'')+'วันแข่งและรายการอาจต่างกัน ตัวเลขนี้ไม่ได้บอกโอกาสชนะในนัดถัดไป','hint');
  }else{
   add(output,'p','ไม่มีคู่แข่งร่วมที่ผ่านเงื่อนไข ลองเพิ่มจำนวนย้อนหลัง ขยายช่วงเวลา หรือเปลี่ยนตัวเลือกที่ใช้เปรียบเทียบ','hint');
  }
  evidence(x,labels,split,opts);
 }

 function evidence(x,labels,split,opts){
  const cohorts=x.balanced?'เฉลี่ยต่อคู่แข่ง':'ล่าสุดต่อคู่แข่ง';
  const records=[];
  const matched=new Map();
  const groups=x.paired.map((g,i)=>{
   g.items.forEach((arr,j)=>arr.forEach(e=>matched.set(e,{no:i+1,days:g.days})));
   return {opponent:g.id,name:g.name,discipline:g.discipline,days:g.days,a:g.stats[0],b:g.stats[1]};
  });
  for(const [side,arr]of split.rows.entries())for(const e of arr){
   const actor=side&&peer?peer:person;
   const pair=matched.get(e);
   const direct=peer&&e.otherId===(side?person.id:peer.id);
   const opening=opts.mode==='start'?P.orient(e.r,actor.id,sport,first[0]):null;
   records.push({side:side?'B':'A',label:labels[side],actor:actor.name,actorId:actor.id,pair:pair?.no||null,gap:pair?.days??null,
    cohort:pair?'คู่แข่งร่วม':direct?'พบกันเอง':'ภาพรวมเท่านั้น',opponent:e.other,opponentId:e.otherId,date:e.r.date,time:e.r.time,
    id:e.r.id,discipline:e.r.discipline,league:e.r.league,round:e.r.round,surface:e.r.surface,role:e.role,outcome:e.result,
    score:e.measure,first:opening?.sc||null,price:e.quote?.price??null});
  }
  const report={schema:1,mode:opts.mode,actor:person.id,peer:peer?.id||null,labels,weight:opts.weight,gapDays:x.limit||null,
   scope:type?.value||q.discipline||null,bounds:opts.bounds||null,last:opts.last||null,available:split.available,
   ignored:split.ignored,all:x.full,
   overallDelta:delta(x.full),pairedUnweighted:x.raw,perOpponent:x.equal,pairedDelta:delta(x.shared),
   h2h:x.duels.map(v=>v.length),groups,excluded:x.excluded,records};
  c.report.common=report;
  const controls=group(output);
  action(controls,'CSV ผลเปรียบเทียบ',()=>{
   const headers=['วิธีนับ','ชุด','ตัวเลือก','รหัสเจ้าของผลงาน','จำนวนคู่แข่งร่วม','นัด','ชนะ','เสมอ','แพ้','ชนะ (%)','เสมอ (%)','แพ้ (%)','นัดมีคะแนน','เฉลี่ยได้','เฉลี่ยเสีย','ผลต่างอัตราชนะ A ลบ B (จุดเปอร์เซ็นต์)','จำกัดวันห่าง','ก่อนจำกัดจำนวน','นอกสองกลุ่ม'];
   const rows=[];
   for(const [method,t]of [['ภาพรวม',x.full],[cohorts,x.shared]]){
    t.forEach((s,i)=>{
     const n=t===x.full?s:x.raw[i];
     rows.push([method,i?'B':'A',labels[i],i&&peer?peer.id:person.id,t===x.full?'':groups.length,n.n,n.w,n.d,n.l,s.win,s.draw,s.loss,n.points,s.avg,s.conceded,delta(t),x.limit||'',split.available[i],split.ignored]);
    });
   }
   c.csv('common-summary',headers,rows);
  });
  action(controls,'CSV หลักฐานรายนัด',()=>{
   c.csv('common-matches',['วิธีนับ','ชุด','ตัวเลือก','ชื่อผู้แข่งขัน','รหัสผู้แข่งขัน','กลุ่ม','คู่ที่','ห่างกัน (วัน)','คู่แข่ง','รหัสคู่แข่ง','วันที่','เวลา','รหัสนัด','ประเภทแข่งขัน','รายการ','รอบ','พื้นสนาม','ฝั่ง','ผล','ได้','เสีย','คะแนนช่วงแรก','ราคา'],
    records.map(r=>[cohorts,r.side,r.label,r.actor,r.actorId,r.cohort,r.pair,r.gap,r.opponent,r.opponentId,r.date,r.time,r.id,r.discipline,r.league,r.round,r.surface,r.role,result(r.outcome),r.score?.[0],r.score?.[1],r.first?.join('–'),r.price]));
  }).disabled=!records.length;
  if(x.excluded.length){
   const more=add(output,'details');
   add(more,'summary','ดูคู่ที่เว้นจากการจับคู่ '+x.excluded.length+' ราย');
   add(more,'div').id='coSkipped';
   c.table('coSkipped',['คู่แข่ง','เหตุผล','ห่าง (วัน)'],x.excluded,g=>[g.name,g.reason,g.days],8);
  }
  const form=group(output);
  const select=field(form,'ตรวจหลักฐานแยกคู่แข่ง','coRival');
  const choices=[];
  if(groups.length)choices.push(['shared','คู่แข่งร่วมทั้งหมด']);
  choices.push(['all','ทุกนัดของ A และ B']);
  if(peer)choices.push(['duel','พบกันเอง · แยกตามผู้แข่งขันในตัวอย่าง']);
  groups.forEach((g,i)=>{
   const line=g.days!=null?'ห่าง '+g.days+' วัน':'A '+g.a.n+' นัด · B '+g.b.n+' นัด';
   choices.push([x.paired[i].key,(i+1)+'. '+g.name+' · '+P.label(g.discipline)+' · '+line]);
  });
  options(select,choices,o.coRival);
  const summary=add(output,'div',null,'hint'),table=add(output,'div');
  table.id='coProof';
  function refresh(){
   const v=select.value;
   const position=x.paired.findIndex(g=>g.key===v);
   const list=records.filter(r=>v==='all'||(v==='shared'&&r.pair)||(v==='duel'&&r.cohort==='พบกันเอง')||(position>=0&&r.pair===position+1));
   list.sort((a,b)=>(a.pair??Infinity)-(b.pair??Infinity)||b.date.localeCompare(a.date)||a.side.localeCompare(b.side));
   const info=[];
   if(position>=0){
    const g=x.paired[position];
    info.push(g.name,...g.stats.map((s,i)=>(i?'B':'A')+' ชนะ '+s.w+'/'+s.n+' ('+pct(s.win)+')'));
   }
   if(v==='duel')info.push('นัดเดียวอาจอยู่ทั้งสองฝั่ง');
   summary.textContent=[...info,'หลักฐาน '+number(list.length)+' แถว · คะแนนเรียงจากมุมของผู้แข่งขันในชุด'].join(' · ');
   c.table('coProof',['คู่แข่ง','ชุด','วันที่','ผล','คะแนน',...(opts.mode==='start'?['ช่วงแรก']:[]),'รายการ','พื้นสนาม / ฝั่ง','ห่าง (วัน)','รหัสนัด'],list,
    r=>[(r.pair?r.pair+'. ':'')+r.opponent,r.side,r.date,result(r.outcome),score(r.score),...(opts.mode==='start'?[score(r.first)]:[]),r.league,P.label(r.surface||r.role),r.gap,r.id],10);
  }
  select.onchange=()=>{o.coRival=select.value;refresh();c.sync()};
  refresh();
 }
 build();draw();
}
root.ResearchCommon={render};
})(globalThis);
