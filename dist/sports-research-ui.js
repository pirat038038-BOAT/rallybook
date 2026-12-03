(()=>{'use strict';
const R=window.RallybookResearch,$=id=>document.getElementById(id),fmt=v=>v===null||v===undefined?'—':v.toLocaleString('en-US'),p=v=>v===null||v===undefined?'—':v.toFixed(2)+'%',time=v=>v===null?'—':new Date(v).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}),today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
const el=(tag,t,parent)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(parent)parent.append(n);return n};
let docs={},sequence=0,qualityRows=[],loading=false,active=[];
const sport=$('sport'),from=$('from'),to=$('to');
for(const [k,v] of Object.entries(R.SPORTS)){const o=el('option',v,sport);o.value=k}
const day=today();to.value=day;from.value=new Date(Date.parse(day+'T00:00:00Z')-6*86400000).toISOString().slice(0,10);
function table(host,heads,rows){host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),tr=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,tr));const b=el('tbody',undefined,t);for(const row of rows){const line=el('tr',undefined,b);row.forEach(v=>el('td',v,line))}}
function graph(rows){
 const h=$('chart');h.replaceChildren();const valid=rows?.filter(r=>r.matches!==null).slice(-30)||[];
 if(!valid.length){el('p','ไม่มีข้อมูลสำหรับกราฟ',h);return}
 const max=Math.max(1,...valid.map(r=>r.matches));for(const r of valid){
 const line=el('div',undefined,h);line.className='barrow';el('span',r.date,line);const track=el('div',undefined,line);track.className='track';const bar=el('div',undefined,track);bar.className='bar';bar.style.width=(100*r.matches/max)+'%';el('b',fmt(r.matches),line);
 }
}
function renderQuality(){
 const h=$('quality-chart'),status=$('quality-status');h.replaceChildren();$('quality-table').replaceChildren();qualityRows=[];$('quality-export').disabled=true;
 try{qualityRows=R.quality(sport.value,docs,from.value,to.value,$('period').value)}catch(e){status.textContent=e.message;return}
 const available=qualityRows.some(r=>r.indexAvailable);if(loading){status.textContent='กำลังโหลดรายงาน';qualityRows=[];return}
 if(!available){status.textContent='ไม่สามารถอ่าน index ของกีฬานี้ได้';return}
 status.textContent=R.SPORTS[sport.value]+' · '+qualityRows.length+' ช่วง · ช่อง — หมายถึงไม่มีหลักฐานหรือประเมินไม่ได้';
 for(const r of qualityRows.slice(-30)){
  const line=el('div',undefined,h);line.className='barrow';el('span',r.period,line);const track=el('div',undefined,line);track.className='track';
  if(r.coverage!==null){const bar=el('div',undefined,track);bar.className='bar';bar.style.width=r.coverage+'%';bar.style.background=r.coverage>=r.target?'#27795e':'#b8752e'}
  else track.textContent='—';
  el('b',p(r.coverage),line);
 }
 table($('quality-table'),['ช่วง','วันตามปฏิทิน','วันใน index','วันขาด index','วันจำนวน Match ไม่ถูกต้อง','วันขาดหลักฐานราคา','Match','มีราคา','ฐานราคา','Coverage','เป้าหมาย','Gap'],qualityRows.map(r=>[r.period,fmt(r.expectedDays),fmt(r.indexedDays),fmt(r.missingDays),fmt(r.invalidCountDays),fmt(r.missingPriceDays),fmt(r.matches),fmt(r.priced),fmt(r.priceDenominator),p(r.coverage),p(r.target),fmt(r.needed)]));
 $('quality-export').disabled=!qualityRows.length;
}
$('quality-export').onclick=()=>{
 if(!qualityRows.length)return;const url=URL.createObjectURL(new Blob([R.qualityCSV(qualityRows)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=url;a.download='research-quality-'+sport.value+'-'+from.value+'-'+to.value+'.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
$('period').onchange=renderQuality;
function renderFresh(){
 const now=Date.now(),current=today();
 table($('fresh'),['กีฬา','ตลาดหลัก','Match ตามรายงาน','ราคาครบสด ณ รอบรายงาน','Coverage ณ รอบรายงาน','เวลารายงาน (ไทย)'],Object.entries(R.SPORTS).map(([k,v])=>{const r=R.freshPrimary(k,docs.health,current,now);return [v,r.market,fmt(r.matches),fmt(r.complete),p(r.coverage),time(r.generated)]}));
}
function render(){
 const f=from.value,t=to.value;
 if(!R.validDate(f)||!R.validDate(t)||f>t){$('filter-status').textContent='กรุณาเลือกช่วงวันที่ถูกต้อง';$('summary').replaceChildren();$('detail').replaceChildren();$('chart').replaceChildren();renderQuality();renderFresh();return}
 $('filter-status').textContent='ช่วงวันที่ '+f+' ถึง '+t+' · วันไม่มีใน index ไม่ได้หมายถึงไม่มีการแข่งขัน';
 const rows=R.rowsFor(sport.value,docs,f,t);
 const summaries=Object.entries(R.SPORTS).map(([k,label])=>{const s=R.summarize(R.rowsFor(k,docs,f,t));return [label,fmt(s.days),fmt(s.matches),fmt(s.priced),fmt(s.priceDenominator),fmt(s.priceDays),p(s.coverage),k==='tennis'?'90%':'80%']});
 table($('summary'),['กีฬา','วันใน index','Match ใน index','มีราคาในวันที่ตรวจได้','Match ฐานราคา','วันที่ตรวจราคาได้','Coverage ราคา (snapshot)','เป้าหมาย Research'],summaries);
 graph(rows);
 table($('detail'),['วันที่','Match','มีราคา','Coverage snapshot','ตรวจ index (ไทย)'],(rows||[]).slice().reverse().map(r=>[r.date,fmt(r.matches),fmt(r.priced),p(r.coverage),time(r.checked)]));
 renderQuality();renderFresh();
}
async function load(){const token=++sequence;active.forEach(c=>c.abort());active=[];docs={};loading=true;render();$('load-status').textContent='กำลังโหลด index และรายงาน…';const paths={tennis:'daily/index.json',sports:'sports-daily/index.json',enrichment:'sports-daily/enrichment-health.json',health:'daily/update-health.json'};const results=await Promise.allSettled(Object.entries(paths).map(async([k,path])=>{
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);active.push(controller);
 try{const res=await fetch(path,{cache:'no-store',credentials:'omit',redirect:'error',signal:controller.signal});if(!res.ok)throw Error('HTTP '+res.status);return [k,await res.json()]}finally{clearTimeout(timer)}
 }));
 if(token!==sequence)return;
 loading=false;active=[];docs={};const errors=[];results.forEach((v,i)=>{if(v.status==='fulfilled')docs[v.value[0]]=v.value[1];else errors.push(Object.keys(paths)[i])});
 $('load-status').textContent=errors.length?'โหลดไม่ครบ: '+errors.join(', ')+' · ช่องที่ไม่ทราบแสดง —':'โหลด index และรายงานครบ · ไม่ได้เรียก API ผู้ให้บริการเพิ่ม';
 render();
}
$('reload').onclick=load;[sport,from,to].forEach(n=>n.onchange=render);
load();
setInterval(renderFresh,30000); // Invalidate expired report while the page remains open.
})();