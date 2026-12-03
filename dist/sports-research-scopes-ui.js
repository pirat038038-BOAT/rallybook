(()=>{'use strict';
const L=window.RallybookResearchScopes,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('scope-auto-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let report=null,rows=[];const fields=['provider','gender','discipline','country','competition','level','train','testCandidates','testN','status','model','brier','logloss','accuracy'];
function draw(){rows=[];$('csv').disabled=true;$('results').replaceChildren();const s=report?.sports.find(v=>v.sport===$('sport').value),r=s?.breakdown;
 if(!r){$('status').textContent='ยังไม่มีข้อมูล Breakdown RC8';return}
 try{if(r.schema!=='rallybook.research.scopes.v1'||r.scopes.length>12||r.competitions.length>20)throw Error('Invalid breakdown');
 const kind=$('kind').value;rows=L.flat(r,kind);const countries=[...new Set(rows.map(v=>v.country).filter(Boolean))].sort();
 const old=$('country').value;$('country').replaceChildren();const o=el('option','ทุกประเทศ/ไม่ทราบ',$('country'));o.value='';for(const c of countries){const o=el('option',c,$('country'));o.value=c}if(countries.includes(old))$('country').value=old;
 rows=rows.filter(v=>(!$('country').value||v.country===$('country').value)&&[v.provider,v.gender,v.discipline,v.competition,v.level].join(' ').toLowerCase().includes($('search').value.trim().toLowerCase()));
 $('status').textContent='รายงาน '+report.generatedAt+' · '+r.scopes.length+'/'+r.totalScopes+' scopes · training omitted '+r.omittedTrainingScopes+' · test-only '+r.testOnlyScopes+' · '+r.competitions.length+'/'+r.totalCompetitions+' competition groups · unknown competition rows '+r.unknownCompetition+' · '+rows.length+' report rows';
 const w=el('div',undefined,$('results'));w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));fields.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);
 for(const r of rows){const tr=el('tr',undefined,b);for(const k of fields){const v=r[k];el('td',v==null||v===''?'—':k==='accuracy'? (100*v).toFixed(2)+'%':['brier','logloss'].includes(k)?v.toFixed(4):String(v),tr)}}
 $('csv').disabled=!rows.length;
 }catch(e){rows=[];$('status').textContent=e.message}}
 window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 for(const k of ['sport','kind','country'])$(k).onchange=draw;$('search').oninput=draw;
 $('csv').onclick=()=>{if(!rows.length)return;const data=rows.map(v=>({sport:$('sport').value,generatedAt:report.generatedAt,from:report.window.from,split:report.window.split,to:report.window.to,...v})),url=URL.createObjectURL(new Blob([D.csv(['sport','generatedAt','from','split','to',...fields],data)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=url;a.download='research-auto-'+$('sport').value+'-'+$('kind').value+'.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
})();