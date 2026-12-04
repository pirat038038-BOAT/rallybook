(()=>{'use strict';
const R=window.RallybookResearchRecovery,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('rec-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
const fields=['sport','rank','priority','code','phase','from','to','days','accepted','acceptedKnownDays','action'];let report=null,rows=[],page=0;
function table(host,heads,rs){host.replaceChildren();const w=el('div',undefined,host);w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const r of rs){const tr=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),tr))}}
function draw(){rows=[];$('csv').disabled=true;$('prev').disabled=$('next').disabled=true;$('page').textContent='—';$('summary').replaceChildren();$('table').replaceChildren();const r=report?.recovery;
 if(!r||r.schema!=='rallybook.research.recovery.v1'||r.today!==report.window.today||r.mode!=='read_only_review'){$('status').textContent='ยังไม่มีรายงาน Recovery RC14';return}
 try{rows=R.select(r,{sport:$('sport').value,phase:$('phase').value,code:$('code').value});page=Math.max(0,Math.min(page,Math.ceil(rows.length/50)-1));
 $('status').textContent='Generated '+report.generatedAt+' · คิวตรวจสอบย้อนหลัง 365 วัน · ไม่มีการเรียก API หรือแก้ไขคลัง';
 table($('summary'),['Sport','Calendar days','Affected unique days','Review groups',...Object.keys(R.reasons)],r.summary.map(v=>[v.sport,v.calendarDays,v.affectedDays,v.groups,...Object.keys(R.reasons).map(k=>v.counts[k]||0)]));
 table($('table'),fields,rows.slice(page*50,(page+1)*50).map(v=>fields.map(k=>v[k])));
 $('page').textContent=rows.length?(page*50+1)+'–'+Math.min(rows.length,(page+1)*50)+' / '+rows.length:'0';$('prev').disabled=page===0;$('next').disabled=(page+1)*50>=rows.length;$('csv').disabled=!rows.length;
 }catch(e){rows=[];$('status').textContent=e.message}}
 window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;page=0;draw()});
 for(const k of ['sport','phase','code'])$(k).onchange=()=>{page=0;draw()};$('prev').onclick=()=>{page--;draw()};$('next').onclick=()=>{page++;draw()};
 $('csv').onclick=()=>{if(!rows.length)return;const u=URL.createObjectURL(new Blob([D.csv(['generatedAt',...fields],rows.map(v=>({...v,generatedAt:report.generatedAt})))],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-historical-review-queue.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
})();