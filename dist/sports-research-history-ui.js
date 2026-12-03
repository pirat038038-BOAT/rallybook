(()=>{'use strict';
const H=window.RallybookResearchHistory,$=id=>document.getElementById(id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let epoch=0,records=[],filtered=[],page=0,loadedScope='',controller=null,loadEvidence=null;
const scope=()=>[$('sport').value,$('from').value,$('to').value].join('|');
const inputs=['search','country','competition','gender','discipline','status','priceState','surface'];
const show=v=>v===null||v===undefined||v===''?'—':String(v);
function clear(){epoch++;controller?.abort();controller=null;records=[];filtered=[];page=0;loadedScope='';loadEvidence=null;$('history-status').textContent='กดโหลด Match สำหรับกีฬาและช่วงวันที่ที่เลือก (สูงสุด 14 วัน)';draw()}
function draw(){
 filtered=loadedScope===scope()?H.filter(records,Object.fromEntries(inputs.map(k=>[k,(k==='status'?$('history-status-select'):$('history-'+k)).value]))):[];
 const total=Math.max(1,Math.ceil(filtered.length/100));page=Math.max(0,Math.min(page,total-1));const host=$('history-results');host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),tr=el('tr',undefined,el('thead',undefined,t));
 ['วันที่','เวลาไทย','ลีก / รายการ','ประเทศ','ประเภท','ฝ่าย A','ฝ่าย B','สถานะ (snapshot)','คะแนน','ราคา A','ราคา B','หลักฐาน','แหล่ง / Match ID'].forEach(v=>el('th',v,tr));
 const b=el('tbody',undefined,t);
 for(const r of filtered.slice(page*100,(page+1)*100)){const line=el('tr',undefined,b);[r.date,r.time,r.competition,r.country,[r.gender,r.discipline,r.surface].filter(Boolean).join(' / '),r.a,r.b,r.status,r.conflict?'—':r.score,r.conflict?null:r.prices[0],r.conflict?null:r.prices[1],r.priceState,r.provider+' / '+r.id].forEach(v=>el('td',show(v),line))}
 $('history-count').textContent=filtered.length.toLocaleString()+' Match ที่ผ่านตัวกรอง · หน้า '+(page+1)+' / '+total;
 $('history-prev').disabled=page===0;$('history-next').disabled=page+1>=total;$('history-export').disabled=!filtered.length;
 window.dispatchEvent(new CustomEvent('rallybook:archive-filter-changed',{detail:loadedScope===scope()&&loadEvidence?{sport:$('sport').value,from:$('from').value,to:$('to').value,rows:filtered,evidence:loadEvidence}:null}));
}
async function readLimited(stream,limit){const reader=stream.getReader(),chunks=[];let n=0;try{while(true){const r=await reader.read();if(r.done)break;n+=r.value.byteLength;if(n>limit){await reader.cancel();throw Error('Archive size limit')}chunks.push(r.value)}}finally{reader.releaseLock()}const a=new Uint8Array(n);let i=0;for(const c of chunks){a.set(c,i);i+=c.length}return a}
async function readArchive(path,signal){
 const res=await fetch(path,{cache:'no-store',credentials:'omit',redirect:'error',signal});if(!res.ok)throw Error('HTTP '+res.status);
 let a=await readLimited(res.body,24*1024*1024);
 if(a[0]===31&&a[1]===139)a=await readLimited(new Blob([a]).stream().pipeThrough(new DecompressionStream('gzip')),24*1024*1024);
 return JSON.parse(new TextDecoder().decode(a));
}
window.RallybookResearchArchiveReader=readArchive;
async function loadDay(sport,date,signal){return H.parseDay(sport,date,await readArchive(H.pathFor(sport,date),signal))}
async function load(){
 clear();const token=epoch,sport=$('sport').value,f=$('from').value,t=$('to').value;let dates;
 try{dates=H.datesFor(f,t)}catch(e){$('history-status').textContent=e.message;return}
 controller=new AbortController();const signal=controller.signal,days=[],failed=[];let next=0;
 async function worker(){while(next<dates.length&&!signal.aborted){const date=dates[next++];try{days.push(await loadDay(sport,date,signal))}catch(e){failed.push(date+' ('+e.message+')')}if(token===epoch)$('history-status').textContent='ตรวจแล้ว '+(days.length+failed.length)+' / '+dates.length+' วัน'}}
 const active=controller;const timeout=setTimeout(()=>active.abort(),60000);try{await Promise.all([worker(),worker()])}finally{clearTimeout(timeout)}
 if(token!==epoch)return;
 const result=H.reconcile(days);records=result.rows;loadedScope=scope();loadEvidence={loaded:days.length,requested:dates.length,duplicates:result.duplicates,rejected:result.rejected};page=0;draw();
 $('history-status').textContent='โหลดได้ '+days.length+'/'+dates.length+' วัน · รายการต้นทาง '+result.inputCount+' · ตัด ID ซ้ำ '+result.duplicates+' · แถวไม่ผ่านโครงสร้าง '+result.rejected+(failed.length?' · วันที่โหลดไม่ได้: '+failed.join(', '):'')+(signal.aborted?' · ยกเลิก/หมดเวลา':'')+' · ไม่ใช่จำนวนการแข่งขันทั่วโลก';
}
$('history-load').onclick=load;
for(const k of inputs)(k==='status'?$('history-status-select'):$('history-'+k)).oninput=()=>{page=0;draw()};
for(const k of ['sport','from','to'])$(k).addEventListener('change',clear);
$('history-prev').onclick=()=>{page--;draw()};$('history-next').onclick=()=>{page++;draw()};
$('history-export').onclick=()=>{if(!filtered.length||loadedScope!==scope())return;const u=URL.createObjectURL(new Blob([H.csv(filtered)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-matches-'+$('sport').value+'-'+$('from').value+'-'+$('to').value+'.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
clear();
})();