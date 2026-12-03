(()=>{'use strict';
const D=window.RallybookResearchDiagnostics,$=id=>document.getElementById(id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n},fmt=v=>v==null?'—':typeof v==='number'?v.toFixed(3):String(v),pct=v=>v==null?'—':(v*100).toFixed(2)+'%';
let archive=null,odds=[],models=[],query=null;
function table(host,heads,rows){host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),tr=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,tr));const b=el('tbody',undefined,t);for(const r of rows){const line=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),line))}}
function download(fields,rows,name){const u=URL.createObjectURL(new Blob([D.csv(fields,rows)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download=name;a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function oddsDraw(){
 $('research-odds-chart').replaceChildren();$('research-odds-table').replaceChildren();odds=[];$('research-odds-export').disabled=true;
 if(!archive){$('research-odds-status').textContent='โหลด Match Archive และเลือกตัวกรองก่อน';return}
 odds=D.oddsSummary(archive.rows,$('research-odds-group').value);
 const e=archive.evidence;$('research-odds-status').textContent=archive.sport+' · '+archive.from+' ถึง '+archive.to+' · '+archive.rows.length+' Match ตามตัวกรอง · โหลด '+e.loaded+'/'+e.requested+' วัน · ตัด ID ซ้ำ '+e.duplicates+' · แถวไม่ผ่าน '+e.rejected+(e.loaded!==e.requested?' · ข้อมูลบางส่วน':'');
 table($('research-odds-table'),['กลุ่ม','Match','A/B ครบ','บางส่วน','ไม่พบ','ไม่ทราบ','Coverage %','Mean A','Mean B','Min A','Max A','Min B','Max B'],odds.map(r=>[r.label,r.n,r.complete,r.partial,r.missing,r.unknown,fmt(r.coverage),fmt(r.meanA),fmt(r.meanB),fmt(r.minA),fmt(r.maxA),fmt(r.minB),fmt(r.maxB)]));
 for(const r of odds.slice(0,20)){const line=el('div',undefined,$('research-odds-chart'));line.className='barrow';const label=el('span',r.label,line);label.style.overflowWrap='anywhere';const track=el('div',undefined,line);track.className='track';if(r.coverage!==null){const bar=el('div',undefined,track);bar.className='bar';bar.style.width=r.coverage+'%'}else track.textContent='—';el('b',r.coverage===null?'—':r.coverage.toFixed(1)+'%',line)}
 $('research-odds-export').disabled=!odds.length;
}
window.addEventListener('rallybook:archive-filter-changed',e=>{archive=e.detail;oddsDraw()});
$('research-odds-group').onchange=oddsDraw;
$('research-odds-export').onclick=()=>{if(archive&&odds.length)download(['sport','from','to','group','label','n','complete','partial','missing','unknown','coverage','meanA','meanB','minA','maxA','minB','maxB','loadedDays','requestedDays'],odds.map(r=>({...r,sport:archive.sport,from:archive.from,to:archive.to,group:$('research-odds-group').value,loadedDays:archive.evidence.loaded,requestedDays:archive.evidence.requested})),'research-snapshot-odds.csv')};
function calibrationDraw(){
 $('calibration-chart').replaceChildren();$('calibration-summary').replaceChildren();$('calibration-bins').replaceChildren();$('calibration-weeks').replaceChildren();$('calibration-export').disabled=!models.length;
 if(!models.length)return;
 table($('calibration-summary'),['Model','N','Brier','Log Loss','Accuracy','ECE (10 bins)'],models.map(m=>[m.model,m.overall.n,fmt(m.overall.brier),fmt(m.overall.logloss),pct(m.overall.accuracy),fmt(m.ece)]));
 table($('calibration-bins'),['Model','ช่วง P','N','Mean P','Observed W','Sample'],models.flatMap(m=>m.reliability.map(r=>[m.model,r.lower.toFixed(1)+'–'+r.upper.toFixed(1),r.n,pct(r.mean),pct(r.observed),r.sparse?'น้อย (<5)':'≥5'])));
 table($('calibration-weeks'),['Model','สัปดาห์เริ่ม','N','Brier','Log Loss','Accuracy'],models.flatMap(m=>m.weeks.map(r=>[m.model,r.week,r.n,fmt(r.brier),fmt(r.logloss),pct(r.accuracy)])));
 const host=$('calibration-chart'),ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 560 360');svg.setAttribute('role','img');svg.setAttribute('aria-label','Mean expected win probability versus observed win frequency');svg.style.maxWidth='700px';svg.style.width='100%';host.append(svg);
 const x=v=>55+300*v,y=v=>305-260*v;
 function node(tag,a,t){const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(a))n.setAttribute(k,v);if(t!==undefined)n.textContent=t;svg.append(n);return n}
 node('line',{x1:x(0),y1:y(0),x2:x(1),y2:y(1),stroke:'#64748b','stroke-dasharray':'5 5'});
 for(const v of [0,.25,.5,.75,1]){node('text',{x:x(v),y:325,'text-anchor':'middle','font-size':11},Math.round(v*100)+'%');node('text',{x:45,y:y(v)+4,'text-anchor':'end','font-size':11},Math.round(v*100)+'%')}
 node('text',{x:205,y:347,'text-anchor':'middle','font-size':12},'Mean expected P(A)');node('text',{x:55,y:23,'font-size':12},'Observed A win');
 models.forEach((m,i)=>{const color=['#178047','#d97706','#64748b'][i%3];for(const r of m.reliability.filter(r=>r.n)){const dot=node('circle',{cx:x(r.mean),cy:y(r.observed),r:r.sparse?4:6,fill:r.sparse?'white':color,stroke:color,'stroke-width':2});const title=document.createElementNS(ns,'title');title.textContent=m.model+' N='+r.n+' P='+pct(r.mean)+' observed='+pct(r.observed);dot.append(title)}node('text',{x:375,y:65+i*25,fill:color,'font-size':11},m.model)});
 el('p','วงกลมโปร่ง: N<5 · เส้นทแยงคือ calibration สมบูรณ์แบบ · จุดไม่เชื่อมผ่าน bin ที่ไม่มีข้อมูล',host);
}
window.addEventListener('rallybook:elo-result-changed',e=>{
 models=[];query=null;const d=e.detail;
 $('calibration-status').textContent='คำนวณ Tennis Elo ก่อน';
 if(d){try{query=d.q;models=D.diagnostics(d.diagnostic,d.q.split,d.q.to);$('calibration-status').textContent='Holdout '+d.holdoutN+' Match · '+d.q.split+' ถึง '+d.q.to+(models.length?' · โมเดลใช้ตัวอย่างเดียวกัน':' · ตัวอย่างไม่ถึง 20')+(d.selected===null?' · Training ไม่พอเลือก K; ใช้ K=32':'')}catch(err){$('calibration-status').textContent=err.message}}
 calibrationDraw();
});
$('calibration-export').onclick=()=>{if(!query||!models.length)return;const rows=models.flatMap(m=>[{kind:'overall',model:m.model,period:'',...m.overall,ece:m.ece},...m.reliability.map(r=>({kind:'bin',model:m.model,period:r.lower+'–'+r.upper,...r})),...m.weeks.map(r=>({kind:'week',model:m.model,period:r.week,...r}))]).map(r=>({...r,from:query.from,split:query.split,to:query.to,gender:query.gender,discipline:query.discipline,surface:query.surface||'all'}));download(['kind','model','period','n','brier','logloss','accuracy','mean','observed','ece','sparse','from','split','to','gender','discipline','surface'],rows,'research-tennis-calibration.csv')};
oddsDraw();calibrationDraw();
})();