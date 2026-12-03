(()=>{'use strict';
const K=window.RallybookResearchLeaders,T=window.RallybookResearchTrends,L=window.RallybookResearchScopes,Q=window.RallybookResearchMonitor,$=id=>document.getElementById('lead-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let report=null,epoch=0;
function opt(h,v,t){const o=el('option',t,h);o.value=v}
function scopes(){const old=$('scope').value;$('scope').replaceChildren();const r=report?.sports.find(s=>s.sport===$('sport').value);for(const v of r?.breakdown?.scopes||[])if(v.leaders){const key=JSON.stringify(v.scope);opt($('scope'),key,Object.values(v.scope).join(' / '))}if([...$('scope').options].some(o=>o.value===old))$('scope').value=old;draw()}
function draw(){const host=$('table');host.replaceChildren();const s=report?.sports.find(v=>v.sport===$('sport').value),r=s?.breakdown?.scopes.find(v=>JSON.stringify(v.scope)===$('scope').value)?.leaders;
 if(!r||r.schema!=='rallybook.research.leaders.v1'||!Array.isArray(r.rows)||r.rows.length>30){$('status').textContent='ยังไม่มี Rating ของขอบเขตนี้';return}
 const query=$('search').value.trim().toLowerCase(),rows=r.rows.filter(v=>(v.name+' '+v.id).toLowerCase().includes(query));
 $('status').textContent='As of '+r.asOf+' · rated '+r.rated+' · eligible ≥5 '+r.eligible+' · top '+r.shown+' · filtered '+rows.length+' · report '+report.generatedAt;
 const w=el('div',undefined,host);w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));['Rank','Name','Source ID','Rating','RD at window end','Rating - 2 RD','Volatility','Match','Last active','Idle days'].forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);
 for(const v of rows){const tr=el('tr',undefined,b);[v.rank,v.name,v.id,v.rating,v.rd,v.conservative,v.volatility,v.n,v.last,v.idle].forEach(x=>el('td',String(x??'—'),tr))}
}
window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;epoch++;report=e.detail||null;$('xlsx').disabled=!report;scopes()});
$('sport').onchange=scopes;$('scope').onchange=$('search').oninput=draw;
$('xlsx').onclick=async()=>{if(!report)return;const r=report,token=epoch;$('xlsx').disabled=true;try{if(!window.RallybookExcel?.workbook)await new Promise((resolve,reject)=>{const s=document.createElement('script');s.src='/api/data/excel-export.js';s.onload=resolve;s.onerror=()=>reject(Error('Excel module unavailable'));document.head.append(s)});if(token!==epoch)return;const url=URL.createObjectURL(new Blob([window.RallybookExcel.workbook(K.sheets(r,T,L,Q))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=el('a',undefined,document.body);a.href=url;a.download='research-daily-'+r.window.today+'.xlsx';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){if(token===epoch)$('status').textContent=e.message}finally{if(token===epoch)$('xlsx').disabled=false}};
})();