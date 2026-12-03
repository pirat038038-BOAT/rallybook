(()=>{'use strict';
const E=window.RallybookTennisElo,W=window.RallybookResearchWalk,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById(id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n},fmt=v=>v==null?'—':typeof v==='number'?v.toFixed(4):String(v);
let output=null,scope=null;
function table(host,heads,rows){host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const row of rows){const tr=el('tr',undefined,b);row.forEach(v=>el('td',String(v??'—'),tr))}}
function clear(){output=null;scope=null;$('walk-export').disabled=true;for(const id of ['walk-folds','walk-summary','walk-chart'])$(id).replaceChildren();$('walk-status').textContent='โหลดคลัง Tennis Elo ให้ครบ แล้วเลือกช่วงฝึกและทดสอบด้านบน'}
function run(){clear();try{
 const sample=window.RallybookResearchTennisSample?.();if(!sample)throw Error('ยังไม่โหลดคลังครบ');
 scope={from:sample.from,to:sample.to,split:$('elo-split').value,gender:$('elo-gender').value,discipline:$('elo-discipline').value,surface:$('elo-surface').value};
 const step=Number($('walk-step').value),r=W.walk(E,sample.days,scope,step),m=D.diagnostics(r.models,scope.split,scope.to);output={...r,metrics:m,step};
 $('walk-status').textContent='ผลในขอบเขต '+r.count+' · ตัด ID ซ้ำ '+r.duplicates+' · '+r.folds.length+' folds · Test N='+r.testN+(m.length?'':' · Test N<20 ไม่แสดงสรุปเปรียบเทียบ');
 table($('walk-folds'),['Train from','Train to','Test from','Test to','Train N','K','เลือก K จากข้อมูล','Test N','Brier','K32 Brier'],r.folds.map(f=>[f.trainFrom,f.trainTo,f.from,f.to,f.trainN,f.k,f.selected?'ใช่':'fallback 32',f.testN,f.testN>=5?fmt(f.brier):'—',f.testN>=5?fmt(f.baselineBrier):'—']));
 table($('walk-summary'),['Model','N','Brier','Log loss','Accuracy %','ECE'],m.map(v=>[v.model,v.overall.n,fmt(v.overall.brier),fmt(v.overall.logloss),fmt(100*v.overall.accuracy),fmt(v.ece)]));
 for(const v of m){const line=el('div',undefined,$('walk-chart'));line.className='barrow';el('span',v.model,line);const track=el('div',undefined,line);track.className='track';const bar=el('div',undefined,track);bar.className='bar';bar.style.width=(100*v.overall.brier)+'%';el('b',fmt(v.overall.brier),line)}
 $('walk-export').disabled=false;
 }catch(e){$('walk-status').textContent=e.message}}
$('walk-run').onclick=run;$('walk-step').onchange=clear;
for(const id of ['elo-from','elo-to','elo-split','elo-gender','elo-discipline','elo-surface'])$(id).addEventListener('change',clear);
window.addEventListener('rallybook:tennis-sample-changed',clear);
$('walk-export').onclick=()=>{if(!output||!scope)return;const rows=output.folds.map(f=>({...f,brier:f.testN>=5?f.brier:null,baselineBrier:f.testN>=5?f.baselineBrier:null,gender:scope.gender,discipline:scope.discipline,surface:scope.surface||'all',step:output.step}));const url=URL.createObjectURL(new Blob([D.csv(['trainFrom','trainTo','from','to','trainN','k','selected','testN','brier','baselineBrier','gender','discipline','surface','step'],rows)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=url;a.download='research-walk-forward.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
clear();
})();