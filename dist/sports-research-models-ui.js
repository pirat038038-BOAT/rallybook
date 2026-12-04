(()=>{'use strict';
const M=window.RallybookResearchModels,$=id=>document.getElementById('models-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n},fmt=v=>v==null?'—':v.toFixed(4);
let sample=null,result=null,epoch=0,excelPromise=null;
const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
function table(host,heads,rows){host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),tr=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,tr));const b=el('tbody',undefined,t);for(const r of rows){const line=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),line))}}
function clear(){epoch++;result=null;window.dispatchEvent(new Event('rallybook:model-sample-changed'));for(const k of ['summary','weeks','chart','ratings','calibration'])$(k).replaceChildren();$('xlsx').disabled=true}
function load(){clear();sample=window.RallybookResearchPerformanceSample?.();$('run').disabled=true;
 if(!sample){$('status').textContent='โหลดคลัง Performance & H2H และเลือกขอบเขตต้นทางก่อน';return}
 const dates=sample.rows.filter(r=>JSON.stringify([r.provider,r.gender,r.discipline])===sample.scope&&r.date<today()).map(r=>r.date).sort();if(dates.length<2||dates[0]===dates.at(-1)){$('status').textContent='ข้อมูลย้อนหลังไม่พอ';return}
 $('from').value=dates[0];$('to').value=dates.at(-1);const start=Date.parse(dates[0]),end=Date.parse(dates.at(-1));$('split').value=new Date(Math.max(start+86400000,start+Math.floor((end-start)/86400000*.7)*86400000)).toISOString().slice(0,10);
 $('surface').disabled=sample.sport!=='tennis';if(sample.sport!=='tennis')$('surface').value='';
 $('status').textContent=sample.sport+' · '+JSON.parse(sample.scope).join(' / ')+' · '+dates.length+' ผลก่อนวันนี้ · เลือกช่วงทดสอบ';$('run').disabled=false;
}
function run(){clear();if(!sample)return;try{
 const q={sport:sample.sport,scope:sample.scope,from:$('from').value,split:$('split').value,to:$('to').value,advanced:true,bayesian:$('bayesian').checked,logistic:$('logistic').checked,calibration:true,recent:Number($('recent').value),surface:sample.sport==='tennis'?$('surface').value:''};
 if(q.to>=today())throw Error('ทดสอบเฉพาะวันก่อนวันนี้');
 result=M.compare(sample.rows,q,window.RallybookResearchGlicko);const r=result,m=M.report(r);
 $('status').textContent=q.sport+' · Train '+r.trainRows+' · Test candidates '+r.testCandidates+' · ผ่านเงื่อนไข '+r.testN+' · มี H2H ก่อนแข่ง '+r.h2hKnown+(m.length?'':' · N<20 ไม่แสดงคะแนนโมเดล');
 table($('summary'),['Model','N','Mean class Brier','Log loss','Accuracy %'],m.map(v=>[v.name,v.n,fmt(v.brier),fmt(v.logloss),fmt(v.accuracy*100)]));
 table($('weeks'),['Model','Week','N','Brier','Log loss','Accuracy %'],m.flatMap(v=>v.weeks.map(w=>[v.name,w.week,w.n,w.n>=5?fmt(w.brier):'—',w.n>=5?fmt(w.logloss):'—',w.n>=5?fmt(w.accuracy*100):'—'])));
 for(const v of m){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',v.name,line);const track=el('div',undefined,line);track.className='track';const bar=el('div',undefined,track);bar.className='bar';bar.style.width=100*v.brier+'%';el('b',fmt(v.brier),line)}
 const calibration=M.calibration(r);
 table($('calibration'),['Model','N','Mean class ECE','Delta Brier vs Historical','Days','Better days','Worse days','Tie days'],calibration.map(v=>[v.model,v.n,fmt(v.meanClassECE),fmt(v.deltaBrier),v.days,v.betterDays,v.worseDays,v.tieDays]));
 if(r.logistic)el('p','Logistic training: '+r.logistic.status+' · eligible N='+r.logistic.trainN+' · class counts '+r.logistic.classCounts.join(' / '),$('summary'));
 if(r.weights)el('p','น้ำหนักจาก Training: Historical / Recent / H2H = '+r.weights.map(w=>(100*w).toFixed(2)+'%').join(' / ')+' · N='+r.weightN+(r.weightN<30?' · fallback equal weights':''),$('summary'));
 table($('ratings'),['Source ID','Rating','RD','Volatility','Match','Last active'],r.ratings.filter(v=>v.n>=5).slice(0,100).map(v=>[v.id,fmt(v.rating),fmt(v.rd),fmt(v.volatility),v.n,v.last]));
 $('xlsx').disabled=!m.length;window.dispatchEvent(new CustomEvent('rallybook:model-sample-changed',{detail:{rows:sample.rows,scope:q,ratings:r.ratings}}));
 }catch(e){result=null;$('status').textContent=e.message}}
function excel(){if(window.RallybookExcel?.workbook)return Promise.resolve(window.RallybookExcel);if(!excelPromise)excelPromise=new Promise((resolve,reject)=>{const s=document.createElement('script');s.src='/api/data/excel-export.js';s.onload=()=>window.RallybookExcel?.workbook?resolve(window.RallybookExcel):reject(Error('Excel module missing'));s.onerror=()=>reject(Error('Excel load failed'));document.head.append(s)}).catch(e=>{excelPromise=null;throw e});return excelPromise}
$('xlsx').onclick=async()=>{if(!result)return;const r=result,token=epoch;$('xlsx').disabled=true;try{const X=await excel();if(token!==epoch)return;const url=URL.createObjectURL(new Blob([X.workbook(M.sheets(r))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=el('a',undefined,document.body);a.href=url;a.download='research-model-comparison.xlsx';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){if(token===epoch)$('status').textContent=e.message}finally{if(token===epoch)$('xlsx').disabled=false}};
$('load').onclick=load;$('run').onclick=run;
for(const k of ['from','split','to','surface','recent','bayesian','logistic'])$(k).onchange=clear;
window.addEventListener('rallybook:performance-sample-changed',()=>{clear();sample=null;$('run').disabled=true;$('status').textContent='ขอบเขต Performance เปลี่ยนแล้ว · กดใช้คลังใหม่'});
clear();
})();