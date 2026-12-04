(()=>{'use strict';
const H=window.RallybookResearchQualityHistory,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('qh-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
const fields=['day','at','sport','raw','accepted','scopeRejected','acceptancePct','scopeRejectedPct','selectedScopes','readyScopes','testCandidates','testN','eligibilityPct'];let report=null,rows=[];
function draw(){rows=[];$('csv').disabled=true;$('table').replaceChildren();$('chart').replaceChildren();if(!report?.qualityHistory){$('status').textContent='ยังไม่มีประวัติคุณภาพ RC19';return}
 try{rows=H.rows(report.qualityHistory,$('sport').value);$('status').textContent=rows.length+' observed days · latest snapshot per Bangkok day · ไม่ใช่จำนวนสะสมหรือข้อมูลย้อนหลังที่สร้างขึ้น';
 const w=el('div',undefined,$('table'));w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));fields.forEach(k=>el('th',k,h));const b=el('tbody',undefined,t);for(const r of rows.slice().reverse()){const tr=el('tr',undefined,b);fields.forEach(k=>el('td',r[k]==null?'—':k.endsWith('Pct')?r[k].toFixed(2)+'%':String(r[k]),tr))}
 const metric=$('metric').value;
 for(const r of rows.slice(-30)){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',r.day,line);const track=el('div',undefined,line);track.className='track';if(r[metric]!==null){const bar=el('div',undefined,track);bar.className='bar';bar.style.width=r[metric]+'%'}el('b',r[metric]===null?'—':r[metric].toFixed(2)+'%',line)}
 $('csv').disabled=!rows.length}catch(e){rows=[];$('status').textContent=e.message}}
 $('sport').onchange=$('metric').onchange=draw;window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 $('csv').onclick=()=>{if(!rows.length)return;const u=URL.createObjectURL(new Blob([D.csv(fields,rows)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-quality-history-'+$('sport').value+'.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
})();