/* Rallybook Sports RC: retrospective daily-batch Elo calibration, read-only. */
(function(root){
'use strict';
const KS=[16,24,32,48,64],SPORTS=['football','basketball','volleyball','badminton'];
const dayOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
function eligible(r,q){
 if(!r||r.status!=='completed'||r.sourceConflicts||r.periodScoreConflict||r.provider!==q.provider||!dayOk(r.date)||r.date>q.to||typeof r.id!=='string'||!r.id||typeof r.aKey!=='string'||typeof r.bKey!=='string'||!r.aKey||!r.bKey||r.aKey===r.bKey||typeof r.start!=='string'||!/(Z|[+-]\d\d:\d\d)$/.test(r.start)||!Number.isFinite(Date.parse(r.start)))return false;
 if(new Date(Date.parse(r.start)+7*3600000).toISOString().slice(0,10)!==r.date)return false;
 if(r.gender!==q.gender||(q.sport==='badminton'&&r.discipline!==q.discipline))return false;
 if(/retir|walk.?over|withdraw|abandon|cancel|forfeit|penalt|awarded/i.test(String(r.statusDetail||'')))return false;
 if(!Array.isArray(r.score)||r.score.length!==2||!r.score.every(v=>(typeof v==='number'||typeof v==='string'&&/^\d+$/.test(v))&&Number.isSafeInteger(Number(v))&&Number(v)>=0))return false;
 const [sa,sb]=r.score.map(Number);const w=sa>sb?1:sa<sb?2:'draw';
 return r.winner===w&&(w!=='draw'||q.sport==='football');
}
function options(doc,sport){
 if(!doc||doc.sport!==sport||!Array.isArray(doc.matches))throw Error('Invalid archive');
 const groups=new Map();
 for(const r of doc.matches){if(!r||typeof r.provider!=='string'||!r.provider||!['men','women','mixed'].includes(r.gender)||sport==='badminton'&&!['singles','doubles','teams'].includes(r.discipline))continue;
 const q={sport,provider:r.provider,gender:r.gender,discipline:sport==='badminton'?r.discipline:'',to:'9999-12-31'};
 if(!eligible(r,q))continue;const key=JSON.stringify([q.provider,q.gender,q.discipline]);const g=groups.get(key)||{...q,n:0,from:r.date,to:r.date};g.n++;if(r.date<g.from)g.from=r.date;if(r.date>g.to)g.to=r.date;groups.set(key,g)}
 return [...groups.values()].sort((a,b)=>b.n-a.n||a.provider.localeCompare(b.provider));
}
function prepare(doc,q){
 if(!SPORTS.includes(q.sport)||!doc||doc.sport!==q.sport||!Array.isArray(doc.matches)||!dayOk(q.from)||!dayOk(q.to)||!dayOk(q.split)||!(q.from<q.split&&q.split<=q.to)||!q.provider||!['men','women','mixed'].includes(q.gender)||q.sport==='badminton'&&!['singles','doubles','teams'].includes(q.discipline))throw Error('Invalid sport, scope or dates');
 if(doc.matches.length>100000)throw Error('Archive exceeds browser safety limit');
 const candidate=doc.matches.filter(r=>eligible(r,q)),ids=new Map(),pairs=new Map();
 for(const r of candidate){ids.set(r.id,(ids.get(r.id)||0)+1);const key=JSON.stringify([Date.parse(r.start),...[r.aKey,r.bKey].sort()]);pairs.set(key,(pairs.get(key)||0)+1)}
 const rows=candidate.filter(r=>ids.get(r.id)===1&&pairs.get(JSON.stringify([Date.parse(r.start),...[r.aKey,r.bKey].sort()]))===1).sort((a,b)=>a.date.localeCompare(b.date)||Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id));
 return {rows,excludedDuplicates:candidate.length-rows.length};
}
function replay(rows,q,k){
 const state=new Map(),names=new Map(),pending=new Map();let last='',trainN=0,testN=0,trainSum=0,testSum=0,trainNeutral=0,testNeutral=0;
 const get=id=>state.get(id)||{rating:1500,n:0};
 function flush(){for(const [id,p] of pending){const s=get(id);state.set(id,{rating:s.rating+p.delta,n:s.n+p.n})}pending.clear()}
 function add(id,delta){const p=pending.get(id)||{delta:0,n:0};p.delta+=delta;p.n++;pending.set(id,p)}
 for(const r of rows){if(r.date!==last){flush();last=r.date}const a=get(r.aKey),b=get(r.bKey),e=1/(1+10**Math.max(-15,Math.min(15,(b.rating-a.rating)/400))),y=r.winner===1?1:r.winner===2?0:.5;
 if(r.date>=q.from&&a.n>=5&&b.n>=5){const err=(e-y)**2,neutral=(.5-y)**2;if(r.date<q.split){trainN++;trainSum+=err;trainNeutral+=neutral}else{testN++;testSum+=err;testNeutral+=neutral}}
 add(r.aKey,k*(y-e));add(r.bKey,-k*(y-e));names.set(r.aKey,r.a||r.aKey);names.set(r.bKey,r.b||r.bKey)}
 flush();const leaders=[...state].filter(([,v])=>v.n>=5).map(([id,v])=>({id,name:names.get(id),elo:v.rating,matches:v.n})).sort((a,b)=>b.elo-a.elo||a.id.localeCompare(b.id));
 return {k,train:{n:trainN,mse:trainN?trainSum/trainN:null,neutral:trainN?trainNeutral/trainN:null},test:{n:testN,mse:testN?testSum/testN:null,neutral:testN?testNeutral/testN:null},leaders};
}
function evaluate(doc,q){
 const {rows,excludedDuplicates}=prepare(doc,q),runs=KS.map(k=>replay(rows,q,k)),base=runs.find(v=>v.k===32),selected=base.train.n>=10?[...runs].sort((a,b)=>a.train.mse-b.train.mse||Math.abs(a.k-32)-Math.abs(b.k-32)||a.k-b.k)[0]:null;
 return {count:rows.length,excludedDuplicates,train:runs.map(v=>({k:v.k,...v.train})),selected:selected?.k??null,holdoutN:base.test.n,holdout:selected&&base.test.n>=5?selected.test:null,baseline:base.test.n>=5?base.test:null,leaders:(selected||base).leaders.slice(0,100),leaderK:selected?.k??32};
}
const api={eligible,options,prepare,replay,evaluate};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookEloRC=api;
if(typeof document==='undefined'||!document.getElementById('rallybook-elo-rc-panel'))return;
const host=document.getElementById('rallybook-elo-rc-panel'),sport=new URLSearchParams(location.search).get('sport')||'football';
function el(tag,text,parent){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(parent)parent.append(n);return n}
host.replaceChildren();el('h2','Elo Rating & K-factor Calibration · RC',host);el('p','การจำลองย้อนหลังจากคลังที่มีอยู่ ไม่ใช่การทำนายความน่าจะเป็นชนะหรืออันดับทางการ ไม่ใช้ผลวันเดียวกันก่อนสิ้นวันไทย ไม่เรียก API ผู้ให้บริการเพิ่ม',host);
const status=el('p','เลือกขอบเขตข้อมูลหลังโหลด',host);status.setAttribute('role','status');const controls=el('div',undefined,host),out=el('div',undefined,host);controls.style.display='flex';controls.style.flexWrap='wrap';controls.style.gap='12px';
function field(title,type){const l=el('label',title+' ',controls),v=el(type==='select'?'select':'input',undefined,l);if(type!=='select')v.type=type;return v}
const scope=field('แหล่ง / ประเภท','select'),from=field('เริ่ม','date'),split=field('เริ่มช่วงทดสอบ','date'),to=field('สิ้นสุด','date'),button=el('button','คำนวณ',controls);button.disabled=true;
function table(headers,rows){const wrap=el('div',undefined,out);wrap.style.overflowX='auto';const t=el('table',undefined,wrap),h=el('tr',undefined,el('thead',undefined,t));headers.forEach(v=>el('th',v,h));const body=el('tbody',undefined,t);for(const row of rows){const tr=el('tr',undefined,body);row.forEach(v=>el('td',String(v??'—'),tr))}}
function graph(rows){const valid=rows.filter(r=>r.mse!==null);if(!valid.length)return;const wrap=el('div',undefined,out);wrap.style.overflowX='auto';const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('width','660');svg.setAttribute('height','220');svg.setAttribute('role','img');svg.setAttribute('aria-label','Training MSE by K-factor');wrap.append(svg);const max=Math.max(...valid.map(r=>r.mse),.000001);function node(tag,attrs,t){let n=document.createElementNS(svg.namespaceURI,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(t!==undefined)n.textContent=t;svg.append(n)}valid.forEach((r,i)=>{const x=30+i*125,h=140*r.mse/max,y=175-h;node('rect',{x,y,width:75,height:h,fill:'#246fa8'});node('text',{x:x+37.5,y:y-8,'text-anchor':'middle','font-size':'12',fill:'currentColor'},r.mse.toFixed(6));node('text',{x:x+37.5,y:197,'text-anchor':'middle','font-size':'12',fill:'currentColor'},'K='+r.k)})}
const fmt=v=>v===null||v===undefined?'—':v.toFixed(6);let groups=[],doc;
function choose(){const g=groups[Number(scope.value)];if(!g)return;from.value=g.from;to.value=g.to;const m=Math.floor((Date.parse(g.from)+Date.parse(g.to))/2);split.value=new Date(m).toISOString().slice(0,10);if(split.value===g.from)split.value=g.to;out.replaceChildren()}
scope.onchange=choose;button.onclick=()=>{try{const g=groups[Number(scope.value)],q={...g,from:from.value,to:to.value,split:split.value};const r=evaluate(doc,q);out.replaceChildren();el('p','ผลที่ใช้ '+r.count+' · ตัดข้อมูลซ้ำ/กำกวม '+r.excludedDuplicates+' · K ที่เลือก '+(r.selected??'ข้อมูลฝึกไม่พอ')+' · ตัวอย่างทดสอบ '+r.holdoutN,out);table(['K','จำนวนฝึก','MSE ฝึก','MSE อ้างอิง 0.5'],r.train.map(v=>[v.k,v.n,fmt(v.mse),fmt(v.neutral)]));graph(r.train);table(['ช่วงทดสอบ','จำนวน','MSE'],[['K ที่เลือก',r.holdoutN,fmt(r.holdout?.mse)],['K=32',r.holdoutN,fmt(r.baseline?.mse)]]);el('h3','อันดับ Elo ในขอบเขต ณ สิ้นวัน · K='+r.leaderK,out);table(['อันดับ','ทีม / ผู้เล่น','Elo','จำนวนผล'],r.leaders.map((v,i)=>[i+1,v.name,v.elo.toFixed(2),v.matches]));status.textContent='คำนวณแล้ว · ผลย้อนหลังอาจถูกแก้ไขภายหลัง ไม่ใช่คลังข้อมูล ณ เวลาแข่ง'}catch(e){out.replaceChildren();status.textContent=e.message}};
(async()=>{try{if(!SPORTS.includes(sport))throw Error('กีฬานี้ยังไม่มีตัวแปลงคลัง Elo');status.textContent='กำลังโหลดคลังผลเดิม…';doc=await root.RallybookHubCore.get('sports-detail/'+sport+'/history.json.gz');groups=options(doc,sport);groups.forEach((g,i)=>{const opt=el('option',g.provider+' / '+g.gender+(g.discipline?' / '+g.discipline:'')+' ('+g.n+')',scope);opt.value=String(i)});if(!groups.length)throw Error('ไม่มีผลยืนยันในขอบเขตที่รองรับ');choose();button.disabled=false;status.textContent='โหลดคลังแล้ว · '+(doc.generatedAt||'ไม่ทราบเวลาสร้างคลัง')}catch(e){status.textContent='โหลดไม่ได้: '+e.message}})();
})(typeof window==='undefined'?globalThis:window);
