(()=>{'use strict';
const D=window.RallybookResearchDiagnostics,$=k=>document.getElementById('cal29-'+k),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
const fields=['sport','provider','gender','discipline','model','n','class','mean','observed','bias','ece','sparseN','meanClassECE','deltaBrier','days','betterDays','worseDays','tieDays'];
let report=null,rows=[];
const count=x=>Number.isSafeInteger(x)&&x>=0,prob=x=>Number.isFinite(x)&&x>=0&&x<=1;
function draw(){rows=[];$('csv').disabled=true;$('table').replaceChildren();if(!report){$('status').textContent='รอรายงาน';return}
 try{let unavailable=0;for(const s of report.sports){if($('sport').value&&s.sport!==$('sport').value)continue;for(const v of s.breakdown?.scopes||[]){
  if(!Array.isArray(v.calibration)||!v.calibration.length){unavailable++;continue}
  const k=s.sport==='football'?3:2;
  for(const m of v.calibration){
   if($('model').value&&m.model!==$('model').value)continue;
   if(m.n!==v.testN||!count(m.n)||m.n<20||!prob(m.meanClassECE)||!Number.isFinite(m.deltaBrier)||Math.abs(m.deltaBrier)>1||![m.days,m.betterDays,m.worseDays,m.tieDays].every(count)||m.days>m.n||m.days!==m.betterDays+m.worseDays+m.tieDays||!Array.isArray(m.classes)||m.classes.length!==k)throw Error('Invalid calibration summary');
   for(const c of m.classes){
    if(c.n!==m.n||![c.mean,c.observed,c.ece].every(prob)||!Number.isFinite(c.bias)||Math.abs(c.bias-(c.mean-c.observed))>1e-9||!count(c.sparseN)||c.sparseN>m.n)throw Error('Invalid class summary');
    rows.push({sport:s.sport,...v.scope,model:m.model,n:m.n,...c,meanClassECE:m.meanClassECE,deltaBrier:m.deltaBrier,days:m.days,betterDays:m.betterDays,worseDays:m.worseDays,tieDays:m.tieDays});
   }
  }
 }}
 $('status').textContent='Report '+report.generatedAt+' · '+rows.length+' class summaries · '+unavailable+' scopes without calibration';
 const wrap=el('div',undefined,$('table'));wrap.className='scroll';const t=el('table',undefined,wrap),h=el('tr',undefined,el('thead',undefined,t));fields.forEach(k=>el('th',k,h));const b=el('tbody',undefined,t);
 for(const r of rows){const tr=el('tr',undefined,b);fields.forEach(k=>el('td',r[k]==null?'—':['mean','observed','bias','ece','meanClassECE','deltaBrier'].includes(k)?r[k].toFixed(5):String(r[k]),tr))}
 $('csv').disabled=!rows.length}catch(e){rows=[];$('table').replaceChildren();$('status').textContent=e.message}}
 for(const k of ['sport','model'])$(k).onchange=draw;
 window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 $('csv').onclick=()=>{if(!rows.length)return;const u=URL.createObjectURL(new Blob([D.csv(['generatedAt',...fields],rows.map(r=>({...r,generatedAt:report.generatedAt})))],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-calibration-summary.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
})();