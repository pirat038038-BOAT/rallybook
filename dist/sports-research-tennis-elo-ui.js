(()=>{'use strict';
const E=window.RallybookTennisElo,$=id=>document.getElementById('elo-'+id),el=(tag,text,parent)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(parent)parent.append(n);return n},fmt=v=>v===null||v===undefined?'—':Number(v).toFixed(4);
let days=[],epoch=0,ctrl=null,loaded='',result=null;
window.RallybookResearchTennisSample=()=>loaded===key()&&!$('calculate').disabled?{days:days.slice(),from:$('from').value,to:$('to').value}:null;
const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date()),date=offset=>new Date(Date.parse(today()+'T00:00:00Z')+offset*86400000).toISOString().slice(0,10);
$('from').value=date(-30);$('to').value=date(-1);$('split').value=date(-7);
const key=()=>[$('from').value,$('to').value].join('|');
function table(host,heads,rows){host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const r of rows){const tr=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),tr))}}
function clearOutput(){result=null;window.dispatchEvent(new Event('rallybook:elo-result-changed'));for(const id of ['metrics','training','leaders','chart'])$(id).replaceChildren();$('focus').replaceChildren()}
function reset(){epoch++;ctrl?.abort();days=[];loaded='';$('calculate').disabled=true;window.dispatchEvent(new Event('rallybook:tennis-sample-changed'));clearOutput();$('status').textContent='เลือกช่วงย้อนหลังสูงสุด 90 วัน ไม่รวมวันนี้ แล้วกดโหลด'}
async function load(){
 reset();const token=epoch,from=$('from').value,to=$('to').value,a=Date.parse(from+'T00:00:00Z'),b=Date.parse(to+'T00:00:00Z');
 if(!E.dateOk(from)||!E.dateOk(to)||a>b||b-a>=90*86400000||to>=today()){$('status').textContent='ช่วงวันที่ไม่ถูกต้อง (สูงสุด 90 วันย้อนหลัง ไม่รวมวันนี้)';return}
 const dates=[];for(let t=a;t<=b;t+=86400000)dates.push(new Date(t).toISOString().slice(0,10));
 ctrl=new AbortController();const active=ctrl,local=[],fail=[];let next=0;
 const timer=setTimeout(()=>active.abort(),180000);
 async function worker(){while(next<dates.length&&!active.signal.aborted){const d=dates[next++];try{const doc=await window.RallybookResearchArchiveReader('daily/dates/'+d+'.json.gz',active.signal);local.push(E.adapt(doc,d))}catch(e){fail.push(d)}if(epoch===token)$('status').textContent='ตรวจแล้ว '+(local.length+fail.length)+' / '+dates.length+' วัน'}}
 try{await Promise.all([worker(),worker()])}finally{clearTimeout(timer)}
 if(token!==epoch)return;
 days=local;loaded=key();$('calculate').disabled=local.length!==dates.length;window.dispatchEvent(new Event('rallybook:tennis-sample-changed'));
 const counts={};let n=0,ok=0;for(const d of local){n+=d.inputCount;ok+=d.rows.length;for(const [k,v] of Object.entries(d.rejected))counts[k]=(counts[k]||0)+v}
 $('status').textContent='โหลด '+local.length+'/'+dates.length+' วัน · แถวต้นทาง '+n+' · ผ่านตัวแปลง '+ok+' · ตัดออก '+JSON.stringify(counts)+(fail.length?' · โหลดไม่ได้ '+fail.join(', '):'')+(local.length!==dates.length?' · ไม่อนุญาตคำนวณเมื่อช่วงข้อมูลขาด':'');
}
const query=()=>({from:$('from').value,to:$('to').value,split:$('split').value,gender:$('gender').value,discipline:$('discipline').value,surface:$('surface').value});
function chart(r){
 const h=$('chart');h.replaceChildren();const series=[r.history,r.dynamicHistory],all=series.flat();if(!all.length)return;
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 900 300');svg.setAttribute('role','img');svg.setAttribute('aria-label','Fixed and dynamic end-of-day Elo history');svg.style.width='100%';h.append(svg);
 const min=Math.min(1490,...all.map(x=>x.elo)),max=Math.max(1510,...all.map(x=>x.elo)),dates=[...new Set(all.map(x=>x.date))].sort(),x=d=>60+780*dates.indexOf(d)/Math.max(1,dates.length-1),y=v=>245-205*(v-min)/(max-min);
 function node(tag,attrs,t){const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(t!==undefined)n.textContent=t;svg.append(n);return n}
 series.forEach((s,i)=>{const color=i?'#d97706':'#178047';node('polyline',{points:s.map(v=>x(v.date)+','+y(v.elo)).join(' '),fill:'none',stroke:color,'stroke-width':2});s.forEach(v=>{node('circle',{cx:x(v.date),cy:y(v.elo),r:3,fill:color});if(s.length<=12)node('text',{x:x(v.date),y:y(v.elo)-7,'text-anchor':'middle','font-size':11,fill:color},v.elo.toFixed(1))})});
 for(const d of new Set([dates[0],dates.at(-1)]))node('text',{x:x(d),y:275,'text-anchor':'middle','font-size':12,fill:'currentColor'},d);
 el('p','เขียว: Fixed · ส้ม: Dynamic · ค่า Elo สิ้นวันของช่วงที่โหลด ไม่ใช่อันดับทางการ',h);table(el('div',undefined,h),['วันที่','Fixed Elo','Dynamic Elo'],dates.map(d=>[d,fmt(r.history.find(v=>v.date===d)?.elo),fmt(r.dynamicHistory.find(v=>v.date===d)?.elo)]));
}
function calculate(){if(loaded!==key()||$('calculate').disabled)return;try{
 const q=query(),r=E.evaluate(days,q);result=r;window.dispatchEvent(new CustomEvent('rallybook:elo-result-changed',{detail:{q,diagnostic:r.diagnostic,holdoutN:r.holdoutN,selected:r.selected}}));
 table($('training'),['K','ตัวอย่างฝึก','Brier','Log Loss','Accuracy'],r.train.map(v=>[v.k,v.n,fmt(v.brier),fmt(v.logloss),fmt(v.accuracy)]));
 table($('metrics'),['โมเดล','ตัวอย่างทดสอบ','Brier','Log Loss','Accuracy'],r.holdout.map(v=>[v.model,v.n,fmt(v.brier),fmt(v.logloss),fmt(v.accuracy)]));
 el('p','ผลในขอบเขต '+r.count+' · ID ซ้ำที่ตัด '+r.duplicates+' · K ที่เลือก '+(r.selected??'ข้อมูลฝึกไม่พอ ใช้ 32')+' · Test N='+r.holdoutN+(r.holdout.length?'':' · ต้องมี Test ≥20 จึงแสดงคะแนน'),$('metrics'));
 const leaders=r.leaders.filter(v=>v.n>=5).slice(0,100);
 table($('leaders'),['อันดับ Elo ในตัวอย่าง','นักกีฬา / คู่','Source ID','Match','Elo'],leaders.map((v,i)=>[i+1,v.name,v.id,v.n,v.rating.toFixed(2)]));
 $('focus').replaceChildren();for(const v of leaders){const o=el('option',v.name+' · '+v.id,$('focus'));o.value=v.id}
 if(leaders.length)chart(E.evaluate(days,q,leaders[0].id));else $('chart').replaceChildren();
 }catch(e){clearOutput();el('p',e.message,$('metrics'))}}
$('focus').onchange=()=>{if(result&&$('focus').value)chart(E.evaluate(days,query(),$('focus').value))};
for(const id of ['from','to'])$(id).onchange=reset;
for(const id of ['split','gender','discipline','surface'])$(id).onchange=clearOutput;
$('90').onclick=()=>{$('from').value=date(-90);$('to').value=date(-1);$('split').value=date(-21);reset()};$('load').onclick=load;$('calculate').onclick=calculate;reset();
})();