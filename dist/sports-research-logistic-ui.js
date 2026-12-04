(()=>{'use strict';
const D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('logit-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
const fields=['sport','provider','gender','discipline','train','fitN','classCounts','fitStatus','testN','testStatus','logisticBrier','historicalBrier','bayesianBrier','logisticLogloss','logisticAccuracyPct','coefficients'];let report=null,rows=[];
const good=(m,n)=>m&&m.n===n&&Number.isFinite(m.brier)&&m.brier>=0&&m.brier<=1&&Number.isFinite(m.logloss)&&m.logloss>=0&&Number.isFinite(m.accuracy)&&m.accuracy>=0&&m.accuracy<=1;
function draw(){rows=[];$('csv').disabled=true;$('table').replaceChildren();$('chart').replaceChildren();if(!report){$('status').textContent='รอรายงาน';return}
 try{for(const s of report.sports){if($('sport').value&&s.sport!==$('sport').value)continue;for(const v of s.breakdown?.scopes||[]){
  const f=v.logistic;if(!f)continue;
  const k=s.sport==='football'?3:2,n=v.testN,m=f.metric,h=v.models.find(x=>x.name==='Historical form'),b=v.bayesian;
  if(!['fitted','insufficient_training','insufficient_classes'].includes(f.status)||!Number.isSafeInteger(f.trainN)||f.trainN<0||f.trainN>v.train||!Array.isArray(f.classCounts)||f.classCounts.length!==k||!f.classCounts.every(x=>Number.isSafeInteger(x)&&x>=0)||f.classCounts.reduce((a,b)=>a+b,0)!==f.trainN)throw Error('Invalid logistic training summary');
  if(f.status==='fitted'&&(!Array.isArray(f.coefficients)||f.coefficients.length!==(k===3?5:3)||!f.coefficients.every(Number.isFinite)))throw Error('Invalid coefficients');
  if(m&&(!good(m,n)||!good(h,n)||!good(b,n)||f.status!=='fitted'||n<20))throw Error('Invalid logistic metrics');
  if(f.status==='fitted'&&v.status==='ready'&&!m)throw Error('Missing fitted model metrics');
  rows.push({sport:s.sport,...v.scope,train:v.train,fitN:f.trainN,classCounts:f.classCounts.join(' / '),fitStatus:f.status,testN:n,testStatus:v.status,logisticBrier:m?.brier??null,historicalBrier:m?h.brier:null,bayesianBrier:m?b.brier:null,logisticLogloss:m?.logloss??null,logisticAccuracyPct:m?100*m.accuracy:null,coefficients:f.coefficients?.map(x=>x.toFixed(5)).join(' / ')??null});
 }}
 $('status').textContent=rows.length?'Report '+report.generatedAt+' · '+rows.filter(r=>r.logisticBrier!==null).length+' evaluated / '+rows.length+' selected scopes':'ยังไม่มีผล RC28';
 const wrap=el('div',undefined,$('table'));wrap.className='scroll';const t=el('table',undefined,wrap),h=el('tr',undefined,el('thead',undefined,t));fields.forEach(k=>el('th',k,h));const body=el('tbody',undefined,t);
 for(const r of rows){const tr=el('tr',undefined,body);fields.forEach(k=>el('td',r[k]==null?'—':/Brier|Logloss|Pct/.test(k)?r[k].toFixed(4):String(r[k]),tr));
 if(r.logisticBrier!==null){el('p',[r.sport,r.provider,r.gender,r.discipline].join(' / ')+' · N='+r.testN,$('chart'));for(const [label,value] of [['Logistic',r.logisticBrier],['Historical',r.historicalBrier],['Bayesian',r.bayesianBrier]]){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',label,line);const track=el('div',undefined,line);track.className='track';const bar=el('div',undefined,track);bar.className='bar';bar.style.width=100*value+'%';el('b',value.toFixed(4),line)}}}
 $('csv').disabled=!rows.length}catch(e){rows=[];$('table').replaceChildren();$('chart').replaceChildren();$('status').textContent=e.message}}
 $('sport').onchange=draw;window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 $('csv').onclick=()=>{if(!rows.length)return;const u=URL.createObjectURL(new Blob([D.csv(['generatedAt',...fields],rows.map(r=>({...r,generatedAt:report.generatedAt})))],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download='research-logistic-comparison.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
})();