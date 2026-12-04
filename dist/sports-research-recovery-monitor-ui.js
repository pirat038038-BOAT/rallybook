(()=>{'use strict';
const H=window.RallybookResearchRecoveryMonitor,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('rm32-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
const fields=['day','at','sport','archiveAt','raw','accepted','tagged','consistent','inconsistent','acceptedTagged','acceptedConsistent','acceptedInconsistent','rejectedTagged','tagCoveragePct','status'];let report=null,rows=[];
function draw(){rows=[];$('csv').disabled=true;$('table').replaceChildren();$('chart').replaceChildren();if(!report?.recoveryMonitor){$('status').textContent='ยังไม่มีรายงาน Recovery Monitor RC32';return}
 try{rows=H.rows(report.recoveryMonitor,$('sport').value);const last=report.recoveryMonitor.daily.at(-1)?.day;
 $('status').textContent='Snapshot '+(last||'—')+' · '+report.recoveryMonitor.daily.length+' observed days · '+(report.recoveryMonitor.errors?.join(', ')||'no reported read errors')+' · zero tags ≠ zero possible recoveries';
 const w=el('div',undefined,$('table'));w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));fields.forEach(k=>el('th',k,h));const b=el('tbody',undefined,t);
 for(const r of rows.slice().reverse()){const tr=el('tr',undefined,b);fields.forEach(k=>el('td',r[k]==null?'—':k==='tagCoveragePct'?r[k].toFixed(2)+'%':String(r[k]),tr))}
 for(const r of rows.filter(v=>v.day===last)){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',r.sport,line);const track=el('div',undefined,line);track.className='track';if(r.tagCoveragePct!==null){const bar=el('div',undefined,track);bar.className='bar';bar.style.width=r.tagCoveragePct+'%'}el('b',r.acceptedTagged===null?'—':r.acceptedTagged+' / '+r.accepted,line)}
 $('csv').disabled=!rows.length}catch(e){rows=[];$('table').replaceChildren();$('chart').replaceChildren();$('status').textContent=e.message}}
 $('sport').onchange=draw;window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 $('csv').onclick=()=>{if(!rows.length)return;const u=URL.createObjectURL(new Blob([D.csv(fields,rows)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-recovery-monitor.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
})();