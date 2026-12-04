(()=>{'use strict';
const D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('bayes-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
const fields=['sport','provider','gender','discipline','train','testCandidates','testN','status','bayesianBrier','historicalBrier','h2hBrier','neutralBrier','bayesianLogloss','historicalLogloss','h2hLogloss','bayesianAccuracyPct','brierDeltaVsHistorical'];let report=null,rows=[];
const metric=(v,n)=>v&&v.n===n&&[v.brier,v.logloss,v.accuracy].every(Number.isFinite)&&v.brier>=0&&v.brier<=1&&v.logloss>=0&&v.accuracy>=0&&v.accuracy<=1;
function draw(){rows=[];$('csv').disabled=true;$('table').replaceChildren();$('chart').replaceChildren();if(!report){$('status').textContent='รอรายงาน';return}
 try{for(const s of report.sports){if($('sport').value&&s.sport!==$('sport').value)continue;for(const v of s.breakdown?.scopes||[]){
  if(!Object.hasOwn(v,'bayesian'))continue;const b=v.bayesian,n=v.testN,find=name=>v.models.find(m=>m.name===name),h=find('Historical form'),p=find('H2H'),z=find('Neutral');
  if(b!==null&&(!Number.isSafeInteger(n)||n<20||!metric(b,n)||!metric(h,n)||!metric(p,n)||!metric(z,n)))throw Error('Invalid Bayesian comparison');
  if(b===null&&v.status==='ready')throw Error('Missing Bayesian metric');
  rows.push({sport:s.sport,...v.scope,train:v.train,testCandidates:v.testCandidates,testN:n,status:v.status,bayesianBrier:b?.brier??null,historicalBrier:h?.brier??null,h2hBrier:p?.brier??null,neutralBrier:z?.brier??null,bayesianLogloss:b?.logloss??null,historicalLogloss:h?.logloss??null,h2hLogloss:p?.logloss??null,bayesianAccuracyPct:b?100*b.accuracy:null,brierDeltaVsHistorical:b?b.brier-h.brier:null});
 }}
 $('status').textContent=rows.length?'Report '+report.generatedAt+' · '+rows.filter(r=>r.bayesianBrier!==null).length+' evaluated scopes / '+rows.length+' selected scopes':'ยังไม่มีผล RC27';
 const w=el('div',undefined,$('table'));w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));fields.forEach(k=>el('th',k,h));const body=el('tbody',undefined,t);
 for(const r of rows){const tr=el('tr',undefined,body);fields.forEach(k=>el('td',r[k]==null?'—':/Brier|Logloss|Pct|Delta/.test(k)?r[k].toFixed(4):String(r[k]),tr));
 if(r.bayesianBrier!==null){el('p',[r.sport,r.provider,r.gender,r.discipline].join(' / ')+' · N='+r.testN,$('chart'));for(const [label,value] of [['Bayesian',r.bayesianBrier],['Historical',r.historicalBrier],['H2H',r.h2hBrier]]){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',label,line);const track=el('div',undefined,line);track.className='track';const bar=el('div',undefined,track);bar.className='bar';bar.style.width=100*value+'%';el('b',value.toFixed(4),line)}}}
 $('csv').disabled=!rows.length}catch(e){rows=[];$('table').replaceChildren();$('chart').replaceChildren();$('status').textContent=e.message}}
 $('sport').onchange=draw;window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 $('csv').onclick=()=>{if(!rows.length)return;const u=URL.createObjectURL(new Blob([D.csv(['generatedAt',...fields],rows.map(r=>({...r,generatedAt:report.generatedAt})))],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-bayesian-comparison.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
})();