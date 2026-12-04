(function(){'use strict';
// Explicit opt-in; no personal assessment is transmitted before consent.
const get=id=>document.getElementById(id);
let enabled=false, busy=false;
async function request(path,data){
 const options={credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'}};
 if(data!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);}
 const res=await fetch('/api/protection/'+path,options);
 if(!res.ok)throw new Error('HTTP '+res.status);
 if(!(res.headers.get('content-type')||'').includes('application/json'))throw new Error('Invalid response');
 return res.json();
}
function statusText(data){
 if(!Number.isSafeInteger(data.until_epoch)||data.until_epoch<0||!Number.isFinite(data.remaining_seconds)||data.remaining_seconds<0)throw new Error('Invalid status');
 get('serverProtectionStatus').textContent=data.remaining_seconds>0?'Server: อยู่ระหว่างพัก '+Math.ceil(data.remaining_seconds/60)+' นาที':'Server: ไม่มีช่วงพักที่กำลังทำงาน — ไม่ใช่การอนุญาตให้เดิมพัน';
}
async function run(fn){
 if(busy)return;busy=true;
 for(const id of ['serverConnect','serverSaveAssessment','serverPause','serverHistory'])get(id).disabled=true;
 try{await fn();}catch{get('serverProtectionStatus').textContent='ไม่สามารถยืนยันสถานะ Server ได้ — ควรหยุดกิจกรรมและตรวจสอบการเชื่อมต่อหรือ Login';}
 finally{busy=false;get('serverConnect').disabled=false;for(const id of ['serverSaveAssessment','serverPause','serverHistory'])get(id).disabled=!enabled;}
}
get('serverConnect').onclick=()=>run(async()=>{
 enabled=false;get('serverHistoryRows').replaceChildren();
 if(!get('serverConsent').checked){get('serverProtectionStatus').textContent='กรุณายืนยันความยินยอมก่อนเชื่อมต่อ';return;}
 const data=await request('status');statusText(data);enabled=true;
});
get('serverConsent').onchange=()=>{if(!get('serverConsent').checked){enabled=false;get('serverHistoryRows').replaceChildren();get('serverProtectionStatus').textContent='ยกเลิกการเชื่อมต่อในหน้านี้แล้ว';for(const id of ['serverSaveAssessment','serverPause','serverHistory'])get(id).disabled=true;}};
get('serverSaveAssessment').onclick=()=>run(async()=>{
 if(!enabled||!get('serverConsent').checked)return;
 const answers=Array.from(get('questions').querySelectorAll('select'),s=>s.value),custom=Array.from(get('customQuestions').querySelectorAll('select'),s=>s.value),urge=get('urge').valueAsNumber;
 const result=ProtectionRules.assess(answers,urge,custom);
 if(result.status==='incomplete'){get('serverProtectionStatus').textContent='กรอก Checklist ให้ครบก่อนบันทึก';return;}
 if(result.hours)lock(result.hours);
 const data=await request('assess',{answers,custom,urge});if(!enabled)return;statusText(data);
});
get('serverPause').onclick=()=>{lock(24);return run(async()=>{if(!enabled||!get('serverConsent').checked)return;const data=await request('pause',{hours:24,extend:false});if(enabled)statusText(data);});};
get('serverHistory').onclick=()=>run(async()=>{
 if(!enabled||!get('serverConsent').checked)return;
 const data=await request('history?limit=100');if(!enabled)return;
 if(!Array.isArray(data.records))throw new Error('Invalid records');
 const root=get('serverHistoryRows');root.replaceChildren();
 for(const row of data.records){if(!Array.isArray(row)||row.length!==3||!Number.isFinite(row[0])||!Number.isInteger(row[1])||row[1]<0||row[1]>10||!['stop','pause','review'].includes(row[2]))continue;const p=document.createElement('p');p.textContent=new Date(row[0]*1000).toLocaleString('th-TH')+' | ความอยาก '+row[1]+'/10 | '+({stop:'หยุด',pause:'พัก',review:'ทบทวน'})[row[2]];root.append(p);}
 if(!root.childNodes.length)root.textContent='ยังไม่มีประวัติ';
});
get('reset').addEventListener('click',()=>{get('serverHistoryRows').replaceChildren();get('serverConsent').checked=false;get('serverConsent').onchange();});
})();
