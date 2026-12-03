(()=>{'use strict';
const S=window.RallybookResearchSimulation,$=id=>document.getElementById('sim-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let result=null,excelPromise=null,epoch=0;
const fmt=v=>(100*v).toFixed(3)+'%';
function clear(){epoch++;result=null;$('outcome').replaceChildren();$('chart').replaceChildren();$('scores').replaceChildren();$('xlsx').disabled=true;$('json').disabled=true}
function fields(reset=false){
 const s=$('sport').value,isCount=['football','basketball'].includes(s);$('count-fields').hidden=!isCount;$('set-fields').hidden=isCount;$('a').max=$('b').max=s==='football'?12:200;
 $('best').querySelector('option[value="5"]').disabled=s==='badminton';if(s==='badminton')$('best').value='3';
 if(reset){$('a').value=s==='football'?1.5:105;$('b').value=s==='football'?1.1:100;$('best').value=s==='volleyball'?'5':'3'}
}
function input(){const sport=$('sport').value,q={sport,trials:$('trials').valueAsNumber,seed:$('seed').valueAsNumber};return ['football','basketball'].includes(sport)?{...q,a:$('a').valueAsNumber,b:$('b').valueAsNumber}:{...q,p:$('p').valueAsNumber/100,bestOf:Number($('best').value)}}
function table(host,heads,rows){host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),tr=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,tr));const b=el('tbody',undefined,t);for(const r of rows){const line=el('tr',undefined,b);r.forEach(v=>el('td',String(v),line))}}
function render(r){
 result=r;$('status').textContent=r.mode+' · '+r.unit+' · '+r.inputs.trials.toLocaleString()+' trials · Seed '+r.inputs.seed+' · Expected A/B '+r.meanA.toFixed(2)+' / '+r.meanB.toFixed(2)+' · สมมติฐานเท่านั้น';
 table($('outcome'),['Outcome','Exact','Monte Carlo N','Monte Carlo %'],[['A ชนะ', 'a'],['เสมอ (ไม่รวม OT)','draw'],['B ชนะ','b']].map(([label,k])=>[label,fmt(r.outcomes[k]),r.sample[k],fmt(r.sample[k]/r.inputs.trials)]));
 const host=$('chart');host.replaceChildren();for(const v of r.rows.slice(0,20)){const line=el('div',undefined,host);line.className='barrow';el('span',v.a+':'+v.b,line);const track=el('div',undefined,line);track.className='track';const bar=el('div',undefined,track);bar.className='bar';bar.style.width=(v.p*100)+'%';el('b',fmt(v.p),line)}
 table($('scores'),['Score A','Score B','Exact probability','Trial count','Trial %'],r.rows.slice(0,100).map(v=>[v.a,v.b,fmt(v.p),v.count,fmt(v.count/r.inputs.trials)]));
 $('xlsx').disabled=false;$('json').disabled=false;
}
function save(blob,name){const u=URL.createObjectURL(blob),a=el('a',undefined,document.body);a.href=u;a.download=name;a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function excel(){if(window.RallybookExcel?.workbook)return Promise.resolve(window.RallybookExcel);if(!excelPromise)excelPromise=new Promise((resolve,reject)=>{const s=document.createElement('script');s.src='/api/data/excel-export.js';s.onload=()=>window.RallybookExcel?.workbook?resolve(window.RallybookExcel):reject(Error('Excel module missing'));s.onerror=()=>reject(Error('Excel load failed'));document.head.append(s)}).catch(e=>{excelPromise=null;throw e});return excelPromise}
$('run').onclick=()=>{clear();try{render(S.simulate(input()))}catch(e){$('status').textContent=e.message}};
$('sport').onchange=()=>{clear();fields(true);$('status').textContent='ปรับสมมติฐานแล้วกดจำลอง'};
for(const id of ['a','b','p','best','trials','seed'])$(id).oninput=()=>{clear();$('status').textContent='แก้ไขสมมติฐานแล้ว · ต้องจำลองใหม่'};
$('json').onclick=()=>{if(result)save(new Blob([JSON.stringify(S.notebook(result),null,2)],{type:'application/json'}),'research-scenario.json')};
$('import').onchange=async()=>{const f=$('import').files[0];$('import').value='';if(!f)return;clear();const token=epoch;try{if(f.size>65536)throw Error('Scenario file too large');const r=S.restore(JSON.parse(await f.text()));if(token!==epoch)return;const q=r.inputs;$('sport').value=q.sport;fields(true);$('seed').value=q.seed;$('trials').value=q.trials;if(q.a!==undefined){$('a').value=q.a;$('b').value=q.b}else{$('p').value=q.p*100;$('best').value=q.bestOf}render(r)}catch(e){if(token===epoch)$('status').textContent=e.message}};
$('xlsx').onclick=async()=>{if(!result)return;const r=result,token=epoch;$('xlsx').disabled=true;try{const X=await excel();if(token!==epoch)return;save(new Blob([X.workbook(S.workbookSheets(r))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'research-score-simulation.xlsx')}catch(e){if(token===epoch)$('status').textContent=e.message}finally{if(token===epoch)$('xlsx').disabled=false}};
fields(true);clear();
})();