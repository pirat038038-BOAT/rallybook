(()=>{'use strict';
const X=window.RallybookResearchScopeRoot,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('root-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
const base=['raw','missing','genderBlank','genderInvalid','disciplineBlank','disciplineInvalid','bothMissing','completed','scopeOnly','otherBlocker','otherReasons'],sf=['sport',...base,'providerGroups','competitionGroups','omittedScopeOnly'];let report=null,rows=[],fields=[];
function table(host,heads,rs){host.replaceChildren();const w=el('div',undefined,host);w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const r of rs){const tr=el('tr',undefined,b);heads.forEach(k=>el('td',r[k]==null?'—':k.endsWith('Pct')?r[k].toFixed(2)+'%':typeof r[k]==='object'?JSON.stringify(r[k]):String(r[k]),tr))}}
function draw(){rows=[];fields=[];for(const k of ['summary','table','chart'])$(k).replaceChildren();$('csv').disabled=true;const r=report?.scopeRoot;
 if(r?.schema!=='rallybook.research.scope-root.v1'||r.mode!=='review_only'||r.today!==report.window.today||!Array.isArray(r.rows)||r.rows.length>4){$('status').textContent='ยังไม่มีรายงาน RC20';return}
 try{const sport=$('sport').value,kind=$('kind').value,search=$('search').value.trim().toLowerCase();
 fields=['sport','rank','provider',...(kind==='competitions'?['country','competition']:[]),...base,'scopeOnlyPct'];
 const chosen=r.rows.filter(v=>!sport||v.sport===sport);table($('summary'),sf,chosen);
 rows=X.flat({rows:chosen},kind).filter(v=>!search||[v.provider,v.country,v.competition].some(x=>String(x||'').toLowerCase().includes(search)));
 $('status').textContent='Report '+report.generatedAt+' · '+rows.length+' published groups · '+(r.errors.join(' / ')||'ไม่มีข้อผิดพลาดที่รายงาน');
 table($('table'),fields,rows);
 const top=rows.slice().sort((a,b)=>b.scopeOnly-a.scopeOnly||a.sport.localeCompare(b.sport)||a.rank-b.rank).slice(0,20),max=Math.max(1,...top.map(v=>v.scopeOnly));
 for(const v of top){const line=el('div',undefined,$('chart'));line.className='barrow';const name=el('span',v.provider+' / '+(v.competition||v.sport),line);name.style.overflowWrap='anywhere';const track=el('div',undefined,line);track.className='track';const bar=el('div',undefined,track);bar.className='bar';bar.style.width=100*v.scopeOnly/max+'%';el('b',String(v.scopeOnly),line)}
 $('csv').disabled=!rows.length}catch(e){rows=[];$('status').textContent=e.message}}
 for(const k of ['sport','kind'])$(k).onchange=draw;$('search').oninput=draw;window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 $('csv').onclick=()=>{if(!rows.length)return;const u=URL.createObjectURL(new Blob([D.csv(['generatedAt',...fields],rows.map(v=>({...v,generatedAt:report.generatedAt,otherReasons:JSON.stringify(v.otherReasons)})))],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-scope-root-'+$('kind').value+'.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
})();